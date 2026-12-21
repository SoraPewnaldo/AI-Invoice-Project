# AI Invoice Intelligence Agent

An end-to-end AI Accounts Payable & Invoice Reconciliation system built with **FastAPI**, **LangGraph**, **ChromaDB**, **SQLAlchemy (SQLite / PostgreSQL)**, **Gemini / OpenAI**, and **React + TypeScript**.

## Capabilities

- **PDF Invoice Extraction**: Parses embedded text and line-item tables from uploaded PDFs (`pdfplumber` with `pypdf` fallback).
- **LLM Invoice Interpretation**: Uses **Google Gemini** or **OpenAI** (with structured output) or a deterministic offline parser (`mock` mode) to extract vendor name, tax ID, invoice number, dates, PO number, line items, subtotal, tax, and total.
- **LangGraph Multi-Step Workflow & Tool Calling**:
  1. `extract_pdf` — extracts raw document text and line-item tables.
  2. `interpret_invoice` — structures invoice fields via LLM or deterministic parser.
  3. `retrieve_po_and_rag` — executes LangChain `@tool` calls (`lookup_purchase_order`, `search_similar_pos_rag`, `fetch_accounting_policies_rag`, `check_duplicate_invoice`) against SQL and ChromaDB.
  4. `validate_and_flag` — validates missing required fields, internal invoice math, duplicate submissions, vendor/currency ownership, header totals, and line-item prices/quantities.
  5. `generate_report` — generates structured discrepancy JSON and a Markdown audit report explaining each finding.
- **External Integration REST API**: Exposes `/api/v1/integrations/verify` (base64 PDF + optional `X-API-Key`) and `/api/v1/integrations/rag-search`.
- **Interactive React Dashboard**: Upload PDFs, run 1-click sample scenarios, inspect side-by-side invoice vs. PO comparisons, view LangGraph tool traces, manage Purchase Orders, and search ChromaDB.

## Project Structure

```
AI invoice/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app factory & startup seeding
│   │   ├── config.py            # Pydantic settings (.env)
│   │   ├── database.py          # SQLAlchemy engine & session factory
│   │   ├── models.py            # PurchaseOrder, POLineItem, InvoiceRecord, DiscrepancyItem
│   │   ├── schemas.py           # Pydantic v2 API & agent schemas
│   │   ├── deps.py              # FastAPI dependencies & optional API key auth
│   │   ├── routers/             # health, invoices, purchase_orders, integrations
│   │   └── services/
│   │       ├── pdf_extractor.py # PDF text & table extraction
│   │       ├── rag_store.py     # ChromaDB vector store (POs, policies, history)
│   │       ├── llm_client.py    # Gemini / OpenAI / deterministic offline fallback
│   │       ├── agent_tools.py   # LangChain @tool functions
│   │       ├── invoice_agent.py # LangGraph StateGraph reconciliation pipeline
│   │       ├── invoice_service.py
│   │       └── seed_data.py     # Seed POs, RAG policies, and ReportLab sample PDFs
│   ├── tests/
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── App.tsx
    │   ├── api.ts
    │   ├── types.ts
    │   └── components/
    ├── package.json
    └── vite.config.ts
```

## Quick Start (Local)

### 1. Backend Setup

```powershell
cd "d:\Projects\AI invoice\backend"
copy .env.example .env
# Optional: add GEMINI_API_KEY or OPENAI_API_KEY in .env (runs in deterministic demo mode if omitted)
# Optional: set DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/invoice_agent for PostgreSQL
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

API docs will be available at `http://127.0.0.1:8000/docs`.

### 2. Frontend Setup

```powershell
cd "d:\Projects\AI invoice\frontend"
npm.cmd run dev
```

Open `http://localhost:5173` in your browser.

## Verification Commands

```powershell
# Backend typecheck, lint, and tests
cd "d:\Projects\AI invoice\backend"
.\.venv\Scripts\python.exe -m mypy . --strict
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -v

# Frontend tests and production build
cd "d:\Projects\AI invoice\frontend"
npm.cmd run test
npm.cmd run build
```
