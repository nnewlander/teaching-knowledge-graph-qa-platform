import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.services.alias_service import AliasService
from app.services.clean_service import CleanService
from app.services.extractor_service import ExtractorService
from app.services.graph_service import GraphService
from app.services.loader_service import LoaderService
from app.services.validator_service import ValidatorService


def _collect_stats(graph_service: GraphService) -> dict:
    repo = graph_service.neo4j_repo
    counts = repo.get_graph_counts()
    dirty = repo.run_query(
        """
        MATCH (n)
        WHERE n.name CONTAINS '[' OR n.name CONTAINS ']'
           OR n.name STARTS WITH "'" OR n.name ENDS WITH "'"
        RETURN count(n) AS c
        """
    )[0]["c"]
    title_like = repo.run_query(
        """
        MATCH (n:KnowledgePoint)
        WHERE n.name CONTAINS '内部知识页'
           OR n.name =~ '.*_v[0-9]+(\\.[0-9]+)?$'
           OR n.name CONTAINS '教学讲义'
           OR n.name CONTAINS '教学手册'
        RETURN count(n) AS c
        """
    )[0]["c"]
    for_loop_applies = repo.run_query(
        """
        MATCH (k:KnowledgePoint {name:'for循环'})-[:APPLIES_TO]->(c:CourseSection)
        RETURN k.name AS name, collect(DISTINCT c.name) AS sections
        """
    )
    for_loop_rels = repo.run_query(
        """
        MATCH (k:KnowledgePoint {name:'for循环'})-[r]->(x)
        RETURN type(r) AS relation_type, x.name AS target_name
        ORDER BY relation_type, target_name
        """
    )
    return {
        "node_count": counts["node_count"],
        "relation_count": counts["relation_count"],
        "dirty_node_count": dirty,
        "title_like_kp_count": title_like,
        "for_loop_applies_to_sections": for_loop_applies,
        "for_loop_relations": for_loop_rels,
    }


def main() -> None:
    loader = LoaderService()
    cleaner = CleanService()
    validator = ValidatorService()
    graph_service = GraphService()

    before = _collect_stats(graph_service)

    alias_rows = loader.load_seed_aliases()
    alias_service = AliasService(alias_rows)
    extractor = ExtractorService(alias_service=alias_service, mode="rule")

    graph_service.neo4j_repo.clear_graph()

    docs = cleaner.clean_documents(loader.load_main_documents())
    success = 0
    failed = 0

    for doc in docs:
        result = extractor.extract(doc)
        validation_summary = validator.validate_and_filter(result)
        filtered = validation_summary["result"]
        if filtered.entities or filtered.relations:
            graph_service.upsert_extraction(filtered)
            success += 1
        else:
            failed += 1

    after = _collect_stats(graph_service)
    graph_service.close()

    print(
        json.dumps(
            {
                "message": "repair_graph_anchors completed",
                "build_stats": {"total_docs": len(docs), "success_docs": success, "failed_docs": failed},
                "before": before,
                "after": after,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
