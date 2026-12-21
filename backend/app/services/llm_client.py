"""Configurable LLM client supporting Gemini, OpenAI, and deterministic offline fallback."""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.config import Settings
from app.schemas import DiscrepancyFinding, ExtractedInvoiceData, ExtractedLineItem


def _parse_money(value: str | None) -> float | None:
    """Convert a formatted money string like '$1,234.50' to float."""
    if not value:
        return None
    cleaned = re.sub(r"[^0-9.\-]", "", value)
    if not cleaned or cleaned in {".", "-", "-."}:
        return None
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def _extract_first(patterns: list[str], text: str) -> str | None:
    """Return the first non-empty regex capture group found in text."""
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
        if match:
            candidate = match.group(1).strip()
            if candidate and candidate.lower() not in {"n/a", "none", "tbd", "missing", "-"}:
                return candidate
    return None


def deterministic_parse_invoice(raw_text: str) -> ExtractedInvoiceData:
    """Parse structured fields from invoice text deterministically when running offline."""
    vendor_name = _extract_first(
        [
            r"(?:Vendor|From|Supplier|Billed\s*By|Remit\s*To)\s*[:\-]\s*([^\n\r]+)",
            r"^([A-Z][A-Za-z0-9 &.,'-]{2,60}(?:Inc\.|LLC|Ltd\.|Corp\.|Services|Supplies|Group))\b",
        ],
        raw_text,
    )
    vendor_tax_id = _extract_first(
        [r"(?:Tax\s*ID|VAT|EIN|GSTIN)\s*[:\-]\s*([A-Z0-9\-]+)"],
        raw_text,
    )
    invoice_number = _extract_first(
        [
            r"(?:Invoice\s*(?:No\.?|Number|#))\s*[:\-]?\s*([A-Z0-9\-]{3,40})",
        ],
        raw_text,
    )
    invoice_date = _extract_first(
        [
            r"(?:Invoice\s*Date|Date\s*Issued|Issue\s*Date)\s*[:\-]\s*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})",
            r"\bDate\s*[:\-]\s*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})",
        ],
        raw_text,
    )
    due_date = _extract_first(
        [
            r"(?:Due\s*Date|Payment\s*Due)\s*[:\-]\s*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})",
        ],
        raw_text,
    )
    po_number = _extract_first(
        [
            r"(?:PO\s*(?:No\.?|Number|#)|Purchase\s*Order(?:\s*(?:No\.?|Number|#))?)\s*[:\-]?\s*(PO-[A-Z0-9\-]+|[A-Z0-9\-]{4,32})",
        ],
        raw_text,
    )
    currency = (
        _extract_first([r"(?:Currency)\s*[:\-]\s*([A-Z]{3})"], raw_text) or "USD"
    ).upper()

    subtotal = _parse_money(
        _extract_first(
            [r"\b(?:Subtotal|Sub-Total)\s*[:\-]\s*\$?\s*([0-9,]+\.\d{2})"],
            raw_text,
        )
    )
    tax_amount = _parse_money(
        _extract_first(
            [r"\b(?:Tax(?:\s*Amount)?(?:\s*\([^)]*\))?|VAT|GST)\s*[:\-]\s*\$?\s*([0-9,]+\.\d{2})"],
            raw_text,
        )
    )
    total_amount = _parse_money(
        _extract_first(
            [
                r"\bGrand\s*Total\s*[:\-]\s*\$?\s*([0-9,]+\.\d{2})",
                r"\b(?:Total\s*Due|Amount\s*Due|Invoice\s*Total)\s*[:\-]\s*\$?\s*([0-9,]+\.\d{2})",
                r"(?<!Line\s)(?<!Sub)\bTotal\s*[:\-]\s*\$?\s*([0-9,]+\.\d{2})",
            ],
            raw_text,
        )
    )

    line_items: list[ExtractedLineItem] = []
    # Match pipe-delimited table rows or spaced invoice line rows
    row_pattern = re.compile(
        r"^(?:([A-Z0-9\-]{3,20})\s*\|\s*)?([^|\n]+?)\s*\|\s*(\d+(?:\.\d+)?)\s*\|\s*\$?\s*([0-9,]+\.\d{2})\s*\|\s*\$?\s*([0-9,]+\.\d{2})$",
        flags=re.MULTILINE,
    )
    for match in row_pattern.finditer(raw_text):
        sku = match.group(1).strip() if match.group(1) else None
        desc = match.group(2).strip()
        if desc.lower() in {"description", "item", "service"}:
            continue
        qty = float(match.group(3))
        unit_price = _parse_money(match.group(4))
        line_total = _parse_money(match.group(5))
        line_items.append(
            ExtractedLineItem(
                sku=sku,
                description=desc,
                quantity=qty,
                unit_price=unit_price,
                line_total=line_total,
            )
        )

    if not line_items:
        # Fallback regex for plain text lines: "SKU  Description   Qty   $Unit   $Total"
        plain_row = re.compile(
            r"^\s*(?:([A-Z]{2,6}-\d{2,6})\s+)?([A-Za-z0-9][A-Za-z0-9 &/(),.-]{3,70}?)\s+(\d+(?:\.\d+)?)\s+\$?([0-9,]+\.\d{2})\s+\$?([0-9,]+\.\d{2})\s*$",
            flags=re.MULTILINE,
        )
        for match in plain_row.finditer(raw_text):
            desc = match.group(2).strip()
            if any(skip in desc.lower() for skip in ("subtotal", "tax", "total", "amount due")):
                continue
            line_items.append(
                ExtractedLineItem(
                    sku=match.group(1).strip() if match.group(1) else None,
                    description=desc,
                    quantity=float(match.group(3)),
                    unit_price=_parse_money(match.group(4)),
                    line_total=_parse_money(match.group(5)),
                )
            )

    core_fields = [vendor_name, invoice_number, invoice_date, tax_amount, total_amount, po_number]
    present = sum(1 for item in core_fields if item is not None)
    confidence = round(0.4 + 0.09 * present, 2)

    return ExtractedInvoiceData(
        vendor_name=vendor_name,
        vendor_tax_id=vendor_tax_id,
        invoice_number=invoice_number,
        invoice_date=invoice_date,
        due_date=due_date,
        po_number=po_number,
        currency=currency,
        subtotal=subtotal,
        tax_amount=tax_amount,
        total_amount=total_amount,
        line_items=line_items,
        interpretation_notes="Parsed using deterministic structured invoice extractor.",
        confidence_score=min(confidence, 0.99),
    )


def deterministic_report_synthesis(
    extracted: ExtractedInvoiceData,
    po_summary: str | None,
    findings: list[DiscrepancyFinding],
    policies: list[str],
) -> tuple[str, str, str]:
    """Generate a clear executive summary, action, and Markdown report offline."""
    inv_label = extracted.invoice_number or "Unknown Invoice #"
    vendor_label = extracted.vendor_name or "Unknown Vendor"
    critical = [f for f in findings if f.severity == "critical"]
    warnings = [f for f in findings if f.severity == "warning"]

    if not findings:
        summary = (
            f"Invoice {inv_label} from {vendor_label} passed all completeness and Purchase Order "
            f"reconciliation checks ({extracted.currency} {extracted.total_amount or 0:.2f})."
        )
        action = "Approve invoice for payment scheduling."
    elif critical:
        summary = (
            f"Invoice {inv_label} from {vendor_label} was FLAGGED with {len(critical)} critical "
            f"discrepancy(ies) and {len(warnings)} warning(s) requiring AP resolution before payment."
        )
        action = "Place payment on hold and contact vendor / procurement owner to resolve flagged discrepancies."
    else:
        summary = (
            f"Invoice {inv_label} from {vendor_label} requires review due to {len(warnings)} "
            f"non-critical warning(s) or missing metadata."
        )
        action = "Route to Accounts Payable reviewer for manual verification."

    lines = [
        f"# Invoice Reconciliation Report — {inv_label}",
        "",
        f"- **Vendor:** {vendor_label}",
        f"- **Invoice Date:** {extracted.invoice_date or 'Missing'}",
        f"- **Referenced PO:** {extracted.po_number or 'Missing'}",
        f"- **Total Amount:** {extracted.currency} {extracted.total_amount:.2f}"
        if extracted.total_amount is not None
        else "- **Total Amount:** Missing",
        f"- **Tax Amount:** {extracted.currency} {extracted.tax_amount:.2f}"
        if extracted.tax_amount is not None
        else "- **Tax Amount:** Missing",
        "",
        "## Executive Summary",
        summary,
        "",
        "## Purchase Order Context",
        po_summary or "No matching Purchase Order record could be confirmed.",
        "",
        "## Discrepancy Findings",
    ]

    if not findings:
        lines.append("- No discrepancies detected. All extracted amounts and metadata match.")
    else:
        for idx, item in enumerate(findings, start=1):
            lines.append(
                f"{idx}. **[{item.severity.upper()}] {item.code}** (`{item.field}`): "
                f"{item.explanation} "
                f"(Expected: `{item.expected_value or 'N/A'}`, Actual: `{item.actual_value or 'N/A'}`)"
            )

    if policies:
        lines.extend(["", "## Accounting Policies Applied (RAG)"])
        for policy in policies:
            lines.append(f"- {policy}")

    lines.extend(["", "## Recommended Action", action])
    return summary, action, "\n".join(lines)


class InvoiceLLMClient:
    """Wrapper over Gemini, OpenAI, and deterministic offline fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.active_provider = settings.resolve_active_provider()

    def _build_chat_model(self) -> Any:
        """Instantiate the configured LangChain chat model."""
        if self.active_provider == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(
                model=self.settings.gemini_model,
                google_api_key=self.settings.gemini_api_key,
                temperature=0.0,
            )
        if self.active_provider == "openai":
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                model=self.settings.openai_model,
                api_key=self.settings.openai_api_key,
                temperature=0.0,
            )
        return None

    def interpret_invoice(self, raw_text: str) -> tuple[ExtractedInvoiceData, str]:
        """Use LLM structured extraction when configured, else deterministic parser."""
        if not raw_text.strip():
            empty = ExtractedInvoiceData(
                interpretation_notes="No extractable text was found in the PDF document.",
                confidence_score=0.1,
            )
            return empty, self.active_provider

        model = self._build_chat_model()
        if model is None:
            return deterministic_parse_invoice(raw_text), "mock"

        system_prompt = (
            "You are an expert Accounts Payable Invoice Intelligence AI. "
            "Extract all invoice fields accurately from the raw PDF text. "
            "Do NOT invent or guess missing fields—leave them as null if absent or labeled TBD/Missing. "
            "Ensure numeric fields (subtotal, tax_amount, total_amount, quantity, unit_price, line_total) "
            "are plain floats without currency symbols."
        )
        try:
            structured_llm = model.with_structured_output(ExtractedInvoiceData)
            result = structured_llm.invoke(
                [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=f"Extract structured data from this invoice:\n\n{raw_text}"),
                ]
            )
            if isinstance(result, ExtractedInvoiceData):
                return result, self.active_provider
        except Exception as exc:  # noqa: BLE001
            fallback = deterministic_parse_invoice(raw_text)
            fallback.interpretation_notes = (
                f"LLM provider '{self.active_provider}' failed ({exc}); used deterministic fallback."
            )
            return fallback, f"{self.active_provider}->mock"

        return deterministic_parse_invoice(raw_text), f"{self.active_provider}->mock"

    def synthesize_discrepancy_report(
        self,
        extracted: ExtractedInvoiceData,
        po_summary: str | None,
        findings: list[DiscrepancyFinding],
        policies: list[str],
    ) -> tuple[str, str, str, str]:
        """Generate natural-language explanation report via LLM or deterministic synthesizer."""
        model = self._build_chat_model()
        if model is None:
            summary, action, md = deterministic_report_synthesis(
                extracted, po_summary, findings, policies
            )
            return summary, action, md, "mock"

        payload = {
            "extracted_invoice": extracted.model_dump(),
            "matched_purchase_order": po_summary,
            "discrepancy_findings": [f.model_dump() for f in findings],
            "policies_applied": policies,
        }
        prompt = (
            "You are an AI Financial Auditor. Given the structured invoice data, matched Purchase Order, "
            "discrepancy findings, and accounting policies, return a JSON object with keys: "
            '"summary" (2-sentence executive summary), '
            '"recommended_action" (1 clear next step for AP), and '
            '"report_markdown" (detailed Markdown report explaining every discrepancy clearly).\n\n'
            f"Data:\n{json.dumps(payload, indent=2)}"
        )
        try:
            response = model.invoke([HumanMessage(content=prompt)])
            content = response.content if isinstance(response.content, str) else str(response.content)
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.MULTILINE)
            parsed = json.loads(cleaned)
            summary = str(parsed.get("summary", "")).strip()
            action = str(parsed.get("recommended_action", "")).strip()
            report_md = str(parsed.get("report_markdown", "")).strip()
            if summary and action and report_md:
                return summary, action, report_md, self.active_provider
        except Exception:  # noqa: BLE001
            pass

        summary, action, md = deterministic_report_synthesis(
            extracted, po_summary, findings, policies
        )
        return summary, action, md, f"{self.active_provider}->mock"
