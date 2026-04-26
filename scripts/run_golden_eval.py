import json
import sys
import argparse
from collections import Counter, defaultdict
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.services.qa_service import QAService


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="golden_questions_project3.json")
    args = parser.parse_args()
    dataset_path = Path(args.dataset)
    questions = json.loads(dataset_path.read_text(encoding="utf-8"))

    qa_service = QAService()
    passed = 0
    results = []
    grouped: dict[str, list[dict]] = defaultdict(list)

    for item in questions:
        question = item["question"]
        expected_relation = item["expected_relation_type"]
        expected_intent = item["expected_intent"]
        expected_entity = item["expected_entity"]
        response = qa_service.ask(question, debug=True)
        got_records = len(response.get("graph_records", []))
        intent = response.get("intent_type", "")
        cypher = response.get("generated_cypher", "")
        fallback_reason = response.get("fallback_reason")
        matched_nodes = response.get("matched_nodes", [])
        top_name = matched_nodes[0]["name"] if matched_nodes else ""
        entity_hit = str(expected_entity) in str(top_name)
        expected_behavior = item.get("expected_behavior", "应命中")
        should_fallback = expected_behavior in {"应fallback", "应提示澄清"}
        if should_fallback:
            ok = bool(fallback_reason)
        else:
            ok = got_records > 0 and expected_relation in cypher and intent == expected_intent and entity_hit
        if ok:
            passed += 1
        row = {
            "question": question,
            "expected_entity": expected_entity,
            "expected_intent": expected_intent,
            "expected_relation_type": expected_relation,
            "expected_answer_direction": item.get("expected_answer_direction", ""),
            "expected_behavior": expected_behavior,
            "intent_type": intent,
            "records": got_records,
            "fallback_reason": fallback_reason,
            "entity_hit": entity_hit,
            "mis_hit": should_fallback and got_records > 0 and not fallback_reason,
            "pass": ok,
        }
        results.append(row)
        grouped[expected_intent].append(row)

    qa_service.close()

    intent_stats = {}
    mis_hit_total = 0
    for intent_name, rows in grouped.items():
        total = len(rows)
        pass_count = sum(1 for r in rows if r["pass"])
        fallback_count = sum(1 for r in rows if r.get("fallback_reason"))
        mis_hits = sum(1 for r in rows if r.get("mis_hit"))
        mis_hit_total += mis_hits
        fail_rows = [r for r in rows if not r["pass"]]
        fail_counter = Counter((r.get("fallback_reason") or "mismatch_without_fallback") for r in fail_rows)
        intent_stats[intent_name] = {
            "question_count": total,
            "hit_rate": round(pass_count / total, 4) if total else 0,
            "fallback_count": fallback_count,
            "fallback_rate": round(fallback_count / total, 4) if total else 0,
            "mis_hit_rate": round(mis_hits / total, 4) if total else 0,
            "most_common_failure_reason": fail_counter.most_common(1)[0][0] if fail_counter else None,
            "failed_examples": [
                {
                    "question": r["question"],
                    "fallback_reason": r.get("fallback_reason"),
                    "intent_type": r.get("intent_type"),
                    "records": r.get("records"),
                }
                for r in fail_rows[:3]
            ],
        }

    print(
        json.dumps(
            {
                "message": "eval completed",
                "dataset": str(dataset_path),
                "total": len(questions),
                "passed": passed,
                "pass_rate": round(passed / len(questions), 4) if questions else 0,
                "fallback_rate": round(sum(1 for r in results if r.get("fallback_reason")) / len(questions), 4)
                if questions
                else 0,
                "mis_hit_rate": round(mis_hit_total / len(questions), 4) if questions else 0,
                "intent_stats": intent_stats,
                "results": results,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
