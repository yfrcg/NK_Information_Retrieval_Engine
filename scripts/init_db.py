from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import DB_PATH
from app.database import init_db


def main() -> None:
    init_db()
    print(f"SQLite 数据库已初始化：{DB_PATH}")


if __name__ == "__main__":
    main()
