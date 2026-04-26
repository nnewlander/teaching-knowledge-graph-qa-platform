from pydantic import BaseModel, Field


class QARequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)


class QAResponse(BaseModel):
    question: str
    detected_entities: list[dict] = Field(default_factory=list)
    matched_nodes: list[dict] = Field(default_factory=list)
    intent_type: str
    generated_cypher: str = ""
    graph_records: list[dict] = Field(default_factory=list)
    natural_language_answer: str
    fallback_reason: str | None = None
    debug_details: dict | None = None
