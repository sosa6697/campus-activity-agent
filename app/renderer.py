"""输出模板：full 为默认（5 行正文 + 链接各一行），compact 为极简备选。"""

from __future__ import annotations

from .models import AnalysisResult

COMPACT_TEMPLATE = (
    "时间：{activity_time}\n"
    "活动内容：{content}\n"
    "获得积分要求：{points_rule}"
)

FULL_TEMPLATE = (
    "活动时间：{activity_time}\n"
    "报名时间：{registration_time}\n"
    "积分类型及数量：{points}\n"
    "推荐程度 {recommendation}/10\n"
    "活动内容：{content}"
)


def render(result: AnalysisResult, output_format: str = "full") -> str:
    """output_format: 'full'（默认）或 'compact'。

    full 模式下，报名问卷与原文链接各自单独一行，链接保持原始 URL，
    前端渲染成 <a> 时直接用这个值做 href。
    """
    if output_format == "full":
        lines = FULL_TEMPLATE.format(
            activity_time=result.activity_time or "无数据",
            registration_time=result.registration_time or "无数据",
            points=result.points or "无数据",
            recommendation=result.recommendation,
            content=result.content or "无数据",
        ).splitlines()
        form_urls = result.form_urls or ([result.form_url] if result.form_url else [])
        for url in form_urls:
            lines.append(f"报名问卷：{url}")
        if result.article_url:
            lines.append(f"原文链接：{result.article_url}")
        return "\n".join(lines)
    return COMPACT_TEMPLATE.format(
        activity_time=result.activity_time or "无数据",
        content=result.extras.get("brief") or result.content or "无数据",
        points_rule=result.points_rule or "无数据",
    )
