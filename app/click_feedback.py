from __future__ import annotations

from app.database import db, now_iso
from app.user_profile import extract_profile_keywords, update_user_profile


def record_click(user_id: int | None, query: str, clicked_url: str, rank_position: int | None = None, title: str = "") -> None:
    with db() as conn:
        conn.execute(
            """
            INSERT INTO click_logs(user_id, url, title, query, clicked_url, rank_position, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, clicked_url, title, query, clicked_url, rank_position, now_iso()),
        )
    if user_id:
        update_user_profile(user_id, extract_profile_keywords(" ".join([query, title, clicked_url]), limit=8), delta=0.8)


def click_prior_scores(urls: list[str]) -> dict[str, float]:
    if not urls:
        return {}
    placeholders = ",".join("?" for _ in urls)
    with db() as conn:
        rows = conn.execute(
            f"""
            SELECT COALESCE(clicked_url, url) AS clicked_url, COUNT(*) AS c
            FROM click_logs
            WHERE COALESCE(clicked_url, url) IN ({placeholders})
            GROUP BY COALESCE(clicked_url, url)
            """,
            urls,
        ).fetchall()
    counts = {row["clicked_url"]: int(row["c"]) for row in rows}
    max_count = max(counts.values(), default=1)
    return {url: counts.get(url, 0) / max_count for url in urls}


def recent_clicks(user_id: int, limit: int = 20):
    with db() as conn:
        return conn.execute(
            """
            SELECT query, COALESCE(clicked_url, url) AS clicked_url, title, rank_position, timestamp
            FROM click_logs
            WHERE user_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
