from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from app.config import DB_PATH, ensure_dirs


def get_connection() -> sqlite3.Connection:
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH) -> None:
    ensure_dirs()
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                interests TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS query_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                query TEXT NOT NULL,
                query_type TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                result_count INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS click_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                url TEXT NOT NULL,
                title TEXT,
                query TEXT,
                clicked_url TEXT,
                rank_position INTEGER,
                timestamp TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id INTEGER NOT NULL,
                keyword TEXT NOT NULL,
                weight REAL NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY(user_id, keyword),
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            """
        )
        existing = {row[1] for row in conn.execute("PRAGMA table_info(click_logs)").fetchall()}
        for name, ddl in {
            "query": "ALTER TABLE click_logs ADD COLUMN query TEXT",
            "clicked_url": "ALTER TABLE click_logs ADD COLUMN clicked_url TEXT",
            "rank_position": "ALTER TABLE click_logs ADD COLUMN rank_position INTEGER",
        }.items():
            if name not in existing:
                conn.execute(ddl)
        conn.commit()
    finally:
        conn.close()


def now_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
