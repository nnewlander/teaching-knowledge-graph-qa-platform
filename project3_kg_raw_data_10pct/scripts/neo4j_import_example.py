import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

def load_jsonl(path: Path):
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)

# 这里只演示把标注基准导出成 nodes / relationships 的 CSV 草稿。
if __name__ == "__main__":
    ann_path = DATA_DIR / "relation_annotation_seed_10pct.jsonl"
    node_seen = set()
    rel_seen = set()

    for row in load_jsonl(ann_path):
        for ent in row["entities"]:
            node_seen.add((ent["normalized_name"], ent["label"]))
        for rel in row["relations"]:
            from_ent = next(e for e in row["entities"] if e["id"] == rel["from_id"])
            to_ent = next(e for e in row["entities"] if e["id"] == rel["to_id"])
            rel_seen.add((from_ent["normalized_name"], rel["type"], to_ent["normalized_name"]))

    print(f"nodes={len(node_seen)}")
    print(f"rels={len(rel_seen)}")
    print("示例节点：", list(node_seen)[:5])
    print("示例关系：", list(rel_seen)[:5])
