# InsightPulse project status

## Current phase

**Phase 7 - Grounded assistant and exports** (complete; optional OpenAI provider needs credentials for live verification).

## Repository assessment

- Starting code: `main.py` was a bare FastAPI app; Phase 0 added docs, health route, and tests.
- Local environment: Windows workspace with Python 3.13.5. FastAPI, Uvicorn, SQLAlchemy, Alembic, Psycopg, Pydantic Settings, HTTPX, and Pytest are installed in the project `venv`.
- Git boundary: this project has its own Git repository at the project root. Git status is scoped to InsightPulse files; the parent repository under `C:/Users/Gaurav` remains untouched.
- Database tooling: Docker Desktop and Compose are installed. The project PostgreSQL 17 container runs on loopback port `55480`; the existing local PostgreSQL service occupies port `5432` and Windows excludes `55432`.

## Completed and verified

- [x] Inspected the existing app and directory contents.
- [x] Recorded the target modular-monolith architecture and incremental phases.
- [x] Added `/health` and API metadata to the FastAPI app.
- [x] Added minimal API runtime dependencies and a Python-focused `.gitignore`.
- [x] Added setup instructions and a project status record.
- [x] Installed runtime dependencies into the project virtual environment.
- [x] Started Uvicorn and verified `/health` returned `{"status":"ok"}` with HTTP 200.
- [x] Verified `/openapi.json` reported the InsightPulse API title and included `/health`.
- [x] Added an automated health endpoint test and development dependency manifest.
- [x] Ran the Phase 0 test suite successfully (`1 passed`).
- [x] Created modular app package, environment-backed settings, and a `/api/v1` route aggregator.
- [x] Added SQLAlchemy 2 typed models for the core entities with constraints, indexes, and foreign-key deletion rules.
- [x] Added Alembic configuration and versioned migrations for all nine tables, including analysis-job timing fields.
- [x] Applied the migration to a fresh SQLite verification database and confirmed Alembic reports no schema drift.
- [x] Generated the migration SQL using Alembic's PostgreSQL dialect in offline mode (SQL generation only; no PostgreSQL server was available to execute it).
- [x] Added a local PostgreSQL Compose service with persistent storage and a readiness check.
- [x] Validated the Compose file with `docker compose config`.
- [x] Started the PostgreSQL container and confirmed it became healthy.
- [x] Applied both Alembic revisions to PostgreSQL and confirmed `alembic check` reports no schema drift.
- [x] Verified SQLAlchemy connects to the `insightpulse` database and PostgreSQL contains the nine project tables plus `alembic_version`.
- [x] Inserted a temporary user â†’ workspace â†’ dataset â†’ review chain through SQLAlchemy and rolled the transaction back.
- [x] Verified `/api/v1/health` and `/openapi.json` through a running Uvicorn process.
- [x] Ran backend tests successfully (`2 passed`).
- [x] Added normalized-email registration with Argon2id password hashing and duplicate-account protection.
- [x] Added login with generic credential errors and timing equalization for unknown emails.
- [x] Added signed, expiring HS256 bearer tokens and a current-user endpoint that omits password hashes.
- [x] Added authenticated workspace create/list/read/update/delete with owner-scoped queries.
- [x] Added HTTP tests for authentication failures and cross-user workspace isolation (`5 passed`).
- [x] Added authenticated CSV/XLSX uploads with generated storage names and byte/row/column limits.
- [x] Added dataset preview, suggested column mappings, full-file validation, and all-or-nothing review import.
- [x] Added row-level validation errors and duplicate-import protection.
- [x] Added deterministic synthetic demo reviews explicitly labeled as illustrative, not customer or evaluation data.
- [x] Added tests for CSV import, XLSX validation, demo labeling, and cross-user dataset isolation (`8 passed`).
- [x] Added a reusable deterministic English/Spanish lexicon baseline for overall sentiment, negation, and six review aspects.
- [x] Added owner-scoped analysis jobs with status, progress, timestamps, model version, and persisted sentiment/aspect results.
- [x] Added paginated review analysis results and a separate fixed 12-example evaluation-only workflow.
- [x] Verified unsupported declared languages return `unknown` and do not get scored with another language's lexicon.
- [x] Ran the complete backend test suite after Phase 4 (`11 passed`).
- [x] Added owner-scoped workspace overview metrics with dataset filtering, analyzed/unanalyzed totals, sentiment distribution, and average rating.
- [x] Added aspect sentiment summaries and day/week/month review trends with date-range filters.
- [x] Added review search, sentiment/aspect/rating/language/date filters, sorting, and page-based pagination.
- [x] Kept missing analysis separate from predicted `unknown` sentiment in overview and trend metrics.
- [x] Added tests for aggregate accuracy, aspect/trend grouping, combined filters, pagination, and workspace/dataset isolation (`13 passed`).
- [x] Added a React 18 and TypeScript frontend with Vite and a local `/api` development proxy.
- [x] Added login/registration, workspace creation and switching, dataset upload/mapping/import, synthetic demo flow, and analysis actions.
- [x] Added analytics overview charts, sentiment/aspect summaries, trends, and filterable/paginated review exploration.
- [x] Added the assistant screen and review export controls in the frontend.
- [x] Added backend CORS configuration and verified local frontend preflight handling.
- [x] Verified the frontend TypeScript check and production bundle with `npm run build`; backend suite passes (`14 passed`).

- [x] Added workspace/dataset-scoped assistant conversations with retrieved review citations, persisted provenance, deterministic local responses, and an optional OpenAI Responses API provider.
- [x] Added CSV exports with spreadsheet formula-injection escaping and PDF reports with aggregates, source examples, and methodology notes.
- [x] Added assistant and export API/UI support, documenting the optional external data transfer behavior.
- [x] Added the Phase 7 message provenance migration; full suite passes (`16 passed`) and the frontend production build succeeds.

## Pending tasks

- [x] Complete Phase 0 runtime verification and initialize a project-scoped Git root.
- [x] Run migrations and verify connectivity/schema against a live PostgreSQL instance.
- [x] Review the Phase 1 migration results against PostgreSQL.
- [x] Applied the Phase 7 provenance migration to PostgreSQL and verified no schema drift with `alembic check`.
- [ ] Implement Phase 8 integration and delivery tasks in `docs/architecture.md`.

## Technical decisions

- Begin with a modular monolith, not microservices.
- Use PostgreSQL as the target database; SQLite remains useful for isolated model tests.
- Bind the local Compose database to `127.0.0.1:55480` to avoid the existing server on `5432` and Windows excluded port ranges.
- Use `INSIGHTPULSE_`-prefixed environment variables so generic machine variables such as `DEBUG` cannot override app settings.
- Keep analytics deterministic and keep the ML engine callable independently of API routes.
- Treat synthetic demo data and model evaluation data as separate labelled assets.

## Known issues and blockers

- Runtime dependencies are installed in the local project virtual environment; a fresh checkout must install from `requirements.txt`.
- A separate parent repository still exists at the user's home directory. Commands run from this project resolve to the project-local `.git` root.
- Phase 2 tests use an isolated in-memory SQLite database. Phase 2 adds no schema changes; Phase 1 already verified PostgreSQL migrations.
- Phase 3 tests use isolated in-memory SQLite. Upload files are stored locally under `uploads/`; database metadata and imported reviews use the configured database. No migration was needed for this intake flow.
- Phase 4 uses a transparent lexicon baseline, not a trained or production-validated model. Confidence values are heuristic scores. The 12-example evaluation set is only a smoke check, not a representative benchmark.
- Phase 5 analytics are deterministic aggregations over database records and Phase 4 predictions; workspaces with no analysis show separate unanalyzed counts.
- Phase 7 defaults to local extractive answers. The optional OpenAI provider sends retrieved review excerpts and metrics externally when configured; it was not live-tested because no API key was supplied.
- Frontend verification currently covers TypeScript compilation and Vite production build; browser-driven end-to-end tests are not yet configured.
- The analysis endpoint currently runs synchronously in the API process. It records job progress and supports status lookup, but a background worker is future scalability work. Phase 4 required no schema migration.
- CSV uploads must be UTF-8 (a BOM is accepted); XLSX import reads the first worksheet. Default limits are 10 MB, 10,000 data rows, and 100 columns.
- Set a unique `INSIGHTPULSE_JWT_SECRET_KEY` with at least 32 characters in `.env`; auth endpoints return HTTP 503 until configured.
- The local PostgreSQL service on port `5432` remains untouched; development uses the project-owned Compose container on port `55480`.
- The PostgreSQL Compose container is running and can be stopped with `docker compose down`; its named data volume is retained.

## Commands

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
docker compose up -d database
python -m alembic upgrade head
python -m uvicorn main:app --reload
```

The example `.env` points to the Compose database at `127.0.0.1:55480`. Then open `http://127.0.0.1:8000/api/v1/health` and `http://127.0.0.1:8000/docs`.

## Next recommended task

Begin Phase 8 according to `docs/architecture.md`: complete end-to-end integration checks, operational documentation, and deployment guidance.
