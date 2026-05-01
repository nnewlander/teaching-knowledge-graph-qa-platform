from fastapi.testclient import TestClient
import subprocess
import sys
from pathlib import Path

from app.main import create_app


def test_graph_query_response_shape(monkeypatch):
    class FakeGraphQueryService:
        def query(self, query, entity_terms=None, top_k=5):
            return {
                "records": [
                    {
                        "entity": "NameError",
                        "entity_type": "ErrorType",
                        "relation": "HAS_SOLUTION",
                        "target": "检查变量是否先定义后使用",
                        "evidence": "NameError 通常表示变量或函数名在使用前未定义。",
                        "score": 0.95,
                        "metadata": {"source": "neo4j", "cypher_template": "error_to_solution", "node_id": "n1"},
                    }
                ],
                "query": query,
                "route_trace": ["entity_detect", "alias_expand", "cypher_template", "graph_query"],
                "debug": {
                    "top_k": top_k,
                    "matched_entity_count": 1,
                    "query_mode": "template_cypher",
                    "expanded_entity_terms": ["NameError", "变量未定义"],
                    "generated_cypher": "MATCH ...",
                    "raw_graph_record_count": 1,
                    "generic_neighbor_used": False,
                    "fallback_used": False,
                },
            }

        def close(self):
            return None

    monkeypatch.setattr("app.api.graph_query.GraphQueryService", FakeGraphQueryService)
    client = TestClient(create_app())
    resp = client.post(
        "/graph_query",
        json={
            "query": "NameError 变量未定义 函数名未定义",
            "entity_terms": ["NameError", "变量", "报错排查"],
            "top_k": 5,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "records" in data
    assert "query" in data
    assert "route_trace" in data
    assert "debug" in data
    assert "alias_expand" in data["route_trace"]
    assert isinstance(data["records"], list)


def test_graph_query_record_field_completeness(monkeypatch):
    class FakeGraphQueryService:
        def query(self, query, entity_terms=None, top_k=5):
            return {
                "records": [
                    {
                        "entity": "for循环",
                        "entity_type": "KnowledgePoint",
                        "relation": "RELATED_TOOL",
                        "target": "range",
                        "evidence": "关联工具/API：range",
                        "score": 0.86,
                        "metadata": {"source": "neo4j", "cypher_template": "knowledgepoint_related_tool", "node_id": "n2"},
                    }
                ],
                "query": query,
                "route_trace": ["entity_detect", "alias_expand", "cypher_template", "graph_query"],
                "debug": {
                    "top_k": top_k,
                    "matched_entity_count": 1,
                    "query_mode": "template_cypher",
                    "expanded_entity_terms": ["for循环", "循环"],
                    "generated_cypher": "MATCH ...",
                    "raw_graph_record_count": 1,
                    "generic_neighbor_used": False,
                    "fallback_used": False,
                },
            }

        def close(self):
            return None

    monkeypatch.setattr("app.api.graph_query.GraphQueryService", FakeGraphQueryService)
    client = TestClient(create_app())
    resp = client.post("/graph_query", json={"query": "for循环 相关工具", "top_k": 3})
    data = resp.json()
    assert resp.status_code == 200
    required = {"entity", "entity_type", "relation", "target", "evidence", "score", "metadata"}
    assert data["records"]
    assert required.issubset(set(data["records"][0].keys()))


def test_graph_query_neo4j_unavailable_does_not_crash(monkeypatch):
    class FakeGraphQueryService:
        def query(self, query, entity_terms=None, top_k=5):
            return {
                "records": [
                    {
                        "entity": "NameError",
                        "entity_type": "ErrorType",
                        "relation": "HAS_SOLUTION",
                        "target": "检查变量或函数是否先定义后使用",
                        "evidence": "fallback evidence",
                        "score": 0.85,
                        "metadata": {"source": "fallback_kg", "reason": "neo4j_unavailable"},
                    }
                ],
                "query": query,
                "route_trace": ["entity_detect", "alias_expand", "cypher_template", "fallback_kg"],
                "debug": {
                    "top_k": top_k,
                    "matched_entity_count": 0,
                    "query_mode": "template_cypher",
                    "expanded_entity_terms": ["NameError", "变量未定义"],
                    "generated_cypher": "",
                    "raw_graph_record_count": 0,
                    "generic_neighbor_used": False,
                    "fallback_used": True,
                    "fallback_reason": "neo4j_unavailable",
                },
            }

        def close(self):
            return None

    monkeypatch.setattr("app.api.graph_query.GraphQueryService", FakeGraphQueryService)
    client = TestClient(create_app())
    resp = client.post("/graph_query", json={"query": "NameError 怎么处理", "top_k": 5})
    assert resp.status_code == 200
    data = resp.json()
    assert data["records"]
    assert data["debug"]["fallback_used"] is True


def test_graph_query_typical_queries_return_evidence_or_fallback(monkeypatch):
    class FakeGraphQueryService:
        def query(self, query, entity_terms=None, top_k=5):
            mapping = {
                "NameError": {
                    "entity": "NameError",
                    "entity_type": "ErrorType",
                    "relation": "HAS_SOLUTION",
                    "target": "检查变量是否先定义后使用",
                    "evidence": "NameError 通常表示变量或函数名在使用前未定义。",
                    "score": 0.95,
                    "metadata": {"source": "neo4j_core_seed", "cypher_template": "core_seed_topic_query", "node_id": "n3"},
                },
                "for循环": {
                    "entity": "for循环",
                    "entity_type": "KnowledgePoint",
                    "relation": "COMMON_MISUSE",
                    "target": "循环边界、缩进和变量更新错误",
                    "evidence": "for循环常见问题包括 range 边界理解错误、循环体缩进错误、循环变量更新位置错误。",
                    "score": 1.0,
                    "metadata": {"source": "neo4j_core_seed", "cypher_template": "core_seed_topic_query", "node_id": "n4"},
                },
                "条件判断": {
                    "entity": "条件判断",
                    "entity_type": "KnowledgePoint",
                    "relation": "COMMON_MISUSE",
                    "target": "条件表达式和分支结构混淆",
                    "evidence": "条件判断常见问题包括比较运算符使用错误。",
                    "score": 1.0,
                    "metadata": {"source": "neo4j_core_seed", "seed_version": "v1"},
                },
                "变量定义": {
                    "entity": "变量定义",
                    "entity_type": "KnowledgePoint",
                    "relation": "RELATED_ERROR",
                    "target": "变量未定义或命名不一致",
                    "evidence": "变量定义相关错误常见于先使用后定义。",
                    "score": 1.0,
                    "metadata": {"source": "neo4j_core_seed", "seed_version": "v1"},
                },
            }
            record = None
            for key in mapping:
                if key in query:
                    record = mapping[key]
                    break
            return {
                "records": [record] if record else [mapping["变量定义"]],
                "query": query,
                "route_trace": [
                    "entity_detect",
                    "alias_expand",
                    "intent_classify",
                    "cypher_template",
                    "graph_query",
                    "rerank",
                ]
                + ([] if record else ["fallback_kg"]),
                "debug": {
                    "top_k": top_k,
                    "matched_entity_count": 1 if record else 0,
                    "query_mode": "template_cypher",
                    "kg_query_intent": "code_error" if "NameError" in query else "knowledgepoint_misuse",
                    "kg_query_topic": (
                        "name_error"
                        if "NameError" in query
                        else "for_loop"
                        if "for循环" in query
                        else "condition"
                        if "条件判断" in query
                        else "variable_definition"
                    ),
                    "selected_entity": record["entity"] if record else "变量定义",
                    "selected_entity_source": "detected_entity",
                    "selected_entity_reason": "matched query tokens",
                    "selected_entity_score_breakdown": {"topic_keyword_bonus": 20},
                    "template_attempts": [{"entity": record["entity"] if record else "变量定义", "template": "knowledgepoint_common_misuse", "raw_count": 1}],
                    "expanded_entity_terms": [query],
                    "generated_cypher": "MATCH ...",
                    "raw_graph_record_count": 0 if not record else 1,
                    "generic_neighbor_used": False,
                    "fallback_used": False if record else True,
                    "fallback_reason": None if record else "empty_graph_records",
                    "rerank_applied": True,
                    "top_record_reason": "relation priority and keyword match",
                    "ranking_reason": "relevance score rerank",
                    "neo4j_top1_quality": "high" if record else "low",
                    "fallback_promoted_to_top1": False if record else True,
                    "core_seed_query_used": True,
                    "core_seed_record_count": 3,
                    "core_seed_topic": (
                        "name_error"
                        if "NameError" in query
                        else "for_loop"
                        if "for循环" in query
                        else "condition"
                        if "条件判断" in query
                        else "variable_definition"
                    ),
                    "core_seed_selected_entity": record["entity"] if record else "变量定义",
                    "final_selected_entity": record["entity"] if record else "变量定义",
                    "final_selected_entity_source": "neo4j_core_seed",
                    "final_top1_entity": record["entity"] if record else "变量定义",
                    "final_top1_relation": record["relation"] if record else "RELATED_ERROR",
                    "final_top1_source": "neo4j_core_seed",
                    "core_seed_ranking_applied": True,
                    "core_seed_score_breakdown": {"topic_entity_exact_match": 200},
                    "selected_entity_before_core_seed": record["entity"] if record else "变量定义",
                    "selected_entity_overridden_by_core_seed": False,
                    "quality_pass": True,
                },
            }

        def close(self):
            return None

    monkeypatch.setattr("app.api.graph_query.GraphQueryService", FakeGraphQueryService)
    client = TestClient(create_app())
    cases = [
        "NameError 变量未定义",
        "for循环 常用工具",
        "条件判断 常见误区",
        "变量定义 常见错误",
    ]
    for query in cases:
        resp = client.post("/graph_query", json={"query": query, "top_k": 5})
        assert resp.status_code == 200
        data = resp.json()
        assert "records" in data and "debug" in data
        assert isinstance(data["records"], list) and len(data["records"]) > 0
        required = {"entity", "entity_type", "relation", "target", "evidence", "score", "metadata"}
        assert required.issubset(set(data["records"][0].keys()))
        for key in [
            "expanded_entity_terms",
            "generated_cypher",
            "raw_graph_record_count",
            "generic_neighbor_used",
            "fallback_used",
            "kg_query_intent",
            "kg_query_topic",
            "selected_entity",
            "selected_entity_source",
            "selected_entity_reason",
            "selected_entity_score_breakdown",
            "template_attempts",
            "rerank_applied",
            "top_record_reason",
            "ranking_reason",
            "neo4j_top1_quality",
            "fallback_promoted_to_top1",
            "quality_pass",
            "core_seed_query_used",
            "core_seed_record_count",
            "core_seed_topic",
            "core_seed_selected_entity",
            "final_selected_entity",
            "final_selected_entity_source",
            "final_top1_entity",
            "final_top1_relation",
            "final_top1_source",
            "core_seed_ranking_applied",
            "core_seed_score_breakdown",
        ]:
            assert key in data["debug"]
        assert data["debug"]["quality_pass"] is True
        top1 = data["records"][0]
        assert "解决方案:#" not in top1["evidence"]
        assert "文档编号：EDU-KG" not in top1["evidence"]
        if "NameError" in query:
            assert data["debug"]["kg_query_intent"] == "code_error"
            assert data["debug"]["kg_query_topic"] == "name_error"
            assert (
                top1["entity"] == "NameError"
                or top1["metadata"].get("source") == "fallback_kg"
                or top1["relation"] in ["HAS_SOLUTION", "RELATED_ERROR", "CAUSES"]
            )
            assert top1["relation"] != "ALIAS_OF"
            assert data["debug"]["selected_entity"] != "索引超出范围_排查说明"
        if "for循环" in query:
            assert data["debug"]["kg_query_intent"] == "knowledgepoint_misuse"
            assert data["debug"]["kg_query_topic"] == "for_loop"
            assert top1["metadata"].get("source") == "neo4j_core_seed"
            assert top1["entity"] == "for循环"
            assert (
                "for循环" in top1["entity"]
                or "循环" in top1["entity"]
                or top1["relation"] in ["COMMON_MISUSE", "HAS_SOLUTION", "RELATED_ERROR"]
                or top1["metadata"].get("source") == "fallback_kg"
            )
            assert "Pygame入门_游戏主循环_模块导入教学讲义_v2.0" not in top1["entity"] or data["debug"]["fallback_promoted_to_top1"]
            assert data["debug"]["selected_entity"] != "索引超出范围_排查说明"
        if "条件判断" in query:
            assert data["debug"]["kg_query_intent"] == "knowledgepoint_misuse"
            assert data["debug"]["kg_query_topic"] == "condition"
            assert top1["metadata"].get("source") == "neo4j_core_seed"
            assert top1["entity"] == "条件判断"
            assert (
                "条件判断" in top1["entity"]
                or "if" in top1["entity"]
                or top1["relation"] in ["COMMON_MISUSE", "HAS_SOLUTION", "RELATED_ERROR"]
                or top1["metadata"].get("source") == "fallback_kg"
            )
            assert data["debug"]["selected_entity"] != "索引超出范围_排查说明"
        if "变量定义" in query:
            assert data["debug"]["kg_query_intent"] in {"knowledgepoint_misuse", "knowledgepoint_error"}
            assert data["debug"]["kg_query_topic"] == "variable_definition"
            assert top1["metadata"].get("source") == "neo4j_core_seed"
            assert top1["entity"] in {"变量定义", "变量"}
            assert "变量" in top1["entity"]
            assert top1["entity"] != "NameError"
            assert "条件判断_变量教学讲义" not in top1["entity"]
            assert not (top1["relation"] == "ALIAS_OF" and top1["entity"] == top1["target"])
            assert data["debug"]["selected_entity"] != "索引超出范围_排查说明"


def test_ready_endpoint(monkeypatch):
    class FakeNeo4jRepository:
        def get_graph_counts(self):
            return {"node_count": 1348, "relation_count": 3718}

        def close(self):
            return None

    monkeypatch.setattr("app.main.Neo4jRepository", FakeNeo4jRepository)
    client = TestClient(create_app())
    resp = client.get("/ready")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ready"
    assert data["neo4j_connected"] is True
    assert data["graph_node_count"] == 1348
    assert data["graph_relation_count"] == 3718


def test_seed_core_kg_dry_run():
    root = Path(__file__).resolve().parents[1]
    script = root / "scripts" / "seed_core_kg.py"
    result = subprocess.run([sys.executable, str(script), "--dry-run"], capture_output=True, text=True, check=True)
    assert "seed_version" in result.stdout
