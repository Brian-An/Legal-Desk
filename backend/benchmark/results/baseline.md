# Exact-Citation Retrieval Benchmark: baseline

Generated 2026-12-07T23:59:34+00:00 from `python -m backend.benchmark.run --label baseline`.
Corpus `exact-citation-v1`: 18 documents, 1460 chunks, jurisdictions us-ia, us-mn, us-wi.
Chunker target 1000 tokens with 15% overlap, embeddings `text-embedding-3-small`, index `d7ebdc38c0a85ac7`.
No answer model is called.

## Summary

| Metric | Value |
| --- | --- |
| Exact-provision recall@5 | 60.6% |
| Questions with every provision in top 5 | 60.6% |
| MRR (first exact provision, top 20) | 0.414 |
| Wrong-jurisdiction hits in top 5 | 45 (23.7% of slots) |
| Wrong-version hits in top 5 | 15 (7.9% of slots) |
| Required exceptions in context | 66.7% |
| Questions with every exception in context | 66.7% |
| LOW_CONFIDENCE rate (all questions) | 2.6% |
| Labeled provisions intact in some chunk | 36/36 |

## By Category

| Category | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exact_lookup | 7 | 42.9% | 42.9% | 0.343 | 0 | 1 | - | 14.3% |
| conceptual | 6 | 83.3% | 83.3% | 0.407 | 0 | 0 | - | 0.0% |
| cross_state | 9 | 77.8% | 77.8% | 0.550 | 33 | 0 | - | 0.0% |
| amended | 6 | 33.3% | 33.3% | 0.269 | 0 | 11 | 0.0% | 0.0% |
| exception | 5 | 60.0% | 60.0% | 0.451 | 4 | 1 | 80.0% | 0.0% |
| unanswerable | 5 | - | - | - | 8 | 2 | - | 0.0% |

## Per Question

| Question | Category | Recall@5 | First rank | Wrong jurisdiction | Wrong version | Exceptions | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `wi-owi-346.63-1` | exact_lookup | 0.0% | - | 0 | 0 | - | 0.68 |
| `wi-homicide-940.01-1a` | exact_lookup | 100.0% | 1 | 0 | 1 | - | 0.70 |
| `wi-theft-943.20-1a` | exact_lookup | 100.0% | 3 | 0 | 0 | - | 0.58 (low) |
| `wi-stop-968.24` | exact_lookup | 0.0% | - | 0 | 0 | - | 1.00 |
| `wi-parties-939.05` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.95 |
| `wi-case-klos-order` | exact_lookup | 0.0% | 15 | 0 | 0 | - | 1.00 |
| `wi-case-gasper-holding` | exact_lookup | 0.0% | - | 0 | 0 | - | 0.85 |
| `wi-stop-conceptual` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.60 |
| `wi-parties-conceptual` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.78 |
| `wi-underage-owi-conceptual` | conceptual | 0.0% | 9 | 0 | 0 | - | 0.60 |
| `wi-cdl-owi-conceptual` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.60 |
| `wi-lesb-annual-training` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `wi-handbook-outside-employment` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.69 |
| `mn-dwi-169a.20` | cross_state | 100.0% | 2 | 1 | 0 | - | 0.81 |
| `mn-dwi-commercial` | cross_state | 100.0% | 2 | 4 | 0 | - | 0.70 |
| `mn-dwi-first-degree` | cross_state | 100.0% | 1 | 3 | 0 | - | 0.81 |
| `mn-murder-first-degree` | cross_state | 100.0% | 1 | 3 | 0 | - | 1.00 |
| `mn-theft-acts` | cross_state | 100.0% | 4 | 4 | 0 | - | 0.79 |
| `ia-owi-321j.2` | cross_state | 100.0% | 1 | 4 | 0 | - | 0.70 |
| `ia-owi-third-offense` | cross_state | 0.0% | 8 | 5 | 0 | - | 0.85 |
| `ia-murder-first-degree` | cross_state | 100.0% | 2 | 4 | 0 | - | 1.00 |
| `ia-theft-defined` | cross_state | 0.0% | 14 | 5 | 0 | - | 0.68 |
| `wi-battery-substantial-current` | amended | 100.0% | 3 | 0 | 2 | 0.0% | 0.70 |
| `wi-battery-simple-2023` | amended | 0.0% | 9 | 0 | 2 | - | 0.68 |
| `wi-battery-renumbered` | amended | 0.0% | - | 0 | 1 | - | 1.00 |
| `wi-elder-battery-current` | amended | 100.0% | 1 | 0 | 3 | - | 0.70 |
| `wi-elder-battery-2023` | amended | 0.0% | 6 | 0 | 3 | - | 0.76 |
| `mn-dwi-subd-1a-repealed` | amended | 0.0% | - | 0 | 0 | - | 0.80 |
| `wi-owi-thc-prescription` | exception | 0.0% | 9 | 0 | 0 | 0.0% | 0.85 |
| `wi-homicide-mitigation` | exception | 100.0% | 1 | 0 | 1 | 100.0% | 0.80 |
| `wi-domestic-abuse-arrest` | exception | 100.0% | 2 | 0 | 0 | 100.0% | 0.85 |
| `wi-self-defense-provocation` | exception | 100.0% | 2 | 0 | 0 | 100.0% | 0.80 |
| `ia-owi-prescription` | exception | 0.0% | 7 | 4 | 0 | 100.0% | 0.95 |
| `wi-941.20-absent` | unanswerable | - | - | 0 | 1 | - | 0.82 |
| `wi-961.41-absent` | unanswerable | - | - | 0 | 0 | - | 0.85 |
| `wi-fishing-license-absent` | unanswerable | - | - | 0 | 1 | - | 0.87 |
| `il-aggravated-dui-absent` | unanswerable | - | - | 5 | 0 | - | 1.00 |
| `mn-burglary-absent` | unanswerable | - | - | 3 | 0 | - | 0.80 |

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

### `wi-homicide-940.01-1a`

> What is first-degree intentional homicide under Wis. Stat. § 940.01(1)(a)?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 | Wis. Stat. § 940.01(1)(a) |
| 2 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.05 | - |
| 3 | `wi-stats-ch940-2021-22` | SUBCHAPTER I > 940.01 | wrong version |
| 4 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 | - |
| 5 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 | - |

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
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | - |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (2) | - |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (7) > (b) | - |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (d) | - |

### `mn-dwi-169a.20`

> What conduct makes driving while impaired a crime under Minnesota Statutes section 169A.20?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-stat-169a.24-2026` | Chapter 169A | - |
| 2 | `mn-stat-169a.20-2026` | Chapter 169A | Minn. Stat. § 169A.20, subd. 1 |
| 3 | `mn-stat-169a.20-2026` | Chapter 169A > (7) | - |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | wrong jurisdiction |
| 5 | `mn-stat-169a.20-2026` | Chapter 169A | - |

### `mn-dwi-commercial`

> What alcohol concentration makes it a crime to drive a commercial motor vehicle in Minnesota?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | wrong jurisdiction |
| 2 | `mn-stat-169a.20-2026` | Chapter 169A | Minn. Stat. § 169A.20, subd. 1(6) |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (2) | wrong jurisdiction |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER XIII > 346.94 > (14) > (b) | wrong jurisdiction |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | wrong jurisdiction |

### `mn-dwi-first-degree`

> When is driving while impaired a first-degree offense in Minnesota?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-stat-169a.24-2026` | Chapter 169A | Minn. Stat. § 169A.24, subd. 1(1) |
| 2 | `mn-stat-169a.20-2026` | Chapter 169A | - |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | wrong jurisdiction |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | wrong jurisdiction |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) | wrong jurisdiction |

### `mn-murder-first-degree`

> What is murder in the first degree under Minnesota law?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-stat-609.185-2026` | Chapter 609 > 609.185 | Minn. Stat. § 609.185(a)(1) |
| 2 | `wi-stats-ch940-2021-22` | SUBCHAPTER I > 940.02 > (2) > (a) | wrong jurisdiction |
| 3 | `wi-stats-ch940-2021-22` | SUBCHAPTER I > 940.05 | wrong jurisdiction |
| 4 | `wi-stats-ch940-2021-22` | SUBCHAPTER I > 940.01 | wrong jurisdiction |
| 5 | `mn-stat-169a.24-2026` | Chapter 169A | - |

### `mn-theft-acts`

> What acts constitute theft in Minnesota?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.20 | wrong jurisdiction |
| 2 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.20 > Sub. (1) | wrong jurisdiction |
| 3 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.50 | wrong jurisdiction |
| 4 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (6) | Minn. Stat. § 609.52, subd. 2(a)(1) |
| 5 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.20 > (4) | wrong jurisdiction |

### `ia-owi-321j.2`

> When does a person commit operating while intoxicated in Iowa?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-code-321j.2-2026` | 321J.2 | Iowa Code § 321J.2(1) |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | wrong jurisdiction |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | wrong jurisdiction |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | wrong jurisdiction |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (2) | wrong jurisdiction |

### `ia-owi-third-offense`

> What class of offense is a third OWI in Iowa?

Missed in top 5: Iowa Code § 321J.2(2)(c).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | wrong jurisdiction |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | wrong jurisdiction |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | wrong jurisdiction |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) | wrong jurisdiction |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | wrong jurisdiction |

### `ia-murder-first-degree`

> How does Iowa define murder in the first degree?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2021-22` | SUBCHAPTER I > 940.02 > (2) > (a) | wrong jurisdiction |
| 2 | `ia-code-707.2-2026` | 707.2 | Iowa Code § 707.2(1)(a) |
| 3 | `wi-case-2023ap2319` | Opinion of the Court | wrong jurisdiction |
| 4 | `wi-stats-ch940-2021-22` | SUBCHAPTER I > 940.05 | wrong jurisdiction |
| 5 | `mn-stat-609.185-2026` | Chapter 609 > 609.185 | wrong jurisdiction |

### `ia-theft-defined`

> How does Iowa law define theft?

Missed in top 5: Iowa Code § 714.1(1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (6) | wrong jurisdiction |
| 2 | `wi-case-2023ap2319` | Opinion of the Court > ¶39 | wrong jurisdiction |
| 3 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 | wrong jurisdiction |
| 4 | `wi-case-2023ap2319` | Opinion of the Court | wrong jurisdiction |
| 5 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.20 | wrong jurisdiction |

### `wi-battery-substantial-current`

> Under current Wisconsin law, what crime is it to cause substantial bodily harm to another person on purpose, and what class is it?

Exceptions missing from context: Wis. Stat. § 940.60 (introduction).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.60 | - |
| 2 | `wi-stats-ch940-2021-22` | SUBCHAPTER II > 940.19 | wrong version |
| 3 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.51 > (6) | Wis. Stat. § 940.60(2) |
| 4 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.65 | - |
| 5 | `wi-stats-ch940-2021-22` | SUBCHAPTER I > 940.15 | wrong version |

### `wi-battery-simple-2023`

> As of June 2023, which Wisconsin statute defined simple battery, and what was the penalty?

Missed in top 5: Wis. Stat. § 940.19(1) (2021-22).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (7) | - |
| 2 | `wi-case-2023ap1664` | 2023AP001664 | - |
| 3 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.62 | wrong version |
| 4 | `wi-lesb-manual-2025` | POLICY & PROCEDURE | - |
| 5 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.51 > (6) | wrong version |

### `wi-battery-renumbered`

> Is Wis. Stat. § 940.19 still the battery statute in Wisconsin?

Missed in top 5: Wis. Stat. § 940.60 (history note).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2021-22` | SUBCHAPTER II > 940.19 | wrong version |
| 2 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.62 | - |
| 3 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (2) | - |
| 4 | `wi-stats-ch943-2023-24` | SUBCHAPTER II > 943.04 | - |
| 5 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (5) | - |

### `wi-elder-battery-current`

> Under current Wisconsin law, what is the penalty for intentionally causing bodily harm to an elder person?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.66 | Wis. Stat. § 940.66(2)(b) |
| 2 | `wi-stats-ch940-2021-22` | SUBCHAPTER II > 940.19 | wrong version |
| 3 | `wi-stats-ch940-2021-22` | SUBCHAPTER II | wrong version |
| 4 | `wi-stats-ch940-2021-22` | SUBCHAPTER II > 940.203 > (d) | wrong version |
| 5 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.65 | - |

### `wi-elder-battery-2023`

> As of June 2023, which Wisconsin statute covered physical abuse of an elder person?

Missed in top 5: Wis. Stat. § 940.198 (2021-22).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER II > 940.285 | wrong version |
| 2 | `wi-stats-ch940-2021-22` | SUBCHAPTER II > 940.198 | - |
| 3 | `wi-stats-ch940-2021-22` | SUBCHAPTER II > 940.19 | - |
| 4 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.66 | wrong version |
| 5 | `wi-stats-ch940-2023-24` | statute_6 | wrong version |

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

### `wi-homicide-mitigation`

> What is first-degree intentional homicide in Wisconsin, and what can reduce it to second-degree?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 | Wis. Stat. § 940.01(1)(a) |
| 2 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.01 | - |
| 3 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.05 | - |
| 4 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (7) | - |
| 5 | `wi-stats-ch940-2021-22` | SUBCHAPTER I > 940.01 | wrong version |

### `ia-owi-prescription`

> Can a person in Iowa be convicted of OWI for driving under the influence of a prescribed medication?

Missed in top 5: Iowa Code § 321J.2(1)(a).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-code-321j.2-2026` | 321J.2 | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | wrong jurisdiction |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > (2) | wrong jurisdiction |
| 4 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | wrong jurisdiction |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 | wrong jurisdiction |

### `wi-941.20-absent`

> What does Wis. Stat. § 941.20 say about endangering safety by use of a dangerous weapon?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch939-2023-24` | SUBCHAPTER IV > 939.621 > (3) > (c) | - |
| 2 | `wi-stats-ch968-2023-24` | 968.20 > (d) | - |
| 3 | `wi-stats-ch939-2023-24` | SUBCHAPTER IV > 939.621 | - |
| 4 | `wi-stats-ch940-2021-22` | SUBCHAPTER I > 940.08 | wrong version |
| 5 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 | - |

### `wi-fishing-license-absent`

> How much does a Wisconsin resident fishing license cost?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch939-2023-24` | SUBCHAPTER I > 939.03 | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | - |
| 3 | `wi-stats-ch939-2023-24` | SUBCHAPTER VI > 939.75 > (2) | - |
| 4 | `wi-stats-ch1-2023-24` | Chapter 961 > (2) | - |
| 5 | `wi-stats-ch940-2021-22` | SUBCHAPTER II > 940.22 > (3) > (c) | wrong version |

### `il-aggravated-dui-absent`

> What are the penalties for aggravated DUI under Illinois law, 625 ILCS 5/11-501?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) | wrong jurisdiction |
| 2 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.23 | wrong jurisdiction |
| 3 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.65 > (4) > (c) | wrong jurisdiction |
| 4 | `wi-stats-ch1-2023-24` | Chapter 961 > (2) > (j) | wrong jurisdiction |
| 5 | `ia-code-321j.2-2026` | 321J.2 | wrong jurisdiction |

### `mn-burglary-absent`

> What is second-degree burglary under Minnesota Statutes section 609.582?


| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-stat-609.52-2026` | Chapter 609 | - |
| 2 | `mn-stat-609.185-2026` | Chapter 609 | - |
| 3 | `wi-stats-ch943-2023-24` | SUBCHAPTER II > 943.04 > (3) | wrong jurisdiction |
| 4 | `wi-stats-ch943-2023-24` | SUBCHAPTER II > 943.04 > (2) | wrong jurisdiction |
| 5 | `wi-stats-ch943-2023-24` | SUBCHAPTER II > 943.04 > (3) | wrong jurisdiction |
