"""简单但规范的用户系统：PBKDF2 密码哈希 + 服务端 session token。"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from .db import connect

ITERATIONS = 200_000
SESSION_DAYS = int(os.getenv("SESSION_DAYS", "7"))


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def _initial_admins() -> set:
    return {name.strip() for name in os.getenv("INITIAL_ADMINS", "").split(",") if name.strip()}


def create_user(db_path: str, username: str, password: str,
                role: Optional[str] = None) -> Dict[str, Any]:
    username = username.strip()
    if len(username) < 2 or len(username) > 32:
        raise ValueError("用户名长度需在 2-32 字符之间")
    if len(password) < 6:
        raise ValueError("密码至少 6 位")
    resolved_role = role or ("admin" if username in _initial_admins() else "user")
    if resolved_role not in ("user", "admin"):
        raise ValueError("角色只能是 user 或 admin")
    user = {
        "id": uuid.uuid4().hex[:12],
        "username": username,
        "password_hash": hash_password(password),
        "role": resolved_role,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    conn = connect(db_path)
    try:
        conn.execute(
            "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?,?,?,?,?)",
            (user["id"], user["username"], user["password_hash"], user["role"], user["created_at"]),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        raise ValueError("用户名已存在") from exc
    finally:
        conn.close()
    return {"id": user["id"], "username": user["username"], "role": user["role"]}


def authenticate(db_path: str, username: str, password: str) -> Optional[str]:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None
        token = secrets.token_urlsafe(32)
        now = datetime.now()
        conn.execute(
            "INSERT INTO sessions (token, user_id, expires_at, created_at) VALUES (?,?,?,?)",
            (
                token, row["id"],
                (now + timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds"),
                now.isoformat(timespec="seconds"),
            ),
        )
        conn.commit()
        return token
    finally:
        conn.close()


def user_by_token(db_path: str, token: Optional[str]) -> Optional[Dict[str, str]]:
    if not token:
        return None
    conn = connect(db_path)
    try:
        row = conn.execute(
            """SELECT u.id, u.username, u.role, s.expires_at
               FROM sessions s JOIN users u ON u.id = s.user_id
               WHERE s.token = ?""",
            (token,),
        ).fetchone()
        if not row:
            return None
        if datetime.fromisoformat(row["expires_at"]) < datetime.now():
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
            return None
        return {"id": row["id"], "username": row["username"], "role": row["role"] or "user"}
    finally:
        conn.close()


def set_role(db_path: str, username: str, role: str) -> bool:
    if role not in ("user", "admin"):
        raise ValueError("角色只能是 user 或 admin")
    conn = connect(db_path)
    try:
        cur = conn.execute("UPDATE users SET role = ? WHERE username = ?", (role, username.strip()))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def change_password(db_path: str, user_id: str, old_password: str, new_password: str) -> bool:
    if len(new_password) < 6:
        raise ValueError("新密码至少 6 位")
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if not row or not verify_password(old_password, row["password_hash"]):
            return False
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(new_password), user_id),
        )
        conn.commit()
        return True
    finally:
        conn.close()


def logout(db_path: str, token: Optional[str]) -> None:
    if not token:
        return
    conn = connect(db_path)
    try:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
    finally:
        conn.close()
