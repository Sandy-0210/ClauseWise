# ClauseWise — Requirements Document

> **Understand Every Clause. Make Smarter Decisions.**

| Item | Value |
|---|---|
| Document | Product & Software Requirements (PRD + SRS) |
| Version | 0.1 (Phase 0 draft) |
| Status | Awaiting approval |
| Last updated | 2026-11-11 |

---

## 1. Problem Statement

People sign contracts they do not fully understand. A typical rental agreement is 10–20 pages, an employment contract 15–30, and a vendor master service agreement can exceed 50. Important details hide inside dense legal language:

- An auto-renewal clause that silently locks you in for another year unless you give 90 days' notice.
- A non-compete that stops you working in your industry for 2 years.
- An uncapped liability or one-sided indemnity clause.
- Late-payment penalties of 2% per month.

Individuals and small businesses usually cannot afford a lawyer to review every document, and they lose track of renewal dates and payment deadlines across many contracts.

## 2. Product Vision

ClauseWise is a web platform where a user uploads contract PDFs and gets:

1. A plain-English **summary** of the contract.
2. Every **important clause** found, classified and explained simply.
3. **Risk flags** with severity and reasoning (as preliminary AI assistance — *not legal advice*).
4. Extracted **parties, dates, payment obligations, renewal terms**.
5. Automatic **reminders** before deadlines.
6. A **chat assistant** that answers questions *only* from the uploaded documents and cites the page number.
7. **Comparison** of two contracts side by side.
8. Downloadable **intelligence reports**.

## 3. Target Users (Personas)

| Persona | Example | Main need |
|---|---|---|
| **Individual** | Priya, a tenant signing an 11-month rental agreement | "What am I agreeing to? When must I give notice?" |
| **Freelancer / Employee** | Arjun, reviewing a job offer with a non-compete | "Is anything in here unusual or risky?" |
| **Small business owner** | Meera, managing 30 vendor contracts | "Which contracts renew next month? What do I owe and when?" |
| **Student / Researcher** | Evaluator of this final-year project | Clear demonstration of AI + RAG + full-stack engineering |

## 4. Scope

### In scope (v1.0)
- Single-user accounts (each user sees only their own data).
- PDF upload (text-based and scanned).
- Contract types: NDA, Rental/Lease, Employment, Service/Vendor, Freelance, Loan, Other.
- English-language contracts.
- Web application (desktop + mobile-responsive).

### Out of scope (v1.0) — future enhancements
- Team workspaces / multi-user sharing and roles.
- DOCX, image, or email ingestion.
- Non-English contracts.
- E-signature, contract drafting, or redlining.
- Native mobile apps.
- Real email/SMS delivery of reminders (v1 shows in-app reminders; email is a stretch goal).

---

## 5. Functional Requirements

Priority: **M** = Must have, **S** = Should have, **C** = Could have.

### FR-1 Authentication & Account
| ID | Requirement | Priority |
|---|---|---|
| FR-1.1 | User can register with full name, email, and password. | M |
| FR-1.2 | Passwords are validated (min 8 chars, letter + number) and stored hashed (bcrypt). | M |
| FR-1.3 | User can log in and receive a JWT access token (+ refresh token). | M |
| FR-1.4 | User can log out (client discards tokens; refresh token revoked). | M |
| FR-1.5 | User can view and update profile (name, organization). | S |
| FR-1.6 | User can change password. | S |
| FR-1.7 | User can choose light / dark / system theme (persisted). | S |

### FR-2 Document Upload & Management
| ID | Requirement | Priority |
|---|---|---|
| FR-2.1 | User can upload one or more PDF files via drag-and-drop or file picker. | M |
| FR-2.2 | System validates file type (real PDF signature, not just extension) and size (≤ 20 MB). | M |
| FR-2.3 | User can attach the PDF to a new or existing contract, and set title, type, and counterparty. | M |
| FR-2.4 | System shows processing status per document: `uploaded → extracting → chunking → embedding → analyzing → completed / failed`. | M |
| FR-2.5 | User can view the original PDF in the browser. | S |
| FR-2.6 | User can delete a document (removes file, DB rows, and vectors). | M |
| FR-2.7 | User can re-process a failed document. | S |
| FR-2.8 | Duplicate uploads are detected by file hash and the user is warned. | C |

### FR-3 Contract Management
| ID | Requirement | Priority |
|---|---|---|
| FR-3.1 | User can list all contracts with pagination. | M |
| FR-3.2 | User can filter by type, status (active / expiring soon / expired / draft), and risk level. | M |
| FR-3.3 | User can search contracts by title, counterparty, or keyword. | M |
| FR-3.4 | User can sort by upload date, expiry date, risk score, or title. | M |
| FR-3.5 | User can view contract details: summary, parties, key dates, financials, clauses, risks, documents. | M |
| FR-3.6 | User can edit contract metadata and correct AI-extracted values. | S |
| FR-3.7 | User can delete / archive a contract. | M |
| FR-3.8 | User can tag/favourite contracts. | C |

### FR-4 AI Document Intelligence
| ID | Requirement | Priority |
|---|---|---|
| FR-4.1 | Extract text from PDFs, preserving page numbers. | M |
| FR-4.2 | Apply OCR to scanned pages with little or no extractable text. | S |
| FR-4.3 | Generate an executive summary (short) and detailed summary. | M |
| FR-4.4 | Identify and classify clauses (e.g. Termination, Payment, Confidentiality, Indemnity, Liability, Non-compete, Renewal, Governing Law, Dispute Resolution, IP, Force Majeure). | M |
| FR-4.5 | Explain each clause in plain English. | M |
| FR-4.6 | Extract entities: parties, effective date, expiry date, renewal terms, notice period, governing law, payment amounts, currency, payment schedule. | M |
| FR-4.7 | Every extracted item stores its source page number. | M |
| FR-4.8 | Show an AI confidence indicator for extracted values. | S |

### FR-5 Risk Analysis
| ID | Requirement | Priority |
|---|---|---|
| FR-5.1 | Detect potentially risky clauses and assign severity: Low / Medium / High / Critical. | M |
| FR-5.2 | Each risk includes: title, category, explanation, why it matters, suggested question to ask / mitigation, and source page. | M |
| FR-5.3 | Compute an overall contract risk score (0–100). | M |
| FR-5.4 | Display a clear disclaimer: *"Preliminary AI assistance, not legal advice."* | M |
| FR-5.5 | User can mark a risk as reviewed / accepted / dismissed. | S |
| FR-5.6 | Risk Analysis page shows portfolio-wide risk distribution and charts. | M |

### FR-6 AI Assistant (RAG Chat)
| ID | Requirement | Priority |
|---|---|---|
| FR-6.1 | User can ask natural-language questions about one contract, several selected contracts, or all their contracts. | M |
| FR-6.2 | Answers are grounded only in retrieved document chunks. | M |
| FR-6.3 | Every answer includes source citations (document name + page number + snippet). | M |
| FR-6.4 | When evidence is insufficient, the assistant says so instead of guessing. | M |
| FR-6.5 | Chat sessions and messages are saved; user can revisit, rename, and delete sessions. | M |
| FR-6.6 | Suggested starter questions are shown ("When does this contract expire?"). | S |
| FR-6.7 | Answers stream token-by-token. | C |

### FR-7 Reminders & Deadlines
| ID | Requirement | Priority |
|---|---|---|
| FR-7.1 | Auto-create reminders from extracted dates (expiry, renewal notice deadline, payment due). | M |
| FR-7.2 | User can create, edit, complete, snooze, and delete reminders manually. | M |
| FR-7.3 | Reminders page shows list + calendar views, with filters (upcoming, overdue, completed). | M |
| FR-7.4 | Dashboard shows upcoming deadlines (next 30 days). | M |
| FR-7.5 | In-app notification badge for due/overdue reminders. | S |
| FR-7.6 | Email notifications. | C |

### FR-8 Contract Comparison
| ID | Requirement | Priority |
|---|---|---|
| FR-8.1 | User selects two contracts to compare. | S |
| FR-8.2 | System shows side-by-side comparison of key terms, clauses present/missing, and risk differences. | S |

### FR-9 Dashboard & Reports
| ID | Requirement | Priority |
|---|---|---|
| FR-9.1 | Dashboard KPIs: total contracts, active, expiring in 30 days, high-risk count, total contract value. | M |
| FR-9.2 | Charts: contracts by type, risk distribution, expiry timeline, monthly uploads. | M |
| FR-9.3 | Recent activity feed. | S |
| FR-9.4 | Generate a contract intelligence report (summary, key terms, clauses, risks, dates) for a contract. | M |
| FR-9.5 | Export report as PDF. | S |
| FR-9.6 | Portfolio report across all contracts. | C |

### FR-10 Natural-Language Search
| ID | Requirement | Priority |
|---|---|---|
| FR-10.1 | User can search semantically ("contracts with auto-renewal", "agreements governed by Indian law"). | S |

---

## 6. Non-Functional Requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-1 | **Security** | Passwords hashed with bcrypt; JWT with expiry (access 30 min, refresh 7 days); all secrets in environment variables; HTTPS in production. |
| NFR-2 | **Authorization / Data isolation** | Every DB query and every vector search is filtered by `user_id`. A user can never read another user's contracts, chunks, or chats. |
| NFR-3 | **Input validation** | All API inputs validated by Pydantic; file type verified by magic bytes; uploaded filenames never used as storage paths. |
| NFR-4 | **Performance** | Non-AI API calls respond in < 300 ms (p95) locally. A 20-page text PDF finishes processing in < 60 s. Chat answer begins in < 5 s. |
| NFR-5 | **Responsiveness** | Uploads return immediately; heavy processing runs in background tasks; UI polls status. |
| NFR-6 | **Usability** | Clean, consistent UI; works from 360 px mobile width to 1920 px desktop; light & dark themes; keyboard accessible; WCAG AA colour contrast. |
| NFR-7 | **Reliability** | Processing failures are recorded with an error message and can be retried; no partial data left silently. |
| NFR-8 | **Explainability / Trust** | AI outputs show source page references; risk analysis shows disclaimer; low-confidence extractions are marked. |
| NFR-9 | **Maintainability** | Modular code (routers → services → repositories); typed code (TypeScript, Python type hints); linting & formatting; documented APIs (OpenAPI). |
| NFR-10 | **Portability / LLM independence** | LLM provider is swappable (Gemini / OpenAI / Ollama) via configuration, behind a common interface. |
| NFR-11 | **Testability** | Backend test coverage ≥ 70% on services; key frontend flows tested; RAG evaluated on a fixed question set. |
| NFR-12 | **Privacy** | Users can delete their documents and all derived data. Contract text is sent only to the configured LLM provider; Ollama option allows fully local processing. |
| NFR-13 | **Observability** | Structured logs with request IDs; health-check endpoint; processing job timings recorded. |
| NFR-14 | **Cost awareness** | Embeddings run locally (Sentence Transformers) — no per-call cost. LLM calls are minimised and results cached in the DB. |

---

## 7. Assumptions & Constraints

- Development on macOS (Apple Silicon) with Node 24, MySQL 9.6, Git installed.
- **Python 3.12** will be used for the backend virtual environment (Python 3.14 is installed, but several ML libraries such as PyTorch/ChromaDB may not yet ship wheels for it — see `docs/architecture.md § Technical Challenges`).
- At least one LLM option is available: a free Gemini API key, an OpenAI key, or Ollama running locally.
- AI output can be wrong. The product must always present it as assistance, not legal advice.

## 8. Acceptance Criteria (project-level)

ClauseWise v1.0 is "done" when a new user can:
1. Register and log in.
2. Upload a real rental agreement PDF.
3. See it processed, with a summary, classified clauses, risks, and extracted dates — each with page references.
4. Ask "What is the notice period?" and get a correct answer citing the right page.
5. See auto-created reminders for the expiry/notice dates.
6. Download a report.
7. Not be able to access another user's data (verified by tests).
