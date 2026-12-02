# InsightPulse

InsightPulse is an AI-powered customer feedback intelligence platform under incremental development. It is intended to help businesses analyze review sentiment, aspects, trends, and customer questions.

## Current implementation

The app includes a versioned FastAPI API, authentication and owner-scoped workspaces, CSV/XLSX intake, deterministic English/Spanish sentiment and aspect analysis, analytics and review exploration, a cited assistant, and CSV/PDF exports. The assistant uses a local extractive provider by default.

## Run the API

From the project directory, activate the included virtual environment and install the declared dependencies:

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
docker compose up -d database
python -m alembic upgrade head
python -m uvicorn main:app --reload
```

In a second terminal, start the React frontend:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` requests to FastAPI on port `8000`. If the frontend calls a separately hosted API, set `VITE_API_BASE_URL` and add the frontend origin to `INSIGHTPULSE_CORS_ORIGINS` in the backend `.env`.

The assistant defaults to `INSIGHTPULSE_ASSISTANT_PROVIDER=extractive`, which keeps retrieval and answer generation local. To use the optional OpenAI Responses API provider, set `INSIGHTPULSE_ASSISTANT_PROVIDER=openai`, `INSIGHTPULSE_OPENAI_API_KEY`, and optionally `INSIGHTPULSE_OPENAI_MODEL`. When enabled, retrieved review excerpts and relevant metrics are sent to OpenAI to generate an answer; do not enable this provider for data you are not permitted to share externally. The API request disables response storage.

The Compose file starts a local PostgreSQL database bound only to `127.0.0.1:55480`; its data persists in a named Docker volume. Before using registration or login, set a unique `INSIGHTPULSE_JWT_SECRET_KEY` of at least 32 characters in `.env`. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. The example database credentials are for local development. Apply schema migrations with `python -m alembic upgrade head`. Open `http://127.0.0.1:8000/api/v1/health` for process health and `http://127.0.0.1:8000/docs` for the API interface. Health does not check PostgreSQL connectivity. Stop the database with `docker compose down` (the named data volume is retained).

For the automated tests, install development dependencies and run Pytest:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest tests
```

## Development status

See [PROJECT_STATUS.md](PROJECT_STATUS.md) for the phase plan, current evidence, known environment constraints, and next task. See [docs/architecture.md](docs/architecture.md), [docs/database-design.md](docs/database-design.md), and [docs/api-contract.md](docs/api-contract.md) for the architecture, current schema, and implemented API contract.
