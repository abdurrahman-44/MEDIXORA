# MEDIXORA Testing Guide

## Backend Testing (Pytest)

Run the backend test suite from `backend/`:
```bash
uv run pytest -v
```

To run against a live local PostgreSQL test database:
```bash
# PowerShell
$env:TEST_DATABASE_URL="postgresql+asyncpg://medixora_user:password@localhost:5432/medixora_test"
uv run pytest -v
```

## Frontend Type Checking & End-to-End Testing (Playwright)

From `frontend/`:
```bash
npm run typecheck
npm run build
npx playwright install chromium
npm run test:e2e
```
