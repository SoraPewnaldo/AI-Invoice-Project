"""End-to-end API tests for invoices, purchase orders, RAG search, and integrations."""

import base64
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.rag_store import ChromaRAGStore


def test_health_and_samples_endpoints(client: TestClient) -> None:
    """Health endpoint should report seeded POs, ChromaDB collections, and active provider."""
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    data = health.json()
    assert data["status"] == "ok"
    assert data["purchase_order_count"] == 5
    assert data["chroma_collections"]["purchase_orders"] == 5
    assert data["chroma_collections"]["vendor_policies"] == 4

    samples = client.get("/api/v1/samples")
    assert samples.status_code == 200
    assert len(samples.json()) == 4


def test_sample_analysis_and_report_download(client: TestClient) -> None:
    """Analyzing a sample invoice persists it and exposes JSON and Markdown reports."""
    res = client.post("/api/v1/invoices/analyze-sample/INV-2026-1002_amount_mismatch.pdf")
    assert res.status_code == 201
    detail = res.json()
    assert detail["status"] == "flagged"
    assert detail["matched_po"]["po_number"] == "PO-2026-002"
    assert detail["discrepancy_report"]["discrepancy_count"] >= 4

    invoice_id = detail["id"]
    list_res = client.get("/api/v1/invoices")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    md_res = client.get(f"/api/v1/invoices/{invoice_id}/report?format=markdown")
    assert md_res.status_code == 200
    assert "Invoice Reconciliation Report" in md_res.text

    json_res = client.get(f"/api/v1/invoices/{invoice_id}/report?format=json")
    assert json_res.status_code == 200
    assert json_res.json()["overall_status"] == "flagged"


def test_duplicate_invoice_detection_via_upload(
    client: TestClient, test_settings: Settings
) -> None:
    """Uploading the same invoice twice should flag DUPLICATE_INVOICE on the second submission."""
    sample_pdf = Path(test_settings.sample_dir) / "INV-2026-1001_matched.pdf"
    pdf_bytes = sample_pdf.read_bytes()

    first = client.post(
        "/api/v1/invoices/upload",
        files={"file": ("INV-2026-1001_matched.pdf", pdf_bytes, "application/pdf")},
    )
    assert first.status_code == 201
    assert first.json()["status"] == "matched"

    second = client.post(
        "/api/v1/invoices/upload",
        files={"file": ("INV-2026-1001_matched.pdf", pdf_bytes, "application/pdf")},
    )
    assert second.status_code == 201
    assert second.json()["status"] == "flagged"
    codes = {f["code"] for f in second.json()["discrepancy_report"]["findings"]}
    assert "DUPLICATE_INVOICE" in codes


def test_upload_rejects_invalid_file(client: TestClient) -> None:
    """Uploading a non-PDF file should return HTTP 400."""
    res = client.post(
        "/api/v1/invoices/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert res.status_code == 400


def test_purchase_order_crud_and_rag_search(client: TestClient) -> None:
    """Creating a PO should persist it in SQL and index it into ChromaDB."""
    create_res = client.post(
        "/api/v1/purchase-orders",
        json={
            "po_number": "PO-2026-999",
            "vendor_name": "Quantum Security Systems",
            "currency": "USD",
            "issue_date": "2026-12-15",
            "tax_rate": 0.1,
            "line_items": [
                {
                    "sku": "SEC-HW-01",
                    "description": "Hardware Security Key Bundle",
                    "quantity": 5,
                    "unit_price": 100.0,
                }
            ],
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["subtotal"] == 500.0
    assert created["tax_amount"] == 50.0
    assert created["total_amount"] == 550.0

    rag_res = client.post(
        "/api/v1/integrations/rag-search",
        json={
            "query": "Quantum Security Hardware Key",
            "collection": "purchase_orders",
            "top_k": 2,
        },
    )
    assert rag_res.status_code == 200
    hits = rag_res.json()["hits"]
    assert any(hit["metadata"].get("po_number") == "PO-2026-999" for hit in hits)

    del_res = client.delete(f"/api/v1/purchase-orders/{created['id']}")
    assert del_res.status_code == 204


def test_external_integration_verify_and_api_key_auth(
    tmp_path: Path, test_settings: Settings, rag_store: ChromaRAGStore
) -> None:
    """External integration endpoint enforces X-API-Key when configured and returns verdict."""
    secured_settings = test_settings.model_copy(
        update={
            "integration_api_key": "secret-erp-key",
            "database_url": f"sqlite:///{(tmp_path / 'secured.db').as_posix()}",
        }
    )
    app = create_app(settings=secured_settings, rag_store=rag_store, seed_on_startup=True)
    with TestClient(app) as secured_client:
        sample_pdf = Path(secured_settings.sample_dir) / "INV-2026-1001_matched.pdf"
        b64 = base64.b64encode(sample_pdf.read_bytes()).decode("ascii")
        payload = {
            "filename": "erp_inv_1001.pdf",
            "pdf_base64": b64,
            "external_reference_id": "ERP-DOC-7781",
        }

        unauth = secured_client.post("/api/v1/integrations/verify", json=payload)
        assert unauth.status_code == 401

        auth = secured_client.post(
            "/api/v1/integrations/verify",
            json=payload,
            headers={"X-API-Key": "secret-erp-key"},
        )
        assert auth.status_code == 201
        body = auth.json()
        assert body["approved_for_payment"] is True
        assert body["external_reference_id"] == "ERP-DOC-7781"
        assert body["matched_po_number"] == "PO-2026-001"
