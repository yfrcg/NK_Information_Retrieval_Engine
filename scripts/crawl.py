from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.crawler.crawler import crawl, crawl_with_frontier


def main() -> None:
    parser = argparse.ArgumentParser(description="南开公开页面爬取")
    parser.add_argument("--max-pages", type=int, default=200)
    parser.add_argument("--delay", type=float, default=1.0, help="旧版单线程爬虫请求间隔")
    parser.add_argument("--duration-min", type=float, default=None, help="运行指定分钟数后自动停止")
    parser.add_argument("--seed", action="append", help="可重复传入自定义 seed URL")
    parser.add_argument("--use-frontier", action="store_true", help="使用持久化 frontier 和多 worker 爬取")
    parser.add_argument("--workers", type=int, default=8, help="frontier 模式 worker 数")
    parser.add_argument("--per-host-delay", type=float, default=1.0, help="frontier 模式同一 host 的礼貌间隔")
    args = parser.parse_args()

    duration_seconds = args.duration_min * 60 if args.duration_min else None
    if args.use_frontier:
        count = crawl_with_frontier(
            max_pages=args.max_pages,
            workers=args.workers,
            per_host_delay=args.per_host_delay,
            duration_seconds=duration_seconds,
        )
    else:
        count = crawl(max_pages=args.max_pages, delay=args.delay, seeds=args.seed, duration_seconds=duration_seconds)
    print(f"抓取完成：写入 {count} 条网页记录")


if __name__ == "__main__":
    main()
