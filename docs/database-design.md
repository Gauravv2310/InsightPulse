# Database design

## Engine and migrations

PostgreSQL is the target database. `compose.yaml` provides a local database container bound to loopback; `INSIGHTPULSE_DATABASE_URL` selects the SQLAlchemy URL, and `.env.example` shows the local connection settings. SQLAlchemy models define metadata, and Alembic migration files version schema changes. The API does not create tables on startup. Apply schema changes explicitly with `python -m alembic upgrade head`.

The migrations were first exercised against SQLite, then applied to a live PostgreSQL 17 container through Compose. Alembic's schema check reported no drift, and SQLAlchemy connected to the migrated database. SQLite remains useful for isolated model tests; PostgreSQL is the target runtime.

## Entities and relationships

- `users` owns `workspaces`; email is unique. Password storage is represented by `password_hash`, never a plaintext password.
- `workspaces` owns `datasets` and conversations. Child datasets and workspace conversations cascade when their parent is removed.
- `datasets` holds file metadata and status. It owns reviews and analysis jobs.
- `reviews` stores original and normalized text, optional rating/date/product/language. Duplicate review rows are allowed because repeated source records must remain auditable.
- `analysis_jobs` stores queue state, bounded progress counts, and start/completion timestamps.
- `sentiment_results` is one-to-one with a review; `aspect_results` allows multiple aspect predictions per review.
- `conversations` belong to a workspace and user; optional dataset references become null if a dataset is removed. Messages belong to one conversation.

UUID primary keys support opaque identifiers across API boundaries. Check constraints enforce allowed statuses/roles/sentiments, bounded confidence and rating values, and valid job progress. Indexes support owner/workspace lookup, dataset/date review scans, job history, aspect filtering, and conversation message history.

Workspace isolation is not guaranteed by foreign keys alone. API queries for workspaces and datasets check the authenticated user's ownership. Continue applying the same owner-scoping rule to reviews, conversations, analytics, and exports in later phases.

## Migration workflow

1. Update SQLAlchemy models.
2. Generate a revision with `python -m alembic revision --autogenerate -m "describe schema change"`.
3. Review the generated migration before applying it.
4. Apply with `python -m alembic upgrade head`.
5. Roll back one revision with `python -m alembic downgrade -1` only when appropriate for the local database.
