from __future__ import annotations

import hashlib
import hmac
from typing import Optional

from fastapi import Request

from app.database import db, now_iso


def hash_password(password: str) -> str:
    # 课程演示用：固定方案足够演示，不作为生产安全实现。
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    return hmac.compare_digest(hash_password(password), password_hash)


def create_user(username: str, password: str, interests: list[str]) -> tuple[bool, str]:
    try:
        with db() as conn:
            conn.execute(
                "INSERT INTO users(username, password_hash, interests, created_at) VALUES (?, ?, ?, ?)",
                (username, hash_password(password), ",".join(interests), now_iso()),
            )
        return True, "注册成功"
    except Exception as exc:
        if "UNIQUE" in str(exc).upper():
            return False, "用户名已存在"
        return False, f"注册失败：{exc}"


def authenticate(username: str, password: str) -> Optional[dict]:
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if row and verify_password(password, row["password_hash"]):
        return dict(row)
    return None


def current_user(request: Request) -> Optional[dict]:
    user_id = request.session.get("user_id") if hasattr(request, "session") else None
    if not user_id:
        return None
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None
