from app.schemas.document import SourceDocument
from app.utils.text_cleaner import clean_text


class CleanService:
    """Apply basic normalization for document text."""

    def clean_documents(self, docs: list[SourceDocument]) -> list[SourceDocument]:
        cleaned_docs: list[SourceDocument] = []
        for doc in docs:
            cleaned_docs.append(
                doc.model_copy(update={"content": clean_text(doc.content), "title": clean_text(doc.title)})
            )
        return cleaned_docs
