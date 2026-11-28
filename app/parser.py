"""把群里的半结构化活动消息解析成结构化字段。

设计原则：宁可少认，不可错认。识别失败的字段交给后续章节（推文正文）补齐。
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from .models import ActivityMessage

_URL_RE = re.compile(r"https?://[^\s，,；;、）)\]】\"']+")
_STAR_RE = re.compile(r"[⭐🌟✯★]")
_COUNT_RE = re.compile(r"(\d+)")
_TIME_MARKERS = ("开始时间", "活动时间")

# 标签按优先级排列：先认「原文xxx」，再兼容旧的简写
_ARTICLE_LABELS = ("原文推文链接", "推文链接", "原文链接")
_FORM_LABELS = ("原文报名问卷", "报名问卷", "报名链接", "报名表单")
_FIELD_KEYWORDS = (
    "积分类型", "数量", "推荐等级", "推荐", "活动人数", "人数", "招募人数",
    "原文推文链接", "推文链接", "原文链接", "原文报名问卷", "报名问卷",
    "报名链接", "报名表单", "开始时间", "活动时间", "报名时间",
)
_FORM_HOSTS = ("jsj.top", "wj.qq.com", "docs.qq.com", "form")


def _value_after_colon(line: str) -> str:
    """取中文/英文冒号后的值，兼容 '：:' 混用。"""
    parts = re.split(r"[：:]", line, maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def _all_urls(line: str) -> List[str]:
    """取一行里出现的所有 URL，按出现顺序返回。"""
    return [match.group(0).rstrip("。.") for match in _URL_RE.finditer(line)]


def _first_url(line: str) -> Optional[str]:
    urls = _all_urls(line)
    return urls[0] if urls else None


def _dedupe(urls: List[str]) -> List[str]:
    seen = set()
    result: List[str] = []
    for url in urls:
        url = (url or "").strip().rstrip("。.")
        if url and url not in seen:
            seen.add(url)
            result.append(url)
    return result


def _has_label(line: str, labels: Tuple[str, ...]) -> bool:
    return any(label in line for label in labels)


def _find_line(lines: List[str], *keywords: str) -> Tuple[Optional[str], str]:
    for line in lines:
        if any(key in line for key in keywords):
            return line, line
    return None, ""


def parse_message(raw: str) -> ActivityMessage:
    """解析一条活动转发消息。

    链接规则：
    - 「原文推文链接 / 推文链接」后面只取第一条链接；
    - 「原文报名问卷 / 报名问卷」后面（直到下一个字段之前）的所有链接都算报名问卷。

    兼容旧样例：
        积分类型： 文体积分✅ 数量： 1
        推荐等级： ⭐️⭐️
        活动人数： 150
        推文链接：👉https://mp.weixin.qq.com/s/xxxx
        报名问卷： https://jsj.top/f/xxxx
        开始时间： -
    """
    msg = ActivityMessage(raw=raw)
    lines = [line.strip() for line in raw.splitlines() if line.strip()]

    # 积分类型：把同一行的“数量：N”切掉，再去掉结尾的对勾/星号装饰
    points_line, _ = _find_line(lines, "积分类型")
    if points_line:
        value = _value_after_colon(points_line)
        value = re.split(r"数量", value, maxsplit=1)[0]
        value = value.strip(" ✅✔️⭐️*：-—")
        msg.points_type = value or None

    count_line, _ = _find_line(lines, "数量")
    if count_line:
        match = _COUNT_RE.search(_value_after_colon(count_line) or count_line)
        if match:
            msg.points_count = int(match.group(1))

    star_line, _ = _find_line(lines, "推荐等级", "推荐")
    if star_line:
        stars = _STAR_RE.findall(star_line)
        if stars:
            msg.star_level = len(stars)
        else:  # 兼容 "推荐等级：4/5" 这类写法
            match = re.search(r"(\d+)\s*/\s*5", star_line)
            if match:
                msg.star_level = int(match.group(1))

    capacity_line, _ = _find_line(lines, "活动人数", "人数", "招募人数")
    if capacity_line:
        match = _COUNT_RE.search(_value_after_colon(capacity_line) or capacity_line)
        if match:
            msg.capacity = int(match.group(1))

    # 1) 按标签精确提取：推文一条，问卷可多条
    labeled_article: Optional[str] = None
    labeled_forms: List[str] = []
    ignored_urls: List[str] = []
    in_form_section = False
    for line in lines:
        if _has_label(line, _ARTICLE_LABELS):
            urls = _all_urls(line)
            if urls and not labeled_article:
                labeled_article = urls[0]  # 推文只认第一条
            ignored_urls.extend(urls)      # 同行的多余链接不归到问卷
            in_form_section = False
            continue
        if _has_label(line, _FORM_LABELS):
            labeled_forms.extend(_all_urls(line))
            in_form_section = True
            continue
        if in_form_section:
            if any(key in line for key in _FIELD_KEYWORDS):
                in_form_section = False  # 下一条字段开始，问卷区结束
            else:
                labeled_forms.extend(_all_urls(line))

    article_url = labeled_article
    form_urls = _dedupe([url for url in labeled_forms if url != article_url])
    assigned = set(form_urls) | set(ignored_urls)
    if article_url:
        assigned.add(article_url)

    # 2) 标签缺失时的兜底：公众号链接当推文，问卷域名的链接当问卷
    for line in lines:
        for url in _all_urls(line):
            if url in assigned:
                continue
            if "mp.weixin.qq.com" in url and not article_url:
                article_url = url
                assigned.add(url)
            elif any(host in url for host in _FORM_HOSTS):
                form_urls.append(url)
                assigned.add(url)

    # 3) 剩下的未分类链接：第一条补推文，其余都归到问卷
    for line in lines:
        for url in _all_urls(line):
            if url in assigned:
                continue
            if not article_url:
                article_url = url
            else:
                form_urls.append(url)
            assigned.add(url)

    msg.article_url = article_url
    msg.form_urls = form_urls
    # form_url 保留兼容：单条时就是原 URL，多条时用换行拼接，旧调用方仍可用
    msg.form_url = "\n".join(form_urls) if form_urls else None

    start_line, _ = _find_line(lines, *_TIME_MARKERS)
    if start_line:
        value = _value_after_colon(start_line).strip(" ✅✔️⭐️：-—")
        msg.start_time_hint = value if value and value not in ("-", "--", "无") else None

    return msg
