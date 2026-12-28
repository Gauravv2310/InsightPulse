# InsightPulse

InsightPulse is an AI-powered customer feedback intelligence platform under incremental development. It helps analyze review sentiment, aspects, trends, and customer questions. **It has not been deployed.**

## Current implementation

The app includes a versioned FastAPI API, authentication and owner-scoped workspaces, CSV/XLSX intake, Transformer-based English/Hindi/Hinglish sentiment analysis, Spanish lexicon sentiment, aspect/evidence extraction, analytics and review exploration, a cited assistant, and CSV/PDF exports. The assistant uses local Ollama with an evidence-only fallback.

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

## Local feedback action plans

Install [Ollama](https://ollama.com/download) on the machine running FastAPI. Start the desktop app or run `ollama serve`. In another terminal run `ollama pull mistral` once. To disable Ollama cloud features, set `OLLAMA_NO_CLOUD=1` for the Ollama process before launch.

For existing installations update the following lines in `.env` and restart FastAPI. Remove any legacy provider key. The example uses Mistral. You can substitute an installed local model from `ollama list` that supports structured output.

```dotenv
INSIGHTPULSE_ASSISTANT_PROVIDER=ollama
INSIGHTPULSE_OLLAMA_MODEL=mistral
INSIGHTPULSE_OLLAMA_PORT=11434
INSIGHTPULSE_OLLAMA_TIMEOUT=120
```

1. Open **Datasets**, upload a CSV or XLSX, map the review column, validate and import.
2. Click **Analyze**. The overview opens on that dataset. Compare recurring phrases by sentiment, then click **Ask about these reviews**. You can also click **Action plan** beside any analyzed dataset.
3. Click **Generate action plan**. Check the suggestions against the cited examples. **Copy answer** includes the action list. Reopen the conversation to see the saved result.
4. For a narrower follow-up, try “Suggest fixes for negative delivery reviews”. Start a new conversation to change datasets.

On a CPU with limited resources, try a smaller model and set `INSIGHTPULSE_OLLAMA_THREADS=2` in `.env`. By default Ollama selects the thread count.

To try two different businesses, upload `examples/restaurant.csv` and `examples/software.csv` separately. In each dataset ask “Which part of my business should I improve first?” Compare the numbered evidence. The example files are never loaded automatically.

### How dataset-specific answers work

The overview counts each word or adjacent word pair once per analyzed review and ranks repeated phrases by how specific they are to each sentiment. Phrases found in fewer than two reviews are omitted. A phrase in a negative review is a signal to inspect, not proof that every part of that review was negative. These are literal matches, so synonyms can appear separately.

The assistant uses the selected reviews, independent of the legacy aspect tags. It sends the question, recent question context, scoped aggregates and up to eight distinct excerpts to local Ollama. Each proposed change needs a valid source number, wording shared with that source and a metric to track. The wording check catches some unrelated answers but cannot guarantee factual accuracy. Verify the cited examples before acting.

When Ollama is unavailable or returns no valid action, the answer shows measured counts and examples without generating advice. Set `INSIGHTPULSE_ASSISTANT_PROVIDER=extractive` for evidence only. Prior conversations keep their original answers. Start a new conversation to change datasets.

If the sentiment model cannot load, English analysis uses the built-in lexicon. Check the CSV model column for `insightpulse-en-lexicon`. Hindi needs the model. Restore the model, restart FastAPI and re-analyze to retry.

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
