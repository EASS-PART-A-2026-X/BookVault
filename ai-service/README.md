# Book Vault AI service

FastAPI + [Pydantic AI](https://ai.pydantic.dev). It turns a reader's question in plain
English into a typed search over their own vault. It never touches the database: it calls
the Book Vault backend with the reader's own session cookie, so login and privacy rules
stay in one place. Only the backend calls this service (`POST /ai/search` in
[`book-vault/app/ai.py`](../book-vault/app/ai.py)), and it validates every answer again.

```bash
uv sync
uv run uvicorn app.main:app --reload --port 8100   # http://localhost:8100/health
uv run pytest -v --cov=app                         # no API key: TestModel / FunctionModel
uv run ruff check . && uv run ruff format --check .
```

## `POST /search`

```http
POST /search            Cookie: bv_session=<the reader's session>
{"question": "unread fantasy with found family"}
```

```json
{
  "plan": {"genre": "Fantasy", "read_status": "unread", "min_rating": null,
           "trope": "found family", "book_type": null, "series": null, "text": null,
           "explanation": "Unread fantasy books tagged found family."},
  "books": [{"id": 3, "title": "Legends & Lattes", "author": "Travis Baldree", "...": "..."}]
}
```

How it works ([app/agent.py](app/agent.py)):

1. The agent's `output_type` is `SearchPlan`, so the model must answer with typed
   filters. Pydantic validates them: genre from the backend's enum, rating 1–5. An
   invalid answer goes back to the model to fix (up to 2 retries).
2. The tools `list_my_tropes` and `list_my_series` read the reader's real tropes and
   series names from the backend.
3. An output validator snaps the trope and the series to the reader's spelling
   ("Found-Family" becomes "found family", "the dune series" becomes "Dune"). If one isn't
   theirs, it sends it back to the model (`ModelRetry`) with the list to choose from.
4. The service runs the plan as
   `GET /books?genre=…&is_read=…&min_rating=…&trope=…&book_type=…&series=…` with the reader's cookie, then matches `text` against title and author.

Each run is capped at 5 model requests (`UsageLimits`) and at `AI_TIMEOUT_SECONDS`.

**Search limits** ([app/limits.py](app/limits.py)), so nobody can run up the model bill.
Before the model is called, the service asks the backend who the reader is (`/auth/me`)
and counts the search against three sliding windows:
- 10 per reader per minute
- 100 per reader per 24 hours
- 500 for everyone together per 24 hours

Readers are counted by account, so logging in again doesn't reset anything. Only searches
that reach the model count. Over a limit, the answer is a 429 with `Retry-After` and a
message saying how long to wait. The counters are in memory, which fits one instance (as
in Compose); they reset on restart.

| Situation | Status | `detail` |
|---|---|---|
| Missing, blank or more than 300-character question | 422 | FastAPI validation error |
| No session cookie, or an expired one | 401 | `Not logged in` (no model call is made) |
| Over a search limit | 429 + `Retry-After` | `You're asking too fast. Try again in …` / `You've used your 100 AI searches for today…` / `…daily limit for everyone…` |
| `AI_MODEL` or the provider key missing | 503 | `AI is not configured: …` naming the variable |
| Backend unreachable, or its database down | 503 | `Book Vault is unavailable right now…` |
| Model slower than `AI_TIMEOUT_SECONDS` | 504 | `The AI took too long to answer…` |
| Provider error (auth, rate limit, 5xx) | 502 | `The AI provider failed to answer…` (the provider's body is never shown) |
| Output still invalid after retries, or the usage cap hit | 502 | `The AI couldn't turn that into a search…` |

## Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `BACKEND_URL` | `http://localhost:8000` | Where the Book Vault API is |
| `AI_MODEL` | *(empty: AI off)* | Pydantic AI model name, e.g. `anthropic:claude-haiku-5-5` |
| `ANTHROPIC_API_KEY` | | Key for the provider in `AI_MODEL` (read by Pydantic AI) |
| `AI_TIMEOUT_SECONDS` | `20` | Model call timeout |
| `BACKEND_TIMEOUT_SECONDS` | `5` | Backend call timeout |
| `AI_LIMIT_PER_MINUTE` | `10` | Searches per reader per minute (0 = no limit) |
| `AI_LIMIT_PER_DAY` | `100` | Searches per reader per 24 hours (0 = no limit) |
| `AI_LIMIT_GLOBAL_PER_DAY` | `500` | Searches for everyone together per 24 hours (0 = no limit) |

An invalid value (e.g. `AI_TIMEOUT_SECONDS=soon`) stops the service at startup with a
message naming the variable. A missing `AI_MODEL` or provider key does not: `/health`
reports `"ai": "not_configured"` with the reason, and AI requests answer 503.
