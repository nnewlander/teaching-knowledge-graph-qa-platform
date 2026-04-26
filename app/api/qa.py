from fastapi import APIRouter

from app.schemas.qa import QARequest, QAResponse
from app.services.qa_service import QAService

router = APIRouter()


@router.post("/qa", response_model=QAResponse, response_model_exclude_none=True)
def graph_qa(request: QARequest, debug: bool = False) -> QAResponse:
    service = QAService()
    result = service.ask(request.question, debug=debug)
    service.close()
    return QAResponse(**result)
