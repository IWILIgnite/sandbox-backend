# Vivoki Sandbox Platform — Backend Microservice

Independent FastAPI microservice powering all Vivoki role-play sandboxes (Finance, HR/ER, Engineering/SDE, Marketing, Sales, Cybersecurity, AI Voice Interviewer), session persistence, telemetry, and **server-side evaluation**.

---

## Architecture & Data Flow

```mermaid
flowchart LR
  FE["Next.js Frontend\n(sandbox-frontend :3005)"] -->|"GET /catalog & /environments/{slug}\n(Public config only, no answer keys)"| API["FastAPI Backend\n(sandbox-backend :8001)"]
  FE -->|"POST /sessions & /submit\n(Workspace state + answers)"| API
  API -->|"AsyncAdaptedQueuePool\n(SQLAlchemy Async)"| DB[("Supabase PostgreSQL\nsandbox_role_tracks\nsandbox_environments\nsandbox_sessions")]
  API -->|"Strips evaluation_rules\nvia sanitize_public_config()"| FE
  API -->|"Grades server-side using\nevaluation_rules + LLM/Rubric"| DB
```

### Key Data Flow
1. **Catalog & Scenario Load**: Frontend calls `GET /api/v1/sandbox/environments/catalog` (cached 5 min in memory + `sessionStorage`) and `GET /api/v1/sandbox/environments/{slug}`. `sanitize_public_config()` strips all `evaluation_rules` before responding.
2. **Session & Autosave**: `POST /api/v1/sandbox/sessions` creates/resumes a session in `sandbox_sessions` and autosaves `workspace_state` + timer state.
3. **Server-Side Grading**: `POST /api/v1/sandbox/sessions/{id}/submit` evaluates workspace actions, written answers, and anti-cheat signals strictly on the backend against `sandbox_environments.evaluation_rules` and returns the scored result.
4. **DB-First Authoring**: All 7 tracks and 53 scenarios live in PostgreSQL (`seeds/sandbox_catalog.json` -> `scripts/migrate_scenarios_to_db.py`). A guard (`scripts/check_no_hardcoded_scenarios.py`) blocks hardcoded scenario data in the frontend.

---

## Docker Container Plan

| Container | Base Image | Port | Purpose & Scaling |
| :--- | :--- | :--- | :--- |
| `sandbox-frontend` | `node:20-alpine` (Next.js standalone) | `3005` | Stateless UI; runs `prebuild` guard (`check-no-hardcoded-data.mjs`) at build time. |
| `sandbox-backend` | `python:3.11-slim` (`uvicorn --workers 2`) | `8001` | Stateless API + evaluators; connects to Supabase `:5432` via `AsyncAdaptedQueuePool` (`pool_size=5`, `max_overflow=10`). |
| `postgres` *(prod: Supabase)* | Managed Supabase PostgreSQL *(or `postgres:16-alpine` local)* | `5432` | Stores `sandbox_role_tracks`, `sandbox_environments` (`config` + server-only `evaluation_rules`), and `sandbox_sessions`. |

```yaml
# Minimal docker-compose.yml blueprint
services:
  backend:
    build: ./sandbox-backend
    ports: ["8001:8001"]
    env_file: [".env"]
  frontend:
    build: ./sandbox-frontend
    ports: ["3005:3005"]
    environment:
      - NEXT_PUBLIC_SANDBOX_API_URL=http://backend:8001/api/v1
    depends_on: [backend]
```

---

## Local Development & Tests

```bash
python -m venv .venv
.venv\Scripts\activate      # Windows (or source .venv/bin/activate)
pip install -e .[dev]
uvicorn app.main:app --reload --port 8001

# Tests & CI Guard
python scripts/check_no_hardcoded_scenarios.py
pytest tests/ -v
```
