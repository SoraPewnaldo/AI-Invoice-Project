"""External integration API routes for ERP/accounting systems and RAG queries."""

import base64
import binascii

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import Settings
from app.deps import get_app_settings, get_db, get_rag_store, verify_integration_api_key
from app.schemas import (
    IntegrationVerifyRequest,
    IntegrationVerifyResponse,
    RAGSearchRequest,
    RAGSearchResponse,
)
from app.services.invoice_service import save_and_process_invoice, to_invoice_detail
from app.services.rag_store import ChromaRAGStore

router = APIRouter(
    prefix="/api/v1/integrations",
    tags=["External Integrations"],
    dependencies=[Depends(verify_integration_api_key)],
)


@router.post(
    "/verify",
    response_model=IntegrationVerifyResponse,
    status_code=status.HTTP_201_CREATED,
)
def verify_invoice_for_external_app(
    payload: IntegrationVerifyRequest,
    db: Session = Depends(get_db),
    rag: ChromaRAGStore = Depends(get_rag_store),
    settings: Settings = Depends(get_app_settings),
) -> IntegrationVerifyResponse:
    """Accept a base64-encoded PDF invoice from an external ERP and return reconciliation verdict."""
    try:
        pdf_bytes = base64.b64decode(payload.pdf_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid base64 PDF payload: {exc}",
        ) from exc

    if not pdf_bytes.startswith(b"%PDF"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Decoded payload is not a valid PDF document.",
        )

    record = save_and_process_invoice(
        db=db,
        rag=rag,
        settings=settings,
        filename=payload.filename,
        pdf_bytes=pdf_bytes,
        external_reference_id=payload.external_reference_id,
    )
    detail = to_invoice_detail(record)
    return IntegrationVerifyResponse(
        invoice_id=detail.id,
        external_reference_id=detail.external_reference_id,
        status=detail.discrepancy_report.overall_status,
        approved_for_payment=detail.discrepancy_report.overall_status == "matched",
        extracted_data=detail.extracted_data,
        matched_po_number=detail.discrepancy_report.matched_po_number,
        discrepancy_report=detail.discrepancy_report,
        report_markdown=detail.report_markdown,
        llm_provider_used=detail.llm_provider_used,
    )


@router.post("/rag-search", response_model=RAGSearchResponse)
def search_rag_knowledge_base(
    payload: RAGSearchRequest,
    rag: ChromaRAGStore = Depends(get_rag_store),
) -> RAGSearchResponse:
    """Query ChromaDB collections (purchase orders, vendor policies, or invoice history)."""
    hits = rag.search(payload.collection, query=payload.query, top_k=payload.top_k)
    return RAGSearchResponse(collection=payload.collection, query=payload.query, hits=hits)
