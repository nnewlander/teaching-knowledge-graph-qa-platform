from typing import Any

from pydantic import BaseModel, Field


class SourceDocument(BaseModel):
    """Unified source document model loaded from raw files."""

    doc_id: str = Field(..., description="Unique document identifier")
    source_type: str = Field(..., description="knowledge_page / error_note / course_material")
    title: str = Field(default="")
    content: str
    course_module: str = ""
    chapter_name: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
