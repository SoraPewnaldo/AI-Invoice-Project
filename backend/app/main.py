"""FastAPI application factory and startup lifecycle."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.database import create_db_engine, create_session_factory, init_db
from app.routers import health, integrations, invoices, purchase_orders
from app.services.rag_store import ChromaRAGStore
from app.services.seed_data import seed_database_and_rag


def create_app(
    settings: Settings | None = None,
    *,
    rag_store: ChromaRAGStore | None = None,
    seed_on_startup: bool = True,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    engine = create_db_engine(resolved_settings.database_url)
    session_factory = create_session_factory(engine)
    resolved_rag = rag_store or ChromaRAGStore(persist_dir=resolved_settings.chroma_persist_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        init_db(engine)
        if seed_on_startup:
            with session_factory() as db:
                seed_database_and_rag(
                    db=db,
                    rag=resolved_rag,
                    sample_dir=Path(resolved_settings.sample_dir),
                )
        yield
        engine.dispose()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description=(
            "AI-powered PDF invoice extraction, LLM interpretation, LangGraph tool calling, "
            "ChromaDB RAG reconciliation, and discrepancy reporting API."
        ),
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.rag_store = resolved_rag

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(invoices.router)
    app.include_router(purchase_orders.router)
    app.include_router(integrations.router)

    return app


app = create_app()
