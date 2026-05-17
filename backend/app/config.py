# =============================================================================
#  config.py — Central settings for the entire Learnova backend.
#
#  How it works:
#  - Uses Pydantic BaseSettings to read values from environment variables
#    OR from a .env file in the backend directory.
#  - get_settings() is cached with @lru_cache so the file is only read once.
#  - All threshold values used by the AI pipeline are defined here in one place.
#
#  To change a setting without editing code, add/edit the variable in backend/.env
#  Example .env:
#    OPENAI_API_KEY=sk-...
#    EMBEDDING_MODEL=intfloat/multilingual-e5-base
# =============================================================================

from pydantic_settings import BaseSettings
from functools import lru_cache
from pathlib import Path


BACKEND_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    # ── Basic app metadata ───────────────────────────────────────────────────
    APP_NAME: str = "AI Learning Platform"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True

    # ── Authentication / JWT ─────────────────────────────────────────────────
    # SECRET_KEY signs all JWT tokens — must be changed in production
    SECRET_KEY: str = "change-me-in-production-use-openssl-rand-hex-32"
    ALGORITHM: str = "HS256"                      # JWT signing algorithm
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24   # Access token valid for 1 day
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7            # Refresh token valid for 7 days

    # ── PostgreSQL database ──────────────────────────────────────────────────
    # All AI embeddings (768-dim float arrays) are stored in PostgreSQL.
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "ai_learning"

    @property
    def DATABASE_URL(self) -> str:
        """Async connection URL (used by SQLAlchemy with asyncpg driver)."""
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def DATABASE_URL_SYNC(self) -> str:
        """Synchronous connection URL (used by Alembic migrations)."""
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # ── Redis (optional, not required for core features) ─────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── Embedding model (Phase 4) ────────────────────────────────────────────
    # multilingual-e5-base: 768-dimensional, supports 100+ languages.
    # L2-normalized vectors → cosine similarity = simple dot product.
    # Used for: chunk embedding, concept embedding, query embedding, grading.
    EMBEDDING_MODEL: str = "intfloat/multilingual-e5-base"
    EMBEDDING_DIM: int = 768                  # Vector dimensions

    # ── Reranker model (Phase 4, optional) ──────────────────────────────────
    # BAAI/bge-reranker-base is a cross-encoder that re-scores search results
    # for better precision. Disabled by default (requires extra download).
    RERANKER_MODEL: str = "BAAI/bge-reranker-base"
    RERANKER_ENABLED: bool = False            # Set to True after downloading model
    SEARCH_TOP_K: int = 10                   # Return top 10 search results
    SEARCH_RERANK_TOP_N: int = 5             # Rerank the top 5 before returning

    # ── Exam grading model (Learnova Grading Model v1 — no generative LLM) ───
    # Short answers: bi-encoder cosine + optional cross-encoder blend → threshold curve.
    GRADING_MODEL_VERSION: str = "v1-hybrid"
    GRADING_BORDERLINE_LOW: float = 0.60       # Below → 0 points
    GRADING_FULL_CREDIT_THRESHOLD: float = 0.82  # At/above → full point
    # Cross-encoder uses RERANKER_MODEL; enable after the model is downloaded locally.
    GRADING_CROSS_ENCODER_ENABLED: bool = False
    GRADING_CROSS_ENCODER_WEIGHT: float = 0.5    # combined = (1-w)*cosine + w*cross_norm

    # ── LLM configuration (Phase 5 — concept extraction & generation) ────────
    # The system supports two LLM backends. OpenAI takes priority if both are set.

    # Option A: OpenAI-compatible API (cloud, faster, better quality)
    OPENAI_API_KEY: str = ""                          # Set in .env to enable OpenAI
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"  # Override for other providers
    OPENAI_MODEL: str = "gpt-4o-mini"                # Model to use for all LLM calls

    # Option B: Ollama (local, offline, free — slower on CPU)
    OLLAMA_BASE_URL: str = "http://localhost:11434"   # Default Ollama server address
    OLLAMA_MODEL: str = "qwen2.5:7b"                 # Model to pull and use locally

    # Option C: Groq API (OpenAI-compatible chat completion endpoint)
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    # ── Cosine similarity thresholds ─────────────────────────────────────────
    # These thresholds are used in 4 different places in the AI pipeline.
    # See Section 06 of the PDF report for a complete map.

    # Concept deduplication threshold (concept_extractor.py):
    # If two extracted concept names have cosine similarity >= this value,
    # they are considered the same concept and merged.
    CONCEPT_DEDUP_THRESHOLD: float = 0.92

    # Canonical topic matching threshold (canonical_matching.py):
    # A student concept is linked to a global ML/AI topic only if
    # cosine similarity between their embeddings is >= this value.
    # Lower = more concepts get linked; higher = stricter matching.
    CANONICAL_TOPIC_MATCH_THRESHOLD: float = 0.78

    # ── OCR (Tesseract binary path; optional if on PATH) ─────────────────────
    TESSERACT_CMD: str = ""

    # ── Surya layout (figure detection) — very slow on CPU (mostly single-threaded)
    # Bitmap + PaddleOCR cover embedded images on slide PDFs; enable only if you need vector diagrams.
    SURYA_LAYOUT_ENABLED: bool = False
    SURYA_BATCH_SIZE: int = 1          # pages per Surya call (1 = steady progress in logs)
    SURYA_PAGE_TIMEOUT_SEC: int = 120  # max seconds per batch before bitmap-only for rest
    SURYA_MAX_PAGES: int = 0           # 0 = all pages; set e.g. 10 to cap CPU time on huge PDFs

    # ── CORS (frontend access) ───────────────────────────────────────────────
    # The Next.js frontend runs on port 3000 — this allows it to call the API.
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000"]

    class Config:
        env_file = str(BACKEND_ENV_FILE)  # Always read backend/.env regardless of cwd
        env_file_encoding = "utf-8"
        case_sensitive = True      # Variable names are case-sensitive


@lru_cache()
def get_settings() -> Settings:
    """
    Return the singleton Settings object.
    @lru_cache ensures the .env file is only read once per process startup.
    """
    return Settings()


# Module-level singleton — import this directly in other modules:
#   from app.config import settings
settings = get_settings()
