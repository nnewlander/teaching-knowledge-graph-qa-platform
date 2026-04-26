import re

from app.repositories.neo4j_repository import Neo4jRepository


class QAService:
    """Template-based graph QA service with explainable outputs."""

    def __init__(self, neo4j_repo: Neo4jRepository | None = None) -> None:
        self.neo4j_repo = neo4j_repo or Neo4jRepository()
        self.low_confidence_threshold = 55
        self.ambiguous_gap_threshold = 12

    def ask(self, question: str, debug: bool = False) -> dict:
        q = question.strip()
        intent_type = self._classify_intent(q)
        intent_candidates = self._intent_candidates(q)
        detected_entities, entity_candidates = self._detect_entities(q, intent_type)
        matched_nodes = self._match_nodes(detected_entities, q, intent_type)
        matched_nodes_view = self._matched_nodes_for_response(matched_nodes, detected_entities, debug)
        entity_match_scores = [
            {
                "query_token": row.get("query_token"),
                "name": row.get("name"),
                "label": row.get("label"),
                "score": row.get("score"),
                "match_stage": row.get("match_stage"),
            }
            for row in matched_nodes
        ]

        if intent_type == "unknown":
            response = {
                "question": q,
                "detected_entities": detected_entities,
                "matched_nodes": matched_nodes_view,
                "intent_type": intent_type,
                "generated_cypher": "",
                "graph_records": [],
                "natural_language_answer": "暂不支持该问题类型，请改写为知识点/报错/前置依赖/适用课程等问题。",
                "fallback_reason": "intent_not_supported",
            }
            if debug:
                response["debug_details"] = {
                    "entity_candidates": entity_candidates,
                    "entity_match_scores": entity_match_scores,
                    "intent_candidates": intent_candidates,
                    "selected_template_name": None,
                    "cypher_params": {},
                    "raw_graph_records_count": 0,
                    "answer_generation_notes": "intent 未命中模板，直接返回兜底。",
                }
            return response

        anchor_node = self._choose_anchor_node(detected_entities, matched_nodes, intent_type)
        if not anchor_node:
            response = {
                "question": q,
                "detected_entities": detected_entities,
                "matched_nodes": matched_nodes_view,
                "intent_type": intent_type,
                "generated_cypher": "",
                "graph_records": [],
                "natural_language_answer": "未识别到可用实体，请在问题中明确给出知识点或报错名称。",
                "fallback_reason": "entity_not_detected_or_matched",
            }
            if debug:
                response["debug_details"] = {
                    "entity_candidates": entity_candidates,
                    "entity_match_scores": entity_match_scores,
                    "intent_candidates": intent_candidates,
                    "selected_template_name": intent_type,
                    "cypher_params": {},
                    "raw_graph_records_count": 0,
                    "answer_generation_notes": "实体检测/匹配未产出可用锚点。",
                }
            return response
        ambiguity_note = self._check_ambiguity(matched_nodes)
        if ambiguity_note:
            response = {
                "question": q,
                "detected_entities": detected_entities,
                "matched_nodes": matched_nodes_view,
                "intent_type": intent_type,
                "generated_cypher": "",
                "graph_records": [],
                "natural_language_answer": "命中了多个相近概念，请补充更具体的实体描述（例如加上知识点或错误全名）。",
                "fallback_reason": "need_clarification",
            }
            if debug:
                response["debug_details"] = {
                    "entity_candidates": entity_candidates,
                    "entity_match_scores": entity_match_scores,
                    "intent_candidates": intent_candidates,
                    "selected_template_name": None,
                    "cypher_params": {},
                    "raw_graph_records_count": 0,
                    "answer_generation_notes": ambiguity_note,
                    "node_selection_reason": "top2 候选分差过小，避免误答。",
                    "discarded_candidates": matched_nodes[2:8],
                    "sorting_reason": "按 match_stage > score > name_len 排序。",
                }
            return response
        low_conf_threshold = 45 if intent_type == "error_to_solution" else self.low_confidence_threshold
        if anchor_node.get("score", 0) < low_conf_threshold:
            response = {
                "question": q,
                "detected_entities": detected_entities,
                "matched_nodes": matched_nodes_view,
                "intent_type": intent_type,
                "generated_cypher": "",
                "graph_records": [],
                "natural_language_answer": "当前实体匹配置信度较低，建议补充更具体的实体名称后再提问。",
                "fallback_reason": "low_confidence_match",
            }
            if debug:
                response["debug_details"] = {
                    "entity_candidates": entity_candidates,
                    "entity_match_scores": entity_match_scores,
                    "intent_candidates": intent_candidates,
                    "selected_template_name": None,
                    "cypher_params": {},
                    "raw_graph_records_count": 0,
                    "answer_generation_notes": "匹配分过低，触发防误答兜底。",
                    "node_selection_reason": f"最高分 {anchor_node.get('score', 0)} 低于阈值 {low_conf_threshold}。",
                    "discarded_candidates": matched_nodes[:8],
                    "sorting_reason": "按 match_stage > score > name_len 排序。",
                }
            return response

        anchor = anchor_node["name"]
        if intent_type == "knowledgepoint_common_misuse":
            anchor = self._prefer_internal_kp_anchor(anchor, detected_entities, matched_nodes)
        strict_match = anchor_node.get("match_stage") in {"exact", "normalized", "alias", "class_alias"}
        cypher, params = self._build_cypher(intent_type, anchor, strict_match)
        records = self.neo4j_repo.run_query(cypher, params)
        cleaned_records = self._clean_graph_records(intent_type, records)
        cleaned_records = self._trim_records_by_confidence(intent_type, cleaned_records)
        answer_notes = "使用模板化 Cypher 查询，优先最佳节点锚定（非全图 contains 扫描），并对记录做清洗去重后生成自然语言。"
        selected_template_name = intent_type
        if intent_type == "knowledgepoint_common_misuse" and not cleaned_records:
            fallback_records = self._query_common_misuse_fallback(anchor, strict_match)
            fallback_cleaned = self._clean_graph_records(intent_type, fallback_records)
            if fallback_cleaned:
                cleaned_records = fallback_cleaned
                answer_notes = "COMMON_MISUSE 主查询为空，触发同知识点的 SyntaxPoint/ErrorType 兜底查询。"
                selected_template_name = "knowledgepoint_common_misuse_fallback"
        has_payload = self._has_valid_payload(intent_type, cleaned_records)
        if not cleaned_records or not has_payload:
            response = {
                "question": q,
                "detected_entities": detected_entities,
                "matched_nodes": matched_nodes_view,
                "intent_type": intent_type,
                "generated_cypher": cypher,
                "graph_records": [],
                "natural_language_answer": "图谱中暂未检索到有效结果。",
                "fallback_reason": "no_valid_graph_records",
            }
            if debug:
                response["debug_details"] = {
                    "entity_candidates": entity_candidates,
                    "entity_match_scores": entity_match_scores,
                    "intent_candidates": intent_candidates,
                    "selected_template_name": selected_template_name,
                    "cypher_params": params,
                    "raw_graph_records_count": len(records),
                    "answer_generation_notes": "图查询返回为空，或清洗后目标字段为空（如 course_target/misuse/solution）。",
                    "node_selection_reason": f"锚点 {anchor_node.get('name')} 来自阶段 {anchor_node.get('match_stage')}，分数 {anchor_node.get('score')}",
                    "discarded_candidates": matched_nodes[1:8],
                    "sorting_reason": self._sorting_reason(intent_type),
                }
            return response

        answer = self._render_answer(intent_type, anchor, cleaned_records)
        response = {
            "question": q,
            "detected_entities": detected_entities,
            "matched_nodes": matched_nodes_view,
            "intent_type": intent_type,
            "generated_cypher": cypher,
            "graph_records": cleaned_records,
            "natural_language_answer": answer,
            "fallback_reason": None,
        }
        if debug:
            response["debug_details"] = {
                "entity_candidates": entity_candidates,
                "entity_match_scores": entity_match_scores,
                "intent_candidates": intent_candidates,
                "selected_template_name": selected_template_name,
                "cypher_params": params,
                "raw_graph_records_count": len(records),
                "answer_generation_notes": answer_notes,
                "node_selection_reason": f"锚点 {anchor_node.get('name')} 来自阶段 {anchor_node.get('match_stage')}，分数 {anchor_node.get('score')}",
                "discarded_candidates": matched_nodes[1:8],
                "sorting_reason": self._sorting_reason(intent_type),
            }
        return response

    def _classify_intent(self, question: str) -> str:
        if any(k in question for k in ["为什么", "为何"]) and any(k in question for k in ["报错", "错误", "出错", "异常"]):
            return "knowledgepoint_to_error_reason"
        if any(
            k in question
            for k in ["报错", "错误", "异常", "NameError", "TypeError", "怎么处理", "排查", "办法", "怎么解", "怎么修", "变量未定义", "类型错误"]
        ) and any(
            k in question for k in ["解决方案", "怎么解决", "如何解决", "怎么处理", "排查", "办法", "处理", "怎么解", "怎么修", "给个解决办法"]
        ):
            return "error_to_solution"
        if any(k in question for k in ["前置依赖", "前置", "依赖", "学之前", "要会什么", "先学"]):
            return "knowledgepoint_prerequisite"
        if any(k in question for k in ["教学场景", "课堂场景"]):
            return "knowledgepoint_applies_to_scenario"
        if any(k in question for k in ["适用", "对应课程", "哪门课", "哪些课", "模块", "适配", "放在", "属于"]) and any(
            k in question for k in ["课程", "章节", "模块", "课里", "课程章节"]
        ):
            return "knowledgepoint_applies_to_course"
        if re.fullmatch(r"[A-Za-z0-9_\-\u4e00-\u9fff]{2,20}\s*(课程|章节|模块)", question.strip()):
            return "knowledgepoint_applies_to_course"
        if any(k in question for k in ["工具", "API", "api"]) and any(k in question for k in ["关联", "哪些", "什么", "常用", "配套"]):
            return "knowledgepoint_related_tool"
        if any(k in question for k in ["常见误用", "误用", "误区", "写错", "错误写法", "容易混淆"]):
            return "knowledgepoint_common_misuse"
        return "unknown"

    def _detect_entities(self, question: str, intent_type: str) -> tuple[list[dict], list[dict]]:
        entities: list[dict] = []
        candidates: list[dict] = []
        explicit_patterns = [
            ("知识点", r"知识点[:：]?\s*([^\s，。？?；;]+)"),
            ("报错类型", r"(?:报错|错误|异常)[:：]?\s*([^\s，。？?；;]+)"),
            ("quoted", r"[\"“《](.+?)[\"”》]"),
        ]
        for entity_type, pattern in explicit_patterns:
            for value in re.findall(pattern, question):
                value = value.strip()
                if value:
                    candidates.append({"source": "explicit_pattern", "type": entity_type, "name": value})
                    entities.append({"type": entity_type, "name": value})

        if not entities:
            # fallback: use noun-like token between common question words and punctuation
            fallback = re.findall(r"([A-Za-z0-9_\-\u4e00-\u9fff]{2,30})", question)
            stop_words = {"为什么", "容易", "导致", "哪些", "哪个", "什么", "怎么", "如何", "知识点", "报错", "错误", "解决方案", "前置依赖", "课程章节", "工具", "常见误用"}
            fallback_candidates = [x for x in fallback if x not in stop_words]
            if fallback_candidates:
                entity_type = "报错类型" if intent_type == "error_to_solution" else "知识点"
                for item in fallback_candidates[-5:]:
                    candidates.append({"source": "fallback_token", "type": entity_type, "name": item})
                entities.append({"type": entity_type, "name": fallback_candidates[-1]})
        return entities[:5], candidates[:20]

    def _intent_candidates(self, question: str) -> list[dict]:
        checks = [
            ("knowledgepoint_to_error_reason", [("为什么", 2), ("报错", 2), ("错误", 2)]),
            ("error_to_solution", [("报错", 2), ("错误", 2), ("解决方案", 2), ("怎么解决", 3), ("如何解决", 3)]),
            ("knowledgepoint_prerequisite", [("前置依赖", 3), ("前置", 2), ("依赖", 2)]),
            ("knowledgepoint_applies_to_scenario", [("教学场景", 3), ("课堂场景", 3)]),
            ("knowledgepoint_applies_to_course", [("适用", 2), ("课程", 2), ("章节", 2)]),
            ("knowledgepoint_related_tool", [("工具", 2), ("API", 2), ("关联", 2)]),
            ("knowledgepoint_common_misuse", [("常见误用", 3), ("误用", 2), ("误区", 2)]),
        ]
        candidates = []
        for intent, keywords in checks:
            score = 0
            for kw, weight in keywords:
                if kw in question:
                    score += weight
            if score > 0:
                candidates.append({"intent_type": intent, "score": score})
        candidates.sort(key=lambda x: x["score"], reverse=True)
        return candidates

    def _match_nodes(self, detected_entities: list[dict], question: str, intent_type: str) -> list[dict]:
        matched: list[dict] = []
        preferred_label = "ErrorType" if intent_type == "error_to_solution" else "KnowledgePoint"
        for entity in detected_entities:
            token = entity["name"]
            entity_type = entity.get("type", "")
            normalized = self._normalize_text(token)
            candidate_rows = self._query_match_candidates(token, normalized, preferred_label)
            scored = []
            for row in candidate_rows:
                score = self._compute_match_score(token, normalized, row, preferred_label, entity_type)
                row["display_name"] = self._to_display_alias(row["name"])
                row["score"] = score
                scored.append(row)
            scored.sort(key=lambda x: x["score"], reverse=True)
            for row in scored[:8]:
                matched.append({"query_token": token, **row})
        # Deduplicate by label+name while keeping strongest match stage, then best score.
        stage_rank = {"exact": 5, "normalized": 4, "alias": 3, "class_alias": 2, "fuzzy": 1}
        uniq: dict[tuple[str, str], dict] = {}
        for row in matched:
            key = (row.get("label", ""), row.get("name", ""))
            if key not in uniq:
                uniq[key] = row
                continue
            old = uniq[key]
            old_rank = stage_rank.get(old.get("match_stage", "fuzzy"), 0)
            new_rank = stage_rank.get(row.get("match_stage", "fuzzy"), 0)
            if new_rank > old_rank or (new_rank == old_rank and row.get("score", 0) > old.get("score", 0)):
                uniq[key] = row
        merged = sorted(uniq.values(), key=lambda x: x.get("score", 0), reverse=True)
        return merged[:20]

    @staticmethod
    def _matched_nodes_for_response(
        matched_nodes: list[dict], detected_entities: list[dict], debug: bool
    ) -> list[dict]:
        if debug or not matched_nodes:
            return matched_nodes
        entity_type = detected_entities[0].get("type") if detected_entities else ""
        preferred_label = "KnowledgePoint" if entity_type == "知识点" else "ErrorType" if entity_type == "报错类型" else None
        if not preferred_label:
            return matched_nodes[:5]
        preferred = [m for m in matched_nodes if m.get("label") == preferred_label]
        if preferred:
            return preferred[:5]
        return matched_nodes[:5]

    def _query_match_candidates(self, token: str, normalized: str, preferred_label: str) -> list[dict]:
        candidates: list[dict] = []
        queries = [
            (
                "exact",
                """
                MATCH (n)
                WHERE n.name = $token
                RETURN n.name AS name, head(labels(n)) AS label, size(n.name) AS name_len
                LIMIT 20
                """,
                {"token": token},
            ),
            (
                "normalized",
                """
                MATCH (n)
                WHERE toLower(replace(replace(n.name, ' ', ''), '　', '')) = $normalized
                RETURN n.name AS name, head(labels(n)) AS label, size(n.name) AS name_len
                LIMIT 20
                """,
                {"normalized": normalized},
            ),
            (
                "alias",
                """
                MATCH (a)-[:ALIAS_OF]->(b)
                WHERE a.name CONTAINS $token OR b.name CONTAINS $token OR a.name = $token OR b.name = $token
                RETURN b.name AS name, head(labels(b)) AS label, size(b.name) AS name_len
                LIMIT 20
                """,
                {"token": token},
            ),
            (
                "fuzzy",
                """
                MATCH (n)
                WHERE n.name CONTAINS $token OR $token CONTAINS n.name
                RETURN n.name AS name, head(labels(n)) AS label, size(n.name) AS name_len
                ORDER BY CASE WHEN head(labels(n)) = $preferred_label THEN 0 ELSE 1 END, size(n.name) ASC
                LIMIT 30
                """,
                {"token": token, "preferred_label": preferred_label},
            ),
        ]
        if preferred_label == "ErrorType":
            queries.append(
                (
                    "class_alias",
                    """
                    MATCH (n:ErrorType)
                    WHERE n.name STARTS WITH $token
                       OR split(n.name, ':')[0] = $token
                    RETURN n.name AS name, head(labels(n)) AS label, size(n.name) AS name_len
                    LIMIT 30
                    """,
                    {"token": token},
                )
            )
            aliases = self._error_type_aliases(token)
            alias_norms = [self._normalize_text(x) for x in aliases]
            queries.append(
                (
                    "class_alias",
                    """
                    MATCH (n:ErrorType)
                    WHERE any(alias IN $aliases WHERE n.name = alias OR n.name STARTS WITH alias OR n.name CONTAINS alias OR split(n.name, ':')[0] = alias)
                       OR any(norm IN $alias_norms WHERE coalesce(n.normalized_name, toLower(replace(replace(n.name, ' ', ''), '　', ''))) = norm)
                    RETURN n.name AS name, head(labels(n)) AS label, size(n.name) AS name_len
                    LIMIT 40
                    """,
                    {"aliases": aliases, "alias_norms": alias_norms},
                )
            )
        for stage, cypher, params in queries:
            rows = self.neo4j_repo.run_query(cypher, params)
            for row in rows:
                candidates.append({**row, "match_stage": stage})
        return candidates

    def _compute_match_score(
        self, token: str, normalized: str, row: dict, preferred_label: str, entity_type: str
    ) -> int:
        name = row.get("name", "")
        label = row.get("label", "")
        name_norm = self._normalize_text(name)
        score = 0
        if label == preferred_label:
            score += 30
        else:
            score -= 15
        if entity_type == "知识点" and label != "KnowledgePoint":
            score -= 40
        if entity_type == "报错类型" and label != "ErrorType":
            score -= 40
        if name == token:
            score += 120
        elif name_norm == normalized:
            score += 90
        elif token in name or name in token:
            score += 35
        if preferred_label == "ErrorType":
            if name.startswith(token):
                score += 55
            if name.split(":")[0].strip() == token:
                score += 60
        if row.get("match_stage") == "class_alias":
            score += 70
        # Prefer concise, non-title-like names for display anchor.
        if self._looks_like_title(name):
            score -= 40
        if len(name) <= 12:
            score += 25
        elif len(name) <= 20:
            score += 10
        else:
            score -= 10
        return score

    @staticmethod
    def _choose_anchor_node(
        detected_entities: list[dict], matched_nodes: list[dict], intent_type: str
    ) -> dict | None:
        preferred_label = "ErrorType" if intent_type == "error_to_solution" else "KnowledgePoint"
        if matched_nodes:
            for node in matched_nodes:
                if node.get("label") == preferred_label:
                    return node
            return matched_nodes[0]
        if detected_entities:
            return {"name": detected_entities[0]["name"], "label": preferred_label, "match_stage": "fuzzy", "score": 0}
        return None

    def _build_cypher(self, intent_type: str, anchor_entity: str, strict_match: bool) -> tuple[str, dict]:
        kp_filter = "k.name = $entity" if strict_match else "k.name CONTAINS $entity OR $entity CONTAINS k.name"
        err_filter = "e.name = $entity" if strict_match else "e.name CONTAINS $entity OR $entity CONTAINS e.name OR e.name STARTS WITH $entity"
        templates = {
            "knowledgepoint_to_error_reason": (
                f"MATCH (k:KnowledgePoint) WHERE {kp_filter} "
                "OPTIONAL MATCH (k)-[:COMMON_MISUSE]->(m) "
                "OPTIONAL MATCH (k)-[:CAUSES]->(e:ErrorType) "
                "RETURN k.name AS knowledge_point, collect(DISTINCT m.name) AS misuses, collect(DISTINCT e.name) AS errors LIMIT 5",
                {"entity": anchor_entity},
            ),
            "error_to_solution": (
                "MATCH (e:ErrorType)-[:HAS_SOLUTION]->(s:Solution) "
                f"WHERE {err_filter} "
                "RETURN e.name AS error_type, s.name AS solution LIMIT 20",
                {"entity": anchor_entity},
            ),
            "knowledgepoint_prerequisite": (
                f"MATCH (k:KnowledgePoint)-[:PREREQUISITE_OF]->(p:KnowledgePoint) WHERE {kp_filter} "
                "RETURN k.name AS knowledge_point, p.name AS prerequisite LIMIT 20",
                {"entity": anchor_entity},
            ),
            "knowledgepoint_applies_to_course": (
                f"MATCH (k:KnowledgePoint)-[r:APPLIES_TO]->(c:CourseSection) WHERE {kp_filter} "
                "RETURN k.name AS knowledge_point, "
                "c.name AS course_target, "
                "head(labels(c)) AS target_label, "
                "coalesce(c.level, 'section') AS level, "
                "coalesce(r.confidence, 0.5) AS confidence, "
                "coalesce(r.evidence_count, 1) AS evidence_count, "
                "coalesce(r.source_count, 1) AS source_count "
                "ORDER BY CASE coalesce(c.level,'section') WHEN 'section' THEN 0 WHEN 'module' THEN 1 ELSE 2 END, "
                "coalesce(r.confidence,0.5) DESC, coalesce(r.evidence_count,1) DESC, c.name ASC LIMIT 40",
                {"entity": anchor_entity},
            ),
            "knowledgepoint_applies_to_scenario": (
                f"MATCH (k:KnowledgePoint)-[:APPLIES_TO]->(s:TeachingScenario) WHERE {kp_filter} "
                "RETURN k.name AS knowledge_point, s.name AS scenario_target, head(labels(s)) AS target_label LIMIT 30",
                {"entity": anchor_entity},
            ),
            "knowledgepoint_related_tool": (
                f"MATCH (k:KnowledgePoint)-[:RELATED_TOOL]->(t:ToolOrAPI) WHERE {kp_filter} "
                "RETURN k.name AS knowledge_point, t.name AS tool_api LIMIT 20",
                {"entity": anchor_entity},
            ),
            "knowledgepoint_common_misuse": (
                f"MATCH (k:KnowledgePoint)-[:COMMON_MISUSE]->(m) WHERE {kp_filter} "
                "RETURN k.name AS knowledge_point, m.name AS misuse, head(labels(m)) AS misuse_type LIMIT 20",
                {"entity": anchor_entity},
            ),
        }
        return templates[intent_type]

    def _query_common_misuse_fallback(self, anchor_entity: str, strict_match: bool) -> list[dict]:
        kp_filter = "k.name = $entity" if strict_match else "k.name CONTAINS $entity OR $entity CONTAINS k.name"
        fallback_cypher = (
            f"MATCH (k:KnowledgePoint) WHERE {kp_filter} "
            "OPTIONAL MATCH (k)-[:CONTAINS]->(s:SyntaxPoint) "
            "WITH k, collect(DISTINCT s.name) AS syntax_items "
            "UNWIND syntax_items AS candidate "
            "WITH k, candidate WHERE candidate IS NOT NULL AND trim(candidate) <> '' "
            "RETURN k.name AS knowledge_point, candidate AS misuse, 'SyntaxPoint' AS misuse_type "
            "UNION "
            f"MATCH (k:KnowledgePoint) WHERE {kp_filter} "
            "OPTIONAL MATCH (k)-[:CAUSES]->(e:ErrorType) "
            "WITH k, collect(DISTINCT e.name) AS error_items "
            "UNWIND error_items AS candidate "
            "WITH k, candidate WHERE candidate IS NOT NULL AND trim(candidate) <> '' "
            "RETURN k.name AS knowledge_point, candidate AS misuse, 'ErrorType' AS misuse_type "
            "LIMIT 20"
        )
        return self.neo4j_repo.run_query(fallback_cypher, {"entity": anchor_entity})

    @staticmethod
    def _render_answer(intent_type: str, anchor_entity: str, records: list[dict]) -> str:
        subject = QAService._to_display_alias(anchor_entity)
        if intent_type == "knowledgepoint_to_error_reason":
            row = records[0]
            errors = [x for x in row.get("errors", []) if x]
            misuses = [x for x in row.get("misuses", []) if x]
            return (
                f"知识点 {subject} 常见误用包括：{'、'.join(misuses[:5]) or '暂无'}；"
                f"常见错误原因/风险模式包括：{'、'.join(errors[:5]) or '暂无'}。"
            )
        if intent_type == "error_to_solution":
            sols = [r["solution"] for r in records if r.get("solution")]
            return f"报错 {subject} 常见解决方案包括：{'、'.join(sols[:6])}。"
        if intent_type == "knowledgepoint_prerequisite":
            pres = [r["prerequisite"] for r in records if r.get("prerequisite")]
            return f"知识点 {subject} 的前置依赖包括：{'、'.join(pres[:6]) or '暂无'}。"
        if intent_type == "knowledgepoint_applies_to_course":
            section_targets = [
                r.get("course_target", "")
                for r in records
                if r.get("course_target") and str(r.get("level")) == "section"
            ]
            module_targets = [
                r.get("course_target", "")
                for r in records
                if r.get("course_target") and str(r.get("level")) == "module"
            ]
            theme_targets = [
                r.get("course_target", "")
                for r in records
                if r.get("course_target") and str(r.get("level")) == "theme"
            ]
            ranked_sections = QAService._rank_course_targets(section_targets)
            ranked_modules = QAService._rank_course_targets(module_targets)
            ranked_themes = QAService._rank_course_targets(theme_targets)
            targets = ranked_sections[:8]
            if len(targets) < 5:
                targets = (targets + ranked_modules[:8])[:8]
            if len(targets) < 5:
                targets = (targets + ranked_themes[:8])[:8]
            if len(targets) == 1:
                return f"知识点 {subject} 适用的课程章节是：{targets[0]}。"
            if ranked_sections:
                base = f"知识点 {subject} 适用的课程章节包括：{'、'.join(ranked_sections[:5])}。"
                if len(ranked_sections) < 3 and ranked_modules:
                    return base + f" 可补充相关模块：{'、'.join(ranked_modules[:3])}。"
                return base
            return f"知识点 {subject} 适用的课程章节包括：{'、'.join(targets[:8]) or '暂无'}。"
        if intent_type == "knowledgepoint_applies_to_scenario":
            targets = [r["scenario_target"] for r in records if r.get("scenario_target")]
            if len(targets) == 1:
                return f"知识点 {subject} 适用的教学场景是：{targets[0]}。"
            return f"知识点 {subject} 适用的教学场景包括：{'、'.join(targets[:8]) or '暂无'}。"
        if intent_type == "knowledgepoint_related_tool":
            tools = [r["tool_api"] for r in records if r.get("tool_api")]
            if len(tools) == 1:
                return f"知识点 {subject} 关联的工具/API 是：{tools[0]}。"
            return f"知识点 {subject} 关联的工具/API 包括：{'、'.join(tools[:8]) or '暂无'}。"
        if intent_type == "knowledgepoint_common_misuse":
            misuses = [r["misuse"] for r in records if r.get("misuse")]
            if len(misuses) == 1:
                return f"知识点 {subject} 的常见误用是：{misuses[0]}。"
            return f"知识点 {subject} 的常见误用包括：{'、'.join(misuses[:8]) or '暂无'}。"
        return "已完成图谱查询。"

    @staticmethod
    def _rank_course_targets(targets: list[str]) -> list[str]:
        def score(name: str) -> int:
            value = name or ""
            s = 0
            if len(value) <= 8:
                s += 15
            if "基础" in value or "循环" in value or "Python" in value:
                s += 12
            if any(k in value for k in ["综合", "项目", "作品"]):
                s -= 10
            if len(value) > 20:
                s -= 8
            return s

        uniq = []
        for t in targets:
            if t and t not in uniq:
                uniq.append(t)
        return sorted(uniq, key=lambda x: score(x), reverse=True)

    def _clean_graph_records(self, intent_type: str, records: list[dict]) -> list[dict]:
        if not records:
            return []

        def clean_value(value: object) -> str:
            if isinstance(value, (int, float)):
                return str(value)
            text = str(value or "").strip()
            text = text.strip("\"'")
            text = re.sub(r"\s+", " ", text)
            # Repair list-string residue like "['xxx'" / "'xxx']" before filtering.
            text = re.sub(r"^[\[\(\{'\"]+", "", text)
            text = re.sub(r"[\]\)\}'\"]+$", "", text)
            text = text.strip()
            return text

        def valid_value(text: str) -> bool:
            if not text:
                return False
            if text.startswith("[") or text.endswith("]"):
                return False
            if text in {"[]", "{}", "None", "null"}:
                return False
            if re.fullmatch(r"['\"()\[\]{}]+", text):
                return False
            if re.fullmatch(r"\d+(\.\d+)?", text):
                return True
            if len(text) < 2:
                return False
            return True

        cleaned: list[dict] = []
        seen = set()
        for row in records:
            normalized_row = {}
            for k, v in row.items():
                if isinstance(v, list):
                    cleaned_list = []
                    for item in v:
                        item_text = clean_value(item)
                        if valid_value(item_text):
                            cleaned_list.append(item_text)
                    # dedupe with order
                    dedup_list = []
                    for item in cleaned_list:
                        if item not in dedup_list:
                            dedup_list.append(item)
                    normalized_row[k] = dedup_list
                else:
                    text = clean_value(v)
                    normalized_row[k] = text if valid_value(text) else ""

            row_key = tuple((k, str(normalized_row.get(k, ""))) for k in sorted(normalized_row.keys()))
            if row_key in seen:
                continue
            seen.add(row_key)
            cleaned.append(normalized_row)

        # Remove empty rows after cleaning.
        non_empty = []
        for row in cleaned:
            if any((isinstance(v, list) and v) or (isinstance(v, str) and v) for v in row.values()):
                non_empty.append(row)
        return self._dedupe_target_records(intent_type, non_empty[:30])

    @staticmethod
    def _dedupe_target_records(intent_type: str, records: list[dict]) -> list[dict]:
        if intent_type != "knowledgepoint_applies_to_course":
            return records
        uniq = []
        seen = set()
        for row in records:
            key = (
                row.get("knowledge_point", ""),
                row.get("course_target", ""),
                row.get("level", ""),
            )
            if key in seen:
                continue
            seen.add(key)
            uniq.append(row)
        return uniq

    def _prefer_internal_kp_anchor(
        self, current_anchor: str, detected_entities: list[dict], matched_nodes: list[dict]
    ) -> str:
        # If user mentions "内部知识页", prefer the corresponding KnowledgePoint title node.
        mention = ""
        if detected_entities:
            mention = detected_entities[0].get("name", "")
        if "内部知识页" not in mention:
            return current_anchor

        token = self._to_display_alias(mention)
        rows = self.neo4j_repo.run_query(
            """
            MATCH (k:KnowledgePoint)
            WHERE (k.name CONTAINS $token OR $token CONTAINS k.name) AND k.name CONTAINS '内部知识页'
            RETURN k.name AS name, size(k.name) AS name_len
            ORDER BY name_len ASC
            LIMIT 5
            """,
            {"token": token},
        )
        if rows:
            return rows[0]["name"]

        # Secondary fallback: if matched list already has an internal-page node, use it.
        for node in matched_nodes:
            name = str(node.get("name", ""))
            if node.get("label") == "KnowledgePoint" and "内部知识页" in name:
                return name
        return current_anchor

    @staticmethod
    def _has_valid_payload(intent_type: str, records: list[dict]) -> bool:
        if not records:
            return False
        required_key = {
            "knowledgepoint_applies_to_course": "course_target",
            "knowledgepoint_applies_to_scenario": "scenario_target",
            "knowledgepoint_common_misuse": "misuse",
            "knowledgepoint_related_tool": "tool_api",
            "error_to_solution": "solution",
            "knowledgepoint_prerequisite": "prerequisite",
        }.get(intent_type)
        if not required_key:
            return True
        for row in records:
            value = row.get(required_key)
            if isinstance(value, list) and any(x for x in value):
                return True
            if isinstance(value, str) and value.strip():
                return True
        return False

    def _check_ambiguity(self, matched_nodes: list[dict]) -> str | None:
        if len(matched_nodes) < 2:
            return None
        first = matched_nodes[0]
        second = matched_nodes[1]
        if first.get("label") != second.get("label"):
            return None
        score_gap = (first.get("score") or 0) - (second.get("score") or 0)
        if score_gap <= self.ambiguous_gap_threshold:
            return f"候选 {first.get('name')} 与 {second.get('name')} 分差仅 {score_gap}。"
        return None

    @staticmethod
    def _sorting_reason(intent_type: str) -> str:
        if intent_type == "knowledgepoint_applies_to_course":
            return "先按 level(section/module/theme)，再按 confidence、evidence_count、source_count。"
        if intent_type == "error_to_solution":
            return "优先 exact/normalized/alias/class_alias 锚点，再输出前 20 条解决方案。"
        return "按模板限定字段后，清洗去重并截断前若干条。"

    @staticmethod
    def _trim_records_by_confidence(intent_type: str, records: list[dict]) -> list[dict]:
        if not records:
            return records
        if intent_type != "knowledgepoint_applies_to_course":
            return records[:12] if len(records) > 12 else records
        if len(records) <= 12:
            return records
        # If too many results and evidence scattered, keep strongest head for demo stability.
        sorted_rows = sorted(
            records,
            key=lambda r: (
                -float(r.get("confidence", 0.0)),
                -float(r.get("evidence_count", 0)),
                -float(r.get("source_count", 0)),
            ),
        )
        return sorted_rows[:10]

    @staticmethod
    def _normalize_text(value: str) -> str:
        return re.sub(r"[\s　_\-:：,，;；\[\]\(\)'\"“”《》]+", "", (value or "").lower())

    @staticmethod
    def _looks_like_title(name: str) -> bool:
        if len(name) > 24:
            return True
        title_markers = ["_v", "内部知识页", "教学手册", "本节", "本课", "示例", "建议", "章节"]
        return any(marker in name for marker in title_markers)

    @staticmethod
    def _to_display_alias(name: str) -> str:
        if not name:
            return name
        text = str(name).strip()
        text = text.strip("\"'")
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"[\[\]]", "", text)
        text = text.strip("\"'")
        # If title-like, cut by separators and return the most concise segment.
        parts = re.split(r"[|_/\\\-]", text)
        parts = [p.strip() for p in parts if p and len(p.strip()) >= 2]
        if parts:
            parts.sort(key=len)
            if len(parts[0]) <= 12:
                return parts[0]
        # Try Chinese keyword slice.
        m = re.search(r"(知识点[:：]?\s*)?([A-Za-z0-9\u4e00-\u9fff]{2,12})", text)
        if m:
            return m.group(2)
        return text[:20]

    @staticmethod
    def _error_type_aliases(token: str) -> list[str]:
        base = (token or "").strip()
        lowered = base.lower()
        aliases = {base}
        if lowered == "nameerror":
            aliases.update({"NameError", "name error", "未命名报错", "变量未定义", "名称未定义", "NameError:"})
        if lowered == "typeerror":
            aliases.update({"TypeError", "type error", "类型错误", "参数类型错误", "TypeError:"})
        if "变量未定义" in base or "未命名报错" in base:
            aliases.update({"NameError", "变量未定义", "未命名报错"})
        if "类型错误" in base:
            aliases.update({"TypeError", "类型错误"})
        return [a for a in aliases if a]

    def close(self) -> None:
        self.neo4j_repo.close()
