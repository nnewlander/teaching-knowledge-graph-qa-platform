import argparse

import requests


def main() -> None:
    parser = argparse.ArgumentParser(description="Test /graph_query API")
    parser.add_argument("--base-url", default="http://127.0.0.1:8002", help="API base url")
    args = parser.parse_args()

    cases = [
        ("NameError", "NameError 变量未定义 函数名未定义", ["NameError", "变量", "报错排查"]),
        ("for循环", "for循环 常见错误 解决方法", ["for循环", "循环", "报错排查"]),
        ("条件判断", "条件判断 常见错误 解决方法", ["条件判断", "if语句", "报错排查"]),
        ("变量定义", "变量定义 常见错误 解决方法", ["变量", "变量定义", "报错排查"]),
    ]
    required = {"entity", "entity_type", "relation", "target", "evidence", "score", "metadata"}
    pass_count = 0
    for name, query, entity_terms in cases:
        payload = {
            "query": query,
            "entity_terms": entity_terms,
            "top_k": 5,
            "request_id": f"local-test-graph-query-{name}",
        }
        response = requests.post(f"{args.base_url}/graph_query", json=payload, timeout=20)
        response.raise_for_status()
        data = response.json()
        records = data.get("records", [])
        debug = data.get("debug", {})
        print(f"\n=== case: {name} ===")
        print(f"status_code: {response.status_code}")
        print(f"records_count: {len(records)}")
        print("top3_records:")
        for idx, rec in enumerate(records[:3], start=1):
            print(
                f"  [{idx}] entity={rec.get('entity')} | entity_type={rec.get('entity_type')} | "
                f"relation={rec.get('relation')} | target={rec.get('target')} | "
                f"score={rec.get('score')} | source={rec.get('metadata', {}).get('source')} | "
                f"evidence={str(rec.get('evidence', ''))[:120]}"
            )
        print(f"debug.detected_entities: {debug.get('detected_entities')}")
        print(f"debug.kg_query_intent: {debug.get('kg_query_intent')}")
        print(f"debug.kg_query_topic: {debug.get('kg_query_topic')}")
        print(f"debug.selected_entity: {debug.get('selected_entity')}")
        print(f"debug.selected_entity_score_breakdown: {debug.get('selected_entity_score_breakdown')}")
        print(f"debug.selected_entity_source: {debug.get('selected_entity_source')}")
        print(f"debug.selected_entity_reason: {debug.get('selected_entity_reason')}")
        print(f"debug.neo4j_top1_quality: {debug.get('neo4j_top1_quality')}")
        print(f"debug.top_record_reason: {debug.get('top_record_reason')}")
        print(f"debug.ranking_reason: {debug.get('ranking_reason')}")
        print(f"debug.fallback_promoted_to_top1: {debug.get('fallback_promoted_to_top1')}")
        print(f"debug.generic_top1_low_value: {debug.get('generic_top1_low_value')}")
        print(f"debug.selected_template: {debug.get('selected_template')}")
        print(f"debug.generated_cypher: {debug.get('generated_cypher')}")
        print(f"debug.raw_graph_record_count: {debug.get('raw_graph_record_count')}")
        print(f"debug.generic_neighbor_used: {debug.get('generic_neighbor_used')}")
        print(f"debug.fallback_used: {debug.get('fallback_used')}")
        print(f"debug.fallback_reason: {debug.get('fallback_reason')}")
        if records:
            missing = required - set(records[0].keys())
            if missing:
                raise AssertionError(f"{name} missing record fields: {missing}")
        quality_pass = evaluate_quality(name, records, debug)
        print(f"quality_pass: {quality_pass}")
        if quality_pass:
            pass_count += 1
    total = len(cases)
    print("\nfield_validation: passed")
    print("quality_summary:")
    print(f"- total_cases: {total}")
    print(f"- quality_pass_cases: {pass_count}")
    print(f"- quality_pass_rate: {pass_count / total:.1f}")


def evaluate_quality(case_name: str, records: list[dict], debug: dict) -> bool:
    if not records:
        return False
    top = records[0]
    text = f"{top.get('entity','')} {top.get('relation','')} {top.get('target','')} {top.get('evidence','')}".lower()
    if case_name == "NameError":
        return any(k in text for k in ["nameerror", "未定义变量", "变量名错误", "命名错误", "has_solution"])
    if case_name == "for循环":
        return any(k in text for k in ["for循环", "循环", "common_misuse", "循环边界", "缩进", "变量更新"])
    if case_name == "条件判断":
        return any(k in text for k in ["条件判断", "if", "分支", "common_misuse", "条件表达式"])
    if case_name == "变量定义":
        if "条件判断_变量教学讲义" in text:
            return False
        return any(k in text for k in ["变量定义", "变量", "未定义变量", "命名错误", "related_error"])
    return False


if __name__ == "__main__":
    main()
