# MEDIXORA Deployment Guide

## Production Topology

- **Frontend (`frontend/`)**: Deploy to Vercel (configured via `frontend/vercel.json` SPA rewrites) with `VITE_API_BASE_URL` pointing to the hosted API domain.
- **Backend API (`backend/Dockerfile`)**: Deploy on Docker-compatible Python hosting (Render, Railway, Fly.io, AWS ECS, or Kubernetes).
- **Background Worker**: Run a separate container from the same `backend/Dockerfile` with command:
  `celery -A app.core.celery_app:celery_app worker --loglevel=info`
- **Database**: Managed PostgreSQL 16 with automated daily snapshots and point-in-time recovery (PITR).
- **Object Storage**: S3-compatible bucket (`STORAGE_BACKEND=s3`) with private ACLs and server-side encryption.

## Production Security Checklist

1. Set `APP_ENV=production` and `DEBUG=false`.
2. Supply a cryptographically random 64+ character `SECRET_KEY` via secret manager (the app refuses to boot with placeholder secrets in production).
3. Restrict `CORS_ORIGINS` strictly to production frontend origins.
4. Run `alembic upgrade head` as a release step before routing traffic to new containers.
5. Configure container readiness probes on `GET /api/v1/health/ready` and liveness probes on `GET /api/v1/health`.

## Database Backup Strategy

- Daily encrypted `pg_dump --format=custom` backups uploaded to separate archival object storage.
- Periodic restore drills verified against a staging database.
