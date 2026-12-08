# Exact-Citation Retrieval Benchmark: jurisdiction-scope

Generated 2026-12-08T00:23:44+00:00 from `python -m backend.benchmark.run --label jurisdiction-scope`.
Corpus `exact-citation-v1`: 18 documents, 1460 chunks, jurisdictions us-ia, us-mn, us-wi.
Chunker target 1000 tokens with 15% overlap, embeddings `text-embedding-3-small`, index `e606b87ab112bbc2`.
No answer model is called.

## Summary

| Metric | Value |
| --- | --- |
| Exact-provision recall@5 | 69.7% |
| Questions with every provision in top 5 | 69.7% |
| MRR (first exact provision, top 20) | 0.464 |
| Wrong-jurisdiction hits in top 5 | 0 (0.0% of slots) |
| Wrong-version hits in top 5 | 0 (0.0% of slots) |
| Required exceptions in context | 66.7% |
| Questions with every exception in context | 66.7% |
| LOW_CONFIDENCE rate (all questions) | 10.5% |
| Labeled provisions intact in some chunk | 36/36 |

## By Category

| Category | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exact_lookup | 7 | 42.9% | 42.9% | 0.343 | 0 | 0 | - | 14.3% |
| conceptual | 6 | 83.3% | 83.3% | 0.391 | 0 | 0 | - | 0.0% |
| cross_state | 9 | 100.0% | 100.0% | 0.661 | 0 | 0 | - | 0.0% |
| amended | 6 | 33.3% | 33.3% | 0.250 | 0 | 0 | 0.0% | 33.3% |
| exception | 5 | 80.0% | 80.0% | 0.625 | 0 | 0 | 80.0% | 0.0% |
| unanswerable | 5 | - | - | - | 0 | 0 | - | 20.0% |

## Per Question

| Question | Category | Recall@5 | First rank | Wrong jurisdiction | Wrong version | Exceptions | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `wi-owi-346.63-1` | exact_lookup | 0.0% | - | 0 | 0 | - | 0.68 |
| `wi-homicide-940.01-1a` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-theft-943.20-1a` | exact_lookup | 100.0% | 3 | 0 | 0 | - | 0.58 (low) |
| `wi-stop-968.24` | exact_lookup | 0.0% | - | 0 | 0 | - | 1.00 |
| `wi-parties-939.05` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.95 |
| `wi-case-klos-order` | exact_lookup | 0.0% | 15 | 0 | 0 | - | 1.00 |
| `wi-case-gasper-holding` | exact_lookup | 0.0% | - | 0 | 0 | - | 0.85 |
| `wi-stop-conceptual` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.60 |
| `wi-parties-conceptual` | conceptual | 100.0% | 5 | 0 | 0 | - | 0.75 |
| `wi-underage-owi-conceptual` | conceptual | 0.0% | 9 | 0 | 0 | - | 0.60 |
| `wi-cdl-owi-conceptual` | conceptual | 100.0% | 5 | 0 | 0 | - | 0.60 |
| `wi-lesb-annual-training` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `wi-handbook-outside-employment` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.69 |
| `mn-dwi-169a.20` | cross_state | 100.0% | 2 | 0 | 0 | - | 0.70 |
| `mn-dwi-commercial` | cross_state | 100.0% | 2 | 0 | 0 | - | 0.80 |
| `mn-dwi-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-murder-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `mn-theft-acts` | cross_state | 100.0% | 2 | 0 | 0 | - | 0.60 |
| `ia-owi-321j.2` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `ia-owi-third-offense` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.85 |
| `ia-murder-first-degree` | cross_state | 100.0% | 4 | 0 | 0 | - | 0.70 |
| `ia-theft-defined` | cross_state | 100.0% | 5 | 0 | 0 | - | 0.80 |
| `wi-battery-substantial-current` | amended | 100.0% | 2 | 0 | 0 | 0.0% | 0.60 |
| `wi-battery-simple-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `wi-battery-renumbered` | amended | 0.0% | - | 0 | 0 | - | 0.83 |
| `wi-elder-battery-current` | amended | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-elder-battery-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `mn-dwi-subd-1a-repealed` | amended | 0.0% | - | 0 | 0 | - | 0.80 |
| `wi-owi-thc-prescription` | exception | 0.0% | 8 | 0 | 0 | 0.0% | 0.85 |
| `wi-homicide-mitigation` | exception | 100.0% | 1 | 0 | 0 | 100.0% | 0.70 |
| `wi-domestic-abuse-arrest` | exception | 100.0% | 2 | 0 | 0 | 100.0% | 0.85 |
| `wi-self-defense-provocation` | exception | 100.0% | 2 | 0 | 0 | 100.0% | 0.80 |
| `ia-owi-prescription` | exception | 100.0% | 1 | 0 | 0 | 100.0% | 0.85 |
| `wi-941.20-absent` | unanswerable | - | - | 0 | 0 | - | 0.82 |
| `wi-961.41-absent` | unanswerable | - | - | 0 | 0 | - | 0.86 |
| `wi-fishing-license-absent` | unanswerable | - | - | 0 | 0 | - | 0.88 |
| `il-aggravated-dui-absent` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |
| `mn-burglary-absent` | unanswerable | - | - | 0 | 0 | - | 1.00 |

## Misses

### `wi-owi-346.63-1`

> What does Wis. Stat. § 346.63(1) prohibit?

Missed in top 5: Wis. Stat. § 346.63(1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER XIII > 346.94 | - |
| 2 | `wi-case-2023ap2319` | JUSTICE ZIEGLER, concurring | - |
| 3 | `wi-stats-ch943-2023-24` | SUBCHAPTER II > 943.13 | - |
| 4 | `wi-case-2023ap2319` | Opinion of the Court | - |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER V > 346.49 | - |

### `wi-stop-968.24`

> What does Wis. Stat. § 968.24 allow a law enforcement officer to do?

Missed in top 5: Wis. Stat. § 968.24.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch968-2023-24` | 968.24 | - |
| 2 | `wi-stats-ch968-2023-24` | 968.24 | - |
| 3 | `wi-stats-ch968-2023-24` | 968.24 | - |
| 4 | `wi-stats-ch968-2023-24` | 968.23 | - |
| 5 | `wi-case-2023ap2319` | JUSTICE ZIEGLER, concurring | - |

### `wi-case-klos-order`

> What discipline did the Wisconsin Supreme Court order in case No. 2023AP1664-D?

Missed in top 5: In re Disciplinary Proceedings Against Klos, 2026 WI 1, ¶29.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-case-2023ap1664` | 2023AP001664 | - |
| 2 | `wi-stats-ch968-2023-24` | 968.265 > (3) | - |
| 3 | `wi-case-2023ap1664` | 2023AP001664 | - |
| 4 | `wi-stats-ch968-2023-24` | 968.02 > (3) | - |
| 5 | `wi-case-2023ap2319` | 2023AP002319 | - |

### `wi-case-gasper-holding`

> What did the Wisconsin Supreme Court hold in State v. Gasper, No. 2023AP2319-CR?

Missed in top 5: State v. Gasper, 2026 WI 3, ¶6.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-case-2023ap2319` | 2023AP002319 | - |
| 2 | `wi-case-2023ap2319` | Opinion of the Court | - |
| 3 | `wi-case-2023ap2319` | Opinion of the Court | - |
| 4 | `wi-case-2023ap2319` | JUSTICE CRAWFORD, concurring in part and dissenting in part > II. REASONABLE EXP | - |
| 5 | `wi-case-2023ap2319` | JUSTICE CRAWFORD, concurring in part and dissenting in part | - |

### `wi-underage-owi-conceptual`

> What alcohol concentration is allowed for a Wisconsin driver who is under the legal drinking age?

Missed in top 5: Wis. Stat. § 346.63(2m).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | - |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (2) | - |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (7) > (b) | - |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (d) | - |

### `wi-battery-substantial-current`

> Under current Wisconsin law, what crime is it to cause substantial bodily harm to another person on purpose, and what class is it?

Exceptions missing from context: Wis. Stat. § 940.60 (introduction).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.60 | - |
| 2 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.51 > (6) | Wis. Stat. § 940.60(2) |
| 3 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.65 | - |
| 4 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.62 > (b) | - |
| 5 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.62 | - |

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
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.62 | - |
| 2 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (2) | - |
| 3 | `wi-stats-ch943-2023-24` | SUBCHAPTER II > 943.04 | - |
| 4 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (5) | - |
| 5 | `wi-stats-ch939-2023-24` | SUBCHAPTER IV > 939.632 > (2) | - |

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
| 1 | `mn-stat-169a.24-2026` | Chapter 169A | - |
| 2 | `mn-stat-169a.20-2026` | Chapter 169A | - |
| 3 | `mn-stat-169a.24-2026` | Chapter 169A | - |
| 4 | `mn-stat-609.52-2026` | Chapter 609 | - |
| 5 | `mn-stat-609.185-2026` | Chapter 609 | - |

### `wi-owi-thc-prescription`

> Is it always an OWI violation in Wisconsin to drive with a detectable amount of THC in your blood?

Missed in top 5: Wis. Stat. § 346.63(1)(am).
Exceptions missing from context: Wis. Stat. § 346.63(1)(d).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | - |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | - |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) | - |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | - |
