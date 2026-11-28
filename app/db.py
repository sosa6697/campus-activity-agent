"""SQLite 数据层：WAL 模式，支持多进程并发；首次启动自动迁移旧 JSON 数据。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS activities (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    publish_time TEXT,
    title TEXT,
    category TEXT,
    score INTEGER,
    time TEXT,
    activity_time TEXT,
    registration_time TEXT,
    points TEXT,
    points_rule TEXT,
    content TEXT,
    output TEXT,
    links_json TEXT,
    engine TEXT,
    source TEXT,
    warnings_json TEXT,
    article_text TEXT,
    form_text TEXT
);
CREATE INDEX IF NOT EXISTS idx_activities_created ON activities(created_at DESC);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS profiles (
    user_id TEXT PRIMARY KEY,
    sixiang REAL NOT NULL DEFAULT 0,
    shehui REAL NOT NULL DEFAULT 0,
    zhiyuan REAL NOT NULL DEFAULT 0,
    chuangxin REAL NOT NULL DEFAULT 0,
    laodong REAL NOT NULL DEFAULT 0,
    wenti REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS analyses (
    user_id TEXT NOT NULL,
    activity_id TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, activity_id),
    FOREIGN KEY(user_id) REFERENCES users(id),
    FOREIGN KEY(activity_id) REFERENCES activities(id)
);

CREATE TABLE IF NOT EXISTS favorites (
    user_id TEXT NOT NULL,
    activity_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, activity_id),
    FOREIGN KEY(user_id) REFERENCES users(id),
    FOREIGN KEY(activity_id) REFERENCES activities(id)
);
CREATE INDEX IF NOT EXISTS idx_favorites_user ON favorites(user_id);

CREATE TABLE IF NOT EXISTS signups (
    user_id TEXT NOT NULL,
    activity_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, activity_id),
    FOREIGN KEY(user_id) REFERENCES users(id),
    FOREIGN KEY(activity_id) REFERENCES activities(id)
);
CREATE INDEX IF NOT EXISTS idx_signups_user ON signups(user_id);
"""

ACTIVITY_COLUMNS = (
    "id", "created_at", "publish_time", "title", "category", "score", "time",
    "activity_time", "registration_time", "points", "points_rule", "content",
    "output", "engine", "source",
)


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def init_db(db_path: str, legacy_json: Optional[str] = None) -> None:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    first_run = not path.exists()
    conn = connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")  # 多进程并发读写
        conn.executescript(SCHEMA)
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(activities)")}
        for column in ("article_text", "form_text"):
            if column not in existing:
                conn.execute(f"ALTER TABLE activities ADD COLUMN {column} TEXT")
        user_columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        if "role" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
        conn.commit()
        if first_run and legacy_json and Path(legacy_json).is_file():
            _migrate_legacy(conn, legacy_json)
    finally:
        conn.close()


def _migrate_legacy(conn: sqlite3.Connection, legacy_json: str) -> None:
    try:
        rows = json.loads(Path(legacy_json).read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return
    for item in rows:
        conn.execute(
            """INSERT OR IGNORE INTO activities
               (id, created_at, publish_time, title, category, score, time,
                activity_time, registration_time, points, points_rule, content,
                output, links_json, engine, source, warnings_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                item.get("id"), item.get("created_at"), item.get("publish_time", ""),
                item.get("title"), item.get("category"), item.get("score"),
                item.get("time"), item.get("activity_time"), item.get("registration_time"),
                item.get("points"), item.get("points_rule"), item.get("content"),
                item.get("output"), json.dumps(item.get("links", {}), ensure_ascii=False),
                item.get("engine"), item.get("source"),
                json.dumps(item.get("warnings", []), ensure_ascii=False),
            ),
        )
    conn.commit()
