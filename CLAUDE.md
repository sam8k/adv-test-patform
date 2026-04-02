# Adversarial Testing Platform

Production-grade adversarial robustness evaluation platform for image classifiers using ART (IBM Adversarial Robustness Toolbox) and Foolbox.

## Architecture

Monorepo: `backend/` (Python FastAPI) + `frontend/` (React TypeScript)

### Backend
- **Framework**: FastAPI (async) with Pydantic v2 schemas
- **Database**: PostgreSQL via SQLAlchemy async (asyncpg driver)
- **Job Queue**: Redis + RQ for background attack execution
- **Object Storage**: S3-compatible (MinIO for dev)
- **Attack Engines**: ART (`art.attacks.evasion.*`) and Foolbox (`foolbox.attacks.*`)

### Frontend
- **Framework**: React 18 + TypeScript + Vite
- **Styling**: Tailwind CSS 3
- **Data Fetching**: @tanstack/react-query v5
- **Charts**: Recharts (robust accuracy curves)
- **UI Components**: Radix UI primitives

## Key Commands

```bash
# Start all services (requires Docker)
docker-compose up --build

# Backend dev (without Docker)
cd backend && pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Worker (separate terminal)
cd backend && rq worker --url redis://localhost:6379/0

# Frontend dev
cd frontend && npm install && npm run dev

# Run backend tests
cd backend && pytest tests/ -v

# Type check frontend
cd frontend && npm run type-check
```

## API Endpoints

- `GET  /v1/catalog/frameworks` — supported ML frameworks
- `GET  /v1/catalog/attacks` — attack registry with parameter schemas
- `GET  /v1/models` — list models
- `POST /v1/models` — upload model (multipart)
- `POST /v1/models/{id}/validate` — forward pass check
- `POST /v1/samples` — upload image
- `POST /v1/runs` — create adversarial run
- `GET  /v1/runs/{id}` — run status
- `GET  /v1/runs/{id}/events` — SSE progress stream
- `GET  /v1/runs/{id}/results` — attack results + metrics

## Security Policy

- **Untrusted mode (default)**: Only ONNX + blackbox endpoint formats allowed. Pickle-based formats (.pt, .pth, .pkl) are rejected at upload and at worker level.
- **Trusted mode**: Opt-in via `TRUSTED_MODEL_MODE=true`. Allows PyTorch/TF formats in sandboxed runners.

## Conventions

- Error responses use `{"error": {"code": "...", "message": "...", "details": ...}}` envelope
- SSE events: `run.started`, `attack.progress`, `run.completed`, `run.failed`
- All model/sample/run/result IDs are UUIDv4 strings
- Frontend proxies `/v1/*` to the backend (via Vite proxy in dev, nginx in prod)
