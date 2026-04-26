from app.schemas.extraction import ExtractionResult


class ValidatorService:
    """Validate extraction result for schema constraints."""

    ALLOWED_ENTITY_TYPES = {
        "知识点",
        "报错类型",
        "解决方案",
        "课程章节",
        "工具/API",
        "语法点",
        "教学场景",
    }
    ALLOWED_RELATION_TYPES = {
        "导致",
        "对应解决方案",
        "前置依赖",
        "适用课程",
        "包含",
        "常见误用",
        "别名",
        "关联工具",
    }

    def validate(self, result: ExtractionResult) -> tuple[bool, list[str]]:
        summary = self.validate_and_filter(result)
        errors = [f"{item.get('type')}:{item.get('reason')}" for item in summary["dropped_entities"]]
        errors.extend([f"{item.get('type')}:{item.get('reason')}" for item in summary["dropped_relations"]])
        return (len(errors) == 0, errors)

    def validate_and_filter(self, result: ExtractionResult) -> dict:
        kept_entities = []
        kept_relations = []
        dropped_entities: list[dict] = []
        dropped_relations: list[dict] = []
        entity_seen: set[tuple[str, str]] = set()
        relation_seen: set[tuple[str, str, str, str, str]] = set()

        for entity in result.entities:
            if entity.entity_type not in self.ALLOWED_ENTITY_TYPES:
                dropped_entities.append(
                    {"type": "entity", "reason": "label 不在白名单", "entity_type": entity.entity_type, "name": entity.name}
                )
                continue
            if not entity.name.strip():
                dropped_entities.append(
                    {"type": "entity", "reason": "name 为空", "entity_type": entity.entity_type, "name": entity.name}
                )
                continue
            key = (entity.entity_type, entity.name.strip())
            if key in entity_seen:
                dropped_entities.append(
                    {"type": "entity", "reason": "重复实体被去重", "entity_type": entity.entity_type, "name": entity.name}
                )
                continue
            entity_seen.add(key)
            kept_entities.append(entity)

        for relation in result.relations:
            if relation.relation_type not in self.ALLOWED_RELATION_TYPES:
                dropped_relations.append(
                    {"type": "relation", "reason": "relation 不在白名单", "relation_type": relation.relation_type}
                )
                continue
            if relation.source_type not in self.ALLOWED_ENTITY_TYPES or relation.target_type not in self.ALLOWED_ENTITY_TYPES:
                dropped_relations.append(
                    {
                        "type": "relation",
                        "reason": "起点终点类型不匹配",
                        "relation_type": relation.relation_type,
                        "source_type": relation.source_type,
                        "target_type": relation.target_type,
                    }
                )
                continue
            if not relation.source_name.strip() or not relation.target_name.strip():
                dropped_relations.append(
                    {
                        "type": "relation",
                        "reason": "name 为空",
                        "relation_type": relation.relation_type,
                        "source_name": relation.source_name,
                        "target_name": relation.target_name,
                    }
                )
                continue
            key = (
                relation.relation_type,
                relation.source_type,
                relation.source_name.strip(),
                relation.target_type,
                relation.target_name.strip(),
            )
            if key in relation_seen:
                dropped_relations.append(
                    {"type": "relation", "reason": "重复关系被去重", "relation_type": relation.relation_type}
                )
                continue
            relation_seen.add(key)
            kept_relations.append(relation)

        filtered_result = result.model_copy(update={"entities": kept_entities, "relations": kept_relations})
        return {
            "is_valid": len(dropped_entities) == 0 and len(dropped_relations) == 0,
            "result": filtered_result,
            "dropped_entities": dropped_entities,
            "dropped_relations": dropped_relations,
        }

    def _legacy_validate(self, result: ExtractionResult) -> tuple[bool, list[str]]:
        errors: list[str] = []

        for entity in result.entities:
            if entity.entity_type not in self.ALLOWED_ENTITY_TYPES:
                errors.append(f"invalid entity type: {entity.entity_type}")
            if not entity.name.strip():
                errors.append("entity name is empty")

        for relation in result.relations:
            if relation.relation_type not in self.ALLOWED_RELATION_TYPES:
                errors.append(f"invalid relation type: {relation.relation_type}")
            if not relation.source_name.strip() or not relation.target_name.strip():
                errors.append("relation source/target name is empty")
            if relation.source_type not in self.ALLOWED_ENTITY_TYPES:
                errors.append(f"invalid relation source type: {relation.source_type}")
            if relation.target_type not in self.ALLOWED_ENTITY_TYPES:
                errors.append(f"invalid relation target type: {relation.target_type}")

        return (len(errors) == 0, errors)
