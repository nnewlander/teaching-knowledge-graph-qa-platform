from pathlib import Path

from app.config import get_settings
from app.repositories.file_repository import FileRepository
from app.schemas.document import SourceDocument


class LoaderService:
    """Load raw files and normalize them into SourceDocument list."""

    def __init__(self, file_repo: FileRepository | None = None) -> None:
        self.settings = get_settings()
        self.file_repo = file_repo or FileRepository()

    def load_seed_aliases(self) -> list[dict[str, str]]:
        alias_path = Path(self.settings.data_dir) / self.settings.alias_seed_file
        return self.file_repo.read_csv(alias_path)

    def load_main_documents(self) -> list[SourceDocument]:
        docs, _ = self.load_main_documents_with_stats()
        return docs

    def load_main_documents_with_stats(self) -> tuple[list[SourceDocument], dict[str, int]]:
        docs: list[SourceDocument] = []
        source_stats = {
            "knowledge_pages": 0,
            "error_notes": 0,
            "course_materials": 0,
            "faq_entries": 0,
            "teaching_research_docs": 0,
        }

        source_specs = [
            (self.settings.knowledge_pages_file, "knowledge_page", "knowledge", "knowledge_pages"),
            (self.settings.error_notes_file, "error_note", "error", "error_notes"),
            (self.settings.course_materials_file, "course_material", "course", "course_materials"),
            (self.settings.faq_entries_file, "faq_entry", "faq", "faq_entries"),
            (self.settings.teaching_research_docs_file, "teaching_research_doc", "research", "teaching_research_docs"),
        ]

        for file_name, source_type, prefix, source_key in source_specs:
            path = Path(self.settings.data_dir) / file_name
            rows = self.file_repo.read_jsonl(path)
            source_stats[source_key] = len(rows)
            for idx, row in enumerate(rows):
                content = self._build_content_text(row, source_type)
                docs.append(
                    SourceDocument(
                        doc_id=str(row.get("id") or row.get("doc_id") or f"{prefix}_{idx}"),
                        source_type=source_type,
                        title=str(row.get("title") or row.get("error_name") or row.get("question") or ""),
                        content=content,
                        course_module=str(row.get("course_module") or row.get("module") or ""),
                        chapter_name=str(row.get("chapter_name") or row.get("chapter") or ""),
                        metadata={"raw": row, "source_file": file_name},
                    )
                )

        return docs, source_stats

    @staticmethod
    def _build_content_text(row: dict, source_type: str) -> str:
        raw_payload = str(row.get("raw_payload") or "")
        base_text = str(
            row.get("content")
            or row.get("text")
            or row.get("body")
            or row.get("description")
            or raw_payload
            or ""
        )

        hints: list[str] = []
        chapter_name = str(row.get("chapter_name") or row.get("chapter") or "")
        course_module = str(row.get("course_module") or row.get("module") or "")
        entity_hint = str(row.get("entity_primary_hint") or row.get("knowledge_points_hint") or "")
        alias_terms = str(row.get("alias_terms") or "")
        error_terms = str(row.get("related_error_terms") or row.get("error_terms_hint") or "")

        if chapter_name:
            hints.append(f"章节: {chapter_name}")
        if course_module:
            hints.append(f"适用课程: {course_module}")

        if source_type == "knowledge_page":
            if entity_hint:
                hints.append(f"语法: {entity_hint}")
                hints.append(f"前置知识: {entity_hint}")
            if alias_terms:
                hints.append(f"别名: {alias_terms}")
            if error_terms:
                hints.append(f"常见误用: {error_terms}")
            if course_module:
                hints.append(f"关联工具: {course_module}")

        if source_type == "course_material":
            if entity_hint:
                hints.append(f"本课主要讲: {entity_hint}")
                hints.append(f"课后练习涉及: {entity_hint}")
            if error_terms:
                hints.append(f"常见错误: {error_terms}")
            if course_module:
                hints.append(f"工具/API: {course_module}")
                hints.append(f"课堂场景: {course_module}")

        if source_type == "teaching_research_doc":
            if entity_hint:
                hints.append(f"前置能力: {entity_hint}")
                hints.append(f"教研结论: {entity_hint}")
            if error_terms:
                hints.append(f"易错点: {error_terms}")
                hints.append(f"常见误用: {error_terms}")
            if course_module:
                hints.append(f"推荐工具: {course_module}")
                hints.append(f"适用场景: {course_module}")

        return "\n".join([base_text, *hints]).strip()
