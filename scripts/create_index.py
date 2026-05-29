from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import ES_INDEX
from app.search_service import get_es


MAPPING = {
    "settings": {"analysis": {"analyzer": {"nku_default": {"type": "standard"}}}},
    "mappings": {
        "properties": {
            "url": {"type": "text", "fields": {"keyword": {"type": "keyword"}, "raw": {"type": "wildcard"}}},
            "title": {
                "type": "text",
                "analyzer": "nku_default",
                "fields": {"keyword": {"type": "keyword"}, "raw": {"type": "wildcard"}},
            },
            "content": {"type": "text", "analyzer": "nku_default", "fields": {"raw": {"type": "wildcard"}}},
            "anchor_text": {"type": "text", "analyzer": "nku_default", "fields": {"raw": {"type": "wildcard"}}},
            "title_tokens": {"type": "text", "analyzer": "standard"},
            "content_tokens": {"type": "text", "analyzer": "standard"},
            "anchor_tokens": {"type": "text", "analyzer": "standard"},
            "site": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            "doc_type": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            "category": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            "publish_time": {"type": "date", "ignore_malformed": True},
            "crawled_at": {"type": "date", "ignore_malformed": True},
            "snapshot_path": {"type": "keyword"},
            "source_page": {"type": "keyword"},
            "out_links": {"type": "keyword"},
            "link_score": {"type": "float"},
            "click_prior_score": {"type": "float"},
        }
    },
}


def main() -> None:
    es = get_es()
    if not es.ping():
        raise SystemExit("Elasticsearch 未启动，请先运行：docker compose up -d")
    if es.indices.exists(index=ES_INDEX):
        es.indices.delete(index=ES_INDEX)
        print(f"已删除旧索引：{ES_INDEX}")
    es.indices.create(index=ES_INDEX, body=MAPPING)
    print(f"已创建索引：{ES_INDEX}")


if __name__ == "__main__":
    main()
