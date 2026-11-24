"""
Application settings, read once from environment variables / backend/.env.

Why a settings class instead of os.getenv() everywhere?
- One place lists every setting the app needs, with its type and default.
- Values are checked at startup (e.g. DB_PORT must be a number), so a typo fails
  immediately with a clear message instead of deep inside a request.
- Secrets use SecretStr, which prints as '**********' — they can't leak into logs by accident.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

BACKEND_DIR = Path(__file__).resolve().parents[2]  # .../ClauseWise/backend
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",  # unknown keys in .env are ignored, not an error
    )

    app_env: str = Field(default="development", description="development | test | production")
    app_name: str = "ClauseWise API"
    app_version: str = "0.3.0"
    # "Today" for business rules (expiring soon, overdue). Our users are in India; the database
    # still stores UTC timestamps. One definition, so the API and the UI never disagree at midnight.
    app_timezone: str = "Asia/Kolkata"

    # Browsers only let these web pages call the API (CORS). The Vite dev server by default.
    # In .env, a JSON list: CORS_ORIGINS=["http://localhost:5173","https://clausewise.example"]
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    db_host: str = "localhost"
    db_port: int = 3306
    db_name: str = "clausewise"
    db_test_name: str = "clausewise_test"
    db_migrations_name: str = "clausewise_migrations"  # step 8.3: an empty database where every migration is run up and down
    db_user: str = "clausewise_app"
    # No default: the app must not start without a real password.
    db_password: SecretStr

    # ---------- authentication (step 3.3) ----------
    # Signs access tokens. Required, at least 32 characters, only in .env.
    jwt_secret_key: SecretStr = Field(min_length=32)
    jwt_algorithm: str = "HS256"  # HMAC-SHA256: the same secret signs and verifies
    access_token_minutes: int = 15  # short: a stolen access token is useful only briefly
    refresh_token_hours: int = 8  # normal sign-in: one working day
    refresh_token_remember_days: int = 30  # "Keep me signed in"
    login_lock_after_failures: int = 5  # same rule as the frontend: 5 wrong passwords in a row…
    login_lock_seconds: int = 30  # …lock that email for 30 seconds
    rate_limits_enabled: bool = True  # step 8.6: requests per IP address (app/core/rate_limit.py); off only to measure
    # Step 7.1 (decision D10): the web app keeps the refresh token in an httpOnly cookie that page scripts can't read.
    # "Secure" (HTTPS only) is on in production; empty = decide from APP_ENV.
    refresh_cookie_secure: bool | None = None

    # ---------- uploads (step 3.6) ----------
    # Where PDFs are stored. Outside app/ and never served directly — files go out only through
    # GET /documents/{id}/file, after the ownership check. Relative paths are inside backend/.
    upload_dir: str = "storage/uploads"
    max_upload_mb: int = 20

    # ---------- document processing (Phase 4) ----------
    max_pdf_pages: int = Field(default=300, ge=1)  # checked at upload and again by the worker
    ocr_lang: str = "eng"  # Tesseract language(s), e.g. "eng+hin" once tesseract-lang is installed (decision D5)
    ocr_dpi: int = Field(default=300, ge=72, le=600)  # 300 DPI is Tesseract's sweet spot
    ocr_min_chars: int = Field(default=50, ge=0)  # pages with fewer letters/digits than this are OCR'd
    ocr_retry_confidence: float = Field(default=85, ge=0, le=100)  # below this average confidence, a page is read again
    ocr_max_skew_degrees: float = Field(default=5, ge=0, le=15)  # tilted scans are straightened up to this (0 = off)
    ocr_max_pixels: int = Field(default=40_000_000, ge=1_000_000)  # an A4 page at 300 DPI is ~8.7 million
    ocr_page_timeout_seconds: int = Field(default=60, ge=1)  # Tesseract is stopped after this per page
    extract_timeout_seconds: int = Field(default=600, ge=1)  # whole-document deadline, checked between pages
    chunk_size: int = Field(default=900, ge=200, le=4000)  # characters per chunk (~150–200 words)
    chunk_overlap: int = Field(default=150, ge=0)  # characters repeated from the previous chunk

    # ---------- RAG (Phase 5) ----------
    # Chosen by step 5.3's evaluation (decision D6): ranks best and has the widest safe threshold range.
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_device: str = "cpu"  # "cpu" gives the same numbers on every run; "mps" (Apple GPU) is faster but not exactly repeatable
    retrieval_top_k: int = Field(default=8, ge=1, le=50)  # nearest chunks fetched from ChromaDB
    retrieval_final_k: int = Field(default=5, ge=1, le=20)  # at most this many go to the LLM
    relevance_threshold: float | None = Field(default=None, ge=0, le=1)  # None = the per-model value from step 5.3's evaluation
    min_coverage: float = Field(default=0.25, ge=0, le=1)  # share of the question's key words the passages must contain (5.3)
    # Contract analysis (Phase 6). AI-suggested risks are off by default: in step 6.4 they mostly repeated the checklist
    # and rated standard terms (an employee's work belonging to the employer) as high risk.
    analysis_ai_risks: bool = False
    analysis_llm: bool = True  # summaries and clause explanations by the LLM (else a template summary, no explanations)

    # ChromaDB runs as its own small server (decision D7): the API, the worker and the scripts all write
    # and read the index, and the embedded mode is not safe across processes (step 5.5 found
    # "Error finding id"). Start it with:  .venv/bin/chroma run --path storage/chroma --port 8001
    chroma_mode: Literal["server", "embedded"] = "server"  # embedded = one process only (tests, evaluation)
    chroma_host: str = "localhost"
    chroma_port: int = 8001
    chroma_dir: str = "storage/chroma"  # the vector index (rebuildable from MySQL); used by the server and by embedded mode

    # LLM (decision D1): local Ollama by default; Gemini optional with your own key.
    llm_provider: Literal["ollama", "gemini", "fake"] = "ollama"
    llm_model: str = "llama3"  # an Ollama model you have pulled (`ollama list`). Step 5.6: llama3 59/60, llama3.2 54/60 but 2× faster
    ollama_base_url: str = "http://localhost:11434"
    gemini_model: str = "gemini-2.5-flash"  # check Google's current model names: they change often
    gemini_api_key: SecretStr | None = None  # only in .env, never committed
    llm_temperature: float = Field(default=0.1, ge=0, le=1)  # low: stick to the sources, little creativity
    llm_max_tokens: int = Field(default=600, ge=50, le=4000)  # the longest answer
    llm_context_tokens: int = Field(default=4096, ge=1024)  # Ollama's window: rules + 5 sources + history + question
    llm_timeout_seconds: float = Field(default=90, ge=5)

    # ---------- worker process (step 4.5) ----------
    worker_poll_seconds: float = Field(default=2.0, gt=0)  # how often an idle worker looks for new jobs
    job_heartbeat_seconds: int = Field(default=10, ge=1)  # a busy worker says "still alive" this often
    job_stale_seconds: int = Field(default=120, ge=10)  # no heartbeat for this long → the worker is gone
    job_max_attempts: int = Field(default=3, ge=1)  # after this many tries a job fails for good
    job_retry_backoff_seconds: int = Field(default=30, ge=0)  # a retry waits attempts × this

    @model_validator(mode="after")
    def _check_combinations(self) -> "Settings":
        if self.chunk_overlap >= self.chunk_size // 2:
            raise ValueError("CHUNK_OVERLAP must be less than half of CHUNK_SIZE")
        if self.job_heartbeat_seconds * 3 > self.job_stale_seconds:
            raise ValueError("JOB_STALE_SECONDS must be at least 3 × JOB_HEARTBEAT_SECONDS")
        return self

    # Password for the demo account created by scripts/seed.py (development only).
    # If empty, the seed generates one and saves it to backend/.env.
    seed_demo_password: SecretStr | None = None

    def database_url(self, *, test: bool = False, migrations: bool = False) -> URL:
        """URL.create() escapes special characters in the password safely (no string formatting)."""
        return URL.create(
            drivername="mysql+pymysql",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_migrations_name if migrations else self.db_test_name if test else self.db_name,
            query={"charset": "utf8mb4"},  # full Unicode: ₹, Hindi/Tamil text, emojis
        )


class SettingsError(RuntimeError):
    """Raised with a human-friendly explanation when settings are missing or invalid."""


@lru_cache  # read .env once; every caller shares the same Settings object
def get_settings() -> Settings:
    try:
        return Settings()  # type: ignore[call-arg]  (values come from the environment)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(str(p) for p in e['loc']).upper()}: {e['msg']}" for e in exc.errors())
        hint = (
            f"Create {ENV_FILE} (copy backend/.env.example) and fill in the values."
            if not ENV_FILE.exists()
            else f"Check the values in {ENV_FILE}."
        )
        raise SettingsError(f"Invalid backend settings — {problems}. {hint}") from None
