# ClauseWise — System Architecture

| Version | Status | Last updated |
|---|---|---|
| 0.1 | Phase 0 draft — awaiting approval | 2026-11-11 |

---

## 1. Big Picture (in plain English)

ClauseWise has **four big parts** that talk to each other:

1. **Frontend (React)** — what the user sees in the browser. It never touches the database directly; it only calls the backend API over HTTP.
2. **Backend (FastAPI)** — the "brain and gatekeeper". It checks who you are (JWT), validates input, runs business logic, and talks to everything else.
3. **MySQL** — stores *structured* data: users, contracts, clauses, risks, reminders, chats.
4. **AI layer** — PDF text extraction, **ChromaDB** (stores *embeddings* — numeric "meaning fingerprints" of text chunks), and an **LLM** (Gemini / OpenAI / Ollama) that writes summaries and answers.

Uploaded PDF files themselves live on disk (local `storage/` folder in development; a persistent volume or object storage in production).

### Why two databases?
- **MySQL** answers exact questions fast: *"all contracts of user 7 expiring before 2027-01-01"*.
- **ChromaDB** answers *meaning* questions: *"which paragraphs talk about ending the agreement early?"* — even if the word "terminate" never appears.

Each is good at one job, so we use both.

## 2. System Architecture Diagram

```mermaid
flowchart LR
    U[User / Browser]

    subgraph FE[Frontend — React + Vite + TS]
        UI[Pages & Components]
        API_C[API Client - fetch + JWT]
    end

    subgraph BE[Backend — FastAPI]
        R[Routers / Endpoints]
        AUTH[Auth & JWT]
        S[Services - business logic]
        REPO[Repositories - SQLAlchemy]
        BG[Worker process - document pipeline]
        AI[AI Module]
    end

    subgraph AIL[AI Layer]
        PDF[PyPDF + OCR]
        EMB[Sentence Transformers - embeddings]
        VDB[(ChromaDB - vectors)]
        LLM[LLM Provider - Gemini / OpenAI / Ollama]
    end

    DB[(MySQL)]
    FS[(File Storage - PDFs)]

    U --> UI --> API_C -->|HTTPS + JSON + Bearer token| R
    R --> AUTH
    R --> S --> REPO --> DB
    S --> BG
    BG --> PDF
    BG --> EMB --> VDB
    S --> AI --> LLM
    AI --> VDB
    S --> FS
```

## 3. Request Flows

### 3.1 Upload & processing flow
```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as FastAPI
    participant DB as MySQL
    participant FS as File Storage
    participant BG as Worker process
    participant V as ChromaDB
    participant L as LLM

    FE->>API: POST /documents/upload (PDF + JWT)
    API->>API: Validate JWT, file type, size
    API->>FS: Save file as {uuid}.pdf
    API->>DB: Insert document (status=uploaded) + processing_job
    API-->>FE: 202 Accepted {document_id}
    API->>BG: Start pipeline(document_id)
    BG->>BG: Extract text per page (OCR if needed)
    BG->>DB: Save document_pages
    BG->>BG: Clean + chunk text
    BG->>V: Store chunk embeddings (metadata: user_id, contract_id, page)
    BG->>L: Summarize, classify clauses, extract entities, assess risks (JSON output)
    BG->>DB: Save summary, clauses, entities, risks, auto-reminders
    BG->>DB: status=completed
    loop every 2-3 s
        FE->>API: GET /documents/{id}/status
    end
```

### 3.2 Chat (RAG) flow
```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as FastAPI
    participant V as ChromaDB
    participant L as LLM
    participant DB as MySQL

    FE->>API: POST /chat/sessions/{id}/messages {question}
    API->>API: Embed question
    API->>V: Search top-k chunks WHERE user_id = me (and contract_ids)
    V-->>API: chunks + similarity scores + page numbers
    alt best score below threshold
        API-->>FE: "I couldn't find this in your documents."
    else enough evidence
        API->>L: System rules + context chunks + question
        L-->>API: Answer with [1][2] citation markers
        API->>DB: Save user + assistant messages and sources
        API-->>FE: answer + sources (doc, page, snippet)
    end
```

---

## 4. Frontend Architecture

### 4.1 Technology choices
| Tech | Role | Why |
|---|---|---|
| **React 19** | UI library | Component-based, huge ecosystem, industry standard. |
| **Vite 8** | Dev server & bundler | Starts in milliseconds, instant hot reload; much faster than old Create-React-App. |
| **TypeScript** | Typed JavaScript | Catches bugs before running (e.g. passing a string where a number is expected); self-documenting data shapes. |
| **Tailwind CSS v4** | Styling | Utility classes keep styles next to markup. v4 is configured in CSS (`src/index.css` `@theme`) — there is no `tailwind.config` file. |
| **React Router DOM** | Page navigation | URL → page mapping, protected routes, nested layouts. |
| **Lucide React** | Icons | Clean, consistent, tree-shakeable icon set. |
| **Recharts** | Charts | Declarative React charts for dashboard/risk pages. |
| **Framer Motion** | Animation | Smooth page transitions, modals, list animations. |
| **React Hot Toast** | Notifications | Lightweight success/error toasts. |
| **clsx + tailwind-merge** | Class helpers | `cn()` joins conditional classes and resolves Tailwind conflicts. |
| **oxlint** | Linter | Very fast Rust-based linter (Vite's default template); catches bugs like misuse of hooks. |

### 4.2 Layers
```
Pages  (route-level screens: Dashboard, Contracts, ...)
  └── Feature components  (ContractTable, RiskCard, ChatWindow ...)
        └── UI components  (Button, Card, Modal, Badge, Input ...)  ← design system
Hooks     (useContracts, useAuth, useTheme ...)  ← data + state logic
Services  (api/contracts.ts, api/auth.ts ...)   ← ALL HTTP calls live here
Mock data (mocks/*.ts)                          ← Phase 1 only; swapped for API in Phase 7
Types     (types/*.ts)                          ← shared TypeScript interfaces
Context   (AuthContext, ThemeContext)           ← global state
```

**Key design decision — the service layer:** in Phase 1, `services/contracts.ts` returns mock data (with a fake delay). In Phase 7, we change only that file to call the real API. Pages and components do not change. This is called *programming to an interface*.

### 4.3 Routes
| Path | Page | Access |
|---|---|---|
| `/login` | Login | Public |
| `/register` | Registration | Public |
| `/` → `/dashboard` | Dashboard | Protected |
| `/contracts` | All Contracts | Protected |
| `/contracts/:id` | Contract Details (tabs: Overview, Clauses, Risks, Documents, Timeline) | Protected |
| `/documents` | Document Management | Protected |
| `/upload` | Document Upload | Protected |
| `/assistant` and `/assistant/:sessionId` | AI Assistant | Protected |
| `/risk-analysis` | Risk Analysis | Protected |
| `/reminders` | Reminders | Protected |
| `/reports` | Reports | Protected |
| `/settings` | Settings (Profile, Appearance, Security, AI preferences) | Protected |
| `*` | 404 Not Found | Public |

### 4.4 State management
- **Server data** (contracts, reminders): fetched through service functions inside custom hooks. (We may adopt **TanStack Query** in Phase 7 for caching/refetching — a decision to revisit then.)
- **Global UI state**: React Context (auth user, theme).
- **Local state**: `useState` inside components (open modal, form fields).
- No Redux — unnecessary for this app's size.

### 4.5 Design system (implemented in Phase 1 foundation)
- **Tokens:** colours are CSS variables in `src/index.css` — one set in `:root` (light), one in `.dark`. Tailwind's `@theme inline` turns them into utilities (`bg-surface`, `text-fg-muted`, `border-border`, `bg-primary`, `bg-danger-soft`…). Components never hard-code hex colours, so dark mode works automatically.
- **Theme:** `ThemeProvider` (`src/context/ThemeContext.tsx`) stores `light | dark | system` in `localStorage` and toggles the `dark` class on `<html>`. An inline script in `index.html` applies it before React loads (no white flash).
- **Fonts:** Inter (UI) and JetBrains Mono (numbers/shortcuts) from Google Fonts.
- **Risk colours:** low = green, medium = amber, high = orange, critical = red. Badges use the semantic tokens via `src/lib/risk.ts`. Charts use dedicated `--risk-low/medium/high/critical` tokens (plus a matching `-ink` text colour), validated with a colour-blindness palette checker in **both** themes. The original orange and red were too similar to tell apart (ΔE 7), so the chart set steps clearly from one level to the next.
- **Data flow for pages (Dashboard is the first example):** `mocks/*` (realistic data, dates relative to today) → `services/*.ts` (async functions with a simulated delay, shaped like the planned API) → `hooks/use*.ts` (loading / error / data state) → page + feature components. Phase 7 replaces only the service bodies with real `fetch` calls. All mock services share one in-memory store, `mocks/db.ts`, so a change on one page (e.g. archiving a contract) shows up on the others. It resets on browser reload.
- **Discriminated-union state (Contract Details):** `useContractDetails` returns exactly one of `loading | not_found | error | ready`. TypeScript only allows reading `data` when the state is `ready`, so impossible combinations such as "loading *and* error" can't happen.
- **Source references everywhere:** every AI finding (key term, clause, risk, payment) carries a `pageNumber`, shown as a "p. N" chip that opens the extracted text of that page, so users can check the AI against the document.
- **Upload pipeline (mocked to match the real design):** `POST /documents/upload` returns 202 right away, a background job moves through extracting → chunking → embedding → analyzing, and the page polls `GET /documents/{id}/status`. In Phase 1 `services/documents.ts` simulates the worker with timers, and `advanceJobs()` runs on every mock read so jobs finish even when nobody is on the Upload page. Each file in the UI follows a small state machine (`useUploadQueue`): checking → invalid | ready → uploading → processing → completed | failed.
- **Code splitting:** every page is loaded with `React.lazy` from `src/lib/pageLoaders.ts`. Vite builds one chunk per page; `<Suspense fallback={<PageFallback/>}>` in `AppLayout` keeps the sidebar and top bar on screen while a chunk downloads. Hovering or focusing a sidebar link preloads that page's chunk, so the click needs no download. A pathless route with `errorElement: <RouteError/>` catches render crashes and failed chunk downloads (e.g. a tab left open across a deployment) and offers Reload. Result: first load 1,070 kB → 539 kB (323 → 173 kB gzipped). Recharts ships only in the Dashboard chunk.
- **Authentication (mock in Phase 1):** `services/auth.ts` issues a JWT-shaped token (header.payload.signature; unsigned in the mock) and stores the session in localStorage ("Keep me signed in", 30 days) or sessionStorage (8 h). `restoreSession()` runs before the first render. `RequireAuth` wraps the app shell: signed out → `/login` with `state.from` (except after an explicit sign-out), and auto sign-out on expiry. `PublicOnly` wraps login/register and performs the single post-login redirect (in-app paths only, so it can't be used as an open redirect). Login uses one generic error and a per-email lockout (5 attempts → 30 s); "forgot password" always answers the same. **Phase 7 (decision D10, step 7.1):** access token in memory only (`services/api.ts`), refresh token in the API's httpOnly `cw_refresh` cookie; on a 401 the client asks for a new access token once (one shared refresh for requests that fail together, because a rotated token reused would end every session) and repeats the request; "server unreachable" never signs the user out. Vite proxies `/api` so the page and API are the same site. Real protection = the API returning 401; the frontend guard only hides screens.
- **API client and mappers (step 7.1):** `services/api.ts` is the only code that calls `fetch` (errors → `ApiError` with `code`, `message`, field errors); `services/mappers.ts` converts the API's snake_case records (money as exact decimal strings) into the frontend types; `services/changes.ts` + `useDataVersion()` replace the mock database's change events: a service that changes data calls `emitChange('reminders')` and every screen showing reminders loads them again (decision D11).
- **Live current user (step 7.2):** `services/auth.ts` holds the session (just the user; tokens never go into React state) and notifies subscribers; `useSession()` / `useCurrentUser()` read it with `useSyncExternalStore`, so the top bar, Dashboard greeting and report header update the moment Settings saves (the user object is replaced, never mutated). At start-up `main.tsx` awaits `restoreSession()`: one `POST /auth/refresh` with the httpOnly cookie decides whether you are still signed in, before the first render. No AuthContext was needed.
- **Unsaved-changes guard (Settings → Profile):** React Router's `useBlocker` intercepts in-app navigation (including `?tab=` switches) while the form is dirty, and `beforeunload` covers closing the tab. "Dirty" is derived from form vs saved values, never stored.
- **Reports are snapshots:** `reports.content` stores a JSON copy of the data at generation time, so a saved report never changes when the contract does; "Regenerate" creates a new snapshot. PDF in Phase 1 = the browser's "Save as PDF" with print CSS (`print:hidden` on the app shell, A4 `@page`, light theme forced via `beforeprint`/`afterprint`).
- **Live cross-page data (Reminders badge):** the mock db publishes change events (`onDbChange` / `emitDbChange`); the sidebar badge reads them with React's `useSyncExternalStore`, so completing a reminder on any page updates the badge instantly. `services/reminders.ts` is the single owner of reminder writes. Phase 7: refetch or cache invalidation after mutations.
- **One URL update per user action:** two `setSearchParams` calls in one click overwrite each other (the second still sees the old URL). Components that change several URL values report them together (e.g. the calendar's `onNavigate({ month, day })`).
- **Cross-filtering (Risk Analysis):** severity tiles and category bars each count with every filter *except their own*, so clicking "High" shows which categories the high risks fall into (and vice versa). The status tabs count within the severity, category and search filters. One shared `RiskCard` renders risks on both the contract Risks tab and the portfolio page.
- **Route identity vs URL (lesson from the Assistant):** `/assistant` and `/assistant/3` must be ONE route (`assistant/:sessionId?`) and the page wrapper is keyed by the matched route id, not `location.pathname`. Either mistake remounts the page when the URL gains a session id, which once discarded an answer mid-stream.
- **URL as state (Contracts page):** search, tab, filters, sort and page live in the query string (`useContractQuery`). Back/Forward work, views can be bookmarked, and other pages deep-link into filters (`/contracts?status=expiring_soon`).
- **Charts:** Recharts for axis-based charts (e.g. expiry timeline); plain HTML/CSS for simple bars and the segmented risk bar. Chart colours come from CSS variables, so they switch with the theme. Each chart has a hover tooltip and a text or table equivalent.
- **Components** (`src/components/ui/`): Button, Card/CardHeader/CardContent, Badge, RiskBadge, Input, Textarea, Select, Modal, Tabs, Skeleton, EmptyState, Avatar, PageHeader. Live showcase at `/ui-kit`.
- **Layout** (`src/components/layout/`): AppLayout (sidebar + topbar + animated `<Outlet/>`), Sidebar (collapsible on desktop, slide-in drawer below 1024 px), Topbar (search with ⌘K, theme toggle, notifications, account menu).
- **Navigation config** (`src/lib/navigation.ts`) is the single source for sidebar links and routes.

---

## 5. Backend Architecture

### 5.1 Technology choices
| Tech | Role | Why |
|---|---|---|
| **FastAPI** | Web framework | Async, very fast, automatic OpenAPI docs at `/docs`, built on type hints. Python means the AI code lives in the same language. |
| **Pydantic v2** | Validation & schemas | Declares request/response shapes; rejects bad input automatically. |
| **SQLAlchemy 2.0** | ORM | Write Python classes instead of raw SQL; prevents SQL injection; works with MySQL. |
| **Alembic** | Migrations | Version control for the database schema. |
| **PyMySQL** | MySQL driver | Pure-Python, easy to install on macOS. |
| **python-jose / PyJWT + passlib[bcrypt]** | Auth | Token creation/verification; secure password hashing. |
| **Uvicorn** | ASGI server | Runs FastAPI. |

### 5.2 Layered design
```
Request → Router (HTTP only) → Service (business rules) → Repository (DB queries) → MySQL
                                    ↘ AI services (pdf, chunking, embeddings, rag, llm)
```
- **Routers** — parse HTTP request, call a service, return a response. No business logic.
- **Schemas (Pydantic)** — define input/output JSON.
- **Models (SQLAlchemy)** — define tables.
- **Services** — the real logic: "create contract", "ask question".
- **Repositories** — reusable DB queries, always scoped by `user_id`.
- **Dependencies** — `get_db()` session, `get_current_user()` from JWT.
- **Core** — config (reads `.env`), security, logging, exceptions.

**Why layers?** Each layer can be tested alone, and changing one (e.g. swapping Gemini for OpenAI) does not ripple through the app.

### 5.3 Background processing
**Decision D4 (2026-11-14): a separate worker process** (`python -m app.workers.processor`), with MySQL's `processing_jobs` table as the queue. This replaced the earlier plan of FastAPI `BackgroundTasks`, which run inside the API process: a slow OCR job or a crash there would slow down or take down the API, and a restart would lose the work.

- **Queue:** the upload inserts a `queued` job in the same transaction as the document. No Redis or Celery needed.
- **Claiming:** `SELECT … FOR UPDATE SKIP LOCKED`, so several workers can run at once without ever taking the same job.
- **Isolation:** text extraction runs in a short-lived child process (`app/workers/isolated.py`), which is killed at `EXTRACT_TIMEOUT_SECONDS`. A hostile PDF can hang or crash only that child.
- **Heartbeat and recovery:** a busy worker updates `heartbeat_at` every `JOB_HEARTBEAT_SECONDS`. A `running` job with an old heartbeat (`JOB_STALE_SECONDS`) is queued again, or failed after `JOB_MAX_ATTEMPTS`.
- **Failures:** problems with the file fail at once with a message the user can act on. Other errors are retried with a back-off (`run_after`).
- **Progress:** the job's stage and progress, and the document's status, are saved as the job runs; the UI polls `GET /documents/{id}/status`.
- **Upgrade path:** if MySQL polling ever becomes the bottleneck, swap in Celery/RQ + Redis behind the same `processing_jobs` table.

**Decision D7 (2026-11-14): ChromaDB runs as its own server** (`chroma run --path storage/chroma --port 8001`). The API reads and deletes vectors, the worker writes them; ChromaDB's embedded mode keeps an in-memory copy of the index per process, and step 5.5 saw the API's copy go stale (`Error finding id`). With one server owning the files, every process sees the same index. Tests and the evaluation use embedded mode with a private temporary folder. So a local run is four processes: MySQL, ChromaDB, the API and the worker (plus Ollama for answers).

### 5.4 LLM provider abstraction
```python
class LLMProvider(Protocol):
    def generate(self, prompt: str, system: str | None = None) -> str: ...
    def generate_json(self, prompt: str, schema: type[BaseModel]) -> BaseModel: ...
```
Implementations: `GeminiProvider`, `OpenAIProvider`, `OllamaProvider`. Selected by `LLM_PROVIDER` in `.env`.

---

## 6. Folder Structure

```
ClauseWise/
├── README.md
├── TASKS.md
├── CHANGELOG.md
├── .gitignore
├── docs/
│   ├── requirements.md
│   ├── architecture.md          ← this file
│   ├── database-design.md
│   ├── api-documentation.md
│   ├── rag-workflow.md
│   ├── roadmap.md
│   ├── testing-report.md
│   └── deployment.md
│
├── frontend/                    ← Phase 1
│   ├── index.html
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.app.json         ("@/" path alias → src/)
│   ├── .env.example             (VITE_API_BASE_URL)
│   └── src/
│       ├── main.tsx             app entry
│       ├── App.tsx              router setup
│       ├── assets/
│       ├── components/
│       │   ├── ui/              Button, Card, Input, Modal, Badge, Table, Tabs, Skeleton...
│       │   ├── layout/          AppLayout, Sidebar, Topbar, AuthLayout
│       │   ├── charts/          RiskDonut, ExpiryTimeline, TypeBarChart
│       │   ├── contracts/       ContractTable, ContractFilters, ClauseCard...
│       │   ├── risk/            RiskBadge, RiskCard, RiskScoreGauge
│       │   ├── chat/            ChatWindow, MessageBubble, SourceCitation
│       │   ├── reminders/       ReminderList, ReminderCalendar, ReminderForm
│       │   └── upload/          Dropzone, UploadProgress
│       ├── pages/               one file per route
│       ├── context/             AuthContext, ThemeContext
│       ├── hooks/               useAuth, useTheme, useContracts, useDebounce...
│       ├── services/            api client + per-resource modules
│       ├── mocks/               realistic mock data (Phase 1)
│       ├── types/               TypeScript interfaces
│       ├── lib/                 utils.ts (cn), navigation.ts, risk.ts
│       └── index.css            Tailwind + design tokens
│
├── backend/                     ← Phases 2–6
│   ├── requirements.txt
│   ├── .env.example
│   ├── alembic.ini
│   ├── alembic/versions/        migrations
│   ├── app/
│   │   ├── main.py              FastAPI app, CORS, routers
│   │   ├── core/                config.py, security.py, logging.py, exceptions.py
│   │   ├── db/                  base.py, session.py
│   │   ├── models/              user.py, contract.py, document.py, clause.py ...
│   │   ├── schemas/             Pydantic request/response models
│   │   ├── repositories/        DB query functions
│   │   ├── services/            auth, contract, reminder, dashboard, report ...
│   │   ├── api/
│   │   │   ├── deps.py          get_db, get_current_user
│   │   │   └── v1/              auth.py, contracts.py, documents.py, chat.py ...
│   │   ├── ai/
│   │   │   ├── pdf_extractor.py
│   │   │   ├── ocr.py
│   │   │   ├── text_cleaner.py
│   │   │   ├── chunker.py
│   │   │   ├── embeddings.py
│   │   │   ├── vector_store.py
│   │   │   ├── retriever.py
│   │   │   ├── llm/             base.py, gemini.py, openai.py, ollama.py
│   │   │   ├── prompts/         summary, clauses, risks, entities, qa, compare
│   │   │   └── pipeline.py      orchestrates document processing
│   │   └── workers/             worker process (processor.py) + isolated extraction
│   ├── storage/                 uploaded PDFs (git-ignored)
│   ├── chroma_data/             vector DB files (git-ignored)
│   └── tests/
│       ├── conftest.py
│       ├── unit/
│       ├── integration/
│       ├── fixtures/            sample contract PDFs
│       └── rag_eval/            question/answer evaluation set
│
├── postman/                     Postman collection + environment
└── docker-compose.yml           ← Phase 9
```

---

## 7. How the Modules Connect (end-to-end example)

*Priya uploads `rental_agreement.pdf`.*

1. **Frontend** `UploadPage` → `services/documents.ts` → `POST /api/v1/documents/upload`.
2. **Backend** `api/v1/documents.py` validates JWT via `deps.get_current_user`, then calls `services/document_service.py`.
3. Service saves the file to `storage/` and inserts rows in `contracts`, `documents`, `processing_jobs` (MySQL).
4. `ai/pipeline.py` runs in the background: `pdf_extractor` → `text_cleaner` → `chunker` → `embeddings` → `vector_store` (ChromaDB) → LLM prompts → saves `clauses`, `extracted_entities`, `risk_assessments`, `reminders`.
5. Frontend polls status, then shows the **Contract Details** page.
6. Priya opens **AI Assistant** and asks "How many days' notice do I need to give?" → `ai/retriever.py` finds the chunk on page 4 → LLM answers → response cites *rental_agreement.pdf, p.4*.
7. **Dashboard** now shows the new contract and a reminder "Notice deadline in 45 days".

---

## 8. Deployment Strategy (summary)

See `docs/deployment.md` for details.

| Component | Development | Production (planned) |
|---|---|---|
| Frontend | `npm run dev` (Vite, port 5173) | Static build on **Vercel** or Netlify (HTTPS, CDN) |
| Backend | `uvicorn --reload` (port 8000) | Docker container on **Render / Railway / a VPS** |
| MySQL | Local Homebrew MySQL 9 | Managed MySQL (Railway, Aiven, or AWS RDS) |
| ChromaDB | Local folder `chroma_data/` | Persistent disk volume attached to backend |
| PDFs | Local folder `storage/` | Persistent volume or S3-compatible bucket |
| Secrets | `.env` (git-ignored) | Platform environment variables |

---

## 9. Potential Technical Challenges & Mitigations

| # | Challenge | Why it is hard | Mitigation |
|---|---|---|---|
| 1 | **Python 3.14 compatibility** | PyTorch (needed by Sentence Transformers) and ChromaDB may not have wheels for 3.14 yet. | Use a **Python 3.12** virtual environment (install via `brew install python@3.12` or `uv`). |
| 2 | **Scanned PDFs** | No text layer; OCR is slow and error-prone. | Detect pages with < 50 chars, OCR only those with Tesseract; mark OCR'd text with lower confidence. |
| 3 | **Losing page numbers during chunking** | Naive splitting merges pages. | Chunk *per page* (with small overlap carried across pages) and store `page_start`/`page_end` metadata on each chunk. |
| 4 | **LLM hallucination** | LLMs confidently invent clauses. | Strict grounded prompt, relevance threshold, "I don't know" path, citations required, low temperature, show sources in UI. |
| 5 | **Unreliable JSON from LLM** | Output may be malformed. | Use provider JSON/structured-output modes + Pydantic validation + one automatic retry with the error message. |
| 6 | **Long contracts exceed context window** | 80-page MSA ≈ 50k tokens. | Map-reduce summarisation (summarise sections, then combine); clause extraction per section. |
| 7 | **Data leakage between users** | Vector search ignores SQL permissions. | Every Chroma query includes `where={"user_id": ...}`; tests prove isolation. |
| 8 | **Slow processing blocks the API** | Embedding + LLM calls take seconds–minutes. | Separate worker process + status polling; embedding model loaded once per worker. |
| 9 | **LLM cost & rate limits** | Free tiers are limited. | Cache AI results in MySQL; run analyses once per document; Ollama as free local fallback. |
| 10 | **Date ambiguity** | "01/02/2026" = Jan 2 or Feb 1? "12 months from the Effective Date". | LLM extracts raw text + normalized ISO date + confidence; `dateparser` assists; user can correct values. |
| 11 | **Keeping MySQL and Chroma in sync** | Deleting a document must remove vectors too. | Single `delete_document` service that deletes from both; chunk IDs stored in MySQL. |
| 12 | **Legal liability perception** | Users may treat output as legal advice. | Persistent disclaimer on risk/report pages; wording "potential risk", "consider asking a lawyer". |
