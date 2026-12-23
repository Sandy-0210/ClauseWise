# Changelog

All notable changes to ClauseWise are recorded here. Format based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]
### Developer tooling
#### Added
- `./dev.sh`: one command for the whole local stack. It checks the project and starts MySQL (asks for the Mac password), Ollama, ChromaDB (127.0.0.1 only), the API, the document worker and the frontend, reusing any already running. If another project holds port 8000 or 5173, it uses the next free one (`API_PORT` tells Vite's proxy). It applies new migrations, downloads the LLM model if it's missing, and prints a status table; Ctrl+C stops what it started. Also `./dev.sh status` and `./dev.sh stop`. Logs go to `.dev/logs/` (ignored by Git).

### Phase 8 — Testing (completed 2026-11-30)
#### Added
- Step 8.1: coverage tools (dev only): `pytest-cov` 7.1.0 (`pytest -q --cov`, line + branch, settings in `backend/pyproject.toml`) and `@vitest/coverage-v8` 4.1.12 (`npm run test:coverage`). Baseline: backend 97%, frontend services 81%, components / pages 0%. Each strategy test case is traced to the tests that check it, with a gap list (`docs/testing-report.md` §3).
- Step 8.2: 24 backend tests (worker error paths, Gemini / Ollama network failures, ChromaDB unreachable, a same-moment email change, Stop edge cases, 0-page PDF, undeletable files, damaged password hash) and 14 frontend service tests (reminders, notifications, settings, reports). Backend coverage 98%, frontend services 89%. No app bug found.
- Step 8.3: `tests/test_migrations.py` runs every migration up and down on an empty database (`clausewise_migrations`, setting `DB_MIGRATIONS_NAME`, `alembic -x db=migrations`) and checks data survives the upgrades; a test that account deletion removes the account's rows in all 22 tables and nobody else's.
- Step 8.4: React component tests (dev only: `@testing-library/react`, `@testing-library/user-event`, `jsdom` 29.1.1): 39 tests for sign-in and sign-up, the Contracts filters with their empty and error states, citations in answers, and the upload stages. `npm test` now runs a `unit` group (Node) and a `ui` group (jsdom); `src/test/fakeApi.ts` replaces only `fetch`. 113 Vitest in all; frontend line coverage 15% → 28%. No app bug found.
- Step 8.5: security tests (`tests/api/test_security.py`, 47): another user's ids on every endpoint (checked against the OpenAPI list), well-signed but wrong tokens, CORS, SQL injection and LIKE wildcards, stored script text, a real 20 MB upload and a PDF with JavaScript, lockout with capitals and spaces or from many addresses; `frontend/src/test/noRawHtml.test.ts`. `pip-audit`, `npm audit` and a scan of the git history for secrets.
- Step 8.6: rate limits per IP address (`app/core/rate_limit.py`, no new service): sign-in 10/min, sign-up 5/h, session renewal 30/min, upload 30/h, AI questions 20/min → `429 RATE_LIMITED` with `Retry-After` and a message saying how long to wait, which the frontend shows. Setting `RATE_LIMITS_ENABLED`. 12 backend and 3 frontend tests.
- Step 8.7: the AI evaluations re-run on the final code. RAG: llama3 59/60 fully correct, 43/43 right page, 13/13 refused, 0 unsupported numbers. Analysis: unchanged. User isolation checked on the real index: another account gets 0 passages. No regression (`docs/rag-evaluation.md`, `docs/analysis-evaluation.md`, testing report §3.9).
- Step 8.8: Playwright end-to-end tests (`npm run test:e2e`, `@playwright/test` 1.65.1, dev only, using the installed Google Chrome): the full journey from sign-up to a cited AI answer, a report and account deletion; a session ended from another device; the API and the AI model down; every page at phone width (no sideways scroll, nothing cut off) and the phone menu. Throw-away accounts are created and deleted by the run.
- Step 8.9: `backend/scripts/perf_check.py` measures NFR-4 against the running stack (20-page PDF per stage, API p95, time to the first streamed word). On this MacBook Air: API p95 7 ms ✅; 20-page PDF 1.6 s to searchable but 86 s with the llama3 analysis ❌; first word 1.4–3.1 s on the demo contracts, up to 7.4 s on a dense 20-page contract ❌. The two AI misses are accepted for Phase 8 (your decision) and measured again in Phase 9. Final regression run: 688 pytest (98%), 117 Vitest, 6 e2e, all clean.
#### Security (8.5)
- Every API answer now sends `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Cache-Control: no-store` (the PDF keeps `private, no-store`), `Referrer-Policy: no-referrer` and `Cross-Origin-Resource-Policy: same-origin`.
- Known risk, accepted for development: chromadb 1.5.9 has an unpatched advisory (CVE-2026-45829). The ChromaDB server must listen on localhost only and is moved to a private network in Phase 9 (README, `docs/deployment.md`).
#### Fixed (8.9)
- The raw-HTML safety test read source files with `import.meta.glob('?raw')`, which made the coverage report count every file as one covered line (75% shown instead of 28%). It reads them from disk now.
#### Fixed (8.6)
- The development API now runs with `--no-proxy-headers` (README, `.claude/launch.json`). uvicorn's default believed a typed `X-Forwarded-For` header from localhost, which would have given every typed address a fresh rate-limit allowance.
#### Fixed (8.3)
- Clause explanations written before step 6.6 (the 67 in the demo workspace) had no `plain_english_source`, so the contract page and reports showed them with no label at all. Data migration `0788ae8caae0` marks them `ai` (only the analysis could write them then); the seed sets it too.
#### Changed
- `docs/testing-report.md`: T-DOC-02 uses the real upload limit (20 MB, not 25 MB) and the commands match the project (`scripts.rag_eval`, coverage commands).

### Phase 7 — Integration (completed 2026-11-22)
#### Added
- Step 7.1: `frontend/src/services/api.ts` — the one HTTP client (`/api/v1` through a Vite proxy, JSON, `ApiError` from the standard error shape, field errors in camelCase, one shared silent refresh on 401 and a retry; "server unreachable" never signs out); `services/mappers.ts` (API records → frontend types, decimal strings → numbers); `services/changes.ts` + `hooks/useDataVersion.ts` ("data changed → reload", decision D11). Vitest with 15 unit tests (`npm test`). Backend: `refresh_in_cookie` on login, refresh and logout read the `cw_refresh` httpOnly cookie when no body is sent (decision D10), setting `REFRESH_COOKIE_SECURE`; 7 tests.
- Step 7.2: sign-in, registration, sign-out and Settings on the real API. The session is restored at start-up from the refresh cookie (one request, before the first render); a session the API won't renew ends with "Your session ended" on the login page. Settings: profile (the top bar updates from the API's answer), password change (says how many other devices were signed out), signed-in devices with their IP and a per-device "Sign out", preferences, data export from the API, and account deletion that asks for the password. 12 Vitest tests.
- Step 7.3: the Contracts list (server-side search, tabs with counts, filters, sorting, paging; favourite, archive with Undo, restore, bulk delete; CSV export of every match, 100 per request), the Dashboard (one `GET /dashboard`, shared with the bell while in flight), the Reminders page (moved here from 7.5), the sidebar badge (`GET /reminders/badge`) and the notifications bell (reminders due within 7 days + finished analyses; read state per user in localStorage) on the real API. `useLive` keeps a value current (reload on a data change and every 5 minutes). 6 Vitest tests.
- Step 7.4: uploads and documents on the real API — multipart upload with a real progress bar (XMLHttpRequest; token renewed once if expired), processing status every second through the real stages (a queued file shows as the first step; a failure shows the step it stopped at; a finished file with a note, e.g. "the text is ready but the analysis could not be completed", says so), new versions, Try again, the Documents page (every document, 100 per request), page text loaded per page from the API, downloading / opening the original PDF, and a **"Hard to read" warning** on pages with OCR confidence below 85 with a button to open the original. 9 Vitest tests.
- Step 7.5: Contract Details on the real API (one `GET /contracts/{id}`): summary, key terms ("mark as correct"), clauses, risks review, payments, timeline, documents, your corrections (only changed fields are sent); clause explanations say who wrote them — **"AI-written: check it against the clause"** (opens the original wording) or "Your explanation" — with **Explain again** (llama3, refused by the API if a number doesn't match the clause) and **Edit**; the "Analysing" card shows the document's real stage and the page reloads every 3 s until the analysis is ready; a failed contract offers Try again. Risk Analysis on the API (all risks + the riskiest contracts). New **Compare** page (`/contracts/compare?a=&b=`, from the Contracts page with two rows selected): the API's side-by-side table, differences highlighted, "Only differences", swap sides. 9 Vitest tests.
- Step 7.6: the AI Assistant on the real API — chats with scope (all or selected contracts), answers **streamed token by token** (`fetch` + a stream reader over Server-Sent Events, through the Vite proxy), **Stop** (the server saves the partial answer; the page reads it back), citations that open the cited page, feedback, rename and delete. Errors (e.g. Ollama not running) show the API's message and give the question back. New **Search inside your contracts** page (`/search?q=…`, linked from the Contracts page): search by meaning, one card per contract with its best passage, the question's words highlighted, open the page or ask the assistant. 7 Vitest tests.
- Step 7.7: Reports on the real API — generate a contract report (with the sections you choose) or a portfolio report, list them with the risk level they had, view, Regenerate (a new snapshot), delete, Save as PDF (browser print). Backend: `POST /reports` accepts `sections`; contract snapshots' key dates add the last day to give notice (or to stop the auto-renewal) and the next payments; portfolio snapshots list expiring contracts with `expiryDate` and `autoRenewal` (was the month only); `GET /reports` rows carry `risk_level`. Printed reports mark AI-written clause explanations ("AI-written: check against p. N"). 2 Vitest and 2 pytest tests.
- Step 7.8: the Phase 1 mock layer removed — `src/mocks/`, `services/mockApi.ts`, `mockRag.ts`, `ragEval.ts` (and the dev-console `runRagEval()` / `simulateFailures()`), the unused `statusFromDates`, and `frontend/scripts/export-seed-data.mjs` (already broken since 7.2); `backend/seed/sample_data.json` is now edited directly. Main bundle 240 kB (75 kB gzipped), no mock data or old demo password in `dist/`.
#### Fixed (7.9)
- Accessibility (found by the axe-core audit): a selected clause-filter chip's count failed contrast in light mode (4.19:1) → full strength when selected; the sign-in / register brand panel used the theme's primary colour, which in dark mode left its white text at 1.9–2.3:1 → a fixed indigo with stronger text in both themes.
#### Fixed (7.7)
- Deleting a contract's older version could re-analyse the contract for nothing when both versions had finished in the same second (MySQL keeps whole seconds): versions are now ordered by finish time, then id. Found because the 6.8 test for it failed about once in five runs; a new test sets equal times on purpose and fails on the old code.
#### Fixed (7.6)
- Backend: a sentence cited to the wrong passage is moved to the passage it came from (`correct_citations`: all its numbers and clearly more of its words). Found live: llama3 quoted "two (2) months' written notice" from one passage but marked it with the lock-in passage's number, so the evidence card showed the wrong text. 6 pytest tests.
- Source cards start the quoted passage at the sentence the answer used (long passages showed unrelated first lines).
- Backend: the refusal code `NOT_IN_DOCUMENTS` is no longer streamed letter by letter (held back until it's clear; the friendly sentence is sent instead), and a Stop while it was being written no longer saves it as the answer. 4 pytest tests.
- Search page: only meaningful words of the question are highlighted (not "the", "can", "before").
#### Changed (7.5)
- "p. N" chips open the newest finished document of the contract (the one its analysis came from).
- Compare: differing rows get a coloured edge as well as a tint (the tint alone was nearly invisible in dark mode).
- The Phase 1 mock analysis moved to `mocks/analysis.ts` (only the mock assistant and mock reports use it until 7.6 / 7.7).
#### Changed (7.4)
- Duplicates are refused by the API (same SHA-256): the upload card names the contract that already has the file and links to it (the Phase 1 pre-check and its "upload again anyway" are gone). Other refusals (not a PDF, too large) show the API's own message.
- Deleting a failed first upload is allowed from the Documents page (it removes its empty draft contract, as the API does); deleting a version warns that the contract is analysed again from the previous one.
- The mock services no longer simulate upload jobs (`advanceJobs` removed).
#### Changed (7.3)
- Screens reload by themselves when their data changes elsewhere (`useDataVersion`): e.g. completing a reminder clears the badge at once. The Contracts page no longer reloads twice after an action.
- Archive "Undo" restores through the API, which works the status out again from the dates (instead of putting back a remembered status).
- Settings no longer copies "In-app alerts" into the mock store (the bell and badge read the API).
#### Changed (7.2)
- "Forgot password?" says plainly that email reset isn't available yet (there is no mail service) instead of pretending to send a link. The development-only demo box fills in the demo email and points to `SEED_DEMO_PASSWORD` in `backend/.env`; no password is in frontend code any more (`mocks/user.ts` removed, with the mock session and accounts).
- `ValidationError` moved to `services/errors.ts` (re-exported by `services/settings.ts`).
#### Changed (7.1)
- Frontend types now allow the empty values the API really sends (contract counterparty and effective date, clause explanation, risk recommendation, payment due rule) and know who wrote a clause explanation (`plainEnglishSource`); the pages show nothing or "—" instead of "null" or a dangling separator. Counterparty is no longer required when editing a contract (the AI may not have found one).
### Phase 6 — Advanced AI (completed 2026-11-15)
#### Added
- Step 6.1: `app/analysis/types.py` (the analysis result: clauses, facts, payments, risks, contract fields, summaries, with rule/LLM origin), a stub `app/analysis/pipeline.py`, the hand annotation `eval/analysis_truth.json` and `scripts/analysis_eval.py` → `docs/analysis-evaluation.md`.
- Step 6.2: `app/analysis/clauses.py` — clause splitting (numbered, run-in, unnumbered capital and schedule headings; title, preamble and signatures excluded) and classification by ordered heading rules (+ contract-type context), the LLM only for unmatched headings; `json_schema` option for `LLM.generate` (Ollama `format`, Gemini `responseSchema`, temperature 0); held-out evaluation on the demo contracts (`--llm` to include the fallback).
- Step 6.3: `app/analysis/facts.py` — parsers for Indian amounts, dates and durations; parties, start / end date (incl. "continues for N years" and the date it was made), notice period, security deposit, contract value, governing law, courts, auto-renewal; payments with frequency (nearest word) and due rule. Held-out fact scoring on the demo contracts.
- Step 6.4: `app/analysis/risks.py` — 15 checks (lock-in, per-day late fee, late interest, fixed exit charge, non-compete, training bond, auto-renewal, liability cap, personal guarantee, one-sided indemnity, data outside India, long notice, price increase, floating rate, non-solicitation) with severity from the numbers, plain-English explanation and recommendation; risk score 1 − Π(1 − weight) and level; optional AI-suggested risks (`ANALYSIS_AI_RISKS`, off) filtered by severity and numbers.
- Step 6.5: `app/analysis/summary.py` (LLM summary and up to 8 clause explanations from the extracted facts, every number checked, length-limited JSON; a template summary otherwise), `app/analysis/store.py` (saves clauses, facts, payments, risks — keeping review status — fills empty contract fields, summary and score; automatic reminders for expiry, renewal-notice deadline and the next monthly payment, replacing only pending automatic ones). Worker stage `analyzing` (a failed analysis still completes the document). Settings `ANALYSIS_LLM`. Tests never call a real model.
- Step 6.6: 10 endpoints — clauses (list, get, correct, explain again), `POST /contracts/compare`, `GET /contracts/search/semantic`, reports (`POST/GET /reports`, `GET/DELETE /reports/{id}`, JSON snapshots in the frontend's layout). `clauses.plain_english_source` (migration `b8ca5249048d`).
- Step 6.7: `docs/explanation-review.md`, a hand review of every AI clause explanation and summary (samples and held-out demo contracts).
- Step 6.8: Postman folder "7. Contract analysis" (18 requests); the version test now checks the contract is rebuilt after deleting the newer version; 97 requests in 10 folders.
#### Changed (6.8)
- Postman: "Wait until…" polls for up to 4 minutes (the analysis takes ~40–70 s per upload); "explain again" gets the 60 s LLM limit; "Risks & dashboard" expects the uploaded contract's risks.
#### Fixed (6.8)
- Deleting a contract's newest version left that version's risks, payments, automatic reminders, summary and score on the contract. Now the newest remaining finished version is queued to be analysed again; if another version is still processing nothing is done; if none is usable the contract-level analysis is cleared (`clear_contract_analysis`).
#### Changed (6.7)
- Clause explanations are written in the third person with the clause's own party names and keep who does what, conditions and limits. A text that fails a check gets one retry that names the problem. "[Party]" placeholders become "a party" / "the other party".
- The number check also reads numbers written as words ("two", "twenty-four").
- Payment descriptions are a clean phrase plus the clause title when needed ("you shall repay (training bond)", "monthly instalments (fees)"), which also changes reminder titles.
- The one-sided indemnity risk names who indemnifies whom.
#### Fixed (6.7)
- The seed gave unfinished demo documents a running job that the worker then failed (no PDF). They now get no job, and their status comes from the document.

### Phase 5 — RAG (completed 2026-11-14)
#### Added
- Step 5.1: sentence-transformers 6.3.0, torch 2.15.0, chromadb 1.5.9. `app/rag/embeddings.py`: model loaded once per process, offline-first, normalised vectors, bge query instruction, real token counts with a warning for passages over the model's limit. Settings `EMBEDDING_MODEL`, `EMBEDDING_DEVICE`.
- Step 5.2: `app/rag/vector_store.py` — ChromaDB on disk (`CHROMA_DIR`, telemetry off), one collection per embedding model, user/contract-filtered search, delete by document or user. Worker stage `embedding` (after chunking; model loaded at start-up). Vectors removed when documents, contracts or accounts are deleted. `scripts/reindex.py` (chunks from stored pages, vectors, leftovers, `--rechunk`, `--check`, `--test`); `scripts.seed` runs it (`--no-index` to skip). `clean.mark_continuations()`.
- Step 5.3: `app/rag/retrieval.py` — scope from MySQL, filtered vector search, MySQL double-check, relevance gate (per-model threshold) and coverage gate, top 5 sources. `eval/rag_cases.json` (60 questions) and `scripts/rag_eval.py` → `docs/rag-evaluation.md`. Settings `RETRIEVAL_TOP_K`, `RETRIEVAL_FINAL_K`, `RELEVANCE_THRESHOLD`, `MIN_COVERAGE`. Default model all-MiniLM-L6-v2 at 0.20 / 0.25.
- Step 5.4: `app/rag/llm.py` — one interface for Ollama (default, local), Gemini (optional, key in a header) and a fake for tests; generate and stream; errors as `LLMError` codes (`LLM_UNAVAILABLE`, `LLM_MODEL_MISSING`, `LLM_TIMEOUT`, `LLM_BUSY`, `LLM_NOT_CONFIGURED`, `LLM_ERROR`). `app/rag/answer.py` — system prompt with rules, prompt-injection fence, `NOT_IN_DOCUMENTS` refusals, citation parsing and strict attribution, `answer()` and `stream_answer()`. Settings `LLM_PROVIDER`, `LLM_MODEL`, `OLLAMA_BASE_URL`, `GEMINI_MODEL`, `GEMINI_API_KEY`, `LLM_TEMPERATURE`, `LLM_MAX_TOKENS`, `LLM_CONTEXT_TOKENS`, `LLM_TIMEOUT_SECONDS`. httpx2 is now a runtime dependency.
- Step 5.5: chat API — 8 endpoints under `/api/v1/chat` (sessions with scope, ask, Server-Sent Events stream with Stop, feedback); follow-up rewriting; sources copied into `chat_message_sources` with the best-matching page; `503`/`504` for LLM or index problems with nothing saved. ChromaDB server mode (`CHROMA_MODE`, `CHROMA_HOST`, `CHROMA_PORT`, decision D7) and a `chroma` entry in `.claude/launch.json`. `get_session_factory` dependency.
- Step 5.7: Postman folder "6. AI Assistant" (13 requests: chat with scope, cited answer on page 2, follow-up rewrite, refusal, streamed answer parsed from Server-Sent Events, feedback, history, rename, delete); 60 s limit for LLM questions; 77 requests in all.
- Step 5.6: `scripts/rag_eval.py --answers` — every evaluation question through the full pipeline per LLM, judged on decision, cited page, exact facts and unsupported numbers; results in `docs/rag-evaluation.md`.
#### Changed
- Default LLM is now llama3 (8B) — 59/60 vs 54/60 for llama3.2 in the answer evaluation.
- Prompt: when the sources give different answers for different situations, give each.
- Chunks no longer cross a page break unless the sentence continues.
- The vector index runs as a ChromaDB server by default (embedded mode for tests and the evaluation).
#### Fixed (5.3)
- `get_embedder()` ignored a changed `EMBEDDING_MODEL`; hyphenated words split in the coverage check.
#### Fixed
- Alembic's logging setup no longer silences the app's loggers when migrations run in the same process (tests).

### Phase 4 — Document processing (completed 2026-11-14)
#### Added
- Step 4.1: pypdfium2 5.15.2, pytesseract 0.3.13, Pillow 13.0.0, fpdf2 2.9.0; Tesseract 5.5.4 (`brew install tesseract`, English). `scripts/make_samples.py` writes 5 fictional sample contracts to `backend/samples/` (typed rental, NDA, job offer; a scanned rental agreement; a typed service agreement with a scanned annexure) plus `samples/ground-truth/*.txt`, byte-identical on every run.
- Step 4.2: `app/processing/extract.py` — per-page text with pypdf; pages with < `OCR_MIN_CHARS` letters/digits are rendered (pypdfium2, `OCR_DPI`), despeckled (3×3 median) and OCR'd with Tesseract (`OCR_LANG`); the longer text wins. Limits: `MAX_PDF_PAGES` (also checked at upload: `400 PDF_TOO_MANY_PAGES`), `OCR_PAGE_TIMEOUT_SECONDS`, `EXTRACT_TIMEOUT_SECONDS`, `OCR_MAX_PIXELS`. Error codes `PDF_PASSWORD_PROTECTED`, `PDF_DAMAGED`, `PDF_NO_PAGES`, `PDF_TOO_MANY_PAGES`, `OCR_UNAVAILABLE`, `OCR_TIMEOUT`, `OCR_FAILED`, `EXTRACT_TIMEOUT`.
- Step 4.3: `app/processing/clean.py` — `clean_pages()`: NFC, ligatures, curly quotes, invisible/control characters and extra spaces; repeated headers/footers (on ≥ 60% of pages, digits ignored, OCR differences allowed); page numbers in 8 styles; OCR junk; line-end hyphens (kept for compounds like "self-employed"); wrapped lines joined into paragraphs (headings, numbered clauses, bullets and "Label:" lines start new ones; "Rs.", "No." don't end sentences); `continues` flag for sentences running onto the next page.
- Step 4.4: `app/processing/chunk.py` — `chunk_document()`: pages joined with a character → page map (chunks know `page_start`/`page_end`, also across page breaks); recursive splitting at paragraph → sentence → clause → word boundaries (abbreviations skipped); packing to `CHUNK_SIZE` (900) with `CHUNK_OVERLAP` (150, must be < half the size); headings kept with their clause; `vector_id` and estimated `token_count` per chunk.
- Step 4.5: worker process `python -m app.workers.processor` (`--once` to empty the queue and exit; Ctrl+C/SIGTERM finish the current job first). Jobs claimed with `FOR UPDATE SKIP LOCKED`; extraction in a killable child process (`app/workers/isolated.py`); clean → chunk → pages and chunks saved in one transaction; stages/progress/status updated for polling; file problems fail at once, other errors retried with back-off (`JOB_MAX_ATTEMPTS`, `JOB_RETRY_BACKOFF_SECONDS`); heartbeat + stale-job recovery (`JOB_HEARTBEAT_SECONDS`, `JOB_STALE_SECONDS`). Migration `f31bee8b6aba` adds `processing_jobs.attempts`, `worker_id`, `heartbeat_at`, `run_after`. A failed first upload leaves a `draft` contract; "Try again" puts it back to `processing`.
- Step 4.6: `GET /documents/{id}/chunks` (paginated; 409 `TEXT_NOT_READY` / `PROCESSING_FAILED`); `page_count` and `chunk_count` in `GET /documents/{id}/status`. Postman: the Documents folder now follows uploads through the worker (poll until done, page text, chunks, failure → Try again → delete; 64 requests); fixtures are real sample contracts plus `blank-pages.pdf`; the generator is committed as `postman/build_collection.py`.
- Step 4.7: `scripts/quality_report.py` → `docs/processing-quality.md` (WER, exact key facts, paragraphs, chunk stats, timings, OCR stress test). OCR improvements from it: **deskew** of tilted scans (`OCR_MAX_SKEW_DEGREES`, default 5) and a **second, stronger clean-up for low-confidence pages** (`OCR_RETRY_CONFIDENCE`, default 85); Tesseract confidence saved per page (`document_pages.ocr_confidence`, migration `836b7ddbadbc`) and returned by `GET /documents/{id}/pages/{n}`.

### Phase 3 — FastAPI backend (completed 2026-11-13)
#### Added
- FastAPI app (`app/main.py`) under `/api/v1`, Swagger at `/docs`, ReDoc at `/redoc`, OpenAPI at `/api/v1/openapi.json`.
- `GET /api/v1/health` — 200 when MySQL answers, 503 when it doesn't.
- One error format for every error (`app/core/errors.py`): our own `AppError`, 404/405, 422 validation (simplified field list) and safe 500s that hide tracebacks.
- `X-Request-ID` on every response (also on 500s); CORS limited to the frontend's origins; `DbSession` dependency (`app/api/deps.py`).
- Dependencies: FastAPI 0.162.5, Uvicorn 0.54.0, httpx2 2.16.0 (test client). `backend` entry in `.claude/launch.json`.
- `POST /api/v1/auth/register`: Pydantic schemas (`app/schemas/user.py`) with the frontend's password rules, trimmed name, lowercased email, unknown fields rejected; `UserOut` without any password field; 201 / 409 `EMAIL_TAKEN` (also for simultaneous sign-ups) / 422. Default `user_settings` row created.
- Authentication (step 3.3): `POST /auth/login`, `GET /auth/me`, `POST /auth/refresh`, `POST /auth/logout`. 15-minute HS256 access tokens (only `sub`, `type`, `iat`, `exp`); refresh tokens stored as SHA-256 hashes with device label, 8 h or 30 days (`remember_me`), rotated on use, reuse revokes all sessions. `CurrentUser` dependency (401 + `WWW-Authenticate: Bearer`; codes `NOT_AUTHENTICATED`, `INVALID_TOKEN`, `TOKEN_EXPIRED`). Lockout: 5 failures in a row per email → 429 for 30 s with `Retry-After`. Same 401 and timing for unknown email / wrong password / disabled account. `JWT_SECRET_KEY` (≥ 32 chars) required in `.env`. PyJWT 2.15.1.
- Contracts CRUD (step 3.4): `GET /contracts` (search incl. type labels with literal `%`/`_`, status tabs + `status_counts`, type/risk/favourite filters, 5 sort fields with empty values last, clamped pages), `POST` (201 + `Location`), `GET /{id}` (everything the details page shows), `PATCH` (only sent fields; recomputes status; verifies matching key terms), `DELETE` (204, cascades), favourite / archive / restore, `POST /contracts/bulk`. Ownership: other users' contracts are 404. `open_risks` is a computed column; date-driven statuses refresh as the calendar moves; `APP_TIMEZONE` (Asia/Kolkata) defines "today" (seed uses it too).
- Safety net test: every endpoint must require sign-in except an explicit public list.
- Step 3.5: reminders (list with filters, badge count, create/edit with date rules, complete/reopen, snooze from today when overdue, soft delete + restore), portfolio risks (filters, most severe first, summary, review status with live open count), key terms (verify, correct), `GET /dashboard` (all Dashboard numbers in one response), my account (profile, change password → other devices signed out, preferences, devices with "this device", sign out one/others, JSON export without hashes, account deletion needing email **and** password). Access tokens carry `sid`. Activity log entries for new reminders.
- Step 3.6 file uploads: `POST /documents/upload` (multipart, 202 Accepted, server-side checks: magic bytes, damaged, password-protected, empty, size from `Content-Length` and while copying, per-user SHA-256 duplicates), documents list with tabs/search/sort, status, streamed PDF download with safe headers, page text, reprocess, delete rules. Random file names, private permissions, temporary-then-rename writes, files removed when documents, contracts or accounts are deleted. `app/core/storage.py`; pypdf 7.1.0, python-multipart 0.0.33; `UPLOAD_DIR`, `MAX_UPLOAD_MB`.
- Step 3.7 Postman: `postman/ClauseWise.postman_collection.json` (56 requests in 8 folders, collection-wide and per-request test scripts, Bearer auth from `{{accessToken}}` saved by Login, self-contained run that deletes its own account), local environment, upload fixtures, `postman/README.md`. Runs with Newman 6.2.1.
- `app/core/security.py`: shared bcrypt hashing and password rules (the seed uses it too). `UtcDateTime` schema type: API times end in `Z`. `422 INVALID_JSON` for bodies that aren't JSON. email-validator 2.3.0.

#### Fixed
- PDFs written with default permissions were readable by other accounts on the machine — now `600`.
- Reminder endpoints returned 500 (`as_row` renamed by a careless text replace) — found live via the request id in the log; covered by tests now.
- PATCH with only `expiry_date` earlier than the stored `effective_date` returned 500 (the database CHECK caught it) — now a 422 naming `expiry_date`, checked before anything changes.
- Validation errors from two-field rules had an empty `field`; they now name the field to fix.
- `currency: "usd"` was rejected (pattern checked before uppercasing) — now accepted as `USD`.
- A crash's 500 response lacked `X-Request-ID` (crashes are answered outside the middleware) — found by a test.

### Phase 2 — Database (completed 2026-11-13)
#### Added
- Database design v0.2: 8 changes found by comparing the design with the frontend (portfolio reports, chat Stop/feedback, user settings, sign-in devices, login lockout, password reset, notification read state).
- `backend/` skeleton: Python 3.11 virtual environment; exact-version `requirements.txt` (SQLAlchemy 2.1, Alembic 1.20, PyMySQL 1.2, pydantic-settings 2.16, bcrypt 5, pytest 9); `.env.example`; `app/core/config.py` (validated settings, password kept as `SecretStr`, safe URL building); `app/db/session.py` (connection pool + `get_db`); `scripts/check_db.py` with plain-language connection errors.
- SQLAlchemy models for all **22 tables** (`backend/app/models/`), MySQL ENUMs that match the frontend's values, exact `DECIMAL` money, UTC timestamps with `ON UPDATE`, 29 foreign keys (24 cascade, 5 set-null), 32 indexes including a FULLTEXT search index, and 22 CHECK rules. Design doc v0.3.
- `ruff` linter (`.venv/bin/ruff check .`) and `pyproject.toml`.
- Alembic set up (`alembic.ini` without secrets; `env.py` reads `.env`, compares types and defaults, `-x db=test` targets the test database). First migration `1a37eaf52546 create all tables` applied to `clausewise`.

- Seed: `frontend/scripts/export-seed-data.mjs` exports the Phase 1 mock data to `backend/seed/sample_data.json` (no passwords); `backend/scripts/seed.py` loads it in one transaction with dates shifted to today, `--reset` and `--test` options, bcrypt-hashed demo password from `SEED_DEMO_PASSWORD` (generated into `.env` if missing).

- Database test suite (`backend/tests/`, 46 tests): schema matches migrations, InnoDB/utf8mb4, delete rules, 9+ rejected bad rows, case-insensitive unique email, cascades (contract, user, clause) and kept history (reports, citations), exact money, Unicode, JSON, enums, UTC and `ON UPDATE`, `EXPLAIN` index checks for 7 app queries, seed correctness, settings safety. Each test runs in a transaction that is rolled back.

#### Fixed
- The generated `downgrade()` failed on MySQL (error 1553: an index needed by a foreign key can't be dropped). It now drops tables only, children first.

### Phase 1 polish
#### Added
- **Error states everywhere:** a shared `LoadError` ("Couldn't load … / Try again", announced to screen readers) and a `useAsync` hook. Risk Analysis, Reminders, Reports, a single report, the AI Assistant (history, contract picker, saved chat) and Settings (sign-ins, notifications, AI) used to stay on a skeleton forever when loading failed.
- **Failed saves roll back:** optimistic changes (risk status, reminder done/delete, favourite, "Mark as correct", chat scope) return to their old value with an error toast. Forms and confirm dialogs stay open with the user's input so they can retry.
- **Real notifications:** the bell lists reminders that are overdue or due within 7 days and recent AI results (analysis complete, risks found), each linking to the right page. "Mark all read" works and clicking an item marks it read.
- **"In-app alerts" setting works:** turning it off hides the bell dot and the sidebar Reminders badge right away.
- Dev-only tools: `simulateFailures(true|false)` (fault injection in `mockDelay`) and `runA11y()` (axe-core audit). Neither ships in production.

#### Fixed
- **Accessibility (axe-core, WCAG 2.1 AA):** text colours with too little contrast (`--fg-subtle`, danger text, dark-mode primary); visible labels not part of the accessible name ("p. 4" chips, account button, calendar days); calendar grid missing its `row` elements. Result: 0 violations, light and dark.
- `/ui-kit` and the 404 page kept the previous page's tab title.
- Upload progress polling crashed on a single failed status check; it now skips that check and retries.
- Two document requests skipped the shared `mockDelay`.

#### Removed
- `ComingSoonPage` and the mock notification list (all pages are built; notifications are real).

### Added — Phase 1 foundation
- `frontend/` app: Vite 8, React 19, TypeScript, Tailwind CSS v4, React Router 7, Lucide, Recharts, Framer Motion, React Hot Toast.
- Design tokens with light/dark themes and a persisted theme switcher (light / dark / system).
- UI components: Button, Card, Badge, RiskBadge, Input, Textarea, Select, Modal, Tabs, Skeleton, EmptyState, Avatar, PageHeader.
- App layout: collapsible sidebar, mobile navigation drawer, top bar with search (⌘K), notifications and account menus.
- Routes for all 12 pages (placeholders), `/ui-kit` design-system showcase, 404 page.
- Theme choice (Light / Dark / System) in the account menu — previously only the light/dark toggle was reachable.
- Browser tab title follows the current page (e.g. "Risk Analysis · ClauseWise").

### Added — Login and Registration
- `/login`: email and password (show/hide), "Keep me signed in" (localStorage, 30 days, vs sessionStorage, 8 h), a generic "Email or password is incorrect" error, **lockout after 5 failed attempts per email** with a countdown, a forgot-password flow with an identical confirmation for any email, and a **development-only** demo account helper.
- `/register`: name, email, password and confirmation with a live rules checklist, required terms acceptance, an "already exists → Sign in instead" message, and automatic sign-in.
- Split-screen `AuthLayout` (brand panel on desktop, theme toggle, its own Suspense).
- **Protected routes:** `RequireAuth` redirects signed-out visitors to `/login` and returns them to the page they wanted after sign-in; it also signs out automatically when the session expires. `PublicOnly` keeps signed-in users out of the login pages. Sessions are restored on reload.
- Mock auth service (`services/auth.ts`) with a JWT-shaped token; Sign out in the top bar and account deletion now really end the session. Settings' password change and profile email now use the account store.

### Fixed (found while testing)
- The lockout disabled sign-in for **every** email, not just the locked one.
- An explicit sign-out still showed "continue where you left off" (two redirects raced; now one, decided by the sign-out reason).
- Restored mock accounts got an empty password; they now get an unguessable random one.

### Added — Settings page
- `/settings` with sections in the URL (`?tab=`): a vertical list on desktop, a dropdown on phones.
- **Profile:** name, organisation and email with validation (including the "email already used" path); live avatar preview; Save and Discard; **unsaved-changes guard** (`useBlocker` + `beforeunload`). Saving updates the top bar, greeting and report header live.
- **Password & security:** change password (current / new / confirm, show-hide, live rule checklist, fields cleared after success); signed-in devices with "Sign out others".
- **Appearance:** Light / Dark / System, plus a **Reduce animations** switch (framer-motion `MotionConfig` + CSS; the OS setting is always respected).
- **Notifications** and **AI & privacy:** auto-saving switches and choices; "Show sources" is locked on by design; plain-language note on how documents are used.
- **Data & account:** export everything as JSON (no password included); delete account behind a type-your-email confirmation (demo: nothing is deleted).
- New `Switch` UI component, `services/settings.ts`, `useCurrentUser` hook.

### Fixed
- Avatar initials use first + last name ("Priya S. Rao" → PR).

### Added — Reports page
- `/reports`: generator for a **contract report** (choose a contract and sections: summary, key terms, risks, clauses, payments & dates) or a **portfolio summary**, with step-by-step progress. Saved-reports list with delete confirmation. `/reports?contract=101` (from "Generate report") pre-selects the contract.
- `/reports/:id`: document-style report with page references to the original PDF and an AI disclaimer. **Save as PDF** uses the browser's print dialog with print styles: app shell hidden, A4 margins, light theme while printing, no page breaks inside items. **Regenerate** makes a new snapshot from current data.
- Reports are JSON snapshots (`reports.content`): later contract changes don't alter a saved report.
- `services/reports.ts`; generated reports appear in the activity feed.

### Fixed
- Report section checklist order now matches the printed order. Delete wording fits portfolio reports. The report header logo no longer squeezes the title on phones.

### Added — Reminders page
- `/reminders`: summary (overdue / next 7 days / later), search, type filter, and tabs (To do / Overdue / Completed / All). The list is grouped Overdue → Today → Next 7 days → Later → Completed.
- One-click done (with Undo), snooze 1 day or 1 week (overdue items snooze from today), edit, and delete with Undo instead of a confirmation dialog. Auto-created reminders are marked "Auto".
- Month calendar (Monday start): today marked, title chips on wider screens and coloured dots on phones, day panel with "Add" pre-filled to that date, prev / next / Today, and arrow-key navigation with a single tab stop. View, month and day are kept in the URL.
- Shared `ReminderFormModal` for create and edit (validation, optional contract link), now also used by Contract Details; the old `ReminderModal` was removed.
- `services/reminders.ts` is now the single owner of reminder changes; the Dashboard and Contract Details use it.
- **Live sidebar badge** (overdue + due within 7 days) via `useSyncExternalStore` and mock-db change events. It replaces the hard-coded "3".

### Fixed
- Calendar "Today" (and arrow keys across months) left the wrong month: two URL updates in one click overwrote each other. They are now one combined update.
- Contract timeline: duplicate React keys when a reminder shared a date and title with an event.

### Added — Risk Analysis page
- `/risk-analysis`: severity tiles that double as filters, open risks by category (clickable bars), and riskiest contracts with score meters. Severity and category cross-filter each other.
- Status tabs (Open / Reviewed / Accepted / Dismissed / All) with counts, search, pagination, all in the URL. Dashboard links such as `?level=critical` work.
- Risk cards show the contract and source clause, a page reference that opens the extracted text, a review status with Undo, and "Ask AI about this". CSV export of the filtered list.
- Reviewing a risk updates the tiles, tabs and riskiest-contracts counts at once, and the Dashboard's open-risk count.
- Shared `RiskCard` component, now also used by the contract Risks tab.

### Fixed
- The contract and clause line under a risk title no longer leaves a dangling "·" when it wraps on phones.

### Added — AI Assistant page (mock RAG)
- `/assistant` and `/assistant/:sessionId`: chat history (new, rename, delete), a scope picker (all contracts or selected ones), suggested questions based on contract type, and a composer (Enter to send, Shift+Enter for a new line, auto-grow, 1,000-character limit).
- Answers stream word by word with Stop (keeps the partial answer, marked as stopped). Inline `[n]` citations highlight their source card, and source cards open the extracted text at the cited page. Copy and thumbs up / down on each answer.
- Mock RAG (`services/mockRag.ts`): retrieval limited to the scope, a relevance threshold plus a question-coverage gate, a refusal when evidence is missing, summary and risk intents, and multi-contract answers.
- RAG evaluation set (`services/ragEval.ts`, 24 cases) available as `runRagEval()` in the dev console; 24/24 pass.
- Deep links: "Ask AI" buttons (`?contract=…&q=…`) start a scoped chat and ask automatically.
- Safe rendering: bold, bullets and citations are built as React elements, so no HTML is injected.

### Fixed
- The page was remounted when `/assistant` became `/assistant/3` (two routes, and a layout keyed by URL), which lost the answer mid-stream. Now one optional-parameter route, with the layout keyed by route id.
- The message box measured itself before layout and stayed 160 px tall; it now re-measures when its width changes.
- "CEO's salary" answered with an employee's salary; fixed with a coverage gate. Generic question words ("explain", "clause", "means") no longer cause false refusals.
- Source cards overflowed on phones (grid without `grid-cols-1`).
- A Stop pressed before any text arrived no longer saves an empty answer.

### Changed — Performance: code splitting
- Pages are lazy-loaded (`React.lazy` + `Suspense`), one chunk per page. First load drops from 1,070 kB to 539 kB (323 → 173 kB gzipped); Recharts (≈390 kB) loads only with the Dashboard.
- Sidebar links preload their page on hover or keyboard focus.
- New `PageFallback` (skeleton + top loading bar) and `RouteError` (crash / failed chunk → Reload or Go to dashboard, shown inside the app shell; technical details only in development).
- `chunkSizeWarningLimit` set to 600 kB, just above the framework baseline, so a heavy library leaking into the main bundle still warns.
- `.claude/launch.json`: `frontend-prod` runs the production build (`vite preview` on port 4173).

### Added — Document Management page
- `/documents`: every uploaded file across all contracts, with stats (documents, pages read / OCR, storage used against a 1 GB meter, items needing attention).
- Status tabs (All / Processed / Processing / Failed) with counts, debounced search over file and contract names, sorting, pagination — all in the URL.
- Live status: processing rows show the current stage and progress and refresh every 2 s until done.
- Row actions: view extracted text, open contract, download (Phase 7 notice), try processing again (failed files), and delete with a confirmation that explains the consequences. You can't delete a contract's only document; deleting a failed first upload also removes its empty draft contract.
- Table on desktop (Uploaded column folds under the file name below 1280 px) and cards on phones.
- `listDocuments` / `deleteDocument` in `services/documents.ts`.

### Added — Document Upload page
- `/upload`: drag-and-drop or file picker, up to 10 PDFs at once.
- Checks in the browser before upload (`lib/pdf.ts`): real file type from the `%PDF-` magic bytes, 20 MB limit, empty files, password-protected PDFs (`/Encrypt`), scanned-PDF detection (no `/Font` → OCR badge), page count, and a SHA-256 fingerprint for duplicate detection (in the list = blocked; uploaded before = warning with a link).
- Per-file details: add as a new contract (title, type guessed from the file name, other party) or as a new version of an existing contract (`/upload?contract=101` pre-selects it).
- Upload progress with Cancel (`AbortController`), then live processing stages (reading text / OCR → splitting → indexing → AI analysis) by polling a status service; failed files show the reason and Try again.
- Mock upload pipeline (`services/documents.ts`) that mirrors the planned 202 + background job + status polling design. Jobs finish even after leaving the page; new contracts appear on the Dashboard, the Contracts list, and the activity feed.
- Warns before closing the tab during an active upload.

### Fixed
- Two identical files added at the same moment were both accepted (race condition): the duplicate check now runs inside React's functional state update.
- Document ids came from a module-level counter that reset on hot reload, which gave two documents the same id. Ids are now "largest stored id + 1".
- Contracts whose analysis failed (status Draft) showed "Analysing…" and template clauses. They now show "Not analysed", an "Analysis failed — upload again" card, and disabled AI actions.

### Added — Contract Details page
- `/contracts/:id` with breadcrumb, favourite, Ask AI / Generate report links, and an actions menu (edit, add reminder, archive / restore, delete). The active tab is stored in the URL (`?tab=risks`).
- **Overview:** AI summary + expandable detailed summary, key terms with page references, a low-confidence warning and "Mark as correct", payment obligations, a risk score meter, and the contract's reminders.
- **Clauses:** filter chips by clause type, search, a plain-English explanation first with the original wording on demand, copy, Ask AI, a linked-risk badge, and AI confidence.
- **Risks:** legal disclaimer, severity stripe + badge, category, "What you can do" recommendation, and a review status (open / reviewed / accepted / dismissed) that updates the Dashboard's open-risk count.
- **Documents:** file info, OCR badge, extracted-text viewer with page navigation; every "p. N" chip opens the document at that page.
- **Timeline:** all key dates (start, payments, notice deadline, expiry, your reminders) with a "Today" divider; one-click reminder pre-filled from an event.
- Edit-details form with validation (corrected values become "Verified"; status is recalculated from dates), reminder form, and delete confirmation.
- Loading skeleton, not-found state (`/contracts/999`, `/contracts/abc`), and a processing state that shows the pipeline stages.
- Mock AI analysis per contract type (`mocks/contractDetails.ts`), plus `services/contractDetails.ts` and `hooks/useContractDetails.ts`.

### Fixed
- Mock notice periods now match their auto-reminders (the lease notice deadline was inconsistent with the Dashboard).
- Detail pages get their own browser-tab title (it showed "All Contracts").

### Added — All Contracts page
- `/contracts`: status tabs with live counts, debounced search, type / risk / favourites filters, sort dropdown + sortable column headers, pagination — all stored in the URL.
- Table (desktop) and card list (phones); star to favourite (optimistic update); row "⋯" menu (view, ask AI, favourite, archive / restore, delete).
- Bulk select with archive / delete; archive toast with Undo; delete confirmation dialog listing affected contracts.
- Export CSV of all matching contracts (formula-injection safe, UTF-8 BOM for Excel).
- Empty states for no contracts, no matches, and empty tabs; loading skeleton; dims old rows while refetching.
- Reusable UI: `DropdownMenu` (portal, keyboard navigation, flips upward), `Pagination`, `Checkbox`; hooks `useDebounce`, `useContractQuery`.
- Shared in-memory mock database (`mocks/db.ts`) used by Dashboard and Contracts services.

### Fixed
- Restoring an archived contract now recomputes its status from dates (it was always set to Active).
- `PageHeader` actions no longer stack vertically when the title wraps.

### Added — Dashboard page
- `/dashboard`: greeting, an attention banner (overdue / due this week / critical risk), and 4 KPI cards that link to filtered pages.
- Charts: upcoming expiries per month (Recharts, with hover tooltip listing the contracts), risk overview as a segmented bar with legend counts, and contracts by type as ranked bars.
- Upcoming deadlines list with "Mark done" (animated removal + toast), a "Needs attention" table of the highest risk scores (stacked list on phones), and a recent-activity timeline.
- Loading skeleton and error state with retry.
- Mock data layer: `mocks/contracts|reminders|activity.ts` (dates relative to today), `services/dashboard.ts`, `hooks/useDashboard.ts`, `lib/format.ts` (INR lakh/crore, relative dates).
- Colour-blind-safe chart risk tokens (`--risk-*`) for light and dark themes.
- `/contracts/:id` placeholder route so dashboard links work before Contract Details exists.

### Fixed
- Mobile navigation drawer now closes with Escape, locks background scrolling while open, and closes automatically when the window widens to desktop size.

## [0.0.0-planning] — 2026-11-11
### Added
- Phase 0 planning documentation: requirements, architecture, database design, API plan, RAG workflow, roadmap, testing strategy, deployment strategy.
- README, TASKS, CHANGELOG, `.gitignore`.
- Git repository initialized.
