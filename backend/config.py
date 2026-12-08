from typing import List, Literal

from pydantic import Field
from pydantic_settings import BaseSettings

ReasoningEffort = Literal["none", "low", "medium", "high", "xhigh", "max"]
# "window": token-bounded chunks with overlap, split at structural boundaries
# where possible. "structural": one chunk per rule part (statute subsection,
# opinion paragraph, policy step), packed within its section without overlap.
ChunkStrategy = Literal["window", "structural"]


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

    # Data Source
    RAW_DATA_DIR: str = "./data"

    # ChromaDB
    CHROMA_DB_DIR: str = "./chroma_db"
    CHROMA_COLLECTION_NAME: str = "wisconsin_legal_corpus"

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

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
