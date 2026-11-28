"""活动状态：按原始报名时间 / 活动时间实时计算，供看板筛选使用。"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

# 给前端展示的稳定 key 与名称
STATUS_OPTIONS: List[Tuple[str, str]] = [
    ("not_started", "未开始报名的活动"),
    ("starting_soon", "即将开始的活动（已过报名时间15min）"),
    ("registering", "正在报名的活动"),
    ("no_registration", "无报名时间数据的活动"),
    ("past_activity", "已过活动时间的活动（3天内）"),
]

STATUS_LABELS = dict(STATUS_OPTIONS)
STATUS_LABELS["expired_old"] = "已过活动时间（超过3天）"

_GRACE = timedelta(minutes=15)
_KEEP_PAST = timedelta(days=3)

_PATTERNS = [
    re.compile(r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日[^\d]{0,10}(\d{1,2})\s*[:：]\s*(\d{2})"),
    re.compile(r"(\d{1,2})\s*月\s*(\d{1,2})\s*日[^\d]{0,10}(\d{1,2})\s*[:：]\s*(\d{2})"),
    re.compile(r"(20\d{2})-(\d{1,2})-(\d{1,2})[ T](\d{1,2}):(\d{2})"),
]


def _parse_all(text: str, now: datetime) -> List[datetime]:
    if not text or "无数据" in text:
        return []
    found: List[datetime] = []
    for pattern in _PATTERNS:
        for match in pattern.finditer(text):
            nums = [int(part) for part in match.groups()]
            if len(nums) == 5:
                year, month, day, hour, minute = nums
            else:
                year, month, day, hour, minute = now.year, nums[0], nums[1], nums[2], nums[3]
            try:
                found.append(datetime(year, month, day, hour, minute))
            except ValueError:
                continue
    return sorted(set(found))


def _registration_window(text: str, now: datetime) -> Tuple[Optional[datetime], Optional[datetime], bool]:
    times = _parse_all(text, now)
    if not times:
        return None, None, False
    if len(times) > 1:
        return times[0], times[-1], True
    point = times[0]
    if any(word in text for word in ("起", "开始")) and not any(word in text for word in ("截止", "结束", "前")):
        return point, None, True
    return None, point, True  # 单个时间默认当作报名截止


def classify(item: Dict[str, Any], now: Optional[datetime] = None) -> str:
    now = now or datetime.now()
    activity_times = _parse_all(str(item.get("activity_time", "")), now)
    if activity_times:
        activity_at = activity_times[0]
        if activity_at < now:
            return "past_activity" if now - activity_at <= _KEEP_PAST else "expired_old"

    start, end, has_registration = _registration_window(str(item.get("registration_time", "")), now)
    if not has_registration:
        return "no_registration"

    if end:
        if end >= now - _GRACE:  # 报名未截止，或刚过截止 15 分钟内
            if start and start > now:
                return "not_started"
            return "registering"
        return "starting_soon"  # 已过报名时间 15 分钟，活动还没开始

    if start and start > now:
        return "not_started"
    return "registering"


def enrich(item: Dict[str, Any], now: Optional[datetime] = None) -> Dict[str, Any]:
    status = classify(item, now)
    return {**item, "status": status, "status_label": STATUS_LABELS.get(status, "未知")}


def options() -> List[Dict[str, str]]:
    return [{"key": key, "label": label} for key, label in STATUS_OPTIONS]
