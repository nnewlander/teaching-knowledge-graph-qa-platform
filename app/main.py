from fastapi import FastAPI

from app.api.ingest import router as ingest_router
from app.api.build_graph import router as build_graph_router
from app.api.qa import router as qa_router


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    app = FastAPI(title="Walnut Teacher KG Platform", version="0.1.0")

    app.include_router(ingest_router, prefix="/api", tags=["ingest"])
    app.include_router(build_graph_router, prefix="/api", tags=["graph"])
    app.include_router(qa_router, prefix="/api", tags=["qa"])

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
