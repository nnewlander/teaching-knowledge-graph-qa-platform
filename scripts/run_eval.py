import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.repositories.file_repository import FileRepository
from app.services.qa_service import QAService


def main() -> None:
    settings = get_settings()
    file_repo = FileRepository()
    qa_service = QAService()

    eval_path = Path(settings.data_dir) / settings.eval_queries_file
    eval_rows = file_repo.read_jsonl(eval_path)

    for row in eval_rows[:5]:
        query = str(row.get("question") or row.get("query") or "")
        response = qa_service.ask(query)
        print(
            {
                "question": query,
                "answer": response.get("natural_language_answer"),
                "intent_type": response.get("intent_type"),
                "records": len(response.get("graph_records", [])),
                "fallback_reason": response.get("fallback_reason"),
            }
        )

    qa_service.close()


if __name__ == "__main__":
    main()
