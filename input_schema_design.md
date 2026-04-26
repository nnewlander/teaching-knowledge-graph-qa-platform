# 项目三输入数据格式设计

## 一、为什么这样拆数据
项目三的核心不是普通检索，而是把“知识点—报错类型—解决方案—课程章节”的关系显式化，再做图谱问答。因此输入数据不能只是一堆纯文本，而要尽量保留来源差异和噪声差异。

根据项目口径，原始数据主要来自：
- 课程讲义 / 课程资料
- 内部知识页
- 常见报错说明
- FAQ
- 教研文档
- 少量外部官方资料

## 二、全量规模假设与 10% 取样
- 课程资料：约 1500–2000 份
- FAQ / 报错 / 教研文档：约 5000–8000 条
- 图谱稳定版本：约 3.2–3.5 万节点，10–12 万关系
- 关系标注基准：约 1000+ 段文本

本包采用更便于落地复现的一组中心值：
- 课程资料按 1800 估算，10% 取 180
- FAQ / 报错 / 教研文档按 6500 估算，10% 取 650
- 外部官方补充保留少量 18 条
- 关系标注基准按 1200 估算，10% 取 120

## 三、核心 schema

### 1. 课程讲义 / 课程资料
文件：`raw_course_materials_10pct.jsonl`

```json
{
  "record_id": "COURSE-0001",
  "source_type": "course_material",
  "content_format": "html",
  "origin_system": "course_center",
  "title": "Python基础_条件判断_if教学讲义_v2.0",
  "course_module": "Python基础",
  "chapter_name": "条件判断",
  "grade_band": "五年级以上",
  "doc_status": "current",
  "version": "v2.0",
  "author_team": "Python课程组",
  "created_at": "2024-06-12",
  "updated_at": "2024-08-03",
  "source_url": "https://internal.edu.local/course/Python基础/1",
  "knowledge_points_hint": ["条件判断"],
  "error_terms_hint": ["语法错误"],
  "noise_flags": ["breadcrumb_noise", "footer_noise"],
  "raw_payload": "<html>...</html>"
}
```

### 2. 内部知识页
文件：`raw_knowledge_pages_10pct.jsonl`

作用：
- 适合做 BeautifulSoup 清洗
- 适合抽“别名 / 前置依赖 / 常见误用 / 适用课程”关系

### 3. 常见报错说明
文件：`raw_error_notes_10pct.jsonl`

作用：
- 适合抽 “报错类型 -> 解决方案”
- 适合抽 “知识点 -> 报错类型”
- 适合构建错误别名表

### 4. FAQ 条目
文件：`raw_faq_entries_10pct.jsonl`

作用：
- 提供老师真实问法
- 能补充口语化别名、问法变体、课堂表达

### 5. 教研文档
文件：`raw_teaching_research_docs_10pct.jsonl`

作用：
- 提供“为什么会这样”的解释性关系
- 提供教学场景、课后复盘、前置知识判断逻辑

### 6. 外部官方资料
文件：`raw_external_refs_10pct.jsonl`

作用：
- 只作概念补齐
- 不应压过内部教学口径

## 四、建议的实体与关系

### 实体（7 类）
- 知识点
- 报错类型
- 解决方案
- 课程章节
- 工具/API
- 语法点
- 教学场景

### 关系（9 类）
- 导致
- 对应解决方案
- 前置依赖
- 适用课程
- 包含
- 常见误用
- 别名
- 排查步骤
- 关联工具

## 五、为什么还给你标注基准和别名表
虽然你说要从头复现，但真实项目里也不会完全裸跑。
所以我额外给了两类“小种子”：
- `relation_annotation_seed_10pct.jsonl`：相当于 Doccano 导出后的高质量关系基准
- `entity_alias_seed_10pct.csv`：相当于人工整理过一轮的别名归一表

这样你既可以从原始数据开始，也能在后面做：
- 抽取评估
- 别名归一评估
- 图谱问答回归测试

## 六、建议的处理链路
原始资料 -> 清洗/标准化 -> schema 约束 -> LLM/规则抽三元组 -> 别名归一 -> 关系方向修正 -> Neo4j 入库 -> 图谱问答
