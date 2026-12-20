# Chunking Benchmark: expanded-chunking

Benchmark run 2026-12-20T16:25:32+00:00. Reproduce with `python -m backend.benchmark.run --chunking --label expanded-chunking`.
Every variant uses corpus `exact-citation-expanded` (38 documents), embeddings `text-embedding-3-small`, the same 156 questions, and a 4,000-token context budget.
No answer model is called.

## Variants

- `window`: about 1,000-token chunks with 15% overlap, split at section boundaries.
- `structural`: rule-part chunks (subsections, opinion paragraphs, policy steps) packed to 300 tokens, no overlap.
- `structural-parent`: the structural chunks, each sent with its section, or its lead-in and definitions when over 1,000 tokens.

## Summary

| Metric | `window` | `structural` | `structural-parent` |
| --- | --- | --- | --- |
| Chunks indexed | 1,336 | 3,271 | 3,271 |
| Median chunk tokens | 441 | 175 | 175 |
| Exact-provision recall@5 | 85.4% | 76.4% | 78.9% |
| MRR (top 20) | 0.705 | 0.630 | 0.685 |
| Exact provisions in context | 85.4% | 88.6% | 90.2% |
| Required exceptions in context | 87.5% | 75.0% | 75.0% |
| Wrong-jurisdiction hits in top 5 | 0 | 0 | 0 |
| Wrong-version hits in top 5 | 0 | 0 | 0 |
| Context tokens sent (mean) | 3,542 | 3,650 | 3,703 |
| Context tokens sent (max) | 3,997 | 3,999 | 4,000 |
| Context tokens repeating text already sent | 3.6% | 0.0% | 0.0% |
| LOW_CONFIDENCE rate | 3.8% | 4.5% | 4.5% |
| LOW_CONFIDENCE rate (answerable / unanswerable) | 1.6% / 12.1% | 2.4% / 12.1% | 2.4% / 12.1% |
| Labeled provisions intact in one retrievable unit | 128/128 | 128/128 | 128/128 |
| Median retrieval time | 270 ms | 279 ms | 284 ms |

## Uncertainty

95% percentile bootstrap intervals use 10,000 draws of answerable source series. Questions sharing a primary source series stay together, including across editions. Each draw uses the same series for every variant.
A paired interval that excludes zero indicates a difference at the nominal 5% level for that comparison. Intervals omit run-to-run variation and use no multiple-comparison correction.

| Variant | Recall@5 95% CI | MRR 95% CI | Recall@5 change vs. window (pp) | MRR change vs. window |
| --- | --- | --- | --- | --- |
| `window` | [76.0%, 93.4%] | [0.616, 0.792] | - | - |
| `structural` | [67.5%, 84.9%] | [0.536, 0.728] | [-14.88, -3.23] | [-0.1335, -0.0114] |
| `structural-parent` | [69.4%, 87.5%] | [0.579, 0.789] | [-11.92, -1.53] | [-0.0783, +0.0398] |

## By Source Type: Recall@5 / MRR / Exceptions / Mean Context Tokens

| Metric | `window` | `structural` | `structural-parent` |
| --- | --- | --- | --- |
| case_law (19) | 68.4% / 0.428 / - / 3,774 | 63.2% / 0.469 / - / 3,835 | 63.2% / 0.477 / - / 3,844 |
| policy (23) | 91.3% / 0.667 / 100.0% / 3,753 | 73.9% / 0.565 / 100.0% / 3,875 | 73.9% / 0.565 / 100.0% / 3,905 |
| rule (20) | 100.0% / 0.902 / - / 3,816 | 90.0% / 0.765 / - / 3,698 | 95.0% / 0.867 / - / 3,827 |
| statute (59) | 83.1% / 0.744 / 85.7% / 3,458 | 76.3% / 0.657 / 71.4% / 3,644 | 79.7% / 0.728 / 71.4% / 3,675 |
| training (2) | 100.0% / 0.667 / - / 3,560 | 100.0% / 0.750 / - / 3,878 | 100.0% / 1.000 / - / 3,805 |

## By Category: Recall@5 / MRR / Exceptions / Mean Context Tokens

| Metric | `window` | `structural` | `structural-parent` |
| --- | --- | --- | --- |
| exact_lookup (18) | 88.9% / 0.788 / - / 3,681 | 88.9% / 0.713 / - / 3,723 | 88.9% / 0.749 / - / 3,832 |
| conceptual (74) | 89.2% / 0.719 / - / 3,730 | 77.0% / 0.649 / - / 3,865 | 79.7% / 0.688 / - / 3,886 |
| cross_state (9) | 77.8% / 0.738 / - / 3,800 | 66.7% / 0.694 / - / 3,844 | 66.7% / 0.694 / - / 3,868 |
| amended (15) | 66.7% / 0.616 / 100.0% / 2,931 | 66.7% / 0.444 / 100.0% / 2,927 | 73.3% / 0.650 / 100.0% / 3,044 |
| exception (7) | 85.7% / 0.493 / 85.7% / 3,587 | 71.4% / 0.536 / 71.4% / 3,881 | 71.4% / 0.560 / 71.4% / 3,831 |
| unanswerable (33) | - / - / - / 3,244 | - / - / - / 3,355 | - / - / - / 3,450 |

## Questions Where Variants Differ

Recall@k / exception coverage / first rank of an exact provision, marked (low) under LOW_CONFIDENCE.

| Question | Source type | `window` | `structural` | `structural-parent` |
| --- | --- | --- | --- | --- |
| `wi-case-gasper-holding` | case_law | 0.0% / - / 10 | 0.0% / - / - | 0.0% / - / 7 |
| `wi-stop-conceptual` | statute | 100.0% / - / 1 | 100.0% / - / 4 | 100.0% / - / 4 |
| `wi-parties-conceptual` | statute | 100.0% / - / 3 | 100.0% / - / 4 | 100.0% / - / 4 |
| `wi-underage-owi-conceptual` | statute | 0.0% / - / 11 | 100.0% / - / 1 | 100.0% / - / 1 |
| `wi-cdl-owi-conceptual` | statute | 100.0% / - / 3 | 100.0% / - / 4 | 100.0% / - / 4 |
| `wi-lesb-annual-training` | training | 100.0% / - / 3 | 100.0% / - / 2 | 100.0% / - / 1 |
| `mn-theft-acts` | statute | 100.0% / - / 2 | 0.0% / - / - | 0.0% / - / - |
| `ia-theft-defined` | statute | 0.0% / - / 15 | 0.0% / - / 6 | 0.0% / - / 6 |
| `wi-battery-substantial-current` | statute | 100.0% / 100.0% / 1 | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 1 |
| `wi-battery-renumbered` | statute | 0.0% / - / 9 | 0.0% / - / - | 0.0% / - / - |
| `wi-owi-thc-prescription` | statute | 0.0% / 0.0% / 6 | 0.0% / 0.0% / - | 0.0% / 0.0% / 6 |
| `wi-homicide-mitigation` | statute | 100.0% / 100.0% / 3 | 0.0% / 0.0% / 19 | 0.0% / 0.0% / 19 |
| `wi-domestic-abuse-arrest` | statute | 100.0% / 100.0% / 5 | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 2 |
| `wi-self-defense-provocation` | statute | 100.0% / 100.0% / 2 | 100.0% / 100.0% / 1 | 100.0% / 100.0% / 1 |
| `wi-provocation-ordinary-person` | statute | 100.0% / - / 1 | 0.0% / - / 9 (low) | 0.0% / - / 9 (low) |
| `wi-involuntary-intoxication` | statute | 100.0% / - / 1 | 0.0% / - / 9 | 0.0% / - / 9 |
| `wi-battery-reckless-elder` | statute | 0.0% / - / 8 | 100.0% / - / 4 | 100.0% / - / 4 |
| `wi-trans-equipment-approval` | rule | 100.0% / - / 5 | 0.0% / - / 6 | 0.0% / - / 6 |
| `wi-trans-permit-scope` | rule | 100.0% / - / 1 | 0.0% / - / 7 | 100.0% / - / 1 |
| `wi-gasper-fourth-amendment-private` | case_law | 0.0% / - / 11 | 0.0% / - / - | 0.0% / - / - |
| `wi-klos-review-of-findings` | case_law | 100.0% / - / 2 | 100.0% / - / 1 | 100.0% / - / 1 |
| `wi-madison-anonymous-complaints` | policy | 100.0% / - / 1 | 100.0% / - / 2 | 100.0% / - / 2 |
| `wi-madison-delayed-complaint` | policy | 100.0% / - / 1 | 0.0% / - / 8 | 0.0% / - / 8 |
| `wi-madison-category-c` | policy | 100.0% / - / 5 | 100.0% / - / 3 | 100.0% / - / 3 |
| `wi-madison-missed-witness` | policy | 100.0% / - / 3 | 100.0% / - / 5 | 100.0% / - / 5 |
| `wi-madison-employee-rep` | policy | 100.0% / - / 2 | 0.0% / - / 16 | 0.0% / - / 16 |
| `wi-madison-written-response` | policy | 100.0% / - / 1 | 100.0% / - / 2 | 100.0% / - / 2 |
| `mn-dwi-hazardous-2015` | statute | 100.0% / - / 2 | 100.0% / - / 4 | 100.0% / - / 1 |
| `mn-dwi-motorboat-repeal` | statute | 100.0% / - / 2 | 0.0% / - / - | 100.0% / - / 2 |
| `mn-bodycam-comment` | statute | 100.0% / - / 2 | 100.0% / - / 1 | 100.0% / - / 1 |
| `mn-slh-disposition` | case_law | 100.0% / - / 1 | 100.0% / - / 4 | 100.0% / - / 4 |
| `mn-minneapolis-complaint-camera` | policy | 100.0% / - / 1 | 100.0% / - / 3 | 100.0% / - / 3 |
| `mn-minneapolis-ridicule` | policy | 100.0% / - / 4 | 0.0% / - / 6 | 0.0% / - / 6 |
| `mn-minneapolis-complaint-recording` | policy | 0.0% / - / 19 | 0.0% / - / 17 | 0.0% / - / 17 |
| `ia-records-remote` | statute | 100.0% / - / 2 | 100.0% / - / 1 | 100.0% / - / 1 |
| `ia-records-fast-request` | statute | 100.0% / - / 1 | 100.0% / - / 3 | 100.0% / - / 1 |
| `ia-records-2021-estimate` | statute | 100.0% / - / 1 | 100.0% / - / 3 | 100.0% / - / 1 |
| `ia-records-cost-challenge` | statute | 100.0% / - / 1 | 100.0% / - / 5 | 100.0% / - / 5 |
| `ia-rule-operator-designee` | rule | 100.0% / - / 1 | 100.0% / - / 3 | 100.0% / - / 1 |
| `ia-rule-device-certification-frequency` | rule | 100.0% / - / 1 | 100.0% / - / 2 | 100.0% / - / 1 |
| `ia-belin-implied-refusal` | case_law | 100.0% / - / 2 | 0.0% / - / 11 | 0.0% / - / 11 |
| `ia-belin-threshold` | case_law | 0.0% / - / 16 | 0.0% / - / 14 | 0.0% / - / 14 |
| `ia-belin-constitutional-dismissal` | case_law | 0.0% / - / 6 | 100.0% / - / 1 | 100.0% / - / 1 |
| `ia-dsm-create-record` | policy | 0.0% / - / 6 | 0.0% / - / 15 | 0.0% / - / 15 |
| `ia-dsm-authorize-estimate` | policy | 100.0% / - / 1 | 100.0% / - / 3 | 100.0% / - / 3 |
| `ia-dsm-electronic-format` | policy | 100.0% / - / 4 | 0.0% / - / 9 | 0.0% / - / 9 |
| `ia-dsm-post-export-check` | policy | 100.0% / - / 2 | 100.0% / - / 1 | 100.0% / - / 1 |
| `il-stop-receipt` | statute | 100.0% / - / 1 | 0.0% / - / 10 | 100.0% / - / 1 |
| `il-rules-license-term` | rule | 100.0% / - / 1 | 100.0% / - / 3 | 100.0% / - / 3 |
| `il-pepitone-tailoring` | case_law | 100.0% / - / 3 | 0.0% / - / 6 | 0.0% / - / 6 |
| `il-pepitone-facial-challenge` | case_law | 0.0% / - / 20 | 0.0% / - / - | 0.0% / - / - |
| `il-legoo-park-exception` | case_law | 100.0% / - / 2 | 100.0% / - / 1 | 100.0% / - / 1 |
| `il-legoo-as-applied` | case_law | 100.0% / - / 2 | 100.0% / - / 1 | 100.0% / - / 1 |
| `il-chicago-bwc-disclosure` | policy | 100.0% / - / 3 | 100.0% / - / 1 | 100.0% / - / 1 |
| `il-chicago-bwc-regular-retention` | policy | 100.0% / - / 2 | 100.0% / - / 1 | 100.0% / - / 1 |
| `wi-madison-complaint-90-days` | policy | 100.0% / 100.0% / 4 | 100.0% / 100.0% / 5 | 100.0% / 100.0% / 5 |

Per-variant reports with the top 5 for every miss: [`window`](expanded-chunking-window.md), [`structural`](expanded-chunking-structural.md), [`structural-parent`](expanded-chunking-structural-parent.md).
