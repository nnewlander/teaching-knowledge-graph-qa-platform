from neo4j import GraphDatabase
from neo4j.exceptions import ClientError

from app.config import get_settings


class Neo4jRepository:
    """Neo4j repository for node/relationship upsert and query."""

    def __init__(self) -> None:
        settings = get_settings()
        self.database = settings.neo4j_database
        self.driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_username, settings.neo4j_password),
        )
        # Fail fast for wrong URI/credentials and auto-fallback to "neo4j" db if needed.
        self.driver.verify_connectivity()
        self._ensure_database_available()

    def _ensure_database_available(self) -> None:
        try:
            with self.driver.session(database=self.database) as session:
                session.run("RETURN 1").consume()
        except ClientError as exc:
            if "DatabaseNotFound" not in str(exc):
                raise
            self.database = "neo4j"

    @staticmethod
    def _map_label(entity_type: str) -> str:
        return {
            "知识点": "KnowledgePoint",
            "报错类型": "ErrorType",
            "解决方案": "Solution",
            "课程章节": "CourseSection",
            "工具/API": "ToolOrAPI",
            "语法点": "SyntaxPoint",
            "教学场景": "TeachingScenario",
        }.get(entity_type, "GenericEntity")

    @staticmethod
    def _map_relation_type(relation_type: str) -> str:
        return {
            "导致": "CAUSES",
            "对应解决方案": "HAS_SOLUTION",
            "前置依赖": "PREREQUISITE_OF",
            "适用课程": "APPLIES_TO",
            "包含": "CONTAINS",
            "常见误用": "COMMON_MISUSE",
            "别名": "ALIAS_OF",
            "关联工具": "RELATED_TOOL",
        }.get(relation_type, "RELATED_TO")

    def upsert_entity(self, entity_type: str, name: str, metadata: dict | None = None) -> None:
        label = self._map_label(entity_type)
        query = (
            f"MERGE (n:{label} {{name: $name}}) "
            f"SET n.entity_type = $entity_type, "
            f"n.source_doc_id = coalesce($source_doc_id, n.source_doc_id), "
            f"n.source_type = coalesce($source_type, n.source_type), "
            f"n.course_module = coalesce($course_module, n.course_module), "
            f"n.chapter_name = coalesce($chapter_name, n.chapter_name), "
            f"n.level = coalesce($level, n.level), "
            f"n.normalized_name = coalesce($normalized_name, n.normalized_name), "
            f"n.display_name = coalesce($display_name, n.display_name), "
            f"n.canonical_name = coalesce($canonical_name, n.canonical_name), "
            f"n.is_auxiliary = coalesce($is_auxiliary, n.is_auxiliary)"
        )
        metadata = metadata or {}
        with self.driver.session(database=self.database) as session:
            session.run(
                query,
                name=name,
                entity_type=entity_type,
                source_doc_id=metadata.get("source_doc_id"),
                source_type=metadata.get("source_type"),
                course_module=metadata.get("course_module"),
                chapter_name=metadata.get("chapter_name"),
                level=metadata.get("level"),
                normalized_name=metadata.get("normalized_name"),
                display_name=metadata.get("display_name"),
                canonical_name=metadata.get("canonical_name"),
                is_auxiliary=metadata.get("is_auxiliary"),
            )

    def upsert_relation(
        self,
        source_type: str,
        source_name: str,
        relation_type: str,
        target_type: str,
        target_name: str,
        metadata: dict | None = None,
    ) -> None:
        source_label = self._map_label(source_type)
        target_label = self._map_label(target_type)
        relation_label = self._map_relation_type(relation_type)
        query = (
            f"MERGE (s:{source_label} {{name: $source_name}}) "
            f"MERGE (t:{target_label} {{name: $target_name}}) "
            f"MERGE (s)-[r:{relation_label}]->(t) "
            f"SET r.relation_type = $relation_type, "
            f"r.source_doc_id = coalesce($source_doc_id, r.source_doc_id), "
            f"r.source_type = coalesce($source_type, r.source_type), "
            f"r.course_module = coalesce($course_module, r.course_module), "
            f"r.chapter_name = coalesce($chapter_name, r.chapter_name), "
            f"r.confidence = coalesce(r.confidence, $confidence), "
            f"r.evidence_count = coalesce(r.evidence_count, 0) + 1, "
            f"r.source_docs = CASE "
            f"  WHEN $source_doc_id IS NULL OR $source_doc_id = '' THEN coalesce(r.source_docs, []) "
            f"  WHEN $source_doc_id IN coalesce(r.source_docs, []) THEN coalesce(r.source_docs, []) "
            f"  ELSE coalesce(r.source_docs, []) + $source_doc_id "
            f"END, "
            f"r.source_count = size(CASE "
            f"  WHEN $source_doc_id IS NULL OR $source_doc_id = '' THEN coalesce(r.source_docs, []) "
            f"  WHEN $source_doc_id IN coalesce(r.source_docs, []) THEN coalesce(r.source_docs, []) "
            f"  ELSE coalesce(r.source_docs, []) + $source_doc_id "
            f"END)"
        )
        metadata = metadata or {}
        with self.driver.session(database=self.database) as session:
            session.run(
                query,
                source_name=source_name,
                target_name=target_name,
                relation_type=relation_type,
                source_doc_id=metadata.get("source_doc_id"),
                source_type=metadata.get("source_type"),
                course_module=metadata.get("course_module"),
                chapter_name=metadata.get("chapter_name"),
                confidence=metadata.get("confidence", 0.7),
            )

    def query_error_to_solution(self, text: str) -> list[dict]:
        query = (
            "MATCH (e:ErrorType)-[r:HAS_SOLUTION]->(s:Solution) "
            "WHERE e.name CONTAINS $q OR s.name CONTAINS $q "
            "RETURN e.name AS error, r.relation_type AS relation, s.name AS solution LIMIT 10"
        )
        with self.driver.session(database=self.database) as session:
            result = session.run(query, q=text)
            return [record.data() for record in result]

    def query_related_edges(self, text: str) -> list[dict]:
        query = (
            "MATCH (a)-[r]->(b) "
            "WHERE a.name CONTAINS $q OR b.name CONTAINS $q "
            "RETURN a.name AS source, coalesce(r.relation_type, type(r)) AS relation, b.name AS target LIMIT 20"
        )
        with self.driver.session(database=self.database) as session:
            result = session.run(query, q=text)
            return [record.data() for record in result]

    def run_query(self, cypher: str, params: dict | None = None) -> list[dict]:
        with self.driver.session(database=self.database) as session:
            result = session.run(cypher, **(params or {}))
            return [record.data() for record in result]

    def clear_graph(self) -> None:
        with self.driver.session(database=self.database) as session:
            session.run("MATCH (n) DETACH DELETE n")

    def get_graph_counts(self) -> dict[str, int]:
        with self.driver.session(database=self.database) as session:
            node_count = session.run("MATCH (n) RETURN count(n) AS c").single()["c"]
            relation_count = session.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
        return {"node_count": node_count, "relation_count": relation_count}

    def get_cleanliness_stats(self) -> dict[str, int]:
        with self.driver.session(database=self.database) as session:
            dirty_count = session.run(
                """
                MATCH (n)
                WHERE n.name CONTAINS '[' OR n.name CONTAINS ']'
                   OR n.name STARTS WITH "'" OR n.name ENDS WITH "'"
                RETURN count(n) AS c
                """
            ).single()["c"]
            internal_title_count = session.run(
                """
                MATCH (n:KnowledgePoint)
                WHERE n.name CONTAINS '内部知识页'
                RETURN count(n) AS c
                """
            ).single()["c"]
            dirty_kp_count = session.run(
                """
                MATCH (n:KnowledgePoint)
                WHERE n.name STARTS WITH "['"
                   OR n.name STARTS WITH "'"
                   OR n.name CONTAINS '内部知识页'
                RETURN count(n) AS c
                """
            ).single()["c"]
        return {
            "dirty_node_count": dirty_count,
            "internal_title_node_count": internal_title_count,
            "dirty_knowledgepoint_count": dirty_kp_count,
        }

    def get_dirty_knowledgepoint_samples(self, limit: int = 20) -> list[dict]:
        with self.driver.session(database=self.database) as session:
            rows = session.run(
                """
                MATCH (n:KnowledgePoint)
                WHERE n.name CONTAINS '[' OR n.name CONTAINS ']'
                   OR n.name STARTS WITH "'" OR n.name ENDS WITH "'"
                   OR n.name CONTAINS '内部知识页'
                RETURN n.name AS name, n.canonical_name AS canonical_name, n.is_auxiliary AS is_auxiliary
                ORDER BY n.name
                LIMIT $limit
                """,
                limit=limit,
            )
            return [r.data() for r in rows]

    def get_browser_dirty_kp_stats(self, limit: int = 20) -> dict:
        with self.driver.session(database=self.database) as session:
            count_row = session.run(
                """
                MATCH (k:KnowledgePoint)
                WHERE k.name STARTS WITH "['"
                   OR k.name STARTS WITH "'"
                   OR k.name CONTAINS "内部知识页"
                RETURN count(k) AS dirty_knowledgepoint_count
                """
            ).single()
            examples = session.run(
                """
                MATCH (k:KnowledgePoint)
                WHERE k.name STARTS WITH "['"
                   OR k.name STARTS WITH "'"
                   OR k.name CONTAINS "内部知识页"
                RETURN k.name AS name, k.canonical_name AS canonical_name, k.is_auxiliary AS is_auxiliary
                ORDER BY k.name
                LIMIT $limit
                """,
                limit=limit,
            )
            return {
                "dirty_knowledgepoint_count": count_row["dirty_knowledgepoint_count"],
                "dirty_knowledgepoint_examples": [r.data() for r in examples],
            }

    def refine_graph_cleanliness(self) -> dict[str, int]:
        with self.driver.session(database=self.database) as session:
            # Normalize obvious list-string residue in place.
            session.run(
                """
                MATCH (n)
                WHERE n.name STARTS WITH "['" AND n.name ENDS WITH "']"
                SET n.name = substring(n.name, 2, size(n.name) - 4),
                    n.normalized_name = toLower(replace(replace(substring(n.name, 2, size(n.name) - 4), " ", ""), "　", ""))
                """
            )
            session.run(
                """
                MATCH (n)
                WHERE n.name STARTS WITH "'" AND n.name ENDS WITH "'" AND size(n.name) > 2
                SET n.name = substring(n.name, 1, size(n.name) - 2),
                    n.normalized_name = toLower(replace(replace(substring(n.name, 1, size(n.name) - 2), " ", ""), "　", ""))
                """
            )
            session.run(
                """
                MATCH (n)
                WHERE n.name STARTS WITH "['" AND size(n.name) > 2
                SET n.name = trim(substring(n.name, 2)),
                    n.normalized_name = toLower(replace(replace(trim(substring(n.name, 2)), " ", ""), "　", ""))
                """
            )
            session.run(
                """
                MATCH (n)
                WHERE n.name STARTS WITH "'" AND size(n.name) > 1
                SET n.name = trim(substring(n.name, 1)),
                    n.normalized_name = toLower(replace(replace(trim(substring(n.name, 1)), " ", ""), "　", ""))
                """
            )
            session.run(
                """
                MATCH (n)
                WHERE n.name CONTAINS '[' OR n.name CONTAINS ']'
                SET n.name = replace(replace(n.name, '[', ''), ']', ''),
                    n.name = trim(replace(replace(n.name, \"'\", ''), '\"', '')),
                    n.normalized_name = toLower(replace(replace(trim(replace(replace(n.name, \"'\", ''), '\"', '')), " ", ""), "　", ""))
                """
            )
            # Remove auxiliary internal-page nodes to keep canonical node as main anchor.
            deleted = session.run(
                """
                MATCH (n:KnowledgePoint)
                WHERE n.is_auxiliary = true AND n.name CONTAINS '内部知识页'
                WITH collect(n) AS nodes
                FOREACH (x IN nodes | DETACH DELETE x)
                RETURN size(nodes) AS c
                """
            ).single()["c"]
        return {"deleted_auxiliary_internal_nodes": deleted}

    def get_quality_summary(self) -> dict:
        with self.driver.session(database=self.database) as session:
            isolated_node_count = session.run(
                "MATCH (n) WHERE NOT (n)--() RETURN count(n) AS c"
            ).single()["c"]

            top_entity_names = session.run(
                """
                MATCH (n)
                WITH coalesce(n.entity_type, head(labels(n))) AS label, n.name AS name, count(*) AS cnt
                RETURN label, name, cnt
                ORDER BY cnt DESC, name ASC
                LIMIT 200
                """
            ).data()
            top_entity_names_by_label: dict[str, list[dict]] = {}
            for row in top_entity_names:
                label = row["label"] or "Unknown"
                top_entity_names_by_label.setdefault(label, [])
                if len(top_entity_names_by_label[label]) < 50:
                    top_entity_names_by_label[label].append(
                        {"name": row["name"], "count": row["cnt"]}
                    )

            top_relation_connections_raw = session.run(
                """
                MATCH (a)-[r]->(b)
                RETURN coalesce(r.relation_type, type(r)) AS relation_type,
                       a.name AS source_name,
                       b.name AS target_name,
                       count(*) AS cnt
                ORDER BY cnt DESC
                LIMIT 200
                """
            ).data()
            top_relation_connections_by_type: dict[str, list[dict]] = {}
            for row in top_relation_connections_raw:
                relation_type = row["relation_type"] or "Unknown"
                top_relation_connections_by_type.setdefault(relation_type, [])
                if len(top_relation_connections_by_type[relation_type]) < 50:
                    top_relation_connections_by_type[relation_type].append(
                        {
                            "source_name": row["source_name"],
                            "target_name": row["target_name"],
                            "count": row["cnt"],
                        }
                    )

            duplicate_entity_candidates = session.run(
                """
                MATCH (n)
                WITH coalesce(n.entity_type, head(labels(n))) AS label,
                     toLower(replace(replace(trim(n.name), ' ', ''), '　', '')) AS norm_name,
                     collect(n.name) AS names, count(*) AS cnt
                WHERE cnt > 1 AND norm_name <> ''
                RETURN label, norm_name, names[0..10] AS names, cnt
                ORDER BY cnt DESC
                LIMIT 100
                """
            ).data()

            suspicious_entity_examples = session.run(
                """
                MATCH (n)
                WITH n, coalesce(n.entity_type, head(labels(n))) AS label
                WHERE n.name IS NULL
                   OR trim(n.name) = ''
                   OR size(trim(n.name)) < 2
                   OR trim(n.name) IN ['知识点','课程','章节','场景','工具','语法','建议','结论','能力','内容']
                RETURN label, n.name AS name, n.source_doc_id AS source_doc_id
                LIMIT 100
                """
            ).data()

            suspicious_relation_examples = session.run(
                """
                MATCH (a)-[r]->(b)
                WHERE a.name = b.name
                   OR trim(coalesce(r.relation_type, type(r))) = ''
                   OR trim(a.name) IN ['知识点','课程','章节','场景','工具','语法']
                   OR trim(b.name) IN ['知识点','课程','章节','场景','工具','语法']
                RETURN coalesce(r.relation_type, type(r)) AS relation_type,
                       a.name AS source_name,
                       b.name AS target_name,
                       r.source_doc_id AS source_doc_id
                LIMIT 100
                """
            ).data()

            relation_samples_raw = session.run(
                """
                MATCH (a)-[r]->(b)
                WITH coalesce(r.relation_type, type(r)) AS relation_type, a, r, b, rand() AS random_key
                ORDER BY random_key
                RETURN relation_type,
                       a.name AS source_name,
                       b.name AS target_name,
                       r.source_doc_id AS source_doc_id,
                       r.source_type AS source_type
                LIMIT 500
                """
            ).data()
            relation_samples_by_type: dict[str, list[dict]] = {}
            for row in relation_samples_raw:
                relation_type = row["relation_type"] or "Unknown"
                relation_samples_by_type.setdefault(relation_type, [])
                if len(relation_samples_by_type[relation_type]) < 20:
                    relation_samples_by_type[relation_type].append(
                        {
                            "source_name": row["source_name"],
                            "target_name": row["target_name"],
                            "source_doc_id": row["source_doc_id"],
                            "source_type": row["source_type"],
                        }
                    )

        return {
            "isolated_node_count": isolated_node_count,
            "top_entity_names_by_label": top_entity_names_by_label,
            "top_relation_connections_by_type": top_relation_connections_by_type,
            "duplicate_entity_candidates": duplicate_entity_candidates,
            "suspicious_entity_examples": suspicious_entity_examples,
            "suspicious_relation_examples": suspicious_relation_examples,
            "relation_samples_by_type": relation_samples_by_type,
        }

    def get_relation_quality_report(self, limit: int = 20) -> dict:
        with self.driver.session(database=self.database) as session:
            suspicious_prerequisite = session.run(
                """
                MATCH (k:KnowledgePoint)-[:PREREQUISITE_OF]->(p:KnowledgePoint)
                WHERE p.name IS NULL OR trim(p.name) = ''
                   OR size(p.name) > 12
                   OR p.name CONTAINS '。'
                   OR p.name CONTAINS '：'
                   OR p.name CONTAINS 'print('
                   OR p.name CONTAINS 'def '
                   OR p.name CONTAINS 'class '
                   OR p.name CONTAINS '课堂讲法'
                   OR p.name CONTAINS '使用方式'
                RETURN k.name AS source, p.name AS target
                ORDER BY source, target
                LIMIT $limit
                """,
                limit=limit,
            ).data()
            cleaned_prerequisite = session.run(
                """
                MATCH (k:KnowledgePoint)-[:PREREQUISITE_OF]->(p:KnowledgePoint)
                WHERE p.name IS NOT NULL
                  AND trim(p.name) <> ''
                  AND size(p.name) >= 2
                  AND size(p.name) <= 12
                  AND NOT p.name CONTAINS '。'
                  AND NOT p.name CONTAINS '：'
                  AND NOT p.name CONTAINS '课堂讲法'
                  AND NOT p.name CONTAINS '使用方式'
                RETURN k.name AS source, p.name AS target
                ORDER BY source, target
                LIMIT $limit
                """,
                limit=limit,
            ).data()
            suspicious_common_misuse = session.run(
                """
                MATCH (k:KnowledgePoint)-[:COMMON_MISUSE]->(m)
                WHERE m.name IS NULL OR trim(m.name) = ''
                   OR size(trim(m.name)) < 2
                   OR size(m.name) > 28
                   OR m.name CONTAINS '。'
                   OR m.name CONTAINS '：'
                   OR m.name CONTAINS '建议'
                   OR m.name CONTAINS '说明'
                RETURN k.name AS source, m.name AS target
                ORDER BY source, target
                LIMIT $limit
                """,
                limit=limit,
            ).data()
            valid_common_misuse = session.run(
                """
                MATCH (k:KnowledgePoint)-[:COMMON_MISUSE]->(m)
                WHERE m.name IS NOT NULL
                  AND trim(m.name) <> ''
                  AND size(trim(m.name)) >= 2
                  AND size(m.name) <= 16
                  AND NOT m.name CONTAINS '。'
                  AND NOT m.name CONTAINS '：'
                RETURN k.name AS source, m.name AS target, head(labels(m)) AS target_label
                ORDER BY source, target
                LIMIT $limit
                """,
                limit=limit,
            ).data()
            suspicious_related_tool = session.run(
                """
                MATCH (k:KnowledgePoint)-[:RELATED_TOOL]->(t:ToolOrAPI)
                WHERE t.name IS NULL OR trim(t.name) = ''
                   OR size(t.name) > 28
                   OR t.name CONTAINS '课程'
                   OR t.name CONTAINS '章节'
                   OR t.name CONTAINS '模块'
                   OR t.name CONTAINS '场景'
                   OR t.name CONTAINS '建议'
                RETURN k.name AS source, t.name AS target
                ORDER BY source, target
                LIMIT $limit
                """,
                limit=limit,
            ).data()
            suspicious_causes = session.run(
                """
                MATCH (k:KnowledgePoint)-[:CAUSES]->(e)
                WHERE NOT e:ErrorType
                   OR e.name IS NULL
                   OR trim(e.name) = ''
                   OR size(e.name) > 30
                   OR e.name CONTAINS '。'
                RETURN k.name AS source, head(labels(e)) AS target_label, e.name AS target
                ORDER BY source, target
                LIMIT $limit
                """,
                limit=limit,
            ).data()
            noisy_kp = session.run(
                """
                MATCH (k:KnowledgePoint)
                WHERE size(k.name) > 24
                   OR k.name CONTAINS '。'
                   OR k.name CONTAINS '：'
                   OR k.name CONTAINS 'print('
                   OR k.name CONTAINS 'def '
                   OR k.name CONTAINS 'class '
                   OR k.name CONTAINS '['
                   OR k.name CONTAINS ']'
                RETURN k.name AS name, k.canonical_name AS canonical_name, k.is_auxiliary AS is_auxiliary
                ORDER BY size(k.name) DESC, k.name ASC
                LIMIT $limit
                """,
                limit=limit,
            ).data()
        return {
            "suspicious_prerequisite_examples": suspicious_prerequisite,
            "cleaned_prerequisite_samples": cleaned_prerequisite,
            "suspicious_common_misuse_examples": suspicious_common_misuse,
            "valid_common_misuse_samples": valid_common_misuse,
            "suspicious_related_tool_examples": suspicious_related_tool,
            "suspicious_causes_examples": suspicious_causes,
            "top_noisy_knowledgepoint_candidates": noisy_kp,
        }

    def close(self) -> None:
        self.driver.close()
