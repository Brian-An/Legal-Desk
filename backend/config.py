from typing import List, Literal

from pydantic import Field
from pydantic_settings import BaseSettings

ReasoningEffort = Literal["none", "low", "medium", "high", "xhigh", "max"]
# "window": token-bounded chunks with overlap, split at structural boundaries
# where possible. "structural": one chunk per rule part (statute subsection,
# opinion paragraph, policy step), packed within its section without overlap.
ChunkStrategy = Literal["window", "structural"]

MINILM_RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-12-v2"
# Held-out calibration in backend/benchmark/results/abstention.md.
_MINILM_ABSTENTION_THRESHOLD = 0.10


class Settings(BaseSettings):

    # API Settings
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    CORS_ORIGINS: List[str] = ["http://localhost:3000"]

    # API Keys
    OPENAI_API_KEY: str = ""

    # LLM Settings
    LLM_MODEL: str = "gpt-6-luna"
    LLM_REASONING_EFFORT: ReasoningEffort = "low"
    LLM_MAX_COMPLETION_TOKENS: int = Field(default=1536, gt=0)
    LLM_TEMPERATURE: float = 0.3
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    # The low-cost model that grades answers in evaluations, never in the app.
    JUDGE_MODEL: str = "gpt-5.6-luna"
    JUDGE_REASONING_EFFORT: ReasoningEffort = "none"

    # Data Source
    RAW_DATA_DIR: str = "./data"

    # Index: sync state, archived source files, and published releases.
    INDEX_DIR: str = "./index"
    CHROMA_COLLECTION_NAME: str = "wisconsin_legal_corpus"
    # The active release and the most recent others stay on disk for rollback.
    INDEX_RELEASES_TO_KEEP: int = Field(default=3, ge=2)

    # Ingestion
    EMBEDDING_BATCH_SIZE: int = 100
    CHUNK_TARGET_TOKENS: int = 1000
    CHUNK_OVERLAP_FRACTION: float = 0.15
    # Per document type ("statute", "case_law", "training"); unlisted types
    # use "window". Window chunks lead for statutes on recall and exception
    # coverage in backend/benchmark/results/chunking.md, so none is listed.
    CHUNK_STRATEGIES: dict[str, ChunkStrategy] = {}
    # Structural chunks pack consecutive rule parts up to this size.
    CHUNK_PART_TARGET_TOKENS: int = Field(default=300, gt=0)

    # Retrieval
    # Send a structural hit with its section: the whole section when it fits
    # in PARENT_CONTEXT_MAX_TOKENS, otherwise its lead-in and definitions.
    PARENT_CONTEXT: bool = True
    PARENT_CONTEXT_MAX_TOKENS: int = Field(default=1000, gt=0)
    # A local cross-encoder whose ranking of the hybrid search candidates
    # joins the RRF fusion, by its fastembed TextCrossEncoder name; "" for none.
    # Off by default: see TESTS.MD, "Reranking and MMR".
    RERANK_MODEL: str = ""
    # Candidates each search fetches for the reranker to rescore.
    RERANK_CANDIDATES: int = Field(default=50, gt=0)
    # Override the calibrated cutoff, or provide one for a different model.
    RERANK_ABSTENTION_THRESHOLD: float | None = Field(default=None, ge=0.0, le=1.0)
    # Maximal marginal relevance: the weight of relevance against similarity
    # to chunks ranked above. 1.0 ranks by relevance alone.
    MMR_LAMBDA: float = Field(default=1.0, ge=0.0, le=1.0)

    # OCR for approved local PDF pages with no usable text layer
    # (backend.ingestion.local_sources): the Tesseract command and the page
    # image resolution in pixels per inch.
    OCR_COMMAND: str = "tesseract"
    OCR_RESOLUTION: int = Field(default=300, gt=0)

    # Access: bearer tokens that authenticate a caller as a member of an
    # agency, as {sha256 of the token: agency}. Only hashes are configured,
    # so the settings never hold a usable token. A caller without a token
    # sees public documents only.
    ACCESS_TOKENS: dict[str, str] = {}

    # Sync downloads
    SYNC_USER_AGENT: str = "LegalDeskSync/1.0"
    # Minimum seconds between requests to the same host.
    SYNC_REQUEST_INTERVAL_SECONDS: float = Field(default=1.0, ge=0)
    SYNC_MAX_ATTEMPTS: int = Field(default=4, ge=1)
    # First retry delay; each later retry doubles it.
    SYNC_RETRY_BACKOFF_SECONDS: float = Field(default=2.0, ge=0)
    # A Retry-After longer than this fails the request instead of waiting.
    SYNC_MAX_RETRY_AFTER_SECONDS: float = Field(default=300.0, ge=0)
    SYNC_TIMEOUT_SECONDS: float = Field(default=60.0, gt=0)

    @property
    def rerank_abstention_threshold(self) -> float | None:
        if not self.RERANK_MODEL:
            return None
        if self.RERANK_ABSTENTION_THRESHOLD is not None:
            return self.RERANK_ABSTENTION_THRESHOLD
        if self.RERANK_MODEL.casefold() == MINILM_RERANK_MODEL.casefold():
            return _MINILM_ABSTENTION_THRESHOLD
        return None

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
