import json, re, html
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

def strip_html_tags(text: str) -> str:
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.S)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()

def normalize_alias(text: str) -> str:
    alias_map = {
        "变量名错误": "NameError: name is not defined",
        "命名错误": "NameError: name is not defined",
        "缩进错误": "IndentationError: unexpected indent",
        "缩进不一致": "IndentationError: unindent does not match any outer indentation level",
    }
    for k, v in alias_map.items():
        text = text.replace(k, v)
    return text

def load_jsonl(path: Path):
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)

if __name__ == "__main__":
    src = DATA_DIR / "raw_knowledge_pages_10pct.jsonl"
    for i, row in enumerate(load_jsonl(src)):
        text = row["raw_payload"]
        if row.get("content_format") == "html":
            text = strip_html_tags(text)
        text = normalize_alias(text)
        print(row["record_id"], text[:180])
        if i >= 4:
            break
