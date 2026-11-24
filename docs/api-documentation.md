# ClauseWise — API Endpoint Plan

| Version | Status | Last updated |
|---|---|---|
| 0.1 | Phase 0 plan — implemented in Phases 3–7 | 2026-11-11 |
| 0.2 | Phase 3 in progress — implemented endpoints marked ✅ with real examples | 2026-11-13 |
| 0.3 | Phase 3 complete — 47 endpoints ✅; rows without ✅ are planned for Phases 5–6 | 2026-11-13 |
| 0.4 | Phase 4: `GET /documents/{id}/chunks` (48 endpoints), `page_count` + `chunk_count` in the status, page text filled in by the worker | 2026-11-14 |
| 0.5 | Phase 5: the 8 chat endpoints (56 endpoints) | 2026-11-14 |
| 0.6 | Phase 6: clauses, compare, semantic search, reports (66 endpoints) | 2026-11-14 |

---

## 1. Conventions

- **Base URL:** `http://localhost:8000/api/v1` (development).
- **Format:** JSON request/response (`multipart/form-data` for file uploads).
- **Auth:** `Authorization: Bearer <access_token>` on every endpoint except register/login/refresh/health.
- **Versioning:** `/api/v1` prefix so a future `/api/v2` doesn't break old clients.
- **Pagination:** `?page=1&page_size=20` → response `{ "items": [...], "total": 57, "page": 1, "page_size": 20 }`.
- **Interactive docs:** FastAPI auto-generates Swagger UI at `/docs` and ReDoc at `/redoc`.
- **Postman:** `postman/ClauseWise.postman_collection.json` + `ClauseWise.local.postman_environment.json` — every endpoint in user order, token saved automatically by the Login request (see `postman/README.md`).
- **Ownership rule:** any `{id}` belonging to another user returns **404** (not 403) — so attackers cannot even learn that the ID exists.

### Error format
```json
{ "error": { "code": "CONTRACT_NOT_FOUND", "message": "Contract not found.", "details": null } }
```

| Status | Meaning in ClauseWise |
|---|---|
| 200 / 201 | OK / created |
| 202 | Accepted — document processing started in background |
| 204 | Deleted, no body |
| 400 | Bad request (e.g. not a PDF) |
| 401 | Missing/invalid/expired token |
| 404 | Not found (or not yours) |
| 409 | Conflict (email already registered, duplicate file) |
| 413 | File too large |
| 422 | Validation error (Pydantic) |
| 429 | Too many requests: `TOO_MANY_ATTEMPTS` (5 failed logins per email → 30 s lock) or `RATE_LIMITED` (too many requests from one IP address, step 8.6). Both send `Retry-After` and `details.retry_after_seconds` |
| 500 | Server error (logged with request ID) |

## 2. Endpoints

### 2.1 Health
| Method | Path | Description |
|---|---|---|
| GET | `/health` | ✅ Liveness + DB connectivity (Chroma check added in Phase 5) |

```http
GET /api/v1/health
```
```json
200 OK                                      503 Service Unavailable (MySQL unreachable)
{"status":"ok","database":"ok",             {"status":"degraded","database":"unavailable",
 "version":"0.3.0"}                          "version":"0.3.0"}
```
Every response carries an `X-Request-ID` header (send your own to trace a request); a 500 error also returns it in `error.details.request_id`.

### 2.2 Auth — `/auth`
| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/auth/register` | ✅ `{full_name, email, password, organization?}` | `201 {user}` · `409 EMAIL_TAKEN` · `422 VALIDATION_ERROR` |
| POST | `/auth/login` | ✅ `{email, password, remember_me?, refresh_in_cookie?}` | `200 {access_token, token_type, expires_in, refresh_token, refresh_expires_at, user}` (with `refresh_in_cookie: true`: `refresh_token` is `null` and the token is set as the `cw_refresh` httpOnly cookie instead) · `401 INVALID_CREDENTIALS` · `429 TOO_MANY_ATTEMPTS` + `Retry-After` |
| POST | `/auth/refresh` | ✅ `{refresh_token}`, or no body to use the `cw_refresh` cookie | `200` new pair (old one revoked; same expiry; a cookie in → a cookie out) · `401 INVALID_REFRESH_TOKEN` |
| POST | `/auth/logout` | ✅ `{refresh_token}`, or no body to use the cookie | `204` (also for unknown/already revoked tokens); the cookie is always removed |
| POST | `/auth/forgot-password` | `{email}` | `202` always, whether or not the account exists (no account enumeration) |
| POST | `/auth/reset-password` | `{token, new_password}` | `204` |
| GET | `/auth/me` | ✅ `Authorization: Bearer <access_token>` | `200 {user}` · `401 NOT_AUTHENTICATED / INVALID_TOKEN / TOKEN_EXPIRED` + `WWW-Authenticate: Bearer` |

Example — register:

```http
POST /api/v1/auth/register
Content-Type: application/json

{"full_name": "Asha Verma", "email": "Asha@Example.com", "password": "Contract2026", "organization": "Verma Legal"}
```
```json
201 Created
{"id": 2, "email": "asha@example.com", "full_name": "Asha Verma", "organization": "Verma Legal",
 "theme_preference": "system", "created_at": "2026-11-13T13:02:20Z"}
```
Rules: name 2–120 characters (trimmed); email lowercased; password ≥ 8 characters with a letter and a number, ≤ 72 bytes; unknown fields are rejected (422). A 422 lists every problem:
```json
{"error": {"code": "VALIDATION_ERROR", "message": "Some fields are invalid.", "details": [
  {"field": "email", "location": "body", "message": "value is not a valid email address: …"},
  {"field": "password", "location": "body", "message": "Password needs at least 8 characters, a number."}]}}
```
A body that isn't JSON → `422 INVALID_JSON`. Times are UTC ISO-8601 ending in `Z`.

**How sign-in works**

| Token | What | Lifetime | Stored on server |
|---|---|---|---|
| Access | JWT (HS256) with `sub` (user id), `type: "access"`, `iat`, `exp` — no personal data | 15 min | No (verified by signature) |
| Refresh | 64 random characters | 8 h, or 30 days with `remember_me` | SHA-256 hash in `refresh_tokens` (device, IP, last used) |

- On `401 TOKEN_EXPIRED`, call `/auth/refresh` and retry. Each refresh returns a **new** refresh token and revokes the old one; presenting a revoked token again revokes **all** of the user's sessions (stolen-token signal).
- **Web app (step 7.1, decision D10):** login with `refresh_in_cookie: true` → the refresh token lives only in the `cw_refresh` cookie: `HttpOnly` (page scripts can't read it), `SameSite=Strict`, `Path=/api/v1/auth`, `Secure` in production (`APP_ENV=production`, or `REFRESH_COOKIE_SECURE`), `Max-Age` only with `remember_me` (otherwise it ends when the browser closes). A refused cookie refresh answers `401` and deletes the cookie. API clients that send tokens in the body (Postman) are unaffected.
- Wrong password, unknown email and disabled account all return the same `401 INVALID_CREDENTIALS` in the same time.
- 5 failed attempts in a row for an email (existing or not) → `429` for 30 s, even with the right password.
- **Rate limits per IP address** (step 8.6, `app/core/rate_limit.py`). Every request counts, whatever its answer. Over the limit → `429 RATE_LIMITED` with `Retry-After`, `details: {retry_after_seconds, limit, window_seconds}` and a message saying how long to wait:

  | Rule | Endpoints | Limit |
  |---|---|---|
  | login | `POST /auth/login` | 10 a minute |
  | register | `POST /auth/register` | 5 an hour |
  | refresh | `POST /auth/refresh` | 30 a minute |
  | upload | `POST /documents/upload` | 30 an hour |
  | ai | `POST /chat/sessions/{id}/messages` (+ `/stream`), `POST /clauses/{id}/explain`, shared | 20 a minute |

```http
POST /api/v1/auth/login
{"email": "asha@example.com", "password": "Contract2026", "remember_me": false}
```
```json
200 OK
{"access_token": "eyJhbGciOiJIUzI1NiIs…", "token_type": "bearer", "expires_in": 900,
 "refresh_token": "CvdEZ7EjIYwr7nyp…", "refresh_expires_at": "2026-11-13T21:07:02Z",
 "user": {"id": 4, "email": "asha@example.com", "full_name": "Asha Verma", …}}
```

### 2.3 Users — `/users/me` ✅
| Method | Path | Body → Response |
|---|---|---|
| PATCH | `/users/me` | `{full_name?, email?, organization?, theme_preference?}` → `200 {user}` · `409 EMAIL_TAKEN` |
| POST | `/users/me/change-password` | `{current_password, new_password}` → `200 {revoked}` (other devices signed out; this one kept) · `400 WRONG_PASSWORD` |
| GET / PATCH | `/users/me/settings` | `{notifications: {email_reminders, remind_days_before (1/3/7/14), weekly_digest, in_app_alerts}, ai: {explanation_style, answer_length, default_scope}}` — PATCH any subset |
| GET | `/users/me/sessions` | `[{id, device, ip_address, signed_in_at, last_active_at, expires_at, current}]` |
| POST | `/users/me/sessions/revoke-others` | `200 {revoked}` |
| DELETE | `/users/me/sessions/{id}` | `204` · `404 SESSION_NOT_FOUND` |
| GET | `/users/me/export` | JSON file download (`Content-Disposition: attachment`), no hashes |
| DELETE | `/users/me` | `{confirm_email, password}` → `204` (everything cascades) · `400 WRONG_PASSWORD` · `422` |

Access tokens carry `sid` (the sign-in's `refresh_tokens.id`) so the API knows "this device".

### 2.4 Contracts — `/contracts`
| Method | Path | Description |
|---|---|---|
| GET | `/contracts` | ✅ List. Query: `search, contract_type, status (all\|active\|expiring_soon\|expired\|archived), risk_level, favorites_only, sort_by (created_at\|title\|expiry_date\|risk_score\|contract_value), order, page, page_size`. Response adds `status_counts` (count per status tab, ignoring the status filter) for the tab badges. `all` excludes archived. |
| POST | `/contracts` | ✅ Create `{title, contract_type, counterparty?, effective_date?, expiry_date?, auto_renewal?, notice_period_days?, contract_value?, currency?}` → `201` + `Location` header; status computed from the dates |
| GET | `/contracts/{id}` | ✅ `{contract, executive_summary, detailed_summary[], governing_law, entities[], clauses[], risks[], payments[], documents[], reminders[]}` (page text: `/documents/{id}/pages/{n}`) |
| PATCH | `/contracts/{id}` | ✅ Send only what changes; `null` clears optional fields. Recomputes date-driven status; marks matching key terms verified. `status`, `user_id` can't be set (422) |
| DELETE | `/contracts/{id}` | ✅ `204`; cascades to documents, pages, clauses, risks, reminders (vectors in Phase 5) |
| POST | `/contracts/{id}/favorite` | ✅ Toggle → `{id, is_favorite}` |
| POST | `/contracts/{id}/archive` | ✅ Archive (soft-hide) a contract |
| POST | `/contracts/{id}/restore` | ✅ Un-archive; status is recomputed from dates (expired / expiring_soon / active) |
| POST | `/contracts/bulk` | ✅ `{ids[1–100], action: archive\|restore\|delete}` → `{action, affected}`; ids you don't own are skipped |
| POST | `/contracts/{id}/reanalyze` | Re-run AI analysis |
| GET | `/contracts/{id}/timeline` | Key dates and events |
| POST | `/contracts/compare` | ✅ `{contract_a_id, contract_b_id}` (two of yours, different; 422 `SAME_CONTRACT`) → `{contract_a, contract_b, rows[{aspect, a, b, same}], differences[]}`: type, counterparty, dates, auto-renewal, notice, value, law, risk, payments, the clause types each has, the risks found — facts only, no AI |
| GET | `/contracts/search/semantic` | ✅ `?q=contracts with auto renewal&limit=10` (q 2–300 chars) → `{query, results[{contract_id, contract_title, contract_type, document_id, page_number, snippet, score, matches}]}`: your contracts whose text matches the MEANING, one row each with its best passage (the sentence that matches best); a passage must pass the relevance threshold AND contain some of the query's words |

Example — list (`GET /api/v1/contracts?status=expiring_soon&sort_by=expiry_date&order=asc`):
```json
200 OK
{"items": [{"id": 101, "title": "Office Lease — Indiranagar Studio", "contract_type": "rental", "status": "expiring_soon",
            "counterparty": "Prestige Estates Pvt Ltd", "effective_date": "2025-11-25", "expiry_date": "2026-11-25",
            "auto_renewal": true, "notice_period_days": 14, "contract_value": "1080000.00", "currency": "INR",
            "risk_score": 72, "risk_level": "high", "open_risks": 3, "is_favorite": true,
            "created_at": "2026-07-16T09:00:00Z", "updated_at": "2026-11-13T13:10:00Z"}, …],
 "total": 2, "page": 1, "page_size": 10, "total_pages": 1,
 "status_counts": {"all": 15, "active": 13, "expiring_soon": 2, "expired": 1, "archived": 0}}
```
Notes: money is a decimal **string** (`"1080000.00"`) so no precision is lost in JavaScript; `open_risks` is counted live; empty values sort last in both directions; a page beyond the end returns the last page; "today" for status rules uses `APP_TIMEZONE` (Asia/Kolkata). Someone else's contract → the same `404 CONTRACT_NOT_FOUND` as a missing one.

### 2.5 Documents — `/documents` ✅
| Method | Path | Notes |
|---|---|---|
| POST | `/documents/upload` | multipart: `file` (required), `contract_id?` (new version of one of your non-archived contracts), `title?`, `contract_type?`, `counterparty?` → **`202 {document_id, contract_id, job_id, status, new_contract}`**. Without `contract_id` a contract is created (title from the file name, type guessed from it, status `processing`). Checks on the server: content starts with `%PDF-` (400 `NOT_A_PDF`), opens (400 `PDF_DAMAGED`), not encrypted (400 `PDF_PASSWORD_PROTECTED`), not empty / has pages, ≤ `MAX_PDF_PAGES` pages (400 `PDF_TOO_MANY_PAGES`, default 300), ≤ `MAX_UPLOAD_MB` (413 `FILE_TOO_LARGE`, refused from `Content-Length` before reading), not a file you already uploaded (409 `DUPLICATE_FILE` with where it is; per user) |
| GET | `/documents` | Tabs `status=all\|completed\|processing\|failed` + `status_counts`; `contract_id`, `search` (file name or contract title); `sort_by=uploaded_at\|name\|size\|pages`; pages. Rows include contract title and `is_only_document` |
| GET | `/documents/{id}` | One row |
| GET | `/documents/{id}/status` | `{document_id, contract_id, status, job_status, stage, progress, error_message, page_count, chunk_count}` — polled by the Upload page. Status goes `uploaded → extracting → chunking → completed` (or `failed` with a message the user can act on). The worker process must be running |
| GET | `/documents/{id}/file` | The PDF, streamed: `Content-Disposition: inline; filename*=UTF-8''…`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`. 404 `FILE_NOT_AVAILABLE` for seeded demo documents (no real PDF) |
| GET | `/documents/{id}/pages/{n}` | `{page_number, page_count, text, ocr_used, ocr_confidence}` (`ocr_confidence` 0–100 for OCR'd pages; below ~85 = hard to read): the cleaned text (no repeated header or page number; `ocr_used` for scanned pages) · 404 beyond the last page · 409 `TEXT_NOT_READY` until the worker has processed it |
| GET | `/documents/{id}/chunks` | ✅ `?page=&page_size=` (≤ 100) → `{document_id, items[{chunk_index, page_start, page_end, content, char_count, token_count}], total, page, page_size, total_pages}`: the ≤ 900-character passages RAG searches, in reading order · 409 `TEXT_NOT_READY` while processing, `PROCESSING_FAILED` after a failure |
| POST | `/documents/{id}/reprocess` | Failed documents only (409 `NOT_FAILED` otherwise) → `202` with a new job |
| DELETE | `/documents/{id}` | `204` and the file is removed · 409 `ONLY_DOCUMENT` for a contract's only document (delete the contract) — except a failed first upload, whose empty draft contract is deleted with it. If it was the version the contract's analysis came from, the newest remaining finished version is queued to be analysed again (its status goes back to `uploaded`), or the contract-level analysis is cleared if none is usable |

Storage: `backend/storage/uploads/` (`UPLOAD_DIR`, ignored by Git), random `uuid4.pdf` names, mode `600`, written to a hidden temporary name and renamed only after all checks pass. Deleting a contract, many contracts or an account also deletes their files (after the database commit).

### 2.6 Clauses ✅ (Phase 6)
Filled by the worker's analysis after every upload. `plain_english_source`: `ai` (written by the AI — its numbers are checked against the clause, its meaning isn't, so the app labels it) or `user`.

| Method | Path | Description |
|---|---|---|
| GET | `/contracts/{id}/clauses` | ✅ `?clause_type=` → `[{id, clause_type, title, original_text, plain_english, plain_english_source, page_number, importance, confidence}]` in page order |
| GET | `/clauses/{clause_id}` | ✅ One clause (404 `CLAUSE_NOT_FOUND` for someone else's) |
| PATCH | `/clauses/{clause_id}` | ✅ `{clause_type?, title?, plain_english?}` — your own explanation is marked `user` |
| POST | `/clauses/{clause_id}/explain` | ✅ The AI explains it again → `ai`; 422 `EXPLANATION_FAILED` if its text states a number the clause doesn't contain (the old text stays); 503/504 if the model is unavailable |

### 2.7 Extracted entities & payments
| Method | Path | Description |
|---|---|---|
| GET | `/contracts/{id}/entities` | Planned — today part of `GET /contracts/{id}` |
| POST | `/entities/{entity_id}/verify` | ✅ "Mark as correct" → `{entity}` |
| PATCH | `/entities/{entity_id}` | ✅ `{raw_value?, normalized_value?}` → corrected and verified |
| GET | `/contracts/{id}/payments` | Planned — today part of `GET /contracts/{id}` |

### 2.8 Risk — `/risks`
| Method | Path | Description |
|---|---|---|
| GET | `/contracts/{id}/risks` | Planned — today part of `GET /contracts/{id}`; `GET /risks?contract_id=` also filters |
| GET | `/risks` | ✅ All risks of analysed, non-archived contracts, most severe first, each with contract id/title/type, document id and source clause title. Filters: `severity, category, review_status, contract_id, search`; `page, page_size` (≤ 100) |
| GET | `/risks/summary` | ✅ `{open_by_severity, open_by_category, by_review_status, riskiest_contracts[5]}` (every key present) |
| PATCH | `/risks/{risk_id}` | ✅ `{review_status}` → `{risk, contract_open_risks}` |

### 2.9 Reminders — `/reminders`
| Method | Path | Description |
|---|---|---|
| GET | `/reminders` | ✅ Filters: `status, from_date, to_date, contract_id, type`; dismissed hidden unless `status=dismissed`; sorted by due date; rows include `contract_title` |
| GET | `/reminders/badge` | ✅ `{count}` — pending, overdue or due within 7 days |
| POST | `/reminders` | ✅ `{title, due_date (≥ today), reminder_type?, priority?, contract_id?, description?}` → `201` |
| PATCH | `/reminders/{id}` | ✅ Edit (an overdue date may be kept, not moved into the past) |
| POST | `/reminders/{id}/snooze` | ✅ `{days}` — overdue reminders snooze from today |
| POST | `/reminders/{id}/reopen` | ✅ Mark not done |
| POST | `/reminders/{id}/restore` | ✅ Undo a delete |
| POST | `/reminders/{id}/complete` | ✅ Mark complete (`completed_at` set) |
| DELETE | `/reminders/{id}` | ✅ Soft delete (status `dismissed`) → `204` |
| ~~GET~~ | ~~`/reminders/upcoming`~~ | Replaced by `upcoming_deadlines` in `GET /dashboard` |

### 2.10 Chat (RAG) — `/chat` ✅ (Phase 5)
Answers come only from the chat's contracts (scope `all` = every contract you own, `selected` = the listed ones), with `[n]` citations. If nothing relevant is found the answer says so (`grounded: false`) instead of guessing. Needs the vector index server and the LLM (Ollama by default).

| Method | Path | Description |
|---|---|---|
| GET | `/chat/sessions` | ✅ My chats, most recent first: `[{id, title, scope, contract_ids[], message_count, created_at, updated_at}]` |
| POST | `/chat/sessions` | ✅ `{title?, scope: all\|selected, contract_ids[]}` → `201` session. `selected` needs 1–50 of **your** contracts (404 `CONTRACT_NOT_FOUND`); `all` must have none (422). Title defaults to "New chat", then to the first question |
| GET | `/chat/sessions/{id}` | ✅ Session + `messages[{id, role, content, sources[], grounded, stopped, feedback, latency_ms, created_at}]`; a source is `{index, contract_id, contract_title, document_id, file_name, page_number, snippet, score}` — copied when the answer was given, so it survives deleting the contract (`contract_id`/`document_id` become null) |
| PATCH | `/chat/sessions/{id}` | ✅ Rename and/or change scope / contracts |
| DELETE | `/chat/sessions/{id}` | ✅ `204` (messages and sources go with it) |
| POST | `/chat/sessions/{id}/messages` | ✅ `{content}` (1–2,000 chars) → `201 {user_message, assistant_message, standalone_question}`. A short follow-up ("And the deposit?") is first rewritten into a full question, which is what gets searched (`standalone_question`). `503` `LLM_UNAVAILABLE` / `LLM_MODEL_MISSING` / `LLM_NOT_CONFIGURED` / `LLM_BUSY` / `VECTOR_STORE_UNAVAILABLE`, `504` `LLM_TIMEOUT` — nothing is saved, ask again |
| POST | `/chat/sessions/{id}/messages/stream` | ✅ Same, as Server-Sent Events: `retrieved {source_count, standalone_question}` → many `token {text}` → `done {user_message, assistant_message}`, or `error {code, message}`. **Stop = close the connection:** the partial answer is saved with `stopped: true`, keeping only sources whose `[n]` made it into the text |
| POST | `/chat/sessions/{id}/messages/{msg_id}/feedback` | ✅ `{feedback: up\|down\|null}` on an assistant message (409 `NOT_AN_ANSWER` on a question) |

### 2.11 Dashboard ✅
| Method | Path | Response |
|---|---|---|
| GET | `/dashboard` | One response with everything the page shows: `stats {total_contracts, active_contracts, expiring_in_30_days, high_risk_contracts, open_risks, portfolio_value}`, `risk_distribution[4]`, `contracts_by_type[]`, `expiry_timeline[12 months, YYYY-MM]`, `upcoming_deadlines[]` (pending, ≤ 30 days incl. overdue), `needs_attention[5]`, `recent_activity[10]`. (The Phase 0 plan split this into `/stats`, `/charts`, `/activity`; the page always needs all of it, so it is one request.) |

### 2.12 Reports — `/reports` ✅ (Phase 6, decision D9)
A report is a JSON **snapshot** in the frontend's report layout (the same keys as the demo reports); later changes to the contract don't change it. PDFs come from the browser's print, not the server.

| Method | Path | Description |
|---|---|---|
| POST | `/reports` | ✅ `{kind: contract, contract_id, sections?}` or `{kind: portfolio}` (`sections`: any of `summary, key_terms, risks, clauses, payments_dates`, default all; stored in the printed order — step 7.7) → `201 {id, kind, title, contract_id, generated_at, content}`. Contract content: `contract, executiveSummary, detailedSummary, keyTerms, clauses (with plainEnglishSource), risks (not dismissed), payments, dates (start, last day to give notice / stop the auto-renewal, end, next payments — in date order), notLegalAdvice`; portfolio content: `totals, byType, riskDistribution, riskiest, expiring ({title, expiryDate, autoRenewal}: contracts in use ending in the next 90 days), upcoming` (the dashboard's numbers) |
| GET | `/reports` | ✅ My reports, newest first (without content; `risk_level` = a contract report's risk level when it was made) |
| GET | `/reports/{id}` | ✅ One report with its content (404 `REPORT_NOT_FOUND`) |
| DELETE | `/reports/{id}` | ✅ `204` |

## 3. Example: upload a contract

```bash
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -F "file=@rental_agreement.pdf" \
  -F "title=Flat 302 Rental Agreement" \
  -F "contract_type=rental"
```
`-F` makes curl send `multipart/form-data`: one part per field, the `@` part carrying the file's bytes.

```http
HTTP/1.1 202 Accepted
X-Request-ID: 3f2b9c…
Content-Type: application/json

{"document_id": 16, "contract_id": 116, "job_id": 16, "status": "uploaded", "new_contract": true}
```
Then poll `GET /documents/16/status` (`job_status: "queued"` until the Phase 4 processor picks it up).

## 4. Status
Phase 5 (2026-11-14): **56 endpoints** (+8 chat), 438 pytest tests, Postman 77 requests incl. the AI assistant (≈ 375 assertions). Phase 4 (2026-11-14): 48 endpoints, 329 pytest tests; the Postman collection has 64 requests (≈ 310 assertions) and now uploads, polls until the worker has finished, and checks page text and chunks. Phase 3 complete (2026-11-13): the 47 endpoints marked ✅ are implemented and covered by **223 pytest tests** and the **Postman collection** in `postman/` (56 requests, 244 assertions, run with Newman — see `postman/README.md`). The always-current reference is the generated Swagger UI at `/docs`. Phase 6 (2026-11-14): 66 endpoints with clauses, compare, semantic search and reports. Step 6.8 (2026-11-15): 577 pytest tests; Postman 97 requests in 10 folders (≈ 900 assertions per run incl. polls), 0 failures with the whole stack.
