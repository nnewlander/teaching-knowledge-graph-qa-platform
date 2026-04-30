from fastapi import FastAPI

from app.api.ingest import router as ingest_router
from app.api.build_graph import router as build_graph_router
from app.api.graph_query import router as graph_query_router
from app.api.qa import router as qa_router
from app.repositories.neo4j_repository import Neo4jRepository


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    app = FastAPI(title="Walnut Teacher KG Platform", version="0.1.0")

    app.include_router(ingest_router, prefix="/api", tags=["ingest"])
    app.include_router(build_graph_router, prefix="/api", tags=["graph"])
    app.include_router(qa_router, prefix="/api", tags=["qa"])
    app.include_router(graph_query_router, tags=["graph-query"])

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/ready")
    def ready() -> dict:
        neo4j_connected = False
        node_count = 0
        relation_count = 0
        try:
            repo = Neo4jRepository()
            counts = repo.get_graph_counts()
            repo.close()
            neo4j_connected = True
            node_count = counts.get("node_count", 0)
            relation_count = counts.get("relation_count", 0)
        except Exception:
            neo4j_connected = False

        status = "ready" if neo4j_connected else "not_ready"
        return {
            "status": status,
            "neo4j_connected": neo4j_connected,
            "graph_node_count": node_count,
            "graph_relation_count": relation_count,
        }

    return app


app = create_app()
