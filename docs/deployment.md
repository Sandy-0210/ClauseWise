# ClauseWise — Deployment Strategy

| Version | Status | Last updated |
|---|---|---|
| 0.1 | Phase 0 plan — executed in Phase 9 | 2026-11-11 |

## 1. Environments

| Environment | Purpose | Where |
|---|---|---|
| **Local (dev)** | Daily development | Your Mac: Vite :5173, Uvicorn :8000, Homebrew MySQL :3306, local Chroma folder |
| **Production** | Live demo for evaluation | Cloud (below) |

## 2. Target Production Setup (recommended, low-cost)

```mermaid
flowchart LR
    B[Browser] -->|HTTPS| V[Vercel<br/>React static build]
    V -->|HTTPS API calls| R[Render / Railway<br/>Docker: FastAPI + Uvicorn]
    R --> M[(Managed MySQL)]
    R --> D[(Persistent disk<br/>chroma_data/ + storage/)]
    R --> L[LLM API<br/>Gemini / OpenAI]
```

| Part | Choice | Why |
|---|---|---|
| Frontend | **Vercel** (or Netlify) | Free tier, automatic HTTPS, deploy on `git push` |
| Backend | **Docker** image on **Render** or **Railway** | Same container runs locally and in cloud; supports persistent disks |
| MySQL | Railway MySQL / Aiven / AWS RDS | Managed backups, no server maintenance |
| Vectors + PDFs | Persistent disk volume mounted to backend | Chroma is file-based; must survive restarts |
| LLM | Gemini or OpenAI API (Ollama not practical on small cloud servers) | |

*Note:* the embedding model (~90 MB) and PyTorch need ~1–2 GB RAM. We'll choose a backend plan with enough memory or use a CPU-only torch build to keep the image small. Final platform choice is confirmed in Phase 9 based on free-tier limits at that time.

## 3. Configuration
- All settings via environment variables; `.env.example` files list every key with dummy values.
- Real `.env` files are git-ignored.
- Production: `DEBUG=false`, strong random `JWT_SECRET_KEY`, `CORS_ORIGINS` = the Vercel URL only.

## 4. Security in production
- HTTPS everywhere (provided by Vercel/Render).
- CORS restricted to the frontend domain.
- Rate limiting on auth and chat endpoints: in the app since step 8.6 (per IP address, in memory, see `docs/api-documentation.md`). Behind the reverse proxy:
  - uvicorn must trust **only** the proxy: `--forwarded-allow-ips=<proxy address>`. In development it runs with `--no-proxy-headers`, because otherwise a typed `X-Forwarded-For` header gets a fresh allowance (seen live in 8.6).
  - The proxy must **overwrite** `X-Forwarded-For` with the visitor's address, not add to the one the visitor sent.
  - With more than one API process, each counts on its own (the limit multiplies). Keep one process, or move the counts to MySQL / Redis.
- DB user with least privileges (no `DROP`/`GRANT`).
- **ChromaDB on a private network only** (step 8.5): chromadb 1.5.9 has an unpatched advisory (CVE-2026-45829) that lets anyone who can send requests to it run code. The ChromaDB container gets no published port. Only the API and worker containers can reach it. Check for a fixed chromadb with `pip-audit` before each release.
- Security headers on every API answer (step 8.5): `nosniff`, `X-Frame-Options: DENY`, `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `Cross-Origin-Resource-Policy: same-origin`. The reverse proxy adds HSTS and a Content-Security-Policy for the frontend.

## 5. Logging & Monitoring
- Structured JSON logs with request ID, user ID, path, status, duration.
- `/api/v1/health` endpoint used by the platform's health checks.
- Error tracking: **Sentry** free tier (optional).
- Uptime check: UptimeRobot (optional).

## 6. Release process
1. All tests pass locally.
2. Merge to `main`, tag version.
3. Platform auto-deploys; run `alembic upgrade head` on release.
4. Smoke test the live app (login, upload, chat).
