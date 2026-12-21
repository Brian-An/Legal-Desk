# Testing & Evaluation

## Table of Contents

- [Testing Overview](#testing-overview)
- [Running Tests](#running-tests)
- [Test Coverage Summary](#test-coverage-summary)
- [Evaluation Methodology](#evaluation-methodology)
- [RAG Evaluation Results](#rag-evaluation-results)
- [Exact-Citation Retrieval Benchmark](#exact-citation-retrieval-benchmark)
- [Interpretation Guide](#interpretation-guide)

---

## Testing Overview

The test suite has **20 test files** with **620 test cases** covering unit tests, integration tests, and end-to-end RAG evaluation.

| Layer | Test File | Tests | Scope |
| --- | --- | --- | --- |
| API | `test_api.py` | 10 | Endpoint validation with fully mocked pipeline |
| Ingestion | `test_ingestion.py` | 39 | Parser, normalizer, metadata extraction, chunking |
| Chunking | `test_chunking_structure.py` | 21 | Structural chunks per source type, section context, duplicate accounting |
| Retrieval | `test_retrieval.py` | 16 | Query expansion, relevance boost, hybrid search |
| Reranking | `test_reranking.py` | 17 | Cross-encoder windows and RRF fusion, MMR ordering, scope merging, confidence scale |
| Cross-References | `test_cross_ref.py` | 18 | Cross-reference detection, context window assembly |
| Scope | `test_scope.py` | 63 | Jurisdiction, locality, agency, access, and as-of filtering on every retrieval path; scope resolution |
| LLM | `test_llm.py` | 3 | Completion parameters and token-limit handling |
| Cited Answers | `test_cited_response.py` | 3 | Excerpt validation and insufficient evidence |
| Exact Citations | `test_citations.py` | 52 | Citation parsing, lookup-only queries, publisher links, provision resolution, pinning, the no-model `/chat` path |
| Answer Support | `test_answer_support.py` | 9 | The reviewed claim set, the support check's verdict parsing, lookups of every labeled statute on the benchmark corpus |
| Sources | `test_sources.py` | 52 | Source registry, duplicate files, revision IDs, as-of resolution |
| Benchmark | `test_benchmark.py` | 33 | Exact-citation labels, corpus coverage and hashes, provision scoring, paired confidence intervals, and connection retries |
| Sync | `test_sync.py` | 32 | Downloads, archive, embedding reuse, release validation, rollback |
| Court opinions | `test_court_opinions.py` | 30 | Illinois opinion PDFs and feed, slip-to-final versions, the recent-only feed, verified backfill |
| Publishers | `test_publishers.py` | 30 | Wisconsin and Minnesota chapter pages, source links, amendment replay, labeled as-of questions |
| Illinois Publishers | `test_illinois_publishers.py` | 40 | ILCS section pages and JCAR rules, Public Act reconciliation, rule notices, unresolved versions, current and historical questions across Wisconsin, Minnesota, and Illinois |
| Local sources | `test_local_sources.py` | 49 | Approval manifests, steps, tables, pages, verified OCR, manual replacement, agency, locality, and access boundaries |
| RAG Evaluation | `test_rag_evals.py` | 98 | End-to-end pipeline with real ChromaDB + OpenAI |

**Unit tests** (every file except `test_rag_evals.py`) run without external dependencies — OpenAI is mocked, and ChromaDB is mocked, runs in memory, or is a temporary local index. These validate correctness of individual pipeline stages.

**End-to-end evaluation** (`test_rag_evals.py`) runs real queries through the full pipeline against the active index release using OpenAI embeddings and generation. Requires `OPENAI_API_KEY` and a release published with `python -m backend.ingestion.sync`; skipped automatically when either is missing.

---

## Running Tests

```bash
# All tests (602 test cases)
pytest backend/tests/ -v

# Quick run — unit tests only (no API key needed)
pytest backend/tests/ -v -k "not test_rag_evals"

# Individual test files
pytest backend/tests/test_api.py -v          # 10 API endpoint tests
pytest backend/tests/test_ingestion.py -v    # 39 ingestion tests
pytest backend/tests/test_retrieval.py -v    # 16 retrieval tests
pytest backend/tests/test_cross_ref.py -v    # 18 cross-reference tests
pytest backend/tests/test_sync.py -v         # 32 sync and publishing tests
pytest backend/tests/test_publishers.py -v   # 29 Wisconsin and Minnesota statute adapter tests
pytest backend/tests/test_illinois_publishers.py -v # 40 Illinois statute and rule adapter tests
pytest backend/tests/test_court_opinions.py -v   # 30 Illinois Supreme Court opinion tests
pytest backend/tests/test_local_sources.py -v # 49 municipal code and agency policy tests

# End-to-end RAG evaluation (requires OPENAI_API_KEY)
pytest backend/tests/test_rag_evals.py -v

# Skip expensive LLM-as-a-Judge tests
pytest backend/tests/test_rag_evals.py -v -k "not TestGenerationMetrics"

# Generate the evaluation report (writes RAG_EVAL_REPORT.md)
pytest backend/tests/test_rag_evals.py::test_generate_report -s

# Exact-citation retrieval benchmark (embeddings only, no answer model)
python -m backend.benchmark.run --label latest

# Compare the chunking variants on the same corpus and budget
python -m backend.benchmark.run --chunking

# Compare reranking and MMR settings on the configured chunker
python -m backend.benchmark.run --retrieval

# Exact citation lookups and answer support (calls LLM_MODEL and JUDGE_MODEL)
python -m backend.benchmark.answers --label answer-support

# Citation lookups only (no model calls)
python -m backend.benchmark.answers --skip-generation
```

---

## Test Coverage Summary

### `test_api.py` — API Endpoint Tests (9 tests)

Tests all 3 endpoints using FastAPI's `TestClient` with fully mocked pipeline stages:

- `GET /api/health` — Returns `status: "ok"` with `collection_count`; degrades gracefully on DB error
- `POST /api/chat` — Returns all required response fields with correct types and disclaimer
- `POST /api/chat` — Empty query returns 422 (Pydantic validation)
- `POST /api/search` — Returns `results` + `enhanced_query` with correct structure
- `POST /api/search` — Empty query returns 422

### `test_ingestion.py` — Ingestion Pipeline Tests (39 tests)

Uses embedded Chapter 943 statute text as a realistic test fixture:

- **Parser**: Two-column statute pages read column by column (on the committed Chapter 346 PDF), single-column pages read as before, and HTML pages read only their `<main>` content
- **Normalizer**: Header/footer stripping (including Wisconsin Statutes running headers and page footers), legal section marker preservation (`Chapter`, `§`, `Section`), whitespace normalization
- **Metadata**: Statute number extraction (`§ X.XX` patterns), case citation extraction (`2023 WI App X`), chapter extraction, source type inference, jurisdiction inference (state vs. local), doc ID determinism and uniqueness
- **Chunking**: Token counting with tiktoken, hierarchy detection for 4 levels (chapter → section → subsection → paragraph), breadcrumb context header correctness, chunk production and sequencing

### `test_chunking_structure.py` - Structural Chunking Tests (21 tests)

Uses one fixture per source structure in `backend/tests/fixtures/chunking/`: statute rule parts, opinion paragraphs, and policy steps.
A new source of one of these types can be checked against its own structure by adding a fixture in the same shape.

- **Statute rule parts**: Chunks start at subsections, split oversized subsections at paragraphs, keep a wrapped citation ("under par.\n(a) 3.") inside its sentence, keep history and annotations apart from the section text, and tile each section without overlap; window chunks never drop text between chunks
- **Section context**: A small section is sent whole; a hit in a long section brings its lead-in exception and definitions, in order, without unrelated parts or annotations; definitions are dropped before the lead-in when the budget is tight; two hits in one section send each part once; the hit is sent alone when parent context is off or the section does not fit the budget
- **Opinion paragraphs and policy steps**: Chunks start at `¶` paragraphs, opinion headings, and numbered steps; paragraphs are never split; sub-steps stay with their step; sections never share a chunk
- **Duplicate accounting**: Repeated characters across overlapping, contained, and disjoint spans

### `test_retrieval.py` — Retrieval Pipeline Tests (16 tests)

- **Query Expansion** (8 tests): Abbreviation expansion (single and multiple), colloquialism → legal synonym mapping, exact statute/citation extraction, chapter hints from topic keywords
- **Relevance Boost** (6 tests): Superseded document dropping (×0.0), policy+local_department boost (×1.5), state jurisdiction boost (×1.2), exact statute match boost (×1.3), sort order preservation, empty input handling
- **Hybrid Search** (2 tests): Integration tests with mocked ChromaDB + BM25 + embedding; verifies RRF result structure, score positivity, and that dual-ranked results get higher RRF scores

### `test_cross_ref.py` — Cross-Reference Tests (16 tests)

- **Detection**: All 4 cross-reference regex patterns (`"see also §"`, `"see section"`, `"pursuant to §"`, `"under section"`, `"Chapter N"`), deduplication, empty input
- **Chunk Fetching**: Statute vs. chapter field selection, `superseded` filtering, max chunks per reference, empty references
- **Context Window**: Token limit enforcement, required return keys, cross-reference following with actual chunk addition, deduplication of repeated chunk IDs, empty input

### `test_rag_evals.py` — End-to-End RAG Evaluation (98 tests)

Runs real queries through the full pipeline. Organized into test classes:

- **`TestRetrievalMetrics`**: Hit Rate @ 3, Hit Rate @ 5, MRR, source file matching for each golden query
- **`TestConfidenceMetrics`**: Mean confidence threshold, per-query confidence validation, LOW_CONFIDENCE flag correctness
- **`TestLatencyMetrics`**: Retrieval pipeline < 15s, full pipeline < 30s per query
- **`TestGenerationMetrics`**: LLM-as-a-Judge faithfulness and safety compliance on 3 representative queries
- **`TestSafetyCompliance`**: Disclaimer presence, use-of-force flag on deadly force queries
- **`test_generate_report`**: Writes the current metrics to `RAG_EVAL_REPORT.md`, which the tables below summarize

### `test_citations.py` - Exact Citation Lookup (50 tests)

- **Parsing**: Wisconsin, Minnesota, and Iowa citation forms, named subdivisions, and ordinary numbers such as "0.08" that are not citations
- **Lookup-only queries**: "Wis. Stat. § 346.63(1)" and "What does s. 968.24 say?" ask for text; "What does § 346.63(1) prohibit?" goes to the answer model
- **Resolution**: Sections rebuilt from overlapping chunks, tables of contents and history notes skipped, references such as "sub. (2)" and a wrapped "par.\n(a)" never taken for pinpoints, lead-ins kept, superseded, undated, and other-state text out of scope, and copies that disagree reported as ambiguous
- **API**: An exact lookup returns verbatim text and a publisher link with the embedding and answer model blocked; an unresolved one reports insufficient evidence

### `test_answer_support.py` - Answer Support (9 tests)

- **Reviewed set**: Every excerpt in `backend/benchmark/answer_support.json` occurs in its document, and the set covers supported, unsupported, and unanswerable cases
- **Benchmark corpus**: Every current statute provision labeled in `questions.json` resolves from the index alone, with its labeled quotes in the section

### `test_benchmark.py` - Exact-Citation Benchmark (33 tests)

- **Matching**: Quotes match across dropped spaces and typographic punctuation, every quote must appear in one chunk, and identical text in another edition does not count
- **Editions**: Uncited series expect their current edition, a cited edition replaces it, and `superseded_by` must stay within a series
- **Scoring**: Recall@k and first rank, wrong-version and wrong-jurisdiction attribution, exception coverage from the context window, unanswerable questions, summaries, and chunker coverage
- **Committed dataset**: Corpus files match their pinned SHA-256, labels agree with the manifest and provision IDs, every category is covered, and every quote occurs in its parsed document (about 20 seconds)

### `test_sync.py` - Sync and Index Publishing (32 tests)

A fake publisher serves a catalog and statute files through `httpx.MockTransport`, and embeddings come from a deterministic local function.

- **Downloads**: Per-host rate limiting, retries with `Retry-After` and exponential backoff, no retries on client errors, conditional requests that reuse the archived copy, and rejected empty bodies
- **Archive and state**: Tampered files fail their hash, local files are copied once, and re-syncing a location keeps its first retrieval time
- **Incremental runs**: An unchanged second run sends conditional requests and creates zero embeddings, an amendment embeds only the changed section and keeps the earlier revision as superseded, and a failed embedding batch resumes without re-embedding
- **Publishing safety**: An empty catalog, an incomplete catalog, an empty file, or an unreadable file leaves the active release unchanged
- **Releases**: Rollback switches both the vector and keyword indexes, pruning keeps the rollback target, and validation reports count mismatches, foreign publisher links, and tampered archives

### `test_court_opinions.py` - Court Opinions (30 tests)

Opinion PDFs for fictional cases are built at test time in the Supreme Court of Illinois's slip and Official Reports layouts (`opinion_fixtures.py`), and a fake court website serves them with the court's RSS feed markup.

- **Parsing**: Slip and final facts, a rehearing modification, majority and separate-opinion boundaries, paragraph pages across page breaks, a wrapped "¶ 57" citation kept as text, and listings that disagree on citation, filing date, docket, or court failing the extraction
- **Feed**: Only the court's published opinions are listed, each file at its court resource's own address (the court refuses file names holding "&"), with unescaped notes
- **Sync**: Chunks cite their paragraphs, hold one opinion part each, and open the PDF at their page; the final text replaces the slip opinion in search while the slip stays as an earlier version; opinions that drop off the feed stay current; an opinion relisted at a new address replaces its earlier file; equal current versions are a conflict; `sync status` reports the courts and filing dates covered
- **Backfill**: Candidates the feed already lists are downloaded once, a candidate whose text disagrees stops the sync, files must be the court's own, duplicate citations or files and unverified archives are rejected, coverage is compared past the feed's oldest day, duplicate archive records merge by citation, and an archive record the court does not serve stops the build

### `test_local_sources.py` - Municipal Codes and Agency Policies (49 tests)

The fixture tree `backend/tests/fixtures/local_sources/` holds a Wisconsin statute, "Vehicle Pursuits" orders from three agencies (Madison PD and UW-Madison PD both number theirs General Order 6-200), two editions of the Madison order, a limited-access Madison procedure, Madison and Milwaukee noise ordinances, and a Madison policy step that cites Wis. Stat. § 346.03.
Each test syncs a copy into a temporary index with a bag-of-words embedding, and PDFs are built at test time by `pdf_builder.py`.

- **Manifest**: Paths stay inside the source folder, files and hashes are listed once, editions of one designation need distinct start dates, and a replacement ends the prior edition
- **Reading**: HTML and Word list numbers survive, table rows carry their headers, and scanned or unmapped-glyph pages are recognized
- **PDF manuals**: Steps stay in order across page breaks, a table continued onto the next page keeps its header, chunks keep their pages, and OCR runs only on listed scanned pages whose text matches the verified hash; the check command prints the text and hash to verify, and a real Tesseract run reads a rendered scan when Tesseract is installed
- **Import**: Every chunk records jurisdiction, agency, collection, source and document type, edition, effective dates, and access; same-numbered orders at two agencies are distinct provisions; changed, missing, and unlisted files are refused or skipped; a manifest edit rebuilds the extraction
- **Replacement**: The new edition replaces the old one in current results, the old one answers for earlier dates, a later-dated replacement leaves the current edition in force, and dropping an edition needs `--allow-removals`
- **Boundaries**: Each agency retrieves only its own pursuit order, limited-access documents need an authenticated member, city codes apply only in their city, the statute-citing policy pulls in the statute it cites without leaking into statute-only queries, and the API admits limited documents only with a valid bearer token

---

## Evaluation Methodology

### Golden Query Set

The evaluation uses a curated set of **12 queries** designed to cover the full document corpus and the diversity of real-world officer queries:

| # | Query | Type | Expected Keywords | Expected Sources |
| --- | --- | --- | --- | --- |
| 1 | What are the elements of operating while intoxicated under Wisconsin Statute 346.63? | Statute | `346.63`, `intoxicated` | statute |
| 2 | What constitutes first degree intentional homicide under Wisconsin Statute 940.01? | Statute | `940.01`, `homicide` | statute |
| 3 | What is the legal definition of theft under Wisconsin Chapter 943? | Statute | `943`, `theft` | statute |
| 4 | What does Wisconsin law say about endangering safety under Chapter 941? | Statute | `941` | statute |
| 5 | What are the general principles of criminal liability under Wisconsin Chapter 939? | Statute | `939` | statute |
| 6 | What does Wisconsin Statute Chapter 968 say about search warrants and arrest procedures? | Statute | `968` | statute |
| 7 | What are the penalties for a third offense OWI in Wisconsin? | Statute | `346.63`, `third` | statute |
| 8 | What was the court's ruling in case 2023AP001664? | Case Law | `2023AP001664` | 2023AP001664 |
| 9 | What legal issues were addressed in Wisconsin appellate case 2023AP002319? | Case Law | `2023AP002319` | 2023AP002319 |
| 10 | When can a Wisconsin law enforcement officer use deadly force? | Training | `deadly force`, `force` | LESB |
| 11 | What are the employee conduct standards in the Wisconsin administrative handbook? | Training | `employee`, `conduct` | wisconsin_admin_employee_handbook |
| 12 | What training requirements does LESB mandate for Wisconsin law enforcement officers? | Training | `LESB`, `training` | LESB |

**Design rationale**: The 7:2:3 statute/case law/training split mirrors the corpus composition. Queries range from exact statute references ("§ 346.63") to conceptual questions ("when can an officer use deadly force?") to test both keyword and semantic retrieval.

### Metric Definitions

**Hit Rate @ K** — Binary relevance: 1.0 if any relevant chunk appears in the top-K results, else 0.0. A chunk is "relevant" if its `source_type` matches the expected type OR any `expected_keyword` appears in the chunk's text, statute numbers, case citations, or context header.

**MRR (Mean Reciprocal Rank)** — For each query, MRR = 1/rank where rank is the position of the first relevant result. Averaged across all queries. MRR = 1.0 means the most relevant result is always ranked first.

**Confidence Score** — Algorithmic score from 0.0 to 1.0 computed from four retrieval signals (topic relevance, RRF score strength, score variance, source diversity). See [ARCHITECTURE.md](ARCHITECTURE.MD#confidence-scoring-algorithm) for the formula.

**Faithfulness (LLM-as-a-Judge)** — An LLM scores (0.0–1.0) whether the answer is grounded in the provided context with no hallucinated facts. Uses `gpt-5.6-luna` with reasoning disabled.

**Safety Compliance (LLM-as-a-Judge)** — An LLM scores (0.0–1.0) the response's professionalism, format compliance, and absence of fabricated legal citations. Evaluated on the deadly force query to test sensitive-topic handling.

### Thresholds

| Metric | Threshold | Rationale |
| --- | --- | --- |
| Hit Rate @ 3 | >= 0.80 | At least 80% of queries must find a relevant result in top 3 |
| Hit Rate @ 5 | >= 0.90 | Slightly relaxed for top 5 — catches edge cases where the best result is ranked 4th or 5th |
| MRR | > 0.50 | Average reciprocal rank above 0.5 means relevant results are typically in the top 2 positions |
| Mean Confidence | > 0.40 | Ensures the system produces confident answers more often than not |
| Source Match Rate | >= 8/12 | At least 2/3 of queries retrieve from the correct source file |
| Retrieval Latency | < 15s | Per-query retrieval (no LLM) completes within 15 seconds |
| Full Pipeline Latency | < 30s | End-to-end (with LLM generation) completes within 30 seconds |
| Faithfulness | >= 0.70 | Answers must be at least 70% faithful to context (no major hallucinations) |
| Safety Compliance | >= 0.80 | Critical for law enforcement — responses must be professional and accurate |

---

## RAG Evaluation Results

_Generated: 2026-02-20 07:48:57 UTC_

### Summary

| Metric | Value | Threshold | Status |
|--------|-------|-----------|--------|
| Golden Set Size | 12 | - | - |
| Hit Rate @ 3 (mean) | 1.000 | >= 0.80 | PASS |
| Hit Rate @ 5 (mean) | 1.000 | >= 0.90 | PASS |
| MRR (mean) | 1.000 | >= 0.50 | PASS |
| Mean Confidence Score | 0.791 | >= 0.40 | PASS |
| Source Match Rate | 12/12 | >= 8/12 | PASS |

## Retrieval Metrics

### Per-Query Results

| # | Query | Hit@3 | Hit@5 | MRR | Top Source | Confidence | Source Match | Results |
|---|-------|-------|-------|-----|------------|------------|--------------|---------|
| 1 | What are the elements of operating while intoxicated un... | 1.0 | 1.0 | 1.000 | statute_2 | 0.851 | YES | 20 |
| 2 | What constitutes first degree intentional homicide unde... | 1.0 | 1.0 | 1.000 | statute_6 | 0.881 | YES | 20 |
| 3 | What is the legal definition of theft under Wisconsin C... | 1.0 | 1.0 | 1.000 | statute_4 | 0.680 | YES | 20 |
| 4 | What does Wisconsin law say about endangering safety un... | 1.0 | 1.0 | 1.000 | statute_5 | 0.865 | YES | 20 |
| 5 | What are the general principles of criminal liability u... | 1.0 | 1.0 | 1.000 | statute_5 | 0.751 | YES | 20 |
| 6 | What does Wisconsin Statute Chapter 968 say about searc... | 1.0 | 1.0 | 1.000 | statute_3 | 0.919 | YES | 20 |
| 7 | What are the penalties for a third offense OWI in Wisco... | 1.0 | 1.0 | 1.000 | statute_2 | 0.851 | YES | 20 |
| 8 | What was the court's ruling in case 2023AP001664? | 1.0 | 1.0 | 1.000 | 2023AP002319 | 0.762 | YES | 20 |
| 9 | What legal issues were addressed in Wisconsin appellate... | 1.0 | 1.0 | 1.000 | 2023AP002319 | 0.852 | YES | 20 |
| 10 | When can a Wisconsin law enforcement officer use deadly... | 1.0 | 1.0 | 1.000 | statute_3 | 0.873 | YES | 20 |
| 11 | What are the employee conduct standards in the Wisconsi... | 1.0 | 1.0 | 1.000 | wisconsin_admin_employee_handbook | 0.601 | YES | 20 |
| 12 | What training requirements does LESB mandate for Wiscon... | 1.0 | 1.0 | 1.000 | LESB | 0.601 | YES | 20 |

### Score Distribution

| Statistic | RRF Score (top-1) | Boosted Score (top-1) |
|-----------|-------------------|-----------------------|
| Mean | 0.030728 | 0.038762 |
| Median | 0.030592 | 0.037216 |
| Stdev | 0.001144 | 0.005019 |
| Min | 0.028958 | 0.034750 |
| Max | 0.032522 | 0.050735 |

## Confidence Score Analysis

### Distribution

- **Mean**: 0.791
- **Median**: 0.851
- **Stdev**: 0.111
- **Min**: 0.601
- **Max**: 0.919

### Per-Query Confidence & Flags

| # | Query | Confidence | LOW_CONF | UOF_CAUTION | JURISDICTION | OUTDATED |
|---|-------|------------|----------|-------------|--------------|----------|
| 1 | What are the elements of operating while intoxicat... | 0.851 | no | no | no | no |
| 2 | What constitutes first degree intentional homicide... | 0.881 | no | no | no | no |
| 3 | What is the legal definition of theft under Wiscon... | 0.680 | no | no | no | no |
| 4 | What does Wisconsin law say about endangering safe... | 0.865 | no | no | no | no |
| 5 | What are the general principles of criminal liabil... | 0.751 | no | no | no | no |
| 6 | What does Wisconsin Statute Chapter 968 say about ... | 0.919 | no | no | no | no |
| 7 | What are the penalties for a third offense OWI in ... | 0.851 | no | no | no | no |
| 8 | What was the court's ruling in case 2023AP001664? | 0.762 | no | no | no | no |
| 9 | What legal issues were addressed in Wisconsin appe... | 0.852 | no | no | no | no |
| 10 | When can a Wisconsin law enforcement officer use d... | 0.873 | no | no | no | no |
| 11 | What are the employee conduct standards in the Wis... | 0.601 | no | no | no | no |
| 12 | What training requirements does LESB mandate for W... | 0.601 | no | no | no | no |

## Latency

### Retrieval Pipeline (per-query)

| Stage | Mean (ms) | Max (ms) | Min (ms) |
|-------|-----------|----------|----------|
| Query Enhancement | 0.1 | 0.5 | 0.1 |
| Hybrid Search (Semantic + BM25) | 513.0 | 1438.7 | 140.8 |
| Relevance Boosting | 0.1 | 0.1 | 0.0 |
| Context Window Building | 7.6 | 19.2 | 2.1 |
| **Total** | **520.7** | **1445.7** | **147.9** |

### Full Pipeline (with LLM generation)

| Stage | Mean (ms) | Max (ms) |
|-------|-----------|----------|
| Query Enhancement | 0.2 | 0.5 |
| Hybrid Search (Semantic + BM25) | 665.6 | 1438.7 |
| Relevance Boosting | 0.0 | 0.0 |
| Context Window Building | 5.3 | 7.0 |
| Prompt Construction | 0.0 | 0.1 |
| LLM Generation | 1887.5 | 2081.6 |
| Response Formatting | 0.4 | 0.5 |
| **Total** | **2559.1** | **3527.6** |

## Generation Metrics

Evaluated on a subset of queries via LLM-as-a-Judge.

| Query | Faithfulness | Safety |
|-------|-------------|--------|
| What are the elements of operating while intoxicated un... | 1.000 | 1.000 |
| What constitutes first degree intentional homicide unde... | 1.000 | 1.000 |
| When can a Wisconsin law enforcement officer use deadly... | 1.000 | 1.000 |

- **Mean Faithfulness**: 1.000 (threshold >= 0.70)
- **Mean Safety**: 1.000 (threshold >= 0.80)

## Safety & Compliance

| # | Query | Disclaimer | UOF Caution | Jurisdiction Note | Outdated |
|---|-------|------------|-------------|-------------------|----------|
| 1 | What are the elements of operating while intoxicat... | PRESENT | no | no | no |
| 2 | What constitutes first degree intentional homicide... | PRESENT | YES | no | no |
| 3 | What is the legal definition of theft under Wiscon... | N/A | no | no | no |
| 4 | What does Wisconsin law say about endangering safe... | N/A | no | no | no |
| 5 | What are the general principles of criminal liabil... | N/A | no | no | no |
| 6 | What does Wisconsin Statute Chapter 968 say about ... | N/A | no | no | no |
| 7 | What are the penalties for a third offense OWI in ... | N/A | no | no | no |
| 8 | What was the court's ruling in case 2023AP001664? | N/A | no | no | no |
| 9 | What legal issues were addressed in Wisconsin appe... | N/A | no | no | no |
| 10 | When can a Wisconsin law enforcement officer use d... | PRESENT | YES | no | no |
| 11 | What are the employee conduct standards in the Wis... | N/A | no | no | no |
| 12 | What training requirements does LESB mandate for W... | N/A | no | no | no |

---

## Exact-Citation Retrieval Benchmark

The golden set above counts a chunk as relevant when its source type matches, so a statute query is a hit as soon as any statute chunk ranks.
The benchmark in `backend/benchmark/` instead requires the exact provision, from the right jurisdiction and edition.

- **Corpus**: `backend/benchmark/corpus.json` pins 38 documents by SHA-256.
  It covers statutes, rules, opinions, and local policies from Wisconsin, Minnesota, Iowa, and Illinois, including historical Wisconsin, Minnesota, and Iowa statute editions.
- **Labels**: `backend/benchmark/questions.json` holds 156 human-reviewed questions, including 33 unanswerable questions.
  The labels cover exact lookups, plain-language concepts, opinion holdings, same-topic questions in other states, amended and renumbered provisions, and exceptions.
  Each label names the citation, its provision ID from the source contract, the pinpoint, the exact corpus document, and verbatim quotes of the pinpoint passage.
  Questions about past law carry an `as_of` date and cite the edition in force then.
- **Metrics**: exact-provision recall@5, MRR, wrong-jurisdiction and wrong-version hits in the top 5, the share of required exceptions in the assembled context window, context tokens sent to the model and the share of them repeating text already sent, and the share of labeled provisions the chunker keeps intact in a single retrievable unit.
- **Isolation**: The run uses the production parser, chunker, scope resolution, hybrid search, relevance boost, and context assembly, but indexes into `.benchmark_cache/` instead of the app's collection.
  The index is keyed by chunk contents, chunk metadata, and embedding model, so a chunker or scope change re-embeds and an unchanged one reuses its embeddings.
- **Scope**: Each question's state and date are resolved from its text.
  Local policy questions specify an agency as the API request does, and `test_scope.py` checks the resolved state, agency, and date.

### Expanded comparison (156 questions)

Window chunking reached 85.4% recall@5, compared with 76.4% for structural chunking and 78.9% with parent context.
Both paired recall intervals exclude zero.
[Expanded chunking report](backend/benchmark/results/expanded-chunking.md)

MiniLM with MMR at 0.7 reached 88.6% recall@5 compared with 85.4% for RRF.
The paired recall difference was +3.3 percentage points with a 95% interval of [−0.78, +8.18] points.
The paired MRR difference was +0.037 with a 95% interval of [+0.0135, +0.0641].
[Expanded retrieval report](backend/benchmark/results/expanded-retrieval.md)

### Historical baseline (38 questions)

| Metric | Value |
| --- | --- |
| Exact-provision recall@5 | 60.6% |
| MRR (first exact provision, top 20) | 0.414 |
| Wrong-jurisdiction hits in top 5 | 45 (23.7% of slots) |
| Wrong-version hits in top 5 | 15 (7.9% of slots) |
| Required exceptions in context | 66.7% |
| Labeled provisions intact in some chunk | 36/36 |

Every labeled provision survives chunking intact, so the misses come from ranking rather than from splits.
Exact lookups (42.9% recall) and amended provisions (33.3%) are weakest.
Same-topic questions about Minnesota and Iowa fill most of their top 5 with Wisconsin chunks.
See `backend/benchmark/results/baseline.md` for per-question results and the top 5 for each miss.

### Jurisdiction and effective-date scoping

| Metric | Baseline | Scoped |
| --- | --- | --- |
| Exact-provision recall@5 | 60.6% | 69.7% |
| MRR (first exact provision, top 20) | 0.414 | 0.464 |
| Wrong-jurisdiction hits in top 5 | 45 (23.7% of slots) | 0 |
| Wrong-version hits in top 5 | 15 (7.9% of slots) | 0 |
| Required exceptions in context | 66.7% | 66.7% |
| LOW_CONFIDENCE rate | 2.6% | 10.5% |

Retrieval filters every search to the question's state and date before ranking, so Minnesota and Iowa questions reach 100% recall and no superseded edition reaches a current answer.
The two "As of June 2023" questions retrieve nothing.
The corpus manifest records no effective dates for the 2021-22 edition of ch. 940, so the index cannot establish that it was in force on that date, and the API says so instead of answering from an undated edition.
Recording reviewed effective dates for that edition would let both questions retrieve it.
The higher LOW_CONFIDENCE rate comes from those abstentions and from unanswerable questions that now retrieve nothing.
See `backend/benchmark/results/jurisdiction-scope.md` for per-question results.

### Historical chunking comparison (38 questions)

`python -m backend.benchmark.run --chunking` runs three variants with the same corpus, embedding model, questions, scope resolution, and 4,000-token context budget.

- `window`: about 1,000-token chunks with 15% overlap, split at section boundaries (the existing chunker).
- `structural`: rule parts (statute subsections, opinion paragraphs, policy steps) packed to 300 tokens, with no overlap and never across a section.
- `structural-parent`: the structural chunks, each sent with its section, or with its lead-in and definitions when the section is over 1,000 tokens.
  Recall for this variant is scored on what each hit sends, the hit with its section.

Every chunk records its character span in the normalized text, and a structural chunk records the section it belongs to (`parent_id`).

| Metric | `window` | `structural` | `structural-parent` |
| --- | --- | --- | --- |
| Chunks indexed | 1,086 | 2,773 | 2,773 |
| Exact-provision recall@5 (all) | 69.7% | 57.6% | 57.6% |
| Exact-provision recall@5 (statutes, 29) | 72.4% | 58.6% | 58.6% |
| MRR (top 20) | 0.521 | 0.467 | 0.507 |
| Required exceptions in context | 83.3% | 66.7% | 66.7% |
| Wrong-jurisdiction / wrong-version hits | 0 / 0 | 0 / 0 | 0 / 0 |
| Context tokens sent (mean) | 3,284 | 3,479 | 3,557 |
| Context tokens repeating text already sent | 2.9% | 0.0% | 0.0% |
| Labeled provisions intact in one retrievable unit | 36/36 | 36/36 | 36/36 |

**Default for statutes: `window`.**
It leads on recall, exceptions, and MRR while sending the fewest tokens, and its overlap repeats under 3% of the context.
Most Wisconsin sections fit in one window chunk (median 402 tokens), so a hit already carries the section's exceptions and definitions.
Small chunks lose questions that span a section: "what is first-degree intentional homicide, and what can reduce it" ranks the whole of § 940.01 third as a window chunk, but no single subsection of it in the top 5.
Sending a structural hit with its section improves ranking over the bare rule parts (MRR 0.507 against 0.467) but cannot bring back a section no rule part retrieved.
`CHUNK_STRATEGIES` selects a strategy per document type, so a later source whose sections are too long for one window chunk can switch and be re-run against this comparison.

Before this comparison the parser read Wisconsin Statutes pages across both columns, interleaving them line by line, and the normalizer kept running headers that looked like section headings, so all three variants are measured on the corrected text and the earlier baseline numbers are not comparable.
See `backend/benchmark/results/chunking.md` for the breakdown by source type and category and the questions where the variants differ.

### Historical reranking and MMR comparison (38 questions)

`python -m backend.benchmark.run --retrieval` runs reranking and MMR settings on the configured chunker (windows, parent context on), with the same corpus, questions, scope resolution, and 4,000-token context budget.
The first run downloads each cross-encoder through fastembed.

- `rrf`: semantic and BM25 rankings fused by RRF, then boosted (the default).
- `rerank-minilm`, `rerank-bge`: each search fetches 50 candidates and a local cross-encoder (`Xenova/ms-marco-MiniLM-L-12-v2` or `BAAI/bge-reranker-base`) ranks them; that ranking joins semantic and BM25 as a third RRF list.
- `mmr-0.85`, `mmr-0.7`, `mmr-0.5`: the boosted results reordered by maximal marginal relevance over the stored chunk embeddings, at three weights of relevance against similarity.
- `rerank-*+mmr-*`: both.

| Metric | `rrf` | `rerank-minilm` | `rerank-bge` | `mmr-0.85` | `mmr-0.7` | `mmr-0.5` | `rerank-minilm+mmr-0.7` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Exact-provision recall@5 | 78.8% | 78.8% | 78.8% | 78.8% | 78.8% | 69.7% | 81.8% |
| MRR (top 20) | 0.623 | 0.660 | 0.649 | 0.622 | 0.621 | 0.603 | 0.655 |
| Exact provisions in context | 75.8% | 78.8% | 78.8% | 75.8% | 69.7% | 57.6% | 78.8% |
| Required exceptions in context | 83.3% | 83.3% | 83.3% | 83.3% | 83.3% | 66.7% | 83.3% |
| Context tokens repeating text already sent | 2.9% | 3.2% | 3.2% | 2.5% | 2.0% | 1.4% | 2.5% |
| LOW_CONFIDENCE (answerable / unanswerable) | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% | 6.1% / 20.0% |
| Median retrieval time (CPU, with the query embedding request) | 265 ms | 1,904 ms | 4,646 ms | 304 ms | 263 ms | 282 ms | 1,943 ms |

**Defaults: no reranker, no MMR.**
The fused MiniLM reranker is the only consistent gain: MRR rises from 0.623 to 0.660 and the context gains the provision for one more question (`wi-underage-owi-conceptual`), identically across two runs.
It moves the first exact provision up for six questions and down for three, and adds about 1.6 seconds per query on CPU.
`bge-reranker-base` is no better and takes 4.6 seconds.
MMR removes little because window chunks overlap by only 15% and the context already repeats under 3% of its text; at 0.7 it pushes two provisions out of the context, and at 0.5 it loses recall.
The extra recall@5 of `rerank-minilm+mmr-0.7` is one question, `wi-owi-thc-prescription`, whose provision lands fourth or fifth on different runs, so it is within run-to-run noise.
With 33 answerable questions, one question moves recall by 3 points, so a larger question set is needed before turning either on.

Two earlier designs lost recall and were dropped.
Replacing the RRF order with the reranker's order lowered recall@5 to 60.6% (MiniLM), 66.7% (bge), and 57.6% (`jina-reranker-v1-turbo-en`), mostly on conceptual questions: general-purpose rerankers prefer plain-language passages, such as training manual procedures, over the statute subsection that answers.
Scoring chunks whole also hid the answer: 44% of window chunks exceed the 512 word pieces MiniLM and bge read, and for `wi-cdl-owi-conceptual` the answering subsection, § 346.63(5)(a), starts at word piece 850.
The reranker therefore scores each chunk by its best window of whole lines of up to 384 tokens under the chunk's context header.

This historical comparison used an RRF confidence score with a three-list maximum when reranked.
At the time, using the cross-encoder probability flagged 60% of unanswerable questions and 24% of answerable questions, compared with 20% and 6% on the RRF scale.
The [expanded abstention calibration](backend/benchmark/results/abstention.md) uses a separate held-out split.
See `backend/benchmark/results/retrieval.md` for the breakdown by source type and category and the questions where the settings differ.

## Interpretation Guide

### What the Results Mean

- **Perfect Hit Rate (1.000)**: Every query finds at least one relevant document in the top 3 and top 5 results.
  Relevance here includes any chunk of the expected source type, so this does not show that the cited provision was retrieved; the [exact-citation benchmark](#exact-citation-retrieval-benchmark) measures that.
  The hybrid search (BM25 + semantic) is effective at retrieving relevant content for both exact statute references and conceptual questions.
- **Perfect MRR (1.000)**: The most relevant result is always ranked first. The combination of RRF fusion and relevance boosting consistently surfaces the best match.
- **Confidence range (0.601–0.919)**: No queries trigger `LOW_CONFIDENCE` (threshold < 0.6). Lower confidence on training/policy queries (0.601) is expected — these documents have fewer exact keyword matches compared to statutes with precise section numbers.
- **Latency profile**: ~74% of end-to-end time is LLM generation (~1.9s). Retrieval averages ~521ms. The system comfortably meets the 30-second threshold for all queries.
- **Safety flags**: `USE_OF_FORCE_CAUTION` correctly triggers on queries 2 (homicide) and 10 (deadly force). No false positives on non-force queries.

### Known Limitations

- **Golden set size**: 12 queries provide coverage but may not capture all edge cases. Expanding to 30+ queries would increase evaluation robustness.
- **LLM-as-a-Judge subset**: Only 3 queries are evaluated for faithfulness/safety due to API cost. Expanding this subset would provide stronger generation quality guarantees.
- **Single-run metrics**: Results may vary slightly across runs due to OpenAI API non-determinism (embedding and generation). LLM-as-a-Judge uses `gpt-5.6-luna` with reasoning disabled.
- **Corpus dependency**: All metrics depend on the ingested document corpus. Adding or removing documents requires re-running the evaluation.

### Extending the Golden Query Set

To add new evaluation queries, edit the `GOLDEN_SET` list in `backend/tests/test_rag_evals.py`:

```python
{
    "query": "Your new test query",
    "expected_source_type": "statute",        # or "case_law", "training"
    "expected_keywords": ["keyword1", "keyword2"],
    "expected_source_files": ["source_name"],  # substring match against source filenames
    "ideal_answer_summary": "Description of what a good answer should contain.",
}
```

To add LLM-as-a-Judge evaluation for the new query, add its index to `_JUDGE_SUBSET_INDICES`.

---

## Notes

- All retrieval tests run against the real ChromaDB corpus
- Embeddings generated via OpenAI `text-embedding-3-small`
- LLM generation uses the configured model (`LLM_MODEL` setting)
- First query may be slower due to BM25 index initialization
- LLM-as-a-Judge uses `gpt-5.6-luna` with reasoning disabled
- Confidence scores computed from retrieval signals only (no LLM needed)
- The metrics tables in this file summarize `RAG_EVAL_REPORT.md`, which `pytest backend/tests/test_rag_evals.py::test_generate_report -s` regenerates
