"""活动详情要点分析 + 用户分析结果/收藏的持久化。"""

from __future__ import annotations

import json
import re
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Iterator, List, Optional

import requests

from .config import Settings
from .db import connect
from .fetchers import fetch_http

_NOISE = ("旨在", "育人", "思政", "精神风貌", "时代意识", "家国情怀", "丰富校园",
          "风清气朗", "长按识别", "左右滑动", "点击蓝字", "关注我们")


def _normalize(text: str) -> str:
    text = re.sub(r"!\[\]\([^)]*\)", "", text or "")
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"(?<=[\u4e00-\u9fff”’）】])\s+(?=[\u4e00-\u9fff\dA-Za-z])", "", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def _sentences(text: str) -> List[str]:
    result: List[str] = []
    for part in re.split(r"[\n。！？!?；;]+", _normalize(text)):
        part = part.strip(" \t·•▶️👉【】[]")
        if (6 <= len(part) <= 220 and not any(word in part for word in _NOISE)
                and not re.match(r"^[A-Za-z_][\w-]*=", part)
                and not part.startswith("http")):
            result.append(part)
    return result


def _pick(sentences: List[str], keywords: tuple, limit: int = 6) -> List[str]:
    picked: List[str] = []
    for sentence in sentences:
        if any(word.lower() in sentence.lower() for word in keywords) and sentence not in picked:
            picked.append(sentence)
            if len(picked) >= limit:
                break
    return picked


def rule_analyze_activity(item: Dict[str, Any]) -> str:
    """无 LLM 时的兜底：把推文里关乎完成的要求原句按组挑出来。"""
    text = f"{item.get('article_text', '')}\n{item.get('form_text', '')}"
    sentences = _sentences(text)
    links = item.get("links") or {}

    sections = [
        ("要你做什么 / 活动形式", ("报名", "参加", "参与", "环节", "展示", "竞答", "表演", "观赛", "比赛")),
        ("怎么报名 / 在哪参加", ("扫码", "二维码", "问卷", "报名", "填写", "链接", "地点", "举行", "举办")),
        ("要交什么 / 格式要求", ("上传", "提交", "发送", "作品", "文件", "格式", "命名", "邮箱",
                          "pdf", "docx", "word", "mp4", "jpg", "字数", "标题", "材料")),
        ("时间节点", ("截止", "之前", "前提交", "开始", "结束", "时间", "日期")),
        ("参加条件 / 注意事项", ("要求", "对象", "人数", "注意", "必须", "需要", "请", "仅限", "不得", "招募")),
    ]

    lines: List[str] = [
        f"活动：{item.get('title') or '未命名活动'}",
        f"原始推荐分：{item.get('score', 0)}/10 · 个人指数：{item.get('personal_index', '未开启')}",
        "",
    ]
    for title, keywords in sections:
        found = _pick(sentences, keywords)
        if not found:
            continue
        lines.append(f"【{title}】")
        lines.extend(f"- {sentence}" for sentence in found)
        lines.append("")

    lines.append("【关键信息】")
    for label, key in (("活动时间", "activity_time"), ("报名时间", "registration_time"),
                       ("积分", "points"), ("怎么拿分", "points_rule"), ("活动分类", "category")):
        value = item.get(key)
        if value:
            lines.append(f"- {label}：{value}")
    raw_forms = links.get("报名问卷列表") or [links.get("报名问卷")]
    if isinstance(raw_forms, str):
        raw_forms = [raw_forms]
    for url in raw_forms:
        if url:
            lines.append(f"- 报名问卷：{url}")
    if links.get("原文链接"):
        lines.append(f"- 原文链接：{links['原文链接']}")
    if len(lines) <= 3:
        lines.append("- 推文里没有写更多要求，以上字段就是全部可用信息。")
    return "\n".join(lines).strip()


DETAIL_SYSTEM_PROMPT = """你是校园活动详情提取器。输入是活动结构化字段、推文正文、报名页正文。
目标：最快给出能照着做的清单。速度第一，准确第二；只写原文明确写到的内容。

硬规则：
1. 绝对不写原文没有的信息。不推断、不补充、不举例、不用常识补全，也不写「原文未提及」「未说明」「无」「待确认」这类占位文字。
2. 数字、日期、时间、地点、链接、邮箱、文件名、格式、人名一律照抄原文，不改写、不合并、不四舍五入。
3. 不写宣传语、不解释意义、不加开场白和结尾，一句信息只写一次。
4. 每节最多 2 条短句，优先写影响「能不能顺利完成」的内容；原文信息少就少写，不要为凑格式扩写。
5. 按下面分节输出，但只保留有内容的节；没有内容的节整节省略，不写占位：
   - 要做什么
   - 时间和地点
   - 怎么报名 / 截止
   - 对象 / 人数
   - 要交什么 / 格式命名
   - 积分 / 奖励
   - 费用 / 物资
   - 联系人
   - 其他注意事项
6. 直接输出正文，不要用 Markdown 代码块。
"""

DETAIL_MAX_CHARS = 6000
DETAIL_FORM_MAX_CHARS = 1500
DETAIL_MAX_TOKENS = 1000
_PLACEHOLDER_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:原文未提及|未提及|未说明|未写明|暂无|待确认|无)\s*[:：]?\s*$",
    re.MULTILINE,
)


def clean_detail_text(text: str) -> str:
    """去掉代码围栏与占位空话，避免输出原文没有的内容。"""
    text = re.sub(r"^```[a-zA-Z]*|```$", "", (text or "").strip(), flags=re.I).strip()
    text = _PLACEHOLDER_RE.sub("", text)
    # 去掉「见原文推文 / 见原文」这类占位短句，绝不把占位当答案输出
    text = re.sub(r"^\s*见原文(?:推文|链接)?\s*[:：]?\s*$", "", text, flags=re.MULTILINE)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


_PLACEHOLDER_TEXT = ("见原文", "见推文", "见链接")


def _has_real_text(value: str) -> bool:
    """正文是否是可用的原文，而不是模板占位。"""
    text = (value or "").strip()
    if len(text) < 40:
        return False
    return not all(any(p in line for p in _PLACEHOLDER_TEXT) for line in text.splitlines() if line.strip())


def ensure_article_text(item: Dict[str, Any], db_path: str,
                        settings: Optional[Settings] = None) -> Dict[str, Any]:
    """正文缺失时，按真实链接现抓推文和报名页，回写数据库并返回最新 item。

    只在正文为空/占位时才抓；并发抓取、短超时；抓不到的字段留空，
    绝不拼装占位文字，避免 AI 把占位当原文输出。
    """
    settings = settings or Settings.from_env()
    links = item.get("links") or {}
    article_url = links.get("原文链接") or ""
    form_urls = links.get("报名问卷列表") or []
    if isinstance(form_urls, str):
        form_urls = [form_urls]
    form_urls = [u for u in form_urls if u]

    need_article = not _has_real_text(item.get("article_text") or "") and bool(article_url)
    need_form = not _has_real_text(item.get("form_text") or "") and bool(form_urls)
    if not need_article and not need_form:
        return item

    timeout = max(4, min(settings.timeout, 8))  # 现抓要快，上限 8 秒

    def fetch_article():
        if not need_article:
            return None
        return fetch_http(article_url, timeout=timeout, is_wechat=True)

    def fetch_forms():
        if not need_form:
            return None
        results = []
        with ThreadPoolExecutor(max_workers=min(4, len(form_urls))) as pool:
            futures = [pool.submit(fetch_http, u, timeout, False) for u in form_urls]
            for future in futures:
                try:
                    results.append(future.result())
                except Exception:
                    pass
        return results

    with ThreadPoolExecutor(max_workers=2) as pool:
        article_future = pool.submit(fetch_article)
        forms_future = pool.submit(fetch_forms)
        article = article_future.result()
        form_articles = forms_future.result()

    updates: Dict[str, str] = {}
    if article and article.ok and article.text.strip():
        updates["article_text"] = article.text.strip()
    if form_articles:
        parts = [a.text.strip() for a in form_articles if a and a.ok and a.text.strip()]
        if parts:
            updates["form_text"] = "\n\n".join(parts)

    if updates:
        try:
            conn = connect(db_path)
            try:
                sets = ", ".join(f"{k} = ?" for k in updates)
                conn.execute(
                    f"UPDATE activities SET {sets} WHERE id = ?",
                    (*updates.values(), item.get("id")),
                )
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass  # 回写失败不影响本次回答
        item = {**item, **updates}
    return item


def _detail_payload(item: Dict[str, Any], settings: Settings) -> Dict[str, Any]:
    """只送必要正文，缩短 prompt 以降低首字延迟。"""
    return {
        "活动标题": item.get("title", ""),
        "已提取字段": {
            "活动时间": item.get("activity_time", ""),
            "报名时间": item.get("registration_time", ""),
            "积分类型及数量": item.get("points", ""),
            "积分要求": item.get("points_rule", ""),
            "活动分类": item.get("category", ""),
            "报名问卷": (item.get("links") or {}).get("报名问卷列表")
                        or (item.get("links") or {}).get("报名问卷", ""),
            "原文链接": (item.get("links") or {}).get("原文链接", ""),
        },
        "推文正文": (item.get("article_text") or "")[:min(settings.max_article_chars, DETAIL_MAX_CHARS)],
        "报名页正文": (item.get("form_text") or "")[:DETAIL_FORM_MAX_CHARS],
    }


def _detail_body(settings: Settings, payload: Dict[str, Any], stream: bool = False) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": DETAIL_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "temperature": 0,
        "max_tokens": DETAIL_MAX_TOKENS,
    }
    model = (settings.llm_model or "").lower()
    base = (settings.llm_base_url or "").lower()
    if model.startswith("qwen") or "dashscope" in base or "qianwen" in base:
        body["enable_thinking"] = False  # Qwen 关闭思考链，显著缩短首字时间
    if stream:
        body["stream"] = True
    return body


def ai_analyze_activity(item: Dict[str, Any], settings: Optional[Settings] = None) -> str:
    """让 LLM 读取链接内原文做详细概括；无 Key 或失败时退回规则提取。"""
    settings = settings or Settings.from_env()
    if not settings.llm_api_key:
        return rule_analyze_activity(item) + "\n\n（未配置 LLM API Key，以上为规则提取结果）"

    payload = _detail_payload(item, settings)
    body = _detail_body(settings, payload)
    try:
        response = requests.post(
            f"{settings.llm_base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            json=body,
            timeout=90,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return clean_detail_text(content)
    except Exception as exc:  # noqa: BLE001
        return (rule_analyze_activity(item)
                + f"\n\n（AI 分析失败，已用规则提取兜底：{type(exc).__name__}）")


def ai_analyze_activity_stream(item: Dict[str, Any],
                               settings: Optional[Settings] = None) -> Iterator[str]:
    """流式生成详情概括：每产出一段就 yield 一段，前端边收边显示。"""
    settings = settings or Settings.from_env()
    if not settings.llm_api_key:
        yield rule_analyze_activity(item) + "\n\n（未配置 LLM API Key，以上为规则提取结果）"
        return

    payload = _detail_payload(item, settings)
    body = _detail_body(settings, payload, stream=True)
    try:
        response = requests.post(
            f"{settings.llm_base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            json=body,
            timeout=(10, 90),
            stream=True,
        )
        response.raise_for_status()
        for line in response.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            choices = chunk.get("choices") or []
            if not choices:
                continue
            delta = (choices[0].get("delta") or {}).get("content", "")
            if delta:
                yield delta
    except Exception as exc:  # noqa: BLE001
        yield (rule_analyze_activity(item)
               + f"\n\n（AI 流式分析失败，已用规则提取兜底：{type(exc).__name__}）")


QA_SYSTEM_PROMPT = """你是校园活动问答助手，只能根据提供的材料回答用户关于这个活动的问题。
规则：
1. 只答材料里明确写到的内容，不推断、不补常识、不编例子。
2. 答案最多 3 句、不超过 120 字，直接给结论，不复述问题，不加开场白。
3. 材料没写就只答「原文没写这个」。
4. 数字、日期、时间、地点、链接、文件名照抄材料。
"""


def _fast_model(settings: Settings) -> bool:
    model = (settings.llm_model or "").lower()
    base = (settings.llm_base_url or "").lower()
    return model.startswith("qwen") or "dashscope" in base or "qianwen" in base


def _rule_answer(item: Dict[str, Any], question: str) -> str:
    """无 Key / 调用失败时，从原文里找一句，绝不自己编。"""
    text = " ".join([item.get("article_text") or "", item.get("form_text") or ""])
    groups = (
        ("报名", ("报名", "扫码", "问卷", "截止")),
        ("时间", ("时间", "几点", "日期", "什么时候")),
        ("地点", ("地点", "哪里", "在哪")),
        ("积分", ("积分", "加分", "多少分")),
        ("提交", ("提交", "上传", "格式", "文件", "命名", "邮箱")),
        ("人数", ("人数", "名额", "对象", "谁能")),
        ("费用", ("费用", "自带", "物资", "要交钱")),
        ("联系", ("联系", "咨询", "微信", "群")),
    )
    for _, keys in groups:
        if any(key in question for key in keys):
            for sentence in re.split(r"[。！？\n]", text):
                if any(key in sentence for key in keys):
                    return sentence.strip()[:120] or "原文没写这个"
    parts = []
    for key, label in (("activity_time", "活动时间"), ("registration_time", "报名时间"),
                       ("points", "积分")):
        if item.get(key):
            parts.append(f"{label}：{item[key]}")
    return "；".join(parts[:3])[:120] if parts else "原文没写这个"


def ask_activity(item: Dict[str, Any], question: str,
                  history: Optional[List[Dict[str, str]]] = None,
                  settings: Optional[Settings] = None,
                  analysis: str = "") -> str:
    """围绕单个活动做短答问答；答案只来自原文、报名页与已有分析。"""
    settings = settings or Settings.from_env()
    question = (question or "").strip()
    if not question:
        return "请先输入问题"
    if not settings.llm_api_key:
        return _rule_answer(item, question)

    recent = []
    for entry in (history or [])[-5:]:
        if isinstance(entry, dict):
            recent.append({
                "q": str(entry.get("q") or "")[:200],
                "a": str(entry.get("a") or "")[:200],
            })

    payload = {
        "活动字段": {
            "标题": item.get("title", ""),
            "活动时间": item.get("activity_time", ""),
            "报名时间": item.get("registration_time", ""),
            "积分": item.get("points", ""),
            "积分要求": item.get("points_rule", ""),
            "分类": item.get("category", ""),
        },
        "已有分析": (analysis or "")[:1500],
        "推文正文": (item.get("article_text") or "")[:DETAIL_MAX_CHARS],
        "报名页正文": (item.get("form_text") or "")[:DETAIL_FORM_MAX_CHARS],
        "近期问答": recent,
        "问题": question,
    }
    body: Dict[str, Any] = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": QA_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "temperature": 0,
        "max_tokens": 200,
    }
    if _fast_model(settings):
        body["enable_thinking"] = False

    try:
        response = requests.post(
            f"{settings.llm_base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            json=body,
            timeout=(8, 30),
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return clean_detail_text(content)[:160] or "原文没写这个"
    except Exception:  # noqa: BLE001
        return _rule_answer(item, question)


# --------------------------------------------------------------------------- #
# 用户数据持久化
# --------------------------------------------------------------------------- #

def get_analysis(db_path: str, user_id: str, activity_id: str) -> Optional[str]:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT content FROM analyses WHERE user_id=? AND activity_id=?",
            (user_id, activity_id),
        ).fetchone()
    finally:
        conn.close()
    return row["content"] if row else None


def save_analysis(db_path: str, user_id: str, activity_id: str, content: str) -> str:
    conn = connect(db_path)
    try:
        conn.execute(
            """INSERT INTO analyses (user_id, activity_id, content, created_at)
               VALUES (?,?,?,?)
               ON CONFLICT(user_id, activity_id) DO UPDATE SET
                 content=excluded.content, created_at=excluded.created_at""",
            (user_id, activity_id, content, datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()
    finally:
        conn.close()
    return content


def add_favorite(db_path: str, user_id: str, activity_id: str) -> bool:
    conn = connect(db_path)
    try:
        cur = conn.execute(
            "INSERT OR IGNORE INTO favorites (user_id, activity_id, created_at) VALUES (?,?,?)",
            (user_id, activity_id, datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def remove_favorite(db_path: str, user_id: str, activity_id: str) -> bool:
    conn = connect(db_path)
    try:
        cur = conn.execute(
            "DELETE FROM favorites WHERE user_id=? AND activity_id=?", (user_id, activity_id)
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def add_signup(db_path: str, user_id: str, activity_id: str) -> bool:
    conn = connect(db_path)
    try:
        cur = conn.execute(
            "INSERT OR IGNORE INTO signups (user_id, activity_id, created_at) VALUES (?,?,?)",
            (user_id, activity_id, datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def remove_signup(db_path: str, user_id: str, activity_id: str) -> bool:
    conn = connect(db_path)
    try:
        cur = conn.execute(
            "DELETE FROM signups WHERE user_id=? AND activity_id=?", (user_id, activity_id)
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def signup_ids(db_path: str, user_id: str) -> List[str]:
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT activity_id FROM signups WHERE user_id=? ORDER BY created_at DESC", (user_id,)
        ).fetchall()
    finally:
        conn.close()
    return [row["activity_id"] for row in rows]


def favorite_ids(db_path: str, user_id: str) -> List[str]:
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT activity_id FROM favorites WHERE user_id=? ORDER BY created_at DESC", (user_id,)
        ).fetchall()
    finally:
        conn.close()
    return [row["activity_id"] for row in rows]
