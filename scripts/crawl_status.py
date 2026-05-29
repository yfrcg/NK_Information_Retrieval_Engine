from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import PAGES_JSONL
from app.crawler.frontier import FrontierStore


def main() -> None:
    pages = 0
    bad = 0
    if PAGES_JSONL.exists():
        with PAGES_JSONL.open("r", encoding="utf-8", errors="ignore") as fp:
            for line in fp:
                if not line.strip():
                    continue
                pages += 1
                try:
                    json.loads(line)
                except json.JSONDecodeError:
                    bad += 1
    print(f"pages_jsonl_records={pages}")
    print(f"pages_jsonl_bad_lines={bad}")
    print(f"frontier={FrontierStore().stats()}")


if __name__ == "__main__":
    main()
