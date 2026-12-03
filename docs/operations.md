# InsightPulse operations runbook

This runbook covers local development and routine checks. It does not describe a live hosted service; InsightPulse has not been deployed.

## First-time setup (PowerShell)

Run these commands from the repository root:

You need Python, Node.js with npm, and Docker Desktop with Compose available.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Generate a unique signing secret and put it on the `INSIGHTPULSE_JWT_SECRET_KEY` line in `.env`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
notepad .env
```

The key must be at least 32 characters. Keep `.env` private; Git ignores it. If the API is already running when `.env` changes, stop and restart the API so it reads the new settings. Existing user passwords are stored as hashes; a JWT key change invalidates existing access tokens.

## Start the local stack

In a backend terminal at the repository root:

```powershell
.\venv\Scripts\Activate.ps1
docker compose up -d database
docker compose ps
python -m alembic upgrade head
python -m uvicorn main:app --reload
```

In another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to the API at `http://127.0.0.1:8000`.

## Health and verification

- `GET http://127.0.0.1:8000/api/v1/health` checks that the API process responds. It does not use the database.
- `GET http://127.0.0.1:8000/api/v1/health/ready` checks that the API can execute a database query. It returns HTTP 503 when the database is unavailable.
- `http://127.0.0.1:8000/docs` shows the API's generated OpenAPI documentation.
- `docker compose ps` shows the PostgreSQL container and its health-check state.

Run the automated checks from the repository root:

```powershell
.\venv\Scripts\Activate.ps1
python -m pytest tests
python -m alembic check
```

Run the frontend type-check and production bundle from `frontend/`:

```powershell
npm ci
npm run build
```

## Data, logs, and shutdown

- The PostgreSQL data lives in the Compose named volume `insightpulse_postgres_data`.
- Uploaded source files live under the configured `INSIGHTPULSE_UPLOAD_DIR` (default `uploads/`) on the API host. Database backups alone do not back up uploaded files; protect both consistently.
- The project does not currently automate backups or test a restore. Before using valuable data, establish a backup schedule and perform a restore rehearsal.
- API logs appear in the terminal running Uvicorn. PostgreSQL container output is available through `docker compose logs database`.
- Stop the API and frontend with Ctrl+C in their terminals, then stop PostgreSQL with `docker compose down`. This keeps the named database volume. `docker compose down -v` deletes that volume and its database contents.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Login/register says authentication is not configured | Ensure `.env` has a unique `INSIGHTPULSE_JWT_SECRET_KEY` of 32+ characters and restart Uvicorn. |
| API cannot connect to PostgreSQL | Check `docker compose ps`, the database health status, and `INSIGHTPULSE_DATABASE_URL` (default port `55480`). |
| Migration reports pending revisions | Run `python -m alembic upgrade head`, then `python -m alembic check`. |
| Browser reports a network/CORS error | For local development use the Vite proxy and keep the frontend on port `5173`; for a separate origin, list its exact URL in `INSIGHTPULSE_CORS_ORIGINS`. |
| Assistant uses local answers | This is the default. The OpenAI provider requires `INSIGHTPULSE_ASSISTANT_PROVIDER=openai` and an API key; retrieved review excerpts and metrics are then sent to OpenAI. |
| Uploaded file preview/import fails | Use a UTF-8 CSV (UTF-8 BOM accepted) or an XLSX whose data is on the first worksheet, within configured row and byte limits. |

