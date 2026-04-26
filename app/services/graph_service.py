import re

from app.repositories.neo4j_repository import Neo4jRepository
from app.schemas.extraction import ExtractionResult


class GraphService:
    """Persist extracted entities and relations into Neo4j."""

    def __init__(self, neo4j_repo: Neo4jRepository | None = None) -> None:
        self.neo4j_repo = neo4j_repo or Neo4jRepository()

    def upsert_extraction(self, result: ExtractionResult) -> None:
        canonical_map: dict[tuple[str, str], str] = {}

        for entity in result.entities:
            canonical_name = self._canonicalize_name(entity.entity_type, entity.name)
            canonical_map[(entity.entity_type, entity.name)] = canonical_name

            self.neo4j_repo.upsert_entity(
                entity.entity_type,
                canonical_name,
                {
                    "source_doc_id": entity.source_doc_id,
                    "source_type": entity.source_type,
                    "course_module": entity.course_module,
                    "chapter_name": entity.chapter_name,
                    "normalized_name": self._normalize_name(canonical_name),
                    "display_name": canonical_name,
                    "canonical_name": canonical_name,
                    "level": self._infer_entity_level(entity.entity_type, canonical_name),
                },
            )

            # Keep title/raw node as assistant alias node, but do not use as relation anchor.
            if self._should_keep_alias_node(entity.entity_type, entity.name, canonical_name):
                self.neo4j_repo.upsert_entity(
                    entity.entity_type,
                    entity.name,
                    {
                        "source_doc_id": entity.source_doc_id,
                        "source_type": entity.source_type,
                        "course_module": entity.course_module,
                        "chapter_name": entity.chapter_name,
                        "normalized_name": self._normalize_name(entity.name),
                        "display_name": canonical_name,
                        "canonical_name": canonical_name,
                        "level": self._infer_entity_level(entity.entity_type, canonical_name),
                        "is_auxiliary": True,
                    },
                )
                self.neo4j_repo.upsert_relation(
                    entity.entity_type,
                    entity.name,
                    "别名",
                    entity.entity_type,
                    canonical_name,
                    {
                        "source_doc_id": entity.source_doc_id,
                        "source_type": entity.source_type,
                        "course_module": entity.course_module,
                        "chapter_name": entity.chapter_name,
                    },
                )

        for relation in result.relations:
            source_canonical = canonical_map.get(
                (relation.source_type, relation.source_name),
                self._canonicalize_name(relation.source_type, relation.source_name),
            )
            target_canonical = canonical_map.get(
                (relation.target_type, relation.target_name),
                self._canonicalize_name(relation.target_type, relation.target_name),
            )
            self.neo4j_repo.upsert_relation(
                relation.source_type,
                source_canonical,
                relation.relation_type,
                relation.target_type,
                target_canonical,
                {
                    "source_doc_id": relation.source_doc_id,
                    "source_type": relation.doc_source_type,
                    "course_module": relation.course_module,
                    "chapter_name": relation.chapter_name,
                    "confidence": self._relation_confidence(relation.relation_type),
                },
            )

    def close(self) -> None:
        self.neo4j_repo.close()

    def _canonicalize_name(self, entity_type: str, name: str) -> str:
        value = (name or "").strip()
        if not value:
            return value
        value = self._strip_list_residue(value)
        if entity_type in {"知识点", "语法点", "报错类型", "工具/API", "课程章节"}:
            value = self._strip_title_suffix(value)
        value = value.strip()
        return value or (name or "").strip()

    @staticmethod
    def _strip_list_residue(value: str) -> str:
        cleaned = value.strip().strip("\"'")
        cleaned = re.sub(r"^[\[\(\{'\"]+", "", cleaned)
        cleaned = re.sub(r"[\]\)\}'\"]+$", "", cleaned)
        cleaned = cleaned.strip()
        # For "['a', 'b']" style, keep first meaningful item.
        parts = re.split(r"[、,，;；]+", cleaned)
        if parts:
            cleaned = parts[0].strip().strip("\"'")
        return cleaned

    @staticmethod
    def _strip_title_suffix(value: str) -> str:
        cleaned = value
        cleaned = re.sub(r"\s*-\s*内部知识页$", "", cleaned)
        cleaned = re.sub(r"_v\d+(\.\d+)?$", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"(教学讲义|教学手册|排查说明)$", "", cleaned)
        # If a long underscore title exists, choose shortest high-signal token.
        if "_" in cleaned:
            segments = [seg.strip() for seg in cleaned.split("_") if seg.strip()]
            if segments:
                segments = [seg for seg in segments if len(seg) >= 2]
                if segments:
                    segments.sort(key=len)
                    best = segments[0]
                    if len(best) <= 12:
                        cleaned = best
        return cleaned.strip()

    @staticmethod
    def _normalize_name(value: str) -> str:
        return re.sub(r"[\s　_\-:：,，;；\[\]\(\)'\"“”《》]+", "", (value or "").lower())

    @staticmethod
    def _should_keep_alias_node(entity_type: str, raw_name: str, canonical_name: str) -> bool:
        if not raw_name or raw_name == canonical_name:
            return False
        if entity_type not in {"知识点", "语法点", "报错类型", "工具/API", "课程章节"}:
            return False
        return True

    @staticmethod
    def _infer_entity_level(entity_type: str, canonical_name: str) -> str | None:
        if entity_type != "课程章节":
            return None
        name = canonical_name or ""
        if any(k in name for k in ["基础", "进阶", "绘图", "入门", "思维"]):
            return "module"
        if any(k in name for k in ["意识", "能力", "主题", "综合", "作品"]):
            return "theme"
        return "section"

    @staticmethod
    def _relation_confidence(relation_type: str) -> float:
        mapping = {
            "对应解决方案": 0.90,
            "前置依赖": 0.75,
            "适用课程": 0.72,
            "关联工具": 0.70,
            "常见误用": 0.68,
            "导致": 0.65,
            "包含": 0.66,
            "别名": 0.80,
        }
        return mapping.get(relation_type, 0.60)
