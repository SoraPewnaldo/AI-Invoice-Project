"""Invoice upload, sample demo analysis, listing, detail view, and report download routes."""

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.deps import get_app_settings, get_db, get_rag_store
from app.models import InvoiceRecord
from app.schemas import InvoiceDetailOut, InvoiceSummaryOut, SampleInfoOut
from app.services.invoice_service import (
    save_and_process_invoice,
    to_invoice_detail,
    to_invoice_summary,
)
from app.services.rag_store import ChromaRAGStore
from app.services.seed_data import ensure_sample_pdfs, get_sample_specs

router = APIRouter(prefix="/api/v1", tags=["Invoices"])


@router.get("/samples", response_model=list[SampleInfoOut])
def list_sample_invoices(settings: Settings = Depends(get_app_settings)) -> list[SampleInfoOut]:
    """List bundled sample PDF invoices available for 1-click testing."""
    ensure_sample_pdfs(Path(settings.sample_dir))
    return get_sample_specs()


@router.post(
    "/invoices/upload",
    response_model=InvoiceDetailOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_invoice_pdf(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    rag: ChromaRAGStore = Depends(get_rag_store),
    settings: Settings = Depends(get_app_settings),
) -> InvoiceDetailOut:
    """Upload a PDF invoice, run the LangGraph reconciliation agent, and return full findings."""
    filename = file.filename or "uploaded_invoice.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    pdf_bytes = await file.read()
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty or not a valid PDF document.",
        )

    record = save_and_process_invoice(
        db=db,
        rag=rag,
        settings=settings,
        filename=filename,
        pdf_bytes=pdf_bytes,
    )
    return to_invoice_detail(record)


@router.post(
    "/invoices/analyze-sample/{sample_filename}",
    response_model=InvoiceDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def analyze_sample_invoice(
    sample_filename: str,
    db: Session = Depends(get_db),
    rag: ChromaRAGStore = Depends(get_rag_store),
    settings: Settings = Depends(get_app_settings),
) -> InvoiceDetailOut:
    """Run the invoice agent on one of the bundled sample PDF invoices."""
    sample_dir = Path(settings.sample_dir)
    ensure_sample_pdfs(sample_dir)
    safe_name = Path(sample_filename).name
    sample_path = sample_dir / safe_name
    if not sample_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sample invoice '{safe_name}' not found.",
        )

    record = save_and_process_invoice(
        db=db,
        rag=rag,
        settings=settings,
        filename=safe_name,
        pdf_bytes=sample_path.read_bytes(),
    )
    return to_invoice_detail(record)


@router.get("/invoices", response_model=list[InvoiceSummaryOut])
def list_invoices(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[InvoiceSummaryOut]:
    """List processed invoices ordered from newest to oldest."""
    stmt = select(InvoiceRecord).order_by(desc(InvoiceRecord.created_at))
    if status_filter:
        stmt = stmt.where(InvoiceRecord.status == status_filter)
    records = db.execute(stmt).scalars().all()
    return [to_invoice_summary(rec) for rec in records]


@router.get("/invoices/{invoice_id}", response_model=InvoiceDetailOut)
def get_invoice_detail(invoice_id: str, db: Session = Depends(get_db)) -> InvoiceDetailOut:
    """Fetch complete extraction, PO comparison, discrepancy report, and agent trace."""
    record = db.get(InvoiceRecord, invoice_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice '{invoice_id}' not found.",
        )
    return to_invoice_detail(record)


@router.get("/invoices/{invoice_id}/report")
def download_invoice_report(
    invoice_id: str,
    format: str = Query(default="markdown", pattern="^(markdown|json)$"),
    db: Session = Depends(get_db),
) -> object:
    """Download the discrepancy report as Markdown or structured JSON."""
    record = db.get(InvoiceRecord, invoice_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice '{invoice_id}' not found.",
        )
    if format == "json":
        return to_invoice_detail(record).discrepancy_report
    return PlainTextResponse(
        content=record.report_markdown,
        media_type="text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="{record.invoice_number or record.id}_report.md"'
        },
    )


@router.delete("/invoices/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invoice(invoice_id: str, db: Session = Depends(get_db)) -> None:
    """Delete a processed invoice record."""
    record = db.get(InvoiceRecord, invoice_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice '{invoice_id}' not found.",
        )
    file_path = Path(record.file_path)
    if file_path.exists():
        file_path.unlink(missing_ok=True)
    db.delete(record)
    db.commit()
