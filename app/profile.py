"""用户积分档案 + 个性化推荐打分。六个模块及目标分来自学校积分要求。"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Tuple

from .db import connect

# (数据库字段, 展示名, 目标分) —— 总分 100
MODULES: List[Tuple[str, str, float]] = [
    ("sixiang", "思想成长", 27.0),
    ("shehui", "社会实践", 26.0),
    ("zhiyuan", "志愿服务", 12.0),
    ("chuangxin", "创新实践", 18.0),
    ("laodong", "劳动实践", 12.0),
    ("wenti", "文体活动", 5.0),
]

MODULE_KEYS = {key for key, _, _ in MODULES}
QUERY_URL = "https://authserver.suibe.edu.cn/esc-sso/login/page"
QUERY_HINT = "登录后搜索「学生素质能力拓展平台」即可查询"


def empty_profile() -> Dict[str, Any]:
    profile: Dict[str, Any] = {key: 0.0 for key, _, _ in MODULES}
    profile["updated_at"] = ""
    return profile


def get_profile(db_path: str, user_id: str) -> Dict[str, Any]:
    conn = connect(db_path)
    try:
        row = conn.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
    finally:
        conn.close()
    if not row:
        return empty_profile()
    data = dict(row)
    data.pop("user_id", None)
    return data


def save_profile(db_path: str, user_id: str, values: Dict[str, Any]) -> Dict[str, Any]:
    clean: Dict[str, float] = {}
    for key, _, _ in MODULES:
        raw = values.get(key, 0)
        try:
            number = float(raw)
        except (TypeError, ValueError):
            raise ValueError(f"{key} 不是有效数字")
        if number < 0 or number > 100:
            raise ValueError("积分需在 0-100 之间")
        clean[key] = round(number, 2)  # 精确到小数点后 2 位
    now = datetime.now().isoformat(timespec="seconds")
    conn = connect(db_path)
    try:
        conn.execute(
            """INSERT INTO profiles (user_id, sixiang, shehui, zhiyuan, chuangxin,
                                    laodong, wenti, updated_at)
               VALUES (?,?,?,?,?,?,?,?)
               ON CONFLICT(user_id) DO UPDATE SET
                 sixiang=excluded.sixiang, shehui=excluded.shehui,
                 zhiyuan=excluded.zhiyuan, chuangxin=excluded.chuangxin,
                 laodong=excluded.laodong, wenti=excluded.wenti,
                 updated_at=excluded.updated_at""",
            (user_id, *[clean[key] for key, _, _ in MODULES], now),
        )
        conn.commit()
    finally:
        conn.close()
    return {**clean, "updated_at": now}


def classify_activity(item: Dict[str, Any]) -> str:
    """判断这条活动属于哪个积分模块。"""
    text = " ".join(str(item.get(k, "")) for k in ("points", "category", "title", "content", "points_rule"))
    keywords = {
        "wenti": ("文体", "表演", "观众", "比赛", "大赛", "晚会", "讲座", "沙龙"),
        "zhiyuan": ("志愿", "志愿者", "公益"),
        "chuangxin": ("创新", "竞赛", "科研", "创业"),
        "laodong": ("劳动", "实践", "劳育"),
        "shehui": ("社会实践", "调研", "企业"),
        "sixiang": ("思想", "党建", "思政", "主题教育"),
    }
    for key, words in keywords.items():
        if any(word in text for word in words):
            return key
    return "wenti"


def module_info(item: Dict[str, Any]) -> Dict[str, Any]:
    """给活动附带它属于哪个积分模块、能拿几分，供详情展示。"""
    module = classify_activity(item)
    label = next(name for key, name, _ in MODULES if key == module)
    return {
        "module": module,
        "module_label": label,
        "activity_points": _points_count(str(item.get("points", ""))),
    }


def _points_count(text: str) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)", text or "")
    return float(match.group(1)) if match else 1.0


def personalize(item: Dict[str, Any], profile: Dict[str, Any]) -> Dict[str, Any]:
    """保留原始星级分，叠加个人积分缺口权重，给出可解释的个人推荐指数。"""
    base = float(item.get("score") or 0)
    module = classify_activity(item)
    label = next(name for key, name, _ in MODULES if key == module)
    target = next(target for key, _, target in MODULES if key == module)
    current = float(profile.get(module) or 0)
    gap_ratio = max(0.0, min(1.0, 1 - current / target))
    count = _points_count(str(item.get("points", "")))
    boost = round(min(4.0, gap_ratio * min(max(count, 0.5), 2.0) * 2.0), 2)
    index = round(min(10.0, base + boost), 2)
    reason = (
        f"{label}已有 {current:.2f}/{target:.0f}，缺口 {gap_ratio * 100:.0f}%，"
        f"本活动可加 {count:g} 分，加 {boost:.2f} 分"
    )
    return {
        **item,
        "base_score": base,
        "personal_index": index,
        "boost": boost,
        "module": module,
        "module_label": label,
        "reason": reason,
    }
