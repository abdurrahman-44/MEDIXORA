# MEDIXORA Installation Guide

## Prerequisites

- **Python** 3.12+ (recommended via [`uv`](https://docs.astral.sh/uv/))
- **Node.js** 20+ LTS & `npm`
- **PostgreSQL** 16+ (local installation or Docker)
- **Redis** 7+ (optional for Phase 1; required for Celery & rate limiting)
- **Docker Desktop** (optional, recommended for one-command full stack)

---

## Option A: Docker Compose (Recommended)

```bash
cp .env.example .env
# Edit .env and set secure local values for SECRET_KEY and POSTGRES_PASSWORD
docker compose up --build
```

Run database migrations inside the backend container:
```bash
docker compose exec backend alembic upgrade head
```

Access:
- Web UI: `http://localhost:5173`
- API OpenAPI Docs: `http://localhost:8000/api/v1/docs`
- Health Check: `http://localhost:8000/api/v1/health`
- MinIO Console: `http://localhost:9001`

---

## Option B: Native Local Development

### 1. Configure Environment
```bash
cp .env.example .env
```

### 2. Backend Setup
```bash
cd backend
uv sync --extra dev
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
