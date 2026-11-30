# ClauseWise — Development Roadmap

| Version | Status | Last updated |
|---|---|---|
| 0.1 | Phase 0 draft — awaiting approval | 2026-11-11 |
| 0.2 | Status column: Phases 1–5 completed and approved | 2026-11-14 |

Each phase ends with: **tests run → docs updated → TASKS.md updated → Git checkpoint → your approval.** We never start the next phase without your "approved".

## Workflow for every task
```
Explain objective → commands → files → explain code → implement → run → test
→ fix → explain output → update docs → update TASKS.md → ask approval → git commit
```

## Phases

| Phase | Name | Key deliverables | Exit criteria | Est. effort* | Status |
|---|---|---|---|---|---|
| **0** | Planning | All docs in `docs/`, README, TASKS, CHANGELOG, Git repo | You approve the architecture | 1 session | ✅ Approved |
| **1** | Frontend | Vite+React+TS+Tailwind app, design system, 12 pages + 404, light/dark theme, mock data, mock AI chat | Every page works with mock data; responsive; `npm run build` and lint pass; you approve each page | 8–12 sessions | ✅ Approved 2026-11-13 |
| **2** | MySQL database | SQLAlchemy models, Alembic migrations, seed script, ER diagram updated | Migrations run on a clean DB; CRUD tests pass | 2–3 sessions | ✅ Approved 2026-11-13 |
| **3** | FastAPI backend | Auth/JWT, contracts, documents upload, clauses, risks, reminders, chat history, dashboard endpoints | Pytest suite passes; Postman collection runs green | 5–7 sessions | ✅ Approved 2026-11-13 |
| **4** | Document processing | PDF extraction with page numbers, OCR fallback, cleaning, chunking, status tracking | Sample text + scanned PDFs processed correctly | 2–3 sessions | ✅ Approved 2026-11-14 (typed 0% / scanned 1.1% word errors, all 56 key facts exact; `docs/processing-quality.md`) |
| **5** | RAG | Embeddings, ChromaDB, retrieval with user filter, grounded answers with page citations, "insufficient evidence" path | RAG eval baseline recorded; isolation test passes | 3–4 sessions | ✅ Approved 2026-11-14 (retrieval hit@3 100%, answers 59/60 fully correct with llama3; `docs/rag-evaluation.md`) |
| **6** | Advanced AI | Summary, clause classification, risks, payments, dates, renewal, comparison, semantic search | Structured outputs validated; results look right on sample contracts | 4–5 sessions | ✅ Approved 2026-11-15 (clauses 35/35 and 67/67 held out, facts 26/26 and 56/56, risks 7/7 with 0 false alarms; AI explanations hand-reviewed; `docs/analysis-evaluation.md`, `docs/explanation-review.md`) |
| **7** | Integration | Frontend uses real API; real auth, uploads, chat, dashboard; loading & error states | Full user journey works end-to-end | 3–4 sessions | ✅ Approved 2026-11-22 (full journey through the real screens; 0 axe-core violations in light and dark; Newman 0 failures) |
| **8** | Testing | Unit, integration, API, DB, RAG eval, frontend, security, E2E | All critical issues fixed; `testing-report.md` filled with real results | 3–4 sessions | ✅ Approved 2026-11-30 (688 pytest at 98%, 117 Vitest, 6 Playwright journeys, 47 security tests, rate limits; AI performance targets and chromadb advisory carried to Phase 9) |
| **9** | Deployment | Docker, env config, frontend + backend + DB + persistent vectors live with HTTPS, logging | Live URL tested | 2–3 sessions | Not started |
| **10** | Documentation | Project report (abstract → conclusion), DFD, UML, README, demo guide | Report ready for submission | 2–3 sessions | Not started |

\*A "session" ≈ one focused working sitting. Estimates are rough.

## Phase 1 page order (proposed)

1. Project setup + design system (tokens, Button, Card, Input, Badge, Modal…) + theme toggle
2. App layout (sidebar, topbar, responsive mobile drawer)
3. Login → 4. Registration
5. Dashboard
6. All Contracts
7. Contract Details
8. Document Upload
9. Document Management
10. AI Assistant (mock responses with citations)
11. Risk Analysis
12. Reminders
13. Reports
14. Settings
15. 404 page + final polish & responsive review

## Milestones (Git tags)
- `v0.0-planning` — Phase 0
- `v0.1-frontend` — Phase 1
- `v0.2-database` — Phase 2
- `v0.3-backend` — Phase 3
- `v0.4-processing` — Phase 4
- `v0.5-rag` — Phase 5
- `v0.6-ai-features` — Phase 6
- `v0.7-integrated` — Phase 7
- `v0.8-tested` — Phase 8
- `v1.0` — Deployed & documented
