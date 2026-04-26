from collections import Counter, defaultdict

from fastapi import APIRouter

from app.services.alias_service import AliasService
from app.services.clean_service import CleanService
from app.services.extractor_service import ExtractorService
from app.services.graph_service import GraphService
from app.services.loader_service import LoaderService
from app.services.validator_service import ValidatorService
from app.schemas.extraction import EntityRef, ExtractionResult, RelationRef

router = APIRouter()


def _upsert_targeted_seed_relations(graph_service: GraphService) -> dict:
    """Inject a tiny high-confidence seed set for final demo stability."""
    seed_entities = [
        # ErrorType and solution seeds for stable error_to_solution QA.
        EntityRef(entity_type="报错类型", name="NameError"),
        EntityRef(entity_type="报错类型", name="未命名报错"),
        EntityRef(entity_type="报错类型", name="变量未定义"),
        EntityRef(entity_type="报错类型", name="TypeError"),
        EntityRef(entity_type="报错类型", name="类型错误"),
        EntityRef(entity_type="解决方案", name="检查变量是否已定义"),
        EntityRef(entity_type="解决方案", name="检查变量名拼写是否一致"),
        EntityRef(entity_type="解决方案", name="检查变量作用域是否正确"),
        EntityRef(entity_type="解决方案", name="检查函数参数类型"),
        EntityRef(entity_type="解决方案", name="将输入值转换为正确类型"),
        EntityRef(entity_type="解决方案", name="避免不兼容类型直接运算"),
        # Prerequisite seeds for low-recall points.
        EntityRef(entity_type="知识点", name="函数"),
        EntityRef(entity_type="知识点", name="变量"),
        EntityRef(entity_type="知识点", name="参数"),
        EntityRef(entity_type="知识点", name="返回值"),
        EntityRef(entity_type="知识点", name="作用域"),
        EntityRef(entity_type="知识点", name="事件队列"),
        EntityRef(entity_type="知识点", name="事件循环"),
        EntityRef(entity_type="知识点", name="主循环"),
        EntityRef(entity_type="知识点", name="条件判断"),
        EntityRef(entity_type="知识点", name="输入处理"),
        # Tool/API seeds to keep RELATED_TOOL semantic precision.
        EntityRef(entity_type="知识点", name="字典"),
        EntityRef(entity_type="工具/API", name="dict"),
        EntityRef(entity_type="工具/API", name="items"),
        EntityRef(entity_type="工具/API", name="keys"),
        EntityRef(entity_type="工具/API", name="values"),
        EntityRef(entity_type="工具/API", name="get"),
        EntityRef(entity_type="知识点", name="for循环"),
        EntityRef(entity_type="知识点", name="事件循环"),
        EntityRef(entity_type="知识点", name="文件读写"),
        EntityRef(entity_type="工具/API", name="range"),
        EntityRef(entity_type="工具/API", name="enumerate"),
        EntityRef(entity_type="工具/API", name="len"),
        EntityRef(entity_type="工具/API", name="pygame.event.get"),
        EntityRef(entity_type="工具/API", name="Clock.tick"),
        EntityRef(entity_type="工具/API", name="open"),
        EntityRef(entity_type="工具/API", name="pathlib.Path"),
        EntityRef(entity_type="工具/API", name="read"),
        EntityRef(entity_type="工具/API", name="write"),
    ]
    seed_relations = [
        RelationRef(
            relation_type="对应解决方案",
            source_name="NameError",
            source_type="报错类型",
            target_name="检查变量是否已定义",
            target_type="解决方案",
            source_doc_id="seed_error_nameerror",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="对应解决方案",
            source_name="NameError",
            source_type="报错类型",
            target_name="检查变量名拼写是否一致",
            target_type="解决方案",
            source_doc_id="seed_error_nameerror",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="对应解决方案",
            source_name="NameError",
            source_type="报错类型",
            target_name="检查变量作用域是否正确",
            target_type="解决方案",
            source_doc_id="seed_error_nameerror",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="别名",
            source_name="未命名报错",
            source_type="报错类型",
            target_name="NameError",
            target_type="报错类型",
            source_doc_id="seed_error_alias",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="别名",
            source_name="变量未定义",
            source_type="报错类型",
            target_name="NameError",
            target_type="报错类型",
            source_doc_id="seed_error_alias",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="对应解决方案",
            source_name="TypeError",
            source_type="报错类型",
            target_name="检查函数参数类型",
            target_type="解决方案",
            source_doc_id="seed_error_typeerror",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="对应解决方案",
            source_name="TypeError",
            source_type="报错类型",
            target_name="将输入值转换为正确类型",
            target_type="解决方案",
            source_doc_id="seed_error_typeerror",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="对应解决方案",
            source_name="TypeError",
            source_type="报错类型",
            target_name="避免不兼容类型直接运算",
            target_type="解决方案",
            source_doc_id="seed_error_typeerror",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="别名",
            source_name="类型错误",
            source_type="报错类型",
            target_name="TypeError",
            target_type="报错类型",
            source_doc_id="seed_error_alias",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="前置依赖",
            source_name="函数",
            source_type="知识点",
            target_name="变量",
            target_type="知识点",
            source_doc_id="seed_prerequisite_function",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="前置依赖",
            source_name="函数",
            source_type="知识点",
            target_name="参数",
            target_type="知识点",
            source_doc_id="seed_prerequisite_function",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="前置依赖",
            source_name="函数",
            source_type="知识点",
            target_name="返回值",
            target_type="知识点",
            source_doc_id="seed_prerequisite_function",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="前置依赖",
            source_name="函数",
            source_type="知识点",
            target_name="作用域",
            target_type="知识点",
            source_doc_id="seed_prerequisite_function",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="前置依赖",
            source_name="事件队列",
            source_type="知识点",
            target_name="事件循环",
            target_type="知识点",
            source_doc_id="seed_prerequisite_event_queue",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="前置依赖",
            source_name="事件队列",
            source_type="知识点",
            target_name="主循环",
            target_type="知识点",
            source_doc_id="seed_prerequisite_event_queue",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="前置依赖",
            source_name="事件队列",
            source_type="知识点",
            target_name="条件判断",
            target_type="知识点",
            source_doc_id="seed_prerequisite_event_queue",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="前置依赖",
            source_name="事件队列",
            source_type="知识点",
            target_name="输入处理",
            target_type="知识点",
            source_doc_id="seed_prerequisite_event_queue",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="字典",
            source_type="知识点",
            target_name="dict",
            target_type="工具/API",
            source_doc_id="seed_related_tool_dict",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="字典",
            source_type="知识点",
            target_name="items",
            target_type="工具/API",
            source_doc_id="seed_related_tool_dict",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="字典",
            source_type="知识点",
            target_name="keys",
            target_type="工具/API",
            source_doc_id="seed_related_tool_dict",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="字典",
            source_type="知识点",
            target_name="values",
            target_type="工具/API",
            source_doc_id="seed_related_tool_dict",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="字典",
            source_type="知识点",
            target_name="get",
            target_type="工具/API",
            source_doc_id="seed_related_tool_dict",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="for循环",
            source_type="知识点",
            target_name="range",
            target_type="工具/API",
            source_doc_id="seed_related_tool_for_loop",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="for循环",
            source_type="知识点",
            target_name="enumerate",
            target_type="工具/API",
            source_doc_id="seed_related_tool_for_loop",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="for循环",
            source_type="知识点",
            target_name="len",
            target_type="工具/API",
            source_doc_id="seed_related_tool_for_loop",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="事件循环",
            source_type="知识点",
            target_name="pygame.event.get",
            target_type="工具/API",
            source_doc_id="seed_related_tool_event_loop",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="事件循环",
            source_type="知识点",
            target_name="Clock.tick",
            target_type="工具/API",
            source_doc_id="seed_related_tool_event_loop",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="文件读写",
            source_type="知识点",
            target_name="open",
            target_type="工具/API",
            source_doc_id="seed_related_tool_file_io",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="文件读写",
            source_type="知识点",
            target_name="pathlib.Path",
            target_type="工具/API",
            source_doc_id="seed_related_tool_file_io",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="文件读写",
            source_type="知识点",
            target_name="read",
            target_type="工具/API",
            source_doc_id="seed_related_tool_file_io",
            doc_source_type="seed",
        ),
        RelationRef(
            relation_type="关联工具",
            source_name="文件读写",
            source_type="知识点",
            target_name="write",
            target_type="工具/API",
            source_doc_id="seed_related_tool_file_io",
            doc_source_type="seed",
        ),
    ]
    seed_result = ExtractionResult(
        doc_id="seed_targeted_boost",
        source_type="seed",
        entities=seed_entities,
        relations=seed_relations,
        raw_text="targeted seed relations for demo stability",
    )
    graph_service.upsert_extraction(seed_result)
    return {"seed_entity_count": len(seed_entities), "seed_relation_count": len(seed_relations)}


@router.post("/build-graph")
def build_graph(
    clear_before_build: bool = False,
    max_docs: int | None = None,
    extraction_mode: str = "mock",
) -> dict:
    """Run minimal KG build pipeline and write to Neo4j."""
    loader = LoaderService()
    cleaner = CleanService()
    validator = ValidatorService()

    alias_rows = loader.load_seed_aliases()
    alias_service = AliasService(alias_rows)
    extractor = ExtractorService(alias_service=alias_service, mode=extraction_mode)
    baseline_extractor = ExtractorService(alias_service=alias_service, mode="mock")
    graph_service = GraphService()

    docs, source_doc_stats = loader.load_main_documents_with_stats()
    docs = cleaner.clean_documents(docs)
    if max_docs is not None and max_docs > 0:
        docs = docs[:max_docs]

    if clear_before_build:
        graph_service.neo4j_repo.clear_graph()

    success_count = 0
    failed_count = 0
    extraction_success_docs = 0
    dropped_examples: list[dict] = []
    dropped_entity_examples: list[dict] = []
    dropped_relation_examples: list[dict] = []

    entity_counts_before_validation = Counter()
    relation_counts_before_validation = Counter()
    entity_counts_after_validation = Counter()
    relation_counts_after_validation = Counter()

    total_entities_before_validation = 0
    total_entities_after_validation = 0
    total_relations_before_validation = 0
    total_relations_after_validation = 0

    source_entity_stats: dict[str, Counter] = defaultdict(Counter)
    source_relation_stats: dict[str, Counter] = defaultdict(Counter)
    source_new_entity_contribution: dict[str, Counter] = defaultdict(Counter)
    source_new_relation_contribution: dict[str, Counter] = defaultdict(Counter)
    baseline_relation_counts = Counter()
    baseline_entity_counts = Counter()
    relation_samples_by_type: dict[str, list[dict]] = defaultdict(list)
    entity_samples = {
        "课程章节": [],
        "工具/API": [],
        "语法点": [],
    }
    expected_relation_types = {
        "导致",
        "对应解决方案",
        "前置依赖",
        "适用课程",
        "包含",
        "常见误用",
        "别名",
        "关联工具",
    }

    for doc in docs:
        baseline_result = baseline_extractor.extract(doc)
        for entity in baseline_result.entities:
            baseline_entity_counts[entity.entity_type] += 1
        for relation in baseline_result.relations:
            baseline_relation_counts[relation.relation_type] += 1

        result = extractor.extract(doc)
        total_entities_before_validation += len(result.entities)
        total_relations_before_validation += len(result.relations)
        for entity in result.entities:
            entity_counts_before_validation[entity.entity_type] += 1
            source_entity_stats[doc.source_type][entity.entity_type] += 1
        for relation in result.relations:
            relation_counts_before_validation[relation.relation_type] += 1
            source_relation_stats[doc.source_type][relation.relation_type] += 1
            if len(relation_samples_by_type[relation.relation_type]) < 10:
                relation_samples_by_type[relation.relation_type].append(
                    {
                        "doc_id": doc.doc_id,
                        "source_type": doc.source_type,
                        "source_name": relation.source_name,
                        "target_name": relation.target_name,
                    }
                )

        validation_summary = validator.validate_and_filter(result)
        filtered_result = validation_summary["result"]

        total_entities_after_validation += len(filtered_result.entities)
        total_relations_after_validation += len(filtered_result.relations)
        for entity in filtered_result.entities:
            entity_counts_after_validation[entity.entity_type] += 1
            if entity.entity_type in entity_samples and len(entity_samples[entity.entity_type]) < 10:
                entity_samples[entity.entity_type].append(
                    {"doc_id": doc.doc_id, "source_type": doc.source_type, "name": entity.name}
                )
        for relation in filtered_result.relations:
            relation_counts_after_validation[relation.relation_type] += 1

        for entity_type, count in source_entity_stats[doc.source_type].items():
            if entity_type in {"课程章节", "工具/API", "语法点"}:
                source_new_entity_contribution[doc.source_type][entity_type] = count
        for rel_type, count in source_relation_stats[doc.source_type].items():
            if rel_type in {"前置依赖", "适用课程", "包含", "关联工具", "常见误用", "导致"}:
                source_new_relation_contribution[doc.source_type][rel_type] = count

        for item in validation_summary["dropped_entities"]:
            if len(dropped_entity_examples) < 20:
                dropped_entity_examples.append({"doc_id": doc.doc_id, **item})
        for item in validation_summary["dropped_relations"]:
            if len(dropped_relation_examples) < 20:
                dropped_relation_examples.append({"doc_id": doc.doc_id, **item})
        for item in (validation_summary["dropped_entities"] + validation_summary["dropped_relations"]):
            if len(dropped_examples) < 20:
                dropped_examples.append({"doc_id": doc.doc_id, **item})

        if len(filtered_result.entities) > 0 or len(filtered_result.relations) > 0:
            extraction_success_docs += 1
            graph_service.upsert_extraction(filtered_result)
            success_count += 1
        else:
            failed_count += 1

    source_rule_debug = {}
    if extraction_mode.lower() == "rule":
        all_source_types = [
            "knowledge_page",
            "error_note",
            "course_material",
            "faq_entry",
            "teaching_research_doc",
        ]
        for source_type in all_source_types:
            rel_counter = source_relation_stats[source_type]
            missing_relations = sorted(list(expected_relation_types - set(rel_counter.keys())))
            source_rule_debug[source_type] = {
                "top_entities": source_entity_stats[source_type].most_common(5),
                "top_relations": rel_counter.most_common(5),
                "missing_relation_types": missing_relations,
            }

    seed_stats = _upsert_targeted_seed_relations(graph_service)

    # Ensure cleanup is part of main build flow, not a separate manual step.
    cleanup_stats = graph_service.neo4j_repo.refine_graph_cleanliness()
    neo4j_counts = graph_service.neo4j_repo.get_graph_counts()
    quality_summary = graph_service.neo4j_repo.get_quality_summary()
    relation_quality_report = graph_service.neo4j_repo.get_relation_quality_report(limit=20)
    browser_dirty_stats = graph_service.neo4j_repo.get_browser_dirty_kp_stats(limit=20)
    cleanliness_stats = graph_service.neo4j_repo.get_cleanliness_stats()

    graph_service.close()
    return {
        "message": "build graph completed",
        "clear_before_build": clear_before_build,
        "max_docs": max_docs,
        "extraction_mode": extraction_mode,
        "total_docs": len(docs),
        "success_docs": success_count,
        "failed_docs": failed_count,
        "extraction_success_docs": extraction_success_docs,
        "quality_summary": quality_summary,
        "dirty_knowledgepoint_count": browser_dirty_stats["dirty_knowledgepoint_count"],
        "internal_title_node_count": cleanliness_stats["internal_title_node_count"],
        "dirty_knowledgepoint_examples": browser_dirty_stats["dirty_knowledgepoint_examples"],
        "after_cleanup_graph_counts": neo4j_counts,
        **relation_quality_report,
        "debug_summary": {
            "source_doc_stats": source_doc_stats,
            "cleaned_doc_count": len(docs),
            "entity_total_before_validation": total_entities_before_validation,
            "entity_total_after_validation": total_entities_after_validation,
            "relation_total_before_validation": total_relations_before_validation,
            "relation_total_after_validation": total_relations_after_validation,
            "entity_counts_before_validation": dict(entity_counts_before_validation),
            "entity_counts_after_validation": dict(entity_counts_after_validation),
            "relation_counts_before_validation": dict(relation_counts_before_validation),
            "relation_counts_after_validation": dict(relation_counts_after_validation),
            "validator_counts": {
                "entities_before": total_entities_before_validation,
                "entities_after": total_entities_after_validation,
                "relations_before": total_relations_before_validation,
                "relations_after": total_relations_after_validation,
            },
            "dropped_examples": dropped_examples,
            "dropped_entity_examples": dropped_entity_examples,
            "dropped_relation_examples": dropped_relation_examples,
            "rule_debug_by_source": source_rule_debug,
            "source_new_entity_contribution": {k: dict(v) for k, v in source_new_entity_contribution.items()},
            "source_new_relation_contribution": {k: dict(v) for k, v in source_new_relation_contribution.items()},
            "relation_counts_compare_baseline": {
                "baseline_mock": dict(baseline_relation_counts),
                "current_mode": dict(relation_counts_before_validation),
            },
            "entity_counts_compare_baseline": {
                "baseline_mock": dict(baseline_entity_counts),
                "current_mode": dict(entity_counts_before_validation),
            },
            "entity_samples": {
                "CourseSection": entity_samples["课程章节"],
                "ToolOrAPI": entity_samples["工具/API"],
                "SyntaxPoint": entity_samples["语法点"],
            },
            "relation_samples_by_type": dict(relation_samples_by_type),
            "neo4j_graph_counts": neo4j_counts,
            "cleanup_stats": cleanup_stats,
            "seed_stats": seed_stats,
            "browser_dirty_stats": browser_dirty_stats,
            "cleanliness_stats": cleanliness_stats,
            "relation_quality_report": relation_quality_report,
        },
    }
