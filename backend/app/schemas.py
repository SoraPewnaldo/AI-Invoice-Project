"""Pydantic v2 schemas for API requests, agent state outputs, and integration contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ExtractedLineItem(BaseModel):
    """Line item extracted from a PDF invoice."""

    sku: str | None = None
    description: str
    quantity: float | None = None
    unit_price: float | None = None
    line_total: float | None = None


class ExtractedInvoiceData(BaseModel):
    """Structured invoice data interpreted by the LLM / extractor."""

    vendor_name: str | None = None
    vendor_tax_id: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    po_number: str | None = None
    currency: str = "USD"
    subtotal: float | None = None
    tax_amount: float | None = None
    total_amount: float | None = None
    line_items: list[ExtractedLineItem] = Field(default_factory=list)
    interpretation_notes: str = ""
    confidence_score: float = Field(default=0.85, ge=0.0, le=1.0)


class DiscrepancyFinding(BaseModel):
    """Individual discrepancy detected between invoice and PO/validation rules."""

    code: str
    severity: Literal["critical", "warning", "info"]
    field: str
    expected_value: str | None = None
    actual_value: str | None = None
    explanation: str


class DiscrepancyReport(BaseModel):
    """Full reconciliation and discrepancy explanation report."""

    overall_status: Literal["matched", "flagged", "needs_review"]
    summary: str
    matched_po_number: str | None = None
    po_match_method: str = "none"
    discrepancy_count: int = 0
    critical_count: int = 0
    warning_count: int = 0
    total_variance: float | None = None
    findings: list[DiscrepancyFinding] = Field(default_factory=list)
    recommended_action: str = ""
    rag_policies_applied: list[str] = Field(default_factory=list)


class AgentTraceStep(BaseModel):
    """Observable execution step from the LangGraph agent workflow."""

    step: str
    status: Literal["completed", "skipped", "warning"] = "completed"
    detail: str
    tool_calls: list[str] = Field(default_factory=list)


class POLineItemIn(BaseModel):
    """Input schema for creating a purchase order line item."""

    sku: str | None = None
    description: str = Field(min_length=1, max_length=300)
    quantity: float = Field(gt=0)
    unit_price: float = Field(ge=0)
    line_total: float | None = None


class POLineItemOut(BaseModel):
    """Output schema for a purchase order line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str | None = None
    description: str
    quantity: float
    unit_price: float
    line_total: float


class PurchaseOrderCreate(BaseModel):
    """Input schema for creating a new purchase order."""

    po_number: str = Field(min_length=2, max_length=64)
    vendor_name: str = Field(min_length=2, max_length=200)
    vendor_tax_id: str | None = None
    currency: str = Field(default="USD", max_length=10)
    issue_date: str = Field(min_length=4, max_length=32)
    expected_delivery_date: str | None = None
    tax_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    tax_amount: float | None = Field(default=None, ge=0.0)
    status: str = "open"
    notes: str | None = None
    line_items: list[POLineItemIn] = Field(min_length=1)


class PurchaseOrderOut(BaseModel):
    """Output schema for a purchase order with line items."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    po_number: str
    vendor_name: str
    vendor_tax_id: str | None = None
    currency: str
    issue_date: str
    expected_delivery_date: str | None = None
    subtotal: float
    tax_amount: float
    total_amount: float
    status: str
    notes: str | None = None
    created_at: datetime
    line_items: list[POLineItemOut] = Field(default_factory=list)


class InvoiceSummaryOut(BaseModel):
    """Lightweight invoice summary for dashboard tables and lists."""

    id: str
    filename: str
    status: str
    vendor_name: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    po_number_ref: str | None = None
    currency: str
    total_amount: float | None = None
    confidence_score: float
    llm_provider_used: str
    discrepancy_count: int
    matched_po_number: str | None = None
    created_at: datetime


class InvoiceDetailOut(BaseModel):
    """Full invoice analysis including extracted data, PO match, report, and trace."""

    id: str
    filename: str
    status: str
    vendor_name: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    po_number_ref: str | None = None
    currency: str
    subtotal: float | None = None
    tax_amount: float | None = None
    total_amount: float | None = None
    confidence_score: float
    llm_provider_used: str
    external_reference_id: str | None = None
    raw_text: str
    extracted_data: ExtractedInvoiceData
    matched_po: PurchaseOrderOut | None = None
    discrepancy_report: DiscrepancyReport
    report_markdown: str
    processing_trace: list[AgentTraceStep] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class SampleInfoOut(BaseModel):
    """Metadata for a bundled sample PDF invoice."""

    filename: str
    label: str
    scenario: str
    expected_outcome: str


class IntegrationVerifyRequest(BaseModel):
    """JSON payload for external systems submitting base64-encoded PDF invoices."""

    filename: str = Field(min_length=1, max_length=255)
    pdf_base64: str = Field(min_length=10)
    external_reference_id: str | None = Field(default=None, max_length=128)


class IntegrationVerifyResponse(BaseModel):
    """Clean machine-readable response returned to external API consumers."""

    invoice_id: str
    external_reference_id: str | None = None
    status: Literal["matched", "flagged", "needs_review"]
    approved_for_payment: bool
    extracted_data: ExtractedInvoiceData
    matched_po_number: str | None = None
    discrepancy_report: DiscrepancyReport
    report_markdown: str
    llm_provider_used: str


class RAGSearchRequest(BaseModel):
    """Query payload for searching ChromaDB purchase orders or policies."""

    query: str = Field(min_length=1, max_length=500)
    collection: Literal["purchase_orders", "vendor_policies", "processed_invoices"] = (
        "purchase_orders"
    )
    top_k: int = Field(default=3, ge=1, le=10)


class RAGSearchHit(BaseModel):
    """Single document match from ChromaDB."""

    id: str
    document: str
    metadata: dict[str, str | int | float | bool]
    distance: float | None = None


class RAGSearchResponse(BaseModel):
    """Search response from ChromaDB vector store."""

    collection: str
    query: str
    hits: list[RAGSearchHit]


class HealthResponse(BaseModel):
    """Service health and active AI/database configuration."""

    status: str
    app_name: str
    version: str
    database_dialect: str
    active_llm_provider: str
    configured_llm_mode: str
    chroma_collections: dict[str, int]
    purchase_order_count: int
    invoice_count: int
