from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import DATA_DIR, PAGES_JSONL


OUTPUT_PATH = DATA_DIR / "link_scores.json"


def read_pages(path: Path = PAGES_JSONL) -> list[dict]:
    pages: list[dict] = []
    if not path.exists():
        return pages
    skipped = 0
    with path.open("r", encoding="utf-8", errors="replace") as fp:
        for line_no, line in enumerate(fp, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                skipped += 1
                continue
            if isinstance(item, dict):
                pages.append(item)
            else:
                skipped += 1
    if skipped:
        print(f"跳过非页面或无法解析的 JSONL 记录：{skipped}")
    return pages


def compute_scores(pages: list[dict], iterations: int = 20, damping: float = 0.85) -> dict[str, dict]:
    urls = list(dict.fromkeys(page.get("url") for page in pages if isinstance(page, dict) and page.get("url")))
    url_set = set(urls)
    if not urls:
        return {}

    outlinks: dict[str, list[str]] = {}
    inlinks: Counter[str] = Counter()
    for page in pages:
        url = page.get("url")
        if not url:
            continue
        links = [link for link in (page.get("out_links") or []) if link in url_set and link != url]
        outlinks[url] = sorted(set(links))
        for link in outlinks[url]:
            inlinks[link] += 1

    n = len(urls)
    rank = {url: 1.0 / n for url in urls}
    for _ in range(iterations):
        next_rank = {url: (1.0 - damping) / n for url in urls}
        sink_rank = sum(rank[url] for url in urls if not outlinks.get(url))
        sink_share = damping * sink_rank / n
        for url in urls:
            next_rank[url] += sink_share
        for url, links in outlinks.items():
            if not links:
                continue
            share = damping * rank[url] / len(links)
            for link in links:
                next_rank[link] += share
        rank = next_rank

    max_rank = max(rank.values(), default=1.0) or 1.0
    max_inlinks = max(inlinks.values(), default=1) or 1
    scores: dict[str, dict] = {}
    for url in urls:
        pagerank = rank[url] / max_rank
        inlink_score = inlinks[url] / max_inlinks
        # link_score 保持 0-1，综合 PageRank 和入链数，便于继续沿用现有排序字段。
        link_score = 0.7 * pagerank + 0.3 * inlink_score
        scores[url] = {
            "inlink_count": int(inlinks[url]),
            "pagerank": round(pagerank, 6),
            "inlink_score": round(inlink_score, 6),
            "link_score": round(link_score, 6),
        }
    return scores


def main() -> None:
    pages = read_pages()
    scores = compute_scores(pages)
    OUTPUT_PATH.write_text(json.dumps(scores, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已计算链接分：{len(scores)} 条")
    print(f"输出文件：{OUTPUT_PATH}")
    top = sorted(scores.items(), key=lambda item: item[1]["link_score"], reverse=True)[:10]
    print("Top link_score：")
    for url, item in top:
        print(f"  {item['link_score']:.4f}  inlinks={item['inlink_count']}  pagerank={item['pagerank']:.4f}  {url}")


if __name__ == "__main__":
    main()
