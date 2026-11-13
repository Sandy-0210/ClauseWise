# ClauseWise — Testing Strategy & Report

| Version | Status | Last updated |
|---|---|---|
| 0.2 | Phase 1 frontend tested manually and with automated audits (see log) | 2026-11-13 |

> Rule: a test is only listed as "passed" here after it has actually been run, with the command and date recorded.

---

## 1. Testing Strategy

### 1.1 The testing pyramid
```
          /\        E2E (few, slow)        Playwright: full user journeys
         /  \
        /----\      Integration            API + real MySQL test DB + Chroma
       /      \
      /--------\    Unit (many, fast)      services, chunker, parsers, components
```
Many fast unit tests, fewer integration tests, a handful of end-to-end tests.

### 1.2 Test types and tools

| Type | What we test | Tool | Phase |
|---|---|---|---|
| **Frontend unit/component** | Components render, filters work, forms validate | **Vitest** + React Testing Library | 1, 8 |
| **Frontend build checks** | Type errors, lint | `tsc --noEmit`, ESLint, `npm run build` | 1+ |
| **Manual UI testing** | Each page in browser, light/dark, mobile widths | Browser + checklist | 1 |
| **Backend unit** | Password hashing, JWT, chunker, text cleaner, date normaliser, risk scoring | **Pytest** | 3–6 |
| **Database** | Migrations, constraints, cascades, indexes | Pytest + test MySQL DB | 2 |
| **API / integration** | Each endpoint: success, validation errors, auth errors | Pytest + FastAPI `TestClient`/`httpx`; **Postman** collection | 3 |
| **Document processing** | Text PDF, scanned PDF, corrupted file, encrypted PDF, 0-page file | Pytest with fixture PDFs | 4 |
| **RAG evaluation** | Retrieval hit-rate@k, MRR, faithfulness, refusal accuracy | Custom eval script + Q&A set | 5–6 |
| **LLM mocking** | Tests must not call paid APIs | Fake `LLMProvider` returning fixed JSON | 3–6 |
| **Security** | Cross-user access (IDOR), SQL injection, file upload abuse, JWT tampering, rate limit, secrets not in Git | Pytest + manual + `pip-audit` / `npm audit` | 8 |
| **End-to-end** | Register → upload → view analysis → ask question → reminder | **Playwright** | 8 |
| **Performance (light)** | Processing time for 20-page PDF; API p95 latency | timing logs | 8 |

### 1.3 Key test cases (examples)

| ID | Case | Expected |
|---|---|---|
| T-AUTH-01 | Register with existing email | 409 |
| T-AUTH-02 | Call `/contracts` with expired token | 401 |
| T-SEC-01 | User B requests User A's contract by ID | 404 |
| T-SEC-02 | User B asks chat question; retrieval returns only B's chunks | No A chunks in sources |
| T-DOC-01 | Upload `.exe` renamed to `.pdf` | 400 (magic-byte check) |
| T-DOC-02 | Upload 25 MB PDF | 413 |
| T-DOC-03 | Scanned PDF | OCR used; text extracted; `is_scanned = true` |
| T-RAG-01 | "What is the monthly rent?" on sample rental agreement | Correct amount, cites correct page |
| T-RAG-02 | "What is the CEO's salary?" on rental agreement | "Documents do not specify this" |
| T-DB-01 | Delete contract | Documents, clauses, risks, chunks, vectors removed |

### 1.4 Test data
- Public-domain / self-written sample contracts (NDA, rental, employment, service agreement), one scanned version, one corrupted file — stored in `backend/tests/fixtures/`.
- No real personal contracts in the repository.

### 1.5 Commands (will exist once code is written)
```bash
# frontend
cd frontend && npm run lint && npm run test && npm run build
# backend
cd backend && source .venv/bin/activate && pytest -v --cov=app
# RAG evaluation
python -m tests.rag_eval.run
```

## 2. Test Execution Log

| Date | Phase | Command | Result | Notes |
|---|---|---|---|---|
| 2026-11-11 | 1 (foundation) | `npm run lint` (oxlint) | ✅ 0 warnings, 0 errors | |
| 2026-11-11 | 1 (foundation) | `npm run build` (tsc + vite) | ✅ built | Warning: single JS chunk 531 KB — code splitting planned |
| 2026-11-11 | 1 (foundation) | Manual browser test, desktop + 375 px mobile | ✅ | Theme toggle + persistence, modal open/Escape/confirm, toasts, account & notification menus, sidebar collapse (persisted), mobile drawer navigates and closes, search → `/contracts?q=`, 404 page, no horizontal scroll at 375 px, no console errors |
| 2026-11-11 | 1 (shell review) | `npm run lint`, `npm run build` | ✅ 0 lint issues; built | Same 531 KB chunk warning |
| 2026-11-11 | 1 (shell review) | Manual browser test, 1024 px + 375 px | ✅ | Found & fixed: drawer ignored Escape and let page scroll behind it. Verified: Escape closes drawer, body scroll locked while open, drawer auto-closes on resize to desktop, Light/Dark/System choice persists (`clausewise-theme`), System follows OS, dark theme survives reload, tab title per page, account menu closes on Escape, active nav link (`aria-current`), no console errors |
| 2026-11-11 | 1 (dashboard) | `npm run lint`, `npm run build` | ✅ 0 lint issues; built | Bundle now 934 KB (Recharts); code splitting planned |
| 2026-11-11 | 1 (dashboard) | Chart palette validator (`validate_palette.js`), light + dark | ✅ all checks pass | Original high/critical colours failed (ΔE 7.0 normal, 4.2 colour-blind); replaced with validated `--risk-*` tokens. Light amber below 3:1 vs surface → always shown with text labels |
| 2026-11-11 | 1 (dashboard) | Manual browser test, 1024 px + 375 px, light + dark | ✅ | Found & fixed: 55 px horizontal overflow on phones (grid min-content; fixed with `grid-cols-1`), table columns cut off at 1024 px (row now stacks below 1280 px), overlapping month labels on phones, y-axis headroom. Verified: skeleton shows then data loads, Mark done removes item + toast + banner updates, chart tooltip lists contracts, bars capped at 24 px, table row opens `/contracts/102`, no console errors in a fresh tab. Not tested: error state (needs a failing service, will test in Phase 7) |
| 2026-11-11 | 1 (contracts) | `npm run lint`, `npm run build` | ✅ 0 lint issues; built | Fixed 2 `set-state-in-effect` warnings by deriving `loading` and resetting selection during render; removed a literal BOM character from a comment |
| 2026-11-11 | 1 (contracts) | Manual browser test, 1024 px + 375 px, light + dark | ✅ | Found & fixed: table wider than its card at 1024 px (Value/Expires hidden), filter row wrapping, header buttons stacking, Restore losing "Expiring soon", misleading empty-tab message. Verified: sort by header both directions + aria-sort, debounced search (URL updates only after pause), tab counts follow search, type filter → empty state → Clear filters, pagination + Back button, row menu (opens upward near bottom, arrow keys, Escape returns focus), archive → toast → Undo, Restore recomputes status, bulk select-all → delete dialog → deleted, Dashboard reflects deletion (shared mock db), favourite optimistic toggle + Favourites filter, CSV content + UTF-8 BOM bytes (captured in-page, no file saved), Dashboard KPI link `?status=expiring_soon`, top-bar search `?q=`, phone card layout without horizontal scroll, no console errors in a fresh tab |
| 2026-11-11 | 1 (contract details) | `tsc -b`, `npm run lint`, `npm run build` | ✅ 0 type errors, 0 lint issues; built | Moved `buildTimeline` out of a component file (fast-refresh lint warning) |
| 2026-11-11 | 1 (contract details) | Manual browser test, 1024 px + 375 px, light + dark | ✅ | Found & fixed: tab title showed "All Contracts", lease/Figma notice deadlines didn't match their reminders, breadcrumb wrapping on phones. Verified: "p. 4" opens page 4 with the notice clause, preview next/prev/Escape, Mark as correct → Verified, clause chips + search + empty result, risk badge → Risks tab, review status change updates tab count, toast and Dashboard open risks (17 → 16), timeline with Today divider, reminder pre-filled from event + validation + appears on timeline, Edit validation (3 errors) then save → title, recalculated status and verified key terms, archive banner → restore, delete confirm → back to list without the contract (and Back doesn't return to it), not-found for /999 and /abc, processing view, NDA with zero risks, no horizontal scroll at 375 px, no console errors in a fresh tab |
| 2026-11-11 | 1 (upload) | `tsc -b`, `npm run lint`, `npm run build` | ✅ 0 type errors, 0 lint issues; built | Bundle 1.05 MB — code splitting still planned |
| 2026-11-11 | 1 (upload) | Manual browser test with PDFs generated in the page (no downloads), 800 px + 375 px, light + dark | ✅ | Files tested: normal 3-page PDF, scanned PDF (no fonts), `.exe` renamed to `.pdf`, password-protected PDF, damaged PDF (no pages), identical copy, 8.6 MB file. Found & fixed: duplicate race (two identical files both accepted), document id reuse after hot reload, failed contracts showing "Analysing…" and template clauses. Verified: magic-byte / encryption / duplicate rejections with clear messages, page counts (3, 2), OCR badge, type guessed from the file name, upload progress → 4 processing stages → Analysed, damaged file fails at "Reading text" and stays failed after Try again, Cancel at 20% returns to Ready, "uploaded before" warning with link, new version via `?contract=101` (banner, pre-selected, no title fields, contract shows 2 documents), new contracts appear on the Dashboard (18), the list and the activity feed, processing completes after leaving the page, no horizontal scroll at 375 px, no console errors |
| 2026-11-11 | 1 (documents) | `tsc -b`, `npm run lint`, `npm run build` | ✅ 0 type errors, 0 lint issues; built | |
| 2026-11-11 | 1 (documents) | Manual browser test, 1024 px + 375 px, light + dark | ✅ | Found & fixed: table 896 px wide in a 702 px card (Status column hidden), file names cut short on phones. Verified: stats (15 docs, 94 pages, 3 OCR, 10.8 MB), search "lease" + tab counts, sort by pages, Processing / Failed tabs and empty state, preview of extracted text, delete disabled for a contract's only file. Upload in-app (damaged file + a version for contract 101) → Failed tab shows the reason → Try again → back to processing → fails again with no reload (2 s polling) → delete shows the draft-contract warning, and the draft disappears from All Contracts → delete of the version allowed with clear wording. No horizontal scroll at 375 px, no console errors |
| 2026-11-11 | 1 (code splitting) | `npm run build` before / after | ✅ | Main chunk 1,070.51 kB (323.46 gz) → 538.53 kB (173.08 gz). Per-page chunks: Dashboard 390 kB (Recharts), Contract Details 39 kB, Contracts 20 kB, Upload 19 kB, Documents 15 kB. Source-map breakdown: the main chunk is now framework code (react-dom, react-router, framer-motion, tailwind-merge); app shell ≈50 kB |
| 2026-11-11 | 1 (code splitting) | Production build in the browser (`vite preview`) | ✅ | On load only main + Dashboard chunks; hovering "All Contracts" downloaded its chunk; the click then downloaded nothing new. Deleted `UploadPage-*.js` from `dist/` to simulate a stale deploy → "This page couldn't load" inside the shell with Reload / Go to dashboard, no dev details in production; Go to dashboard recovered. Rebuilt `dist/`. Dev smoke test: all 8 routes render, no console errors |
| 2026-11-11 | 1 (assistant) | `tsc -b`, `npm run lint`, `npm run build` | ✅ | Assistant chunk 34 kB; main chunk unchanged (539 kB); `ragEval` not in the production build |
| 2026-11-11 | 1 (assistant) | RAG evaluation `runRagEval()` (24 cases) | ✅ 24/24 | First run 20/23 (stale module) → after reload the coverage gate and synonyms passed 23/23 → added the "Explain the … clause" case, fixed stopwords → 24/24 |
| 2026-11-11 | 1 (assistant) | Manual browser test, 800–1024 px + 375 px, light + dark | ✅ | Found & fixed: page remount lost answers (route + layout key), 160 px empty message box, CEO-salary false answer, false refusal for "explain … clause", source cards overflowing on phones, chat column too narrow at 1024 px (history now a drawer below 1280 px). Verified: seeded chats, new chat → session created and titled from the question, refusal for unknown facts, 5-contract renewal answer with 5 sources, "Ask AI" on a clause → scoped auto-ask and URL cleaned, citation highlight, source → page 2 preview, Stop → partial answer marked as stopped, scope picker validation → "2 contracts", rename, delete → new chat, no horizontal overflow at 375 px, no console errors |
| 2026-11-11 | 1 (risk analysis) | `tsc -b`, `npm run lint`, `npm run build`; smoke test of `/risk-analysis?level=critical` | ✅ partial | Builds clean (11 kB chunk). Smoke test: 17 open risks across 9 contracts (matches Dashboard), Critical tile pre-selected from the URL, 3 cards shown, no console errors. **Not yet tested:** category filter, status tabs, review status + Undo, preview, CSV, Ask AI link, mobile/dark |
| 2026-11-12 | 1 (risk analysis) | Full manual browser test, 1024 px + 375 px, light + dark | ✅ | Completes the partial run above. Verified: tiles sum to 17 and categories sum to 17. High tile → 4 cards and categories narrow to Legal 3 + Financial 1; clicking again clears. Financial → tiles 0/1/2/2 = 5 cards; search "rent" → 1; Clear all resets URL and box; page 2 shows 9–16 of 17. Dismiss critical → Open 16, Dismissed 1, Critical 0, CloudNine 4 → 3 open; Undo restores all; Reviewed tab lists the reviewed risk; Dashboard 17 → 16 open risks. "p. 3" opens the lease at page 3 (renewal text). CSV = header + 16 open risks (captured in page). "Ask AI about this" → scoped chat with a grounded answer and citation. Phone: no horizontal scroll, tabs scroll; fixed a dangling separator. Contract Risks tab still correct with the shared card. No console errors |
| 2026-11-12 | 1 (reminders) | `tsc -b`, `npm run lint`, `npm run build` | ✅ | Reminders chunk 17.5 kB |
| 2026-11-12 | 1 (reminders) | Manual browser test, 1024 px + 375 px, light + dark | ✅ | Predicted then confirmed: badge 3, summary 1/2/7, Completed 3. Done → badge 2, Undo → 3. Snooze overdue 1 day → tomorrow, Undo. Delete → badge 2, Undo restores. Edit an overdue title (past date kept) OK. Create: empty-title / missing-date / past-date errors, then created for tomorrow → badge 4. Dashboard "mark done" → sidebar badge 3 (cross-page live update). Calendar: 42 cells, 1 tab stop, day panel lists 2 items, ArrowDown ×3 crosses into December (URL, month and focus correct), Today returns to the right month, prev/next, "Add" pre-fills the date, no Add on past days. Contract Details uses the shared form (no contract dropdown there). Found & fixed: "Today" month bug (two URL updates), duplicate timeline keys. Phone: no horizontal scroll, calendar dots. Console: only a dev hot-reload notice for the deleted file |
| 2026-11-12 | 1 (reports) | `tsc -b`, `npm run lint`, `npm run build` | ✅ | Reports 6 kB + viewer 13 kB chunks |
| 2026-11-12 | 1 (reports) | Manual browser test, 1024 px + 375 px, light + dark | ✅ (print output not automated) | Verified: `?contract=101` pre-selects, 2 seeded reports, contract report with "clauses" unticked → exactly 4 sections, 10 page refs, disclaimer, org name; **snapshot**: dismissed a lease risk elsewhere → old report still "3 open", Regenerate → new report "2 open" with the same sections and the dismissed risk labelled; portfolio report totals match the Dashboard (₹1.00 Cr, 16 open risks, 2 expiring); delete confirmation (5 → 4); `/reports/999` not found; `beforeprint` removes dark mode and `afterprint` restores it; shell and toolbar carry `print:hidden`; no horizontal scroll at 375 px. **Not automated:** the real print dialog / PDF output (it blocks automation), so check it manually with "Save as PDF" |
| 2026-11-12 | 1 (settings) | `tsc -b`, `npm run lint`, `npm run build` | ✅ | Fixed a TS1294 error (parameter property not allowed with `erasableSyntaxOnly`) and a comma-expression lint issue. Settings chunk 21 kB |
| 2026-11-12 | 1 (settings) | Manual browser test, 1024 px + 375 px, light + dark | ✅ | Profile: live preview + "Unsaved changes"; guard on tab switch (Keep editing) and on page navigation (Discard); invalid and "taken" email errors; save trims and lowercases the email and updates the top bar live. Security: checklist, weak/mismatch/wrong-current errors, success clears all fields, show/hide aria-pressed, sign out others 3 → 1. Appearance: Dark stored, Reduce animations sets the class and storage while spinners keep spinning. Notifications: email off disables "Send the email" (verified on the right element) and persists across sections. AI: "Legal terms" saved; sources switch locked on. Account: export JSON has 7 parts, 15 contracts, 13 reminders, no password; delete enabled only for the exact current email, then /login with a "Demo" message. Phone: dropdown nav, no horizontal scroll. Fresh tab: no console errors. Fixed: initials (PS → PR) |
| 2026-11-13 | 1 (auth) | `tsc -b`, `npm run lint`, `npm run build`; grep of the production bundle | ✅ / ⚠️ | Login 4.9 kB and Register 4.4 kB chunks. ⚠️ The demo password is in the production bundle (via the mock db); the demo hint UI is dev-only. Recorded in TASKS: remove the mock layer before deployment |
| 2026-11-13 | 1 (auth) | Manual browser test, 800 px + 375 px, light + dark | ✅ | Signed-out deep link → /login "continue where you left off" → sign-in returns to /contracts/101?tab=risks. Empty-field errors; unknown email and wrong password give the same generic message; password field cleared; 5 failures lock that email with a countdown; other emails stay usable (bug fixed); forgot password gives the same message for any email. Session: localStorage 30 days ("Keep me signed in") or sessionStorage; 3-part token with sub/email/name/iat/exp; no password stored. /login while signed in → /dashboard. Explicit sign-out → fresh login, storage cleared, Back doesn't reveal the app (bug fixed). Register: 4 validation errors, rules checklist, existing email → "Sign in instead", mixed-case email lowercased, auto sign-in ("Good morning, Arjun"), sign out / in again. Reload keeps the session; an expired session → /login with from=/reminders and storage cleared. Phone: brand panel hidden, no horizontal scroll. Fresh tab: no console errors |
| 2026-11-13 | 1 (polish) | Route sweep: every page at desktop, tablet and 375 px | ✅ | No horizontal overflow, one `h1` per page, labelled controls, no console errors. Found & fixed: `/ui-kit` and the 404 page kept the previous tab title |
| 2026-11-13 | 1 (polish) | `runA11y()` (axe-core 4.14, WCAG 2.1 A/AA) on 21 signed-in screens + login/register (with validation errors showing), light + dark | ✅ 0 violations | First run found colour-contrast, label-in-name and calendar ARIA (grid → row → gridcell) problems; all fixed, then re-run clean |
| 2026-11-13 | 1 (polish) | Fault injection `simulateFailures(true)`, every route | ✅ after fixes | **Before:** Dashboard, Contracts, Contract Details and Documents showed "Try again"; Risk Analysis, Reminders, Reports, a single report, the Assistant and Settings (sign-ins, notifications, AI) stayed on a skeleton forever, with unhandled promise errors. **After:** all show an error with "Try again". Turning failures off and clicking "Try again" (no reload) loaded the data (Reminders 10 items; Assistant chat list, contract picker and saved chat). Console: 0 errors during a second sweep with failures on |
| 2026-11-13 | 1 (polish) | Failed saves with failures on | ✅ after fix | Risk status → back to "open" + toast. Favourite → rolled back. Edit contract → dialog stays open, Save usable again. Reminder "done" → **bug found:** the reminder vanished because the undo relied on a reload that also failed; fixed with a snapshot restore → reminder back in "Overdue" + toast |
| 2026-11-13 | 1 (polish) | Notifications + "In-app alerts" | ✅ | Bell lists 3 urgent reminders (same as the sidebar badge) + 2 AI results with correct links; "Notifications, 5 unread" label; Mark all read removes the dot; alerts off → sidebar badge and dot hidden, panel explains why with a link to Settings; on → badge 3 again |
| 2026-11-13 | 1 (polish) | `tsc -b`, `npm run lint` (exit 0), `npm run build`; grep of `dist/` | ✅ | Main chunk 365 kB (116 kB gzipped). `axe-core`, `runA11y` and `simulateFailures` are not in the production build |
| 2026-11-13 | 2 (database setup) | `mysql -u clausewise_app … -e "SELECT CURRENT_USER(); SHOW DATABASES;"` | ✅ | MySQL 8.0.44 running on port 3306. App user `clausewise_app@localhost` signs in and sees only `clausewise` and `clausewise_test` (plus MySQL's read-only `information_schema` / `performance_schema`), so least privilege is confirmed. Password is random, stored only in `backend/.env` (mode 600, ignored by Git) |
| 2026-11-13 | 2 (backend skeleton) | `pip install -r requirements.txt`, `pip check`, `python -m scripts.check_db` + failure cases | ✅ | 8 pinned packages, no conflicts. Connected to MySQL 8.0.44 as `clausewise_app@localhost`, database `clausewise`, `utf8mb4` / `utf8mb4_0900_ai_ci`. `.env` removed → "DB_PASSWORD: Field required. Create …/backend/.env (copy backend/.env.example)", exit 1. Wrong password → "error 1045. Wrong DB_USER or DB_PASSWORD", exit 1. Password prints as `SecretStr('**********')` and the URL as `clausewise_app:***@…`. Not tested: MySQL stopped (error 2003 message), to avoid stopping your server |
| 2026-11-13 | 2 (models) | `ruff check .`; models compiled for MySQL; `create_all` on `clausewise_test` + rule checks, then `drop_all` | ✅ | 22 tables, 29 foreign keys (types all match their targets), 32 indexes, 22 CHECK constraints. In MySQL: all InnoDB + `utf8mb4_0900_ai_ci`, FULLTEXT index present, `updated_at` has `on update CURRENT_TIMESTAMP`, session time zone `+00:00`, strict mode on. Rejected as expected: risk_score 150, status 'banana', expiry before effective date, contract for a missing user, reminder lead time 5, duplicate email. Accepted: a valid contract with value 1,080,000.50. Test tables dropped afterwards. Found & fixed while testing: `ON UPDATE` wasn't emitted (needs to be in the DEFAULT clause); mixed `now()`/`CURRENT_TIMESTAMP` defaults |
