# InsightPulse

InsightPulse is an AI-powered customer feedback intelligence platform under incremental development. It helps analyze review sentiment, aspects, trends, and customer questions. **It has not been deployed.**

## Current implementation

The app includes a versioned FastAPI API, authentication and owner-scoped workspaces, CSV/XLSX intake, Transformer-based English/Hindi/Hinglish sentiment analysis, Spanish lexicon sentiment, aspect/evidence extraction, analytics and review exploration, a cited assistant, and CSV/PDF exports. The assistant uses a local extractive provider by default; an optional OpenAI provider is available.

## Run locally (PowerShell)

From the repository root:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Generate a unique JWT signing key with `python -c "import secrets; print(secrets.token_urlsafe(48))"` and place it on the `INSIGHTPULSE_JWT_SECRET_KEY` line in `.env`. It must be at least 32 characters. `.env` is ignored by Git; do not commit it.

Start the local PostgreSQL database, migrate it, and run the API:

```powershell
docker compose up -d database
python -m alembic upgrade head
python -m uvicorn main:app --reload
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to FastAPI on port `8000`. The Compose database binds only to `127.0.0.1:55480` and stores its data in a named Docker volume. The example credentials are for local development only.

`GET /api/v1/health` checks process health; `GET /api/v1/health/ready` also checks the database. Open `http://127.0.0.1:8000/docs` for the API interface.

The sentiment classifier uses Hugging Face Transformers with `airzipm/sentiment-analysis-muril-v2`. On the first analysis, the model is downloaded and cached locally (a network connection is needed once); the model is around 0.2 billion parameters and runs on CPU by default. Install `requirements-dev.txt` as above, then run analysis. To select a different compatible Hugging Face text-classification model, set `INSIGHTPULSE_SENTIMENT_MODEL` before starting the API. Spanish continues to use the transparent lexicon baseline; aspect mentions/evidence are still extracted separately and should not be confused with Transformer aspect-based sentiment.

The assistant defaults to `INSIGHTPULSE_ASSISTANT_PROVIDER=extractive`, keeping retrieval and answer assembly local. The optional OpenAI provider requires `INSIGHTPULSE_ASSISTANT_PROVIDER=openai` and `INSIGHTPULSE_OPENAI_API_KEY`; retrieved review excerpts and metrics are sent to OpenAI when enabled.

## Verification

From the repository root:

```powershell
python -m pytest tests
python -m alembic check
```

From `frontend/`:

```powershell
npm ci
npm run build
```

## Project docs

- [Project status](PROJECT_STATUS.md)
- [Local operations runbook](docs/operations.md)
- [Deployment readiness guide](docs/deployment.md) (deployment is deferred)
- [Architecture](docs/architecture.md)
- [Database design](docs/database-design.md)
- [API contract](docs/api-contract.md)
