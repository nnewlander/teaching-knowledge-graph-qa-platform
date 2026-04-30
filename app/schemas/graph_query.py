from pydantic import BaseModel, Field


class GraphQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    entity_terms: list[str] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)
    request_id: str | None = None


class KGEvidenceItem(BaseModel):
    entity: str
    entity_type: str
    relation: str
    target: str
    evidence: str
    score: float
    metadata: dict = Field(default_factory=dict)


class GraphQueryResponse(BaseModel):
    records: list[KGEvidenceItem] = Field(default_factory=list)
    query: str
    route_trace: list[str] = Field(default_factory=list)
    debug: dict = Field(default_factory=dict)
