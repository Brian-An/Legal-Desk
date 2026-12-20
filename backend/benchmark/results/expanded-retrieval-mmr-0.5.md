# Exact-Citation Retrieval Benchmark: expanded-retrieval-mmr-0.5

Benchmark run 2026-12-20T20:54:20+00:00. Reproduce with `python -m backend.benchmark.run --retrieval --label expanded-retrieval`.
Corpus `exact-citation-expanded`: 38 documents, 1336 chunks (median 441 tokens), jurisdictions us-ia, us-ia-des-moines, us-il, us-il-chicago, us-mn, us-mn-minneapolis, us-wi, us-wi-madison.
Chunking variant `mmr-0.5`: RRF order, MMR at lambda 0.5.
Embeddings `text-embedding-3-small`, index `44f5c23903c6f409`, context budget 4,000 tokens.
No answer model is called.

## Summary

| Metric | Value |
| --- | --- |
| Exact-provision recall@5 | 81.3% |
| Questions with every provision in top 5 | 81.3% |
| MRR (first exact provision, top 20) | 0.681 |
| Exact provisions in context | 81.3% |
| Wrong-jurisdiction hits in top 5 | 0 (0.0% of slots) |
| Wrong-version hits in top 5 | 0 (0.0% of slots) |
| Required exceptions in context | 75.0% |
| Questions with every exception in context | 75.0% |
| LOW_CONFIDENCE rate (all questions) | 3.8% |
| LOW_CONFIDENCE rate (answerable / unanswerable) | 1.6% / 12.1% |
| Context tokens sent to the model (mean / max) | 3,507 / 3,999 |
| Context tokens repeating text already sent | 2.2% |
| Labeled provisions intact in one retrievable unit | 128/128 |
| Median retrieval time, with the query embedding request | 283 ms |

## By Category

| Category | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE | Context tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exact_lookup | 18 | 88.9% | 88.9% | 0.788 | 0 | 0 | - | 0.0% | 3,738 |
| conceptual | 74 | 83.8% | 83.8% | 0.692 | 0 | 0 | - | 0.0% | 3,673 |
| cross_state | 9 | 77.8% | 77.8% | 0.720 | 0 | 0 | - | 0.0% | 3,696 |
| amended | 15 | 60.0% | 60.0% | 0.578 | 0 | 0 | 100.0% | 13.3% | 2,831 |
| exception | 7 | 85.7% | 85.7% | 0.468 | 0 | 0 | 71.4% | 0.0% | 3,482 |
| unanswerable | 33 | - | - | - | 0 | 0 | - | 12.1% | 3,271 |

## By Source Type

Answerable questions, by the source type of their labeled provisions.

| Source type | Questions | Recall@5 | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE | Context tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| case_law | 19 | 68.4% | 68.4% | 0.393 | 0 | 0 | - | 0.0% | 3,708 |
| policy | 23 | 82.6% | 82.6% | 0.630 | 0 | 0 | 100.0% | 0.0% | 3,718 |
| rule | 20 | 95.0% | 95.0% | 0.907 | 0 | 0 | - | 0.0% | 3,664 |
| statute | 59 | 81.4% | 81.4% | 0.721 | 0 | 0 | 71.4% | 3.4% | 3,438 |
| training | 2 | 50.0% | 50.0% | 0.583 | 0 | 0 | - | 0.0% | 3,571 |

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
| `wi-parties-conceptual` | conceptual | 100.0% | 5 | 0 | 0 | - | 0.84 |
| `wi-underage-owi-conceptual` | conceptual | 0.0% | 13 | 0 | 0 | - | 0.70 |
| `wi-cdl-owi-conceptual` | conceptual | 100.0% | 5 | 0 | 0 | - | 0.70 |
| `wi-lesb-annual-training` | conceptual | 0.0% | 6 | 0 | 0 | - | 0.60 |
| `wi-handbook-outside-employment` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.77 |
| `mn-dwi-169a.20` | cross_state | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `mn-dwi-commercial` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `mn-dwi-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `mn-murder-first-degree` | cross_state | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `mn-theft-acts` | cross_state | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `ia-owi-321j.2` | cross_state | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `ia-owi-third-offense` | cross_state | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `ia-murder-first-degree` | cross_state | 0.0% | 15 | 0 | 0 | - | 0.80 |
| `ia-theft-defined` | cross_state | 0.0% | 13 | 0 | 0 | - | 0.80 |
| `wi-battery-substantial-current` | amended | 100.0% | 1 | 0 | 0 | 100.0% | 0.70 |
| `wi-battery-simple-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `wi-battery-renumbered` | amended | 0.0% | 10 | 0 | 0 | - | 1.00 |
| `wi-elder-battery-current` | amended | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `wi-elder-battery-2023` | amended | 0.0% | - | 0 | 0 | - | 0.00 (low) |
| `mn-dwi-subd-1a-repealed` | amended | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `wi-owi-thc-prescription` | exception | 0.0% | 8 | 0 | 0 | 0.0% | 0.95 |
| `wi-homicide-mitigation` | exception | 100.0% | 5 | 0 | 0 | 100.0% | 0.70 |
| `wi-domestic-abuse-arrest` | exception | 100.0% | 5 | 0 | 0 | 100.0% | 1.00 |
| `wi-self-defense-provocation` | exception | 100.0% | 2 | 0 | 0 | 100.0% | 0.90 |
| `ia-owi-prescription` | exception | 100.0% | 1 | 0 | 0 | 0.0% | 1.00 |
| `wi-941.20-absent` | unanswerable | - | - | 0 | 0 | - | 1.00 |
| `wi-961.41-absent` | unanswerable | - | - | 0 | 0 | - | 0.89 |
| `wi-fishing-license-absent` | unanswerable | - | - | 0 | 0 | - | 0.86 |
| `mn-burglary-absent` | unanswerable | - | - | 0 | 0 | - | 0.80 |
| `wi-recklessness-awareness` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.87 |
| `wi-provocation-ordinary-person` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.68 |
| `wi-involuntary-intoxication` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `wi-spousal-coercion` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.90 |
| `wi-battery-specific-sections` | amended | 0.0% | - | 0 | 0 | - | 0.90 |
| `wi-battery-reckless-elder` | amended | 0.0% | 15 | 0 | 0 | - | 0.71 |
| `wi-trans-qualitative` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.60 |
| `wi-trans-quantitative` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-trans-equipment-approval` | conceptual | 0.0% | 7 | 0 | 0 | - | 0.71 |
| `wi-trans-program-applicability` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.99 |
| `wi-trans-permit-scope` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `wi-gasper-review-standard` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-gasper-fourth-amendment-private` | conceptual | 0.0% | 11 | 0 | 0 | - | 0.60 |
| `wi-gasper-disposition` | exact_lookup | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `wi-klos-review-of-findings` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.81 |
| `wi-klos-costs-deadline` | exact_lookup | 100.0% | 2 | 0 | 0 | - | 0.60 |
| `wi-madison-anonymous-complaints` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `wi-madison-delayed-complaint` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.72 |
| `wi-madison-category-c` | conceptual | 100.0% | 5 | 0 | 0 | - | 0.71 |
| `wi-madison-missed-witness` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.70 |
| `wi-madison-employee-rep` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.81 |
| `wi-madison-written-response` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.72 |
| `mn-breath-warrant-refusal` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-dwi-hazardous-2015` | amended | 100.0% | 3 | 0 | 0 | - | 0.92 |
| `mn-dwi-intoxicating-knowledge` | amended | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `mn-dwi-motorboat-repeal` | amended | 0.0% | 6 | 0 | 0 | - | 1.00 |
| `mn-bodycam-comment` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.81 |
| `mn-bodycam-policy-online` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `mn-bodycam-unauthorized-use` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-shoplifting-market-value` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `mn-rule-breath-course` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `mn-rule-breath-software` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.81 |
| `mn-rule-breath-operator-id` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.86 |
| `mn-rule-intoxilyzer-technology` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `mn-rule-0420-repeal` | amended | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `mn-slh-employment` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `mn-slh-expungement` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.60 |
| `mn-slh-disposition` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `mn-minneapolis-complaint-camera` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `mn-minneapolis-ridicule` | conceptual | 0.0% | 6 | 0 | 0 | - | 1.00 |
| `mn-minneapolis-camera-purpose` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `mn-minneapolis-complaint-recording` | conceptual | 0.0% | 17 | 0 | 0 | - | 0.81 |
| `ia-records-remote` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.80 |
| `ia-records-fast-request` | amended | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `ia-records-2021-estimate` | amended | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `ia-records-cost-challenge` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `ia-records-no-overhead` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `ia-records-veterans` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `ia-records-civil-initial-burden` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.95 |
| `ia-records-ignorance` | conceptual | 0.0% | 20 | 0 | 0 | - | 0.70 |
| `ia-rule-device-certifier` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `ia-rule-operator-designee` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `ia-rule-device-certification-frequency` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `ia-rule-approved-device-list` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `ia-rule-operator-manual` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `ia-belin-implied-refusal` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.61 |
| `ia-belin-threshold` | conceptual | 0.0% | 16 | 0 | 0 | - | 0.60 |
| `ia-belin-remand` | exact_lookup | 100.0% | 4 | 0 | 0 | - | 0.60 |
| `ia-belin-constitutional-dismissal` | conceptual | 0.0% | 8 | 0 | 0 | - | 0.60 |
| `ia-dsm-create-record` | conceptual | 0.0% | 8 | 0 | 0 | - | 0.70 |
| `ia-dsm-authorize-estimate` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `ia-dsm-electronic-format` | conceptual | 0.0% | 6 | 0 | 0 | - | 0.70 |
| `ia-dsm-post-export-check` | conceptual | 100.0% | 5 | 0 | 0 | - | 0.81 |
| `ia-dsm-email-custodian` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `ia-dsm-courtesy-copy` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `il-dui-nondriving-control` | conceptual | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `il-dui-per-se-breath` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `il-dui-combined-influence` | conceptual | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `il-stop-nearby` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.80 |
| `il-stop-receipt` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.81 |
| `il-dui-pay-evaluation` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.95 |
| `il-dui-panel-supervision` | conceptual | 100.0% | 1 | 0 | 0 | - | 1.00 |
| `il-rules-license-term` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-rules-license-lapsed` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.71 |
| `il-rules-breath-precision` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-rules-rbt-approval` | amended | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-rules-nhtsa-removal` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `il-pepitone-tailoring` | conceptual | 100.0% | 4 | 0 | 0 | - | 0.70 |
| `il-pepitone-facial-challenge` | conceptual | 0.0% | 20 | 0 | 0 | - | 0.70 |
| `il-legoo-park-exception` | conceptual | 100.0% | 5 | 0 | 0 | - | 0.60 |
| `il-legoo-plain-meaning` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.70 |
| `il-legoo-as-applied` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.70 |
| `il-chicago-bwc-disclosure` | conceptual | 100.0% | 2 | 0 | 0 | - | 0.60 |
| `il-chicago-bwc-minimum-flag` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `il-chicago-bwc-complaint-flag` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.61 |
| `il-chicago-bwc-annual-report` | exact_lookup | 100.0% | 1 | 0 | 0 | - | 0.61 |
| `il-chicago-bwc-regular-retention` | conceptual | 100.0% | 3 | 0 | 0 | - | 0.60 |
| `il-chicago-bwc-proceeding-exception` | conceptual | 100.0% | 1 | 0 | 0 | - | 0.60 |
| `wi-madison-complaint-90-days` | exception | 100.0% | 4 | 0 | 0 | 100.0% | 0.70 |
| `il-stop-receipt-screening` | exception | 100.0% | 1 | 0 | 0 | 100.0% | 0.81 |
| `wi-milwaukee-complaint-deadline` | unanswerable | - | - | 0 | 0 | - | 0.72 |
| `wi-complaint-actual-queue` | unanswerable | - | - | 0 | 0 | - | 0.71 |
| `wi-gasper-remand-result` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `wi-trans-311-device-inventory` | unanswerable | - | - | 0 | 0 | - | 0.61 |
| `wi-rule-ems-renewal` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `wi-tort-notice-of-claim` | unanswerable | - | - | 0 | 0 | - | 0.89 |
| `wi-historical-traffic-1998` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |
| `wi-appeal-filing-fee` | unanswerable | - | - | 0 | 0 | - | 0.84 |
| `mn-st-paul-camera-retention` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `mn-minneapolis-camera-inventory` | unanswerable | - | - | 0 | 0 | - | 0.70 |
| `mn-slh-post-ruling-records` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `mn-noise-st-paul` | unanswerable | - | - | 0 | 0 | - | 0.86 |
| `mn-dwi-1965` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |
| `mn-mnsc-small-claims-cap` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `mn-fishing-nonresident-penalty` | unanswerable | - | - | 0 | 0 | - | 0.80 |
| `ia-cedar-rapids-requests` | unanswerable | - | - | 0 | 0 | - | 0.70 |
| `ia-belin-remand-outcome` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `ia-breath-calibration-log` | unanswerable | - | - | 0 | 0 | - | 0.81 |
| `ia-records-2026-response-time` | unanswerable | - | - | 0 | 0 | - | 0.70 |
| `ia-21-open-meetings-notice` | unanswerable | - | - | 0 | 0 | - | 0.80 |
| `ia-714.2-value-threshold` | unanswerable | - | - | 0 | 0 | - | 0.80 |
| `ia-owi-1988` | unanswerable | - | - | 0 | 0 | - | 0.00 (low) |
| `il-evanston-bwc-retention` | unanswerable | - | - | 0 | 0 | - | 0.70 |
| `il-chicago-flag-count` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `il-chicago-discipline-bwc` | unanswerable | - | - | 0 | 0 | - | 0.89 |
| `il-foia-5-ilcs-140-3` | unanswerable | - | - | 0 | 0 | - | 0.60 |
| `il-juvenile-records-access` | unanswerable | - | - | 0 | 0 | - | 0.81 |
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
| 3 | `wi-case-2023ap1664` | 2023AP001664 | - |
| 4 | `wi-case-2023ap1664` | 2023AP001664 | - |
| 5 | `wi-case-2023ap2319` | JUSTICE DALLET, concurring | - |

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
| 4 | `wi-rules-trans311` | Trans 311.03 | - |
| 5 | `wi-stats-ch346-2023-24` | SUBCHAPTER XIII > 346.94 > (22) > (b) | - |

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

### `ia-murder-first-degree`

> How does Iowa define murder in the first degree?

Missed in top 5: Iowa Code § 707.2(1)(a).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-case-belin` | ia-case-belin | - |
| 2 | `ia-rules-661-157` | ia-rules-661-157 | - |
| 3 | `ia-stat-22.10` | 22.10 | - |
| 4 | `ia-case-belin` | ia-case-belin | - |
| 5 | `ia-case-belin` | ia-case-belin | - |

### `ia-theft-defined`

> How does Iowa law define theft?

Missed in top 5: Iowa Code § 714.1(1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-stat-22.10` | 22.10 | - |
| 2 | `ia-rules-661-157` | ia-rules-661-157 | - |
| 3 | `ia-case-belin` | ia-case-belin | - |
| 4 | `ia-case-belin` | ia-case-belin | - |
| 5 | `ia-stat-22.3` | 22.3 | - |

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
| 4 | `wi-lesb-manual-2025` | POLICY & PROCEDURE | - |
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

### `ia-owi-prescription`

> Can a person in Iowa be convicted of OWI for driving under the influence of a prescribed medication?

Exceptions missing from context: Iowa Code § 321J.2(11)(a).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-code-321j.2-2026` | 321J.2 | Iowa Code § 321J.2(1)(a) |
| 2 | `ia-case-belin` | ia-case-belin | - |
| 3 | `ia-rules-661-157` | ia-rules-661-157 | - |
| 4 | `ia-code-321j.2-2026` | 321J.2 > (2) | - |
| 5 | `ia-stat-22.10` | 22.10 | - |

### `wi-battery-specific-sections`

> Which four sections does Wisconsin's renumbered general battery provision tell readers to check first?

Missed in top 5: Wis. Stat. § 940.60 (intro.).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER III > 940.66 | - |
| 2 | `wi-stats-ch939-2023-24` | SUBCHAPTER VI > 939.71 | - |
| 3 | `wi-stats-ch943-2023-24` | SUBCHAPTER III > 943.24 | - |
| 4 | `wi-stats-ch1-2023-24` | Chapter 961 > 1.12 > (5) | - |
| 5 | `wi-stats-ch968-2023-24` | 968.23 | - |

### `wi-battery-reckless-elder`

> In Wisconsin's reorganized elder-battery statute, what kind of disregard for the person's safety counts as recklessness?

Missed in top 5: Wis. Stat. § 940.66 (1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-stats-ch940-2023-24` | SUBCHAPTER II > 940.23 | - |
| 2 | `wi-stats-ch940-2023-24` | SUBCHAPTER II > 940.295 > (1) > (s) | - |
| 3 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.02 > (2) > (b) | - |
| 4 | `wi-stats-ch939-2023-24` | SUBCHAPTER V > 939.66 > (7) | - |
| 5 | `wi-stats-ch940-2023-24` | SUBCHAPTER I > 940.06 | - |

### `wi-trans-equipment-approval`

> Who signs off on the equipment used for evidentiary breath analysis under Wisconsin's rules?

Missed in top 5: Wis. Admin. Code Trans 311.04 (1).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-rules-trans311` | Trans 311.06 | - |
| 2 | `wi-stats-ch346-2023-24` | SUBCHAPTER X > 346.63 > Sub. (1) | - |
| 3 | `wi-rules-trans311` | Trans 311.10 | - |
| 4 | `wi-rules-trans311` | Trans 311.03 | - |
| 5 | `wi-rules-trans311` | Trans 311.06 | - |

### `wi-gasper-fourth-amendment-private`

> What distinction did Wisconsin's State v. Gasper draw between government action and a private party's action under the Fourth Amendment?

Missed in top 5: State v. Gasper, 2026 WI 3 ¶22.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `wi-case-2023ap2319` | Opinion of the Court | - |
| 2 | `wi-case-2023ap2319` | Opinion of the Court | - |
| 3 | `wi-case-2023ap2319` | JUSTICE CRAWFORD, concurring in part and dissenting in part | - |
| 4 | `wi-case-2023ap2319` | JUSTICE CRAWFORD, concurring in part and dissenting in part > III. THE PRIVATE S | - |
| 5 | `wi-case-2023ap2319` | JUSTICE DALLET, concurring | - |

### `mn-dwi-motorboat-repeal`

> What happened to the former subdivision 1b in Minnesota's DWI statute?

Missed in top 5: Minn. Stat. § 169A.20 subd. 1b.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-stat-169a.24-2026` | Chapter 169A > 169A.24 | - |
| 2 | `mn-stat-626.8473` | Chapter 626 > 626.8473 > (4) | - |
| 3 | `mn-rules-7502` | Chapter 7502 > 7502.0100 | - |
| 4 | `mn-stat-609.52-2026` | Chapter 609 > 609.52 > (1) | - |
| 5 | `mn-stat-609.185-2026` | Chapter 609 > 609.185 | - |

### `mn-minneapolis-ridicule`

> What does the approved Minneapolis, Minnesota camera policy say about showing a recording to make fun of someone?

Missed in top 5: Minneapolis Police Department, 4-223 II.B.1(b).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-policy-bwc` | mn-policy-bwc | - |
| 2 | `mn-stat-626.8473` | Chapter 626 > 626.8473 > (4) | - |
| 3 | `mn-rules-7502` | Chapter 7502 > 7502.0100 | - |
| 4 | `mn-stat-626.8473` | Chapter 626 > 626.8473 | - |
| 5 | `mn-policy-bwc` | mn-policy-bwc | - |

### `mn-minneapolis-complaint-recording`

> Does the approved Minneapolis, Minnesota camera policy cover taking a crime report over the phone?

Missed in top 5: Minneapolis Police Department, 4-223 III.E.2(d).

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `mn-policy-bwc` | mn-policy-bwc | - |
| 2 | `mn-stat-626.8473` | Chapter 626 > 626.8473 | - |
| 3 | `mn-case-slh` | mn-case-slh | - |
| 4 | `mn-stat-626.8473` | Chapter 626 > 626.8473 > (4) | - |
| 5 | `mn-policy-bwc` | mn-policy-bwc | - |

### `ia-records-ignorance`

> Can the defendant in an Iowa open-records enforcement case defend the violation by saying they did not know the law?

Missed in top 5: Iowa Code § 22.10 4.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-case-belin` | ia-case-belin | - |
| 2 | `ia-case-belin` | ia-case-belin | - |
| 3 | `ia-stat-22.10` | 22.10 | - |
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

### `ia-belin-constitutional-dismissal`

> Did the Iowa Supreme Court in Belin v. Reynolds require dismissal of the timeliness claims at the pleading stage over the Governor's constitutional concerns?

Missed in top 5: Belin v. Reynolds, 22-0789 p. 23, II.B.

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
| 3 | `ia-case-belin` | ia-case-belin | - |
| 4 | `ia-policy-records` | WESTERGAARD | - |
| 5 | `ia-policy-records` | WESTERGAARD | - |

### `ia-dsm-electronic-format`

> What formats does Des Moines, Iowa's 2022 policy say records are generally provided in?

Missed in top 5: City of Des Moines, Policy 1.6 Charges for Search and Copies, policy p. 2.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `ia-policy-records` | WESTERGAARD | - |
| 2 | `ia-case-belin` | ia-case-belin | - |
| 3 | `ia-policy-records` | ia-policy-records | - |
| 4 | `ia-policy-records` | WESTERGAARD | - |
| 5 | `ia-policy-records` | WESTERGAARD | - |

### `il-pepitone-facial-challenge`

> What interest did the Illinois Supreme Court link to the public park restriction when it rejected the facial challenge in People v. Pepitone?

Missed in top 5: People v. Pepitone, 2018 IL 122034 ¶31.

| Rank | Document | Header | Flags |
| --- | --- | --- | --- |
| 1 | `il-case-pepitone` | il-case-pepitone | - |
| 2 | `il-case-legoo` | il-case-legoo | - |
| 3 | `il-case-pepitone` | il-case-pepitone | - |
| 4 | `il-case-pepitone` | il-case-pepitone | - |
| 5 | `il-case-pepitone` | il-case-pepitone | - |
