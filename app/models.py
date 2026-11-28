"""项目内的数据载体，保持轻量，不引入额外框架。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ActivityMessage:
    """群里转发的半结构化活动消息（发布方提供的原始字段）。"""

    raw: str = ""
    points_type: Optional[str] = None
    points_count: Optional[int] = None
    star_level: Optional[int] = None          # 发布方给的星数
    capacity: Optional[int] = None            # 发布方给的人数
    article_url: Optional[str] = None         # 公众号推文链接，只取一条
    form_url: Optional[str] = None            # 兼容字段：单条是原 URL，多条用换行拼接
    form_urls: List[str] = field(default_factory=list)  # 报名问卷，可多条
    start_time_hint: Optional[str] = None     # 消息里的“开始时间”，常为 "-"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "points_type": self.points_type,
            "points_count": self.points_count,
            "star_level": self.star_level,
            "capacity": self.capacity,
            "article_url": self.article_url,
            "form_url": self.form_url,
            "form_urls": self.form_urls,
            "start_time_hint": self.start_time_hint,
        }


@dataclass
class Article:
    """一次网页/公众号读取的结果。"""

    url: str
    title: str = ""
    publish_time: str = ""
    text: str = ""
    source: str = ""            # mcp / http-fallback
    ok: bool = False
    error: str = ""


@dataclass
class AnalysisResult:
    """分析结果，字段对应固定输出模板。"""

    activity_time: str = "无数据"
    registration_time: str = "无数据"
    points: str = "无数据"
    points_rule: str = "无数据"   # 简洁版：谁做什么才能拿到多少积分
    category: str = "其他"        # Agent 生成：观众 / 志愿者 / 表演 / 讲座 等
    recommendation: int = 0
    content: str = "无数据"
    form_url: str = ""            # 兼容字段：单条是原 URL，多条用换行拼接
    form_urls: List[str] = field(default_factory=list)  # 报名问卷，可多条
    article_url: str = ""         # 公众号原文链接，只取一条
    # 以下为结构化留档，供后续扩展（个性化打分、飞书卡片等）使用，不进入当前固定模板
    extras: Dict[str, Any] = field(default_factory=dict)
    engine: str = ""            # llm / rule
    warnings: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "活动时间": self.activity_time,
            "报名时间": self.registration_time,
            "积分类型及数量": self.points,
            "获得积分要求": self.points_rule,
            "活动分类": self.category,
            "推荐程度": self.recommendation,
            "活动内容": self.content,
            "报名问卷": self.form_url,
            "报名问卷列表": self.form_urls,
            "原文链接": self.article_url,
            "_meta": {
                "engine": self.engine,
                "extras": self.extras,
                "warnings": self.warnings,
            },
        }
