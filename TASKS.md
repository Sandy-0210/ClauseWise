# ClauseWise — Task Tracker

Statuses: `Not Started` · `In Progress` · `Testing` · `Completed` · `Blocked`
A task is marked **Completed** only after verification.

## Phase 0 — Project Planning
| # | Task | Status |
|---|---|---|
| 0.1 | Inspect project directory and environment | Completed |
| 0.2 | Requirements document (functional + non-functional) | Completed |
| 0.3 | System, frontend, backend architecture | Completed |
| 0.4 | Database ER diagram and schema | Completed |
| 0.5 | API endpoint plan | Completed |
| 0.6 | RAG architecture | Completed |
| 0.7 | Folder structure | Completed |
| 0.8 | Roadmap, testing strategy, deployment strategy, challenges | Completed |
| 0.9 | README, TASKS, CHANGELOG, .gitignore, Git init | Completed |
| 0.10 | Your review and approval of Phase 0 | Completed |

## Phase 1 — Frontend
| # | Task | Status |
|---|---|---|
| 1.1 | Vite + React + TS + Tailwind setup | Completed |
| 1.2 | Design system & theme (light/dark) | Completed |
| 1.3 | App layout (sidebar, topbar, mobile) | Completed |
| 1.4 | Login page | Completed |
| 1.5 | Registration page | Completed |
| 1.6 | Dashboard | Completed |
| 1.7 | All Contracts | Completed |
| 1.8 | Contract Details | Completed |
| 1.9 | Document Upload | Completed |
| 1.10 | Document Management | Completed |
| 1.11 | AI Assistant (mock) | Completed |
| 1.12 | Risk Analysis | Completed |
| 1.13 | Reminders | Completed |
| 1.14 | Reports | Completed |
| 1.15 | Settings | Completed |
| 1.16 | 404 + responsive polish + frontend approval | Completed |

## Notes
- 2026-11-30: **Phase 8 approved**.
  - **Tests:** 688 pytest (98%), 117 Vitest, 6 Playwright journeys.
  - **Security:** 47 security tests, rate limits, security headers.
  - **Checks:** the AI evaluation re-run with no regression, and a performance check.
  - **Release:** merged into `main` and tagged `v0.8-tested`.
  - **Next:** Phase 9 (deployment), after your go-ahead.
  - **Carried over to Phase 9:**
    - chromadb CVE-2026-45829 (private network, upgrade when fixed);
    - NFR-4's AI targets measured again on the deployment hardware;
    - proxy / uvicorn trust for rate limits;
    - CSV tab/CR cells (Low);
    - plainer service-down wording;
    - clean-up of old login attempts and refresh tokens;
    - Gemini never run live.
- 2026-11-26 (8.9): performance on this MacBook Air (M4, 16 GB, llama3 locally): API p95 7 ms ✅; 20-page PDF searchable in 1.6 s but 86 s with the AI analysis ❌; first word 1.4–3.1 s on the demo, up to 7.4 s on a dense 20-page contract ❌. The two AI misses are accepted (your decision) and measured again in Phase 9. Final regression: 688 pytest (98%), 117 Vitest (28%), 6/6 e2e, lint, types, build, audits clean (chromadb as accepted). **Found & fixed:** the raw-HTML test inflated frontend coverage (75% shown, 28% real).
- 2026-11-25 (8.8): 6 Playwright journeys pass against the full stack in about 2 minutes (installed Chrome, no browser download, your choice): full journey to a cited llama3 answer and account deletion, session ended, API and AI down, phone width. 3 deliberate bugs caught, the last after the phone check was made stricter. No app bug found; nothing left behind.
- 2026-11-25 (8.7): AI evaluation re-run on the final code, the same as before: llama3 59/60 (the same training-bond miss), 43/43 right page, 13/13 refused, 0 unsupported numbers; analysis unchanged; T-SEC-02 on the real index: another account gets 0 passages. No regression, nothing to fix.
- 2026-11-24 (8.6): rate limits per IP: sign-in 10/min, sign-up 5/h, renewal 30/min, upload 30/h, AI 20/min → 429 with the wait, shown by the frontend. 688 pytest, 117 Vitest. **Found & fixed live:** uvicorn trusted a typed X-Forwarded-For from localhost → the API runs with `--no-proxy-headers` in development (restart it with the README command). Counts are in memory (one process); Phase 9 notes the proxy setup.
- 2026-11-24 (8.5): security tests: 47 new, 676 pytest; every endpoint refuses another user's ids like missing ones. **Fixed:** security headers on every API answer. **Accepted for development (your decision):** chromadb 1.5.9 has an unpatched critical advisory (CVE-2026-45829); keep it on localhost and stop it when not developing; Phase 9 moves it to a private network. Lockout rate → 8.6. Open (Low): CSV cells starting with a tab or CR. No secrets in git history; npm audit 0.
- 2026-11-24 (8.4): 39 React component tests (jsdom) for sign-in / sign-up, Contracts filters + empty and error states, answer citations, upload stages; 5 bugs put in on purpose were all caught. 113 Vitest, frontend line coverage 15% → 28%. No app bug found. jsdom 29.1.1, because 30+ needs Node 24.15 (this machine: 24.11).
- 2026-11-24 (8.3): every migration now runs up and down on an empty database with each run (`clausewise_migrations`, created once by MySQL root); account deletion is checked across all 22 tables. **Found & fixed:** the 67 demo clause explanations showed no "AI-written" label (no source saved before 6.6) → data migration `0788ae8caae0` + seed. 629 pytest.
- 2026-11-24 (8.2): gaps G1–G7 closed — 625 pytest (+24), backend coverage 98%; 74 Vitest (+14), frontend services 89%. No app bug found; one 8.1 gap (failed analysis) turned out to be tested already.
- 2026-11-24 (8.1): coverage measured — backend **97%** (601 pytest, line + branch), frontend services 81% but components / pages / hooks 0% (60 Vitest). 8 of the 10 strategy test cases have automated tests; T-RAG-01/02 answers are checked only by the llama3 evaluation. Gaps for 8.2: worker error paths, Gemini streaming, ChromaDB unreachable, two race / failure paths, frontend service error paths (`docs/testing-report.md` §3).
- 2026-11-22: **Phase 7 approved** — the frontend runs on the real API end to end (cookie sign-in, uploads, analysis, assistant with streaming and Stop, search by meaning, compare, reports), the mock layer is removed, and the journey, layout and accessibility checks pass. Merged into `main`, tagged `v0.7-integrated`. Next: Phase 8 (testing), after your go-ahead. Carried over: plainer end-user wording for service-down messages (Phase 9); reloading while the API is down shows the login page; "[1-5]" range markers shown as typed; Gemini never run live; risk perspective setting; clean-up of old login attempts / refresh tokens (Phase 9).
- 2026-11-20 (7.9): the full journey through the real screens with the whole stack — register → upload (real stages, analysed) → contract page → Ask AI (cited answer) → reminder → report → delete account — all passed. 15 pages at 375 / 768 / 1280 px: nothing wider than the screen. axe-core (WCAG 2.1 AA): 0 violations on 15 app pages in light and dark, and on login / register after two contrast fixes (a selected filter chip's count; the sign-in brand panel in dark mode). Automated: 601 pytest, 60 Vitest, Newman 0 failures (827 assertions), lint, build, no migration drift.
- 2026-11-20 (7.8): the Phase 1 mock layer is gone (`mocks/`, `mockApi`, `mockRag`, `ragEval`, the seed export script); `backend/seed/sample_data.json` is now the one source of the demo data. Error states checked by stopping real services: session ended by the server → "Your session ended" (live at last), search index down → the API's reason in the assistant and on Search, then Try again recovers, API down → every page "Couldn't load … / The server is having trouble" with Try again, still signed in, recovers. Ollama was not stopped (it's the user's app); the same 503 path was exercised with the index down. Phase 9 notes: the index-down message shows a developer command; reloading while the API is down shows the login page until it's back.
- 2026-11-19 (7.7): Reports use the real API; the API now takes the chosen sections, adds the notice deadline and next payments to the key dates, lists expiring contracts with their real date and auto-renewal, and gives each listed report its risk level. Printed reports mark AI-written clause explanations. Every page now uses the API; the Phase 1 mock files are still in the code until 7.8 removes them.
- 2026-11-15 (7.6): the AI Assistant and the new Search page use the real API; answers stream token by token through the Vite proxy (32 updates over 11.7 s for one answer), Stop keeps the partial answer. **Found live & fixed in the backend:** (1) llama3 sometimes puts a citation on the wrong passage → `correct_citations` moves it to the passage the sentence came from (answer evaluation re-run: right page cited 42/43 → 43/43, 59/60 fully correct; one fact now missing in a different answer, model wording, not citations); (2) the refusal code NOT_IN_DOCUMENTS was streamed to the screen and saved on Stop → held back. Known: a range marker like "[1-5]" is shown as typed (the answer is marked not grounded). Still mock: Reports (7.7).
- 2026-11-15 (7.5): Contract Details, Risk Analysis and the new Compare page use the real API; checked live with two analysed uploads (+ one watched while processing). Clause explanations now always say who wrote them ("AI-written: check it against the clause" / "Your explanation"), with Explain again and Edit. Still mock: the AI Assistant (7.6) and Reports (7.7).
- 2026-11-15 (7.4): uploads, processing status, the Documents page, page text, downloads and the OCR warning use the real API; checked live with a typed lease, a heavily dusty scan (OCR 76% / 64% → "Hard to read" on both pages), a new version, a blank PDF (fails, Try again fails again, deleted with its draft) and a duplicate (refused, links to the contract). The Documents page loads every document (100 per request) and filters in the browser: fine for a personal collection, move to the server if libraries get large. The contract page's Documents tab still lists Phase 1 mock files until 7.5 (its Download button already uses the API).
- 2026-11-15 (7.3): Contracts list, Dashboard, Reminders page, sidebar badge and notifications bell use the real API; checked live with a throw-away account (an analysed upload, two hand-made contracts, a reminder). Contract Details (7.5), Upload / Documents (7.4), Risk Analysis (7.5), Assistant (7.6) and Reports (7.7) still show Phase 1 mock data; their archive / delete / favourite buttons already call the API. Read notifications are remembered per browser (no notifications table).
- 2026-11-15 (7.2): sign-in and Settings use the real API; the rest of the app still shows the Phase 1 mock data until 7.3–7.7, so a new account sees the demo contracts for now. Signing out another device (or a password change elsewhere) takes effect within 15 minutes here: the API checks an access token's signature and expiry, not its session (a short-lived-token trade-off). Settings → Notifications still copies "In-app alerts" into the mock store for the bell and badge until 7.3.
- 2026-11-15 (7.1): the API client, mappers and "data changed" signal are in place and tested (Vitest, 15 tests); the pages still use the mock layer until their own steps. Refresh token in the `cw_refresh` httpOnly cookie, checked live in the browser through the Vite proxy: not in the JSON, invisible to page scripts, renewed silently after a fake expiry, restored after a reload, ended by a cookie-only sign-out. Types widened to what the API really sends (several fields can be empty).
- 2026-11-15: **Phase 6 approved** — rules + LLM analysis of every upload (clauses, facts, payments, risks and score, summary, clause explanations with checked numbers, reminders), clause / compare / semantic search / report APIs; hand review of the AI texts; 66 endpoints, 577 pytest tests, Newman 0 failures with the whole stack. Merged into `main`, tagged `v0.6-ai-features`. Next: Phase 7 (integration), after your go-ahead. Carried over: label AI explanations "AI-written", OCR confidence warning below 85, remove the frontend mock layer; risk perspective setting; Gemini never run live.
- 2026-11-15 (6.8): Postman 97 requests in 10 folders (new **7. Contract analysis**: analysis results, clauses, explain again, key-term verify, risk review, compare, semantic search, reports); polls wait up to 4 min because each upload is analysed with llama3 (~40–70 s). Live run with ChromaDB server + API + worker + Ollama: **0 failures, 902 assertions** (3 min 19 s). **Found live & fixed:** deleting a contract's newest version left that version's risks, payments, reminders and score on the contract → the newest remaining version is analysed again (or the analysis is cleared if none is usable). Lesson: restart the API and worker after code changes; the first run used an API started before the fix.
- 2026-11-15 (6.7): every llama3 clause explanation and summary was read by hand (`docs/explanation-review.md`). Samples 25 → 31 of 35 correct, wrong 3 → 2; held-out demo 61/67 correct, 0 wrong. Fixes: third-person prompt, number words checked, one retry with feedback, placeholder repair, cleaner payment descriptions, indemnity risk names the sides. AI explanations are good, not guaranteed → label them "AI-written" in Phase 7. The seed no longer gives unfinished demo documents a job (the worker had failed the PrintHaus document on 2026-11-14; the row was repaired to match the seed on 2026-11-15). Live uploads through the API move to the 6.8 live run.
- 2026-11-14 (6.6): 66 endpoints. Correction to 6.5: AI explanations were NOT marked as AI-written until 6.6 added `clauses.plain_english_source` (migration `b8ca5249048d`).
- 2026-11-14 (6.5): the worker now analyses every upload (~30–60 s with llama3): clauses, facts, payments, risks, summary, up to 8 clause explanations, reminders. LLM text is used only if every number in it is in the contract or its facts; otherwise (or without a model) a template summary. Clause explanations can still be subtly wrong in meaning (e.g. a liability cap described as a time limit) — they're stored as AI-written; review them in 6.7.
- 2026-11-14 (6.4): risks 7/7 required on the samples with 0 false alarms on 14 fair clauses; demo contracts 13/17 (that list was seen first, so not held out). AI-suggested risks are off by default (`ANALYSIS_AI_RISKS`) — they mostly repeated the checklist and misjudged standard terms. Risk perspective is the weaker party; a client-side or landlord-side view would need a setting (later).
- 2026-11-14 (6.3): facts 26/26, contract fields 18/18, payments 4/4 (precision 100%) on the samples; held-out demo facts that are written in their text 42/56 → 56/56 after the "made on" rule. The demo data's own entities include values its pages never mention (Phase 1 mock) — they aren't scored.
- 2026-11-14 (6.2): clauses 35/35 on the samples (type and page 100%); held-out check on the 14 demo contracts (other style, unnumbered headings): 67/67 found and paged, types 91% → 94% with the LLM fallback → 99% after two general rules. Saving clauses to the database comes with the worker stage in 6.5.
- 2026-11-14 (6.1): analysis ground truth for the 4 samples — 35 clauses, 26 facts, 18 contract fields, 4 payments, 7 required risks and 14 fair clauses that must not be flagged (`backend/eval/analysis_truth.json`). Baseline: 0% everywhere (the analysis is still a stub); `docs/analysis-evaluation.md` tracks progress.
- 2026-11-14: **Phase 5 approved** — retrieval (MiniLM + ChromaDB server, user-filtered, two gates), answers with citations from a local llama3, chat API with streaming/Stop/follow-ups/feedback; evaluation 59/60 fully correct; 56 endpoints, 438 pytest tests, Newman 0 failures with the whole stack. Merged into `main`, tagged `v0.5-rag`. Next: Phase 6 (advanced AI), after your go-ahead.
- 2026-11-14 (5.6): answer evaluation — llama3 59/60 fully correct (all 25 expected facts exact, 13/13 refusals, 0 unsupported numbers), llama3.2 54/60. The one llama3 miss cites the rent-increase passage for "renew automatically?" (answer right, page wrong). Gemini was not evaluated (no key).
- 2026-11-14 (5.5): a local run now needs MySQL + ChromaDB server + API + worker (+ Ollama). The first question after start-up takes ~4–20 s (models load); later ones 1–4 s, streamed first token ~1 s.
- 2026-11-14 (5.4): small local models often forget the `[n]` marker (2 of 7 answers on the first try). Fixed with a worked example + a reminder after the question, and a strict fallback: an uncited answer is attributed to one source only if **every number** and ≥ 70% of its key words are in it (flagged `citation_added`). Gemini support is written and unit-tested against a fake server, but has not been run against Google (no key).
- 2026-11-14 (5.3): retrieval finds the right page in the top 3 for 100% of 47 answerable questions; the retrieval gates refuse 10 of 13 unanswerable ones. The 3 left (joining bonus, non-compete in the NDA, CEO's salary) are *related* to real clauses — the LLM must refuse them (measured in 5.6). Chunks no longer cross a page break unless a sentence continues (demo chunks spanned up to 6 pages).
- 2026-11-14 (5.2): the demo documents give only 25 chunks for 14 contracts, and much of their text is shared boilerplate; first searches find the right contract type but often the wrong passage ("notice period" → renewal text). Step 5.3 measures this; the evaluation should lean on the real-looking sample contracts too.
- 2026-11-14 (5.1): our chunks reach **246 real tokens** (our estimate said 186) against all-MiniLM-L6-v2's limit of 256 — numbers like "1,50,000" split into many tokens. Longer chunks would lose their end silently; the embedder now logs it. bge-small-en-v1.5 reads 512. Scores differ per model (an off-topic question: 0.11 MiniLM, 0.35 bge), so the relevance threshold must be tuned per model in 5.3. "What is the CEO's salary?" scores high against an employee's salary clause with both models: similarity alone cannot refuse it.
- 2026-11-14: **Phase 4 approved** — worker process (extract with OCR + deskew → clean → chunk), 48 endpoints, 329 pytest tests, Newman 0 failures with the worker running, quality report. Merged into `main`, tagged `v0.4-processing`. Next: Phase 5 (RAG), after your go-ahead.
- 2026-11-14 (4.7): quality report in `docs/processing-quality.md` (`python -m scripts.quality_report --write`). Fixed: 100 DPI scans (31% → 2.4% word errors) and 3° tilt ("Rs. 1,50,000" read as "Rs. 4,50,000" → exact). Still hard: very dusty scans and phone photos (confidence ~64–67, some facts wrong) — they are flagged by `ocr_confidence`; **Phase 7: show a "hard to read, check the original" warning on pages below 85**.
- 2026-11-14 (4.3) known cleaning limits: a header printed on only one page can't be recognised as a header (mixed sample: the scanned annexure has none); a line without a full stop followed by a new sentence is joined ("To: …address" + next paragraph). When unsure, the cleaner splits a paragraph rather than gluing two together.
- 2026-11-14 (4.2 → solved in 4.5): a page that hangs inside pypdf can't be interrupted from Python, so the worker runs extraction in a child process that is killed at the deadline.
- 2026-11-14 (4.5): the seeded "Vendor Agreement — PrintHaus" job ("running", no PDF) is now recovered by the worker and fails with "The original PDF is missing…"; the contract becomes a draft. That ends the endless polling noted in Phase 1. Run the worker next to the API: `backend/.venv/bin/python -m app.workers.processor` (from `backend/`).
- 2026-11-14 (4.1): Tesseract 5.5.4 (eng). OCR on the scanned samples scores ~90% word similarity raw and **99–100% after a 3×3 median filter** (removes the dust specks), so 4.2 should despeckle before OCR.
- 2026-11-13: **Phase 3 approved** — FastAPI backend: 47 endpoints, JWT auth with refresh rotation, PDF uploads, 223 pytest tests, Postman collection (244 Newman assertions). Next: Phase 4 (document processing), after your go-ahead.
- Phase 9 follow-up: a scheduled clean-up of old `login_attempts` and expired/revoked `refresh_tokens` rows (they are only used for recent lockout and session checks).
- 2026-11-13: **Phase 2 approved** — MySQL schema (22 tables), migrations, seed and 46 tests. Next: Phase 3 (FastAPI backend), after your go-ahead.
- 2026-11-13: **Phase 1 approved.** Next: Phase 2 (MySQL database).
- 2026-11-13 polish (1.16): every route checked at 3 sizes; axe-core accessibility audit 0 violations (light + dark); fault injection added and every page now shows an error with "Try again" instead of a stuck skeleton; failed saves roll back; real notifications in the bell; "In-app alerts" setting now works; dead "coming soon" page removed.
- 2026-11-11 shell review: restored the committed foundation, re-verified it, fixed the mobile drawer (Escape / scroll lock / auto-close), added the Light/Dark/System choice and per-page tab titles.
- Code splitting done (2026-11-11): main bundle 1,070 kB → 539 kB (323 → 173 kB gzipped); pages load on demand. Optional later win: framer-motion `LazyMotion` (≈30 kB gzipped).
- Upload list lives in page state: leaving /upload clears the list (processing itself continues). A global upload tray could keep it visible across pages — optional polish.
- Seed contract "Vendor Agreement — PrintHaus" is permanently "processing" (no job behind it), so the Documents page keeps polling every 2 s while it is listed. Harmless with mock data; real jobs always finish or fail.
- **Before any deployment (Phase 7/9): remove the mock layer.** The production bundle currently contains the mock database, including the demo account's password. That's harmless for mock data, but it shows that anything in frontend code is public.
- **Data isolation is mocked:** every account (including newly registered ones) sees the same sample workspace. Real per-user isolation (NFR-2) is now enforced by the backend (Phase 3: every query filtered by the JWT's user id; other users' ids → 404); the frontend uses it from Phase 7.
- Newly registered mock accounts last until reload; a restored session stays signed in but can't sign in again by password after a reload (passwords are never stored in the browser).
- Demo password for mock login / change-password lives in `frontend/src/mocks/user.ts` (`DEMO_PASSWORD`), dev-only. The backend stores bcrypt hashes in MySQL (Phase 3); the mock goes away in Phase 7.
- Dashboard "Mark done" state lives in memory, so it resets on page reload. Real persistence arrives with the API in Phase 7.

## Phase 2 — MySQL Database
| # | Task | Status |
|---|---|---|
| 2.1 | Review design against the frontend (8 changes → design v0.2) | Completed |
| 2.2 | Start MySQL; create `clausewise` database and app user | Completed |
| 2.3 | Backend skeleton: Python 3.11 venv, requirements, `.env.example`, config | Completed |
| 2.4 | SQLAlchemy models for all tables | Completed |
| 2.5 | First Alembic migration; inspect tables in MySQL | Completed |
| 2.6 | Seed script (demo user + sample data) | Completed |
| 2.7 | Database tests (constraints, cascades, indexes) | Completed |
| 2.8 | Docs, TASKS, Git checkpoint, your approval | Completed |

## Phase 3 — FastAPI Backend
| # | Task | Status |
|---|---|---|
| 3.1 | FastAPI foundation: app, `GET /health`, error format, CORS, request ids, Swagger | Completed |
| 3.2 | Pydantic schemas + first POST: `POST /auth/register` | Completed |
| 3.3 | Authentication + JWT: login, me, refresh, logout, lockout | Completed |
| 3.4 | Contracts CRUD | Completed |
| 3.5 | Reminders, risks, key terms, dashboard, profile & settings | Completed |
| 3.6 | File upload APIs | Completed |
| 3.7 | Postman collection + Newman run | Completed |
| 3.8 | Docs, TASKS, checkpoint, your approval | Completed |

## Phase 4 — Document Processing
| # | Task | Status |
|---|---|---|
| 4.1 | Tools + sample contracts: Tesseract (`brew`), pypdfium2, pytesseract; text, scanned and mixed sample PDFs | Completed |
| 4.2 | Text extraction per page: pypdf, OCR fallback for pages without real text, limits and timeouts | Completed |
| 4.3 | Text cleaning: hyphenation, whitespace, ligatures, repeated headers/footers, page numbers | Completed |
| 4.4 | Chunking: recursive splitter (~900 chars, 150 overlap) with page ranges and vector ids | Completed |
| 4.5 | Job queue + worker process: migration, claim jobs safely, stages and progress, failures, recovery | Completed |
| 4.6 | API + live run: real page text, chunks view, reprocess, Postman upload → poll → completed | Completed |
| 4.7 | Quality check on the samples: extraction/OCR accuracy and timings | Completed |
| 4.8 | Docs, TASKS, checkpoint, your approval | Completed |

## Phase 5 — RAG
| # | Task | Status |
|---|---|---|
| 5.1 | Tools + embeddings: install Sentence Transformers (PyTorch) and ChromaDB, download all-MiniLM-L6-v2 and bge-small-en-v1.5; `app/rag/embeddings.py` (model loaded once); similarity sanity check | Completed |
| 5.2 | Vector store + indexing: ChromaDB on disk (`storage/chroma`, not in Git), `embedding` stage in the worker, vectors deleted with documents/contracts/accounts, re-index script (MySQL is the source of truth), demo documents indexed | Completed |
| 5.3 | Retrieval + evaluation set: mandatory user/scope filter, top-k, relevance threshold + coverage check; ~40 questions (the frontend's 24 + new ones on the samples, incl. unanswerable); hit-rate@k and MRR; pick the embedding model and threshold from the data; isolation test | Completed |
| 5.4 | LLM layer: one interface for Ollama (default), Gemini (optional, your key in `.env`) and a fake for tests; prompt with numbered sources; citations `[n]` → document + page; "not in your documents" path; timeouts; prompt-injection test | Completed |
| 5.5 | Chat API: sessions with scope, ask a question, streamed answer (SSE) with Stop, follow-up questions using chat history, feedback, sources saved | Completed |
| 5.6 | Answer evaluation: correctness (key facts), right page cited, refusals, faithfulness, latency; llama3 vs llama3.2; `docs/rag-evaluation.md` | Completed |
| 5.7 | Postman chat folder + live run (API + worker + Ollama), docs, TASKS, checkpoint, your approval | Completed |

## Phase 6 — Advanced AI (plan approved 2026-11-14)
| # | Task | Status |
|---|---|---|
| 6.1 | Ground truth + evaluation first: annotate the 4 sample contracts (clauses and types, dates, amounts, notice periods, payments, expected risks); `scripts/analysis_eval.py` with precision / recall | Completed |
| 6.2 | Clauses: split at numbered headings (unheaded text in blocks), classify from the heading by rules, LLM only for what the rules can't place → `clauses` | Completed |
| 6.3 | Facts by rules: parties, effective / expiry dates, notice periods, amounts in Indian format (Rs. 1,50,000), deposit, governing law, jurisdiction, payment schedule → `extracted_entities`, `payment_obligations`, contract fields | Completed |
| 6.4 | Risks: a checklist of known red flags per contract type (lock-in, fixed exit charges, long non-compete, auto-renewal with notice, low liability cap, per-day late fees, training bond…), severity, recommendation; extra AI-suggested risks marked as such; risk score / level | Completed |
| 6.5 | Plain English: LLM summary and clause explanations built on the extracted facts, every number checked against the source; worker `analyzing` stage; automatic reminders (expiry, renewal-notice deadline, payments) | Completed |
| 6.6 | APIs: clauses (list / get / edit / explain again), compare two contracts, semantic search across contracts, reports as JSON snapshots (contract and portfolio) | Completed |
| 6.7 | Evaluation run on the samples and live uploads; fix what it finds; demo data left as seeded | Completed |
| 6.8 | Postman + live run, docs, TASKS, checkpoint, your approval | Completed |

## Phase 7 — Integration (approved 2026-11-22)
| # | Task | Status |
|---|---|---|
| 7.1 | Foundation: one API client (`services/api.ts`: `/api` through a Vite proxy, JSON, the standard error shape → `ApiError`, one silent refresh + retry on 401); mappers from the API's snake_case to the frontend types (money strings, nulls); a small "data changed" signal that replaces the mock database's events. Backend: refresh token in an httpOnly cookie on login / refresh / logout (body still accepted for Postman), with tests | Completed |
| 7.2 | Auth and account: login (lockout and errors from the API), register, sign out, session restored on reload through the cookie, `GET /auth/me` for the current user, real 401 handling; Settings (profile, password, signed-in devices, preferences, export, delete account); "forgot password" says honestly that email reset isn't available yet | Completed |
| 7.3 | Contracts and dashboard: list with search / tabs / filters / sort / paging from the API, favourite, archive, restore, bulk actions, delete; dashboard; notifications bell built from reminders + recent activity (read state kept in the browser); **reminders moved here from 7.5** (the dashboard, badge and bell need them) | Completed |
| 7.4 | Upload and documents: real multipart upload with a progress bar, status polling through every stage incl. analysing (~1 min), duplicate and not-a-PDF errors, new version, documents page, page text viewer, download, Try again, delete; "hard to read, check the original" on pages with OCR confidence below 85 | Completed |
| 7.5 | Contract details, risks and reminders: summary, key terms (verify / correct), clauses with an **"AI-written: check against the clause"** label, explain again and your own correction, risks review, payments, timeline; new **compare two contracts** view; Risk Analysis page on the API (Reminders done in 7.3) | Completed |
| 7.6 | AI Assistant: chat sessions and scope, streamed answers from the API (Server-Sent Events read with `fetch`) with Stop, citations opening the cited page, feedback; new **semantic search across contracts** | Completed |
| 7.7 | Reports: generate contract and portfolio reports (API JSON snapshots), list, view, delete, print to PDF | Completed |
| 7.8 | Remove the mock layer (`mocks/`, `mockApi`, `mockRag`, `ragEval`); loading and error states checked against real failures (API down, Ollama down → 503, slow analysis, expired session); `npm run build` + lint | Completed |
| 7.9 | End-to-end journey in the browser with the whole stack (register → upload → analysis → questions → reminders → report → delete account) at 3 screen sizes and in dark mode, accessibility check; docs, TASKS, checkpoint, your approval | Completed |

## Phase 8 — Testing (approved 2026-11-30)
| # | Task | Status |
|---|---|---|
| 8.1 | Baseline and coverage: `pytest-cov` and Vitest coverage (dev only); measure today's coverage; link each strategy test case (T-AUTH-01 … T-DB-01) to the test that checks it; gap list | Completed |
| 8.2 | Backend gaps: unit and integration tests for the weakly covered code and error paths from 8.1; fix what they find | Completed |
| 8.3 | Database: every migration up and down on an empty MySQL; constraints and cascades re-checked, incl. T-DB-01 (deleting a contract removes its vectors) | Completed |
| 8.4 | React component tests (`@testing-library/react` + `jsdom`, dev only): login / register forms, contract filters, citations in answers, upload stages, empty and error states | Completed |
| 8.5 | Security testing: cross-user access on every endpoint, tampered / expired tokens, SQL injection in search and filters, upload abuse, stored script text (XSS), lockout, secrets in git history, `pip-audit` + `npm audit`; fix critical and high | Completed |
| 8.6 | Rate limits per IP on register, refresh, upload and AI chat (in-app, no new service); 429 with a clear message shown by the frontend; tests | Completed |
| 8.7 | AI evaluation re-run on the final code: RAG answers, analysis, user isolation (T-SEC-02); compared with earlier phases | Completed |
| 8.8 | Playwright end-to-end journeys against the full stack: full journey, session ended, service down, mobile width | Completed |
| 8.9 | Light performance (20-page PDF per stage, API p95, first answer word); final regression run; testing report; checkpoint, your approval | Completed |

## Phases 4–10
| Phase | Status |
|---|---|
| 4 — Document Processing | Completed |
| 5 — RAG | Completed |
| 6 — Advanced AI | Completed |
| 7 — Integration | Completed |
| 8 — Testing | Completed |
| 9 — Deployment | Not Started |
| 10 — Documentation | Not Started |

## Open Decisions (for you)
| # | Decision | Default if you don't choose |
|---|---|---|
| D1 | Primary LLM provider | **Decided 2026-11-14: Ollama by default** (local: free, offline, contracts never leave the machine), **Gemini optional** via `LLM_PROVIDER=gemini` + your own key in `.env`. **Model: llama3 (8B)** — 59/60 fully correct in the answer evaluation (5.6) vs 54/60 for llama3.2 (3B, about twice as fast) |
| D2 | Backend Python version | **Decided 2026-11-13: Python 3.11** (installed; supported by all planned AI libraries) |
| D3 | GitHub repository | **Decided 2026-11-13:** `github.com/Sandy-0210/ClauseWise` — `main`, phase branches and tags pushed |
| D4 | Background processing | **Decided 2026-11-14: separate worker process** reading `processing_jobs` from MySQL (replaces the `BackgroundTasks` idea in the architecture doc) |
| D6 | Embeddings | **Decided 2026-11-14: Sentence Transformers, all-MiniLM-L6-v2**, relevance threshold 0.20, coverage 0.25 — chosen by the retrieval evaluation (5.3, `docs/rag-evaluation.md`): best ranking and the widest safe threshold range; bge-small-en-v1.5 only works at exactly 0.55 |
| D7 | Vector index process | **Decided 2026-11-14: ChromaDB as its own server** (`chroma run … --port 8001`, `CHROMA_MODE=server`); embedded mode only for single-process tests/evaluation. Found in 5.5: the API's embedded copy went stale while the worker wrote |
| D8 | Contract analysis | **Decided 2026-11-14: rules + LLM hybrid** — rules for clause splitting, headed-clause types, dates / amounts / notice periods and a red-flag checklist; the LLM for plain-English summaries and explanations and for AI-suggested extra risks, with every number checked against the clause. A llama3 test classified the painting fee as "termination" and rated a harmless clause "critical" (5–10 s per clause) |
| D9 | Reports | **Decided 2026-11-14: JSON snapshots** (contract and portfolio) rendered by the frontend; PDF via the browser's print, as in Phase 1 — no server-side PDF library |
| D10 | Browser sign-in tokens | **Decided 2026-11-15: refresh token in an httpOnly cookie**, access token in memory only (scripts in the page can't read the refresh token); `/api` proxied by Vite in development so the cookie is same-site |
| D11 | Frontend data loading | **Decided 2026-11-15: keep our own hooks** (`useAsync`-based) plus a small "data changed → refetch" signal; no TanStack Query |
| D12 | Phase 1 mock layer | **Decided 2026-11-15: remove it** in Phase 7; the demo uses the seeded demo account |
| D5 | OCR languages | **Decided 2026-11-14: English only** (`OCR_LANG=eng`; more languages later via `tesseract-lang`) |
