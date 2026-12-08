# Exact-Citation Retrieval Benchmark: chunking-structural-parent

Generated 2026-12-08T01:02:57+00:00 from `python -m backend.benchmark.run --chunking --label chunking`.
Corpus `exact-citation-v1`: 18 documents, 2773 chunks (median 171 tokens), jurisdictions us-ia, us-mn, us-wi.
Chunking variant `structural-parent`: the structural chunks, each sent with its section, or its lead-in and definitions when over 1,000 tokens.
Embeddings `text-embedding-3-small`, index `f6e204e74ad5001b`, context budget 4,000 tokens.
No answer model is called.

## Summary

| Metric | Value |
| --- | --- |
| Exact-provision recall@5 | 57.6% |
| Questions with every provision in top 5 | 57.6% |
| MRR (first exact provision, top 20) | 0.507 |
| Wrong-jurisdiction hits in top 5 | 0 (0.0% of slots) |
| Wrong-version hits in top 5 | 0 (0.0% of slots) |
| Required exceptions in context | 66.7% |
| Questions with every exception in context | 66.7% |
| LOW_CONFIDENCE rate (all questions) | 7.9% |
| Context tokens sent to the model (mean / max) | 3,557 / 3,999 |
| Context tokens repeating text already sent | 0.0% |
| Labeled provisions intact in one retrievable unit | 36/36 |

## By Category

| Category | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE | Context tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exact_lookup | 7 | 28.6% | 28.6% | 0.344 | 0 | 0 | - | 0.0% | 3,854 |
| conceptual | 6 | 83.3% | 83.3% | 0.611 | 0 | 0 | - | 0.0% | 3,900 |
| cross_state | 9 | 77.8% | 77.8% | 0.659 | 0 | 0 | - | 0.0% | 3,813 |
| amended | 6 | 33.3% | 33.3% | 0.333 | 0 | 0 | 100.0% | 33.3% | 2,601 |
| exception | 5 | 60.0% | 60.0% | 0.544 | 0 | 0 | 60.0% | 0.0% | 3,846 |
| unanswerable | 5 | - | - | - | 0 | 0 | - | 20.0% | 3,125 |

## By Source Type

Answerable questions, by the source type of their labeled provisions.

| Source type | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE | Context tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| case_law | 2 | 0.0% | 0.0% | 0.071 | 0 | 0 | - | 0.0% | 3,882 |
| statute | 29 | 58.6% | 58.6% | 0.503 | 0 | 0 | 66.7% | 6.9% | 3,592 |
| training | 2 | 100.0% | 100.0% | 1.000 | 0 | 0 | - | 0.0% | 3,805 |

## Per Question

| Question | Category | Recall@5 | First rank | Wrong jurisdiction | Wrong version | Exceptions | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `wi-owi-346.63-1` | exact_lookup | 0.0% | - | 0 | 0 | - | 0.68 |
| `wi-homicide-940.01-1a` | exact_lookup | 0.0% | 6 | 0 | 0 | - | 0.60 |
| `wi-theft-943.20-1a` | exact_lookup | 0.0% | 10 | 0 | 0 | - | 0.73 |
| `wi-stop-968.24` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `wi-parties-939.05` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.94 |
| `wi-case-klos-order` | exact_lookup | 0.0% | - | 0 | 0 | - | 1.00 |
| `wi-case-gasper-holding` | exact_lookup | 0.0% | 7 | 0 | 0 | - | 0.85 |
| `wi-stop-conceptual` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.60 |
| `wi-parties-conceptual` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.75 |
| `wi-underage-owi-conceptual` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-cdl-owi-conceptual` | conceptual | 0.0% | 6 | 0 | 0 | - | 0.64 |
| `wi-lesb-annual-training` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-handbook-outside-employment` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.66 |
| `mn-dwi-169a.20` | cross_state | 100.0% | 3 | 0 | 0 | - | 0.70 |
| `mn-dwi-commercial` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `mn-dwi-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-murder-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.95 |
| `mn-theft-acts` | cross_state | 0.0% | - | 0 | 0 | - | 0.60 |
| `ia-owi-321j.2` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `ia-owi-third-offense` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.85 |
| `ia-murder-first-degree` | cross_state | 0.0% | 10 | 0 | 0 | - | 0.60 |
| `ia-theft-defined` | cross_state | 100.0% | 2 | 0 | 0 | - | 0.74 |
| `wi-battery-substantial-current` | amended | 100.0% | 1 | 0 | 0 | 100.0% | 0.60 |
| `wi-battery-simple-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `wi-battery-renumbered` | amended | 0.0% | - | 0 | 0 | - | 1.00 |
| `wi-elder-battery-current` | amended | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-elder-battery-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `mn-dwi-subd-1a-repealed` | amended | 0.0% | - | 0 | 0 | - | 0.80 |
| `wi-owi-thc-prescription` | exception | 0.0% | 6 | 0 | 0 | 0.0% | 1.00 |
| `wi-homicide-mitigation` | exception | 0.0% | 18 | 0 | 0 | 0.0% | 0.71 |
| `wi-domestic-abuse-arrest` | exception | 100.0% | 2 | 0 | 0 | 100.0% | 0.85 |
| `wi-self-defense-provocation` | exception | 100.0% | 1 | 0 | 0 | 100.0% | 0.77 |
| `ia-owi-prescription` | exception | 100.0% | 1 | 0 | 0 | 100.0% | 0.85 |
| `wi-941.20-absent` | unanswerable | - | - | 0 | 0 | - | 0.98 |
| `wi-961.41-absent` | unanswerable | - | - | 0 | 0 | - | 0.85 |
| `wi-fishing-license-absent` | unanswerable | - | - | 0 | 0 | - | 0.85 |
| `il-aggravated-dui-absent` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |
| `mn-burglary-absent` | unanswerable | - | - | 0 | 0 | - | 1.00 |

## Misses

### `wi-owi-346.63-1`

> What does Wis. Stat. § 346.63(1) prohibit?

Missed in top 5: Wis. Stat. § 346.63(1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER VI > 346.41 > (3) | - |
| 2 | `wi-case-2023ap2319` | JUSTICE ZIEGLER, concurring | - |
| 3 | `wi-stats-ch1-2023-24` | statute_1 | - |
| 4 | `wi-case-2023ap2319` | Opinion of the Court > ¶10 | - |
| 5 | `wi-stats-ch943-2023-24` | SUBCHAPTER II > 943.13 > (5) | - |

### `wi-homicide-940.01-1a`

> What is first-degree intentional homicide under Wis. Stat. § 940.01(1)(a)?

Missed in top 5: Wis. Stat. § 940.01(1)(a).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.05 > (3) | - |
| 2 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 | - |
| 3 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 > (3) | - |
| 4 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 > Sub. (1) > (b) | - |
| 5 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.02 > (2) > (b) | - |

### `wi-theft-943.20-1a`

> How does Wis. Stat. § 943.20(1)(a) define theft?

Missed in top 5: Wis. Stat. § 943.20(1)(a).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch943-2023-24` | SUBCHAPTER II > 943.10 > (3) | - |
| 2 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.20 | - |
| 3 | `wi-case-2023ap2319` | JUSTICE ZIEGLER, concurring | - |
| 4 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.20 > (4) | - |
| 5 | `wi-case-2023ap2319` | Opinion of the Court > ¶10 | - |

### `wi-case-klos-order`

> What discipline did the Wisconsin Supreme Court order in case No. 2023AP1664-D?

Missed in top 5: In re Disciplinary Proceedings Against Klos, 2026 WI 1, ¶29.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-case-2023ap1664` | 2023AP001664 | - |
| 2 | `wi-stats-ch968-2023-24` | 968.26 > (7) | - |
| 3 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.04 > Sub. (2) | - |
| 4 | `wi-case-2023ap2319` | 2023AP002319 | - |
| 5 | `wi-case-2023ap1664` | ¶26 | - |

### `wi-case-gasper-holding`

> What did the Wisconsin Supreme Court hold in State v. Gasper, No. 2023AP2319-CR?

Missed in top 5: State v. Gasper, 2026 WI 3, ¶6.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-case-2023ap2319` | 2023AP002319 | - |
| 2 | `wi-case-2023ap2319` | Opinion of the Court > ¶16 | - |
| 3 | `wi-case-2023ap2319` | JUSTICE CRAWFORD, concurring in part and dissenting in part > II. REASONABLE EXP | - |
| 4 | `wi-case-2023ap2319` | JUSTICE CRAWFORD, concurring in part and dissenting in part > ¶129 | - |
| 5 | `wi-case-2023ap2319` | JUSTICE DALLET, concurring > ¶87 | - |

### `wi-cdl-owi-conceptual`

> Is a commercial truck driver in Wisconsin breaking the law with a 0.05 alcohol concentration?

Missed in top 5: Wis. Stat. § 346.63(5)(a).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (7) | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > Sub. (1) | - |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER XIII > 346.93 | - |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (6) | - |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER XIII > 346.94 > (23) | - |

### `mn-theft-acts`

> What acts constitute theft in Minnesota?

Missed in top 5: Minn. Stat. § 609.52, subd. 2(a)(1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (13) | - |
| 2 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > Subd. 3 | - |
| 3 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (3) | - |
| 4 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 | - |
| 5 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (4) | - |

### `ia-murder-first-degree`

> How does Iowa define murder in the first degree?

Missed in top 5: Iowa Code § 707.2(1)(a).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-code-321j.2-2026` | 321J.2 | - |
| 2 | `ia-code-321j.2-2026` | 321J.2 > (2) | - |
| 3 | `ia-code-321j.2-2026` | 321J.2 > (2) | - |
| 4 | `ia-code-321j.2-2026` | 321J.2 | - |
| 5 | `ia-code-321j.2-2026` | 321J.2 > (2) | - |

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
| 1 | `wi-stats-ch943-2023-24` | SUBCHAPTER II > 943.10 > (3) | - |
| 2 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (5) | - |
| 3 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.66 | - |
| 4 | `wi-case-2023ap2319` | JUSTICE ZIEGLER, concurring | - |
| 5 | `wi-stats-ch1-2023-24` | statute_1 | - |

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
| 3 | `mn-stat-169a.24-2026` | Chapter 169A > 169A.24 > (3) | - |
| 4 | `mn-stat-609.185-2026` | Chapter 609 | - |
| 5 | `mn-stat-609.52-2026` | Chapter 609 | - |

### `wi-owi-thc-prescription`

> Is it always an OWI violation in Wisconsin to drive with a detectable amount of THC in your blood?

Missed in top 5: Wis. Stat. § 346.63(1)(am).
Exceptions missing from context: Wis. Stat. § 346.63(1)(d).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > Sub. (2) | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > Sub. (2) | - |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > Sub. (2) | - |
| 4 | `wi-stats-ch940-2023-24` | SUBCHAPTER II > 940.25 | - |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > Sub. (1) | - |

### `wi-homicide-mitigation`

> What is first-degree intentional homicide in Wisconsin, and what can reduce it to second-degree?

Missed in top 5: Wis. Stat. § 940.01(1)(a).
Exceptions missing from context: Wis. Stat. § 940.01(2).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.05 > (3) | - |
| 2 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 > (3) | - |
| 3 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (7) | - |
| 4 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 | - |
| 5 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.02 > (2) > (b) | - |
