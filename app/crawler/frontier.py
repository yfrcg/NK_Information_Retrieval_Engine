from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from app.config import FRONTIER_DB_PATH, ensure_dirs
from app.crawler.url_utils import get_site, is_allowed_url, normalize_url
from app.database import now_iso


@dataclass(frozen=True)
class FrontierItem:
    url: str
    depth: int
    site: str
    priority: int
    attempts: int


class FrontierStore:
    def __init__(self, path: Path = FRONTIER_DB_PATH) -> None:
        ensure_dirs()
        self.path = path
        self._lock = threading.Lock()
        self.init_db()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS frontier (
                    url TEXT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'pending',
                    depth INTEGER NOT NULL DEFAULT 0,
                    site TEXT NOT NULL DEFAULT '',
                    priority INTEGER NOT NULL DEFAULT 0,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_frontier_status_priority
                    ON frontier(status, priority DESC, depth ASC, updated_at ASC);
                CREATE INDEX IF NOT EXISTS idx_frontier_site ON frontier(site);
                """
            )

    def reset(self) -> None:
        with self._lock:
            with self.connect() as conn:
                conn.execute("DELETE FROM frontier")

    def add_url(self, url: str, depth: int = 0, priority: int = 0, status: str = "pending") -> bool:
        normalized = normalize_url(url)
        if not normalized or not is_allowed_url(normalized):
            return False
        site = get_site(normalized)
        ts = now_iso()
        with self._lock:
            with self.connect() as conn:
                row = conn.execute("SELECT status, priority, depth FROM frontier WHERE url = ?", (normalized,)).fetchone()
                if row:
                    if row["status"] == "pending" and priority > int(row["priority"]):
                        conn.execute(
                            "UPDATE frontier SET priority = ?, depth = MIN(depth, ?), updated_at = ? WHERE url = ?",
                            (priority, depth, ts, normalized),
                        )
                    return False
                conn.execute(
                    """
                    INSERT INTO frontier(url, status, depth, site, priority, attempts, last_error, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, 0, '', ?, ?)
                    """,
                    (normalized, status, depth, site, priority, ts, ts),
                )
                return True

    def add_many(self, urls: Iterable[str], depth: int = 0, priority: int = 0, status: str = "pending") -> int:
        rows: list[tuple[str, str, int, str, int, str, str]] = []
        ts = now_iso()
        seen: set[str] = set()
        for url in urls:
            normalized = normalize_url(url)
            if not normalized or normalized in seen or not is_allowed_url(normalized):
                continue
            seen.add(normalized)
            rows.append((normalized, status, depth, get_site(normalized), priority, ts, ts))
        if not rows:
            return 0
        with self._lock:
            with self.connect() as conn:
                before = conn.total_changes
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO frontier(url, status, depth, site, priority, attempts, last_error, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, 0, '', ?, ?)
                    """,
                    rows,
                )
                return conn.total_changes - before

    def mark_existing_fetched(self, urls: Iterable[str]) -> int:
        return self.add_many(urls, depth=0, priority=-1, status="fetched")

    def claim_next(self) -> FrontierItem | None:
        with self._lock:
            with self.connect() as conn:
                row = conn.execute(
                    """
                    SELECT url, depth, site, priority, attempts
                    FROM frontier
                    WHERE status = 'pending'
                    ORDER BY priority DESC, depth ASC, updated_at ASC
                    LIMIT 1
                    """
                ).fetchone()
                if not row:
                    return None
                ts = now_iso()
                conn.execute(
                    "UPDATE frontier SET status = 'in_progress', attempts = attempts + 1, updated_at = ? WHERE url = ?",
                    (ts, row["url"]),
                )
                return FrontierItem(
                    url=row["url"],
                    depth=int(row["depth"]),
                    site=row["site"],
                    priority=int(row["priority"]),
                    attempts=int(row["attempts"]) + 1,
                )

    def mark_fetched(self, url: str) -> None:
        self._mark(url, "fetched", "")

    def mark_skipped(self, url: str, reason: str = "") -> None:
        self._mark(url, "skipped", reason)

    def mark_failed(self, url: str, error: str, retry_limit: int = 2) -> None:
        normalized = normalize_url(url)
        if not normalized:
            return
        with self._lock:
            with self.connect() as conn:
                row = conn.execute("SELECT attempts FROM frontier WHERE url = ?", (normalized,)).fetchone()
                attempts = int(row["attempts"]) if row else 0
                status = "pending" if attempts < retry_limit else "failed"
                conn.execute(
                    "UPDATE frontier SET status = ?, last_error = ?, updated_at = ? WHERE url = ?",
                    (status, error[:500], now_iso(), normalized),
                )

    def _mark(self, url: str, status: str, error: str) -> None:
        normalized = normalize_url(url)
        if not normalized:
            return
        with self._lock:
            with self.connect() as conn:
                conn.execute(
                    "UPDATE frontier SET status = ?, last_error = ?, updated_at = ? WHERE url = ?",
                    (status, error[:500], now_iso(), normalized),
                )

    def requeue_stale(self) -> int:
        with self._lock:
            with self.connect() as conn:
                cur = conn.execute(
                    "UPDATE frontier SET status = 'pending', updated_at = ? WHERE status = 'in_progress'",
                    (now_iso(),),
                )
                return cur.rowcount

    def stats(self) -> dict[str, int]:
        with self.connect() as conn:
            rows = conn.execute("SELECT status, COUNT(*) AS c FROM frontier GROUP BY status").fetchall()
        return {row["status"]: int(row["c"]) for row in rows}
