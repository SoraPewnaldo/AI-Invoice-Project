# Security Policy

## Reporting a Vulnerability

If you discover a security issue in this repository, please open a private security advisory on GitHub or contact the maintainer rather than posting exploit details in a public issue.

## Security Design & Operational Guidance

- **API Key Authentication**: Set `INTEGRATION_API_KEY` in `backend/.env` to enforce `X-API-Key` validation on all `/api/v1/integrations/*` endpoints.
- **File Validation**: Uploaded files are validated for `.pdf` extension and `%PDF` magic bytes before PDF parsing or storage.
- **Secret Hygiene**: Never commit `.env` files, LLM API keys (`GEMINI_API_KEY`, `OPENAI_API_KEY`), or database credentials. Use `backend/.env.example` as a template.
- **CORS Restrictions**: Configure `CORS_ORIGINS` in `backend/.env` to allow only trusted frontend origins in production.
- **PII & Storage**: Uploaded PDFs and SQLite/ChromaDB artifacts under `backend/data/` are excluded from version control via `.gitignore`.
