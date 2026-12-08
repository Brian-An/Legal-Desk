# Exact-Citation Retrieval Benchmark: chunking-window

Generated 2026-12-08T01:01:18+00:00 from `python -m backend.benchmark.run --chunking --label chunking`.
Corpus `exact-citation-v1`: 18 documents, 1086 chunks (median 402 tokens), jurisdictions us-ia, us-mn, us-wi.
Chunking variant `window`: about 1,000-token chunks with 15% overlap, split at section boundaries.
Embeddings `text-embedding-3-small`, index `84108916183d627c`, context budget 4,000 tokens.
No answer model is called.

## Summary

| Metric | Value |
| --- | --- |
| Exact-provision recall@5 | 69.7% |
| Questions with every provision in top 5 | 69.7% |
| MRR (first exact provision, top 20) | 0.521 |
| Wrong-jurisdiction hits in top 5 | 0 (0.0% of slots) |
| Wrong-version hits in top 5 | 0 (0.0% of slots) |
| Required exceptions in context | 83.3% |
| Questions with every exception in context | 83.3% |
| LOW_CONFIDENCE rate (all questions) | 10.5% |
| Context tokens sent to the model (mean / max) | 3,284 / 3,991 |
| Context tokens repeating text already sent | 2.9% |
| Labeled provisions intact in one retrievable unit | 36/36 |

## By Category

| Category | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE | Context tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exact_lookup | 7 | 42.9% | 42.9% | 0.367 | 0 | 0 | - | 14.3% | 3,603 |
| conceptual | 6 | 100.0% | 100.0% | 0.533 | 0 | 0 | - | 0.0% | 3,541 |
| cross_state | 9 | 88.9% | 88.9% | 0.775 | 0 | 0 | - | 0.0% | 3,460 |
| amended | 6 | 33.3% | 33.3% | 0.374 | 0 | 0 | 100.0% | 33.3% | 2,465 |
| exception | 5 | 80.0% | 80.0% | 0.440 | 0 | 0 | 80.0% | 0.0% | 3,476 |
| unanswerable | 5 | - | - | - | 0 | 0 | - | 20.0% | 3,003 |

## By Source Type

Answerable questions, by the source type of their labeled provisions.

| Source type | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE | Context tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| case_law | 2 | 0.0% | 0.0% | 0.045 | 0 | 0 | - | 0.0% | 3,691 |
| statute | 29 | 72.4% | 72.4% | 0.544 | 0 | 0 | 83.3% | 10.3% | 3,288 |
| training | 2 | 100.0% | 100.0% | 0.667 | 0 | 0 | - | 0.0% | 3,514 |

## Per Question

| Question | Category | Recall@5 | First rank | Wrong jurisdiction | Wrong version | Exceptions | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `wi-owi-346.63-1` | exact_lookup | 0.0% | - | 0 | 0 | - | 0.68 |
| `wi-homicide-940.01-1a` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-theft-943.20-1a` | exact_lookup | 0.0% | 7 | 0 | 0 | - | 0.58 (low) |
| `wi-stop-968.24` | exact_lookup | 100.0% | 3 | 0 | 0 | - | 1.00 |
| `wi-parties-939.05` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.86 |
| `wi-case-klos-order` | exact_lookup | 0.0% | - | 0 | 0 | - | 1.00 |
| `wi-case-gasper-holding` | exact_lookup | 0.0% | 11 | 0 | 0 | - | 0.85 |
| `wi-stop-conceptual` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-parties-conceptual` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.84 |
| `wi-underage-owi-conceptual` | conceptual | 100.0% | 5 | 0 | 0 | - | 0.60 |
| `wi-cdl-owi-conceptual` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `wi-lesb-annual-training` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `wi-handbook-outside-employment` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `mn-dwi-169a.20` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-dwi-commercial` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-dwi-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-murder-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `mn-theft-acts` | cross_state | 100.0% | 2 | 0 | 0 | - | 0.60 |
| `ia-owi-321j.2` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `ia-owi-third-offense` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.85 |
| `ia-murder-first-degree` | cross_state | 100.0% | 3 | 0 | 0 | - | 0.70 |
| `ia-theft-defined` | cross_state | 0.0% | 7 | 0 | 0 | - | 0.80 |
| `wi-battery-substantial-current` | amended | 100.0% | 1 | 0 | 0 | 100.0% | 0.70 |
| `wi-battery-simple-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `wi-battery-renumbered` | amended | 0.0% | 10 | 0 | 0 | - | 1.00 |
| `wi-elder-battery-current` | amended | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `wi-elder-battery-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `mn-dwi-subd-1a-repealed` | amended | 0.0% | 7 | 0 | 0 | - | 0.80 |
| `wi-owi-thc-prescription` | exception | 0.0% | 6 | 0 | 0 | 0.0% | 0.85 |
| `wi-homicide-mitigation` | exception | 100.0% | 3 | 0 | 0 | 100.0% | 0.70 |
| `wi-domestic-abuse-arrest` | exception | 100.0% | 5 | 0 | 0 | 100.0% | 0.85 |
| `wi-self-defense-provocation` | exception | 100.0% | 2 | 0 | 0 | 100.0% | 0.79 |
| `ia-owi-prescription` | exception | 100.0% | 1 | 0 | 0 | 100.0% | 0.85 |
| `wi-941.20-absent` | unanswerable | - | - | 0 | 0 | - | 1.00 |
| `wi-961.41-absent` | unanswerable | - | - | 0 | 0 | - | 0.85 |
| `wi-fishing-license-absent` | unanswerable | - | - | 0 | 0 | - | 0.88 |
| `il-aggravated-dui-absent` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |
| `mn-burglary-absent` | unanswerable | - | - | 0 | 0 | - | 1.00 |

## Misses

### `wi-owi-346.63-1`

> What does Wis. Stat. § 346.63(1) prohibit?

Missed in top 5: Wis. Stat. § 346.63(1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (5m) > (b) | - |
| 2 | `wi-case-2023ap2319` | JUSTICE ZIEGLER, concurring | - |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > Sub. (2) | - |
| 4 | `wi-case-2023ap2319` | Opinion of the Court | - |
| 5 | `wi-stats-ch1-2023-24` | statute_1 | - |

### `wi-theft-943.20-1a`

> How does Wis. Stat. § 943.20(1)(a) define theft?

Missed in top 5: Wis. Stat. § 943.20(1)(a).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.20 | - |
| 2 | `wi-case-2023ap2319` | JUSTICE ZIEGLER, concurring | - |
| 3 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.20 > Sub. (1) | - |
| 4 | `wi-case-2023ap2319` | Opinion of the Court | - |
| 5 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.34 | - |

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
| 2 | `wi-case-2023ap2319` | JUSTICE CRAWFORD, concurring in part and dissenting in part > II. REASONABLE EXP | - |
| 3 | `wi-case-2023ap2319` | JUSTICE CRAWFORD, concurring in part and dissenting in part | - |
| 4 | `wi-case-2023ap2319` | JUSTICE DALLET, concurring | - |
| 5 | `wi-case-2023ap2319` | Opinion of the Court | - |

### `ia-theft-defined`

> How does Iowa law define theft?

Missed in top 5: Iowa Code § 714.1(1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-code-321j.2-2026` | 321J.2 > (2) | - |
| 2 | `ia-code-321j.2-2026` | 321J.2 | - |
| 3 | `ia-code-321j.2-2026` | 321J.2 > (2) > (d) | - |
| 4 | `ia-code-714.1-2026` | §714.1 | - |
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
| 4 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 | - |
| 5 | `wi-stats-ch943-2023-24` | SUBCHAPTER II > 943.10 > (3) | - |

### `wi-elder-battery-2023`

> As of June 2023, which Wisconsin statute covered physical abuse of an elder person?

Missed in top 5: Wis. Stat. § 940.198 (2021-22).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |

### `mn-dwi-subd-1a-repealed`

> Is Minnesota Statutes section 169A.20, subdivision 1a, still in effect?

Missed in top 5: Minn. Stat. § 169A.20, subd. 1a (repealed).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-stat-169a.20-2026` | Chapter 169A | - |
| 2 | `mn-stat-169a.24-2026` | Chapter 169A | - |
| 3 | `mn-stat-169a.24-2026` | Chapter 169A > 169A.24 | - |
| 4 | `mn-stat-609.52-2026` | Chapter 609 | - |
| 5 | `mn-stat-609.185-2026` | Chapter 609 | - |

### `wi-owi-thc-prescription`

> Is it always an OWI violation in Wisconsin to drive with a detectable amount of THC in your blood?

Missed in top 5: Wis. Stat. § 346.63(1)(am).
Exceptions missing from context: Wis. Stat. § 346.63(1)(d).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > Sub. (1) | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > Sub. (2) | - |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > Sub. (1) | - |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > Sub. (2) | - |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (2) > (am) | - |
