from fastapi import APIRouter

from app.services.clean_service import CleanService
from app.services.loader_service import LoaderService

router = APIRouter()


@router.post("/ingest")
def ingest(max_docs: int | None = None) -> dict:
    """Load + clean source docs for initial pipeline."""
    loader = LoaderService()
    cleaner = CleanService()

    docs = loader.load_main_documents()
    if max_docs is not None and max_docs > 0:
        docs = docs[:max_docs]
    cleaned_docs = cleaner.clean_documents(docs)

    by_source: dict[str, int] = {}
    for doc in cleaned_docs:
        by_source[doc.source_type] = by_source.get(doc.source_type, 0) + 1

    return {
        "message": "ingest completed",
        "max_docs": max_docs,
        "raw_count": len(docs),
        "cleaned_count": len(cleaned_docs),
        "by_source": by_source,
    }
