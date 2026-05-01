# 核桃教师编程知识图谱与图谱问答平台（工程升级版）

本项目是**知识图谱（KG）项目**，核心链路是：

1. 读取课程知识页、报错说明、课程资料、FAQ、教研文档
2. 文本标准化清洗 + 别名归一
3. 结构化抽取（支持 `mock/rule/llm` 模式）
4. 写入 Neo4j
5. 提供图谱问答 API

## 1. 环境准备

- Python 3.11
- Neo4j（本地启动，默认 `bolt://localhost:7687`）

安装依赖：

```bash
pip install -r requirements.txt
```

复制环境变量：

```bash
copy .env.example .env
```

按需修改 `.env` 中 Neo4j 连接信息。

## 2. 数据目录

默认读取：`project3_kg_raw_data_10pct/data/`

当前优先数据源：

- `raw_knowledge_pages_10pct.jsonl`
- `raw_error_notes_10pct.jsonl`
- `raw_course_materials_10pct.jsonl`
- `raw_faq_entries_10pct.jsonl`
- `raw_teaching_research_docs_10pct.jsonl`
- `entity_alias_seed_10pct.csv`

其余 seed / eval 文件已在配置中预留。

## 3. 启动 FastAPI

```bash
uvicorn app.main:app --reload --port 8002
```

可用接口：

- `POST /api/ingest`：加载 + 清洗数据
- `POST /api/build-graph`：抽取并写入 Neo4j（支持 `clear_before_build`、`max_docs`、`extraction_mode`）
- `POST /api/qa`：图谱问答
- `POST /graph_query`：evidence-only 图谱查询（供项目一 `RemoteKGAdapter` 远程调用）
- `GET /health`：进程健康检查
- `GET /ready`：Neo4j 连通性与图谱规模就绪检查

## 4. 接口示例

### 4.1 ingest

```bash
curl -X POST http://127.0.0.1:8002/api/ingest
```

### 4.2 build-graph

```bash
curl -X POST http://127.0.0.1:8002/api/build-graph
```

先清空图并只导入前 100 条（用于快速验证）：

```bash
curl -X POST "http://127.0.0.1:8002/api/build-graph?clear_before_build=true&max_docs=100&extraction_mode=rule"
```

### 4.3 qa

```bash
curl -X POST http://127.0.0.1:8002/api/qa -H "Content-Type: application/json" -d '{"question":"这个报错怎么解决？"}'
```

### 4.4 graph_query（evidence-only）

```bash
curl -X POST http://127.0.0.1:8002/graph_query -H "Content-Type: application/json" -d "{\"query\":\"NameError 变量未定义 函数名未定义\",\"entity_terms\":[\"NameError\",\"变量\",\"报错排查\"],\"top_k\":5}"
```

返回结构包含：`records`、`query`、`route_trace`、`debug`。  
`records` 每条包含：`entity`、`entity_type`、`relation`、`target`、`evidence`、`score`、`metadata`。  
该接口只返回图谱证据，不生成最终自然语言回答。

`/graph_query` 查询策略：
1. 先做实体识别与别名扩展（query + entity_terms）。
2. 执行轻量 `intent_classify`（code_error / knowledgepoint_misuse / prerequisite / course_application）。
3. 先尝试 `core_seed_topic_query`（高频教学诊断主题优先）。
4. core_seed 未命中时再走模板化 `template_cypher` 查询。
5. 模板查询为空时，自动降级到 `generic_neighbor_query`（通用邻居检索）。
6. 若仍无高相关记录，返回高质量 `fallback_kg` 结构化证据记录。
7. 对候选 evidence 执行 `relevance rerank`，确保 top1 相关性更稳定。

排序原则说明：
1. 先保证 `records` 字段结构稳定可消费（兼容项目一 RemoteKGAdapter）。
2. 若 Neo4j 存在高相关真实命中，优先真实图谱证据。
3. 若只有低价值 `generic_neighbor`（如弱关联 `ALIAS_OF/CONTAINS`），允许 `fallback_kg` 提升为 top1。
4. `debug` 会标记 `fallback_promoted_to_top1` 及原因，便于联调定位。

质量优化策略：
1. 实体候选排序：优先短概念实体，降低“教学讲义/教研复盘/版本号”标题节点权重。
2. 引入 `kg_query_topic`（如 `name_error/for_loop/condition/variable_definition`）用于精准排序。
3. core_seed 命中时，排序不是单纯看关系类型，而是 `topic entity match + topic relation priority + evidence/target keyword` 的综合得分。
4. 不同 topic 使用不同关系优先级（如 `condition/for_loop` 优先 `COMMON_MISUSE`，`variable_definition` 优先 `COMMON_MISUSE/RELATED_ERROR`）。
4. 低质量 top1 时执行 fallback 与真实图谱融合，必要时提升 fallback 到 top1。
5. evidence 文本清洗：去除噪声前缀和文档标记，输出更自然的教学表达。

核心 KG seed：
- 脚本：`scripts/seed_core_kg.py`
- 用途：补充高频教学诊断场景的稳定结构化证据（避免原始多源课程数据节点过于文档化）。
- 运行：
```bash
python scripts/seed_core_kg.py
```
- 预览（不写入）：
```bash
python scripts/seed_core_kg.py --dry-run
```

core_seed 命中时，`debug` 会输出：
- `final_selected_entity`
- `final_top1_entity`
- `final_top1_relation`
- `final_top1_source`
- `core_seed_score_breakdown`

### 4.5 项目一远程调用项目三（Python requests）

```python
import requests

payload = {
    "query": "NameError 变量未定义 函数名未定义",
    "entity_terms": ["NameError", "变量", "报错排查"],
    "top_k": 5,
    "request_id": "project1-remote-kg-001",
}
resp = requests.post("http://127.0.0.1:8002/graph_query", json=payload, timeout=20)
resp.raise_for_status()
kg_evidence = resp.json()["records"]
print("records:", len(kg_evidence))
```

## 5. 脚本运行

- `python scripts/run_ingest.py`
- `python scripts/run_extract.py`
- `python scripts/run_build_graph.py`
- `python scripts/run_eval.py`

## 6. 图谱 Schema（当前实现）

实体：

- 知识点
- 报错类型
- 解决方案
- 课程章节
- 工具/API
- 语法点
- 教学场景

关系：

- 导致
- 对应解决方案
- 前置依赖
- 适用课程
- 包含
- 常见误用
- 别名
- 关联工具

Neo4j 中实际写入：

- 节点 Label：`KnowledgePoint`、`ErrorType`、`Solution`、`CourseSection`、`ToolOrAPI`、`SyntaxPoint`、`TeachingScenario`
- 关系 Type：`CAUSES`、`HAS_SOLUTION`、`PREREQUISITE_OF`、`APPLIES_TO`、`CONTAINS`、`COMMON_MISUSE`、`ALIAS_OF`、`RELATED_TOOL`
- 同时保留中文关系属性：`r.relation_type`（值如“导致”）
- 节点/关系均保留元数据：`source_doc_id`、`source_type`、`course_module`、`chapter_name`

## 7. Neo4j Browser 验证语句

```cypher
MATCH (n) RETURN count(n) AS node_count;
```

```cypher
MATCH ()-[r]->() RETURN count(r) AS relation_count;
```

```cypher
MATCH (n) UNWIND labels(n) AS lb RETURN lb, count(*) AS cnt ORDER BY cnt DESC;
```

```cypher
MATCH ()-[r]->() RETURN type(r) AS rel_type, r.relation_type AS rel_type_cn, count(*) AS cnt ORDER BY cnt DESC;
```

```cypher
MATCH p=(a)-[r]->(b) RETURN p LIMIT 25;
```
```cypher
MATCH ()-[r]->()
RETURN type(r) AS rel_type, r.source_doc_id AS source_doc_id, r.source_type AS source_type, count(*) AS cnt
ORDER BY cnt DESC;
```
## 8. 后续扩展建议

- 在 `app/services/extractor_service.py` 中替换 mock 抽取为真实 LLM 调用
- 在 `validator_service.py` 增强 schema 校验、重试与降级策略
- 在 `qa_service.py` 增加更严格的意图识别与 Cypher 模板
