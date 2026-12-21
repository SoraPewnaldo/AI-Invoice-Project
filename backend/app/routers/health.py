"""Health and runtime configuration status endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.deps import get_app_settings, get_db, get_rag_store
from app.models import InvoiceRecord, PurchaseOrder
from app.schemas import HealthResponse
from app.services.rag_store import ChromaRAGStore

router = APIRouter(prefix="/api/v1", tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    rag: ChromaRAGStore = Depends(get_rag_store),
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse:
    """Return database, ChromaDB, and LLM provider status."""
    po_count = db.execute(select(func.count(PurchaseOrder.id))).scalar_one()
    inv_count = db.execute(select(func.count(InvoiceRecord.id))).scalar_one()
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"

    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        database_dialect=dialect,
        active_llm_provider=settings.resolve_active_provider(),
        configured_llm_mode=settings.llm_provider,
        chroma_collections=rag.collection_counts(),
        purchase_order_count=int(po_count or 0),
        invoice_count=int(inv_count or 0),
    )
