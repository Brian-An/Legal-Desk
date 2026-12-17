"""Maximal marginal relevance ordering of ranked chunks.

Overlapping window chunks of one section, or a section and the opinion
that quotes it, can fill the context budget with the same text. MMR picks
each next chunk by its relevance minus its similarity to the chunks already
picked, so a chunk that adds new text can move ahead of a near-duplicate.
"""

import numpy as np


def mmr_order(ranked: list[dict], embeddings: dict[str, list[float]], lam: float) -> list[dict]:
    """``ranked`` reordered by maximal marginal relevance.

    Relevance is each chunk's ``boosted_score``, rescaled so the list spans
    0 to 1, and similarity is the cosine between chunk embeddings. Each step
    picks the chunk maximizing ``lam * relevance - (1 - lam) * similarity``
    to the most similar chunk picked so far. A chunk without an embedding is
    treated as unlike every other. The first pick is always the most
    relevant chunk, and ``lam`` of 1 keeps the order unchanged.
    """
    if lam >= 1.0 or len(ranked) < 3:
        return list(ranked)

    scores = np.array([r["boosted_score"] for r in ranked], dtype=float)
    spread = scores.max() - scores.min()
    relevance = (scores - scores.min()) / spread if spread > 0 else np.ones_like(scores)

    dim = len(next(iter(embeddings.values()), []))
    vectors = np.array([embeddings.get(r["id"], np.zeros(dim)) for r in ranked], dtype=float).reshape(len(ranked), dim)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    unit = np.divide(vectors, norms, out=np.zeros_like(vectors), where=norms > 0)
    similarity = unit @ unit.T

    picked = [int(np.argmax(relevance))]
    remaining = [i for i in range(len(ranked)) if i != picked[0]]
    # Highest similarity of each chunk to any picked chunk.
    nearest = similarity[:, picked[0]].copy()
    while remaining:
        gains = [lam * relevance[i] - (1 - lam) * nearest[i] for i in remaining]
        best = remaining.pop(int(np.argmax(gains)))
        picked.append(best)
        nearest = np.maximum(nearest, similarity[:, best])
    return [ranked[i] for i in picked]
