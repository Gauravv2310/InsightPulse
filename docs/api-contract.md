# API contract (implemented routes)

The API is versioned under `/api/v1`. FastAPI generates the complete OpenAPI document at `/openapi.json` and the interactive API page at `/docs`.

## `GET /api/v1/health`

Returns process liveness. This endpoint intentionally does not open a database connection, so a successful response does not imply PostgreSQL is available.

**200 response**

```json
{"status": "ok"}
```

No authentication is required. No request body or query parameters are accepted.

## `GET /api/v1/health/ready`

Checks that the configured database responds to a simple query. Returns HTTP 503 with `{"detail":"Database is unavailable"}` when the database cannot be reached. This endpoint does not expose connection details.

**200 response**

```json
{"status": "ready", "database": "ok"}
```

No authentication is required. No request body or query parameters are accepted.

## Authentication

All authentication routes require `INSIGHTPULSE_JWT_SECRET_KEY` to be set to a unique value of at least 32 characters. Passwords must be 12–128 characters and are stored as Argon2id hashes. Access tokens use HS256, expire after the configured number of minutes, and must be sent as `Authorization: Bearer <token>`.

### `POST /api/v1/auth/register`

Accepts `{ "name": "Ada", "email": "ada@example.com", "password": "at least 12 characters" }`. Returns `201` with public user fields only. Email is normalized to lowercase; duplicate email returns `409`.

### `POST /api/v1/auth/login`

Accepts `{ "email": "ada@example.com", "password": "..." }`. Returns `200` with `{ "access_token": "...", "token_type": "bearer", "expires_in": 1800 }`. Incorrect email/password returns the same `401` response.

### `GET /api/v1/auth/me`

Requires a valid bearer token. Returns the authenticated user's ID, name, email, and creation time. Invalid or expired tokens return `401`.

## Workspaces

All workspace routes require a valid bearer token. Users can only list and access workspaces they own. A workspace owned by someone else returns `404`.

- `POST /api/v1/workspaces` — create `{ "name": "Customer reviews", "description": "Optional" }`; returns `201`.
- `GET /api/v1/workspaces` — list only the current user's workspaces.
- `GET /api/v1/workspaces/{workspace_id}` — fetch one owned workspace.
- `PATCH /api/v1/workspaces/{workspace_id}` — update supplied `name` and/or `description` fields.
- `DELETE /api/v1/workspaces/{workspace_id}` — delete an owned workspace; returns `204`.

If authentication is not configured, authentication and workspace endpoints return `503`. Set `INSIGHTPULSE_JWT_SECRET_KEY` in `.env` before trying them.

## Dataset intake

All dataset routes require a bearer token and check that the caller owns the containing workspace. CSV files must be UTF-8 (UTF-8 BOM is accepted); XLSX uploads read the first worksheet. Default limits are 10 MB per upload, 10,000 data rows, and 100 columns. Uploaded files are stored locally under `INSIGHTPULSE_UPLOAD_DIR` with generated filenames.

- `POST /api/v1/workspaces/{workspace_id}/datasets` — multipart form field `file`; returns dataset metadata, headers, up to five preview rows, and suggested mappings. Only `.csv` and `.xlsx` are accepted.
- `GET /api/v1/workspaces/{workspace_id}/datasets` — list datasets in a workspace owned by the caller.
- `GET /api/v1/datasets/{dataset_id}/preview` — preview an uploaded dataset the caller owns.
- `POST /api/v1/datasets/{dataset_id}/import` — JSON mapping with required `review_text` and optional `rating`, `review_date`, `product_identifier`, and `language`; validates every row before importing any. Invalid rows return `422` with row/field errors. A dataset can only be imported once.
- `POST /api/v1/workspaces/{workspace_id}/datasets/demo` — create one deterministic eight-row synthetic dataset, clearly marked as illustrative rather than customer or model-evaluation data.

Ratings must be numeric values from 0 to 5. Dates must be ISO `YYYY-MM-DD` (Excel date cells are accepted). Review text cannot be blank. Duplicate review rows are retained as supplied.

## Analysis

Overall sentiment uses the Hugging Face Transformers model `airzipm/sentiment-analysis-muril-v2` for English, Hindi, and Hinglish; Spanish continues to use the existing deterministic lexicon. Transformer confidence is the model's output score and is not calibrated. Aspect mentions and evidence are extracted separately with lightweight rules, so aspect polarity is not Transformer-based. The first analysis downloads the model and requires internet access. Unsupported languages are stored as `unknown`. The model is community-provided and its card reports lower expected accuracy for Hindi/Hinglish than English; evaluate against labeled project-domain reviews before making quality claims.

- `POST /api/v1/datasets/{dataset_id}/analysis` — analyze an owned dataset containing imported reviews; returns a persisted job record. This baseline runs synchronously in the API process. Re-running replaces the previous review-level predictions for that dataset.
- `GET /api/v1/analysis/jobs/{job_id}` — read job state and progress; job access is owner-scoped through its dataset's workspace.
- `GET /api/v1/datasets/{dataset_id}/analysis-results?limit=50&offset=0` — page through stored review sentiment and aspect results (limit 1–100).
- `GET /api/v1/analysis/evaluation` — evaluate against a separate fixed set of 15 labeled smoke-check examples. Returns overall and per-language counts/accuracy and explicitly marks the report as evaluation-only. The examples are never saved as customer reviews.

Jobs use `queued`, `running`, `completed`, or `failed` states and store processed/total counts, progress, and timestamps. Analysis results record model name and version. This small evaluation set is not representative production accuracy; replace or expand it with a properly labeled, reviewed benchmark before making quality claims.

## Analytics and review exploration

These routes require a bearer token. Workspace and optional dataset filters are checked against the authenticated user's ownership. Metrics are deterministic aggregates of stored reviews and Phase 4 predictions; they do not call an LLM.

- `GET /api/v1/workspaces/{workspace_id}/analytics/overview[?dataset_id=...]` — dataset count, review/analyzed/unanalyzed totals, average rating, and sentiment counts/percentages. Percentages use analyzed reviews as the denominator.
- `GET /api/v1/workspaces/{workspace_id}/analytics/aspects[?dataset_id=...]` — aspect mention totals and counts by aspect sentiment.
- `GET /api/v1/workspaces/{workspace_id}/analytics/trends?granularity=day|week|month[&dataset_id=...&date_from=YYYY-MM-DD&date_to=YYYY-MM-DD]` — date buckets with sentiment totals plus separate analyzed/unanalyzed counts. Reviews without a date are omitted.
- `GET /api/v1/workspaces/{workspace_id}/reviews` — search with `q`; filter by `dataset_id`, overall `sentiment`, `aspect` and optional `aspect_sentiment`, `rating_min`/`rating_max`, `language`, and `date_from`/`date_to`; sort by `newest`, `oldest`, `rating_high`, or `rating_low`. Pagination uses `page` (1-based) and `page_size` (1–100; default 25). Response includes total count and page count.

Reviews without a sentiment result remain visible in review exploration with null sentiment/confidence. They count as unanalyzed in overview and trends, rather than being confused with a model prediction of `unknown`.

## Grounded assistant and exports

All routes below require bearer authentication and verify workspace ownership. Conversation messages retain citation/provider provenance so prior answers can be inspected later.

- `POST /api/v1/workspaces/{workspace_id}/assistant/conversations` â€” create a conversation, optionally scoped to an owned `dataset_id`.
- `GET /api/v1/workspaces/{workspace_id}/assistant/conversations` â€” list the caller's conversations in that workspace.
- `GET /api/v1/workspaces/{workspace_id}/assistant/conversations/{conversation_id}` â€” read a conversation and its messages.
- `POST /api/v1/workspaces/{workspace_id}/assistant/conversations/{conversation_id}/messages` â€” ask a question; response includes the user and assistant messages, citations, and provenance. Retrieved content is restricted to the selected workspace/dataset. When there is no relevant evidence, the local provider says so instead of inventing a claim.
- `GET /api/v1/workspaces/{workspace_id}/exports/reviews.csv[?dataset_id=...]` â€” download review, analysis, and aspect data. Spreadsheet formula-leading cells are escaped.
- `GET /api/v1/workspaces/{workspace_id}/exports/reviews.pdf[?dataset_id=...]` â€” download a report with aggregate metrics, aspect summaries, up to 30 review evidence examples, and methodology/provenance notes.

The assistant defaults to the deterministic local extractive provider. If `INSIGHTPULSE_ASSISTANT_PROVIDER=openai` is configured, retrieved review excerpts and related metrics are sent to the configured OpenAI Responses API model; the request sets `store=false`. Configure this only when that data transfer is acceptable. The optional provider was not exercised without a user API key. See [OpenAI Responses API](https://platform.openai.com/docs/api-reference/responses) for the provider endpoint contract.

## Browser frontend

The React/TypeScript client is in `frontend/`. During local development, Vite proxies `/api` to FastAPI at `http://127.0.0.1:8000`, so a separate browser CORS setup is not needed. If the frontend calls a separately hosted API directly, list its origin in `INSIGHTPULSE_CORS_ORIGINS`.
