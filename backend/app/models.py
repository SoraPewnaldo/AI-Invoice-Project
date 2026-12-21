"""SQLAlchemy ORM models for Purchase Orders, Invoices, and Discrepancies."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _uuid_str() -> str:
    return str(uuid4())


class PurchaseOrder(Base):
    """Purchase order master record against which invoices are verified."""

    __tablename__ = "purchase_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    po_number: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    vendor_name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    vendor_tax_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    issue_date: Mapped[str] = mapped_column(String(32), nullable=False)
    expected_delivery_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    subtotal: Mapped[float] = mapped_column(Float, nullable=False)
    tax_amount: Mapped[float] = mapped_column(Float, nullable=False)
    total_amount: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    line_items: Mapped[list["POLineItem"]] = relationship(
        "POLineItem",
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    invoices: Mapped[list["InvoiceRecord"]] = relationship(
        "InvoiceRecord",
        back_populates="matched_po",
    )


class POLineItem(Base):
    """Individual line item belonging to a purchase order."""

    __tablename__ = "po_line_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    po_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False
    )
    sku: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    line_total: Mapped[float] = mapped_column(Float, nullable=False)

    purchase_order: Mapped["PurchaseOrder"] = relationship(
        "PurchaseOrder", back_populates="line_items"
    )


class InvoiceRecord(Base):
    """Processed PDF invoice, extracted payload, PO match, and discrepancy report."""

    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True, nullable=False)

    vendor_name: Mapped[str | None] = mapped_column(String(200), index=True, nullable=True)
    invoice_number: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    invoice_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    due_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    po_number_ref: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    subtotal: Mapped[float | None] = mapped_column(Float, nullable=True)
    tax_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_amount: Mapped[float | None] = mapped_column(Float, nullable=True)

    confidence_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    llm_provider_used: Mapped[str] = mapped_column(String(32), default="mock", nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    extracted_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    discrepancy_report_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    report_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    processing_trace_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    external_reference_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    matched_po_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("purchase_orders.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    matched_po: Mapped["PurchaseOrder | None"] = relationship(
        "PurchaseOrder", back_populates="invoices", lazy="selectin"
    )
    discrepancies: Mapped[list["DiscrepancyItem"]] = relationship(
        "DiscrepancyItem",
        back_populates="invoice",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class DiscrepancyItem(Base):
    """Structured discrepancy finding flagged during invoice-to-PO reconciliation."""

    __tablename__ = "discrepancy_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    field: Mapped[str] = mapped_column(String(64), nullable=False)
    expected_value: Mapped[str | None] = mapped_column(String(200), nullable=True)
    actual_value: Mapped[str | None] = mapped_column(String(200), nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)

    invoice: Mapped["InvoiceRecord"] = relationship(
        "InvoiceRecord", back_populates="discrepancies"
    )
