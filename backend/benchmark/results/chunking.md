# Chunking Benchmark: chunking

Generated 2026-12-08T01:01:18+00:00 from `python -m backend.benchmark.run --chunking --label chunking`.
Every variant uses corpus `exact-citation-v1` (18 documents), embeddings `text-embedding-3-small`, the same 38 questions, and a 4,000-token context budget.
No answer model is called.

## Variants

- `window`: about 1,000-token chunks with 15% overlap, split at section boundaries.
- `structural`: rule-part chunks (subsections, opinion paragraphs, policy steps) packed to 300 tokens, no overlap.
- `structural-parent`: the structural chunks, each sent with its section, or its lead-in and definitions when over 1,000 tokens.

## Summary

| Metric | `window` | `structural` | `structural-parent` |
| --- | --- | --- | --- |
| Chunks indexed | 1,086 | 2,773 | 2,773 |
| Median chunk tokens | 402 | 171 | 171 |
| Exact-provision recall@5 | 69.7% | 57.6% | 57.6% |
| MRR (top 20) | 0.521 | 0.467 | 0.507 |
| Required exceptions in context | 83.3% | 66.7% | 66.7% |
| Wrong-jurisdiction hits in top 5 | 0 | 0 | 0 |
| Wrong-version hits in top 5 | 0 | 0 | 0 |
| Context tokens sent (mean) | 3,284 | 3,479 | 3,557 |
| Context tokens sent (max) | 3,991 | 3,995 | 3,999 |
| Context tokens repeating text already sent | 2.9% | 0.0% | 0.0% |
| LOW_CONFIDENCE rate | 10.5% | 7.9% | 7.9% |
| Labeled provisions intact in one retrievable unit | 36/36 | 36/36 | 36/36 |

## By Source Type: Recall@5 / Exceptions / Mean Context Tokens

| Metric | `window` | `structural` | `structural-parent` |
| --- | --- | --- | --- |
| case_law (2) | 0.0% / - / 3,691 | 0.0% / - / 3,608 | 0.0% / - / 3,882 |
| statute (29) | 72.4% / 83.3% / 3,288 | 58.6% / 66.7% / 3,524 | 58.6% / 66.7% / 3,592 |
| training (2) | 100.0% / - / 3,514 | 100.0% / - / 3,874 | 100.0% / - / 3,805 |

## By Category: Recall@5 / Exceptions / Mean Context Tokens

| Metric | `window` | `structural` | `structural-parent` |
| --- | --- | --- | --- |
| exact_lookup (7) | 42.9% / - / 3,603 | 28.6% / - / 3,790 | 28.6% / - / 3,854 |
| conceptual (6) | 100.0% / - / 3,541 | 83.3% / - / 3,896 | 83.3% / - / 3,900 |
| cross_state (9) | 88.9% / - / 3,460 | 77.8% / - / 3,683 | 77.8% / - / 3,813 |
| amended (6) | 33.3% / 100.0% / 2,465 | 33.3% / 100.0% / 2,448 | 33.3% / 100.0% / 2,601 |
| exception (5) | 80.0% / 80.0% / 3,476 | 60.0% / 60.0% / 3,884 | 60.0% / 60.0% / 3,846 |
| unanswerable (5) | - / - / 3,003 | - / - / 3,011 | - / - / 3,125 |

## Questions Where Variants Differ

Recall@k / exception coverage / first rank of an exact provision.

| Question | Source type | `window` | `structural` | `structural-parent` |
| --- | --- | --- | --- | --- |
| `wi-homicide-940.01-1a` | statute | 100.0% / - / 1 | 0.0% / - / 6 | 0.0% / - / 6 |
| `wi-cdl-owi-conceptual` | statute | 100.0% / - / 3 | 0.0% / - / 6 | 0.0% / - / 6 |
| `mn-theft-acts` | statute | 100.0% / - / 2 | 0.0% / - / - | 0.0% / - / - |
| `ia-murder-first-degree` | statute | 100.0% / - / 3 | 0.0% / - / 10 | 0.0% / - / 10 |
| `ia-theft-defined` | statute | 0.0% / - / 7 | 100.0% / - / 2 | 100.0% / - / 2 |
| `wi-homicide-mitigation` | statute | 100.0% / 100.0% / 3 | 0.0% / 0.0% / 18 | 0.0% / 0.0% / 18 |

Per-variant reports with the top 5 for every miss: [`window`](chunking-window.md), [`structural`](chunking-structural.md), [`structural-parent`](chunking-structural-parent.md).
