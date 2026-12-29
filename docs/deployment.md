# Deployment readiness guide

**Deployment is intentionally deferred.** This guide records what must be decided and prepared before a hosted release; it does not provision infrastructure or publish the app.

## Current deployment boundary

- `compose.yaml` runs PostgreSQL for local development only. It does not containerize or deploy the API or frontend.
- No hosting provider, production domain, CI/CD pipeline, TLS termination, or production secrets store has been selected or configured.
- The current upload store is a local filesystem path. It needs durable, access-controlled storage and a backup plan for multi-instance hosting.
- Dataset analysis executes synchronously in the API process. Larger workloads need a background job system before scaling worker load independently.
- The assistant uses local Ollama on the FastAPI host. See the README for configuration and fallback behavior.

## Release preparation checklist

1. **Choose the hosting model.** Select a supported Python API runtime, static frontend host or web server, managed PostgreSQL service, and a durable upload store. Keep the database private to the application network.
2. **Set production configuration.** Inject a unique high-entropy `INSIGHTPULSE_JWT_SECRET_KEY`, a production `INSIGHTPULSE_DATABASE_URL`, exact `INSIGHTPULSE_CORS_ORIGINS`, upload limits/path, and any optional assistant provider settings through the host's secret/configuration manager. Do not use the Compose example password or commit `.env`.
3. **Build the frontend.** From `frontend/`, run `npm ci` and `npm run build`; publish the generated `dist/` directory behind HTTPS. Configure `VITE_API_BASE_URL` at build time if the API is not served under the same origin's `/api/v1` path.
4. **Run the API without development reload.** Start the ASGI app with a production process configuration, for example `uvicorn main:app --host 0.0.0.0 --port 8000` behind a TLS-terminating reverse proxy or managed ingress. Tune process count and timeouts for the selected platform.
5. **Apply schema changes as a release step.** Back up the database, run `python -m alembic upgrade head` using the production configuration, verify `python -m alembic check`, then start or roll out the API version compatible with that schema.
6. **Configure health probes.** Use `/api/v1/health` for process liveness and `/api/v1/health/ready` for readiness including a database query. Restrict other operational endpoints according to the host's network policy.
7. **Protect and recover data.** Back up PostgreSQL and uploaded files, retain backups outside the application host, set retention/access policies, and rehearse restoration before accepting important customer data.
8. **Review security and privacy.** Require HTTPS, restrict ingress, rotate secrets, decide account lifecycle/rate-limit policies, review upload retention and deletion, and explicitly approve any external assistant provider data transfer.
9. **Observe the service.** Centralize API/database logs, monitor errors, latency, database capacity, disk/object-store use, and backup success. Define alert thresholds and an incident owner.
10. **Run release verification.** Execute `python -m pytest tests`, `npm run build`, migration checks, and a browser-level smoke path covering registration/login, workspace creation, dataset import, analysis, dashboard/reviews, assistant citations, and CSV/PDF download against a staging environment.

## Not yet implemented

There is no production API container image, hosted database, object storage adapter, background worker, automated backup/restore job, CI deployment workflow, or staging environment in this repository. Select and implement only the pieces required by the chosen hosting platform before calling the service production-ready.

