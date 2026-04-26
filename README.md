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
uvicorn app.main:app --reload --port 8000
```

可用接口：

- `POST /api/ingest`：加载 + 清洗数据
- `POST /api/build-graph`：抽取并写入 Neo4j（支持 `clear_before_build`、`max_docs`、`extraction_mode`）
- `POST /api/qa`：图谱问答

## 4. 接口示例

### 4.1 ingest

```bash
curl -X POST http://127.0.0.1:8000/api/ingest
```

### 4.2 build-graph

```bash
curl -X POST http://127.0.0.1:8000/api/build-graph
```

先清空图并只导入前 100 条（用于快速验证）：

```bash
curl -X POST "http://127.0.0.1:8000/api/build-graph?clear_before_build=true&max_docs=100&extraction_mode=rule"
```

### 4.3 qa

```bash
curl -X POST http://127.0.0.1:8000/api/qa -H "Content-Type: application/json" -d '{"question":"这个报错怎么解决？"}'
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
