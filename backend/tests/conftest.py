"""Pytest fixtures providing isolated SQLite, in-memory ChromaDB, and FastAPI TestClient."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.rag_store import ChromaRAGStore


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Create isolated settings pointing to pytest temporary directory."""
    db_file = tmp_path / "test_invoice_agent.db"
    return Settings(
        llm_provider="mock",
        database_url=f"sqlite:///{db_file.as_posix()}",
        chroma_persist_dir=str(tmp_path / "chroma"),
        upload_dir=str(tmp_path / "uploads"),
        sample_dir=str(tmp_path / "samples"),
        integration_api_key="",
    )


@pytest.fixture
def rag_store() -> ChromaRAGStore:
    """Create an isolated in-memory ChromaDB vector store for each test."""
    return ChromaRAGStore(in_memory=True)


@pytest.fixture
def client(test_settings: Settings, rag_store: ChromaRAGStore) -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient with seeded Purchase Orders, RAG policies, and sample PDFs."""
    app = create_app(settings=test_settings, rag_store=rag_store, seed_on_startup=True)
    with TestClient(app) as test_client:
        yield test_client
