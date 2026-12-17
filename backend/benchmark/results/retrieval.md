# Retrieval Benchmark: retrieval

Generated 2026-12-17T21:14:01+00:00 from `python -m backend.benchmark.run --retrieval --label retrieval`.
Every variant uses corpus `exact-citation-v1` (18 documents), embeddings `text-embedding-3-small`, the same 38 questions, and a 4,000-token context budget.
No answer model is called.

## Variants

- `rrf`: RRF order, no MMR.
- `rerank-minilm`: reranked by `Xenova/ms-marco-MiniLM-L-12-v2`, no MMR.
- `rerank-bge`: reranked by `BAAI/bge-reranker-base`, no MMR.
- `mmr-0.85`: RRF order, MMR at lambda 0.85.
- `mmr-0.7`: RRF order, MMR at lambda 0.7.
- `mmr-0.5`: RRF order, MMR at lambda 0.5.
- `rerank-minilm+mmr-0.85`: reranked by `Xenova/ms-marco-MiniLM-L-12-v2`, MMR at lambda 0.85.
- `rerank-minilm+mmr-0.7`: reranked by `Xenova/ms-marco-MiniLM-L-12-v2`, MMR at lambda 0.7.
- `rerank-bge+mmr-0.85`: reranked by `BAAI/bge-reranker-base`, MMR at lambda 0.85.

## Summary

| Metric | `rrf` | `rerank-minilm` | `rerank-bge` | `mmr-0.85` | `mmr-0.7` | `mmr-0.5` | `rerank-minilm+mmr-0.85` | `rerank-minilm+mmr-0.7` | `rerank-bge+mmr-0.85` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Chunks indexed | 1,086 | 1,086 | 1,086 | 1,086 | 1,086 | 1,086 | 1,086 | 1,086 | 1,086 |
| Median chunk tokens | 402 | 402 | 402 | 402 | 402 | 402 | 402 | 402 | 402 |
| Exact-provision recall@5 | 78.8% | 78.8% | 78.8% | 78.8% | 78.8% | 69.7% | 78.8% | 81.8% | 78.8% |
| MRR (top 20) | 0.623 | 0.660 | 0.649 | 0.622 | 0.621 | 0.603 | 0.660 | 0.655 | 0.649 |
| Exact provisions in context | 75.8% | 78.8% | 78.8% | 75.8% | 69.7% | 57.6% | 78.8% | 78.8% | 78.8% |
| Required exceptions in context | 83.3% | 83.3% | 83.3% | 83.3% | 83.3% | 66.7% | 83.3% | 83.3% | 83.3% |
| Wrong-jurisdiction hits in top 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Wrong-version hits in top 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Context tokens sent (mean) | 3,283 | 3,223 | 3,306 | 3,272 | 3,315 | 3,332 | 3,231 | 3,221 | 3,292 |
| Context tokens sent (max) | 3,991 | 3,993 | 3,995 | 3,990 | 3,990 | 3,970 | 3,993 | 3,993 | 3,995 |
| Context tokens repeating text already sent | 2.9% | 3.2% | 3.2% | 2.5% | 2.0% | 1.4% | 2.9% | 2.5% | 2.9% |
| LOW_CONFIDENCE rate | 7.9% | 7.9% | 7.9% | 7.9% | 7.9% | 7.9% | 7.9% | 7.9% | 7.9% |
| LOW_CONFIDENCE rate (answerable / unanswerable) | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% |
| Labeled provisions intact in one retrievable unit | 36/36 | 36/36 | 36/36 | 36/36 | 36/36 | 36/36 | 36/36 | 36/36 | 36/36 |
| Median retrieval time | 265 ms | 1,904 ms | 4,646 ms | 304 ms | 263 ms | 282 ms | 1,893 ms | 1,943 ms | 4,462 ms |

## By Source Type: Recall@5 / MRR / Exceptions / Mean Context Tokens

| Metric | `rrf` | `rerank-minilm` | `rerank-bge` | `mmr-0.85` | `mmr-0.7` | `mmr-0.5` | `rerank-minilm+mmr-0.85` | `rerank-minilm+mmr-0.7` | `rerank-bge+mmr-0.85` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| case_law (2) | 0.0% / 0.045 / - / 3,691 | 0.0% / 0.042 / - / 3,792 | 0.0% / 0.031 / - / 3,916 | 0.0% / 0.045 / - / 3,789 | 0.0% / 0.045 / - / 3,789 | 0.0% / 0.050 / - / 3,472 | 0.0% / 0.042 / - / 3,464 | 0.0% / 0.042 / - / 3,464 | 0.0% / 0.029 / - / 3,862 |
| statute (29) | 82.8% / 0.660 / 83.3% / 3,288 | 82.8% / 0.702 / 83.3% / 3,256 | 82.8% / 0.695 / 83.3% / 3,339 | 82.8% / 0.659 / 83.3% / 3,250 | 82.8% / 0.658 / 83.3% / 3,299 | 75.9% / 0.642 / 66.7% / 3,362 | 82.8% / 0.702 / 83.3% / 3,266 | 86.2% / 0.696 / 83.3% / 3,281 | 82.8% / 0.695 / 83.3% / 3,325 |
| training (2) | 100.0% / 0.667 / - / 3,514 | 100.0% / 0.667 / - / 3,364 | 100.0% / 0.600 / - / 3,976 | 100.0% / 0.667 / - / 3,820 | 100.0% / 0.667 / - / 3,886 | 50.0% / 0.583 / - / 3,712 | 100.0% / 0.667 / - / 3,364 | 100.0% / 0.667 / - / 3,364 | 100.0% / 0.600 / - / 3,976 |

## By Category: Recall@5 / MRR / Exceptions / Mean Context Tokens

| Metric | `rrf` | `rerank-minilm` | `rerank-bge` | `mmr-0.85` | `mmr-0.7` | `mmr-0.5` | `rerank-minilm+mmr-0.85` | `rerank-minilm+mmr-0.7` | `rerank-bge+mmr-0.85` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exact_lookup (7) | 71.4% / 0.727 / - / 3,602 | 71.4% / 0.726 / - / 3,682 | 71.4% / 0.723 / - / 3,722 | 71.4% / 0.727 / - / 3,621 | 71.4% / 0.727 / - / 3,719 | 71.4% / 0.729 / - / 3,567 | 71.4% / 0.726 / - / 3,588 | 71.4% / 0.726 / - / 3,596 | 71.4% / 0.723 / - / 3,707 |
| conceptual (6) | 100.0% / 0.533 / - / 3,541 | 100.0% / 0.653 / - / 3,438 | 100.0% / 0.547 / - / 3,747 | 100.0% / 0.533 / - / 3,580 | 100.0% / 0.506 / - / 3,501 | 66.7% / 0.472 / - / 3,729 | 100.0% / 0.653 / - / 3,295 | 100.0% / 0.653 / - / 3,381 | 100.0% / 0.547 / - / 3,723 |
| cross_state (9) | 88.9% / 0.775 / - / 3,438 | 88.9% / 0.769 / - / 3,415 | 88.9% / 0.852 / - / 3,514 | 88.9% / 0.757 / - / 3,374 | 88.9% / 0.775 / - / 3,617 | 88.9% / 0.764 / - / 3,617 | 88.9% / 0.769 / - / 3,543 | 88.9% / 0.763 / - / 3,497 | 88.9% / 0.852 / - / 3,532 |
| amended (6) | 50.0% / 0.517 / 100.0% / 2,496 | 50.0% / 0.500 / 100.0% / 2,399 | 50.0% / 0.508 / 100.0% / 2,421 | 50.0% / 0.517 / 100.0% / 2,476 | 50.0% / 0.515 / 100.0% / 2,476 | 50.0% / 0.515 / 100.0% / 2,414 | 50.0% / 0.500 / 100.0% / 2,399 | 50.0% / 0.500 / 100.0% / 2,399 | 50.0% / 0.508 / 100.0% / 2,351 |
| exception (5) | 80.0% / 0.440 / 80.0% / 3,476 | 80.0% / 0.573 / 80.0% / 3,442 | 80.0% / 0.473 / 80.0% / 3,585 | 80.0% / 0.467 / 80.0% / 3,484 | 80.0% / 0.462 / 80.0% / 3,316 | 60.0% / 0.398 / 60.0% / 3,500 | 80.0% / 0.573 / 80.0% / 3,442 | 100.0% / 0.547 / 80.0% / 3,496 | 80.0% / 0.473 / 80.0% / 3,585 |
| unanswerable (5) | - / - / - / 3,003 | - / - / - / 2,747 | - / - / - / 2,600 | - / - / - / 2,976 | - / - / - / 2,985 | - / - / - / 2,945 | - / - / - / 2,880 | - / - / - / 2,722 | - / - / - / 2,600 |

## Questions Where Variants Differ

Recall@k / exception coverage / first rank of an exact provision, marked (low) under LOW_CONFIDENCE.

| Question | Source type | `rrf` | `rerank-minilm` | `rerank-bge` | `mmr-0.85` | `mmr-0.7` | `mmr-0.5` | `rerank-minilm+mmr-0.85` | `rerank-minilm+mmr-0.7` | `rerank-bge+mmr-0.85` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `wi-case-gasper-holding` | case_law | 0.0% / - / 11 | 0.0% / - / 12 | 0.0% / - / 16 | 0.0% / - / 11 | 0.0% / - / 11 | 0.0% / - / 10 | 0.0% / - / 12 | 0.0% / - / 12 | 0.0% / - / 17 |
| `wi-parties-conceptual` | statute | 100.0% / - / 3 | 100.0% / - / 4 | 100.0% / - / 4 | 100.0% / - / 3 | 100.0% / - / 4 | 100.0% / - / 4 | 100.0% / - / 4 | 100.0% / - / 4 | 100.0% / - / 4 |
| `wi-underage-owi-conceptual` | statute | 100.0% / - / 5 | 100.0% / - / 3 | 100.0% / - / 3 | 100.0% / - / 5 | 100.0% / - / 5 | 0.0% / - / 6 | 100.0% / - / 3 | 100.0% / - / 3 | 100.0% / - / 3 |
| `wi-cdl-owi-conceptual` | statute | 100.0% / - / 3 | 100.0% / - / 1 | 100.0% / - / 2 | 100.0% / - / 3 | 100.0% / - / 4 | 100.0% / - / 4 | 100.0% / - / 1 | 100.0% / - / 1 | 100.0% / - / 2 |
| `wi-lesb-annual-training` | training | 100.0% / - / 3 | 100.0% / - / 3 | 100.0% / - / 5 | 100.0% / - / 3 | 100.0% / - / 3 | 0.0% / - / 6 | 100.0% / - / 3 | 100.0% / - / 3 | 100.0% / - / 5 |
| `mn-theft-acts` | statute | 100.0% / - / 2 | 100.0% / - / 4 | 100.0% / - / 1 | 100.0% / - / 3 | 100.0% / - / 3 | 100.0% / - / 4 | 100.0% / - / 4 | 100.0% / - / 5 | 100.0% / - / 1 |
| `ia-murder-first-degree` | statute | 100.0% / - / 3 | 100.0% / - / 2 | 100.0% / - / 2 | 100.0% / - / 3 | 100.0% / - / 2 | 100.0% / - / 2 | 100.0% / - / 2 | 100.0% / - / 2 | 100.0% / - / 2 |
| `ia-theft-defined` | statute | 0.0% / - / 7 | 0.0% / - / 6 | 0.0% / - / 6 | 0.0% / - / 7 | 0.0% / - / 7 | 0.0% / - / 8 | 0.0% / - / 6 | 0.0% / - / 6 | 0.0% / - / 6 |
| `wi-battery-renumbered` | statute | 0.0% / - / 10 | 0.0% / - / - | 0.0% / - / 20 | 0.0% / - / 10 | 0.0% / - / 11 | 0.0% / - / 11 | 0.0% / - / - | 0.0% / - / - | 0.0% / - / 20 |
| `wi-owi-thc-prescription` | statute | 0.0% / 0.0% / 6 | 0.0% / 0.0% / 6 | 0.0% / 0.0% / 6 | 0.0% / 0.0% / 6 | 0.0% / 0.0% / 7 | 0.0% / 0.0% / 8 | 0.0% / 0.0% / 6 | 100.0% / 0.0% / 5 | 0.0% / 0.0% / 6 |
| `wi-homicide-mitigation` | statute | 100.0% / 100.0% / 3 | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 3 | 100.0% / 100.0% / 3 | 0.0% / 0.0% / 6 | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 3 | 100.0% / 100.0% / 2 |
| `wi-domestic-abuse-arrest` | statute | 100.0% / 100.0% / 5 | 100.0% / 100.0% / 5 | 100.0% / 100.0% / 5 | 100.0% / 100.0% / 3 | 100.0% / 100.0% / 3 | 100.0% / 100.0% / 5 | 100.0% / 100.0% / 5 | 100.0% / 100.0% / 5 | 100.0% / 100.0% / 5 |
| `wi-self-defense-provocation` | statute | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 1 | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 1 | 100.0% / 100.0% / 1 | 100.0% / 100.0% / 2 |

Per-variant reports with the top 5 for every miss: [`rrf`](retrieval-rrf.md), [`rerank-minilm`](retrieval-rerank-minilm.md), [`rerank-bge`](retrieval-rerank-bge.md), [`mmr-0.85`](retrieval-mmr-0.85.md), [`mmr-0.7`](retrieval-mmr-0.7.md), [`mmr-0.5`](retrieval-mmr-0.5.md), [`rerank-minilm+mmr-0.85`](retrieval-rerank-minilm+mmr-0.85.md), [`rerank-minilm+mmr-0.7`](retrieval-rerank-minilm+mmr-0.7.md), [`rerank-bge+mmr-0.85`](retrieval-rerank-bge+mmr-0.85.md).
