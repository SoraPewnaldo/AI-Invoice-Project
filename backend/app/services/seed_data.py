"""Seed purchase orders, accounting policies (RAG), and sample PDF invoices."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import POLineItem, PurchaseOrder
from app.schemas import SampleInfoOut
from app.services.rag_store import ChromaRAGStore

ACCOUNTING_POLICIES: list[dict[str, str]] = [
    {
        "id": "policy-po-tolerance",
        "title": "PO Amount Variance Tolerance",
        "category": "reconciliation",
        "rule": (
            "Invoice subtotal, tax amount, and grand total must match the linked Purchase Order "
            "within $0.50 rounding tolerance. Any variance exceeding $0.50 must be flagged as critical."
        ),
    },
    {
        "id": "policy-mandatory-fields",
        "title": "Mandatory Invoice Metadata",
        "category": "completeness",
        "rule": (
            "Every vendor invoice must contain vendor name, unique invoice number, issue date, "
            "tax amount, total amount, and Purchase Order reference number."
        ),
    },
    {
        "id": "policy-vendor-match",
        "title": "Approved Vendor & PO Ownership",
        "category": "compliance",
        "rule": (
            "The billing vendor name and currency on an invoice must match the referenced Purchase Order. "
            "Mismatched vendor identities require immediate payment hold."
        ),
    },
    {
        "id": "policy-duplicate-prevention",
        "title": "Duplicate Invoice Prevention",
        "category": "fraud_control",
        "rule": (
            "Invoices sharing an already-processed invoice number from the same vendor must be "
            "flagged as potential duplicate billing."
        ),
    },
]

SEED_PURCHASE_ORDERS: list[dict[str, Any]] = [
    {
        "po_number": "PO-2026-001",
        "vendor_name": "Acme Cloud Services Inc.",
        "vendor_tax_id": "US-94-3829104",
        "currency": "USD",
        "issue_date": "2026-11-01",
        "expected_delivery_date": "2026-12-01",
        "subtotal": 2400.00,
        "tax_amount": 192.00,
        "total_amount": 2592.00,
        "status": "open",
        "notes": "Annual enterprise cloud compute & vector database hosting.",
        "line_items": [
            {
                "sku": "CLD-GPU-01",
                "description": "Managed Inference Cluster (Monthly)",
                "quantity": 2.0,
                "unit_price": 900.00,
                "line_total": 1800.00,
            },
            {
                "sku": "CLD-STR-02",
                "description": "Encrypted Object Storage 10TB",
                "quantity": 3.0,
                "unit_price": 200.00,
                "line_total": 600.00,
            },
        ],
    },
    {
        "po_number": "PO-2026-002",
        "vendor_name": "Apex Office Supplies LLC",
        "vendor_tax_id": "US-36-7712940",
        "currency": "USD",
        "issue_date": "2026-11-10",
        "expected_delivery_date": "2026-11-25",
        "subtotal": 1820.00,
        "tax_amount": 145.60,
        "total_amount": 1965.60,
        "status": "open",
        "notes": "HQ workspace ergonomic seating and monitor stands.",
        "line_items": [
            {
                "sku": "OFC-CHR-10",
                "description": "Ergonomic Mesh Task Chair",
                "quantity": 10.0,
                "unit_price": 115.00,
                "line_total": 1150.00,
            },
            {
                "sku": "OFC-ARM-04",
                "description": "Dual Monitor Articulating Arm",
                "quantity": 10.0,
                "unit_price": 67.00,
                "line_total": 670.00,
            },
        ],
    },
    {
        "po_number": "PO-2026-003",
        "vendor_name": "Vertex Logistics Ltd.",
        "vendor_tax_id": "US-47-5501832",
        "currency": "USD",
        "issue_date": "2026-11-18",
        "expected_delivery_date": "2026-12-05",
        "subtotal": 3000.00,
        "tax_amount": 240.00,
        "total_amount": 3240.00,
        "status": "open",
        "notes": "Regional cold-chain freight & warehouse fulfillment.",
        "line_items": [
            {
                "sku": "LOG-FRT-88",
                "description": "Dedicated Regional Freight Pallet Delivery",
                "quantity": 6.0,
                "unit_price": 500.00,
                "line_total": 3000.00,
            }
        ],
    },
    {
        "po_number": "PO-2026-004",
        "vendor_name": "Nova Hardware Corp.",
        "vendor_tax_id": "US-82-1190445",
        "currency": "USD",
        "issue_date": "2026-11-22",
        "expected_delivery_date": "2026-12-10",
        "subtotal": 4500.00,
        "tax_amount": 360.00,
        "total_amount": 4860.00,
        "status": "open",
        "notes": "Engineering team workstations and dock stations.",
        "line_items": [
            {
                "sku": "HW-LT-16",
                "description": "Developer Workstation Laptop 16-inch",
                "quantity": 3.0,
                "unit_price": 1500.00,
                "line_total": 4500.00,
            }
        ],
    },
    {
        "po_number": "PO-2026-005",
        "vendor_name": "Horizon Consulting Group",
        "vendor_tax_id": "US-59-8834210",
        "currency": "USD",
        "issue_date": "2026-12-01",
        "expected_delivery_date": "2026-12-20",
        "subtotal": 6400.00,
        "tax_amount": 0.00,
        "total_amount": 6400.00,
        "status": "open",
        "notes": "SOC 2 readiness advisory sprint (tax-exempt professional services).",
        "line_items": [
            {
                "sku": "ADV-SOC-40",
                "description": "Security Compliance Advisory Hours",
                "quantity": 40.0,
                "unit_price": 160.00,
                "line_total": 6400.00,
            }
        ],
    },
]


@dataclass(frozen=True)
class SampleSpec:
    """Definition for generating a sample PDF invoice."""

    filename: str
    label: str
    scenario: str
    expected_outcome: str
    vendor_name: str
    vendor_tax_id: str | None
    invoice_number: str | None
    invoice_date: str | None
    due_date: str | None
    po_number: str | None
    currency: str
    rows: list[list[str]]
    subtotal: str | None
    tax_amount: str | None
    total_amount: str | None
    notes: str


SAMPLE_SPECS: list[SampleSpec] = [
    SampleSpec(
        filename="INV-2026-1001_matched.pdf",
        label="INV-2026-1001 — Clean PO Match",
        scenario="Matches PO-2026-001 across vendor, line items, tax, and total.",
        expected_outcome="Matched (0 discrepancies)",
        vendor_name="Acme Cloud Services Inc.",
        vendor_tax_id="US-94-3829104",
        invoice_number="INV-2026-1001",
        invoice_date="2026-12-02",
        due_date="2027-01-01",
        po_number="PO-2026-001",
        currency="USD",
        rows=[
            ["SKU", "Description", "Qty", "Unit Price", "Line Total"],
            ["CLD-GPU-01", "Managed Inference Cluster (Monthly)", "2", "$900.00", "$1,800.00"],
            ["CLD-STR-02", "Encrypted Object Storage 10TB", "3", "$200.00", "$600.00"],
        ],
        subtotal="$2,400.00",
        tax_amount="$192.00",
        total_amount="$2,592.00",
        notes="Net 30 payment terms. Thank you for your business.",
    ),
    SampleSpec(
        filename="INV-2026-1002_amount_mismatch.pdf",
        label="INV-2026-1002 — Price & Tax Overbilling",
        scenario="References PO-2026-002 but inflates chair unit price ($145 vs $115) and tax.",
        expected_outcome="Flagged (Price, Subtotal, Tax & Total Mismatch)",
        vendor_name="Apex Office Supplies LLC",
        vendor_tax_id="US-36-7712940",
        invoice_number="INV-2026-1002",
        invoice_date="2026-12-05",
        due_date="2027-01-04",
        po_number="PO-2026-002",
        currency="USD",
        rows=[
            ["SKU", "Description", "Qty", "Unit Price", "Line Total"],
            ["OFC-CHR-10", "Ergonomic Mesh Task Chair", "10", "$145.00", "$1,450.00"],
            ["OFC-ARM-04", "Dual Monitor Articulating Arm", "10", "$67.00", "$670.00"],
        ],
        subtotal="$2,120.00",
        tax_amount="$169.60",
        total_amount="$2,289.60",
        notes="Updated Q4 pricing schedule applied.",
    ),
    SampleSpec(
        filename="INV-2026-1003_missing_fields.pdf",
        label="INV-2026-1003 — Missing Invoice #, PO & Tax",
        scenario="Omits invoice number, PO number, and tax line; RAG still identifies PO-2026-003.",
        expected_outcome="Flagged (Missing Mandatory Fields + Tax/Total Variance)",
        vendor_name="Vertex Logistics Ltd.",
        vendor_tax_id=None,
        invoice_number=None,
        invoice_date="2026-12-07",
        due_date=None,
        po_number=None,
        currency="USD",
        rows=[
            ["SKU", "Description", "Qty", "Unit Price", "Line Total"],
            ["LOG-FRT-88", "Dedicated Regional Freight Pallet Delivery", "6", "$500.00", "$3,000.00"],
        ],
        subtotal="$3,000.00",
        tax_amount=None,
        total_amount="$3,000.00",
        notes="Freight delivery completed. Please remit promptly.",
    ),
    SampleSpec(
        filename="INV-2026-1004_vendor_mismatch.pdf",
        label="INV-2026-1004 — Vendor & Amount Mismatch",
        scenario="Bills against PO-2026-004 under an unapproved vendor name and higher total.",
        expected_outcome="Flagged (Vendor Mismatch & Amount Mismatch)",
        vendor_name="Shadow IT Distributors LLC",
        vendor_tax_id="US-11-9988776",
        invoice_number="INV-2026-1004",
        invoice_date="2026-12-12",
        due_date="2027-01-11",
        po_number="PO-2026-004",
        currency="USD",
        rows=[
            ["SKU", "Description", "Qty", "Unit Price", "Line Total"],
            ["HW-LT-16", "Developer Workstation Laptop 16-inch", "4", "$1,500.00", "$6,000.00"],
        ],
        subtotal="$6,000.00",
        tax_amount="$480.00",
        total_amount="$6,480.00",
        notes="Includes 1 extra workstation unit billed at list price.",
    ),
]


def get_sample_specs() -> list[SampleInfoOut]:
    """Return metadata for all bundled sample PDF invoices."""
    return [
        SampleInfoOut(
            filename=spec.filename,
            label=spec.label,
            scenario=spec.scenario,
            expected_outcome=spec.expected_outcome,
        )
        for spec in SAMPLE_SPECS
    ]


def _render_invoice_pdf(spec: SampleSpec, target_path: Path) -> None:
    """Render a realistic invoice PDF document using ReportLab."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(target_path),
        pagesize=LETTER,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    story: list[Any] = []

    story.append(Paragraph(f"<b>INVOICE</b> — {spec.vendor_name}", styles["Title"]))
    story.append(Spacer(1, 0.15 * inch))

    meta_lines = [
        f"Vendor: {spec.vendor_name}",
        f"Tax ID: {spec.vendor_tax_id or 'TBD'}",
        f"Invoice Number: {spec.invoice_number or 'Missing'}",
        f"Invoice Date: {spec.invoice_date or 'Missing'}",
        f"Due Date: {spec.due_date or 'TBD'}",
        f"PO Number: {spec.po_number or 'Missing'}",
        f"Currency: {spec.currency}",
    ]
    for line in meta_lines:
        story.append(Paragraph(line, styles["Normal"]))
    story.append(Spacer(1, 0.2 * inch))

    table = Table(spec.rows, colWidths=[1.05 * inch, 2.75 * inch, 0.65 * inch, 1.15 * inch, 1.15 * inch])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 0.2 * inch))

    totals_lines = [
        f"Subtotal: {spec.subtotal or 'Missing'}",
        f"Tax Amount: {spec.tax_amount or 'Missing'}",
        f"<b>Grand Total: {spec.total_amount or 'Missing'}</b>",
    ]
    for line in totals_lines:
        story.append(Paragraph(line, styles["Normal"]))

    story.append(Spacer(1, 0.2 * inch))
    story.append(Paragraph(f"Notes: {spec.notes}", styles["Italic"]))
    doc.build(story)


def ensure_sample_pdfs(sample_dir: Path) -> list[Path]:
    """Generate sample invoice PDFs if they do not exist yet."""
    generated: list[Path] = []
    for spec in SAMPLE_SPECS:
        target = sample_dir / spec.filename
        if not target.exists():
            _render_invoice_pdf(spec, target)
        generated.append(target)
    return generated


def seed_database_and_rag(db: Session, rag: ChromaRAGStore, sample_dir: Path) -> None:
    """Seed initial Purchase Orders, ChromaDB RAG vectors, and sample PDFs."""
    rag.seed_policies(ACCOUNTING_POLICIES)

    existing_pos = {
        po.po_number: po for po in db.execute(select(PurchaseOrder)).scalars().all()
    }
    for po_data in SEED_PURCHASE_ORDERS:
        po = existing_pos.get(po_data["po_number"])
        if po is None:
            po = PurchaseOrder(
                po_number=po_data["po_number"],
                vendor_name=po_data["vendor_name"],
                vendor_tax_id=po_data["vendor_tax_id"],
                currency=po_data["currency"],
                issue_date=po_data["issue_date"],
                expected_delivery_date=po_data["expected_delivery_date"],
                subtotal=po_data["subtotal"],
                tax_amount=po_data["tax_amount"],
                total_amount=po_data["total_amount"],
                status=po_data["status"],
                notes=po_data["notes"],
                line_items=[
                    POLineItem(
                        sku=item["sku"],
                        description=item["description"],
                        quantity=item["quantity"],
                        unit_price=item["unit_price"],
                        line_total=item["line_total"],
                    )
                    for item in po_data["line_items"]
                ],
            )
            db.add(po)
            db.flush()
        rag.upsert_purchase_order(po)

    db.commit()
    ensure_sample_pdfs(sample_dir)
