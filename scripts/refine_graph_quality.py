import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.repositories.neo4j_repository import Neo4jRepository


def main() -> None:
    repo = Neo4jRepository()
    before_counts = repo.get_graph_counts()
    before_clean = repo.get_cleanliness_stats()
    before_samples = repo.get_dirty_knowledgepoint_samples(20)

    refine_stats = repo.refine_graph_cleanliness()

    after_counts = repo.get_graph_counts()
    after_clean = repo.get_cleanliness_stats()
    after_samples = repo.get_dirty_knowledgepoint_samples(20)
    repo.close()

    print(
        json.dumps(
            {
                "message": "refine_graph_quality completed",
                "before": {**before_counts, **before_clean},
                "after": {**after_counts, **after_clean},
                "refine_stats": refine_stats,
                "dirty_knowledgepoint_samples_before": before_samples,
                "dirty_knowledgepoint_samples_after": after_samples,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
