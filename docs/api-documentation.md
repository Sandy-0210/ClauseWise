# ClauseWise — API Endpoint Plan

| Version | Status | Last updated |
|---|---|---|
| 0.1 | Phase 0 plan — implemented in Phases 3–7 | 2026-11-11 |
| 0.2 | Phase 3 in progress — implemented endpoints marked ✅ with real examples | 2026-11-13 |

---

## 1. Conventions

- **Base URL:** `http://localhost:8000/api/v1` (development).
- **Format:** JSON request/response (`multipart/form-data` for file uploads).
- **Auth:** `Authorization: Bearer <access_token>` on every endpoint except register/login/refresh/health.
- **Versioning:** `/api/v1` prefix so a future `/api/v2` doesn't break old clients.
- **Pagination:** `?page=1&page_size=20` → response `{ "items": [...], "total": 57, "page": 1, "page_size": 20 }`.
- **Interactive docs:** FastAPI auto-generates Swagger UI at `/docs` and ReDoc at `/redoc`.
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
| 429 | Too many requests (rate limit; e.g. 5 failed logins per email → 30 s lock) |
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
| POST | `/auth/login` | ✅ `{email, password, remember_me?}` | `200 {access_token, token_type, expires_in, refresh_token, refresh_expires_at, user}` · `401 INVALID_CREDENTIALS` · `429 TOO_MANY_ATTEMPTS` + `Retry-After` |
| POST | `/auth/refresh` | ✅ `{refresh_token}` | `200` new pair (old one revoked; same expiry) · `401 INVALID_REFRESH_TOKEN` |
| POST | `/auth/logout` | ✅ `{refresh_token}` | `204` (also for unknown/already revoked tokens) |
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
- Wrong password, unknown email and disabled account all return the same `401 INVALID_CREDENTIALS` in the same time.
- 5 failed attempts in a row for an email (existing or not) → `429` for 30 s, even with the right password.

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

### 2.3 Users — `/users`
| Method | Path | Description |
|---|---|---|
| PATCH | `/users/me` | Update name, organization, theme |
| POST | `/users/me/change-password` | `{current_password, new_password}` |
| DELETE | `/users/me` | Delete account and all data |

### 2.4 Contracts — `/contracts`
| Method | Path | Description |
|---|---|---|
| GET | `/contracts` | List. Query: `search, contract_type, status (all\|active\|expiring_soon\|expired\|archived), risk_level, favorites_only, sort_by (created_at\|title\|expiry_date\|risk_score\|contract_value), order, page, page_size`. Response adds `status_counts` (count per status tab, ignoring the status filter) for the tab badges. `all` excludes archived. |
| POST | `/contracts` | Create empty contract `{title, contract_type, counterparty}` |
| GET | `/contracts/{id}` | Full details (metadata, summary, key dates, counts) |
| PATCH | `/contracts/{id}` | Update metadata / correct extracted values |
| DELETE | `/contracts/{id}` | Delete contract + documents + vectors |
| POST | `/contracts/{id}/favorite` | Toggle favourite |
| POST | `/contracts/{id}/archive` | Archive (soft-hide) a contract |
| POST | `/contracts/{id}/restore` | Un-archive; status is recomputed from dates (expired / expiring_soon / active) |
| POST | `/contracts/bulk` | `{ids[], action: archive\|delete}` — bulk actions from the list page |
| POST | `/contracts/{id}/reanalyze` | Re-run AI analysis |
| GET | `/contracts/{id}/timeline` | Key dates and events |
| POST | `/contracts/compare` | `{contract_a_id, contract_b_id}` → comparison table |
| GET | `/contracts/search/semantic` | `?q=contracts with auto renewal` — NL search |

### 2.5 Documents — `/documents`
| Method | Path | Description |
|---|---|---|
| POST | `/documents/upload` | multipart: `file`, `contract_id?` (new version of an existing contract), `title?`, `contract_type?`, `counterparty?` → `202 {document_id, contract_id}`. The server re-checks magic bytes, size ≤ 20 MB, encryption, and SHA-256 duplicates |
| GET | `/documents` | List all documents across contracts (filters: status completed\|processing\|failed, contract_id, q; sort). Each row includes contract title, page count, size, OCR flag, stage + progress, error message |
| GET | `/documents/{id}` | Metadata |
| GET | `/documents/{id}/status` | `{document_id, contract_id, stage (extracting\|chunking\|embedding\|analyzing\|completed\|failed), progress 0–100, error_message}`. The UI polls it every 1 s while a file is processing |
| GET | `/documents/{id}/file` | Stream the original PDF (owner only) |
| GET | `/documents/{id}/pages/{n}` | Extracted text of a page |
| POST | `/documents/{id}/reprocess` | Retry failed processing |
| DELETE | `/documents/{id}` | Delete file + DB rows + vectors. **409** if it is the contract's only document (delete the contract instead). Deleting a failed first upload also deletes its empty draft contract |

### 2.6 Clauses — `/contracts/{id}/clauses`
| Method | Path | Description |
|---|---|---|
| GET | `/contracts/{id}/clauses` | List (filter `clause_type`) |
| GET | `/clauses/{clause_id}` | One clause |
| PATCH | `/clauses/{clause_id}` | Edit type/title/plain-English text |
| POST | `/clauses/{clause_id}/explain` | Re-generate a simpler explanation |

### 2.7 Extracted entities & payments
| Method | Path | Description |
|---|---|---|
| GET | `/contracts/{id}/entities` | Parties, dates, amounts… |
| PATCH | `/entities/{entity_id}` | Correct / verify a value |
| GET | `/contracts/{id}/payments` | Payment obligations |

### 2.8 Risk — `/risks`
| Method | Path | Description |
|---|---|---|
| GET | `/contracts/{id}/risks` | Risks for one contract (+ overall score) |
| GET | `/risks` | All risks across the portfolio, each with contract id/title, document id and source clause title (filters: severity, category, review_status, q; paginated) |
| GET | `/risks/summary` | Counts by severity/category, top risky contracts — for charts |
| PATCH | `/risks/{risk_id}` | Update `review_status` |

### 2.9 Reminders — `/reminders`
| Method | Path | Description |
|---|---|---|
| GET | `/reminders` | Filters: `status, from_date, to_date, contract_id, type` |
| POST | `/reminders` | Create manual reminder |
| PATCH | `/reminders/{id}` | Edit title / date / type / priority / contract, or snooze (`due_date` moved forward; overdue reminders snooze from today) |
| POST | `/reminders/{id}/complete` | Mark complete |
| DELETE | `/reminders/{id}` | Delete |
| GET | `/reminders/upcoming` | Next N days (dashboard widget) |

### 2.10 Chat (RAG) — `/chat`
| Method | Path | Description |
|---|---|---|
| GET | `/chat/sessions` | List my sessions |
| POST | `/chat/sessions` | `{title?, scope, contract_ids[]}` |
| GET | `/chat/sessions/{id}` | Session + messages + sources |
| PATCH | `/chat/sessions/{id}` | Rename / change scope |
| DELETE | `/chat/sessions/{id}` | Delete |
| POST | `/chat/sessions/{id}/messages` | `{content}` → `{user_message, assistant_message{content, sources[], grounded}}` |
| POST | `/chat/sessions/{id}/messages/stream` | Same, streamed via Server-Sent Events: events `retrieved {source_count}` → many `token {text}` → `done {message}`. Closing the connection (Stop) saves the partial answer with `stopped: true`, keeping only sources whose `[n]` marker made it into the text |
| POST | `/chat/sessions/{id}/messages/{msg_id}/feedback` | `{feedback: up\|down\|null}` — answer quality signal for RAG evaluation |

### 2.11 Dashboard — `/dashboard`
| Method | Path | Description |
|---|---|---|
| GET | `/dashboard/stats` | KPIs: total, active, expiring_30d, high_risk, total_value |
| GET | `/dashboard/charts` | by_type, risk_distribution, uploads_by_month, expiry_timeline |
| GET | `/dashboard/activity` | Recent activity feed |

### 2.12 Reports — `/reports`
| Method | Path | Description |
|---|---|---|
| POST | `/reports` | `{contract_id, report_type}` → generate |
| GET | `/reports` | List generated reports |
| GET | `/reports/{id}` | Report JSON |
| GET | `/reports/{id}/download` | PDF download, rendered on the server (e.g. WeasyPrint) from the stored JSON snapshot. Phase 1 uses the browser's print-to-PDF with print CSS |
| DELETE | `/reports/{id}` | Delete |

## 3. Example: upload a contract

```http
POST /api/v1/documents/upload
Authorization: Bearer eyJhbGciOi...
Content-Type: multipart/form-data

file=@rental_agreement.pdf
title=Flat 302 Rental Agreement
contract_type=rental
```
```json
202 Accepted
{ "document_id": 55, "contract_id": 42, "status": "uploaded" }
```

## 4. Status
Plan only. Endpoints are implemented in Phase 3 and documented here with real request/response examples as they are built. A Postman collection will live in `postman/`.
