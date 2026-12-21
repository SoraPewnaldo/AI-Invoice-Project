"""LangGraph multi-step invoice extraction, RAG reconciliation, and reporting agent."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import PurchaseOrder
from app.schemas import (
    AgentTraceStep,
    DiscrepancyFinding,
    DiscrepancyReport,
    ExtractedInvoiceData,
    ExtractedLineItem,
)
from app.services.agent_tools import build_invoice_tools, serialize_po
from app.services.llm_client import InvoiceLLMClient
from app.services.pdf_extractor import extract_pdf_text
from app.services.rag_store import ChromaRAGStore


class InvoiceAgentState(TypedDict):
    """Mutable state carried across LangGraph nodes."""

    file_path: str
    raw_text: str
    extraction_warnings: list[str]
    extracted: ExtractedInvoiceData | None
    llm_provider_used: str
    matched_po_id: int | None
    matched_po_number: str | None
    po_match_method: str
    po_summary: str | None
    po_snapshot: dict[str, Any] | None
    rag_policies: list[str]
    duplicate_found: bool
    duplicate_invoice_id: str | None
    findings: list[DiscrepancyFinding]
    report: DiscrepancyReport | None
    report_markdown: str
    trace: list[AgentTraceStep]


def _normalize_name(value: str | None) -> str:
    """Normalize vendor/item strings for tolerant comparison."""
    if not value:
        return ""
    return re.sub(r"[^a-z0-9 ]", "", value.lower()).strip()


def _vendors_match(invoice_vendor: str | None, po_vendor: str | None) -> bool:
    """Check whether invoice vendor and PO vendor refer to the same entity."""
    inv_norm = _normalize_name(invoice_vendor)
    po_norm = _normalize_name(po_vendor)
    if not inv_norm or not po_norm:
        return False
    if inv_norm == po_norm or inv_norm in po_norm or po_norm in inv_norm:
        return True
    inv_tokens = {tok for tok in inv_norm.split() if tok not in {"inc", "llc", "ltd", "corp", "co"}}
    po_tokens = {tok for tok in po_norm.split() if tok not in {"inc", "llc", "ltd", "corp", "co"}}
    if not inv_tokens or not po_tokens:
        return False
    overlap = len(inv_tokens & po_tokens) / max(len(inv_tokens), len(po_tokens))
    return overlap >= 0.6


def _match_po_line_item(
    inv_item: ExtractedLineItem, po_items: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Match an extracted invoice line item to a PO line item by SKU or description tokens."""
    if inv_item.sku:
        for po_item in po_items:
            po_sku = str(po_item.get("sku") or "").strip().lower()
            if po_sku and po_sku == inv_item.sku.strip().lower():
                return po_item

    inv_tokens = set(_normalize_name(inv_item.description).split())
    best_item: dict[str, Any] | None = None
    best_score = 0.0
    for po_item in po_items:
        po_tokens = set(_normalize_name(str(po_item.get("description", ""))).split())
        if not inv_tokens or not po_tokens:
            continue
        score = len(inv_tokens & po_tokens) / max(len(inv_tokens), len(po_tokens))
        if score > best_score:
            best_score = score
            best_item = po_item
    return best_item if best_score >= 0.5 else None


class InvoiceIntelligenceAgent:
    """Orchestrates PDF extraction, LLM interpretation, RAG tool calls, validation, and reporting."""

    def __init__(self, db: Session, rag: ChromaRAGStore, llm_client: InvoiceLLMClient) -> None:
        self.db = db
        self.rag = rag
        self.llm_client = llm_client
        self.tools = build_invoice_tools(db=db, rag=rag)
        self.graph = self._compile_graph()

    def _compile_graph(self) -> Any:
        workflow = StateGraph(InvoiceAgentState)
        workflow.add_node("extract_pdf", self._extract_pdf_node)
        workflow.add_node("interpret_invoice", self._interpret_invoice_node)
        workflow.add_node("retrieve_po_and_rag", self._retrieve_po_and_rag_node)
        workflow.add_node("validate_and_flag", self._validate_and_flag_node)
        workflow.add_node("generate_report", self._generate_report_node)

        workflow.add_edge(START, "extract_pdf")
        workflow.add_edge("extract_pdf", "interpret_invoice")
        workflow.add_edge("interpret_invoice", "retrieve_po_and_rag")
        workflow.add_edge("retrieve_po_and_rag", "validate_and_flag")
        workflow.add_edge("validate_and_flag", "generate_report")
        workflow.add_edge("generate_report", END)

        return workflow.compile()

    def _extract_pdf_node(self, state: InvoiceAgentState) -> dict[str, Any]:
        result = extract_pdf_text(Path(state["file_path"]))
        trace = list(state.get("trace", []))
        trace.append(
            AgentTraceStep(
                step="extract_pdf",
                status="warning" if result.warnings else "completed",
                detail=(
                    f"Extracted {len(result.text)} characters from {result.page_count} page(s) "
                    f"via {result.extraction_method}."
                ),
            )
        )
        return {
            "raw_text": result.text,
            "extraction_warnings": result.warnings,
            "trace": trace,
        }

    def _interpret_invoice_node(self, state: InvoiceAgentState) -> dict[str, Any]:
        extracted, provider = self.llm_client.interpret_invoice(state["raw_text"])
        trace = list(state.get("trace", []))
        trace.append(
            AgentTraceStep(
                step="interpret_invoice",
                status="completed",
                detail=(
                    f"Interpreted invoice via '{provider}' "
                    f"(vendor={extracted.vendor_name or 'N/A'}, "
                    f"invoice#={extracted.invoice_number or 'N/A'}, "
                    f"po#={extracted.po_number or 'N/A'}, "
                    f"confidence={extracted.confidence_score:.2f})."
                ),
            )
        )
        return {
            "extracted": extracted,
            "llm_provider_used": provider,
            "trace": trace,
        }

    def _retrieve_po_and_rag_node(self, state: InvoiceAgentState) -> dict[str, Any]:
        extracted = state["extracted"] or ExtractedInvoiceData()
        trace = list(state.get("trace", []))
        tool_calls: list[str] = []

        matched_po_id: int | None = None
        matched_po_number: str | None = None
        po_match_method = "none"
        po_snapshot: dict[str, Any] | None = None
        po_summary: str | None = None

        # 1. Exact PO lookup tool if PO number was extracted
        if extracted.po_number:
            tool_calls.append(f"lookup_purchase_order(po_number={extracted.po_number!r})")
            raw_po = self.tools["lookup_purchase_order"].invoke({"po_number": extracted.po_number})
            parsed_po = json.loads(raw_po)
            if parsed_po.get("found"):
                po_snapshot = parsed_po["purchase_order"]
                matched_po_id = int(po_snapshot["id"])
                matched_po_number = str(po_snapshot["po_number"])
                po_match_method = "exact_po_number"

        # 2. RAG fallback if PO number missing or not found in SQL
        if po_snapshot is None:
            rag_query_parts = [
                extracted.vendor_name or "",
                extracted.po_number or "",
                " ".join(item.description for item in extracted.line_items),
            ]
            rag_query = " ".join(p for p in rag_query_parts if p).strip() or "purchase order"
            tool_calls.append(f"search_similar_pos_rag(query={rag_query[:60]!r})")
            raw_rag = self.tools["search_similar_pos_rag"].invoke({"query": rag_query})
            rag_hits = json.loads(raw_rag).get("hits", [])
            for hit in rag_hits:
                meta = hit.get("metadata", {})
                candidate_po_num = str(meta.get("po_number", ""))
                candidate_vendor = str(meta.get("vendor_name", ""))
                if candidate_po_num and (
                    _vendors_match(extracted.vendor_name, candidate_vendor)
                    or (hit.get("distance") is not None and float(hit["distance"]) < 0.45)
                ):
                    stmt = select(PurchaseOrder).where(
                        func.lower(PurchaseOrder.po_number) == candidate_po_num.lower()
                    )
                    po_obj = self.db.execute(stmt).scalar_one_or_none()
                    if po_obj is not None:
                        po_snapshot = serialize_po(po_obj)
                        matched_po_id = po_obj.id
                        matched_po_number = po_obj.po_number
                        po_match_method = "rag_semantic_match"
                        break

        if po_snapshot is not None:
            po_summary = (
                f"PO {po_snapshot['po_number']} | Vendor: {po_snapshot['vendor_name']} | "
                f"Currency: {po_snapshot['currency']} | Subtotal: {po_snapshot['subtotal']:.2f} | "
                f"Tax: {po_snapshot['tax_amount']:.2f} | Total: {po_snapshot['total_amount']:.2f} "
                f"(Match method: {po_match_method})"
            )

        # 3. Fetch AP validation policies via RAG
        policy_topic = (
            f"invoice discrepancy tax variance missing fields vendor mismatch {extracted.vendor_name or ''}"
        ).strip()
        tool_calls.append("fetch_accounting_policies_rag(...)")
        raw_policies = self.tools["fetch_accounting_policies_rag"].invoke({"topic": policy_topic})
        rag_policies = [p["document"] for p in json.loads(raw_policies).get("policies", [])]

        # 4. Duplicate invoice check tool
        duplicate_found = False
        duplicate_invoice_id: str | None = None
        if extracted.invoice_number:
            tool_calls.append(
                f"check_duplicate_invoice(invoice_number={extracted.invoice_number!r})"
            )
            raw_dup = self.tools["check_duplicate_invoice"].invoke(
                {
                    "invoice_number": extracted.invoice_number,
                    "vendor_name": extracted.vendor_name or "",
                }
            )
            dup_data = json.loads(raw_dup)
            duplicate_found = bool(dup_data.get("duplicate", False))
            duplicate_invoice_id = dup_data.get("existing_invoice_id")

        trace.append(
            AgentTraceStep(
                step="retrieve_po_and_rag",
                status="completed" if po_snapshot else "warning",
                detail=(
                    f"PO match: {matched_po_number or 'None'} ({po_match_method}); "
                    f"retrieved {len(rag_policies)} RAG policy rule(s); "
                    f"duplicate={'Yes' if duplicate_found else 'No'}."
                ),
                tool_calls=tool_calls,
            )
        )
        return {
            "matched_po_id": matched_po_id,
            "matched_po_number": matched_po_number,
            "po_match_method": po_match_method,
            "po_summary": po_summary,
            "po_snapshot": po_snapshot,
            "rag_policies": rag_policies,
            "duplicate_found": duplicate_found,
            "duplicate_invoice_id": duplicate_invoice_id,
            "trace": trace,
        }

    def _validate_and_flag_node(self, state: InvoiceAgentState) -> dict[str, Any]:
        extracted = state["extracted"] or ExtractedInvoiceData()
        po = state["po_snapshot"]
        findings: list[DiscrepancyFinding] = []
        trace = list(state.get("trace", []))

        for warn in state.get("extraction_warnings", []):
            findings.append(
                DiscrepancyFinding(
                    code="PDF_EXTRACTION_WARNING",
                    severity="warning",
                    field="document",
                    expected_value="Embedded PDF text",
                    actual_value="Warning",
                    explanation=warn,
                )
            )

        # 1. Missing required invoice fields
        required_checks: list[tuple[str, Any, Literal["critical", "warning", "info"], str]] = [
            ("vendor_name", extracted.vendor_name, "critical", "Vendor name is missing from the invoice."),
            ("invoice_number", extracted.invoice_number, "critical", "Invoice number is missing from the invoice."),
            ("invoice_date", extracted.invoice_date, "warning", "Invoice issue date is missing."),
            ("tax_amount", extracted.tax_amount, "warning", "Tax amount is missing or not itemized on the invoice."),
            ("total_amount", extracted.total_amount, "critical", "Invoice total amount is missing."),
            ("po_number", extracted.po_number, "warning", "Purchase Order reference number is missing from the invoice."),
        ]
        for field_name, val, severity, msg in required_checks:
            if val is None or (isinstance(val, str) and not val.strip()):
                findings.append(
                    DiscrepancyFinding(
                        code="MISSING_REQUIRED_FIELD",
                        severity=severity,
                        field=field_name,
                        expected_value="Present",
                        actual_value="Missing",
                        explanation=msg,
                    )
                )

        # 2. Duplicate invoice check
        if state.get("duplicate_found"):
            findings.append(
                DiscrepancyFinding(
                    code="DUPLICATE_INVOICE",
                    severity="critical",
                    field="invoice_number",
                    expected_value="Unique invoice number",
                    actual_value=extracted.invoice_number,
                    explanation=(
                        f"Invoice number '{extracted.invoice_number}' was already processed "
                        f"(existing ID: {state.get('duplicate_invoice_id')}). Potential duplicate billing."
                    ),
                )
            )

        # 3. Internal invoice arithmetic check
        if (
            extracted.subtotal is not None
            and extracted.tax_amount is not None
            and extracted.total_amount is not None
        ):
            expected_total = round(extracted.subtotal + extracted.tax_amount, 2)
            if abs(expected_total - extracted.total_amount) > 0.05:
                findings.append(
                    DiscrepancyFinding(
                        code="INVOICE_MATH_MISMATCH",
                        severity="critical",
                        field="total_amount",
                        expected_value=f"{expected_total:.2f}",
                        actual_value=f"{extracted.total_amount:.2f}",
                        explanation=(
                            f"Invoice subtotal ({extracted.subtotal:.2f}) + tax ({extracted.tax_amount:.2f}) "
                            f"= {expected_total:.2f}, which does not match stated total ({extracted.total_amount:.2f})."
                        ),
                    )
                )

        # 4. Purchase Order reconciliation checks
        if po is None:
            findings.append(
                DiscrepancyFinding(
                    code="PO_NOT_FOUND",
                    severity="critical",
                    field="po_number",
                    expected_value="Valid Purchase Order record",
                    actual_value=extracted.po_number or "Missing",
                    explanation=(
                        "Could not match this invoice to any Purchase Order in the system "
                        "by exact PO number or semantic RAG similarity."
                    ),
                )
            )
        else:
            if state["po_match_method"] == "rag_semantic_match" and extracted.po_number:
                findings.append(
                    DiscrepancyFinding(
                        code="PO_NUMBER_MISMATCH",
                        severity="critical",
                        field="po_number",
                        expected_value=str(po["po_number"]),
                        actual_value=extracted.po_number,
                        explanation=(
                            f"Referenced PO '{extracted.po_number}' does not exist; semantic RAG matched "
                            f"candidate PO '{po['po_number']}' for vendor {po['vendor_name']}."
                        ),
                    )
                )

            if extracted.vendor_name and not _vendors_match(extracted.vendor_name, str(po["vendor_name"])):
                findings.append(
                    DiscrepancyFinding(
                        code="VENDOR_MISMATCH",
                        severity="critical",
                        field="vendor_name",
                        expected_value=str(po["vendor_name"]),
                        actual_value=extracted.vendor_name,
                        explanation=(
                            f"Invoice vendor '{extracted.vendor_name}' does not match Purchase Order "
                            f"vendor '{po['vendor_name']}'."
                        ),
                    )
                )

            if extracted.currency and extracted.currency.upper() != str(po["currency"]).upper():
                findings.append(
                    DiscrepancyFinding(
                        code="CURRENCY_MISMATCH",
                        severity="critical",
                        field="currency",
                        expected_value=str(po["currency"]),
                        actual_value=extracted.currency,
                        explanation=(
                            f"Invoice currency ({extracted.currency}) differs from PO currency ({po['currency']})."
                        ),
                    )
                )

            if extracted.subtotal is not None:
                po_sub = float(po["subtotal"])
                diff = round(extracted.subtotal - po_sub, 2)
                if abs(diff) > 0.50:
                    findings.append(
                        DiscrepancyFinding(
                            code="SUBTOTAL_MISMATCH",
                            severity="critical",
                            field="subtotal",
                            expected_value=f"{po_sub:.2f}",
                            actual_value=f"{extracted.subtotal:.2f}",
                            explanation=(
                                f"Invoice subtotal ({extracted.subtotal:.2f}) differs from PO subtotal "
                                f"({po_sub:.2f}) by {diff:+.2f}."
                            ),
                        )
                    )

            if extracted.tax_amount is not None:
                po_tax = float(po["tax_amount"])
                diff = round(extracted.tax_amount - po_tax, 2)
                if abs(diff) > 0.50:
                    findings.append(
                        DiscrepancyFinding(
                            code="TAX_AMOUNT_MISMATCH",
                            severity="critical",
                            field="tax_amount",
                            expected_value=f"{po_tax:.2f}",
                            actual_value=f"{extracted.tax_amount:.2f}",
                            explanation=(
                                f"Invoice tax ({extracted.tax_amount:.2f}) differs from PO expected tax "
                                f"({po_tax:.2f}) by {diff:+.2f}."
                            ),
                        )
                    )

            if extracted.total_amount is not None:
                po_tot = float(po["total_amount"])
                diff = round(extracted.total_amount - po_tot, 2)
                if abs(diff) > 0.50:
                    findings.append(
                        DiscrepancyFinding(
                            code="TOTAL_AMOUNT_MISMATCH",
                            severity="critical",
                            field="total_amount",
                            expected_value=f"{po_tot:.2f}",
                            actual_value=f"{extracted.total_amount:.2f}",
                            explanation=(
                                f"Invoice total ({extracted.total_amount:.2f}) differs from PO total "
                                f"({po_tot:.2f}) by {diff:+.2f}."
                            ),
                        )
                    )

            # Line item verification
            po_items: list[dict[str, Any]] = list(po.get("line_items", []))
            for inv_item in extracted.line_items:
                matched_item = _match_po_line_item(inv_item, po_items)
                if matched_item is None:
                    findings.append(
                        DiscrepancyFinding(
                            code="UNEXPECTED_LINE_ITEM",
                            severity="warning",
                            field="line_items",
                            expected_value="Item present on PO",
                            actual_value=inv_item.description,
                            explanation=f"Line item '{inv_item.description}' was not found on PO {po['po_number']}.",
                        )
                    )
                    continue

                if inv_item.quantity is not None and abs(inv_item.quantity - float(matched_item["quantity"])) > 0.01:
                    findings.append(
                        DiscrepancyFinding(
                            code="LINE_ITEM_QTY_MISMATCH",
                            severity="critical",
                            field=f"line_item:{matched_item.get('sku') or matched_item['description']}",
                            expected_value=str(matched_item["quantity"]),
                            actual_value=str(inv_item.quantity),
                            explanation=(
                                f"Quantity billed for '{inv_item.description}' ({inv_item.quantity}) "
                                f"differs from PO quantity ({matched_item['quantity']})."
                            ),
                        )
                    )

                if inv_item.unit_price is not None and abs(inv_item.unit_price - float(matched_item["unit_price"])) > 0.05:
                    findings.append(
                        DiscrepancyFinding(
                            code="LINE_ITEM_PRICE_MISMATCH",
                            severity="critical",
                            field=f"line_item:{matched_item.get('sku') or matched_item['description']}",
                            expected_value=f"{float(matched_item['unit_price']):.2f}",
                            actual_value=f"{inv_item.unit_price:.2f}",
                            explanation=(
                                f"Unit price for '{inv_item.description}' ({inv_item.unit_price:.2f}) "
                                f"exceeds/differs from PO contracted price ({float(matched_item['unit_price']):.2f})."
                            ),
                        )
                    )

        trace.append(
            AgentTraceStep(
                step="validate_and_flag",
                status="completed" if not findings else "warning",
                detail=f"Completed reconciliation rules; flagged {len(findings)} finding(s).",
            )
        )
        return {"findings": findings, "trace": trace}

    def _generate_report_node(self, state: InvoiceAgentState) -> dict[str, Any]:
        extracted = state["extracted"] or ExtractedInvoiceData()
        findings = state["findings"]
        po = state["po_snapshot"]
        policies = state.get("rag_policies", [])

        critical_count = sum(1 for f in findings if f.severity == "critical")
        warning_count = sum(1 for f in findings if f.severity == "warning")
        overall_status: Literal["matched", "flagged", "needs_review"]
        if not findings:
            overall_status = "matched"
        elif critical_count > 0:
            overall_status = "flagged"
        else:
            overall_status = "needs_review"

        total_variance: float | None = None
        if po is not None and extracted.total_amount is not None:
            total_variance = round(extracted.total_amount - float(po["total_amount"]), 2)

        summary, action, report_md, report_provider = self.llm_client.synthesize_discrepancy_report(
            extracted=extracted,
            po_summary=state.get("po_summary"),
            findings=findings,
            policies=policies,
        )

        report = DiscrepancyReport(
            overall_status=overall_status,
            summary=summary,
            matched_po_number=state.get("matched_po_number"),
            po_match_method=state.get("po_match_method", "none"),
            discrepancy_count=len(findings),
            critical_count=critical_count,
            warning_count=warning_count,
            total_variance=total_variance,
            findings=findings,
            recommended_action=action,
            rag_policies_applied=policies,
        )

        trace = list(state.get("trace", []))
        trace.append(
            AgentTraceStep(
                step="generate_report",
                status="completed",
                detail=(
                    f"Generated discrepancy report via '{report_provider}' "
                    f"(status={overall_status}, findings={len(findings)})."
                ),
            )
        )
        return {
            "report": report,
            "report_markdown": report_md,
            "trace": trace,
        }

    def run(self, file_path: Path) -> InvoiceAgentState:
        """Execute the full LangGraph workflow for a PDF invoice file."""
        initial_state: InvoiceAgentState = {
            "file_path": str(file_path),
            "raw_text": "",
            "extraction_warnings": [],
            "extracted": None,
            "llm_provider_used": self.llm_client.active_provider,
            "matched_po_id": None,
            "matched_po_number": None,
            "po_match_method": "none",
            "po_summary": None,
            "po_snapshot": None,
            "rag_policies": [],
            "duplicate_found": False,
            "duplicate_invoice_id": None,
            "findings": [],
            "report": None,
            "report_markdown": "",
            "trace": [],
        }
        result: InvoiceAgentState = self.graph.invoke(initial_state)
        return result
