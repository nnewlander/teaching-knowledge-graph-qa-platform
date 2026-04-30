import json
from pathlib import Path

from app.repositories.neo4j_repository import Neo4jRepository


def main() -> None:
    output_dir = Path("outputs")
    output_dir.mkdir(parents=True, exist_ok=True)

    repo = Neo4jRepository()
    try:
        label_stats = repo.run_query(
            "MATCH (n) UNWIND labels(n) AS label RETURN label, count(*) AS count ORDER BY count DESC"
        )
        relation_stats = repo.run_query(
            "MATCH ()-[r]->() RETURN type(r) AS relation_type, count(*) AS count ORDER BY count DESC"
        )

        label_examples = {}
        for row in label_stats:
            label = row["label"]
            samples = repo.run_query(
                "MATCH (n) WHERE $label IN labels(n) RETURN properties(n) AS props LIMIT 5",
                {"label": label},
            )
            label_examples[label] = samples

        relation_examples = {}
        for row in relation_stats:
            rel_type = row["relation_type"]
            samples = repo.run_query(
                "MATCH (a)-[r]->(b) WHERE type(r) = $rel_type "
                "RETURN properties(a) AS source_props, type(r) AS relation_type, properties(b) AS target_props LIMIT 5",
                {"rel_type": rel_type},
            )
            relation_examples[rel_type] = samples

        property_names = repo.run_query(
            "MATCH (n) UNWIND keys(n) AS key RETURN key, count(*) AS count ORDER BY count DESC LIMIT 100"
        )
        common_property_names = [x["key"] for x in property_names]

        inspection = {
            "node_label_stats": label_stats,
            "relation_type_stats": relation_stats,
            "label_examples_top5": label_examples,
            "relation_examples_top5": relation_examples,
            "common_property_names": common_property_names,
            "important_property_hints": ["name", "title", "entity_name", "text", "content", "source_id"],
        }

        json_path = output_dir / "graph_schema_inspection.json"
        md_path = output_dir / "graph_schema_inspection.md"
        json_path.write_text(json.dumps(inspection, ensure_ascii=False, indent=2), encoding="utf-8")

        lines = ["# Graph Schema Inspection", ""]
        lines.append("## Node Labels")
        for row in label_stats:
            lines.append(f"- {row['label']}: {row['count']}")
        lines.append("")
        lines.append("## Relationship Types")
        for row in relation_stats:
            lines.append(f"- {row['relation_type']}: {row['count']}")
        lines.append("")
        lines.append("## Label Examples (Top 5)")
        for label, samples in label_examples.items():
            lines.append(f"### {label}")
            for sample in samples:
                lines.append(f"- {json.dumps(sample.get('props', {}), ensure_ascii=False)}")
            lines.append("")
        lines.append("## Relationship Examples (Top 5)")
        for rel_type, samples in relation_examples.items():
            lines.append(f"### {rel_type}")
            for sample in samples:
                lines.append(
                    "- "
                    + json.dumps(
                        {
                            "source": sample.get("source_props", {}),
                            "relation": sample.get("relation_type"),
                            "target": sample.get("target_props", {}),
                        },
                        ensure_ascii=False,
                    )
                )
            lines.append("")
        lines.append("## Common Property Names")
        for key in common_property_names:
            lines.append(f"- {key}")
        md_path.write_text("\n".join(lines), encoding="utf-8")
        print(f"Saved: {json_path}")
        print(f"Saved: {md_path}")
    finally:
        repo.close()


if __name__ == "__main__":
    main()
