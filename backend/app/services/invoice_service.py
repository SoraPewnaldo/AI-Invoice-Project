"""Shared application service for processing PDF invoices and persisting results."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import DiscrepancyItem, InvoiceRecord
from app.schemas import (
    AgentTraceStep,
    DiscrepancyReport,
    ExtractedInvoiceData,
    InvoiceDetailOut,
    InvoiceSummaryOut,
    PurchaseOrderOut,
)
from app.services.invoice_agent import InvoiceIntelligenceAgent
from app.services.llm_client import InvoiceLLMClient
from app.services.rag_store import ChromaRAGStore


def save_and_process_invoice(
    *,
    db: Session,
    rag: ChromaRAGStore,
    settings: Settings,
    filename: str,
    pdf_bytes: bytes,
    external_reference_id: str | None = None,
) -> InvoiceRecord:
    """Persist an uploaded PDF to disk, run the LangGraph agent, and store results."""
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    safe_name = Path(filename).name or "invoice.pdf"
    invoice_id = str(uuid4())
    dest_path = upload_dir / f"{invoice_id}_{safe_name}"
    dest_path.write_bytes(pdf_bytes)

    llm_client = InvoiceLLMClient(settings)
    agent = InvoiceIntelligenceAgent(db=db, rag=rag, llm_client=llm_client)
    final_state = agent.run(dest_path)

    extracted = final_state["extracted"] or ExtractedInvoiceData()
    report = final_state["report"] or DiscrepancyReport(
        overall_status="needs_review",
        summary="Processing did not yield a discrepancy report.",
    )
    trace = final_state.get("trace", [])

    record = InvoiceRecord(
        id=invoice_id,
        filename=safe_name,
        file_path=str(dest_path),
        status=report.overall_status,
        vendor_name=extracted.vendor_name,
        invoice_number=extracted.invoice_number,
        invoice_date=extracted.invoice_date,
        due_date=extracted.due_date,
        po_number_ref=extracted.po_number,
        currency=extracted.currency or "USD",
        subtotal=extracted.subtotal,
        tax_amount=extracted.tax_amount,
        total_amount=extracted.total_amount,
        confidence_score=extracted.confidence_score,
        llm_provider_used=final_state.get("llm_provider_used", llm_client.active_provider),
        raw_text=final_state.get("raw_text", ""),
        extracted_json=extracted.model_dump_json(),
        discrepancy_report_json=report.model_dump_json(),
        report_markdown=final_state.get("report_markdown", ""),
        processing_trace_json=json.dumps([step.model_dump() for step in trace]),
        external_reference_id=external_reference_id,
        matched_po_id=final_state.get("matched_po_id"),
        discrepancies=[
            DiscrepancyItem(
                code=finding.code,
                severity=finding.severity,
                field=finding.field,
                expected_value=finding.expected_value,
                actual_value=finding.actual_value,
                explanation=finding.explanation,
            )
            for finding in report.findings
        ],
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    rag.upsert_invoice_summary(
        invoice_id=record.id,
        vendor_name=record.vendor_name or "Unknown",
        invoice_number=record.invoice_number or "Missing",
        po_number=record.po_number_ref or report.matched_po_number or "Missing",
        total_amount=record.total_amount,
        status=record.status,
        summary=report.summary,
    )
    return record


def to_invoice_summary(record: InvoiceRecord) -> InvoiceSummaryOut:
    """Convert an InvoiceRecord ORM instance into a lightweight summary schema."""
    return InvoiceSummaryOut(
        id=record.id,
        filename=record.filename,
        status=record.status,
        vendor_name=record.vendor_name,
        invoice_number=record.invoice_number,
        invoice_date=record.invoice_date,
        po_number_ref=record.po_number_ref,
        currency=record.currency,
        total_amount=record.total_amount,
        confidence_score=record.confidence_score,
        llm_provider_used=record.llm_provider_used,
        discrepancy_count=len(record.discrepancies),
        matched_po_number=record.matched_po.po_number if record.matched_po else None,
        created_at=record.created_at,
    )


def to_invoice_detail(record: InvoiceRecord) -> InvoiceDetailOut:
    """Convert an InvoiceRecord ORM instance into the full detail response schema."""
    extracted = ExtractedInvoiceData.model_validate_json(record.extracted_json)
    report = DiscrepancyReport.model_validate_json(record.discrepancy_report_json)
    raw_trace = json.loads(record.processing_trace_json or "[]")
    trace = [AgentTraceStep.model_validate(item) for item in raw_trace]
    matched_po = (
        PurchaseOrderOut.model_validate(record.matched_po) if record.matched_po else None
    )
    return InvoiceDetailOut(
        id=record.id,
        filename=record.filename,
        status=record.status,
        vendor_name=record.vendor_name,
        invoice_number=record.invoice_number,
        invoice_date=record.invoice_date,
        due_date=record.due_date,
        po_number_ref=record.po_number_ref,
        currency=record.currency,
        subtotal=record.subtotal,
        tax_amount=record.tax_amount,
        total_amount=record.total_amount,
        confidence_score=record.confidence_score,
        llm_provider_used=record.llm_provider_used,
        external_reference_id=record.external_reference_id,
        raw_text=record.raw_text,
        extracted_data=extracted,
        matched_po=matched_po,
        discrepancy_report=report,
        report_markdown=record.report_markdown,
        processing_trace=trace,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
