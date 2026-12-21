<div align="center">

# AI Invoice Intelligence Agent

**Autonomous Accounts Payable Reconciliation, Multi-Step LangGraph Verification & RAG Audit Engine**

[![CI](https://github.com/SoraPewnaldo/AI-Invoice-Project/actions/workflows/ci.yml/badge.svg)](https://github.com/SoraPewnaldo/AI-Invoice-Project/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST%20API-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Agent%20Workflow-1C3C3C)
![ChromaDB](https://img.shields.io/badge/ChromaDB-Vector%20RAG-FF6F00)
![React](https://img.shields.io/badge/React%2019-TypeScript-61DAFB?logo=react&logoColor=black)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

*Automated PDF invoice ingestion, structured LLM interpretation, tool-augmented Purchase Order matching, and explainable discrepancy reporting for modern finance workflows.*

[Architecture](#system-architecture) • [Discrepancy Engine](#discrepancy-validation-matrix) • [API Reference](#api-reference) • [Quick Start](#quick-start) • [Resume Showcase](#resume-highlights)

</div>

---

## Executive Overview

Manual Accounts Payable (AP) invoice review is slow, error-prone, and vulnerable to overbilling, missing Purchase Order (PO) references, tax miscalculations, and duplicate submissions.

**AI Invoice Intelligence Agent** automates end-to-end invoice auditing through a deterministic-plus-agentic **LangGraph** pipeline:

1. **Ingests PDF Invoices** via multipart upload, bundled sample scenarios, or base64 ERP integration API.
2. **Extracts Text & Line-Item Tables** with `pdfplumber` and `pypdf` fallback, validating `%PDF` signatures.
3. **Interprets Unstructured Documents** into strict Pydantic v2 schemas using **Google Gemini** or **OpenAI** structured outputs—with an automatic deterministic fallback parser for zero-key offline execution.
4. **Reconciles Against Master Records via Tool Calling & RAG** using SQLAlchemy (SQLite / PostgreSQL) for exact PO lookups and **ChromaDB** vector search to recover missing PO numbers and ground checks in accounting policies.
5. **Flags Financial & Completeness Discrepancies** across header totals, tax amounts, vendor identities, currency, duplicate invoice numbers, and line-item unit prices/quantities.
6. **Synthesizes Audit Reports** in both machine-readable JSON and human-readable Markdown with full node-by-node execution traces.

---

## System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript Dashboard<br/>(Upload, Inspector, PO Manager, RAG Explorer)"]
    ERP["External ERP / Accounting App<br/>(POST /api/v1/integrations/verify)"]

    API["FastAPI REST API<br/>(/api/v1/* + X-API-Key Auth)"]

    subgraph LG["LangGraph StateGraph Pipeline (InvoiceIntelligenceAgent)"]
        N1["1. extract_pdf<br/>pdfplumber + pypdf"]
        N2["2. interpret_invoice<br/>Gemini / OpenAI / Offline Parser"]
        N3["3. retrieve_po_and_rag<br/>LangChain @tool Execution"]
        N4["4. validate_and_flag<br/>Deterministic Financial Rules"]
        N5["5. generate_report<br/>JSON + Markdown Audit Report"]
        N1 --> N2 --> N3 --> N4 --> N5
    end

    SQL[("SQLAlchemy DB<br/>SQLite / PostgreSQL<br/>(POs, Invoices, Discrepancies)")]
    VDB[("ChromaDB Vector Store<br/>(purchase_orders, vendor_policies,<br/>processed_invoices)")]
    LLM["LLM Providers<br/>Google Gemini / OpenAI / Mock"]

    UI --> API
    ERP --> API
    API --> N1
    N2 <--> LLM
    N3 <--> SQL
    N3 <--> VDB
    N5 --> SQL
    N5 --> VDB
```

---

## Key Engineering Highlights

| Capability | Implementation |
|---|---|
| **Agent Orchestration** | 5-stage `langgraph.graph.StateGraph` (`InvoiceIntelligenceAgent`) capturing step statuses and invoked tool signatures in `processing_trace` |
| **LangChain Tool Calling** | Explicit `@tool` bindings (`lookup_purchase_order`, `search_similar_pos_rag`, `fetch_accounting_policies_rag`, `check_duplicate_invoice`) |
| **Dual-Layer RAG (ChromaDB)** | Persistent cosine-similarity collections for `purchase_orders`, `vendor_policies`, and `processed_invoices` with an offline-safe 384-dim `DeterministicSemanticEmbedding` |
| **Configurable Multi-LLM** | `LLM_PROVIDER=auto \| gemini \| openai \| mock` supporting `ChatGoogleGenerativeAI` and `ChatOpenAI` `.with_structured_output()` plus graceful fallback |
| **Database Portability** | SQLAlchemy 2.0 ORM supporting local SQLite out of the box and PostgreSQL via `DATABASE_URL` (`psycopg` v3 binary driver) |
| **Strict Type & Quality Gates** | Backend enforced with `mypy --strict`, `ruff`, and `pytest`; Frontend enforced with TypeScript `strict: true`, `vitest`, and `vite build` via GitHub Actions CI |

---

## Discrepancy Validation Matrix

Every processed invoice is audited against master PO records and ChromaDB accounting policies, producing categorized `critical` and `warning` findings:

| Finding Code | Severity | Validation Rule |
|---|---|---|
| `MISSING_REQUIRED_FIELD` | `critical` / `warning` | Flags missing `vendor_name`, `invoice_number`, `total_amount`, `invoice_date`, `tax_amount`, or `po_number` |
| `DUPLICATE_INVOICE` | `critical` | Detects previously processed invoice numbers (scoped by vendor) to block double billing |
| `INVOICE_MATH_MISMATCH` | `critical` | Verifies `subtotal + tax_amount == total_amount` within `$0.05` rounding tolerance |
| `PO_NOT_FOUND` | `critical` | Triggered when neither exact SQL lookup nor ChromaDB semantic RAG resolves a valid Purchase Order |
| `PO_NUMBER_MISMATCH` | `critical` | Flags invalid PO reference when semantic RAG recovers the true candidate PO |
| `VENDOR_MISMATCH` | `critical` | Validates normalized vendor identity against PO owner |
| `CURRENCY_MISMATCH` | `critical` | Ensures invoice billing currency matches PO currency |
| `SUBTOTAL_MISMATCH` | `critical` | Flags subtotal variance exceeding `$0.50` tolerance |
| `TAX_AMOUNT_MISMATCH` | `critical` | Flags tax variance exceeding `$0.50` tolerance |
| `TOTAL_AMOUNT_MISMATCH` | `critical` | Flags grand total variance exceeding `$0.50` tolerance and records exact dollar delta |
| `LINE_ITEM_QTY_MISMATCH` | `critical` | Compares billed item quantities against matched PO line items |
| `LINE_ITEM_PRICE_MISMATCH` | `critical` | Compares billed unit prices against contracted PO line-item pricing |
| `UNEXPECTED_LINE_ITEM` | `warning` | Flags invoice line items not present on the matched Purchase Order |

---

## Bundled Test Scenarios

The application seeds 5 realistic Purchase Orders and generates 4 sample PDF invoices on startup for immediate evaluation:

| Sample PDF | Scenario Demonstrated | Expected Status |
|---|---|---|
| `INV-2026-1001_matched.pdf` | Exact match against `PO-2026-001` (*Acme Cloud Services Inc.*) | `matched` (0 findings) |
| `INV-2026-1002_amount_mismatch.pdf` | Inflated unit price (`$145` vs `$115`) and higher tax vs `PO-2026-002` | `flagged` (4+ critical findings) |
| `INV-2026-1003_missing_fields.pdf` | Missing invoice #, PO #, and tax; ChromaDB RAG recovers `PO-2026-003` | `flagged` (`rag_semantic_match`) |
| `INV-2026-1004_vendor_mismatch.pdf` | Unapproved vendor (*Shadow IT Distributors*) + over-quantity vs `PO-2026-004` | `flagged` (`VENDOR_MISMATCH`, qty & total) |

---

## API Reference

Interactive Swagger documentation is available at `http://127.0.0.1:8000/docs` when the backend is running.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Service health, DB dialect, active LLM provider, and ChromaDB collection counts |
| `GET` | `/api/v1/samples` | List bundled sample PDF invoice scenarios |
| `POST` | `/api/v1/invoices/upload` | Upload multipart PDF invoice and execute LangGraph verification |
| `POST` | `/api/v1/invoices/analyze-sample/{filename}` | Run end-to-end verification on a bundled sample PDF |
| `GET` | `/api/v1/invoices` | List processed invoices with optional `?status=` filter |
| `GET` | `/api/v1/invoices/{invoice_id}` | Full extraction, PO comparison, discrepancy report, and LangGraph trace |
| `GET` | `/api/v1/invoices/{invoice_id}/report` | Download discrepancy report (`?format=markdown` or `?format=json`) |
| `DELETE` | `/api/v1/invoices/{invoice_id}` | Delete processed invoice and uploaded file |
| `GET` / `POST` | `/api/v1/purchase-orders` | List or create Purchase Orders (persisted in SQL + indexed in ChromaDB) |
| `GET` / `DELETE` | `/api/v1/purchase-orders/{po_id}` | Retrieve or delete a Purchase Order |
| `POST` | `/api/v1/integrations/verify` | External ERP endpoint accepting base64 PDF + `external_reference_id` (optional `X-API-Key`) |
| `POST` | `/api/v1/integrations/rag-search` | Direct semantic search across ChromaDB collections |

<details>
<summary><strong>Example: External ERP Integration Call & Response</strong></summary>

```bash
curl -X POST http://127.0.0.1:8000/api/v1/integrations/verify \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-optional-key" \
  -d '{
    "filename": "erp_invoice_1001.pdf",
    "external_reference_id": "ERP-AP-9042",
    "pdf_base64": "<BASE64_ENCODED_PDF>"
  }'
```

```json
{
  "invoice_id": "c7b8d9a0-...",
  "external_reference_id": "ERP-AP-9042",
  "status": "matched",
  "approved_for_payment": true,
  "matched_po_number": "PO-2026-001",
  "llm_provider_used": "gemini",
  "discrepancy_report": {
    "overall_status": "matched",
    "discrepancy_count": 0,
    "po_match_method": "exact_po_number",
    "recommended_action": "Approve invoice for payment scheduling."
  }
}
```

</details>

---

## Project Structure

```text
AI-Invoice-Project/
├── .github/workflows/ci.yml      # GitHub Actions CI (mypy --strict, ruff, pytest, vitest, vite build)
├── backend/
│   ├── app/
│   │   ├── main.py               # FastAPI factory, CORS, startup DB/RAG/sample PDF seeding
│   │   ├── config.py             # Pydantic Settings (.env provider & DB resolution)
│   │   ├── database.py           # SQLAlchemy 2.0 engine & session management
│   │   ├── models.py             # PurchaseOrder, POLineItem, InvoiceRecord, DiscrepancyItem
│   │   ├── schemas.py            # Strict Pydantic v2 contracts
│   │   ├── deps.py               # FastAPI dependencies & X-API-Key verification
│   │   ├── routers/              # health, invoices, purchase_orders, integrations
│   │   └── services/
│   │       ├── pdf_extractor.py  # pdfplumber + pypdf table-aware PDF extraction
│   │       ├── rag_store.py      # ChromaDB Persistent/Ephemeral vector store
│   │       ├── llm_client.py     # Gemini / OpenAI / deterministic fallback client
│   │       ├── agent_tools.py    # LangChain @tool wrappers over SQL & ChromaDB
│   │       ├── invoice_agent.py  # LangGraph StateGraph orchestration & discrepancy rules
│   │       ├── invoice_service.py# Persistence & DTO serialization service
│   │       └── seed_data.py      # Seed POs, RAG policies & ReportLab sample PDF generator
│   ├── tests/                    # Pytest integration & agent test suite
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx               # Main dashboard, KPI strip, invoice queue & tab navigation
│   │   ├── api.ts                # Typed REST client
│   │   ├── types.ts              # Strict TypeScript domain interfaces
│   │   └── components/           # UploadPanel, InvoiceInspector, PurchaseOrdersPanel, ApiIntegrationPanel
│   ├── package.json
│   └── vite.config.ts
├── CONTRIBUTING.md
├── LICENSE
├── SECURITY.md
└── verify.ps1                    # One-command Windows verification script
```

---

## Quick Start

### Prerequisites
- **Python 3.11+**
- **Node.js 20+** and **npm**
- *(Optional)* Google Gemini API key or OpenAI API key
- *(Optional)* PostgreSQL instance (defaults to local SQLite if `DATABASE_URL` is not changed)

### 1. Start the FastAPI Backend

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
# Optional: set GEMINI_API_KEY, OPENAI_API_KEY, or PostgreSQL DATABASE_URL in .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 2. Start the React Dashboard

```powershell
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173`** in your browser.

---

## Quality & Verification

Run the full verification suite across backend and frontend:

```powershell
# Windows one-command check
.\verify.cmd
```

Or run each step individually:

```powershell
# Backend static analysis, lint, and tests
cd backend
.\.venv\Scripts\python.exe -m mypy . --strict
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -v --tb=short

# Frontend tests, TypeScript check, and production bundle
cd frontend
npm run test
npm run build
```

---

## Resume Highlights

Ready-to-use bullet points for your resume / portfolio:

- **AI Invoice Intelligence Agent** — *Python, FastAPI, LangGraph, ChromaDB, SQLAlchemy, React, TypeScript*
  - Architected an autonomous Accounts Payable reconciliation system using **LangGraph (`StateGraph`)** and **LangChain tool calling** to extract PDF invoice fields, match Purchase Orders, and generate audit-ready discrepancy reports.
  - Built a dual-collection **ChromaDB RAG** layer to recover missing PO references via semantic similarity and ground validation decisions in indexed accounting policies, paired with **SQLAlchemy** persistence supporting **SQLite** and **PostgreSQL**.
  - Designed a multi-provider LLM abstraction (**Google Gemini** & **OpenAI** structured outputs with deterministic offline fallback) and a **13-rule financial validation engine** checking header totals, taxes, line-item pricing/quantities, vendor ownership, and duplicate invoices.
  - Delivered an external **FastAPI** verification endpoint (`/api/v1/integrations/verify`) with `X-API-Key` authentication alongside a **React + TypeScript** audit dashboard featuring side-by-side PO comparison and live LangGraph execution traces, backed by **GitHub Actions CI** (`mypy --strict`, `ruff`, `pytest`, `vitest`, `tsc`).

---

## License

Licensed under the [MIT License](LICENSE).
