"""Embedding generation with reuse across syncs.

Embeddings are cached by the SHA-256 of the normalized text and the
embedding model, so unchanged chunks are never embedded twice and a sync
that fails partway keeps every batch it finished.
"""

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from backend.config import settings
from backend.generation.llm import get_openai_client
from backend.ingestion.state import SyncState

logger = logging.getLogger(__name__)

EmbedFunction = Callable[[list[str]], list[list[float]]]


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """Embed texts with the configured OpenAI model."""
    response = get_openai_client().embeddings.create(model=settings.EMBEDDING_MODEL, input=texts)
    return [item.embedding for item in response.data]


@dataclass
class EmbeddingStats:
    created: int = 0
    reused: int = 0


class CachedEmbedder:
    def __init__(
        self,
        state: SyncState,
        embed: EmbedFunction = generate_embeddings,
        model: str | None = None,
        batch_size: int | None = None,
    ):
        self.state = state
        self.embed = embed
        self.model = model or settings.EMBEDDING_MODEL
        self.batch_size = batch_size or settings.EMBEDDING_BATCH_SIZE
        self.stats = EmbeddingStats()

    def embed_texts(self, texts: Mapping[str, str]) -> dict[str, list[float]]:
        """Embeddings for ``{text_sha256: text}``, embedding only uncached texts."""
        vectors = self.state.cached_embeddings(self.model, texts)
        missing = [text_sha256 for text_sha256 in texts if text_sha256 not in vectors]
        self.stats.reused += len(texts) - len(missing)
        if missing:
            logger.info(f"Embedding {len(missing)} new chunks ({len(vectors)} reused)")
        for start in range(0, len(missing), self.batch_size):
            batch = missing[start:start + self.batch_size]
            embedded = self.embed([texts[text_sha256] for text_sha256 in batch])
            if len(embedded) != len(batch):
                raise ValueError(f"embedding call returned {len(embedded)} vectors for {len(batch)} texts")
            new = dict(zip(batch, embedded, strict=True))
            self.state.record_embeddings(self.model, new)
            vectors.update(new)
            self.stats.created += len(batch)
        return vectors
