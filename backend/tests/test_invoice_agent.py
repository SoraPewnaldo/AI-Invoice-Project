"""Tests for the LangGraph InvoiceIntelligenceAgent reconciliation pipeline."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.services.invoice_agent import InvoiceIntelligenceAgent
from app.services.llm_client import InvoiceLLMClient
from app.services.rag_store import ChromaRAGStore


def _run_sample(
    client: TestClient,
    test_settings: Settings,
    rag_store: ChromaRAGStore,
    filename: str,
) -> dict[str, object]:
    sample_path = Path(test_settings.sample_dir) / filename
    session_factory = client.app.state.session_factory  # type: ignore[attr-defined]
    with session_factory() as db:
        agent = InvoiceIntelligenceAgent(
            db=db,
            rag=rag_store,
            llm_client=InvoiceLLMClient(test_settings),
        )
        state = agent.run(sample_path)
    return dict(state)


def test_agent_matches_clean_invoice(
    client: TestClient, test_settings: Settings, rag_store: ChromaRAGStore
) -> None:
    """Clean invoice matching PO-2026-001 should return status='matched' and 0 findings."""
    state = _run_sample(client, test_settings, rag_store, "INV-2026-1001_matched.pdf")
    report = state["report"]
    assert report is not None
    assert report.overall_status == "matched"  # type: ignore[attr-defined]
    assert report.discrepancy_count == 0  # type: ignore[attr-defined]
    assert report.matched_po_number == "PO-2026-001"  # type: ignore[attr-defined]
    assert len(state["trace"]) == 5  # type: ignore[arg-type]


def test_agent_flags_price_and_tax_overbilling(
    client: TestClient, test_settings: Settings, rag_store: ChromaRAGStore
) -> None:
    """Overbilled invoice should flag line item price, subtotal, tax, and total mismatches."""
    state = _run_sample(client, test_settings, rag_store, "INV-2026-1002_amount_mismatch.pdf")
    report = state["report"]
    assert report is not None
    assert report.overall_status == "flagged"  # type: ignore[attr-defined]
    codes = {f.code for f in report.findings}  # type: ignore[attr-defined]
    assert "LINE_ITEM_PRICE_MISMATCH" in codes
    assert "SUBTOTAL_MISMATCH" in codes
    assert "TAX_AMOUNT_MISMATCH" in codes
    assert "TOTAL_AMOUNT_MISMATCH" in codes


def test_agent_flags_missing_fields_and_recovers_po_via_rag(
    client: TestClient, test_settings: Settings, rag_store: ChromaRAGStore
) -> None:
    """Invoice missing PO#, Invoice#, and Tax should be flagged while RAG identifies PO-2026-003."""
    state = _run_sample(client, test_settings, rag_store, "INV-2026-1003_missing_fields.pdf")
    report = state["report"]
    assert report is not None
    assert report.overall_status == "flagged"  # type: ignore[attr-defined]
    assert report.matched_po_number == "PO-2026-003"  # type: ignore[attr-defined]
    assert report.po_match_method == "rag_semantic_match"  # type: ignore[attr-defined]

    missing_fields = {
        f.field for f in report.findings if f.code == "MISSING_REQUIRED_FIELD"  # type: ignore[attr-defined]
    }
    assert {"invoice_number", "tax_amount", "po_number"}.issubset(missing_fields)


def test_agent_flags_vendor_and_quantity_mismatch(
    client: TestClient, test_settings: Settings, rag_store: ChromaRAGStore
) -> None:
    """Invoice with mismatched vendor and extra quantity against PO-2026-004 should be flagged."""
    state = _run_sample(client, test_settings, rag_store, "INV-2026-1004_vendor_mismatch.pdf")
    report = state["report"]
    assert report is not None
    assert report.overall_status == "flagged"  # type: ignore[attr-defined]
    codes = {f.code for f in report.findings}  # type: ignore[attr-defined]
    assert "VENDOR_MISMATCH" in codes
    assert "LINE_ITEM_QTY_MISMATCH" in codes
    assert "TOTAL_AMOUNT_MISMATCH" in codes
