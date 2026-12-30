# Book Vault — personal library & reading tracker

Track the books you own: genre, whether you've read them, a 1–5 star rating, a review,
and free-form **tropes** (e.g. *enemies to lovers*, *found family*). Filter by genre,
read status, minimum rating and trope, or just **ask in plain English** ("unread fantasy
with found family").

Every reader has an **account** and a private vault. Find other readers, read their
reviews and **follow** them: public profiles can be followed at once, private ones need
an accepted follow request.

- **EX1 — backend:** a FastAPI + SQLAlchemy + SQLite REST API in [`book-vault/`](book-vault/)
  ([API docs and examples](book-vault/README.md)).
- **EX2 — frontend:** a React + TypeScript single-page app in [`frontend/`](frontend/),
  integrated with the API, with full loading/empty/error states, component tests, an
  end-to-end flow against the real backend, and a one-command Docker Compose stack.
- **EX3 — AI service and operations:** a Pydantic AI search service in
  [`ai-service/`](ai-service/), seed data, failure handling, CI, an AI eval, a runbook
  and a live demo. See [EX3 deliverables](#ex3-deliverables).

Evidence that it all works: [docs/proof/social/PROOF-SOCIAL.md](docs/proof/social/PROOF-SOCIAL.md)
for accounts and social features. Earlier, as submitted:
EX2 [docs/proof/ex2/PROOF-EX2.md](docs/proof/ex2/PROOF-EX2.md), EX1
[book-vault/docs/proof/PROOF.md](book-vault/docs/proof/PROOF.md).

![Book list](docs/proof/social/04-book-list.png)

## EX3 deliverables

**Live demo:** <https://bookvault.me> (how it's deployed: [deploy guide](docs/deploy.md)) ·
**Video:** _not recorded yet: see the [script](docs/video-script.md)_

| # | Requirement | Where | How to check |
|---|---|---|---|
| 1 | Three application services | [`frontend/`](frontend/) (React + nginx), [`book-vault/`](book-vault/) (FastAPI + SQLite), [`ai-service/`](ai-service/) (FastAPI + Pydantic AI). Each has its own Dockerfile, `/health` and env config. | `docker compose ps` |
| 2 | Pydantic AI functionality | [`ai-service/app/agent.py`](ai-service/app/agent.py): typed `output_type=SearchPlan`, the `list_my_tropes` and `list_my_series` tools that read the reader's data through the backend, an output validator with `ModelRetry`, a timeout, a usage cap, and search limits per reader and for everyone ([`limits.py`](ai-service/app/limits.py)). Every error maps to a clear status: [error table](ai-service/README.md#post-search). Provider and key come only from env; the `fake` model works offline. | The **Ask** page |
| 3 | Docker Compose | [`docker-compose.yml`](docker-compose.yml): healthchecks, `depends_on` with `service_healthy` and `service_completed_successfully`, a named volume, and networks that let only the backend reach the AI service | `docker compose up --build -d --wait` |
| 4 | Persistent data initialization | [`book-vault/app/seed.py`](book-vault/app/seed.py): an idempotent one-shot `seed` job (3 readers, 20 books), only into an empty database, in one transaction, no hard-coded password | `docker compose logs seed` |
| 5 | Automated tests and failure tests | Backend 362 tests (99% coverage), AI service 139 (100% coverage, `TestModel` / `FunctionModel`, no key), frontend 234 Vitest and 15 Playwright e2e. Failure tests cover database down, provider error, timeout, invalid input, missing or invalid env and bad model output: [`test_failures.py`](book-vault/tests/test_failures.py), [`test_ai.py`](book-vault/tests/test_ai.py), [`test_search_api.py`](ai-service/tests/test_search_api.py), [`test_config.py`](ai-service/tests/test_config.py), and [`scripts/smoke-test.sh`](scripts/smoke-test.sh) on a real stack | [Run all tests](#c-run-all-tests) |
| 6 | Basic CI | [`.github/workflows/ci.yml`](.github/workflows/ci.yml): lint and tests for each service, e2e, `docker compose build` and the smoke test. No secrets. | GitHub Actions tab |
| 7 | AI eval dataset and results | [`eval/dataset.jsonl`](eval/dataset.jsonl) (30 cases), [`eval/run_eval.py`](eval/run_eval.py), [`eval/results.md`](eval/results.md). Claude Haiku returns the right books for **all 30** questions, against 80% for the keyword baseline, with failure examples and conclusions. | `uv run python ../eval/run_eval.py --model fake` |
| 8 | Live demo | [`docs/deploy.md`](docs/deploy.md): a VM running the same Compose stack, plus [`docker-compose.prod.yml`](docker-compose.prod.yml) (Caddy HTTPS, secure cookie) | The URL above |
| 9 | Video script | [`docs/video-script.md`](docs/video-script.md): 5–6 minutes, 7 parts with what to click and what to say | |
| 10 | Runbook | [`RUNBOOK.md`](RUNBOOK.md): run, health, logs, backup and restore (tested), incidents, key rotation | |

## Open-source contributions

Eight pull requests by gal amshalem ([@galamshalem](https://github.com/galamshalem)), each merged
into the main development branch of an official open-source repository with more than 10,000 stars.

| Contributor | Repository | License | Stars (date checked) | Pull request | Summary | Merge evidence |
|---|---|---|---|---|---|---|
| gal amshalem (@galamshalem) | [remix-run/react-router](https://github.com/remix-run/react-router) | [MIT](https://github.com/remix-run/react-router/blob/main/LICENSE.md) | 56,676 (2026-12-23) | [remix-run/react-router#15834](https://github.com/remix-run/react-router/pull/15834), opened 2026-11-24 | Documents that `ScrollRestoration` restores the position as soon as a navigation completes, so it depends on the page height at that moment | Merged into `main` on 2026-11-30 by @brophdawg11: [`79323d7`](https://github.com/remix-run/react-router/commit/79323d75cbbc7b98034a1c95b443ebd6d40c0cea) |
| gal amshalem (@galamshalem) | [encode/django-rest-framework](https://github.com/encode/django-rest-framework) | [BSD-3-Clause](https://github.com/encode/django-rest-framework/blob/main/LICENSE.md) | 30,268 (2026-12-20) | [encode/django-rest-framework#10163](https://github.com/encode/django-rest-framework/pull/10163), opened 2026-12-20 | Fixes the custom router example: with `lookup_field = 'username'` the action must accept `username`, not `pk` | Merged into `main` on 2026-12-21 by @browniebroke: [`9ab5e8d`](https://github.com/encode/django-rest-framework/commit/9ab5e8d5785cb046789851c1636191c1303053e5) |
| gal amshalem (@galamshalem) | [faker-js/faker](https://github.com/faker-js/faker) | [MIT](https://github.com/faker-js/faker/blob/next/LICENSE) | 15,589 (2026-12-22) | [faker-js/faker#4369](https://github.com/faker-js/faker/pull/4369), opened 2026-12-22 | Updates the contributing guide to name the current build tool, `tsdown`, and fixes the broken link to its config file | Merged into `next` (the default branch) on 2026-12-22 by @xDivisionByZerox: [`292ed4e`](https://github.com/faker-js/faker/commit/292ed4e2e0b400f1b3b15a3812fa35cbb90c0dc6) |
| gal amshalem (@galamshalem) | [conventional-changelog/commitlint](https://github.com/conventional-changelog/commitlint) | [MIT](https://github.com/conventional-changelog/commitlint/blob/master/license.md) | 18,877 (2026-12-22) | [conventional-changelog/commitlint#5235](https://github.com/conventional-changelog/commitlint/pull/5235), opened 2026-12-22 | Corrects the `config-conventional` README: the examples name the rules that really fail, and the `header-trim` rule is documented | Merged into `master` on 2026-12-23 by @escapedcat: [`17348ef`](https://github.com/conventional-changelog/commitlint/commit/17348ef21fb55088130a66dc86a25c4bd1dfea3f) |
| gal amshalem (@galamshalem) | [symfony/symfony](https://github.com/symfony/symfony) | [MIT](https://github.com/symfony/symfony/blob/8.3/LICENSE) | 31,510 (2026-12-24) | [symfony/symfony#70137](https://github.com/symfony/symfony/pull/70137), opened 2026-12-24 | Reviews the last two Hebrew validator messages as a native speaker and corrects the wording of one | Merged into `7.4` on 2026-12-24 by @nicolas-grekas, and from there into `8.3` (the default branch) the same day: [`6cc6832`](https://github.com/symfony/symfony/commit/6cc68328751a14ae5568d33e013d7703db9dedb3) |
| gal amshalem (@galamshalem) | [TanStack/router](https://github.com/TanStack/router) | [MIT](https://github.com/TanStack/router/blob/main/LICENSE) | 15,498 (2026-12-25) | [TanStack/router#9392](https://github.com/TanStack/router/pull/9392), opened 2026-12-25 | Fixes a dead link in the TanStack Start middleware guide, so it opens the "Server Context & Request Handling" section | Merged into `main` on 2026-12-25 by @schiller-manuel: [`07a1652`](https://github.com/TanStack/router/commit/07a1652020ee22b7dafebaa847dae4cd8ad6ba62) |
| gal amshalem (@galamshalem) | [tldr-pages/tldr](https://github.com/tldr-pages/tldr) | [CC-BY-4.0](https://github.com/tldr-pages/tldr/blob/main/LICENSE.md) | 64,517 (2026-12-24) | [tldr-pages/tldr#26339](https://github.com/tldr-pages/tldr/pull/26339), opened 2026-12-24 | Adds the Hebrew translation of the `git commit` page | Merged into `main` on 2026-12-27 by @open-source-learner: [`274c8fb`](https://github.com/tldr-pages/tldr/commit/274c8fb6f79be14d571dd169d02b5d544a78c367) |
| gal amshalem (@galamshalem) | [apache/druid](https://github.com/apache/druid) | [Apache-2.0](https://github.com/apache/druid/blob/master/LICENSE) | 14,109 (2026-12-27) | [apache/druid#21339](https://github.com/apache/druid/pull/21339), opened 2026-12-27 | Repairs a malformed link in the globally cached lookups page that was shown as raw text | Merged into `master` on 2026-12-27 by @FrankChen021: [`2b45387`](https://github.com/apache/druid/commit/2b45387ff7ffd9f79101d88d170f70c54aff9f26) |

## AI use

- **Tools:** ChatGPT for ideas, Claude Code for building.
- **Help received:** I like books and wanted my project to be about them. I discussed it
  with ChatGPT, which suggested a few ideas, and I chose one and took it from there. Claude
  Code then wrote most of the code, including the tests and documentation. I decided on the
  social features, the look and design, and the AI search, gave the instructions and
  approved the changes.
- **Checks:** I used the app myself and tried its features. Claude Code ran the automated
  tests while building, and GitHub Actions runs them again on every push.

## Architecture

```
                    Docker Compose (docker compose up --build)
 ┌─────────┐   ┌────────────────────┐   ┌─────────────────────────┐   ┌──────────────┐
 │ Browser │──▶│ frontend (nginx)   │──▶│ backend (uvicorn :8000) │──▶│ SQLite file  │
 │         │◀──│  /      React SPA  │◀──│  FastAPI + SQLAlchemy   │◀──│ named volume │
 └─────────┘   │  /api/* → backend  │   │  /auth /users /books    │   │ book-vault-  │
 localhost:8080└────────────────────┘   │  /ai/search             │   │ data         │
                                        └─────┬─────────────▲─────┘   └──────▲───────┘
                              question, as    │             │ reads tropes   │
                              the reader      ▼             │ and books      │
                                        ┌───────────────────┴─────┐   ┌──────┴───────────┐
                                        │ ai-service (:8100)      │   │ seed (one-shot)  │
                                        │  FastAPI + Pydantic AI  │   │ empty DB → demo  │
                                        │  SearchPlan             │   │ data, then exits │
                                        └────────────┬────────────┘   └──────────────────┘
                                                     ▼
                                          LLM provider (AI_MODEL)
 Local dev: Vite :5173 ── /api → :8000 (same route as nginx)
```

- The React app talks to the API through **one typed client**
  ([`frontend/src/api/books.ts`](frontend/src/api/books.ts)) at `VITE_API_URL`
  (default `/api`: the browser always calls its own origin).
- **In Docker**, nginx serves the built app and proxies `/api/*` to the backend.
  **In local dev**, the Vite dev server does the same
  (`vite.config.ts`). One origin everywhere means no CORS, the login cookie just works,
  only the frontend's port is published, and the same image works on any host. Swagger:
  <http://localhost:8080/api/docs> (Docker) or <http://localhost:8000/docs> (dev).
- **Only the backend calls the AI service** ([`book-vault/app/ai.py`](book-vault/app/ai.py)).
  It checks the login and the question first, validates the AI's answer with its own
  schemas, and loads the matching books from its own database, so an invented book or
  someone else's can't appear. In Compose the frontend and the AI service share no
  network.
- **The AI service never opens the database.** It reads books through the backend with
  the reader's own session cookie, so ownership and privacy rules live in one place, and
  a prompt can't reach anyone else's books. See [`ai-service/README.md`](ai-service/README.md).
- **Login** uses a random session token in an httpOnly, SameSite=Lax cookie (JavaScript
  can't read it). The database stores only its SHA-256 hash, so logging out really ends
  the session. Passwords are hashed with Argon2id.

## Prerequisites

| Tool | Version used | Needed for |
|------|--------------|------------|
| [Docker](https://docs.docker.com/get-docker/) with Compose v2+ | Docker 29.9, Compose 5.6 | option (a) |
| [uv](https://docs.astral.sh/uv/) | 0.13 (installs Python 3.11 itself) | backend, AI service, tests |
| [Node.js](https://nodejs.org/) + npm | Node 22 LTS (≥ 20.19), npm 10 | frontend, tests |

Main libraries: FastAPI 0.162 (backend) / 0.165 (AI service), SQLAlchemy 2.1, Pydantic 2.14, Pydantic AI 2.74,
pydantic-evals 2.74 · React 18.3, React Router 7, Vite 8, TypeScript 6.0 · pytest 9,
Vitest 5, Testing Library, Playwright 1.65.

## Get the code

```bash
git clone https://github.com/galamshalem/project.git
cd project
```

## (a) Run everything with Docker Compose

From the repository root:

```bash
docker compose up --build
```

Open <http://localhost:8080>. The first start loads sample data: log in as `demo` (or
`mira`, `theo`) with the password printed by `docker compose logs seed`, or create your
own account. With no `.env`, AI search uses the offline keyword model, so no key is
needed. For a real model, copy [`.env.example`](.env.example) to `.env` and set
`AI_MODEL` and its key. You can also set `DEMO_PASSWORD` there.

Data lives in the named volume `book-vault_book-vault-data`. (Upgrading an older volume
is automatic: new tables and columns are added on start, and the first account created
takes over books that existed before accounts.)

```bash
docker compose up --build -d --wait     # same, in the background, returns when healthy
docker compose ps -a                    # backend, ai-service, frontend "(healthy)"; seed "Exited (0)"
docker compose logs -f backend          # follow the API logs
docker compose down                     # stop and remove containers (data is kept)
docker compose down -v                  # ...and delete the data volume
FRONTEND_PORT=3000 docker compose up -d # use another host port
scripts/smoke-test.sh                   # throwaway stack: health, seed, AI, failure drills, reset, persistence
```

Operating it (backups, incidents, key rotation): [RUNBOOK.md](RUNBOOK.md). Deploying it
with HTTPS: [docs/deploy.md](docs/deploy.md).

## (b) Local development

Three terminals. **Backend** (API on <http://localhost:8000>, docs at `/docs`):

```bash
cd book-vault
uv sync
uv run uvicorn app.main:app --reload
```

**AI service** (on <http://localhost:8100>; `fake` = offline keyword model):

```bash
cd ai-service
uv sync
AI_MODEL=fake uv run uvicorn app.main:app --reload --port 8100
```

**Frontend** (app on <http://localhost:5173>, which forwards `/api` to the backend
on `:8000`; the backend calls the AI service on `:8100`):

```bash
cd frontend
npm ci
npm run dev
```

Configuration (all optional):

| Variable | Where | Default | Purpose |
|----------|-------|---------|---------|
| `DATABASE_URL` | backend | `sqlite:///./data/books.db` | SQLite location |
| `SESSION_DAYS` | backend | `30` | How long a login lasts |
| `COOKIE_SECURE` | backend | `false` | Set `true` when served over HTTPS (cookie only sent over HTTPS) |
| `EMAIL_BACKEND` | backend | `console` | How reset emails go out: `console` (server log), `file`, or `smtp` with `SMTP_*`. See [RUNBOOK.md](RUNBOOK.md#configuration) |
| `COVER_LOOKUP` | backend | `true` | `false` switches the book cover lookup off. It sends only the title and author to the sites below |
| `COVER_CONTACT` | backend | empty | A web address or email, sent to Wikipedia with each lookup (it requires a contact). Empty = only Open Library, which has few Hebrew covers |
| `APP_BASE_URL` | backend | `http://localhost:8080` | Where reset links point (`http://localhost:5173` in local dev) |
| `CORS_ORIGINS` | backend | `http://localhost:5173` | Origins allowed to call the API directly (only needed if `VITE_API_URL` points at another origin) |
| `AI_MODEL` | AI service | empty: AI off (`fake` in Compose) | Pydantic AI model, e.g. `anthropic:claude-haiku-5-5`, or `fake` |
| `ANTHROPIC_API_KEY` | AI service | | Key for an `anthropic:` model |
| `AI_TIMEOUT_SECONDS`, `BACKEND_TIMEOUT_SECONDS` | AI service | `20`, `5` | Time limits for the model and the backend |
| `AI_LIMIT_PER_MINUTE`, `AI_LIMIT_PER_DAY`, `AI_LIMIT_GLOBAL_PER_DAY` | AI service | `10`, `100`, `500` | Search limits per reader and for everyone (0 = off) |
| `AI_SERVICE_URL` | backend | `http://localhost:8100` | Where the AI service is |
| `BACKEND_URL` | AI service | `http://localhost:8000` | Where the backend is |
| `VITE_API_URL` | frontend (dev/build time) | `/api` | API base URL. See `frontend/.env.example` |
| `API_PROXY_TARGET` | frontend (dev server) | `http://localhost:8000` | Where Vite forwards `/api` |

Compose-only settings (`DEMO_PASSWORD`, `SEED_DEMO_DATA`, `FRONTEND_PORT`) are described
in [`.env.example`](.env.example) and the [runbook](RUNBOOK.md#configuration).

## (c) Run all tests

**Backend**: pytest (361 tests, 99% coverage) and ruff.

```bash
cd book-vault
uv run pytest -v
uv run pytest --cov=app --cov-report=term-missing   # with coverage
uv run ruff check .
uv run ruff format --check .
```

**AI service**: pytest (123 tests, 100% coverage) and ruff. No API key is needed: the
tests use Pydantic AI's `TestModel` / `FunctionModel` and a fake backend.

```bash
cd ai-service
uv run pytest -v --cov=app
uv run ruff check . ../eval
uv run ruff format --check . ../eval
```

**Frontend**: lint (ESLint + Prettier), typecheck, and Vitest + React Testing Library
(228 tests).

```bash
cd frontend
npm ci
npm run lint
npm run typecheck
npm test
```

**End-to-end**: Playwright drives Chromium against the **real** backend and AI service
(fake model). It runs:
- the book flow: sign up, add, filter, edit, invalid input, delete
- privacy between two accounts
- a three-reader social flow: search, follow request, accept, read reviews, public follow
- AI search through the real AI service
- password reset: the emailed link (written to a file by the test backend), a new password,
  single use, and changing password and email in Settings
- account: confirming the email on another device, statistics, and deleting the account

One command starts uvicorn on `:8001` with a fresh temporary SQLite file, the AI service
on `:8101`, and Vite on `:5174`, so it never touches your dev servers or data. It runs
the tests, then stops all three:

```bash
cd frontend
npx playwright install chromium   # once
npm run test:e2e
npm run test:e2e:report            # open the HTML report (per-step screenshots)
```

On failure, Playwright keeps a screenshot, a video and a trace in `frontend/test-results/`
(`npx playwright show-trace <path>/trace.zip`).

**Whole stack**: [`scripts/smoke-test.sh`](scripts/smoke-test.sh) builds a throwaway
Compose project and runs 39 checks, including failure drills (backend down, AI service
down), then removes it. **CI** runs all of the above on every push.

**AI eval**: see [eval/results.md](eval/results.md) for how to rerun it.

## Features

| | |
|---|---|
| **Book list** | Cards with title, author, genre, read status, star rating and trope chips; responsive down to phone width |
| **Stand-alone or series** | Every book is one or the other (a series needs a name, with suggestions from your own series); shown on the cards and the book's page |
| **Filters** | Genre, read/unread, minimum rating, trope, and stand-alone books or one series — combined, and kept in the URL so they survive a refresh |
| **Search & sort** | Find books by words in the title or author, and sort by date added, title or rating; kept in the URL like the filters |
| **Duplicate warning** | Adding a title and author you already have asks first; "Add anyway" for a second copy |
| **Book covers** | Found by the backend in the language of the title you typed (a Hebrew title gets the Hebrew edition), stored, and shown on every book; a plain cover when there is none. Sources: Wikipedia and Open Library |
| **Your own cover** | On a book's page: **Add cover** / **Change cover** with a picture of your own, and **Remove my picture**. It's shrunk in the browser first, which also removes hidden photo data such as the location |
| **Profile picture** | Upload, change or remove it under **Edit profile**; shown in the header, on profiles and in people lists. Cut to a square, shrunk and stripped of hidden photo data in the browser. Without one, your initials are shown |
| **Reading statistics** | Books read, average rating, favorite genre, and books by genre and by rating |
| **AI search** | **Ask** in plain English. The AI turns the question into the same filters (shown as chips), returns the matching books, and can open those filters in the list. Clear messages when the AI is off, slow or failing, or a search limit is reached (10 a minute, 100 a day per reader); the rest of the app keeps working. |
| **Add / edit** | One form for both; tropes as tags with suggestions; quick "mark as read" and star rating on the detail page |
| **Delete** | Confirmed in an in-app dialog |
| **Loading & errors** | Spinners and disabled buttons while saving; empty vault vs. "no matches" states; inline validation that mirrors the API; server `422`s shown next to each field; "Book not found" page; "Can't reach the server" banner with Retry; success toasts; error boundaries |
| **Accounts** | Sign up, log in, log out; every page needs a login and returns you where you were heading; each reader's books are private to them by default |
| **Menu and settings** | The ☰ button next to your picture opens **Settings** (change your username if the new one is free, password, email, private or public, delete the account) and **Log out**. Picture, display name and bio are under **Edit profile** |
| **Login protection** | After 5 wrong passwords for a username you wait 5 minutes (resetting the password by email unlocks it); every password field has a Show button |
| **Password reset** | **Forgot your password?** sends an email with a **Password reset** button that works once, for 30 minutes, without revealing whether an address has an account. Setting a new password logs out every device. In **Settings**, change your password (other devices are logged out) or your private email. |
| **Confirm your email** | New accounts get an email with a **Confirm email** button (24 hours); a reminder with **Send again** stays until it's opened, and nothing is locked meanwhile |
| **Delete my account** | In Settings: your password, then "are you sure?"; removes the account, its books and its follows for good |
| **People & profiles** | Search readers by name; profiles show bio, counts and (when allowed) their books as review cards; followers / following lists |
| **Following** | Public profile → follow instantly. Private → "Request to follow", which they accept or decline from **Requests** (badge in the header; new requests appear within about 10 seconds, no refresh). When they accept, their open profile shows its books by itself. After accepting, you're offered to follow them back. Unfollow, cancel a request, or remove a follower at any time |
| **Privacy** | In **Settings** choose Private (default, approve each follower) or Public; name, bio and counts are always visible to logged-in readers, books and reviews only as allowed |

## Repository layout

```
.
├── book-vault/              FastAPI backend: books, auth, social, AI search, seed (app/, tests/, Dockerfile); see its README
├── ai-service/              EX3: Pydantic AI search service (app/, tests/, Dockerfile); see its README
├── frontend/                EX2: React + TypeScript SPA
│   ├── src/api/books.ts     typed API client (the only module that calls fetch)
│   ├── src/pages/           list, add, detail/edit, ask (AI), login, register, forgot/reset password,
│   │                        people, profile, requests, settings
│   ├── src/auth/            session state, route guards
│   ├── src/components/      form, filters, cards, stars, tropes, dialog, banners, toasts, error boundary
│   ├── src/lib/             filters <-> URL, validation, error mapping, formatting
│   ├── e2e/                 Playwright: book flow, account privacy, social flow, AI search, password reset
│   ├── scripts/             capture-proof.mjs (regenerates the proof screenshots)
│   ├── Dockerfile           Node build stage -> nginx runtime stage
│   └── nginx.conf           SPA fallback + /api reverse proxy
├── eval/                    AI eval: dataset, scoring script, results
├── scripts/smoke-test.sh    Compose smoke test + failure drills on a throwaway stack
├── deploy/Caddyfile         HTTPS front for the live demo
├── docker-compose.yml       seed + backend + ai-service + frontend, named volume, two networks
├── docker-compose.prod.yml  live-demo override: Caddy HTTPS, secure cookie
├── .github/workflows/ci.yml CI: lint, tests, e2e, compose build, smoke test
├── RUNBOOK.md               operating the stack
└── docs/                    deploy guide, video script, proof/ (social: current; ex2: as submitted)
```
