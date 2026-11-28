"""看板数据层：SQLite 持久化，WAL 模式支持多进程；看板只读，不提供删除接口。"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from .db import connect, init_db


def display_time(value: str) -> str:
    """把 2026年11月27日13:00 压成 11月27日 13:00。"""
    match = re.search(r"(\d{1,2})月(\d{1,2})日[^\d]{0,6}(\d{1,2}:\d{2})", value or "")
    if match:
        return f"{match.group(1)}月{match.group(2)}日 {match.group(3)}"
    match = re.search(r"(\d{1,2})月(\d{1,2})日", value or "")
    if match:
        return f"{match.group(1)}月{match.group(2)}日"
    return value or "无数据"


def _row_to_dict(row: Any) -> Dict[str, Any]:
    data = dict(row)
    data["links"] = json.loads(data.pop("links_json") or "{}")
    data["warnings"] = json.loads(data.pop("warnings_json") or "[]")
    return data


class ActivityStore:
    def __init__(self, db_path: str, legacy_json: Optional[str] = None):
        self.db_path = db_path
        init_db(db_path, legacy_json)

    def add(self, result: Any) -> Dict[str, Any]:
        analysis = result.analysis
        item = {
            "id": uuid.uuid4().hex[:8],
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "publish_time": result.article.publish_time or "",
            "title": result.article.title or analysis.extras.get("article_title") or "未命名活动",
            "category": analysis.category or "其他",
            "score": analysis.recommendation,
            "time": display_time(analysis.activity_time),
            "activity_time": analysis.activity_time,
            "registration_time": analysis.registration_time,
            "points": analysis.points,
            "points_rule": analysis.points_rule,
            "content": analysis.content,
            "output": result.output,
            "links": {
                "报名问卷": analysis.form_url,
                "报名问卷列表": list(analysis.form_urls),
                "原文链接": analysis.article_url,
            },
            "engine": analysis.engine,
            "source": result.article.source,
            "warnings": list(result.warnings),
            "article_text": result.article.text or "",
            "form_text": (result.form_article.text if result.form_article else "") or "",
        }
        conn = connect(self.db_path)
        try:
            conn.execute(
                """INSERT OR REPLACE INTO activities
                   (id, created_at, publish_time, title, category, score, time,
                    activity_time, registration_time, points, points_rule, content,
                    output, links_json, engine, source, warnings_json, article_text, form_text)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    item["id"], item["created_at"], item["publish_time"], item["title"],
                    item["category"], item["score"], item["time"], item["activity_time"],
                    item["registration_time"], item["points"], item["points_rule"],
                    item["content"], item["output"],
                    json.dumps(item["links"], ensure_ascii=False), item["engine"],
                    item["source"], json.dumps(item["warnings"], ensure_ascii=False),
                    item["article_text"], item["form_text"],
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return item

    def list(self) -> List[Dict[str, Any]]:
        conn = connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM activities ORDER BY created_at DESC, rowid DESC"
            ).fetchall()
            return [_row_to_dict(row) for row in rows]
        finally:
            conn.close()

    def get(self, item_id: str) -> Optional[Dict[str, Any]]:
        conn = connect(self.db_path)
        try:
            row = conn.execute("SELECT * FROM activities WHERE id = ?", (item_id,)).fetchone()
            return _row_to_dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def _norm_url(value: str) -> str:
        return (value or "").strip().rstrip("/").lower()

    @staticmethod
    def _url_list(value: Any) -> List[str]:
        """兼容单条字符串、换行拼接字符串和列表。"""
        if isinstance(value, (list, tuple)):
            raw = list(value)
        else:
            raw = re.split(r"[\n,，;；]+", value or "")
        return [item.strip() for item in raw if item and item.strip()]

    def find_duplicate(self, *, title: str = "", activity_time: str = "",
                       article_url: str = "", form_url: str = "") -> Optional[Dict[str, Any]]:
        """查重优先级：原文链接 > 任一问卷链接 > 标题+活动时间。"""
        article_urls = {self._norm_url(url) for url in self._url_list(article_url)}
        form_urls = {self._norm_url(url) for url in self._url_list(form_url)}
        title = (title or "").strip()
        for item in self.list():
            links = item.get("links") or {}
            stored_article = self._norm_url(links.get("原文链接") or "")
            if stored_article and stored_article in article_urls:
                return item
            stored_forms = {self._norm_url(url) for url in self._url_list(links.get("报名问卷"))}
            if stored_forms & form_urls:
                return item
            if (title and activity_time
                    and (item.get("title") or "").strip() == title
                    and item.get("activity_time") == activity_time):
                return item
        return None

    def delete(self, item_id: str) -> bool:
        """删除活动，并在同一事务里清掉用户对它的分析/收藏/报名标记。

        analyses / favorites / signups 都有指向 activities 的外键，
        直接删父行会触发 FOREIGN KEY constraint failed。
        """
        conn = connect(self.db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            exists = conn.execute(
                "SELECT 1 FROM activities WHERE id = ?", (item_id,)
            ).fetchone()
            if not exists:
                conn.rollback()
                return False
            for table in ("analyses", "favorites", "signups"):
                conn.execute(f"DELETE FROM {table} WHERE activity_id = ?", (item_id,))
            conn.execute("DELETE FROM activities WHERE id = ?", (item_id,))
            conn.commit()
            return True
        except sqlite3.Error:
            conn.rollback()
            raise
        finally:
            conn.close()
