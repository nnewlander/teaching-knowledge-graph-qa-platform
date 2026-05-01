import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.repositories.neo4j_repository import Neo4jRepository


SEED_VERSION = "v1"

NODES = {
    "ErrorType": [
        "NameError",
        "TypeError",
        "SyntaxError",
        "IndexError",
        "KeyError",
        "IndentationError",
        "未定义变量",
        "变量名错误",
        "类型不匹配",
        "缩进错误",
        "循环边界错误",
    ],
    "KnowledgePoint": ["for循环", "条件判断", "变量定义", "变量", "函数调用", "列表索引", "字典访问"],
    "Solution": [
        "检查变量或函数是否先定义后使用",
        "检查变量名拼写、大小写和作用域",
        "检查循环 range 边界和缩进",
        "使用逐行跟踪理解循环变量变化",
        "使用流程图理解 if/elif/else 分支",
        "检查条件表达式和比较运算符",
        "检查数据类型和参数类型",
        "检查冒号、括号和缩进结构",
    ],
    "Misuse": [
        "循环边界、缩进和变量更新错误",
        "条件表达式和分支结构混淆",
        "变量未定义或命名不一致",
        "类型转换和参数类型不匹配",
        "索引越界和空列表访问",
    ],
}

RELATIONSHIPS = [
    ("ErrorType", "NameError", "HAS_SOLUTION", "Solution", "检查变量或函数是否先定义后使用"),
    ("ErrorType", "NameError", "RELATED_ERROR", "ErrorType", "未定义变量"),
    ("ErrorType", "NameError", "RELATED_ERROR", "ErrorType", "变量名错误"),
    ("ErrorType", "未定义变量", "HAS_SOLUTION", "Solution", "检查变量或函数是否先定义后使用"),
    ("ErrorType", "变量名错误", "HAS_SOLUTION", "Solution", "检查变量名拼写、大小写和作用域"),
    ("KnowledgePoint", "for循环", "COMMON_MISUSE", "Misuse", "循环边界、缩进和变量更新错误"),
    ("KnowledgePoint", "for循环", "HAS_SOLUTION", "Solution", "检查循环 range 边界和缩进"),
    ("KnowledgePoint", "for循环", "HAS_SOLUTION", "Solution", "使用逐行跟踪理解循环变量变化"),
    ("KnowledgePoint", "for循环", "CAUSES", "ErrorType", "循环边界错误"),
    ("ErrorType", "循环边界错误", "HAS_SOLUTION", "Solution", "检查循环 range 边界和缩进"),
    ("KnowledgePoint", "条件判断", "COMMON_MISUSE", "Misuse", "条件表达式和分支结构混淆"),
    ("KnowledgePoint", "条件判断", "HAS_SOLUTION", "Solution", "使用流程图理解 if/elif/else 分支"),
    ("KnowledgePoint", "条件判断", "HAS_SOLUTION", "Solution", "检查条件表达式和比较运算符"),
    ("KnowledgePoint", "条件判断", "CAUSES", "ErrorType", "SyntaxError"),
    ("KnowledgePoint", "变量定义", "RELATED_ERROR", "ErrorType", "未定义变量"),
    ("KnowledgePoint", "变量定义", "RELATED_ERROR", "ErrorType", "变量名错误"),
    ("KnowledgePoint", "变量定义", "COMMON_MISUSE", "Misuse", "变量未定义或命名不一致"),
    ("KnowledgePoint", "变量定义", "HAS_SOLUTION", "Solution", "检查变量或函数是否先定义后使用"),
    ("KnowledgePoint", "变量", "RELATED_ERROR", "ErrorType", "变量名错误"),
    ("ErrorType", "TypeError", "HAS_SOLUTION", "Solution", "检查数据类型和参数类型"),
    ("ErrorType", "TypeError", "RELATED_ERROR", "ErrorType", "类型不匹配"),
    ("ErrorType", "SyntaxError", "HAS_SOLUTION", "Solution", "检查冒号、括号和缩进结构"),
    ("ErrorType", "SyntaxError", "RELATED_ERROR", "ErrorType", "缩进错误"),
]


def clear_core_seed(repo: Neo4jRepository) -> None:
    repo.run_query("MATCH ()-[r]-() WHERE r.source = 'core_seed' DELETE r")
    repo.run_query("MATCH (n) WHERE n.source = 'core_seed' DETACH DELETE n")


def upsert_core_seed(repo: Neo4jRepository) -> dict:
    for label, names in NODES.items():
        for name in names:
            repo.run_query(
                f"MERGE (n:{label} {{name: $name}}) "
                "SET n.source = 'core_seed', n.seed_version = $seed_version",
                {"name": name, "seed_version": SEED_VERSION},
            )
    for src_label, src_name, rel, tgt_label, tgt_name in RELATIONSHIPS:
        repo.run_query(
            f"MERGE (a:{src_label} {{name: $src_name}}) "
            f"MERGE (b:{tgt_label} {{name: $tgt_name}}) "
            f"MERGE (a)-[r:{rel}]->(b) "
            "SET r.source = 'core_seed', r.confidence = 0.95, r.seed_version = $seed_version",
            {"src_name": src_name, "tgt_name": tgt_name, "seed_version": SEED_VERSION},
        )
    return {
        "inserted_or_matched_nodes": sum(len(v) for v in NODES.values()),
        "inserted_or_matched_relationships": len(RELATIONSHIPS),
        "seed_version": SEED_VERSION,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed core teaching KG data")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--clear-core-seed", action="store_true")
    args = parser.parse_args()

    if args.dry_run:
        print(
            json.dumps(
                {
                    "inserted_or_matched_nodes": sum(len(v) for v in NODES.values()),
                    "inserted_or_matched_relationships": len(RELATIONSHIPS),
                    "seed_version": SEED_VERSION,
                    "dry_run": True,
                },
                ensure_ascii=False,
            )
        )
        return

    repo = Neo4jRepository()
    try:
        if args.clear_core_seed:
            clear_core_seed(repo)
        result = upsert_core_seed(repo)
        print(json.dumps(result, ensure_ascii=False))
    finally:
        repo.close()


if __name__ == "__main__":
    main()
