# InsightPulse

InsightPulse is planned as an AI-powered customer feedback intelligence platform. It will help businesses analyze review sentiment, aspects, trends, and customer questions.

## Current implementation

The repository currently contains a minimal FastAPI application with API metadata and a process health endpoint. Authentication, persistence, dataset processing, machine learning, dashboards, and reports are not implemented yet.

## Run the API

From the project directory, activate the included virtual environment and install the declared dependencies:

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/health` for the health response and `http://127.0.0.1:8000/docs` for the generated OpenAPI interface.

For the automated tests, install development dependencies and run Pytest:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest tests
```

## Development status

See [PROJECT_STATUS.md](PROJECT_STATUS.md) for the phase plan, current evidence, known environment constraints, and next task. See [docs/architecture.md](docs/architecture.md) for the intended modular-monolith design and the boundary between planned architecture and current implementation.
