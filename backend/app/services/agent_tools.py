"""LangChain tool definitions for PO lookup, ChromaDB RAG search, and duplicate checks."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import BaseTool, tool
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import InvoiceRecord, PurchaseOrder
from app.services.rag_store import ChromaRAGStore


def serialize_po(po: PurchaseOrder) -> dict[str, Any]:
    """Convert a PurchaseOrder ORM object to a clean serializable dictionary."""
    return {
        "id": po.id,
        "po_number": po.po_number,
        "vendor_name": po.vendor_name,
        "vendor_tax_id": po.vendor_tax_id,
        "currency": po.currency,
        "issue_date": po.issue_date,
        "expected_delivery_date": po.expected_delivery_date,
        "subtotal": po.subtotal,
        "tax_amount": po.tax_amount,
        "total_amount": po.total_amount,
        "status": po.status,
        "notes": po.notes,
        "line_items": [
            {
                "id": item.id,
                "sku": item.sku,
                "description": item.description,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
            }
            for item in po.line_items
        ],
    }


def build_invoice_tools(db: Session, rag: ChromaRAGStore) -> dict[str, BaseTool]:
    """Create database- and ChromaDB-bound LangChain tools for the invoice agent."""

    @tool
    def lookup_purchase_order(po_number: str) -> str:
        """Look up an exact Purchase Order record in the SQL database by PO number."""
        cleaned = po_number.strip()
        if not cleaned:
            return json.dumps({"found": False, "reason": "Empty PO number"})

        stmt = select(PurchaseOrder).where(
            func.lower(PurchaseOrder.po_number) == cleaned.lower()
        )
        po = db.execute(stmt).scalar_one_or_none()
        if po is None:
            return json.dumps({"found": False, "po_number": cleaned})
        return json.dumps({"found": True, "purchase_order": serialize_po(po)})

    @tool
    def search_similar_pos_rag(query: str) -> str:
        """Search ChromaDB vector store for purchase orders matching vendor or line items."""
        hits = rag.search(ChromaRAGStore.PO_COLLECTION, query=query, top_k=3)
        return json.dumps(
            {
                "hits": [
                    {
                        "id": h.id,
                        "document": h.document,
                        "metadata": h.metadata,
                        "distance": h.distance,
                    }
                    for h in hits
                ]
            }
        )

    @tool
    def fetch_accounting_policies_rag(topic: str) -> str:
        """Retrieve relevant AP reconciliation and discrepancy rules from ChromaDB."""
        hits = rag.search(ChromaRAGStore.POLICY_COLLECTION, query=topic, top_k=4)
        return json.dumps(
            {
                "policies": [
                    {"id": h.id, "document": h.document, "metadata": h.metadata}
                    for h in hits
                ]
            }
        )

    @tool
    def check_duplicate_invoice(invoice_number: str, vendor_name: str = "") -> str:
        """Check whether an invoice number has already been processed in the database."""
        cleaned_inv = invoice_number.strip()
        if not cleaned_inv:
            return json.dumps({"duplicate": False, "reason": "No invoice number provided"})

        stmt = select(InvoiceRecord).where(
            func.lower(InvoiceRecord.invoice_number) == cleaned_inv.lower()
        )
        matches = list(db.execute(stmt).scalars().all())
        if vendor_name.strip():
            vendor_lower = vendor_name.strip().lower()
            vendor_matches = [
                m
                for m in matches
                if m.vendor_name and vendor_lower in m.vendor_name.lower()
            ]
            if vendor_matches:
                matches = vendor_matches

        if not matches:
            return json.dumps({"duplicate": False})

        existing = matches[0]
        return json.dumps(
            {
                "duplicate": True,
                "existing_invoice_id": existing.id,
                "existing_status": existing.status,
                "existing_vendor": existing.vendor_name,
            }
        )

    return {
        "lookup_purchase_order": lookup_purchase_order,
        "search_similar_pos_rag": search_similar_pos_rag,
        "fetch_accounting_policies_rag": fetch_accounting_policies_rag,
        "check_duplicate_invoice": check_duplicate_invoice,
    }
