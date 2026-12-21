# Contributing

Thank you for contributing to **AI Invoice Intelligence Agent**.

## Local Development Setup

### Backend
```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

## Code Quality Checks

All pull requests must pass the full backend and frontend verification chain:

```powershell
# Backend
cd backend
.\.venv\Scripts\python.exe -m mypy . --strict
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -v --tb=short

# Frontend
cd frontend
npm run test
npm run build
```

## Guidelines
- Keep FastAPI handlers typed and delegate business logic to `app/services/`.
- Add pytest coverage for new validation rules, LangGraph nodes, or API routes.
- Ensure strict TypeScript compilation (`tsc --noEmit`) passes with zero errors.
