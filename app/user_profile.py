from __future__ import annotations

import jieba

from app.database import db, now_iso


def extract_profile_keywords(text: str, extra_terms: list[str] | None = None, limit: int = 8) -> list[str]:
    keywords: list[str] = []
    for term in extra_terms or []:
        if isinstance(term, dict):
            raw = str(term.get("term", ""))
        else:
            raw = str(term)
        cleaned = raw.strip()
        if cleaned and cleaned not in keywords:
            keywords.append(cleaned)
    for token in jieba.lcut(text or ""):
        cleaned = token.strip()
        if len(cleaned) >= 2 and cleaned not in keywords:
            keywords.append(cleaned)
        if len(keywords) >= limit:
            break
    return keywords[:limit]


def update_user_profile(user_id: int | None, keywords: list[str], delta: float = 1.0) -> None:
    if not user_id:
        return
    cleaned = [keyword.strip() for keyword in keywords if keyword and keyword.strip()]
    if not cleaned:
        return
    with db() as conn:
        for keyword in cleaned:
            row = conn.execute(
                "SELECT weight FROM user_profiles WHERE user_id = ? AND keyword = ?",
                (user_id, keyword),
            ).fetchone()
            if row:
                new_weight = min(float(row["weight"]) + delta, 20.0)
                conn.execute(
                    "UPDATE user_profiles SET weight = ?, updated_at = ? WHERE user_id = ? AND keyword = ?",
                    (new_weight, now_iso(), user_id, keyword),
                )
            else:
                conn.execute(
                    "INSERT INTO user_profiles(user_id, keyword, weight, updated_at) VALUES (?, ?, ?, ?)",
                    (user_id, keyword, delta, now_iso()),
                )


def get_user_profile(user_id: int | None, limit: int = 30) -> dict[str, float]:
    if not user_id:
        return {}
    with db() as conn:
        rows = conn.execute(
            "SELECT keyword, weight FROM user_profiles WHERE user_id = ? ORDER BY weight DESC, updated_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return {row["keyword"]: float(row["weight"]) for row in rows}


def top_user_profile_rows(user_id: int, limit: int = 20):
    with db() as conn:
        return conn.execute(
            "SELECT keyword, weight, updated_at FROM user_profiles WHERE user_id = ? ORDER BY weight DESC, updated_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
