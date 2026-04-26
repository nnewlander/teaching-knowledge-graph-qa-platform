import json
from collections import Counter
from pathlib import Path

import streamlit as st

from app.repositories.neo4j_repository import Neo4jRepository
from app.services.qa_service import QAService


SUPPORTED_INTENTS = [
    "knowledgepoint_applies_to_course",
    "error_to_solution",
    "knowledgepoint_prerequisite",
    "knowledgepoint_common_misuse",
    "knowledgepoint_related_tool",
    "knowledgepoint_to_error_reason",
]

FIXED_DEMO_QUESTIONS = [
    "知识点: for循环 适用于哪些课程章节？",
    "报错: NameError 通常对应哪些解决方案？",
    "知识点: 函数 有哪些前置依赖？",
    "知识点: 字典 关联哪些工具/API？",
    "知识点: 递归 为什么容易导致报错？",
]


@st.cache_resource(show_spinner=False)
def get_repo() -> Neo4jRepository:
    return Neo4jRepository()


@st.cache_resource(show_spinner=False)
def get_qa_service() -> QAService:
    return QAService()


@st.cache_data(show_spinner=False, ttl=120)
def get_graph_overview() -> dict:
    repo = get_repo()
    counts = repo.get_graph_counts()
    label_rows = repo.run_query(
        """
        MATCH (n)
        UNWIND labels(n) AS label
        RETURN label, count(*) AS cnt
        ORDER BY cnt DESC
        """
    )
    relation_rows = repo.run_query(
        """
        MATCH ()-[r]->()
        RETURN type(r) AS relation_type, count(*) AS cnt
        ORDER BY cnt DESC
        """
    )
    return {
        "node_count": counts["node_count"],
        "relation_count": counts["relation_count"],
        "entity_counts": label_rows,
        "relation_counts": relation_rows,
    }


def run_eval(dataset_path: str) -> dict:
    qa_service = get_qa_service()
    rows = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    passed = 0
    grouped = {}
    for item in rows:
        question = item["question"]
        expected_intent = item["expected_intent"]
        expected_relation = item["expected_relation_type"]
        expected_entity = item["expected_entity"]
        expected_behavior = item.get("expected_behavior", "应命中")
        response = qa_service.ask(question, debug=True)
        intent = response.get("intent_type", "")
        cypher = response.get("generated_cypher", "")
        records = response.get("graph_records", [])
        fallback_reason = response.get("fallback_reason")
        matched = response.get("matched_nodes", [])
        top_name = matched[0]["name"] if matched else ""
        entity_hit = str(expected_entity) in str(top_name)
        should_fallback = expected_behavior in {"应fallback", "应提示澄清"}
        if should_fallback:
            ok = bool(fallback_reason)
        else:
            ok = len(records) > 0 and expected_relation in cypher and intent == expected_intent and entity_hit
        if ok:
            passed += 1
        grouped.setdefault(expected_intent, []).append({"pass": ok, "fallback": bool(fallback_reason)})
    intent_stats = {}
    for intent, stats in grouped.items():
        total = len(stats)
        pass_count = sum(1 for s in stats if s["pass"])
        fallback_count = sum(1 for s in stats if s["fallback"])
        intent_stats[intent] = {
            "question_count": total,
            "hit_rate": round(pass_count / total, 4) if total else 0.0,
            "fallback_rate": round(fallback_count / total, 4) if total else 0.0,
        }
    return {"total": len(rows), "passed": passed, "pass_rate": round(passed / len(rows), 4), "intent_stats": intent_stats}


@st.cache_data(show_spinner=False, ttl=120)
def get_eval_overview() -> dict:
    golden = run_eval("golden_questions_project3.json")
    challenge = run_eval("challenge_questions_project3.json")
    return {"golden": golden, "challenge": challenge}


def render_overview_page() -> None:
    st.header("图谱总览")
    overview = get_graph_overview()
    eval_overview = get_eval_overview()
    c1, c2 = st.columns(2)
    c1.metric("节点总数", overview["node_count"])
    c2.metric("关系总数", overview["relation_count"])

    st.subheader("实体类型数量")
    st.dataframe(overview["entity_counts"], width="stretch", hide_index=True)

    st.subheader("关系类型数量")
    st.dataframe(overview["relation_counts"], width="stretch", hide_index=True)

    st.subheader("当前支持的问答意图")
    st.code("\n".join(SUPPORTED_INTENTS))

    st.subheader("评测通过率")
    g1, g2 = st.columns(2)
    g1.metric("黄金集通过率", f"{eval_overview['golden']['pass_rate'] * 100:.2f}%")
    g2.metric("Challenge 通过率", f"{eval_overview['challenge']['pass_rate'] * 100:.2f}%")


def render_qa_page() -> None:
    st.header("问答演示")
    qa_service = get_qa_service()
    st.caption("可输入自然语言问题，或点击固定演示问题按钮。默认展示简洁结果。")

    if "qa_question_text" not in st.session_state:
        st.session_state["qa_question_text"] = ""
    if "qa_last_result" not in st.session_state:
        st.session_state["qa_last_result"] = None
    if "qa_last_error" not in st.session_state:
        st.session_state["qa_last_error"] = None
    if "qa_last_raw_response" not in st.session_state:
        st.session_state["qa_last_raw_response"] = None

    cols = st.columns(len(FIXED_DEMO_QUESTIONS))
    for i, q in enumerate(FIXED_DEMO_QUESTIONS):
        if cols[i].button(f"示例{i+1}", width="stretch"):
            st.session_state["qa_question_text"] = q

    question = st.text_input("请输入问题", key="qa_question_text")
    debug = st.toggle("显示 debug 信息", value=False)

    execute_clicked = st.button("执行问答", type="primary", width="stretch")
    if execute_clicked:
        current_question = (st.session_state.get("qa_question_text") or "").strip()
        if not current_question:
            st.warning("请输入问题后再执行。")
        else:
            try:
                with st.spinner("正在查询图谱问答..."):
                    result = qa_service.ask(current_question, debug=debug)
                st.session_state["qa_last_result"] = result
                st.session_state["qa_last_raw_response"] = result
                st.session_state["qa_last_error"] = None
            except Exception as exc:  # noqa: BLE001 - demo layer should always show exception
                st.session_state["qa_last_result"] = None
                st.session_state["qa_last_raw_response"] = None
                st.session_state["qa_last_error"] = exc

    if st.session_state.get("qa_last_error") is not None:
        st.error("问答执行失败，请检查服务连接或配置。")
        st.exception(st.session_state["qa_last_error"])
        if debug:
            with st.expander("详细 debug（请求与异常）", expanded=False):
                st.write("**debug request info**")
                st.json(
                    {
                        "question": st.session_state.get("qa_question_text", ""),
                        "request_target": "local QAService.ask()",
                    },
                    expanded=False,
                )
    elif st.session_state.get("qa_last_result") is not None:
        result = st.session_state["qa_last_result"]
        try:
            # 1) 答案优先展示
            st.write("**答案**")
            st.success(result.get("natural_language_answer", ""))
            if result.get("fallback_reason"):
                st.warning(f"fallback_reason: {result['fallback_reason']}")

            # 2) 核心证据次级展示
            st.write("**核心证据**")
            evidence = {
                "question": result.get("question", st.session_state.get("qa_question_text", "")),
                "detected_entities": result.get("detected_entities", []),
                "intent_type": result.get("intent_type", ""),
                "graph_records_top": result.get("graph_records", [])[:8],
            }
            st.json(evidence, expanded=False)

            # 3) 详细 debug 折叠展示
            if debug:
                with st.expander("详细 debug（请求、Cypher、原始响应）", expanded=False):
                    st.write("**debug request info**")
                    st.json(
                        {
                            "question": st.session_state.get("qa_question_text", ""),
                            "request_target": "local QAService.ask()",
                        },
                        expanded=False,
                    )
                    st.write("**generated_cypher**")
                    st.code(result.get("generated_cypher", ""))
                    st.write("**raw response json**")
                    st.json(st.session_state.get("qa_last_raw_response", {}), expanded=False)
                    if result.get("debug_details"):
                        st.write("**debug_details**")
                        st.json(result["debug_details"], expanded=False)
        except Exception as exc:  # noqa: BLE001 - demo layer parsing errors should be visible
            st.error("问答结果渲染失败。")
            st.exception(exc)
            if debug:
                with st.expander("详细 debug（渲染异常）", expanded=False):
                    st.write("**debug request info**")
                    st.json(
                        {
                            "question": st.session_state.get("qa_question_text", ""),
                            "request_target": "local QAService.ask()",
                            "render_error": str(exc),
                        },
                        expanded=False,
                    )


def _subgraph_query(anchor: str, mode: str) -> tuple[str, dict]:
    if mode == "知识点 -> 课程章节":
        return (
            """
            MATCH (k:KnowledgePoint)-[r:APPLIES_TO]->(c:CourseSection)
            WHERE k.name CONTAINS $anchor OR $anchor CONTAINS k.name
            RETURN k.name AS source, type(r) AS relation, c.name AS target
            LIMIT 25
            """,
            {"anchor": anchor},
        )
    if mode == "知识点 -> 前置依赖":
        return (
            """
            MATCH (k:KnowledgePoint)-[r:PREREQUISITE_OF]->(p:KnowledgePoint)
            WHERE k.name CONTAINS $anchor OR $anchor CONTAINS k.name
            RETURN k.name AS source, type(r) AS relation, p.name AS target
            LIMIT 25
            """,
            {"anchor": anchor},
        )
    if mode == "知识点 -> 工具/API":
        return (
            """
            MATCH (k:KnowledgePoint)-[r:RELATED_TOOL]->(t:ToolOrAPI)
            WHERE k.name CONTAINS $anchor OR $anchor CONTAINS k.name
            RETURN k.name AS source, type(r) AS relation, t.name AS target
            LIMIT 25
            """,
            {"anchor": anchor},
        )
    if mode == "知识点 -> 错误原因/风险模式":
        return (
            """
            MATCH (k:KnowledgePoint)-[r:CAUSES]->(e)
            WHERE k.name CONTAINS $anchor OR $anchor CONTAINS k.name
            RETURN k.name AS source, type(r) AS relation, e.name AS target
            LIMIT 25
            """,
            {"anchor": anchor},
        )
    return (
        """
        MATCH (e:ErrorType)-[r:HAS_SOLUTION]->(s:Solution)
        WHERE e.name CONTAINS $anchor OR $anchor CONTAINS e.name
        RETURN e.name AS source, type(r) AS relation, s.name AS target
        LIMIT 25
        """,
        {"anchor": anchor},
    )


def render_subgraph_page() -> None:
    st.header("子图可视化")
    repo = get_repo()
    mode = st.selectbox(
        "选择子图类型",
        ["知识点 -> 课程章节", "知识点 -> 前置依赖", "知识点 -> 工具/API", "知识点 -> 错误原因/风险模式", "报错 -> 解决方案"],
    )
    default_anchor = "for循环" if "报错" not in mode else "NameError"
    anchor = st.text_input("输入锚点实体", value=default_anchor)
    cypher, params = _subgraph_query(anchor, mode)
    rows = repo.run_query(cypher, params)

    if not rows:
        st.warning("未查询到子图数据。")
        return

    st.dataframe(rows, width="stretch", hide_index=True)
    edges = []
    for r in rows:
        edges.append(f"\"{r['source']}\" -> \"{r['target']}\" [label=\"{r['relation']}\"]")
    graphviz = "digraph G {\nrankdir=LR;\n" + "\n".join(edges) + "\n}"
    st.graphviz_chart(graphviz, width="stretch")


def render_highlight_page() -> None:
    st.header("项目亮点")
    highlights = [
        "多源数据接入：知识页、报错说明、课程材料、FAQ、教研文档",
        "文本清洗与规范化：脏文本过滤、别名规范、标题残片清理",
        "规则抽取 + Schema 校验：实体关系抽取后统一验证和去重",
        "Neo4j 建图：显式实体关系建模，而非向量检索拼接",
        "图谱问答闭环：意图识别、实体匹配、Cypher 模板、答案生成",
        "黄金评测 + Challenge 评测：稳定性和泛化能力双维度验证",
        "误答控制：低置信 fallback、澄清提示、可解释 debug 信息",
    ]
    for h in highlights:
        st.markdown(f"- {h}")


def main() -> None:
    st.set_page_config(page_title="项目三图谱问答 Demo", page_icon="🕸️", layout="wide")
    st.title("项目三：图谱建图与图谱问答 Demo")
    st.caption("演示目标：3-5 分钟讲清项目价值，展示可解释图谱问答闭环。")

    page = st.sidebar.radio("选择模块", ["图谱总览", "问答演示页", "子图可视化页", "项目亮点页"])

    if page == "图谱总览":
        render_overview_page()
    elif page == "问答演示页":
        render_qa_page()
    elif page == "子图可视化页":
        render_subgraph_page()
    else:
        render_highlight_page()


if __name__ == "__main__":
    main()
