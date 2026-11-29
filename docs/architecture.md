# InsightPulse architecture

## Current state

The implemented system is a single FastAPI application in `main.py`. It exposes `/health` and FastAPI's generated OpenAPI documentation. There is no database, authentication, worker, frontend, or analysis pipeline yet.

## Target architecture

Start as a modular monolith. A React/TypeScript frontend will call a versioned FastAPI API. The API will coordinate authentication, workspace and dataset access, upload validation, analytics, and assistant requests. SQLAlchemy and Alembic will manage PostgreSQL persistence. A Redis-backed Celery worker will process larger dataset jobs. A separately packaged ML engine will make prediction and evaluation code reusable by API, workers, and offline evaluation scripts.

```text
React client -> FastAPI API -> application services -> PostgreSQL
                                      |                -> analytics queries
                                      -> Redis/Celery worker -> ML engine
                                      -> LLM provider adapter (grounded answers)
```

The diagram describes the intended design, not completed features. Exact modules and schemas will be introduced incrementally as each phase is implemented.

## Data and trust boundaries

- Workspace ownership must be checked for every dataset, review, conversation, and export request.
- Analytics counts and aggregates should be computed deterministically in SQL/Python; an LLM may explain them but must not invent exact metrics.
- Assistant responses should separate findings supported by stored reviews from general recommendations.
- Uploaded files and secrets must stay outside source control; `.gitignore` excludes common local data and environment files.

## Proposed implementation phases

1. **Phase 0 — Repository foundation:** establish the app entry point, local run instructions, architecture record, and progress tracking.
2. **Phase 1 — Backend foundation:** settings, structured package layout, database session, SQLAlchemy models, Alembic, and API versioning.
3. **Phase 2 — Identity and workspaces:** registration, login, password hashing, JWT, workspace ownership, and authorization tests.
4. **Phase 3 — Dataset intake:** CSV/XLSX upload, preview, mapping, validation, and synthetic demo data.
5. **Phase 4 — Analysis pipeline:** language-aware sentiment and aspect analysis, job state, and a separately labelled evaluation workflow.
6. **Phase 5 — Analytics and review exploration:** deterministic overview, aspect and trend APIs, filtering, and pagination.
7. **Phase 6 — Frontend:** React/TypeScript screens for authentication, workspaces, datasets, dashboard, reviews, and assistant.
8. **Phase 7 — Grounded assistant and exports:** provider abstraction, review evidence retrieval, CSV/PDF exports, and clear response provenance.
9. **Phase 8 — Integration and delivery:** Docker Compose, end-to-end verification, operational documentation, and deployment guidance.

Each phase will be adjusted to match the actual implementation and verified before being marked complete.
