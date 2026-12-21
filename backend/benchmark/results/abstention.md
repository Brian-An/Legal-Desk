# Reranker abstention on the expanded benchmark

Model `Xenova/ms-marco-MiniLM-L-12-v2` on `exact-citation-expanded` with 156 questions, 50 candidates per search, and MMR lambda 1.0.
Embedding model `text-embedding-3-small`, context budget 4,000 tokens, and index fingerprint `80a94116ee69c802`.
Scored 150 generation-eligible questions, excluding 0 citation-only lookups and 6 questions with empty contexts.
The score is the highest reranker probability among the retained hits across retrieval scopes.
A question is flagged when its score is strictly below the threshold.

The deterministic split uses seed 26 and holds out half the primary source series and half the unanswerable question IDs, rounding down.
Questions with the same primary source series, including historical editions, stay in one split.
The calibration split selects from thresholds 0.00 to 1.00 in steps of 0.01, maximizing unanswerable questions flagged within a 10% cap on answerable questions flagged.
Ties favor fewer answerable questions flagged, then the lower threshold.

| Split | Threshold | Answerable flagged | Unanswerable flagged |
| --- | ---: | ---: | ---: |
| Calibration | 0.10 | 5/55 (9.1%) | 6/15 (40.0%) |
| Held out | 0.10 | 1/66 (1.5%) | 6/14 (42.9%) |

![Held-out curve of unanswerable versus answerable questions flagged](abstention.png)

Rates are specific to this model, corpus, and retrieval configuration.
