# InsightPulse project status

## Current status

**Phase 8 is complete for local integration and delivery preparation. Deployment is intentionally deferred.** The project is a working local application with an operational runbook and a deployment readiness guide for a future release.

## Phase summary

| Phase | Outcome |
| --- | --- |
| 0 | Repository foundation, setup documentation, health endpoint, tests |
| 1 | Modular FastAPI backend, settings, SQLAlchemy models, Alembic migrations, PostgreSQL |
| 2 | Registration/login, Argon2id password hashing, JWTs, owner-scoped workspaces |
| 3 | CSV/XLSX intake, mapping, validation, review import, labeled demo data |
| 4 | Transformer English/Hindi/Hinglish sentiment, Spanish lexicon, aspect extraction, jobs and evaluation smoke set |
| 5 | Workspace analytics, trends, filters, review exploration |
| 6 | React/TypeScript application and Vite API proxy |
| 7 | Cited assistant, persisted provenance, CSV and PDF exports |
| 8 | Integration checks, operations runbook, deployment readiness guide; no deployment |

## Phase 8 evidence

- Backend suite: **19 passed**.
- Frontend TypeScript check and Vite production build: **passed**.
- PostgreSQL Compose service: **healthy** on local port `55480`.
- Alembic schema check: **no new upgrade operations detected**.
- Live HTTP checks returned 200 for API liveness, database readiness, OpenAPI, and the local frontend.
- Added an isolated end-to-end API test for account setup, dataset import/analysis, analytics/reviews, cited assistant response, and CSV/PDF exports.
- Added `/api/v1/health/ready` so operations can distinguish API process liveness from database availability.
- Added [operations runbook](docs/operations.md) and [deployment readiness guide](docs/deployment.md).
- Updated [architecture](docs/architecture.md), [API contract](docs/api-contract.md), and [README](README.md) to match the implemented features and state that hosting is deferred.

## Current limitations

- English/Hindi/Hinglish sentiment uses a community-provided pretrained Transformer; Spanish uses a deterministic lexicon. The model is not validated against this project's own labeled review set. Aspect sentiment still uses lightweight lexicon rules. Confidence is not calibrated, and the 15-example evaluation set is only a smoke check.
- PyTorch/Transformers and a one-time model download are required before the first English/Hindi/Hinglish analysis; first use needs internet access and additional disk space.
- The default assistant is local and extractive. Optional OpenAI mode sends retrieved review excerpts and metrics to OpenAI; it has not been live-verified with an API key.
- Analysis runs synchronously in the API process; there is no background worker.
- Uploaded files use local filesystem storage under `uploads/`; production object storage is not implemented.
- Backups are not automated, and restore has not been rehearsed.
- Verification covered backend route tests, live local HTTP health probes, PostgreSQL migrations, and a production frontend build. A browser-driven end-to-end suite and hosted staging verification are not configured.
- `compose.yaml` starts only PostgreSQL. There is no API container, hosting provider, production environment, CI/CD deployment pipeline, or live deployment.

## Local environment

- Project-local Git repository is rooted at this folder; the configured branch is `master`.
- `.env` is local-only and ignored by Git. Generate a unique `INSIGHTPULSE_JWT_SECRET_KEY` (at least 32 characters) before registration/login.
- Compose PostgreSQL is bound to `127.0.0.1:55480`; its named volume persists across `docker compose down`.
- The API liveness endpoint is `/api/v1/health`. `/api/v1/health/ready` checks PostgreSQL as well.

## Run locally

See [README.md](README.md) for the quick start and [docs/operations.md](docs/operations.md) for setup, checks, troubleshooting, storage, and shutdown steps.
