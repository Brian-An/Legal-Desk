# Exact-Citation Retrieval Benchmark: retrieval-mmr-0.5

Generated 2026-12-17T21:20:35+00:00 from `python -m backend.benchmark.run --retrieval --label retrieval`.
Corpus `exact-citation-v1`: 18 documents, 1086 chunks (median 402 tokens), jurisdictions us-ia, us-mn, us-wi.
Chunking variant `mmr-0.5`: RRF order, MMR at lambda 0.5.
Embeddings `text-embedding-3-small`, index `366a00c2dd6c0823`, context budget 4,000 tokens.
No answer model is called.

## Summary

| Metric | Value |
| --- | --- |
| Exact-provision recall@5 | 69.7% |
| Questions with every provision in top 5 | 69.7% |
| MRR (first exact provision, top 20) | 0.603 |
| Exact provisions in context | 57.6% |
| Wrong-jurisdiction hits in top 5 | 0 (0.0% of slots) |
| Wrong-version hits in top 5 | 0 (0.0% of slots) |
| Required exceptions in context | 66.7% |
| Questions with every exception in context | 66.7% |
| LOW_CONFIDENCE rate (all questions) | 7.9% |
| LOW_CONFIDENCE rate (answerable / unanswerable) | 6.1% / 20.0% |
| Context tokens sent to the model (mean / max) | 3,332 / 3,970 |
| Context tokens repeating text already sent | 1.4% |
| Labeled provisions intact in one retrievable unit | 36/36 |
| Median retrieval time, with the query embedding request | 282 ms |

## By Category

| Category | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE | Context tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exact_lookup | 7 | 71.4% | 71.4% | 0.729 | 0 | 0 | - | 0.0% | 3,567 |
| conceptual | 6 | 66.7% | 66.7% | 0.472 | 0 | 0 | - | 0.0% | 3,729 |
| cross_state | 9 | 88.9% | 88.9% | 0.764 | 0 | 0 | - | 0.0% | 3,617 |
| amended | 6 | 50.0% | 50.0% | 0.515 | 0 | 0 | 100.0% | 33.3% | 2,414 |
| exception | 5 | 60.0% | 60.0% | 0.398 | 0 | 0 | 60.0% | 0.0% | 3,500 |
| unanswerable | 5 | - | - | - | 0 | 0 | - | 20.0% | 2,945 |

## By Source Type

Answerable questions, by the source type of their labeled provisions.

| Source type | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE | Context tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| case_law | 2 | 0.0% | 0.0% | 0.050 | 0 | 0 | - | 0.0% | 3,472 |
| statute | 29 | 75.9% | 75.9% | 0.642 | 0 | 0 | 66.7% | 6.9% | 3,362 |
| training | 2 | 50.0% | 50.0% | 0.583 | 0 | 0 | - | 0.0% | 3,712 |

## Per Question

| Question | Category | Recall@5 | First rank | Wrong jurisdiction | Wrong version | Exceptions | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `wi-owi-346.63-1` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.93 |
| `wi-homicide-940.01-1a` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.85 |
| `wi-theft-943.20-1a` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.93 |
| `wi-stop-968.24` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `wi-parties-939.05` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.86 |
| `wi-case-klos-order` | exact_lookup | 0.0% | - | 0 | 0 | - | 1.00 |
| `wi-case-gasper-holding` | exact_lookup | 0.0% | 10 | 0 | 0 | - | 0.85 |
| `wi-stop-conceptual` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `wi-parties-conceptual` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.84 |
| `wi-underage-owi-conceptual` | conceptual | 0.0% | 6 | 0 | 0 | - | 0.60 |
| `wi-cdl-owi-conceptual` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.60 |
| `wi-lesb-annual-training` | conceptual | 0.0% | 6 | 0 | 0 | - | 0.60 |
| `wi-handbook-outside-employment` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-dwi-169a.20` | cross_state | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `mn-dwi-commercial` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `mn-dwi-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-murder-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `mn-theft-acts` | cross_state | 100.0% | 4 | 0 | 0 | - | 0.70 |
| `ia-owi-321j.2` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `ia-owi-third-offense` | cross_state | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `ia-murder-first-degree` | cross_state | 100.0% | 2 | 0 | 0 | - | 0.80 |
| `ia-theft-defined` | cross_state | 0.0% | 8 | 0 | 0 | - | 0.80 |
| `wi-battery-substantial-current` | amended | 100.0% | 1 | 0 | 0 | 100.0% | 0.70 |
| `wi-battery-simple-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `wi-battery-renumbered` | amended | 0.0% | 11 | 0 | 0 | - | 1.00 |
| `wi-elder-battery-current` | amended | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `wi-elder-battery-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `mn-dwi-subd-1a-repealed` | amended | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `wi-owi-thc-prescription` | exception | 0.0% | 8 | 0 | 0 | 0.0% | 0.95 |
| `wi-homicide-mitigation` | exception | 0.0% | 6 | 0 | 0 | 0.0% | 0.70 |
| `wi-domestic-abuse-arrest` | exception | 100.0% | 5 | 0 | 0 | 100.0% | 1.00 |
| `wi-self-defense-provocation` | exception | 100.0% | 2 | 0 | 0 | 100.0% | 0.90 |
| `ia-owi-prescription` | exception | 100.0% | 1 | 0 | 0 | 100.0% | 1.00 |
| `wi-941.20-absent` | unanswerable | - | - | 0 | 0 | - | 1.00 |
| `wi-961.41-absent` | unanswerable | - | - | 0 | 0 | - | 0.85 |
| `wi-fishing-license-absent` | unanswerable | - | - | 0 | 0 | - | 0.88 |
| `il-aggravated-dui-absent` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |
| `mn-burglary-absent` | unanswerable | - | - | 0 | 0 | - | 1.00 |

## Misses

### `wi-case-klos-order`

> What discipline did the Wisconsin Supreme Court order in case No. 2023AP1664-D?

Missed in top 5: In re Disciplinary Proceedings Against Klos, 2026 WI 1, ¶29.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-case-2023ap1664` | 2023AP001664 | - |
| 2 | `wi-stats-ch968-2023-24` | 968.26 > (7) | - |
| 3 | `wi-case-2023ap1664` | 2023AP001664 | - |
| 4 | `wi-case-2023ap1664` | 2023AP001664 | - |
| 5 | `wi-case-2023ap2319` | 2023AP002319 | - |

### `wi-case-gasper-holding`

> What did the Wisconsin Supreme Court hold in State v. Gasper, No. 2023AP2319-CR?

Missed in top 5: State v. Gasper, 2026 WI 3, ¶6.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-case-2023ap2319` | 2023AP002319 | - |
| 2 | `wi-case-2023ap2319` | JUSTICE CRAWFORD, concurring in part and dissenting in part | - |
| 3 | `wi-case-2023ap2319` | JUSTICE CRAWFORD, concurring in part and dissenting in part > II. REASONABLE EXP | - |
| 4 | `wi-case-2023ap2319` | Opinion of the Court | - |
| 5 | `wi-case-2023ap2319` | Opinion of the Court | - |

### `wi-underage-owi-conceptual`

> What alcohol concentration is allowed for a Wisconsin driver who is under the legal drinking age?

Missed in top 5: Wis. Stat. § 346.63(2m).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (5) > (b) | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER XIII > 346.935 | - |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > Sub. (2) | - |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER XIII > 346.94 > (22) > (b) | - |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > Sub. (1) | - |

### `wi-lesb-annual-training`

> How many hours of training must a certified Wisconsin officer complete each year to keep their certification?

Missed in top 5: LESB Policy & Procedures Manual, 24-Hours of Training Annually.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-lesb-manual-2025` | POLICY & PROCEDURE | - |
| 2 | `wi-lesb-manual-2025` | POLICY & PROCEDURES > c | - |
| 3 | `wi-lesb-manual-2025` | POLICY & PROCEDURE > (3) | - |
| 4 | `wi-lesb-manual-2025` | PROCEDURE | - |
| 5 | `wi-lesb-manual-2025` | POLICY & PROCEDURE | - |

### `ia-theft-defined`

> How does Iowa law define theft?

Missed in top 5: Iowa Code § 714.1(1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-code-321j.2-2026` | 321J.2 > (2) | - |
| 2 | `ia-code-321j.2-2026` | 321J.2 | - |
| 3 | `ia-code-321j.2-2026` | 321J.2 > (2) > (d) | - |
| 4 | `ia-code-714.1-2026` | 714.1 | - |
| 5 | `ia-code-714.1-2026` | 714.1 | - |

### `wi-battery-simple-2023`

> As of June 2023, which Wisconsin statute defined simple battery, and what was the penalty?

Missed in top 5: Wis. Stat. § 940.19(1) (2021-22).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |

### `wi-battery-renumbered`

> Is Wis. Stat. § 940.19 still the battery statute in Wisconsin?

Missed in top 5: Wis. Stat. § 940.60 (history note).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (7) | - |
| 2 | `wi-stats-ch939-2023-24` | SUBCHAPTER VI > 939.71 | - |
| 3 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (7) | - |
| 4 | `wi-lesb-manual-2025` | PROCEDURE | - |
| 5 | `wi-case-2023ap2319` | JUSTICE ZIEGLER, concurring | - |

### `wi-elder-battery-2023`

> As of June 2023, which Wisconsin statute covered physical abuse of an elder person?

Missed in top 5: Wis. Stat. § 940.198 (2021-22).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |

### `wi-owi-thc-prescription`

> Is it always an OWI violation in Wisconsin to drive with a detectable amount of THC in your blood?

Missed in top 5: Wis. Stat. § 346.63(1)(am).
Exceptions missing from context: Wis. Stat. § 346.63(1)(d).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > Sub. (1) | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (2) > (am) | - |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > Sub. (2) | - |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > Sub. (1) | - |
| 5 | `wi-stats-ch940-2023-24` | SUBCHAPTER II > 940.25 | - |

### `wi-homicide-mitigation`

> What is first-degree intentional homicide in Wisconsin, and what can reduce it to second-degree?

Missed in top 5: Wis. Stat. § 940.01(1)(a).
Exceptions missing from context: Wis. Stat. § 940.01(2).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.05 | - |
| 2 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.02 > (2) > (b) | - |
| 3 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 > (3) | - |
| 4 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (7) | - |
| 5 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 > Sub. (1) > (b) | - |
