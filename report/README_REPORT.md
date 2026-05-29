# 南开大学公开信息资源垂直搜索引擎说明材料

## 1. 项目背景

本项目实现一个面向南开大学公开网页和公开附件的垂直搜索引擎。系统覆盖南开新闻网、南开官网、教务、研究生、图书馆等公开站点，提供抓取、解析、索引、检索、排序、个性化、推荐和评测功能。

## 2. 系统架构

系统分为五层：

- 数据采集层：requests + BeautifulSoup 抓取网页和链接，保存快照。
- 数据存储层：`data/pages.jsonl` 保存结构化记录，`data/snapshots/` 保存 HTML 快照，SQLite 保存用户和日志。
- 索引层：Elasticsearch 建立 `nku_pages` 全文索引。
- 检索层：FastAPI 调用搜索服务，完成查询路由、扩展、召回和重排。
- 展示层：Jinja2 模板展示搜索页、结果页、登录注册、历史、热门搜索和快照。

## 3. 爬虫设计

爬虫只允许抓取 `nankai.edu.cn` 域名下公开页面。URL 规范化会过滤空链接、`javascript:`、`mailto:`、`tel:`、`data:`、非法中文标题式 href 和非 HTTP 链接，避免单个坏链接导致整页失败。抓取时设置 User-Agent、timeout 和 delay，失败 URL 记录错误并继续队列。

## 4. 索引设计

索引字段包括：

- `url`
- `title`
- `content`
- `anchor_text`
- `site`
- `doc_type`
- `category`
- `publish_time`
- `crawled_at`
- `snapshot_path`
- `source_page`
- `out_links`
- `link_score`

为了增强中文检索，索引阶段使用 jieba 生成 `title_tokens`、`content_tokens`、`anchor_tokens`。标题权重大于锚文本，锚文本权重大于正文。

## 5. 参考现代 IR 系统的轻量优化

这些优化不是论文级神经检索模型复现，而是将真实搜索系统常见思想做成可解释、可离线运行的工程版本。

### 动态查询路由

`app/query_router.py` 根据查询文本和查询类型识别意图：

- `phrase`
- `wildcard`
- `document`
- `exact`
- `exploratory`
- `freshness`
- `person_org`
- `admission`

每类意图输出 `bm25_weight`、`title_weight`、`anchor_weight`、`content_weight`、`link_weight`、`freshness_weight`、`personal_weight`、`category_weight`。例如时效类查询提高 freshness 权重，招生类查询提高 admission 分类匹配权重。

### 受控查询扩展

`data/domain_synonyms.json` 使用带权重的领域词典，例如：

```json
"奖学金": [
  {"term": "助学金", "weight": 0.6},
  {"term": "资助", "weight": 0.5}
]
```

系统保留原查询，同时最多加入 5 个扩展词。短语查询和通配查询默认不扩展，`no_expand` 可避免歧义词漂移。

### 两阶段重排

第一阶段使用 Elasticsearch BM25 召回 Top100。第二阶段在 Python 中按特征重排：

- BM25 归一化分
- 标题命中分
- 锚文本命中分
- 正文命中分
- 链接分
- 时效分
- 分类匹配分
- 用户画像分
- 点击先验分

结果页展示 `score_detail` 和简短排序解释，便于报告说明。

### 页面分类

`app/category_classifier.py` 基于 URL、标题和正文规则分类：

`news`、`notice`、`academic`、`admission`、`employment`、`library`、`research`、`document`、`department`、`other`。

查询意图和分类匹配时会得到 `category_match_score`，用于二阶段重排。

### 结果去重

`scripts/dedup_pages.py` 对 `data/pages.jsonl` 做三类去重：

- URL 规范化去重
- normalized title 去重
- content hash 近似去重

输出 `data/pages_dedup.jsonl` 和 `data/dedup_report.json`，不覆盖原始文件。

### 点击反馈

搜索结果标题链接改为内部 `/click` 路由。系统记录 `click_logs`，字段包括 `user_id`、`query`、`clicked_url`、`rank_position`、`timestamp`。点击会更新用户画像，并为 URL 形成轻量 `click_prior_score`，参与重排但权重较小。

### 摘要高亮

`app/snippet.py` 优先截取查询词或扩展词附近 80-160 字，并对命中词做 `<mark>` 高亮。实现时先 escape 文本，再插入标记，避免破坏 HTML 安全。

## 6. 链接分析设计

`scripts/compute_link_score.py` 从 `out_links` 构建页面图，统计入链数量，并计算简化 PageRank。最终输出 `data/link_scores.json`。索引脚本若发现该文件，会优先使用其中的 `link_score`；否则退回原来的入链归一化分。

## 7. 用户画像与个性化

SQLite 中的 `user_profiles` 表记录：

- `user_id`
- `keyword`
- `weight`
- `updated_at`

用户搜索时写入查询词和扩展词，点击结果或打开快照时继续更新画像。排序时同时考虑注册兴趣标签和历史画像关键词。

## 8. 检索评测设计

`data/eval_queries.json` 包含 10 个查询、人工相关关键词和目标分类。`scripts/evaluate.py` 比较五种模式：

- `bm25_only`
- `expansion`
- `rerank`
- `rerank_plus_category`
- `rerank_plus_personal`

输出指标：

- Precision@5
- Precision@10
- MRR
- NDCG@10
- 平均响应时间
- 平均结果数量

评测结果保存到 `data/eval_results.json`，终端同时输出适合复制到报告的 Markdown 表格。

## 9. 实验结果使用方式

运行：

```bash
python scripts/dedup_pages.py
python scripts/index_pages.py --input data/pages_dedup.jsonl
python scripts/evaluate.py
```

报告中可以展示去重前后数据量、各模式 P@5/P@10/MRR/NDCG@10 对比，以及查询扩展、分类重排、个性化画像带来的变化。

## 10. 不足与改进

- 当前没有安装 Elasticsearch IK 插件，中文分词用 jieba 辅助字段实现。
- 查询扩展基于人工词典，不是自动挖掘同义词。
- 分类器是规则系统，不是机器学习分类模型。
- 点击反馈只做轻量计数，没有实现完整学习排序。
- 未默认引入 embedding、向量数据库或 cross-encoder reranker。

## 11. 演示视频建议流程

1. 展示项目目录、README 和运行命令。
2. 运行 `dedup_pages.py`，展示去重报告。
3. 运行 `index_pages.py --input data/pages_dedup.jsonl`。
4. 启动 Web 页面。
5. 搜索 `实验室`，展示路由意图、扩展词、分类、摘要高亮和排序解释。
6. 搜索 `奖学金`，展示查询扩展。
7. 演示短语、通配、文档查询。
8. 登录后点击结果，进入历史页查看画像和点击记录。
9. 运行 `evaluate.py`，展示五种模式的评测表格。
10. 总结当前系统是可解释的轻量 IR 架构，后续可选增加本地 embedding。
