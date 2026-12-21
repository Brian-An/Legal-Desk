"""Cross-encoder reranking of hybrid search candidates.

A cross-encoder reads the query and each chunk together and scores how well
the chunk answers it. Its ranking joins the
semantic and BM25 rankings as a third Reciprocal Rank Fusion list rather
than replacing them: general-purpose rerankers miss statute numbers and
legal phrasing that BM25 matches, and replacing the fused order lowers
recall (see TESTS.MD, "Reranking and MMR").

Cross-encoders read at most 512 word pieces of query and chunk together,
and over 40% of window chunks are longer, often with the subsection that
answers the query past the cutoff. Each chunk is therefore scored in windows
that fit, under its context header, and keeps its best window's score.

The model runs locally through ONNX Runtime and is downloaded on first use.
"""

import logging
import math
from functools import lru_cache
from typing import TYPE_CHECKING

from backend.ingestion.chunking import count_tokens
from backend.retrieval.hybrid_search import RRF_K

if TYPE_CHECKING:
    from fastembed.rerank.cross_encoder import TextCrossEncoder

logger = logging.getLogger(__name__)

# Body tokens per scored window, leaving room for the query and header
# within a 512-word-piece model.
WINDOW_TOKENS = 384


@lru_cache(maxsize=2)
def _encoder(model_name: str) -> "TextCrossEncoder":
    # Imported here so the app starts without loading ONNX Runtime when
    # reranking is off.
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    logger.info(f"Loading cross-encoder {model_name}")
    return TextCrossEncoder(model_name=model_name)


def _probability(logit: float) -> float:
    return 1.0 / (1.0 + math.exp(-logit))


def top_rerank_probability(ranked: list[dict]) -> float | None:
    """Highest relevance probability among the retained results across scopes."""
    return max((hit["rerank_score"] for hit in ranked if "rerank_score" in hit), default=None)


def windows(chunk: dict, max_tokens: int) -> list[str]:
    """``chunk``'s text as consecutive runs of whole lines of at most ``max_tokens``.

    Lines follow the rule parts (subsections, paragraphs, steps), so a
    window rarely splits one. Each window repeats the context header, and a
    line longer than ``max_tokens`` gets a window of its own.
    """
    document = chunk["document"]
    header = chunk.get("metadata", {}).get("context_header", "")
    if header and document.startswith(f"{header}\n\n"):
        document = document[len(header) + 2:]
    runs: list[list[str]] = [[]]
    size = 0
    for line in document.splitlines():
        tokens = count_tokens(line)
        if runs[-1] and size + tokens > max_tokens:
            runs.append([])
            size = 0
        runs[-1].append(line)
        size += tokens
    texts = ["\n".join(run) for run in runs if any(line.strip() for line in run)] or [document]
    return [f"{header}\n\n{text}" if header else text for text in texts]


def rerank(query: str, candidates: list[dict], model_name: str) -> list[dict]:
    """``candidates`` with the cross-encoder's ranking fused into their RRF scores, best first.

    Each dict gains ``rerank_score``, the model's relevance logit for the
    chunk's best window, mapped to a probability so it compares across
    queries and scopes, and its ``rrf_score`` gains the reciprocal of its
    rank by that score.
    """
    if not candidates:
        return []
    spans = [windows(c, WINDOW_TOKENS) for c in candidates]
    logits = list(_encoder(model_name).rerank(query, [w for span in spans for w in span]))
    best: list[float] = []
    for span in spans:
        best.append(max(logits[:len(span)]))
        logits = logits[len(span):]
    scored = [{**c, "rerank_score": _probability(float(logit))} for c, logit in zip(candidates, best)]
    scored.sort(key=lambda c: c["rerank_score"], reverse=True)
    fused = [
        {**c, "rrf_score": c.get("rrf_score", 0.0) + 1.0 / (RRF_K + rank)}
        for rank, c in enumerate(scored, start=1)
    ]
    fused.sort(key=lambda c: c["rrf_score"], reverse=True)
    logger.info(f"Reranked {len(candidates)} candidates in {sum(map(len, spans))} windows with {model_name}")
    return fused
