"""分析层：LLM 结构化抽取为主，规则抽取为兜底。

无论走哪条路，最终都产出 AnalysisResult；固定模板的渲染在 renderer.py。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import requests

from .config import Settings
from .models import ActivityMessage, AnalysisResult, Article

LLM_MAX_CHARS = 6000
LLM_FORM_MAX_CHARS = 1500
LLM_MAX_TOKENS = 800


def _is_qwen(settings: Settings) -> bool:
    model = (settings.llm_model or "").lower()
    base = (settings.llm_base_url or "").lower()
    return model.startswith("qwen") or "dashscope" in base or "qianwen" in base


SYSTEM_PROMPT = """你是一个校园活动信息抽取助手。材料：群消息（发布方字段）+ 公众号推文正文（权威来源）。
只做抽取，不编造；优先推文正文，再退回群消息，都没有写"无数据"。

严格输出 JSON，只包含以下 7 个键：
{
  "activity_time": "活动时间，如 1月1日 13:00，去掉多余的上/下午",
  "registration_time": "报名起止或截止时间；没有写 无数据",
  "points": "积分类型和数量，如 文体积分 1",
  "points_rule": "获得积分的要求：谁做什么得多少积分。例：上台表演给2积分，观众0.5积分；没有分级就写原文奖励，如 观众文体活动1积分",
  "category": "活动分类，从 观众/志愿者/表演/讲座/沙龙/比赛/其他 中选最贴切的一个",
  "recommendation": 0,  // 星级×2，1星=2分
  "content": "活动内容，1-2句不超过160字，用正常说话的语气：活动名+地点+形式。想参加的话，具体要做什么（扫码报名/到场观赛/上台表演等）；满足什么条件能拿到什么积分。禁止官话套话（旨在、丰富、助力、打造、育人、思政、精神风貌等）",
  "extras": {"capacity": "人数或null", "other_rewards": "除积分外的奖励，如 公假单", "evidence": "关键证据短句"}
}

要求：
- 内容要像人话：例如「元旦文艺晚会，上台表演参加，观众也可报名」而不是宣传稿。
- 积分数量必须来自原文；角色（表演者/观众/工作人员）与积分的对应关系要写清楚。
- 时间不要推算，只取原文明确写出的。
- 报名问卷和推文链接会由下游单独成行输出，content 里不要重复写链接。
"""


def _clean(value: Any) -> str:
    if value is None:
        return "无数据"
    text = str(value).strip()
    return text if text and text.lower() != "none" else "无数据"


# --------------------------------------------------------------------------- #
# 规则兜底
# --------------------------------------------------------------------------- #

_DATE_TIME_RE = re.compile(
    r"(20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日"
    r"[^\n。，,；;]{0,12}?\d{1,2}\s*[:：]\s*\d{2})"
)
_DATE_ONLY_RE = re.compile(r"(20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)")
_TIME_ONLY_RE = re.compile(r"(\d{1,2}\s*[:：]\s*\d{2})")
_POINTS_RE = re.compile(r"([\u4e00-\u9fa5A-Za-z]{2,12}?活动)\s*(\d+)\s*积分")
_NOISE_RE = re.compile(r"(文字|表单|排版|校对|校审|责编|视觉)[｜|]|!\[\]\(|\]\(https?://")
_SUMMARY_KEYWORDS = (
    "举行", "将在", "大赛", "讲座", "活动", "环节", "招募对象", "招募人数",
    "奖励", "积分", "公假", "校区", "地点", "观众", "参与", "决赛",
)
# 与「这个活动是什么、谁参加、有什么奖励」无关的宣传套话，摘要时剔除
_NOISE_KEYWORDS = ("思政", "育人", "精神风貌", "风清气朗", "时代意识", "家国情怀")


def _normalize_text(text: str) -> str:
    """清理网页标签剥离后残留在中文之间的空格。"""
    text = re.sub(r"(?<=[\u4e00-\u9fff”’）】])\s+(?=[\u4e00-\u9fff\dA-Za-z“‘（【])", "", text)
    text = re.sub(r"(?<=\d)\s+(?=[\u4e00-\u9fff])", "", text)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\s+([，。；：！？、“‘（）【】”’])", r"\1", text)
    text = re.sub(r"([，。；：！？、“‘（【])\s+", r"\1", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def _sentences(text: str) -> List[str]:
    parts = re.split(r"[\n。！？!?；;]+", text)
    result: List[str] = []
    for part in parts:
        part = _normalize_text(part.strip(" \t·•—-▶️👉["))
        if (8 <= len(part) <= 300 and not _NOISE_RE.search(part)
                and not part.startswith("![]") and not part.startswith("[") and not part.startswith("](")
                and not re.match(r"^[A-Za-z_][\w-]*=", part)
                and "左右滑动" not in part
                and not any(keyword in part for keyword in _NOISE_KEYWORDS)):
            result.append(part)
    return result


def _find_activity_time(article_text: str, msg: ActivityMessage) -> str:
    for pattern in (_DATE_TIME_RE, _DATE_ONLY_RE):
        match = pattern.search(article_text)
        if match:
            return re.sub(r"\s+", "", match.group(1))
    if msg.start_time_hint:
        return msg.start_time_hint
    return "无数据"


def _find_registration_time(article_text: str) -> str:
    for sentence in _sentences(article_text):
        if ("报名" in sentence or "截止" in sentence) and (
            _DATE_TIME_RE.search(sentence) or _DATE_ONLY_RE.search(sentence) or "即日起" in sentence
        ):
            return sentence[:120]
    return "无数据"


def _find_points(article_text: str, msg: ActivityMessage) -> str:
    match = _POINTS_RE.search(article_text)
    if match:
        article_type, count = match.group(1), match.group(2)
        # 群里的积分类型是标准叫法（文体积分），推文写成“文体活动1积分”时统一回标准叫法
        if msg.points_type and msg.points_type[:2] == article_type[:2]:
            return f"{msg.points_type} {count}"
        return f"{article_type} {count}"
    if msg.points_type and msg.points_count is not None:
        return f"{msg.points_type} {msg.points_count}"
    if msg.points_type:
        return msg.points_type
    return "无数据"


def _build_content(article: Article, msg: ActivityMessage,
                   capacity: Optional[int], other_rewards: str) -> str:
    def score(sentence: str) -> int:
        return sum(3 for key in ("举行", "将在", "地点", "环节", "招募对象", "奖励", "积分", "公假")
                   if key in sentence) + sum(1 for key in _SUMMARY_KEYWORDS if key in sentence)

    candidates = sorted(
        (s for s in _sentences(article.text) if any(k in s for k in _SUMMARY_KEYWORDS)),
        key=score,
        reverse=True,
    )
    title = _normalize_text(re.sub(r"^【[^】]+】", "", article.title or ""))
    picked: List[str] = []
    for sentence in candidates:
        if title and (sentence in title or title in sentence):
            continue
        if sentence in picked:
            continue
        picked.append(sentence[:130])
        if len(picked) >= 3:
            break
    if title:
        picked.insert(0, title)
    content = "；".join(picked).strip("；")
    if capacity:
        content += f"；招募人数：{capacity}人"
    elif msg.capacity:
        content += f"；招募人数：{msg.capacity}人"
    if other_rewards:
        content += f"；其他奖励：{other_rewards}"
    if not content:
        return "无数据"
    return content[:600]


# --------------------------------------------------------------------------- #
# 简洁版：时间 + 活动内容 + 获得积分要求（不说官话）
# --------------------------------------------------------------------------- #

_ROLE_POINT_RE = re.compile(
    r"(上台表演|表演者|表演|观众|参与者|参加者|工作人员|志愿者|主持人|评委)"
    r"[^\n。；，,]{0,24}?(\d+(?:\.\d+)?)\s*(?:个)?积分"
)
_GENERIC_POINT_RE = re.compile(r"([\u4e00-\u9fff]{2,10}?活动)\s*(\d+(?:\.\d+)?)\s*积分")
_LOCATION_RE = re.compile(r"(?:在|位于)([^，。；\n]{2,30}?)(?:举行|举办|开展|开放)")
_FORM_WORDS = ("知识竞答", "视频展示", "才艺展示", "上台表演", "表演", "讲座", "沙龙",
               "观影", "路演", "分享会", "晚会", "大赛", "竞答", "比赛")


def _detect_category(text: str) -> str:
    """给看板用的活动分类；优先级按「参与身份」而非活动形式。"""
    if "志愿者" in text or "志愿活动" in text:
        return "志愿者"
    if "观众" in text or "观赛" in text:
        return "观众"
    if "上台表演" in text or "报名表演" in text:
        return "表演"
    if "讲座" in text:
        return "讲座"
    if "沙龙" in text:
        return "沙龙"
    if "大赛" in text or "比赛" in text:
        return "比赛"
    return "其他"


def _fmt_num(value: str) -> str:
    number = float(value)
    return str(int(number)) if number.is_integer() else str(number)


def _short_time(value: str) -> str:
    value = re.sub(r"(上午|下午)(?=\d)", "", value)
    return value.replace("：", ":").strip()


def _build_points_rule(article_text: str, msg: ActivityMessage, points: str) -> str:
    """谁做什么才能拿积分——优先按角色抽取，没有分级就退回原文奖励。"""
    rules: List[str] = []
    for match in _ROLE_POINT_RE.finditer(article_text):
        rule = f"{match.group(1)}给{_fmt_num(match.group(2))}积分"
        if rule not in rules:
            rules.append(rule)
    if rules:
        return "，".join(rules[:4])

    generic = _GENERIC_POINT_RE.search(article_text)
    if generic:
        return f"观众{generic.group(1)}{_fmt_num(generic.group(2))}积分"
    if msg.points_type and msg.points_count is not None:
        return f"参加可得{msg.points_type}{_fmt_num(str(msg.points_count))}积分"
    if points != "无数据":
        return f"参加可得{points}"
    return "无数据"


def _activity_name(article: Article) -> str:
    """从标题里取干净的活动名，去掉【活动速递】、预告等包装词。"""
    title = _normalize_text(re.sub(r"^【[^】]+】", "", article.title or ""))
    title = re.sub(r"[!！。]+$", "", title)
    title = re.sub(r"(预告|速递|来袭|开启|报名通知)$", "", title)
    if len(title) > 28:
        match = re.search(r"([\u4e00-\u9fff]{2,20}(?:大赛|晚会|讲座|沙龙|活动|比赛|分享会|观影))", title)
        title = match.group(1) if match else title[:24]
        title = re.sub(r"^[年月日了的地和及]", "", title)
    return title


def _human_action(text: str) -> str:
    """用正常话说清「我要做什么」。"""
    has_scan = "扫码" in text or "二维码" in text
    if "观众" in text and has_scan:
        action = "观众扫码报名、到场观赛"
    elif has_scan:
        action = "扫码报名"
    elif "报名" in text:
        action = "点击报名链接填写信息"
    else:
        action = "按推文里的方式报名"
    if "上台表演" in text or "表演" in text:
        action += "；想上台表演的同学可报名表演"
    return action


def _human_reward(points_rule: str, other_rewards: str) -> str:
    """用正常话说清「满足什么条件能拿到什么分」。"""
    pieces: List[str] = []
    if points_rule and points_rule != "无数据":
        for segment in points_rule.split("，"):
            match = re.match(r"^(.+?)给([\d.]+)积分$", segment)
            if match:
                pieces.append(f"{match.group(1)}可获得{match.group(2)}积分")
                continue
            match = re.match(r"^(观众|参与者|参加者|工作人员|志愿者|主持人|评委)(.+?积分)$", segment)
            if match:
                pieces.append(f"{match.group(1)}可获得{match.group(2)}")
                continue
            if "参加可得" in segment:
                rest = segment.replace("参加可得", "")
                pieces.append(f"报名参加可获得{rest if rest.endswith('积分') else rest + '积分'}")
            else:
                pieces.append(segment)
    reward = "，".join(pieces)
    if other_rewards:
        reward += f"，另有{other_rewards}" if reward else f"可获得{other_rewards}"
    return reward or "积分规则未写明，以推文为准"


def _build_compact_content(article: Article, msg: ActivityMessage) -> str:
    """一句话说清：什么活动 + 在哪 + 干嘛。剔除宣传套话。"""
    pieces: List[str] = []
    title = _activity_name(article)
    if title:
        pieces.append(title)
    location = _LOCATION_RE.search(_normalize_text(article.text or ""))
    if location:
        pieces.append(location.group(1).strip())
    forms = [word for word in _FORM_WORDS if word in (article.text or "")]
    if forms:
        pieces.append("、".join(forms[:3]))
    for url in msg.form_urls or ([msg.form_url] if msg.form_url else []):
        pieces.append(f"报名问卷：{url}")
    if msg.article_url:
        pieces.append(f"原文链接：{msg.article_url}")
    if not pieces:
        sentences = _sentences(article.text or "")
        return sentences[0][:60] if sentences else "无数据"
    return "，".join(pieces)


def _build_readable_content(article: Article, msg: ActivityMessage,
                            points_rule: str, other_rewards: str) -> str:
    """活动内容的正常表述：做什么 + 满足什么条件能拿分。"""
    article_text = article.text or ""
    head = _activity_name(article) or "活动"
    location = _LOCATION_RE.search(_normalize_text(article_text))
    if location:
        head += f"（{location.group(1).strip()}）"
    forms = [word for word in _FORM_WORDS if word in article_text]
    if forms:
        head += "：" + "、".join(forms[:3])

    body = f"想参加的话，{_human_action(article_text)}；{_human_reward(points_rule, other_rewards)}。"
    content = (f"{head}。{body}" if head else body)[:200]
    return content or "无数据"


class RuleAnalyzer:
    """不依赖任何 API Key 的确定性抽取，用于演示和 LLM 失败时兜底。"""

    def analyze(self, msg: ActivityMessage, article: Article,
                form_article: Optional[Article] = None) -> AnalysisResult:
        article_text = article.text or ""
        form_text = form_article.text if form_article and form_article.ok else ""
        combined = article_text + "\n" + form_text

        capacity_match = re.search(r"招募人数[^\d]{0,8}(\d+)\s*人", article_text)
        capacity = int(capacity_match.group(1)) if capacity_match else msg.capacity

        reward_match = re.search(r"(校级品牌活动加分|公假单?|[^\n。；]{0,12}加分)", article_text)
        other_rewards = reward_match.group(1).strip() if reward_match else ""

        recommendation = (msg.star_level or 0) * 2
        points = _find_points(article_text, msg)
        points_rule = _build_points_rule(article_text, msg, points)
        result = AnalysisResult(
            activity_time=_short_time(_find_activity_time(article_text, msg)),
            registration_time=_find_registration_time(combined),
            points=points,
            points_rule=points_rule,
            category=_detect_category(article_text),
            recommendation=recommendation,
            content=_build_readable_content(article, msg, points_rule, other_rewards),
            form_url=msg.form_url or "",
            form_urls=list(msg.form_urls),
            article_url=msg.article_url or "",
            engine="rule",
        )
        result.extras = {
            "capacity": capacity,
            "other_rewards": other_rewards,
            "article_title": article.title,
            "brief": _build_compact_content(article, msg),
            "evidence": " | ".join(_sentences(article_text)[:2]),
        }
        if msg.star_level is None:
            result.warnings.append("消息中未识别推荐星级，推荐程度记为 0")
        if not article.ok:
            result.warnings.append("推文正文读取失败，结果仅基于消息字段")
        return result


# --------------------------------------------------------------------------- #
# LLM 分析
# --------------------------------------------------------------------------- #

class LLMAnalyzer:
    """OpenAI 兼容接口（DeepSeek / 通义 / Moonshot / OpenAI 均可）。"""

    def __init__(self, settings: Settings):
        self.settings = settings

    def analyze(self, msg: ActivityMessage, article: Article,
                form_article: Optional[Article] = None) -> AnalysisResult:
        form_text = form_article.text if form_article and form_article.ok else ""
        user_payload = {
            "群消息原文": msg.raw,
            "群消息字段": msg.as_dict(),
            "推文标题": article.title,
            "推文发布时间": article.publish_time,
            "推文正文": (article.text or "")[:min(self.settings.max_article_chars, LLM_MAX_CHARS)],
            "报名页正文": form_text[:LLM_FORM_MAX_CHARS],
        }
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ]
        body: Dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": LLM_MAX_TOKENS,
        }
        if _is_qwen(self.settings):
            body["enable_thinking"] = False  # Qwen 关思考链，录入首字更快
        else:
            body["response_format"] = {"type": "json_object"}
        headers = {
            "Authorization": f"Bearer {self.settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        endpoint = f"{self.settings.llm_base_url}/chat/completions"
        try:
            response = requests.post(endpoint, headers=headers, json=body, timeout=(10, 60))
            if response.status_code != 200 and "response_format" in body:
                # 少数兼容接口不支持 response_format，去掉后只重试一次
                body.pop("response_format", None)
                response = requests.post(endpoint, headers=headers, json=body, timeout=(10, 60))
            response.raise_for_status()
            raw = response.json()["choices"][0]["message"]["content"]
            data = json.loads(re.sub(r"^```json|```$", "", raw.strip(), flags=re.I))
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"LLM 调用失败：{type(exc).__name__}: {exc}") from exc

        try:
            score = int(data.get("recommendation", 0))
        except (TypeError, ValueError):
            score = 0
        score = max(0, min(10, score))
        extras = data.get("extras") if isinstance(data.get("extras"), dict) else {}
        brief = _build_compact_content(article, msg)
        extras.setdefault("brief", brief)
        content = _clean(data.get("content"))
        return AnalysisResult(
            activity_time=_short_time(_clean(data.get("activity_time"))),
            registration_time=_clean(data.get("registration_time")),
            points=_clean(data.get("points")),
            points_rule=_clean(data.get("points_rule")),
            category=_clean(data.get("category")) if data.get("category") else _detect_category(article.text or ""),
            recommendation=score,
            content=content,
            form_url=msg.form_url or "",
            form_urls=list(msg.form_urls),
            article_url=msg.article_url or "",
            extras=extras,
            engine="llm",
        )
