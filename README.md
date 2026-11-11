# ClauseWise

> **Understand Every Clause. Make Smarter Decisions.**

ClauseWise is an AI-powered contract intelligence and management platform. Upload PDF contracts (NDAs, rental agreements, employment contracts, service agreements) and get plain-English summaries, classified clauses, risk flags, extracted dates and payments, automatic reminders, and a document-grounded AI assistant that cites page numbers.

> ⚠️ Risk analysis is preliminary AI assistance, **not legal advice**.

## Status

🟡 **Phase 1 — Frontend** (foundation done: design system + layout; pages in progress). See [TASKS.md](TASKS.md).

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
| [API Documentation](docs/api-documentation.md) | Endpoint plan |
| [RAG Workflow](docs/rag-workflow.md) | Chunking, embeddings, retrieval, grounded answers |
| [Roadmap](docs/roadmap.md) | Phases 0–10 |
| [Testing](docs/testing-report.md) | Strategy and execution log |
| [Deployment](docs/deployment.md) | Production plan |

## Getting Started

### Frontend
Requires Node.js 20+.

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Other scripts: `npm run lint`, `npm run build`, `npm run preview`.

Backend setup will be added in Phase 3.
