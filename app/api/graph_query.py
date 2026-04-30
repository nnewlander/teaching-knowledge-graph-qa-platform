from fastapi import APIRouter

from app.schemas.graph_query import GraphQueryRequest, GraphQueryResponse
from app.services.graph_query_service import GraphQueryService

router = APIRouter()


@router.post("/graph_query", response_model=GraphQueryResponse, response_model_exclude_none=True)
def graph_query(request: GraphQueryRequest) -> GraphQueryResponse:
    service = GraphQueryService()
    result = service.query(query=request.query, entity_terms=request.entity_terms, top_k=request.top_k)
    service.close()
    return GraphQueryResponse(**result)
