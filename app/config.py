from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from .env and environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Walnut Teacher KG Platform"
    app_env: str = "dev"

    data_dir: Path = Field(default=Path("project3_kg_raw_data_10pct/data"))
    knowledge_pages_file: str = "raw_knowledge_pages_10pct.jsonl"
    error_notes_file: str = "raw_error_notes_10pct.jsonl"
    course_materials_file: str = "raw_course_materials_10pct.jsonl"
    faq_entries_file: str = "raw_faq_entries_10pct.jsonl"
    teaching_research_docs_file: str = "raw_teaching_research_docs_10pct.jsonl"
    schema_seed_file: str = "schema_seed.json"
    alias_seed_file: str = "entity_alias_seed_10pct.csv"
    relation_seed_file: str = "relation_annotation_seed_10pct.jsonl"
    eval_queries_file: str = "graph_query_eval_10pct.jsonl"

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_username: str = "neo4j"
    neo4j_password: str = "neo4j"
    neo4j_database: str = "neo4j"

    llm_provider: str = "mock"
    llm_model_name: str = "qwen2.5-7b-instruct"
    extraction_mode: str = "mock"
    extract_retry_count: int = 2


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
