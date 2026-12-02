# InsightPulse architecture

## Current state

The project has a FastAPI backend and a React/TypeScript frontend in `frontend/`. The API includes authentication, owner-scoped workspaces, dataset intake, deterministic baseline analysis, workspace analytics, and review exploration. The frontend connects those features through the versioned API. Analysis still runs synchronously; background workers and grounded assistant interaction remain future work.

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

1. **Phase 0 — Repository foundation:** establish the app entry point, local run instructions, architecture record, and progress tracking. Complete.
2. **Phase 1 — Backend foundation:** settings, structured package layout, database session, SQLAlchemy models, Alembic, and API versioning. Complete; migrations and connectivity were verified against PostgreSQL.
3. **Phase 2 — Identity and workspaces:** registration, login, password hashing, JWT, workspace ownership, and authorization tests.
4. **Phase 3 — Dataset intake:** CSV/XLSX upload, preview, column mapping, all-or-nothing row validation/import, and clearly labeled synthetic demo data. Complete.
5. **Phase 4 — Analysis pipeline:** language-aware sentiment and aspect analysis, job state, and a separately labeled evaluation workflow. Complete as a deterministic baseline.
6. **Phase 5 — Analytics and review exploration:** deterministic overview, aspect and trend APIs, filtering, and pagination. Complete.
7. **Phase 6 — Frontend:** React/TypeScript screens for authentication, workspaces, datasets, dashboard, reviews, and an assistant entry point. Complete; assistant interaction itself is Phase 7.
8. **Phase 7 — Grounded assistant and exports:** provider abstraction, review evidence retrieval, CSV/PDF exports, and clear response provenance.
9. **Phase 8 — Integration and delivery:** Docker Compose, end-to-end verification, operational documentation, and deployment guidance.

Each phase will be adjusted to match the actual implementation and verified before being marked complete.
