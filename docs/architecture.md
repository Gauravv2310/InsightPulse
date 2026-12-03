# InsightPulse architecture

## Current state

InsightPulse is a modular monolith with a React/TypeScript frontend, a versioned FastAPI API, SQLAlchemy/Alembic persistence, and PostgreSQL. It supports account authentication, owner-scoped workspaces, CSV/XLSX intake, Transformer-based English/Hindi/Hinglish sentiment, Spanish lexicon sentiment, lightweight aspect/evidence extraction, analytics and review exploration, a cited assistant, and CSV/PDF exports. The assistant uses local extractive responses by default and has an optional OpenAI provider.

The local Compose file provides PostgreSQL only. Dataset analysis runs synchronously in the API process, and uploaded source files use local filesystem storage. There is no hosted deployment or background worker yet.

## Target architecture

The modular monolith is the initial architecture. A Redis/Celery worker and a separately packaged ML engine remain possible future improvements if workload requires them; they are not current runtime components.

```text
React client -> FastAPI API -> application services -> PostgreSQL
                                      |                -> analytics queries
                                      -> Hugging Face Transformers sentiment model
                                      -> assistant provider adapter
```

## Data and trust boundaries

- Every workspace, dataset, review, conversation, and export request must enforce ownership.
- Analytics counts and aggregates are computed deterministically; a language model may explain findings but must not invent exact metrics.
- Assistant answers cite retrieved review evidence and record provenance. Local extractive mode is the default.
- When OpenAI mode is configured, retrieved review excerpts and metrics are sent to the external provider.
- Uploaded files and secrets stay outside source control. `.gitignore` excludes local environment files, uploads, and generated frontend build output.

## Implementation phases

| Phase | Scope | Status |
| --- | --- | --- |
| 0 | Repository foundation, run instructions, health endpoint | Complete |
| 1 | Backend structure, settings, database models, migrations, versioned API | Complete |
| 2 | Identity, password hashing, JWT, workspace authorization | Complete |
| 3 | Dataset upload, validation, import, demo data | Complete |
| 4 | Transformer sentiment for English/Hindi/Hinglish, Spanish lexicon, aspect extraction and evaluation workflow | Complete as a first ML integration; needs project-specific validation |
| 5 | Analytics, trends, review search and filters | Complete |
| 6 | React/TypeScript application screens | Complete |
| 7 | Grounded assistant, provenance, CSV/PDF exports | Complete |
| 8 | Integration verification, operations documentation, deployment readiness guidance | Complete for local delivery preparation; deployment deferred |
