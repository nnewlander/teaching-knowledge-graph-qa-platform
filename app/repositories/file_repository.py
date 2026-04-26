import csv
from pathlib import Path
from typing import Any

from app.utils.jsonl_reader import read_jsonl


class FileRepository:
    """File-based read operations for jsonl/csv source data."""

    def read_jsonl(self, file_path: Path) -> list[dict[str, Any]]:
        if not file_path.exists():
            return []
        return list(read_jsonl(file_path))

    def read_csv(self, file_path: Path) -> list[dict[str, str]]:
        if not file_path.exists():
            return []
        rows: list[dict[str, str]] = []
        with file_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rows.append({k: (v or "") for k, v in row.items()})
        return rows
