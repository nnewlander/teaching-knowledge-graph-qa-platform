from pydantic import BaseModel, Field


class EntityRef(BaseModel):
    """Entity abstraction for extracted graph objects."""

    entity_type: str = Field(..., description="知识点/报错类型/解决方案/课程章节")
    name: str
    source_doc_id: str = ""
    source_type: str = ""
    course_module: str = ""
    chapter_name: str = ""


class RelationRef(BaseModel):
    """Relation abstraction for extracted graph edges."""

    relation_type: str = Field(..., description="导致/对应解决方案/前置依赖/适用课程")
    source_name: str
    source_type: str
    target_name: str
    target_type: str
    source_doc_id: str = ""
    doc_source_type: str = ""
    course_module: str = ""
    chapter_name: str = ""


class ExtractionResult(BaseModel):
    """Structured extraction result used by graph builder."""

    doc_id: str
    source_type: str = ""
    entities: list[EntityRef] = Field(default_factory=list)
    relations: list[RelationRef] = Field(default_factory=list)
    raw_text: str = ""
