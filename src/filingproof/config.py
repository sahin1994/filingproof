"""Settings. The defaults are the setup that was tested in the trial."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Change any of these with an environment variable, such as FILINGPROOF_PASSAGES_READ=5."""

    model_config = SettingsConfigDict(env_prefix="FILINGPROOF_", env_file=".env", extra="ignore")

    # Search
    search_by: Literal["both", "meaning", "keyword"] = "both"
    candidates: int = Field(50, ge=10, le=50, description="Passages taken from each search")
    rerank: bool = True
    passages_read: int = Field(8, ge=1, le=12, description="Passages the model reads")

    # Answers
    model: str = "ornith:9b"
    extra_tries: int = Field(1, ge=0, le=2, description="New tries after a failed check")
    show_nearby: bool = Field(True, description="Show an answer whose number is near its quote")

    # Models and services
    embedding_model: str = "BAAI/bge-large-en-v1.5"
    rerank_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    ollama_url: str = "http://localhost:11434"
    qdrant_url: str = "http://localhost:6333"
    data_dir: Path = Path("data")
