import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.services.clean_service import CleanService
from app.services.loader_service import LoaderService


def main() -> None:
    loader = LoaderService()
    cleaner = CleanService()

    docs = loader.load_main_documents()
    cleaned_docs = cleaner.clean_documents(docs)
    print({"raw_count": len(docs), "cleaned_count": len(cleaned_docs)})


if __name__ == "__main__":
    main()
