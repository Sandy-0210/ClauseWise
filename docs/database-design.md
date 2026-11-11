# ClauseWise — Database Design (MySQL)

| Version | Status | Last updated |
|---|---|---|
| 0.1 | Phase 0 design — implemented in Phase 2 | 2026-11-11 |

---

## 1. Design Principles

1. **Every user-owned row traces back to `users.id`.** Contracts store `user_id` directly; child tables reach the user through the contract. Chat and reminders also store `user_id` directly for fast filtering.
2. **Normalisation (3NF)** — each fact stored once. Example: a clause belongs to one contract; we don't copy contract title into the clause table.
3. **Page references everywhere** — clauses, entities, risks, chunks, and chat sources store `page_number`.
4. **Foreign keys with `ON DELETE CASCADE`** — deleting a contract deletes its documents, clauses, risks, etc.
5. **Indexes on every column used in `WHERE`, `JOIN`, or `ORDER BY`** for common screens.
6. **`InnoDB` engine, `utf8mb4` charset** — transactions, foreign keys, and full Unicode (₹, €, emojis).
7. **Timestamps** `created_at` / `updated_at` on all main tables.
8. **Enums** for fixed vocabularies (status, severity). (Stored as MySQL `ENUM` via SQLAlchemy `Enum`.)

## 2. ER Diagram

```mermaid
erDiagram
    USERS ||--o{ CONTRACTS : owns
    USERS ||--o{ REFRESH_TOKENS : has
    USERS ||--o{ REMINDERS : has
    USERS ||--o{ CHAT_SESSIONS : has
    USERS ||--o{ ACTIVITY_LOGS : generates

    CONTRACTS ||--o{ DOCUMENTS : contains
    CONTRACTS ||--o{ CLAUSES : has
    CONTRACTS ||--o{ EXTRACTED_ENTITIES : has
    CONTRACTS ||--o{ RISK_ASSESSMENTS : has
    CONTRACTS ||--o{ PAYMENT_OBLIGATIONS : has
    CONTRACTS ||--o{ REMINDERS : triggers
    CONTRACTS ||--o{ REPORTS : produces

    DOCUMENTS ||--o{ DOCUMENT_PAGES : has
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : split_into
    DOCUMENTS ||--o{ PROCESSING_JOBS : processed_by

    CLAUSES ||--o{ RISK_ASSESSMENTS : may_cause

    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains
    CHAT_SESSIONS }o--o{ CONTRACTS : scoped_to
    CHAT_MESSAGES ||--o{ CHAT_MESSAGE_SOURCES : cites
    DOCUMENT_CHUNKS ||--o{ CHAT_MESSAGE_SOURCES : referenced_by

    USERS {
        bigint id PK
        varchar email UK
        varchar password_hash
        varchar full_name
        varchar organization
        enum theme_preference
        bool is_active
        datetime last_login_at
        datetime created_at
        datetime updated_at
    }
    CONTRACTS {
        bigint id PK
        bigint user_id FK
        varchar title
        enum contract_type
        enum status
        varchar counterparty
        date effective_date
        date expiry_date
        bool auto_renewal
        int notice_period_days
        decimal contract_value
        char currency
        varchar governing_law
        text executive_summary
        longtext detailed_summary
        tinyint risk_score
        enum risk_level
        bool is_favorite
        datetime created_at
        datetime updated_at
    }
    DOCUMENTS {
        bigint id PK
        bigint contract_id FK
        varchar original_filename
        varchar stored_filename UK
        varchar mime_type
        bigint file_size_bytes
        char sha256_hash
        int page_count
        bool is_scanned
        enum status
        text error_message
        datetime uploaded_at
        datetime processed_at
    }
    DOCUMENT_PAGES {
        bigint id PK
        bigint document_id FK
        int page_number
        longtext text
        bool ocr_used
        int char_count
    }
    DOCUMENT_CHUNKS {
        bigint id PK
        bigint document_id FK
        int chunk_index
        int page_start
        int page_end
        text content
        int token_count
        varchar vector_id UK
    }
    PROCESSING_JOBS {
        bigint id PK
        bigint document_id FK
        enum stage
        enum status
        tinyint progress
        text error_message
        datetime started_at
        datetime finished_at
    }
    CLAUSES {
        bigint id PK
        bigint contract_id FK
        bigint document_id FK
        enum clause_type
        varchar title
        text original_text
        text plain_english
        int page_number
        decimal confidence
        enum importance
    }
    EXTRACTED_ENTITIES {
        bigint id PK
        bigint contract_id FK
        bigint document_id FK
        enum entity_type
        varchar label
        text raw_value
        varchar normalized_value
        int page_number
        decimal confidence
        bool user_verified
    }
    RISK_ASSESSMENTS {
        bigint id PK
        bigint contract_id FK
        bigint clause_id FK
        varchar title
        enum category
        enum severity
        text explanation
        text recommendation
        int page_number
        enum review_status
        datetime created_at
    }
    PAYMENT_OBLIGATIONS {
        bigint id PK
        bigint contract_id FK
        varchar description
        decimal amount
        char currency
        enum frequency
        date next_due_date
        varchar due_rule
        int page_number
    }
    REMINDERS {
        bigint id PK
        bigint user_id FK
        bigint contract_id FK
        varchar title
        text description
        enum reminder_type
        date due_date
        int remind_days_before
        enum priority
        enum status
        enum source
        datetime completed_at
    }
    CHAT_SESSIONS {
        bigint id PK
        bigint user_id FK
        varchar title
        enum scope
        datetime created_at
        datetime updated_at
    }
    CHAT_MESSAGES {
        bigint id PK
        bigint session_id FK
        enum role
        longtext content
        bool grounded
        int latency_ms
        datetime created_at
    }
    CHAT_MESSAGE_SOURCES {
        bigint id PK
        bigint message_id FK
        bigint chunk_id FK
        int citation_index
        int page_number
        decimal relevance_score
    }
    REPORTS {
        bigint id PK
        bigint contract_id FK
        enum report_type
        json content
        varchar file_path
        datetime generated_at
    }
    REFRESH_TOKENS {
        bigint id PK
        bigint user_id FK
        char token_hash UK
        datetime expires_at
        datetime revoked_at
    }
    ACTIVITY_LOGS {
        bigint id PK
        bigint user_id FK
        varchar action
        varchar entity_type
        bigint entity_id
        json details
        datetime created_at
    }
```

Junction table (not drawn above for clarity): **`chat_session_contracts(session_id, contract_id)`** — which contracts a chat session is allowed to search. Empty = all of the user's contracts.

## 3. Table Reference

### 3.1 `users`
| Column | Type | Constraints | Notes |
|---|---|---|---|
| id | BIGINT UNSIGNED | PK, AUTO_INCREMENT | |
| email | VARCHAR(255) | NOT NULL, UNIQUE | stored lowercase |
| password_hash | VARCHAR(255) | NOT NULL | bcrypt hash — never the password |
| full_name | VARCHAR(120) | NOT NULL | |
| organization | VARCHAR(160) | NULL | |
| theme_preference | ENUM('light','dark','system') | DEFAULT 'system' | |
| is_active | BOOLEAN | DEFAULT TRUE | |
| last_login_at | DATETIME | NULL | |
| created_at / updated_at | DATETIME | DEFAULT CURRENT_TIMESTAMP | |

### 3.2 `contracts`
| Column | Type | Constraints / Notes |
|---|---|---|
| user_id | BIGINT | FK → users.id ON DELETE CASCADE, **INDEX** |
| title | VARCHAR(255) | NOT NULL |
| contract_type | ENUM('nda','rental','employment','service','freelance','loan','partnership','other') | |
| status | ENUM('draft','processing','active','expiring_soon','expired','terminated','archived') | INDEX |
| counterparty | VARCHAR(255) | NULL |
| effective_date, expiry_date | DATE | expiry_date INDEX |
| auto_renewal | BOOLEAN | NULL = unknown |
| notice_period_days | INT | NULL |
| contract_value | DECIMAL(15,2) | money: never FLOAT |
| currency | CHAR(3) | ISO 4217 (INR, USD) |
| governing_law | VARCHAR(120) | |
| executive_summary | TEXT | AI generated |
| detailed_summary | LONGTEXT | AI generated |
| risk_score | TINYINT UNSIGNED | 0–100, CHECK constraint |
| risk_level | ENUM('low','medium','high','critical') | INDEX |
| is_favorite | BOOLEAN | DEFAULT FALSE |

Composite indexes: `(user_id, status)`, `(user_id, expiry_date)`, `(user_id, contract_type)`. FULLTEXT index on `(title, counterparty)` for keyword search.

> **Why `DECIMAL` for money?** `FLOAT` stores binary approximations: 0.1 + 0.2 = 0.30000000000000004. `DECIMAL(15,2)` stores exact rupees and paise.

### 3.3 `documents`
| Column | Notes |
|---|---|
| contract_id | FK → contracts ON DELETE CASCADE, INDEX |
| original_filename | as uploaded — **display only** |
| stored_filename | UUID-based name on disk — UNIQUE (prevents path tricks) |
| sha256_hash | duplicate detection; INDEX |
| status | ENUM('uploaded','extracting','chunking','embedding','analyzing','completed','failed') |
| is_scanned | TRUE if OCR used on any page |

### 3.4 `document_pages`, `document_chunks`
- `document_pages`: UNIQUE `(document_id, page_number)`.
- `document_chunks`: UNIQUE `(document_id, chunk_index)`; `vector_id` UNIQUE — the same ID as in ChromaDB, links both stores.

### 3.5 `processing_jobs`
Tracks pipeline progress. `stage` ENUM matches document status; `progress` 0–100. Allows the UI progress bar and retry.

### 3.6 `clauses`
`clause_type` ENUM('termination','payment','confidentiality','indemnity','liability','non_compete','non_solicitation','renewal','governing_law','dispute_resolution','intellectual_property','force_majeure','warranty','assignment','security_deposit','maintenance','other'). `importance` ENUM('low','medium','high'). INDEX `(contract_id, clause_type)`.

### 3.7 `extracted_entities`
`entity_type` ENUM('party','effective_date','expiry_date','renewal_date','notice_period','payment_amount','payment_due','governing_law','jurisdiction','signatory','security_deposit','other'). `normalized_value` holds e.g. ISO date `2027-03-31` or number `25000.00`; `user_verified` set when user corrects/confirms. INDEX `(contract_id, entity_type)`.

### 3.8 `risk_assessments`
`severity` ENUM('low','medium','high','critical'); `category` ENUM('financial','legal','operational','compliance','termination','liability','privacy','other'); `review_status` ENUM('open','reviewed','accepted','dismissed'). `clause_id` FK nullable, ON DELETE SET NULL. INDEX `(contract_id, severity)`.

### 3.9 `payment_obligations`
`frequency` ENUM('one_time','monthly','quarterly','half_yearly','yearly','milestone','other').

### 3.10 `reminders`
`reminder_type` ENUM('expiry','renewal_notice','payment','review','custom'); `priority` ENUM('low','medium','high'); `status` ENUM('pending','completed','snoozed','dismissed'); `source` ENUM('auto','manual'). `contract_id` nullable (custom reminders). INDEX `(user_id, status, due_date)`.

### 3.11 `chat_sessions`, `chat_messages`, `chat_message_sources`
`scope` ENUM('single','multiple','all'). `role` ENUM('user','assistant','system'). `chat_message_sources.chunk_id` FK ON DELETE SET NULL (keep message even if document deleted; `page_number` duplicated so citation still displays). INDEX `(session_id, created_at)`.

### 3.12 `reports`, `refresh_tokens`, `activity_logs`
- `reports.content` JSON snapshot of the report so it can be re-rendered.
- `refresh_tokens.token_hash` — we store a SHA-256 of the token, not the token itself.
- `activity_logs` — powers the dashboard "Recent activity" feed.

## 4. Example Queries (what the app will ask)

```sql
-- Dashboard: contracts expiring in the next 30 days
SELECT id, title, expiry_date
FROM contracts
WHERE user_id = :uid AND expiry_date BETWEEN CURDATE() AND CURDATE() + INTERVAL 30 DAY
ORDER BY expiry_date;            -- uses index (user_id, expiry_date)

-- Risk distribution chart
SELECT r.severity, COUNT(*) AS total
FROM risk_assessments r JOIN contracts c ON c.id = r.contract_id
WHERE c.user_id = :uid AND r.review_status <> 'dismissed'
GROUP BY r.severity;
```

## 5. Migrations
- **Alembic** generates versioned migration scripts from SQLAlchemy models (`alembic revision --autogenerate`), applied with `alembic upgrade head`.
- Migration files are committed to Git so any machine can rebuild the same schema.
- A seed script will insert a demo user and sample contracts for testing.

## 6. Status
Design only. Tables are created in **Phase 2** after frontend approval.
