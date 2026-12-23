# ClauseWise

> **Understand Every Clause. Make Smarter Decisions.**

ClauseWise is an AI-powered contract intelligence and management platform. Upload PDF contracts (NDAs, rental agreements, employment contracts, service agreements) and get plain-English summaries, classified clauses, risk flags, extracted dates and payments, automatic reminders, and a document-grounded AI assistant that cites page numbers.

> ⚠️ Risk analysis is preliminary AI assistance, **not legal advice**.

## Status

✅ **Phase 1 — Frontend** completed and approved (2026-11-13), running on mock data.
✅ **Phase 2 — MySQL database** completed and approved (2026-11-13): 22 tables, Alembic migrations, demo seed, 46 tests.
✅ **Phase 3 — FastAPI backend** completed and approved (2026-11-13): 47 endpoints (auth with JWT, contracts, reminders, risks, dashboard, account, PDF uploads), 223 pytest tests, Postman collection.
✅ **Phase 4 — Document processing** completed and approved (2026-11-14): a separate worker process extracts text per page (pypdf, Tesseract OCR with deskew for scans), cleans it, splits it into ~900-character chunks with page numbers; 48 endpoints, 329 pytest tests, quality report in [docs/processing-quality.md](docs/processing-quality.md).
✅ **Phase 5 — RAG** completed and approved (2026-11-14): an AI assistant that answers from your own contracts with page citations — Sentence Transformers + ChromaDB retrieval, a local LLM through Ollama (llama3), streaming answers with Stop, follow-up questions; 59/60 evaluation questions fully correct ([docs/rag-evaluation.md](docs/rag-evaluation.md)); 56 endpoints, 438 pytest tests.
✅ **Phase 6 — Advanced AI** completed and approved (2026-11-15): every upload is analysed — clauses and their types, key facts (dates, notice, amounts in Indian format), payments, a red-flag checklist with a risk score, a plain-English summary and clause explanations whose numbers are checked against the contract, automatic reminders; plus compare, semantic search and JSON reports ([docs/analysis-evaluation.md](docs/analysis-evaluation.md), [docs/explanation-review.md](docs/explanation-review.md)); 66 endpoints, 577 pytest tests, Postman 97 requests.

✅ **Phase 7 — Integration** completed and approved (2026-11-22): every screen runs on the real API — sign-in with an httpOnly refresh cookie, uploads with live processing, contract analysis with AI-written labels, a streaming cited assistant with Stop, search by meaning, compare, reports — and the Phase 1 mock layer is gone. Checked with the full user journey in the browser, 3 screen sizes, light and dark, and an accessibility audit (0 violations); 601 pytest and 60 Vitest tests, Postman 97 requests.

✅ **Phase 8 — Testing** completed and approved (2026-11-30). The test suites:
- **Backend:** 688 pytest at 98% coverage, including 47 security tests and migrations run up and down on an empty database.
- **Frontend:** 117 Vitest, including 39 React component tests.
- **End to end:** 6 Playwright journeys against the full stack.

Other work in Phase 8:
- rate limits per IP address and security headers on every API answer;
- the AI evaluation re-run with no regression (llama3 59/60);
- a performance check (`scripts.perf_check`).

The two AI performance targets missed on this laptop, and the chromadb advisory, are documented for Phase 9 (`docs/testing-report.md` §3.11–3.12).

Next: Phase 9 (deployment). See [TASKS.md](TASKS.md).

## Tech Stack

| Layer | Technologies |
|---|---|
| Frontend | React, Vite, TypeScript, Tailwind CSS, React Router, Lucide, Recharts, Framer Motion, React Hot Toast |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, JWT |
| Database | MySQL |
| AI / RAG | Sentence Transformers, ChromaDB, LangChain (where useful), Gemini / OpenAI / Ollama, PyPDF, Tesseract OCR |
| Testing | Pytest, Vitest, Postman, Playwright |

## Documentation

| Doc | Contents |
|---|---|
| [Requirements](docs/requirements.md) | Problem, personas, scope, functional & non-functional requirements |
| [Architecture](docs/architecture.md) | System, frontend & backend architecture, folder structure, challenges |
| [Database Design](docs/database-design.md) | ER diagram, tables, indexes |
| [API Documentation](docs/api-documentation.md) | Endpoints, status codes, examples |
| [Postman](postman/README.md) | API collection with test scripts (Newman) |
| [RAG Workflow](docs/rag-workflow.md) | Chunking, embeddings, retrieval, grounded answers |
| [Roadmap](docs/roadmap.md) | Phases 0–10 |
| [Testing](docs/testing-report.md) | Strategy and execution log |
| [Processing quality](docs/processing-quality.md) | Extraction/OCR accuracy, chunking and timings on the sample contracts |
| [RAG evaluation](docs/rag-evaluation.md) | Retrieval and answer quality of the AI assistant |
| [Analysis evaluation](docs/analysis-evaluation.md) | Clauses, facts, payments and risks found in the sample contracts |
| [Deployment](docs/deployment.md) | Production plan |

## Getting Started

### Run everything with one command
After the one-time setup below (Python venv, `backend/.env`, database), start the whole stack from the project root:

```bash
./dev.sh
```

It checks the project, starts whatever is not running, and prints a status table. Ctrl+C stops what it started.
- **Checks first:** the venv, `backend/.env`, the frontend packages and Tesseract.
- **MySQL:** started if it's stopped. macOS asks for your Mac password, because MySQL is a system service.
- **Database:** checks that the app user can connect, and applies any new Alembic migrations.
- **Ollama:** started if it's stopped. The model from `LLM_MODEL` (default `llama3`) is downloaded if it's missing.
- **App services:** ChromaDB (localhost only), the API, the document worker and the frontend.
- **Already running:** anything already running is reused, not started twice.
- **Ports taken by another project:** the API moves from 8000 to 8010–8012 and the frontend from 5173 to 5174–5176. The status table shows the address to open.

It also has two other modes:
- `./dev.sh status` only checks, and shows the status table. Exit code 0 means everything is healthy.
- `./dev.sh stop` stops the services it started. MySQL and Ollama keep running.

Logs are in `.dev/logs/` (ignored by Git). The sections below explain each service on its own.

### Frontend
Requires Node.js 20+.

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Other scripts: `npm run lint`, `npm run build`, `npm run preview`, `npm test` (Vitest: service unit tests in Node and React component tests in jsdom), `npm run test:coverage`.

**Performance check** (step 8.9): `cd backend && .venv/bin/python -m scripts.perf_check`, with the whole stack running. It times a 20-page PDF through each stage, every non-AI endpoint (p95) and the first word of 6 streamed answers, using a throw-away account that it deletes at the end.

**End-to-end tests** (step 8.8): `cd frontend && npm run test:e2e`. They drive the real app in the Google Chrome installed on this machine (`channel: 'chrome'`, with Playwright's own empty temporary profile, never yours; no browser download). They use the full stack, so start MySQL, ChromaDB, the API, the worker and Ollama first. Playwright starts the Vite dev server itself, or reuses one already running.
- **Accounts:** the run makes 2 throw-away accounts and deletes them at the end.
- **Time:** about 2 minutes, most of it llama3 analysing the uploaded samples.
- **Sign-up limit:** each run uses 2 of the 5 sign-ups allowed per hour from one address (step 8.6). Restarting the API clears the counts.

**Signing in.** The frontend talks to the real API (Phase 7): start the backend first (MySQL, ChromaDB, the API and the
worker, see below). Then create an account on the Register page, or sign in as the seeded demo account
`priya.sharma@example.com` with the password `SEED_DEMO_PASSWORD` from `backend/.env` (the login page's development box
fills in the email). Vite forwards `/api` to `http://localhost:8000`.

**Developer tools (development only, in the browser console):**

| Command | What it does |
|---|---|
| `runA11y()` | Runs an axe-core accessibility audit of the current screen (WCAG 2.1 AA) |

It is not included in the production build. (The Phase 1 mock layer and its console tools `runRagEval()` and
`simulateFailures()` were removed in step 7.8; error states are now checked by stopping a real service.)

### Backend (FastAPI + MySQL)
Requires Python 3.11 and MySQL 8 running locally, and Tesseract for scanned PDFs (`brew install tesseract`).

```bash
cd backend
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env               # then put your real MySQL app password in .env
.venv/bin/python -m scripts.check_db
.venv/bin/alembic upgrade head     # create / update all tables
.venv/bin/python -m scripts.seed   # demo workspace (add --reset to start over); also builds its search index
.venv/bin/ruff check .             # lint
.venv/bin/pytest                   # database + API tests (use clausewise_test, leave no data behind)
```

**Run the API** (from the project root):

```bash
backend/.venv/bin/uvicorn app.main:app --app-dir backend --reload --port 8000 --no-proxy-headers
```

`--no-proxy-headers`: there is no reverse proxy in development, so the API must not believe an `X-Forwarded-For` header. Anyone can type one, and it would get around the rate limits (step 8.6). In production the proxy sets that header and uvicorn trusts only the proxy (`docs/deployment.md`).

**Run the vector index (ChromaDB server)** in its own terminal — the API, the worker and the scripts all use it (decision D7):

```bash
cd backend && .venv/bin/chroma run --path storage/chroma --port 8001
```

> ⚠️ **Known risk (step 8.5):** chromadb 1.5.9, the newest release, has an unpatched advisory (CVE-2026-45829): anyone who can send requests to the ChromaDB server can run code on it. The server listens on `localhost` only. Never add `--host 0.0.0.0` and never expose port 8001. Stop it when you're not developing, because a web page open in your browser could still send it requests. If a site asks to "access devices on your local network", say no. Phase 9 puts it on a private Docker network that no browser can reach. Run `pip-audit` again and upgrade as soon as a fixed version is released. Details: `docs/testing-report.md` §3.7.

**The AI assistant** uses a local model through [Ollama](https://ollama.com) (decision D1): install it, then `ollama pull llama3` once; it runs in the background. (Or set `LLM_PROVIDER=gemini` and your own `GEMINI_API_KEY` in `.env`.)

**Run the document worker** in another terminal. It reads uploaded PDFs, runs OCR on scanned pages, and saves page text and chunks. Without it, uploads stay "processing". Scanned PDFs need Tesseract (`brew install tesseract`).

```bash
cd backend && .venv/bin/python -m app.workers.processor          # Ctrl+C stops it after the current job
```

Add `--once` to process what's queued and exit. After reading a document the worker analyses the contract — clauses, dates, payments, risks, a plain-English summary and automatic reminders (about 30–60 s with llama3). It also turns each chunk into a vector for the AI assistant (stored in `backend/storage/chroma`, not in Git). To rebuild that index from MySQL at any time: `.venv/bin/python -m scripts.reindex` (`--check` only reports).

Uploaded PDFs are stored in `backend/storage/uploads/` (ignored by Git). Then open http://localhost:8000/docs (Swagger UI) or check http://localhost:8000/api/v1/health. To call protected endpoints in Swagger: run **POST /auth/login**, copy `access_token`, click **Authorize** and paste it. The backend needs `JWT_SECRET_KEY` in `backend/.env` (see `.env.example`).

**Postman / Newman** — with the API running, from the project root (registers and deletes its own test account):

```bash
npx newman@6.2.1 run postman/ClauseWise.postman_collection.json -e postman/ClauseWise.local.postman_environment.json --working-dir postman
```

**Database migrations (Alembic)** — every schema change is a script in `backend/alembic/versions/`:

| Command | What it does |
|---|---|
| `alembic current` | Which migration the database is at |
| `alembic upgrade head` | Apply all new migrations |
| `alembic downgrade -1` | Undo the latest migration |
| `alembic revision --autogenerate -m "…"` | Write a new migration from model changes (always review it!) |
| `alembic check` | Fails if the models and the database differ |
| `alembic -x db=test …` | Run any of these against `clausewise_test` instead |
| `alembic -x db=migrations …` | … or against `clausewise_migrations`, the empty database where `tests/test_migrations.py` runs every migration up and down (step 8.3) |

**Demo data (seed).** `scripts.seed` loads `backend/seed/sample_data.json`: the same 15 contracts, clauses, risks, reminders, chats and reports as the frontend. Dates move with today, so "expires in 12 days" stays true. The demo account is `priya.sharma@example.com`; its password is `SEED_DEMO_PASSWORD` in `backend/.env` (generated for you if missing, never committed). The file was first exported from the Phase 1 frontend mocks; since step 7.8 (mocks removed) it is the one source of the demo data: edit it directly.

`check_db` should print `✓ Connected to MySQL … as clausewise_app@localhost`. If it can't connect, it says why (wrong password, database missing, or MySQL not running).
