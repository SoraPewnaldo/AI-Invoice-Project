"""FastAPI dependency providers for settings, database sessions, RAG store, and API auth."""

from collections.abc import Generator
from typing import cast

from fastapi import Header, HTTPException, Request, status
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.services.rag_store import ChromaRAGStore


def get_app_settings(request: Request) -> Settings:
    """Return the active Settings instance from FastAPI app state."""
    return cast(Settings, request.app.state.settings)


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy session from app state."""
    session_factory = cast(sessionmaker[Session], request.app.state.session_factory)
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def get_rag_store(request: Request) -> ChromaRAGStore:
    """Return the active ChromaRAGStore instance from app state."""
    return cast(ChromaRAGStore, request.app.state.rag_store)


def verify_integration_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Enforce X-API-Key when INTEGRATION_API_KEY is configured."""
    settings = get_app_settings(request)
    expected = settings.integration_api_key.strip()
    if expected and x_api_key != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header.",
        )
