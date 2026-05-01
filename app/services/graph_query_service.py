from __future__ import annotations

import re

from neo4j.exceptions import Neo4jError

from app.services.qa_service import QAService


class GraphQueryService:
    """Evidence-only graph query service for remote adapters."""

    RELATION_BY_INTENT = {
        "knowledgepoint_to_error_reason": "CAUSES",
        "error_to_solution": "HAS_SOLUTION",
        "knowledgepoint_prerequisite": "PREREQUISITE_OF",
        "knowledgepoint_applies_to_course": "APPLIES_TO",
        "knowledgepoint_applies_to_scenario": "APPLIES_TO",
        "knowledgepoint_related_tool": "RELATED_TOOL",
        "knowledgepoint_common_misuse": "COMMON_MISUSE",
    }

    ENTITY_TYPE_BY_LABEL = {
        "KnowledgePoint": "KnowledgePoint",
        "ErrorType": "ErrorType",
        "Solution": "Solution",
        "CourseSection": "CourseSection",
        "TeachingScenario": "TeachingScenario",
        "ToolOrAPI": "ToolOrAPI",
        "SyntaxPoint": "SyntaxPoint",
    }
    TEXT_FIELDS = ["name", "title", "entity_name", "text", "content"]
    ALIAS_GROUPS = {
        "nameerror": ["NameError", "变量未定义", "名称未定义", "变量名错误", "函数名未定义"],
        "typeerror": ["TypeError", "类型错误", "类型不匹配", "参数类型错误"],
        "syntaxerror": ["SyntaxError", "语法错误", "缩进错误", "冒号缺失"],
        "for循环": ["for循环", "循环", "遍历", "range", "for"],
        "条件判断": ["条件判断", "if语句", "if", "分支结构", "判断条件"],
        "变量定义": ["变量定义", "变量", "赋值", "命名规范"],
    }
    FALLBACK_RECORDS = {
        "nameerror": {
            "entity": "NameError",
            "entity_type": "ErrorType",
            "relation": "HAS_SOLUTION",
            "target": "检查变量或函数是否先定义后使用",
            "evidence": "NameError 通常表示变量或函数名在使用前未定义，也可能是拼写、大小写或作用域问题。课堂上可以引导学生先定位报错行，再检查定义顺序、命名一致性和作用域。",
            "score": 0.9,
        },
        "for循环": {
            "entity": "for循环",
            "entity_type": "KnowledgePoint",
            "relation": "COMMON_MISUSE",
            "target": "循环边界、缩进和变量更新错误",
            "evidence": "for循环常见问题包括 range 边界理解错误、循环体缩进错误、循环变量更新位置错误。课堂上可以通过逐行跟踪变量变化帮助学生理解执行过程。",
            "score": 0.85,
        },
        "条件判断": {
            "entity": "条件判断",
            "entity_type": "KnowledgePoint",
            "relation": "COMMON_MISUSE",
            "target": "条件表达式和分支结构混淆",
            "evidence": "条件判断常见问题包括比较运算符使用错误、if/elif/else 结构混淆、缩进导致分支范围错误。可以通过流程图辅助学生理解条件分支。",
            "score": 0.85,
        },
        "变量定义": {
            "entity": "变量定义",
            "entity_type": "KnowledgePoint",
            "relation": "RELATED_ERROR",
            "target": "变量未定义或命名不一致",
            "evidence": "变量定义相关错误常见于先使用后定义、变量名拼写不一致、大小写不一致以及作用域理解不足。",
            "score": 0.85,
        },
        "type_error": {
            "entity": "TypeError",
            "entity_type": "ErrorType",
            "relation": "HAS_SOLUTION",
            "target": "检查数据类型、参数类型和类型转换",
            "evidence": "TypeError 常见于参数类型不匹配或混合类型直接运算。建议先核对输入类型，再做显式类型转换。",
            "score": 0.85,
        },
        "syntax_error": {
            "entity": "SyntaxError",
            "entity_type": "ErrorType",
            "relation": "HAS_SOLUTION",
            "target": "检查冒号、括号、缩进和语法结构",
            "evidence": "SyntaxError 常见于冒号缺失、括号未闭合或缩进不一致。课堂上建议先定位首个报错行再逐行检查。",
            "score": 0.85,
        },
    }
    RELATION_PRIORITY = {
        "HAS_SOLUTION": 100,
        "COMMON_MISUSE": 95,
        "CAUSES": 90,
        "RELATED_ERROR": 85,
        "PREREQUISITE_OF": 80,
        "APPLIES_TO": 75,
        "CONTAINS": 60,
        "RELATED_TO": 55,
        "ALIAS_OF": 20,
    }
    CODE_ERROR_TERMS = [
        "nameerror",
        "typeerror",
        "syntaxerror",
        "indexerror",
        "keyerror",
        "valueerror",
        "modulenotfounderror",
        "报错",
        "异常",
        "error",
        "traceback",
    ]
    MISUSE_KP_TERMS = ["for循环", "循环", "条件判断", "if语句", "变量定义", "变量", "列表", "字典"]
    MISUSE_TRIGGER_TERMS = ["常见错误", "解决方法", "易错点", "怎么讲", "怎么理解", "排查"]
    CONCEPT_LABEL_BONUS = {"SyntaxPoint": 20, "CourseSection": 18, "ErrorType": 22, "KnowledgePoint": 24}
    TOPIC_KEYWORDS = {
        "name_error": ["nameerror", "未定义变量", "变量名错误", "命名错误", "函数名未定义"],
        "for_loop": ["for循环", "循环", "range", "变量更新", "循环边界", "缩进"],
        "condition": ["条件判断", "if语句", "分支", "条件表达式"],
        "variable_definition": ["变量定义", "变量", "赋值", "命名规范", "未定义变量"],
        "type_error": ["typeerror", "类型错误", "类型不匹配", "参数类型"],
        "syntax_error": ["syntaxerror", "语法错误", "缩进错误", "冒号", "括号"],
    }
    TOPIC_RELATION_PRIORITY = {
        "name_error": {"HAS_SOLUTION": 100, "RELATED_ERROR": 90, "CAUSES": 80},
        "for_loop": {"COMMON_MISUSE": 100, "HAS_SOLUTION": 90, "CAUSES": 80, "RELATED_ERROR": 70},
        "condition": {"COMMON_MISUSE": 100, "HAS_SOLUTION": 90, "CAUSES": 80, "RELATED_ERROR": 70},
        "variable_definition": {"COMMON_MISUSE": 100, "RELATED_ERROR": 90, "HAS_SOLUTION": 80, "CAUSES": 70, "PREREQUISITE_OF": 60},
    }
    TOPIC_PRIMARY_ENTITY = {
        "name_error": ["NameError", "未定义变量", "变量名错误", "变量"],
        "for_loop": ["for循环", "循环"],
        "condition": ["条件判断", "if语句"],
        "variable_definition": ["变量定义", "变量", "未定义变量", "变量名错误"],
    }

    def __init__(self, qa_service: QAService | None = None) -> None:
        self.qa_service = qa_service
        self._owns_qa_service = qa_service is None
        self._init_error: str | None = None
        if self.qa_service is None:
            try:
                self.qa_service = QAService()
            except Exception as exc:  # pragma: no cover - exercised by integration behavior
                self._init_error = str(exc)
                self.qa_service = None

    def query(self, query: str, entity_terms: list[str] | None = None, top_k: int = 5) -> dict:
        input_entity_terms = [x.strip() for x in (entity_terms or []) if x and x.strip()]
        expanded_entity_terms = self._expand_entity_terms(query, input_entity_terms)
        merged_query = self._merge_query_and_entity_terms(query, expanded_entity_terms)
        route_trace = ["entity_detect", "alias_expand", "cypher_template"]
        debug_payload = {
            "top_k": top_k,
            "query_mode": "template_cypher",
            "original_query": query,
            "input_entity_terms": input_entity_terms,
            "expanded_entity_terms": expanded_entity_terms,
            "detected_entities": [],
            "selected_template": None,
            "generated_cypher": "",
            "cypher_params": {},
            "raw_graph_record_count": 0,
            "cleaned_record_count": 0,
            "fallback_used": False,
            "fallback_reason": None,
            "generic_neighbor_used": False,
            "generic_neighbor_record_count": 0,
            "matched_entity_count": 0,
            "kg_query_intent": "",
            "selected_entity": "",
            "selected_entity_label": "",
            "selected_entity_score": 0,
            "selected_entity_matched_term": "",
            "template_attempts": [],
            "final_source": "template_cypher",
            "generic_neighbor_candidates": 0,
            "generic_neighbor_filtered_count": 0,
            "generic_neighbor_top_relation": "",
            "rerank_applied": False,
            "top_record_reason": "",
            "selected_entity_source": "",
            "selected_entity_reason": "",
            "generic_top1_low_value": False,
            "fallback_promoted_to_top1": False,
            "ranking_reason": "",
            "kg_query_topic": "",
            "entity_candidate_scores": [],
            "selected_entity_score_breakdown": {},
            "neo4j_top1_quality": "unknown",
            "neo4j_top1_quality_reason": "",
            "fallback_promoted_reason": "",
            "core_seed_query_used": False,
            "core_seed_record_count": 0,
            "core_seed_topic": "",
            "core_seed_selected_entity": "",
            "final_selected_entity": "",
            "final_selected_entity_source": "",
            "final_top1_entity": "",
            "final_top1_relation": "",
            "final_top1_source": "",
            "core_seed_ranking_applied": False,
            "core_seed_score_breakdown": {},
            "selected_entity_before_core_seed": "",
            "selected_entity_overridden_by_core_seed": False,
        }
        route_trace.append("intent_classify")

        if self.qa_service is None:
            return self._finalize_with_fallback(
                query=query, route_trace=route_trace, debug_payload=debug_payload, reason=f"neo4j_unavailable: {self._init_error or 'init_failed'}"
            )

        try:
            kg_query_intent = self._classify_kg_query_intent(merged_query, expanded_entity_terms)
            debug_payload["kg_query_intent"] = kg_query_intent
            kg_query_topic = self._classify_kg_query_topic(merged_query, expanded_entity_terms)
            debug_payload["kg_query_topic"] = kg_query_topic
            debug_payload["core_seed_topic"] = kg_query_topic
            intent_type = self._select_template(kg_query_intent)
            detected_entities, _ = self.qa_service._detect_entities(merged_query, intent_type)
            matched_nodes = self.qa_service._match_nodes(detected_entities, merged_query, intent_type)
            property_detected = self._detect_entities_by_properties(expanded_entity_terms, top_k=max(10, top_k * 2))
            debug_payload["detected_entities"] = property_detected
            debug_payload["matched_entity_count"] = len(matched_nodes)
            fallback_topic = self._fallback_topic(expanded_entity_terms)
            anchor_node, entity_source, entity_reason = self._select_anchor_entity(
                matched_nodes=matched_nodes,
                property_detected=property_detected,
                expanded_terms=expanded_entity_terms,
                fallback_topic=fallback_topic,
                topic=kg_query_topic,
            )
            debug_payload["selected_entity_source"] = entity_source
            debug_payload["selected_entity_reason"] = entity_reason
            debug_payload["entity_candidate_scores"] = self._entity_candidate_scores(
                matched_nodes=matched_nodes,
                property_detected=property_detected,
                expanded_terms=expanded_entity_terms,
                topic=kg_query_topic,
            )
            if anchor_node:
                debug_payload["selected_entity"] = anchor_node.get("name", "")
                debug_payload["selected_entity_label"] = anchor_node.get("label", "")
                debug_payload["selected_entity_score"] = anchor_node.get("score", 0)
                debug_payload["selected_entity_matched_term"] = anchor_node.get("matched_term", "")
                debug_payload["selected_entity_score_breakdown"] = anchor_node.get("score_breakdown", {})
                debug_payload["selected_entity_before_core_seed"] = anchor_node.get("name", "")

            core_seed_records = self._query_core_seed_topic(kg_query_topic, top_k)
            debug_payload["core_seed_query_used"] = True
            debug_payload["core_seed_record_count"] = len(core_seed_records)
            if core_seed_records:
                debug_payload["selected_template"] = "core_seed_topic_query"
                debug_payload["core_seed_selected_entity"] = core_seed_records[0].get("entity", "")
                reranked_records, top_record_reason, ranking_reason, top_breakdown = self._rerank_core_seed_records(
                    core_seed_records, query, expanded_entity_terms, kg_query_intent, kg_query_topic
                )
                debug_payload["rerank_applied"] = True
                debug_payload["core_seed_ranking_applied"] = True
                debug_payload["top_record_reason"] = top_record_reason
                debug_payload["ranking_reason"] = ranking_reason
                debug_payload["core_seed_score_breakdown"] = top_breakdown
                debug_payload["final_source"] = "neo4j_core_seed"
                debug_payload["final_selected_entity"] = reranked_records[0].get("entity", "")
                debug_payload["final_selected_entity_source"] = "neo4j_core_seed"
                debug_payload["final_top1_entity"] = reranked_records[0].get("entity", "")
                debug_payload["final_top1_relation"] = reranked_records[0].get("relation", "")
                debug_payload["final_top1_source"] = reranked_records[0].get("metadata", {}).get("source", "")
                if debug_payload.get("selected_entity") and debug_payload["selected_entity"] != debug_payload["final_selected_entity"]:
                    debug_payload["selected_entity_overridden_by_core_seed"] = True
                    debug_payload["selected_entity"] = debug_payload["final_selected_entity"]
                route_trace.extend(["graph_query", "rerank"])
                return {"records": reranked_records[:top_k], "query": query, "route_trace": route_trace, "debug": debug_payload}

            template_candidates = self._template_candidates(kg_query_intent, intent_type)
            all_records: list[dict] = []
            for template in template_candidates:
                if not anchor_node:
                    break
                strict_match = anchor_node.get("match_stage") in {"exact", "normalized", "alias", "class_alias"}
                cypher, params = self.qa_service._build_cypher(template, anchor_node["name"], strict_match)
                route_trace.append("graph_query")
                rows = self.qa_service.neo4j_repo.run_query(cypher, params)
                cleaned = self.qa_service._clean_graph_records(template, rows)
                cleaned = self.qa_service._trim_records_by_confidence(template, cleaned)
                records = self._build_records(template, anchor_node, cleaned, top_k)
                debug_payload["selected_template"] = template
                debug_payload["generated_cypher"] = cypher
                debug_payload["cypher_params"] = params
                debug_payload["raw_graph_record_count"] = len(rows)
                debug_payload["cleaned_record_count"] = len(records)
                debug_payload["template_attempts"].append(
                    {
                        "entity": anchor_node.get("name", ""),
                        "entity_label": anchor_node.get("label", ""),
                        "entity_source": entity_source,
                        "template": template,
                        "raw_count": len(rows),
                    }
                )
                if records:
                    all_records = records
                    break

            if not all_records:
                route_trace.append("generic_neighbor_query")
                generic_records, generic_candidate_count, generic_filtered_count = self._generic_neighbor_query(expanded_entity_terms, top_k)
                debug_payload["generic_neighbor_used"] = True
                debug_payload["final_source"] = "generic_neighbor"
                debug_payload["generic_neighbor_record_count"] = len(generic_records)
                debug_payload["generic_neighbor_candidates"] = generic_candidate_count
                debug_payload["generic_neighbor_filtered_count"] = generic_filtered_count
                debug_payload["generic_neighbor_top_relation"] = generic_records[0].get("relation", "") if generic_records else ""
                debug_payload["generic_top1_low_value"] = self._is_low_value_generic_top1(generic_records, kg_query_intent)
                if self._needs_fallback_top1(generic_records, kg_query_intent, expanded_entity_terms):
                    fallback_records = self._build_fallback_records(
                        expanded_entity_terms, "no_high_relevance_graph_record", topic_hint=fallback_topic
                    )
                    generic_records = fallback_records + generic_records
                    debug_payload["fallback_used"] = True
                    debug_payload["fallback_reason"] = "no_high_relevance_graph_record"
                    debug_payload["fallback_promoted_to_top1"] = True
                    debug_payload["fallback_promoted_reason"] = "generic_top1_low_value_or_topic_mismatch"
                    if "fallback_kg" not in route_trace:
                        route_trace.append("fallback_kg")
                if generic_records:
                    reranked_records, top_record_reason, ranking_reason = self._rerank_records(
                        generic_records, query, expanded_entity_terms, kg_query_intent, kg_query_topic
                    )
                    debug_payload["rerank_applied"] = True
                    debug_payload["top_record_reason"] = top_record_reason
                    debug_payload["ranking_reason"] = ranking_reason
                    route_trace.append("rerank")
                    return {
                        "records": reranked_records[:top_k],
                        "query": query,
                        "route_trace": route_trace,
                        "debug": debug_payload,
                    }
                return self._finalize_with_fallback(
                    query=query,
                    route_trace=route_trace,
                    debug_payload=debug_payload,
                    reason="no_high_relevance_graph_record",
                    expanded_terms=expanded_entity_terms,
                )

            reranked_records, top_record_reason, ranking_reason = self._rerank_records(
                all_records, query, expanded_entity_terms, kg_query_intent, kg_query_topic
            )
            quality, quality_reason = self._assess_top1_quality(
                reranked_records, kg_query_intent, kg_query_topic, query, expanded_entity_terms
            )
            debug_payload["neo4j_top1_quality"] = quality
            debug_payload["neo4j_top1_quality_reason"] = quality_reason
            if quality == "low":
                fallback_records = self._build_fallback_records(
                    expanded_entity_terms, "no_high_relevance_graph_record", topic_hint=fallback_topic
                )
                reranked_records = fallback_records + reranked_records
                reranked_records, top_record_reason, ranking_reason = self._rerank_records(
                    reranked_records, query, expanded_entity_terms, kg_query_intent, kg_query_topic
                )
                debug_payload["fallback_promoted_to_top1"] = True
                debug_payload["fallback_promoted_reason"] = quality_reason
                if "fallback_kg" not in route_trace:
                    route_trace.append("fallback_kg")
            debug_payload["rerank_applied"] = True
            debug_payload["top_record_reason"] = top_record_reason
            debug_payload["ranking_reason"] = ranking_reason
            route_trace.append("rerank")
            if reranked_records:
                debug_payload["final_selected_entity"] = reranked_records[0].get("entity", "")
                debug_payload["final_selected_entity_source"] = reranked_records[0].get("metadata", {}).get("source", "")
                debug_payload["final_top1_entity"] = reranked_records[0].get("entity", "")
                debug_payload["final_top1_relation"] = reranked_records[0].get("relation", "")
                debug_payload["final_top1_source"] = reranked_records[0].get("metadata", {}).get("source", "")
            return {"records": reranked_records[:top_k], "query": query, "route_trace": route_trace, "debug": debug_payload}
        except (Neo4jError, OSError, RuntimeError) as exc:
            return self._finalize_with_fallback(
                query=query,
                route_trace=route_trace,
                debug_payload=debug_payload,
                reason=f"neo4j_query_failed: {exc}",
                expanded_terms=expanded_entity_terms,
            )
        except Exception as exc:  # pragma: no cover
            return self._finalize_with_fallback(
                query=query,
                route_trace=route_trace,
                debug_payload=debug_payload,
                reason=f"graph_query_failed: {exc}",
                expanded_terms=expanded_entity_terms,
            )

    def close(self) -> None:
        if self._owns_qa_service and self.qa_service is not None:
            self.qa_service.close()

    def _build_records(self, intent_type: str, anchor_node: dict, rows: list[dict], top_k: int) -> list[dict]:
        relation = self.RELATION_BY_INTENT.get(intent_type, "RELATED_TO")
        entity = anchor_node.get("name", "")
        entity_type = self.ENTITY_TYPE_BY_LABEL.get(anchor_node.get("label", ""), anchor_node.get("label", "Unknown"))
        score_base = max(0.0, min(1.0, float(anchor_node.get("score", 0)) / 200.0))

        records = []
        for idx, row in enumerate(rows[:top_k]):
            target, evidence = self._extract_target_and_evidence(intent_type, row)
            if not target:
                continue
            evidence = self._clean_evidence_text(evidence, "")
            record_score = self._row_score(score_base, row)
            records.append(
                {
                    "entity": entity,
                    "entity_type": entity_type,
                    "relation": relation,
                    "target": target,
                    "evidence": evidence,
                    "score": record_score,
                    "metadata": {
                        "source": "neo4j",
                        "cypher_template": intent_type,
                        "node_id": f"{entity}:{idx}:{target}",
                    },
                }
            )
        return records

    @staticmethod
    def _extract_target_and_evidence(intent_type: str, row: dict) -> tuple[str, str]:
        if intent_type == "error_to_solution":
            target = row.get("solution", "")
            return target, GraphQueryService._clean_evidence_text(f"{row.get('error_type', '')} 的可用解决方案：{target}", "name_error")
        if intent_type == "knowledgepoint_prerequisite":
            target = row.get("prerequisite", "")
            return target, f"知识点前置依赖：{target}"
        if intent_type == "knowledgepoint_applies_to_course":
            target = row.get("course_target", "")
            return target, f"适用课程/章节：{target}"
        if intent_type == "knowledgepoint_applies_to_scenario":
            target = row.get("scenario_target", "")
            return target, f"适用教学场景：{target}"
        if intent_type == "knowledgepoint_related_tool":
            target = row.get("tool_api", "")
            return target, f"关联工具/API：{target}"
        if intent_type == "knowledgepoint_common_misuse":
            target = row.get("misuse", "")
            return target, GraphQueryService._clean_evidence_text(f"常见误用：{target}", "knowledgepoint_misuse")
        if intent_type == "knowledgepoint_to_error_reason":
            errors = row.get("errors", [])
            if isinstance(errors, list) and errors:
                target = errors[0]
                return target, GraphQueryService._clean_evidence_text(f"相关报错风险：{target}", "syntax_error")
            return "", ""
        target = row.get("target", "")
        return target, f"图谱证据：{target}"

    @staticmethod
    def _row_score(score_base: float, row: dict) -> float:
        confidence = row.get("confidence")
        if confidence not in (None, ""):
            try:
                return round(max(0.0, min(1.0, float(confidence))), 4)
            except (TypeError, ValueError):
                pass
        return round(max(0.1, min(1.0, score_base)), 4)

    @staticmethod
    def _merge_query_and_entity_terms(query: str, entity_terms: list[str]) -> str:
        terms = " ".join([x.strip() for x in entity_terms if x and x.strip()])
        if not terms:
            return query
        return f"{query.strip()} {terms}".strip()

    def _finalize_with_fallback(
        self,
        query: str,
        route_trace: list[str],
        debug_payload: dict,
        reason: str,
        expanded_terms: list[str] | None = None,
    ) -> dict:
        fallback_records = self._build_fallback_records(expanded_terms or [query], reason)
        debug_payload["fallback_used"] = True
        debug_payload["fallback_reason"] = reason
        if "fallback_kg" not in route_trace:
            route_trace.append("fallback_kg")
        return {
            "records": fallback_records,
            "query": query,
            "route_trace": route_trace,
            "debug": debug_payload,
        }

    def _expand_entity_terms(self, query: str, entity_terms: list[str]) -> list[str]:
        base_terms = [query] + entity_terms + re.findall(r"[A-Za-z0-9_\-\u4e00-\u9fff]{2,20}", query)
        expanded: list[str] = []
        lowered = [x.lower() for x in base_terms]
        for term in base_terms:
            t = term.strip()
            if t and t not in expanded:
                expanded.append(t)
        for key, aliases in self.ALIAS_GROUPS.items():
            if any(key in item.lower() or any(alias.lower() in item.lower() for alias in aliases) for item in lowered):
                for alias in aliases:
                    if alias not in expanded:
                        expanded.append(alias)
        return expanded[:40]

    def _classify_kg_query_intent(self, merged_query: str, expanded_terms: list[str]) -> str:
        text = f"{merged_query} {' '.join(expanded_terms)}".lower()
        has_code_error = any(k in text for k in self.CODE_ERROR_TERMS)
        has_kp = any(k in text for k in self.MISUSE_KP_TERMS)
        has_misuse_trigger = any(k in text for k in self.MISUSE_TRIGGER_TERMS)
        has_english_exception = any(k in text for k in ["nameerror", "typeerror", "syntaxerror", "indexerror", "keyerror", "valueerror", "modulenotfounderror"])
        if has_code_error and has_kp and has_misuse_trigger:
            return "code_error" if has_english_exception else "knowledgepoint_misuse"
        if has_code_error:
            return "code_error"
        if any(k in text for k in ["前置知识", "先学什么", "依赖", "前置"]):
            return "prerequisite"
        if any(k in text for k in ["适用课程", "课程章节", "教学场景"]):
            return "course_application"
        if has_kp and has_misuse_trigger:
            return "knowledgepoint_misuse"
        return "knowledgepoint_misuse"

    def _classify_kg_query_topic(self, merged_query: str, expanded_terms: list[str]) -> str:
        text = f"{merged_query} {' '.join(expanded_terms)}".lower()
        if any(k in text for k in ["nameerror", "变量未定义", "函数名未定义"]):
            return "name_error"
        if any(k in text for k in ["for循环", "循环", "range"]):
            return "for_loop"
        if any(k in text for k in ["条件判断", "if语句", "分支结构"]):
            return "condition"
        if any(k in text for k in ["变量定义", "变量", "赋值", "命名规范"]):
            return "variable_definition"
        if any(k in text for k in ["typeerror", "类型错误", "类型不匹配"]):
            return "type_error"
        if any(k in text for k in ["syntaxerror", "语法错误", "缩进错误"]):
            return "syntax_error"
        return "variable_definition"

    def _select_template(self, kg_query_intent: str) -> str:
        if kg_query_intent == "code_error":
            return "error_to_solution"
        if kg_query_intent == "prerequisite":
            return "knowledgepoint_prerequisite"
        if kg_query_intent == "course_application":
            return "knowledgepoint_applies_to_course"
        return "knowledgepoint_common_misuse"

    def _template_candidates(self, kg_query_intent: str, selected_template: str) -> list[str]:
        if kg_query_intent == "code_error":
            return ["error_to_solution", "knowledgepoint_to_error_reason", "knowledgepoint_common_misuse"]
        if kg_query_intent == "prerequisite":
            return ["knowledgepoint_prerequisite", "knowledgepoint_common_misuse"]
        if kg_query_intent == "course_application":
            return ["knowledgepoint_applies_to_course", "knowledgepoint_applies_to_scenario"]
        return [
            "knowledgepoint_common_misuse",
            "knowledgepoint_to_error_reason",
            "knowledgepoint_prerequisite",
            "knowledgepoint_applies_to_course",
            selected_template,
        ]

    def _detect_entities_by_properties(self, terms: list[str], top_k: int) -> list[dict]:
        if not terms:
            return []
        where_clause = " OR ".join([f"toLower(coalesce(n.{field}, '')) CONTAINS toLower(term)" for field in self.TEXT_FIELDS])
        cypher = (
            "MATCH (n) "
            "UNWIND $terms AS term "
            f"WITH n, term WHERE {where_clause} "
            "RETURN head(labels(n)) AS label, "
            "coalesce(n.name, n.title, n.entity_name, n.text, n.content, '') AS matched_value, "
            "term AS matched_term, "
            "properties(n) AS props "
            "LIMIT $limit"
        )
        rows = self.qa_service.neo4j_repo.run_query(cypher, {"terms": terms, "limit": top_k})
        entities = []
        seen = set()
        for row in rows:
            name = str(row.get("matched_value", "")).strip()
            label = row.get("label") or "GenericEntity"
            key = (label, name)
            if not name or key in seen:
                continue
            seen.add(key)
            props = row.get("props", {}) or {}
            preview = {}
            for k in self.TEXT_FIELDS + ["source_id"]:
                if k in props and props.get(k) not in (None, ""):
                    preview[k] = str(props.get(k))[:80]
            entities.append({"name": name, "label": label, "matched_term": row.get("matched_term", ""), "properties_preview": preview})
            if len(entities) >= top_k:
                break
        return entities

    def _generic_neighbor_query(self, terms: list[str], top_k: int) -> tuple[list[dict], int, int]:
        if not terms:
            return [], 0, 0
        cypher = (
            "MATCH (n) "
            "WHERE any(term IN $terms WHERE "
            "toLower(coalesce(n.name, '')) CONTAINS toLower(term) "
            "OR toLower(coalesce(n.title, '')) CONTAINS toLower(term) "
            "OR toLower(coalesce(n.entity_name, '')) CONTAINS toLower(term) "
            "OR toLower(coalesce(n.text, '')) CONTAINS toLower(term) "
            "OR toLower(coalesce(n.content, '')) CONTAINS toLower(term)"
            ") "
            "OPTIONAL MATCH (n)-[r]-(m) "
            "RETURN labels(n) AS n_labels, properties(n) AS n_props, "
            "type(r) AS rel_type, properties(r) AS r_props, "
            "labels(m) AS m_labels, properties(m) AS m_props "
            "LIMIT $limit"
        )
        rows = self.qa_service.neo4j_repo.run_query(cypher, {"terms": terms, "limit": top_k})
        candidate_count = len(rows)
        records = []
        for row in rows:
            n_props = row.get("n_props") or {}
            m_props = row.get("m_props") or {}
            entity = self._best_text(n_props)
            target = self._best_text(m_props) or entity
            if not entity:
                continue
            rel_type = row.get("rel_type") or "RELATED_TO"
            entity_type = (row.get("n_labels") or ["GenericEntity"])[0]
            evidence = self._clean_evidence_text(f"实体 {entity} 与 {target} 存在关系 {rel_type}。", "")
            records.append(
                {
                    "entity": entity,
                    "entity_type": entity_type,
                    "relation": rel_type,
                    "target": target,
                    "evidence": evidence,
                    "score": 0.7,
                    "metadata": {"source": "neo4j_generic_neighbor", "relation_props": row.get("r_props") or {}},
                }
            )
        filtered = self._filter_generic_records(records)
        sorted_records = sorted(filtered, key=lambda r: self.RELATION_PRIORITY.get(r.get("relation", "RELATED_TO"), 50), reverse=True)
        return sorted_records[:top_k], candidate_count, max(0, candidate_count - len(filtered))

    def _build_fallback_records(self, expanded_terms: list[str], reason: str, topic_hint: str | None = None) -> list[dict]:
        topic = topic_hint or self._fallback_topic(expanded_terms)
        map_topic = {"name_error": "nameerror", "for_loop": "for循环", "condition": "条件判断", "variable_definition": "变量定义"}
        topic_key = map_topic.get(topic, topic)
        if topic_key and topic_key in self.FALLBACK_RECORDS:
            payload = self.FALLBACK_RECORDS[topic_key]
            return [{**payload, "metadata": {"source": "fallback_kg", "reason": reason}}]
        return [
            {
                "entity": "编程问题排查",
                "entity_type": "KnowledgePoint",
                "relation": "RELATED_TO",
                "target": "检查报错位置、变量定义、缩进与语法",
                "evidence": "图谱暂未命中精确证据，建议先定位报错行，再按变量定义、语法结构、作用域顺序进行排查。",
                "score": 0.75,
                "metadata": {"source": "fallback_kg", "reason": reason},
            }
        ]

    def _best_text(self, props: dict) -> str:
        for field in self.TEXT_FIELDS:
            value = props.get(field)
            if value:
                return str(value).strip()
        return ""

    def _filter_generic_records(self, records: list[dict]) -> list[dict]:
        filtered = []
        seen = set()
        for item in records:
            entity = (item.get("entity") or "").strip()
            target = (item.get("target") or "").strip()
            relation = (item.get("relation") or "").strip() or "RELATED_TO"
            if not target:
                continue
            if relation == "ALIAS_OF" and entity == target:
                continue
            key = (entity, relation, target)
            if key in seen:
                continue
            seen.add(key)
            filtered.append(item)
        return filtered

    def _needs_fallback_top1(self, records: list[dict], kg_query_intent: str, expanded_terms: list[str]) -> bool:
        if not records:
            return True
        top = records[0]
        if self._is_low_value_generic_top1(records, kg_query_intent):
            return True
        relation_priority = self.RELATION_PRIORITY.get(top.get("relation", ""), 0)
        if self._fallback_topic(expanded_terms) and relation_priority < 75:
            return True
        return False

    def _fallback_topic(self, expanded_terms: list[str]) -> str | None:
        joined = " ".join(expanded_terms).lower()
        ordered = [
            ("变量定义", ["变量定义"]),
            ("for循环", ["for循环", "循环"]),
            ("条件判断", ["条件判断", "if语句"]),
            ("name_error", ["nameerror", "变量未定义", "函数名未定义"]),
            ("type_error", ["typeerror", "类型错误", "类型不匹配"]),
            ("syntax_error", ["syntaxerror", "语法错误", "缩进错误"]),
            ("indexerror", ["indexerror"]),
        ]
        for topic, keys in ordered:
            if any(k in joined for k in keys):
                return topic if topic in self.FALLBACK_RECORDS else "nameerror"
        return None

    def _rerank_records(
        self, records: list[dict], query: str, expanded_terms: list[str], kg_query_intent: str, kg_query_topic: str
    ) -> tuple[list[dict], str, str]:
        query_terms = set([x.lower() for x in re.findall(r"[A-Za-z0-9_\-\u4e00-\u9fff]{2,20}", query)] + [x.lower() for x in expanded_terms])
        scored = []
        for item in records:
            score = float(item.get("score", 0.5))
            relation = item.get("relation", "RELATED_TO")
            entity = (item.get("entity") or "").lower()
            target = (item.get("target") or "").lower()
            evidence = (item.get("evidence") or "").lower()
            entity_type = item.get("entity_type", "")
            score += self.RELATION_PRIORITY.get(relation, 50) / 200.0
            if any(t and (t in entity or t in target) for t in query_terms):
                score += 0.3
            if any(t and t in evidence for t in query_terms):
                score += 0.2
            if kg_query_intent == "code_error" and entity_type == "ErrorType":
                score += 0.25
            if kg_query_intent == "knowledgepoint_misuse" and entity_type in {"KnowledgePoint", "SyntaxPoint", "CourseSection"}:
                score += 0.2
            if any(k in (entity + target + evidence) for k in self.TOPIC_KEYWORDS.get(kg_query_topic, [])):
                score += 0.25
            item["score"] = round(min(1.0, score), 4)
            scored.append(item)
        scored.sort(key=lambda x: x.get("score", 0), reverse=True)
        top = scored[0] if scored else {}
        source = top.get("metadata", {}).get("source", "unknown")
        reason = (
            f"source={source}; top1 because relation_priority={self.RELATION_PRIORITY.get(top.get('relation',''),0)}"
            f", intent={kg_query_intent}, topic={kg_query_topic}, entity={top.get('entity','')}, score={top.get('score',0)}"
        )
        ranking_reason = "relevance_score = relation priority + query/topic keyword hit + evidence hit + intent-entity_type match"
        return scored, reason, ranking_reason

    def _is_low_value_generic_top1(self, records: list[dict], kg_query_intent: str) -> bool:
        if not records:
            return True
        top = records[0]
        relation = top.get("relation", "")
        entity = top.get("entity", "")
        target = top.get("target", "")
        if relation in {"ALIAS_OF", "CONTAINS"}:
            return True
        if entity == target:
            return True
        if kg_query_intent == "knowledgepoint_misuse" and relation not in {
            "COMMON_MISUSE",
            "HAS_SOLUTION",
            "RELATED_ERROR",
            "CAUSES",
            "PREREQUISITE_OF",
            "APPLIES_TO",
        }:
            return True
        if kg_query_intent == "code_error" and relation not in {"HAS_SOLUTION", "CAUSES", "RELATED_ERROR"}:
            return True
        return False

    def _select_anchor_entity(
        self,
        matched_nodes: list[dict],
        property_detected: list[dict],
        expanded_terms: list[str],
        fallback_topic: str | None,
        topic: str,
    ) -> tuple[dict | None, str, str]:
        candidates = self._entity_candidate_scores(matched_nodes, property_detected, expanded_terms, topic)
        for cand in candidates:
            name = cand["name"]
            if "索引超出范围_排查说明" in name:
                continue
            return (
                {
                    "name": name,
                    "label": cand.get("label", "GenericEntity"),
                    "score": cand.get("score", 0),
                    "matched_term": cand.get("matched_term", ""),
                    "match_stage": cand.get("match_stage", ""),
                    "score_breakdown": cand.get("score_breakdown", {}),
                },
                cand.get("source", "detected_entity"),
                "selected highest concept score candidate",
            )
        topic_map = {"name_error": "nameerror", "for_loop": "for循环", "condition": "条件判断", "variable_definition": "变量定义"}
        fallback_key = topic_map.get(fallback_topic or "", fallback_topic or "")
        if fallback_key and fallback_key in self.FALLBACK_RECORDS:
            payload = self.FALLBACK_RECORDS[fallback_key]
            return (
                {"name": payload["entity"], "label": payload["entity_type"], "score": 100, "matched_term": payload["entity"], "match_stage": "fallback"},
                "fallback_topic",
                f"no high-confidence entity; fallback to topic {fallback_key}",
            )
        return None, "", "no candidate entity"

    def _entity_candidate_scores(
        self, matched_nodes: list[dict], property_detected: list[dict], expanded_terms: list[str], topic: str
    ) -> list[dict]:
        lowered_terms = [x.lower() for x in expanded_terms]
        topic_words = self.TOPIC_KEYWORDS.get(topic, [])
        candidates = []
        for node in matched_nodes:
            candidates.append(
                {
                    "name": str(node.get("name", "")),
                    "label": node.get("label", "GenericEntity"),
                    "matched_term": node.get("query_token", ""),
                    "source": "detected_entity",
                    "match_stage": node.get("match_stage", ""),
                }
            )
        for item in property_detected:
            candidates.append(
                {
                    "name": str(item.get("name", "")),
                    "label": item.get("label", "GenericEntity"),
                    "matched_term": item.get("matched_term", ""),
                    "source": "alias",
                    "match_stage": "property",
                }
            )
        scored = []
        seen = set()
        for cand in candidates:
            name = cand["name"].strip()
            if not name:
                continue
            key = (name, cand["label"])
            if key in seen:
                continue
            seen.add(key)
            breakdown = {}
            score = 0
            if any(name.lower() == t for t in lowered_terms):
                score += 35
                breakdown["exact_term_hit"] = 35
            if any(t in name.lower() for t in lowered_terms):
                score += 18
                breakdown["contains_term_hit"] = 18
            if cand["label"] in self.CONCEPT_LABEL_BONUS:
                score += self.CONCEPT_LABEL_BONUS[cand["label"]]
                breakdown["label_bonus"] = self.CONCEPT_LABEL_BONUS[cand["label"]]
            length = len(name)
            if length <= 8:
                score += 20
                breakdown["short_name_bonus"] = 20
            elif length <= 16:
                score += 10
                breakdown["mid_name_bonus"] = 10
            elif length > 28:
                score -= 25
                breakdown["too_long_penalty"] = -25
            if any(x in name for x in ["教学讲义", "教研复盘"]):
                score -= 30
                breakdown["doc_title_penalty"] = -30
            if re.search(r"v\d+\.\d+", name.lower()):
                score -= 15
                breakdown["version_penalty"] = -15
            if any(k in name.lower() for k in topic_words):
                score += 20
                breakdown["topic_keyword_bonus"] = 20
            if "文档" in name or "讲义" in name:
                score -= 12
                breakdown["document_style_penalty"] = -12
            scored.append({**cand, "score": score, "score_breakdown": breakdown})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:20]

    @staticmethod
    def _clean_evidence_text(text: str, topic: str) -> str:
        cleaned = text or ""
        cleaned = cleaned.replace("解决方案:#", "").replace("文档编号：EDU-KG", "")
        cleaned = re.sub(r"[A-Za-z0-9_]+教学讲义_v\d+\.\d+", "", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" >-")
        if topic == "name_error" and ("未定义变量" in cleaned or "NameError" in cleaned):
            return "未定义变量通常需要检查变量是否先定义后使用、变量名拼写是否一致，以及函数内外作用域是否正确。"
        if "相关报错风险：无效语法" in cleaned or "相关报错风险：语法错误" in cleaned:
            return "该知识点常见风险包括语法结构写错、缩进不一致或关键符号缺失，课堂上可引导学生先定位报错行。"
        return cleaned

    def _assess_top1_quality(
        self, records: list[dict], intent: str, topic: str, query: str, expanded_terms: list[str]
    ) -> tuple[str, str]:
        if not records:
            return "low", "empty_records"
        top = records[0]
        relation = top.get("relation", "")
        entity = top.get("entity", "")
        target = top.get("target", "")
        evidence = top.get("evidence", "")
        source = top.get("metadata", {}).get("source", "")
        high_rel = {"HAS_SOLUTION", "COMMON_MISUSE", "RELATED_ERROR", "CAUSES"}
        text = f"{entity} {target} {evidence}".lower()
        topic_hit = any(k in text for k in self.TOPIC_KEYWORDS.get(topic, []))
        if source == "neo4j" and relation in high_rel and topic_hit and len(entity) <= 24 and "教学讲义" not in entity:
            return "high", "relation_and_topic_match"
        if "教学讲义" in entity or len(entity) > 28:
            return "low", "entity_looks_like_document_title"
        if relation in {"ALIAS_OF", "CONTAINS"}:
            return "low", "relation_low_value"
        if intent == "knowledgepoint_misuse" and not topic_hit:
            return "low", "topic_not_matched"
        return "medium", "partially_matched"

    def _query_core_seed_topic(self, topic: str, top_k: int) -> list[dict]:
        topic_nodes = {
            "name_error": ["NameError", "未定义变量", "变量名错误"],
            "for_loop": ["for循环", "循环边界错误"],
            "condition": ["条件判断", "SyntaxError"],
            "variable_definition": ["变量定义", "变量"],
            "type_error": ["TypeError", "类型不匹配"],
            "syntax_error": ["SyntaxError", "缩进错误"],
        }
        names = topic_nodes.get(topic, [])
        if not names:
            return []
        cypher = (
            "MATCH (s)-[r]->(t) "
            "WHERE s.name IN $names AND r.source = 'core_seed' "
            "AND type(r) IN ['HAS_SOLUTION','RELATED_ERROR','COMMON_MISUSE','CAUSES'] "
            "RETURN s.name AS entity, head(labels(s)) AS entity_type, type(r) AS relation, "
            "t.name AS target, r.confidence AS confidence, r.seed_version AS seed_version "
            "ORDER BY CASE type(r) "
            "WHEN 'HAS_SOLUTION' THEN 0 WHEN 'COMMON_MISUSE' THEN 1 WHEN 'RELATED_ERROR' THEN 2 WHEN 'CAUSES' THEN 3 ELSE 4 END "
            "LIMIT $top_k"
        )
        rows = self.qa_service.neo4j_repo.run_query(cypher, {"names": names, "top_k": top_k})
        records = []
        for row in rows:
            evidence = self._core_seed_evidence(topic, row.get("entity", ""), row.get("relation", ""), row.get("target", ""))
            records.append(
                {
                    "entity": row.get("entity", ""),
                    "entity_type": row.get("entity_type", ""),
                    "relation": row.get("relation", ""),
                    "target": row.get("target", ""),
                    "evidence": evidence,
                    "score": 1.0,
                    "metadata": {
                        "source": "neo4j_core_seed",
                        "seed_version": row.get("seed_version", "v1"),
                        "confidence": float(row.get("confidence", 0.95)),
                    },
                }
            )
        return records

    def _core_seed_evidence(self, topic: str, entity: str, relation: str, target: str) -> str:
        if topic == "for_loop" and relation == "COMMON_MISUSE":
            return "for循环常见问题包括 range 边界理解错误、循环体缩进错误、循环变量更新位置错误。课堂上可以通过逐行跟踪变量变化帮助学生理解执行过程。"
        if topic == "for_loop" and relation == "HAS_SOLUTION":
            return "讲解 for循环时，可以让学生逐行跟踪循环变量的变化，并检查 range 边界、缩进和循环体执行次数。"
        if topic == "variable_definition" and relation == "RELATED_ERROR":
            return "变量定义容易关联未定义变量或命名不一致问题，需要检查变量是否先定义后使用，以及命名是否前后一致。"
        if topic == "variable_definition" and relation == "COMMON_MISUSE":
            return "变量定义相关错误常见于先使用后定义、变量名拼写不一致、大小写不一致以及作用域理解不足。"
        if topic == "condition" and relation == "COMMON_MISUSE":
            return "条件判断常见问题包括比较运算符使用错误、if/elif/else 结构混淆、缩进导致分支范围错误。可以通过流程图辅助学生理解条件分支。"
        if topic == "condition" and relation == "HAS_SOLUTION":
            return "讲解条件判断时，可以用流程图帮助学生理解 if/elif/else 的分支路径，并重点检查条件表达式和比较运算符。"
        if topic == "name_error" and relation == "HAS_SOLUTION":
            return "NameError 通常表示变量或函数名在使用前未定义，也可能是拼写、大小写或作用域问题。课堂上可以引导学生先定位报错行，再检查定义顺序、命名一致性和作用域。"
        return f"{entity} 与 {target} 关系为 {relation}，可作为课堂排查与讲解证据。"

    def _rerank_core_seed_records(
        self, records: list[dict], query: str, expanded_terms: list[str], kg_query_intent: str, kg_query_topic: str
    ) -> tuple[list[dict], str, str, dict]:
        query_text = f"{query} {' '.join(expanded_terms)}".lower()
        rel_priority = self.TOPIC_RELATION_PRIORITY.get(kg_query_topic, {})
        primary_entities = self.TOPIC_PRIMARY_ENTITY.get(kg_query_topic, [])
        scored = []
        for item in records:
            entity = item.get("entity", "")
            relation = item.get("relation", "")
            target = item.get("target", "")
            evidence = item.get("evidence", "")
            breakdown = {}
            score = 0
            if entity in primary_entities:
                score += 200
                breakdown["topic_entity_exact_match"] = 200
            elif any(x in entity for x in primary_entities):
                score += 120
                breakdown["topic_entity_related_match"] = 120
            r_score = rel_priority.get(relation, self.RELATION_PRIORITY.get(relation, 40))
            score += r_score
            breakdown["relation_priority"] = r_score
            if any(k in target.lower() for k in self.TOPIC_KEYWORDS.get(kg_query_topic, [])):
                score += 30
                breakdown["target_keyword_hit"] = 30
            if any(k in evidence.lower() for k in self.TOPIC_KEYWORDS.get(kg_query_topic, [])):
                score += 30
                breakdown["evidence_keyword_hit"] = 30
            if any(k in query_text for k in [entity.lower(), target.lower()]):
                score += 20
                breakdown["query_overlap"] = 20
            item["score"] = round(min(1.0, 0.4 + score / 500.0), 4)
            item["metadata"]["core_seed_rank_score"] = score
            item["metadata"]["core_seed_score_breakdown"] = breakdown
            scored.append((score, item, breakdown))
        scored.sort(key=lambda x: x[0], reverse=True)
        ordered = [x[1] for x in scored]
        top_breakdown = scored[0][2] if scored else {}
        top = ordered[0] if ordered else {}
        reason = (
            f"source={top.get('metadata', {}).get('source','')}; top1 by topic_entity_match + topic_relation_priority, "
            f"entity={top.get('entity','')}, relation={top.get('relation','')}, topic={kg_query_topic}"
        )
        ranking_reason = "core_seed ranking = topic entity exact/related match + topic relation priority + evidence/target keyword hit"
        return ordered, reason, ranking_reason, top_breakdown
