# Exact-Citation Retrieval Benchmark: expanded-chunking-structural

Benchmark run 2026-12-20T16:26:20+00:00. Reproduce with `python -m backend.benchmark.run --chunking --label expanded-chunking`.
Corpus `exact-citation-expanded`: 38 documents, 3271 chunks (median 175 tokens), jurisdictions us-ia, us-ia-des-moines, us-il, us-il-chicago, us-mn, us-mn-minneapolis, us-wi, us-wi-madison.
Chunking variant `structural`: rule-part chunks (subsections, opinion paragraphs, policy steps) packed to 300 tokens, no overlap.
Embeddings `text-embedding-3-small`, index `25a0b26c3c22be2e`, context budget 4,000 tokens.
No answer model is called.

## Summary

| Metric | Value |
| --- | --- |
| Exact-provision recall@5 | 76.4% |
| Questions with every provision in top 5 | 76.4% |
| MRR (first exact provision, top 20) | 0.630 |
| Exact provisions in context | 88.6% |
| Wrong-jurisdiction hits in top 5 | 0 (0.0% of slots) |
| Wrong-version hits in top 5 | 0 (0.0% of slots) |
| Required exceptions in context | 75.0% |
| Questions with every exception in context | 75.0% |
| LOW_CONFIDENCE rate (all questions) | 4.5% |
| LOW_CONFIDENCE rate (answerable / unanswerable) | 2.4% / 12.1% |
| Context tokens sent to the model (mean / max) | 3,650 / 3,999 |
| Context tokens repeating text already sent | 0.0% |
| Labeled provisions intact in one retrievable unit | 128/128 |
| Median retrieval time, with the query embedding request | 279 ms |

## By Category

| Category | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE | Context tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exact_lookup | 18 | 88.9% | 88.9% | 0.713 | 0 | 0 | - | 0.0% | 3,723 |
| conceptual | 74 | 77.0% | 77.0% | 0.649 | 0 | 0 | - | 1.4% | 3,865 |
| cross_state | 9 | 66.7% | 66.7% | 0.694 | 0 | 0 | - | 0.0% | 3,844 |
| amended | 15 | 66.7% | 66.7% | 0.444 | 0 | 0 | 100.0% | 13.3% | 2,927 |
| exception | 7 | 71.4% | 71.4% | 0.536 | 0 | 0 | 71.4% | 0.0% | 3,881 |
| unanswerable | 33 | - | - | - | 0 | 0 | - | 12.1% | 3,355 |

## By Source Type

Answerable questions, by the source type of their labeled provisions.

| Source type | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE | Context tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| case_law | 19 | 63.2% | 63.2% | 0.469 | 0 | 0 | - | 0.0% | 3,835 |
| policy | 23 | 73.9% | 73.9% | 0.565 | 0 | 0 | 100.0% | 0.0% | 3,875 |
| rule | 20 | 90.0% | 90.0% | 0.765 | 0 | 0 | - | 0.0% | 3,698 |
| statute | 59 | 76.3% | 76.3% | 0.657 | 0 | 0 | 71.4% | 5.1% | 3,644 |
| training | 2 | 100.0% | 100.0% | 0.750 | 0 | 0 | - | 0.0% | 3,878 |

## Per Question

| Question | Category | Recall@5 | First rank | Wrong jurisdiction | Wrong version | Exceptions | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `wi-owi-346.63-1` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.93 |
| `wi-homicide-940.01-1a` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.85 |
| `wi-theft-943.20-1a` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `wi-stop-968.24` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.98 |
| `wi-parties-939.05` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.94 |
| `wi-case-klos-order` | exact_lookup | 0.0% | - | 0 | 0 | - | 1.00 |
| `wi-case-gasper-holding` | exact_lookup | 0.0% | - | 0 | 0 | - | 0.85 |
| `wi-stop-conceptual` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.60 |
| `wi-parties-conceptual` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.75 |
| `wi-underage-owi-conceptual` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-cdl-owi-conceptual` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.66 |
| `wi-lesb-annual-training` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.60 |
| `wi-handbook-outside-employment` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.66 |
| `mn-dwi-169a.20` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.95 |
| `mn-dwi-commercial` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `mn-dwi-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-murder-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.89 |
| `mn-theft-acts` | cross_state | 0.0% | - | 0 | 0 | - | 0.60 |
| `ia-owi-321j.2` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `ia-owi-third-offense` | cross_state | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `ia-murder-first-degree` | cross_state | 0.0% | 13 | 0 | 0 | - | 0.80 |
| `ia-theft-defined` | cross_state | 0.0% | 6 | 0 | 0 | - | 0.70 |
| `wi-battery-substantial-current` | amended | 100.0% | 2 | 0 | 0 | 100.0% | 0.60 |
| `wi-battery-simple-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `wi-battery-renumbered` | amended | 0.0% | - | 0 | 0 | - | 1.00 |
| `wi-elder-battery-current` | amended | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-elder-battery-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `mn-dwi-subd-1a-repealed` | amended | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `wi-owi-thc-prescription` | exception | 0.0% | - | 0 | 0 | 0.0% | 1.00 |
| `wi-homicide-mitigation` | exception | 0.0% | 19 | 0 | 0 | 0.0% | 0.70 |
| `wi-domestic-abuse-arrest` | exception | 100.0% | 2 | 0 | 0 | 100.0% | 0.85 |
| `wi-self-defense-provocation` | exception | 100.0% | 1 | 0 | 0 | 100.0% | 0.77 |
| `ia-owi-prescription` | exception | 100.0% | 1 | 0 | 0 | 100.0% | 0.95 |
| `wi-941.20-absent` | unanswerable | - | - | 0 | 0 | - | 1.00 |
| `wi-961.41-absent` | unanswerable | - | - | 0 | 0 | - | 0.85 |
| `wi-fishing-license-absent` | unanswerable | - | - | 0 | 0 | - | 0.85 |
| `mn-burglary-absent` | unanswerable | - | - | 0 | 0 | - | 0.80 |
| `wi-recklessness-awareness` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `wi-provocation-ordinary-person` | conceptual | 0.0% | 9 | 0 | 0 | - | 0.58 (low) |
| `wi-involuntary-intoxication` | conceptual | 0.0% | 9 | 0 | 0 | - | 0.71 |
| `wi-spousal-coercion` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.87 |
| `wi-battery-specific-sections` | amended | 0.0% | - | 0 | 0 | - | 0.86 |
| `wi-battery-reckless-elder` | amended | 100.0% | 4 | 0 | 0 | - | 0.78 |
| `wi-trans-qualitative` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `wi-trans-quantitative` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-trans-equipment-approval` | conceptual | 0.0% | 6 | 0 | 0 | - | 0.60 |
| `wi-trans-program-applicability` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.88 |
| `wi-trans-permit-scope` | conceptual | 0.0% | 7 | 0 | 0 | - | 0.60 |
| `wi-gasper-review-standard` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-gasper-fourth-amendment-private` | conceptual | 0.0% | - | 0 | 0 | - | 0.60 |
| `wi-gasper-disposition` | exact_lookup | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `wi-klos-review-of-findings` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-klos-costs-deadline` | exact_lookup | 100.0% | 2 | 0 | 0 | - | 0.60 |
| `wi-madison-anonymous-complaints` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.71 |
| `wi-madison-delayed-complaint` | conceptual | 0.0% | 8 | 0 | 0 | - | 0.70 |
| `wi-madison-category-c` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.63 |
| `wi-madison-missed-witness` | conceptual | 100.0% | 5 | 0 | 0 | - | 0.78 |
| `wi-madison-employee-rep` | conceptual | 0.0% | 16 | 0 | 0 | - | 0.70 |
| `wi-madison-written-response` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.81 |
| `mn-breath-warrant-refusal` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.95 |
| `mn-dwi-hazardous-2015` | amended | 100.0% | 4 | 0 | 0 | - | 0.85 |
| `mn-dwi-intoxicating-knowledge` | amended | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `mn-dwi-motorboat-repeal` | amended | 0.0% | - | 0 | 0 | - | 0.90 |
| `mn-bodycam-comment` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `mn-bodycam-policy-online` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `mn-bodycam-unauthorized-use` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `mn-shoplifting-market-value` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `mn-rule-breath-course` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `mn-rule-breath-software` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.70 |
| `mn-rule-breath-operator-id` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.79 |
| `mn-rule-intoxilyzer-technology` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.94 |
| `mn-rule-0420-repeal` | amended | 100.0% | 1 | 0 | 0 | - | 0.95 |
| `mn-slh-employment` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `mn-slh-expungement` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.60 |
| `mn-slh-disposition` | exact_lookup | 100.0% | 4 | 0 | 0 | - | 0.60 |
| `mn-minneapolis-complaint-camera` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `mn-minneapolis-ridicule` | conceptual | 0.0% | 6 | 0 | 0 | - | 0.81 |
| `mn-minneapolis-camera-purpose` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `mn-minneapolis-complaint-recording` | conceptual | 0.0% | 17 | 0 | 0 | - | 0.80 |
| `ia-records-remote` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `ia-records-fast-request` | amended | 100.0% | 3 | 0 | 0 | - | 0.81 |
| `ia-records-2021-estimate` | amended | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `ia-records-cost-challenge` | conceptual | 100.0% | 5 | 0 | 0 | - | 0.70 |
| `ia-records-no-overhead` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `ia-records-veterans` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `ia-records-civil-initial-burden` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.95 |
| `ia-records-ignorance` | conceptual | 0.0% | 20 | 0 | 0 | - | 0.60 |
| `ia-rule-device-certifier` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `ia-rule-operator-designee` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.80 |
| `ia-rule-device-certification-frequency` | exact_lookup | 100.0% | 2 | 0 | 0 | - | 0.81 |
| `ia-rule-approved-device-list` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `ia-rule-operator-manual` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `ia-belin-implied-refusal` | conceptual | 0.0% | 11 | 0 | 0 | - | 0.60 |
| `ia-belin-threshold` | conceptual | 0.0% | 14 | 0 | 0 | - | 0.60 |
| `ia-belin-remand` | exact_lookup | 100.0% | 4 | 0 | 0 | - | 0.60 |
| `ia-belin-constitutional-dismissal` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `ia-dsm-create-record` | conceptual | 0.0% | 15 | 0 | 0 | - | 0.60 |
| `ia-dsm-authorize-estimate` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `ia-dsm-electronic-format` | conceptual | 0.0% | 9 | 0 | 0 | - | 0.60 |
| `ia-dsm-post-export-check` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `ia-dsm-email-custodian` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `ia-dsm-courtesy-copy` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-dui-nondriving-control` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `il-dui-per-se-breath` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `il-dui-combined-influence` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `il-stop-nearby` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `il-stop-receipt` | conceptual | 0.0% | 10 | 0 | 0 | - | 0.70 |
| `il-dui-pay-evaluation` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `il-dui-panel-supervision` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `il-rules-license-term` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `il-rules-license-lapsed` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-rules-breath-precision` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-rules-rbt-approval` | amended | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-rules-nhtsa-removal` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `il-pepitone-tailoring` | conceptual | 0.0% | 6 | 0 | 0 | - | 0.70 |
| `il-pepitone-facial-challenge` | conceptual | 0.0% | - | 0 | 0 | - | 0.70 |
| `il-legoo-park-exception` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-legoo-plain-meaning` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `il-legoo-as-applied` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `il-chicago-bwc-disclosure` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-chicago-bwc-minimum-flag` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-chicago-bwc-complaint-flag` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-chicago-bwc-annual-report` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-chicago-bwc-regular-retention` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-chicago-bwc-proceeding-exception` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-madison-complaint-90-days` | exception | 100.0% | 5 | 0 | 0 | 100.0% | 0.73 |
| `il-stop-receipt-screening` | exception | 100.0% | 1 | 0 | 0 | 100.0% | 0.71 |
| `wi-milwaukee-complaint-deadline` | unanswerable | - | - | 0 | 0 | - | 0.87 |
| `wi-complaint-actual-queue` | unanswerable | - | - | 0 | 0 | - | 0.86 |
| `wi-gasper-remand-result` | unanswerable | - | - | 0 | 0 | - | 0.65 |
| `wi-trans-311-device-inventory` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `wi-rule-ems-renewal` | unanswerable | - | - | 0 | 0 | - | 0.66 |
| `wi-tort-notice-of-claim` | unanswerable | - | - | 0 | 0 | - | 1.00 |
| `wi-historical-traffic-1998` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |
| `wi-appeal-filing-fee` | unanswerable | - | - | 0 | 0 | - | 0.75 |
| `mn-st-paul-camera-retention` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `mn-minneapolis-camera-inventory` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `mn-slh-post-ruling-records` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `mn-noise-st-paul` | unanswerable | - | - | 0 | 0 | - | 0.68 |
| `mn-dwi-1965` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |
| `mn-mnsc-small-claims-cap` | unanswerable | - | - | 0 | 0 | - | 0.64 |
| `mn-fishing-nonresident-penalty` | unanswerable | - | - | 0 | 0 | - | 0.80 |
| `ia-cedar-rapids-requests` | unanswerable | - | - | 0 | 0 | - | 0.70 |
| `ia-belin-remand-outcome` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `ia-breath-calibration-log` | unanswerable | - | - | 0 | 0 | - | 0.81 |
| `ia-records-2026-response-time` | unanswerable | - | - | 0 | 0 | - | 0.70 |
| `ia-21-open-meetings-notice` | unanswerable | - | - | 0 | 0 | - | 0.70 |
| `ia-714.2-value-threshold` | unanswerable | - | - | 0 | 0 | - | 0.84 |
| `ia-owi-1988` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |
| `il-evanston-bwc-retention` | unanswerable | - | - | 0 | 0 | - | 0.80 |
| `il-chicago-flag-count` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `il-chicago-discipline-bwc` | unanswerable | - | - | 0 | 0 | - | 0.76 |
| `il-foia-5-ilcs-140-3` | unanswerable | - | - | 0 | 0 | - | 0.61 |
| `il-juvenile-records-access` | unanswerable | - | - | 0 | 0 | - | 0.84 |
| `il-small-estate-affidavit` | unanswerable | - | - | 0 | 0 | - | 0.80 |
| `il-1984-dui-threshold` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |

## Misses

### `wi-case-klos-order`

> What discipline did the Wisconsin Supreme Court order in case No. 2023AP1664-D?

Missed in top 5: In re Disciplinary Proceedings Against Klos, 2026 WI 1, ¶29.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-case-2023ap1664` | 2023AP001664 | - |
| 2 | `wi-stats-ch968-2023-24` | 968.26 > (7) | - |
| 3 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.04 > Sub. (2) | - |
| 4 | `wi-case-2023ap2319` | 2023AP002319 | - |
| 5 | `wi-stats-ch968-2023-24` | 968.30 > (9) > (b) | - |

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

### `mn-theft-acts`

> What acts constitute theft in Minnesota?

Missed in top 5: Minn. Stat. § 609.52, subd. 2(a)(1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (13) | - |
| 2 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > Subd. 3 | - |
| 3 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (3) | - |
| 4 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (17) | - |
| 5 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (5) | - |

### `ia-murder-first-degree`

> How does Iowa define murder in the first degree?

Missed in top 5: Iowa Code § 707.2(1)(a).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-case-belin` | ia-case-belin | - |
| 2 | `ia-rules-661-157` | ia-rules-661-157 | - |
| 3 | `ia-case-belin` | ia-case-belin | - |
| 4 | `ia-stat-22.10` | 22.10 | - |
| 5 | `ia-case-belin` | ia-case-belin | - |

### `ia-theft-defined`

> How does Iowa law define theft?

Missed in top 5: Iowa Code § 714.1(1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-stat-22.10` | 22.10 | - |
| 2 | `ia-case-belin` | ia-case-belin | - |
| 3 | `ia-case-belin` | ia-case-belin | - |
| 4 | `ia-stat-22.10` | 22.10 > (3) | - |
| 5 | `ia-case-belin` | ia-case-belin | - |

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
| 2 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.66 | - |
| 3 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (5) | - |
| 4 | `wi-case-2023ap2319` | JUSTICE ZIEGLER, concurring | - |
| 5 | `wi-stats-ch1-2023-24` | statute_1 | - |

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

### `wi-provocation-ordinary-person`

> For Wisconsin's adequate-provocation defense, whose ability to keep their composure sets the standard?

Missed in top 5: Wis. Stat. § 939.44 (1)(a).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch939-2023-24` | SUBCHAPTER III > 939.44 > (2) | - |
| 2 | `wi-lesb-manual-2025` | PROCEDURE > (7) | - |
| 3 | `wi-stats-ch939-2023-24` | SUBCHAPTER III > 939.44 > Sub. (2) | - |
| 4 | `wi-lesb-manual-2025` | PROCEDURE | - |
| 5 | `wi-stats-ch939-2023-24` | SUBCHAPTER III > 939.44 > (2) | - |

### `wi-involuntary-intoxication`

> Under Wisconsin's general intoxication defense, does it matter whether the intoxication itself was voluntary?

Missed in top 5: Wis. Stat. § 939.42 (intro.).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch939-2023-24` | SUBCHAPTER III > 939.42 > (2) | - |
| 2 | `wi-stats-ch939-2023-24` | SUBCHAPTER III > 939.42 > (2) | - |
| 3 | `wi-stats-ch939-2023-24` | SUBCHAPTER I > 939.24 > Sub. (3) | - |
| 4 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.09 > Sub. (2) | - |
| 5 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.09 > (12) | - |

### `wi-battery-specific-sections`

> Which four sections does Wisconsin's renumbered general battery provision tell readers to check first?

Missed in top 5: Wis. Stat. § 940.60 (intro.).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.66 | - |
| 2 | `wi-stats-ch968-2023-24` | 968.04 > (4) > (d) | - |
| 3 | `wi-stats-ch939-2023-24` | SUBCHAPTER VI > 939.71 | - |
| 4 | `wi-stats-ch968-2023-24` | 968.075 > (9) > (b) | - |
| 5 | `wi-stats-ch968-2023-24` | 968.04 > (3) | - |

### `wi-trans-equipment-approval`

> Who signs off on the equipment used for evidentiary breath analysis under Wisconsin's rules?

Missed in top 5: Wis. Admin. Code Trans 311.04 (1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-rules-trans311` | Trans 311.06 | - |
| 2 | `wi-rules-trans311` | Trans 311.06 | - |
| 3 | `wi-rules-trans311` | Trans 311.10 > (2) | - |
| 4 | `wi-rules-trans311` | Trans 311.03 | - |
| 5 | `wi-rules-trans311` | Trans 311.10 | - |

### `wi-trans-permit-scope`

> How can a Wisconsin breath test operator tell which instruments their permit covers?

Missed in top 5: Wis. Admin. Code Trans 311.03 (11).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-rules-trans311` | Trans 311.03 | - |
| 2 | `wi-rules-trans311` | Trans 311.08 > (3) | - |
| 3 | `wi-rules-trans311` | Trans 311.11 | - |
| 4 | `wi-rules-trans311` | Trans 311.06 | - |
| 5 | `wi-rules-trans311` | Trans 311.10 > (2) | - |

### `wi-gasper-fourth-amendment-private`

> What distinction did Wisconsin's State v. Gasper draw between government action and a private party's action under the Fourth Amendment?

Missed in top 5: State v. Gasper, 2026 WI 3 ¶22.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-case-2023ap2319` | Opinion of the Court > ¶23 | - |
| 2 | `wi-case-2023ap2319` | JUSTICE DALLET, concurring | - |
| 3 | `wi-case-2023ap2319` | Opinion of the Court > IV. CONCLUSION | - |
| 4 | `wi-case-2023ap2319` | JUSTICE HAGEDORN, concurring > C. PROTASIEWICZ > ¶95 | - |
| 5 | `wi-case-2023ap2319` | JUSTICE DALLET, concurring > ¶80 | - |

### `wi-madison-delayed-complaint`

> How does Madison, Wisconsin's police complaint policy handle a complaint filed long after the incident?

Missed in top 5: Madison Police Department, Professional Standards and Internal Affairs Complaint Investigation Procedure, item 4.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-policy-complaints` | (5) | - |
| 2 | `wi-policy-complaints` | (2) | - |
| 3 | `wi-stats-ch968-2023-24` | 968.02 | - |
| 4 | `wi-stats-ch968-2023-24` | 968.01 > (4) | - |
| 5 | `wi-policy-complaints` | (13) | - |

### `wi-madison-employee-rep`

> Can a Madison, Wisconsin police employee contact a representative for an internal complaint interview?

Missed in top 5: Madison Police Department, Professional Standards and Internal Affairs Complaint Investigation Steps in a Complaint Investigation, 3(b).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-policy-complaints` | (5) | - |
| 2 | `wi-employee-handbook` | STATE EMPLOYEE HANDBOOK > 13.1 | - |
| 3 | `wi-policy-complaints` | (13) | - |
| 4 | `wi-employee-handbook` | STATE EMPLOYEE HANDBOOK | - |
| 5 | `wi-policy-complaints` | (2) | - |

### `mn-dwi-motorboat-repeal`

> What happened to the former subdivision 1b in Minnesota's DWI statute?

Missed in top 5: Minn. Stat. § 169A.20 subd. 1b.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-stat-169a.24-2026` | Chapter 169A > 169A.24 > (3) | - |
| 2 | `mn-stat-169a.20-2026` | Chapter 169A > 169A.20 | - |
| 3 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (4) | - |
| 4 | `mn-stat-169a.24-2026` | Chapter 169A > 169A.24 > Subd. 2 | - |
| 5 | `mn-stat-169a.20-2026` | Chapter 169A > 169A.20 > (2) | - |

### `mn-minneapolis-ridicule`

> What does the approved Minneapolis, Minnesota camera policy say about showing a recording to make fun of someone?

Missed in top 5: Minneapolis Police Department, 4-223 II.B.1(b).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-policy-bwc` | (2) | - |
| 2 | `mn-policy-bwc` | (2) | - |
| 3 | `mn-stat-626.8473` | Chapter 626 > 626.8473 > (1) | - |
| 4 | `mn-stat-626.8473` | Chapter 626 > 626.8473 | - |
| 5 | `mn-rules-7502` | Chapter 7502 > 7502.0100 | - |

### `mn-minneapolis-complaint-recording`

> Does the approved Minneapolis, Minnesota camera policy cover taking a crime report over the phone?

Missed in top 5: Minneapolis Police Department, 4-223 III.E.2(d).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-policy-bwc` | (2) | - |
| 2 | `mn-case-slh` | mn-case-slh | - |
| 3 | `mn-policy-bwc` | mn-policy-bwc | - |
| 4 | `mn-stat-626.8473` | Chapter 626 > 626.8473 | - |
| 5 | `mn-case-slh` | mn-case-slh | - |

### `ia-records-ignorance`

> Can the defendant in an Iowa open-records enforcement case defend the violation by saying they did not know the law?

Missed in top 5: Iowa Code § 22.10 4.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-case-belin` | ia-case-belin | - |
| 2 | `ia-case-belin` | ia-case-belin | - |
| 3 | `ia-case-belin` | ia-case-belin | - |
| 4 | `ia-case-belin` | ia-case-belin | - |
| 5 | `ia-case-belin` | ia-case-belin | - |

### `ia-belin-implied-refusal`

> In Iowa's Belin v. Reynolds case, could a long delay amount to a refusal even without an express rejection?

Missed in top 5: Belin v. Reynolds, 22-0789 p. 14, II.B.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-case-belin` | ia-case-belin | - |
| 2 | `ia-case-belin` | ia-case-belin | - |
| 3 | `ia-case-belin` | ia-case-belin | - |
| 4 | `ia-case-belin` | ia-case-belin | - |
| 5 | `ia-case-belin` | ia-case-belin | - |

### `ia-belin-threshold`

> Under Belin v. Reynolds, once the Iowa plaintiffs show the defendants are covered by the act and the requested records are governmental, what else must they initially show?

Missed in top 5: Belin v. Reynolds, 22-0789 p. 13, II.B.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-case-belin` | ia-case-belin | - |
| 2 | `ia-case-belin` | ia-case-belin | - |
| 3 | `ia-case-belin` | ia-case-belin | - |
| 4 | `ia-case-belin` | ia-case-belin | - |
| 5 | `ia-case-belin` | ia-case-belin | - |

### `ia-dsm-create-record`

> Does Des Moines, Iowa's 2022 records policy require the city to make a record that does not already exist?

Missed in top 5: City of Des Moines, Policy 1.6 Charges for Search and Copies, policy p. 2.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-policy-records` | ia-policy-records | - |
| 2 | `ia-policy-records` | WESTERGAARD | - |
| 3 | `ia-policy-records` | WESTERGAARD | - |
| 4 | `ia-policy-records` | WESTERGAARD | - |
| 5 | `ia-policy-records` | ia-policy-records | - |

### `ia-dsm-electronic-format`

> What formats does Des Moines, Iowa's 2022 policy say records are generally provided in?

Missed in top 5: City of Des Moines, Policy 1.6 Charges for Search and Copies, policy p. 2.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-policy-records` | WESTERGAARD | - |
| 2 | `ia-policy-records` | WESTERGAARD | - |
| 3 | `ia-policy-records` | ia-policy-records | - |
| 4 | `ia-policy-records` | WESTERGAARD | - |
| 5 | `ia-policy-records` | WESTERGAARD | - |

### `il-stop-receipt`

> When the Illinois stop-receipt requirement applies, what identifying information and explanation must the officer include?

Missed in top 5: 725 ILCS 5/107-14 (b).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `il-stat-107-14` | il-stat-107-14 | - |
| 2 | `il-rules-1286` | 1286.350 | - |
| 3 | `il-rules-1286` | 1286.350 | - |
| 4 | `il-rules-1286` | 1286.350 | - |
| 5 | `il-rules-1286` | 1286.350 | - |

### `il-pepitone-tailoring`

> Did the Illinois Supreme Court in People v. Pepitone say that rational-basis review requires a statute to be narrowly tailored?

Missed in top 5: People v. Pepitone, 2018 IL 122034 ¶30.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `il-case-pepitone` | ¶ 17 | - |
| 2 | `il-case-pepitone` | il-case-pepitone | - |
| 3 | `il-case-pepitone` | ¶ 12 | - |
| 4 | `il-case-legoo` | ¶ 44 | - |
| 5 | `il-case-pepitone` | ¶ 15 | - |

### `il-pepitone-facial-challenge`

> What interest did the Illinois Supreme Court link to the public park restriction when it rejected the facial challenge in People v. Pepitone?

Missed in top 5: People v. Pepitone, 2018 IL 122034 ¶31.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `il-case-pepitone` | ¶ 14 | - |
| 2 | `il-case-pepitone` | ¶ 1 | - |
| 3 | `il-case-pepitone` | il-case-pepitone | - |
| 4 | `il-case-pepitone` | ¶ 20 | - |
| 5 | `il-case-legoo` | ¶ 32 | - |
