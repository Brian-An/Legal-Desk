# Wisconsin Law Enforcement RAG System

A Retrieval-Augmented Generation (RAG) application that enables Wisconsin law enforcement officers to query state statutes, case law, and department policies through a conversational chat interface.


# Demo Video ↓
[![Demo video](https://img.youtube.com/vi/1F9aKxEJcyU/maxresdefault.jpg)](https://youtu.be/1F9aKxEJcyU)

---

## Table of Contents

- [How It Works](#how-it-works)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Setup Instructions](#setup-instructions)
  - [1. Clone the Repository](#1-clone-the-repository)
  - [2. Configure Environment Variables](#2-configure-environment-variables)
  - [3. Install Backend Dependencies](#3-install-backend-dependencies)
  - [4. Install Frontend Dependencies](#4-install-frontend-dependencies)
  - [5. Ingest Legal Documents](#5-ingest-legal-documents)
  - [6. Start the Backend Server](#6-start-the-backend-server)
  - [7. Start the Frontend Dev Server](#7-start-the-frontend-dev-server)
- [Usage](#usage)
- [API Endpoints](#api-endpoints)
- [Running Tests](#running-tests)
- [Configuration Reference](#configuration-reference)
- [Key Metrics](#key-metrics)
- [Security](#security)
- [Documentation](#documentation)

---

## How It Works

1. **You ask a question** — Type a legal question or select a quick action (Miranda Rights, OWI Laws, Terry Stop, Use of Force).
2. **Query expansion** — The system expands law enforcement abbreviations (e.g., "OWI" → "Operating While Intoxicated") and maps informal terms to their legal equivalents.
3. **Hybrid retrieval** — Two search strategies run in parallel: keyword matching (BM25) finds exact statute references, while semantic search finds conceptually related passages. Results are fused via Reciprocal Rank Fusion.
4. **Context assembly** — Top-ranked chunks are assembled within a token budget, automatically following cross-references ("see also § 940.01") to pull in cited statutes.
5. **Answer generation** - GPT-6 Luna drafts an answer using numbered excerpts from the retrieved passages.
   The API resolves each citation to its original text and returns an evidence status, safety flags, and a disclaimer.

For the full technical architecture, pipeline diagrams, and design rationale, see [ARCHITECTURE.md](ARCHITECTURE.MD).

---

## Features

- **Hybrid Search** — Combines BM25 keyword search with semantic vector search via Reciprocal Rank Fusion for accurate statute number matching and conceptual query understanding.
- **Document-Type-Aware Chunking** — Separate hierarchy detection for statutes (Chapter → Section → Subsection), case law (Opinion → Section → ¶), and training documents (Header → Section → Item).
- **Cross-Reference Following** — Automatically follows citation chains ("see also §", "pursuant to §") within a token-budgeted context window.
- **Safety Guardrails** — Flags use-of-force queries with department-policy caveats, detects outdated sources, and notes jurisdiction mismatches. Mandatory legal disclaimer on every response.
- **Confidence Scoring** — Algorithmic 0.0–1.0 confidence score based on retrieval quality signals (topic relevance, RRF score strength, score variance, source diversity) — no extra LLM call required.
- **Query Expansion** — Expands 35 law enforcement abbreviations (OWI, OMVWI, DV, etc.) and maps 34 colloquial terms to their legal equivalents.
- **Responsive Chat UI** — Three-column layout with conversation sidebar, message stream with citation cards and confidence badges, and a source detail panel. Dark theme by default.

---

## Tech Stack

| Layer                | Technology                                         | Purpose                                        |
| -------------------- | -------------------------------------------------- | ---------------------------------------------- |
| **Backend**          | FastAPI, Python 3.11+                              | Async API server                               |
| **Vector Store**     | ChromaDB (persistent, cosine distance)             | Document embedding storage and semantic search |
| **LLM / Embeddings** | OpenAI (`gpt-6-luna`, `text-embedding-3-small`) | Response generation and document embedding     |
| **Keyword Search**   | rank-bm25                                          | BM25Okapi keyword ranking                      |
| **PDF Parsing**      | pdfplumber, python-docx, BeautifulSoup             | Multi-format document ingestion                |
| **Token Counting**   | tiktoken (`cl100k_base`)                           | Chunk sizing and context budget management     |
| **Frontend**         | Next.js 16, React 19, TypeScript 5                 | Chat interface                                 |
| **Styling**          | Tailwind CSS v4                                    | Responsive dark/light theming                  |
| **State Management** | Zustand                                            | Client-side conversation and UI state          |
| **Testing**          | pytest                                             | Unit, integration, and RAG evaluation tests    |

---

## Project Structure

```
├── backend/
│   ├── main.py                  # FastAPI entry point
│   ├── config.py                # Settings via pydantic_settings (.env)
│   ├── api/
│   │   ├── routes.py            # /api/chat, /api/search, /api/health
│   │   ├── models.py            # Pydantic request/response models
│   │   └── middleware.py        # CORS, request logging
│   ├── ingestion/
│   │   ├── sync.py              # Sync orchestrator + CLI (run, status, rollback)
│   │   ├── adapters.py          # Per-source discovery and extraction
│   │   ├── publishers/          # Wisconsin LRB, Minnesota Revisor, Illinois General Assembly, and Illinois courts adapters
│   │   ├── opinions.py          # Court opinion versions, parts, and paragraph chunks
│   │   ├── backfill.py          # Verified opinion backfill from CourtListener (CLI)
│   │   ├── certs/               # TLS intermediates that some publishers leave out of their handshake
│   │   ├── local_sources.py     # Approved municipal codes and agency policies + check CLI
│   │   ├── fetch.py             # Rate-limited, retrying, conditional downloads
│   │   ├── archive.py           # Content-addressed archive of original files
│   │   ├── state.py             # Resumable sync state and embedding cache (SQLite)
│   │   ├── extract.py           # Files to provision revisions and index chunks
│   │   ├── embeddings.py        # Embedding generation with reuse by text hash
│   │   ├── parser.py            # PDF/DOCX/HTML parsing
│   │   ├── chunking.py          # Document-type-aware hierarchical chunking
│   │   ├── metadata.py          # Legal metadata extraction (statutes, citations)
│   │   └── normalizer.py        # Header/footer stripping, whitespace normalization
│   ├── index/
│   │   ├── releases.py          # Staged releases, atomic activation, rollback, serving
│   │   └── validate.py          # Pre-publish checks (counts, citations, coverage)
│   ├── sources/
│   │   ├── models.py            # Source registry and versioned provision contract
│   │   ├── registry.py          # Registry loading, file hashing, duplicate merging
│   │   ├── registry.json        # Official and local source registry
│   │   └── backfill/            # Verified backfill candidates for court opinion sources
│   ├── retrieval/
│   │   ├── hybrid_search.py     # BM25 + semantic search with RRF fusion
│   │   ├── query_expand.py      # Abbreviation expansion, synonym mapping
│   │   ├── relevnace_boost.py   # Score multipliers (jurisdiction, source type)
│   │   ├── cross_ref.py         # Citation chain detection
│   │   └── context.py           # Token-budgeted context window assembly
│   ├── generation/
│   │   ├── llm.py               # OpenAI client (singleton)
│   │   ├── prompt.py            # System + user prompt construction
│   │   ├── formatter.py         # Confidence scoring, response assembly
│   │   └── safety.py            # Use-of-force, outdated, jurisdiction checks
│   ├── utils/
│   │   ├── abbreviations.py     # 35 law enforcement abbreviation mappings
│   │   └── legal_terms.py       # 34 colloquial-to-legal term mappings
│   ├── benchmark/               # Exact-citation retrieval benchmark (corpus, labels, runner)
│   └── tests/                   # 521 test cases (see TESTS.md)
├── data/
│   ├── statute/                 # Wisconsin statute PDFs
│   ├── case_law/                # Case law PDFs
│   └── training/                # Training/policy documents (LESB, handbook)
├── index/                      # Sync state, archived sources, and index releases (auto-generated)
├── frontend/
│   └── src/
│       ├── app/                 # Next.js App Router (layout, page, globals.css)
│       ├── components/          # Chat, input, layout, common UI components
│       ├── hooks/               # useChat, useHealth, useMediaQuery, useScrollToBottom
│       ├── lib/                 # API client, types, utilities, constants
│       └── store/               # Zustand stores (chatStore, uiStore)
├── ARCHITECTURE.MD              # System architecture documentation
├── TESTS.MD                     # Testing methodology and metrics
├── requirements.txt             # Python dependencies
└── .env.example                 # Environment variable template
```

---

## Prerequisites

- **Python 3.11+** — Backend runtime
- **Node.js 18+** and **npm** — Frontend toolchain
- **OpenAI API Key** — Required for embeddings and LLM generation

---

## Setup Instructions

### 1. Clone the Repository

```bash
git clone https://github.com/Brian-An/Wisconsin-Law-RAG-Chat.git
cd Wisconsin-Law-RAG-Chat
```

### 2. Configure Environment Variables

Copy the example file and add your OpenAI API key:

```bash
cp .env.example .env
```

Edit `.env` and replace the placeholder:

```dotenv
# Required
OPENAI_API_KEY=sk-your-actual-api-key-here

# Optional — defaults shown
LLM_MODEL=gpt-6-luna
LLM_REASONING_EFFORT=low
LLM_MAX_COMPLETION_TOKENS=1536
LLM_TEMPERATURE=0.3
EMBEDDING_MODEL=text-embedding-3-small
API_HOST=0.0.0.0
API_PORT=8000
CORS_ORIGINS=["http://localhost:3000"]
```

### 3. Install Backend Dependencies

Create a virtual environment (recommended) and install packages:

```bash
python -m venv venv
source venv/bin/activate    # macOS/Linux
# venv\Scripts\activate     # Windows

pip install -r requirements.txt
```

### 4. Install Frontend Dependencies

```bash
cd frontend
npm install
cd ..
```

### 5. Ingest Legal Documents

Place your legal documents in the appropriate `data/` subdirectories:

| Directory        | Document Type             | Examples                                            |
| ---------------- | ------------------------- | --------------------------------------------------- |
| `data/statute/`  | Wisconsin statute PDFs    | `statue_1.pdf` through `statue_5.pdf`               |
| `data/case_law/` | Case law PDFs             | `2023AP001664.pdf`, etc.                            |
| `data/training/` | Training/policy documents | `LESB.pdf`, `wisconsin_admin_employee_handbook.pdf` |

Each folder is a local source in `backend/sources/registry.json`, which sets its jurisdiction and collection.
Sync the registered sources and publish a searchable index:

```bash
python -m backend.ingestion.sync
```

This will:

1. Discover each registered source's files and archive the originals under `index/archive/`, keyed by SHA-256
2. Parse, normalize, and chunk files it has not seen before, recording each file as a provision revision
3. Embed only chunk text it has not embedded before with the configured model
4. Stage the vector and keyword indexes together as a new release under `index/releases/`
5. Validate the release (counts, citation links, covered units, nothing silently dropped) and only then make it active

Rerun it whenever documents change.
An unchanged run makes no embedding calls and keeps the active release, and a run that fails partway resumes from its cached downloads, extractions, and embeddings.
If validation fails, the previous release stays active.

```bash
python -m backend.ingestion.sync run --source local-wi-statutes   # sync one source
python -m backend.ingestion.sync run --allow-removals             # publish even if provisions disappeared
python -m backend.ingestion.sync status                           # show the active release
python -m backend.ingestion.sync rollback                         # reactivate the previous release
```

#### Official statute pilot

The registry also lists official publishers, synced by adapters in `backend/ingestion/publishers/`:

| Source | Chapters | Edition |
| --- | --- | --- |
| `wi-statutes` (Wisconsin Legislative Reference Bureau) | 346 rules of the road, 968 commencement of criminal proceedings | 2023-24, current through December 4, 2026 |
| `mn-statutes` (Minnesota Revisor of Statutes) | 169A driving while impaired, 626 criminal procedure; peace officers | 2026 (no current-through date stated) |
| `il-statutes` (Illinois General Assembly) | 625 ILCS 5/Ch. 11 Art. V driving under the influence, 725 ILCS 5/Art. 107 arrest, 725 ILCS 5/Art. 108 search and seizure | Updated as Public Acts change each section; reconciled with Acts effective after October 30, 2026 |
| `il-admin-code` (Joint Committee on Administrative Rules) | 20 Ill. Adm. Code 1286 breath, blood, and urine testing, 20 Ill. Adm. Code 1720 police training | Updated weekly; each section dated by its Illinois Register notice |

```bash
python -m backend.ingestion.sync run --source wi-statutes --source mn-statutes --source il-statutes
```

Each chapter is one HTML page, and each section on it becomes a provision revision that links to the section and to its subsections (`.../document/statutes/346.63(1)(a)` in Wisconsin, `#stat.169A.20.1` in Minnesota).
The Wisconsin chapter PDFs are archived beside the HTML, and sections holding statutory forms, which the HTML cannot lay out, also link to the PDF.
Effective dates come only from the publishers' own notes on text that takes effect later; other sections keep an unknown effective date.
To change the pilot, edit `coverage.units` in the registry, and update `coverage.edition` and `coverage.current_through` when the publisher moves to a new edition (the sync logs a warning when they disagree).

Illinois serves each section as its own page, so a covered unit names an ILCS heading, e.g. `625 ILCS 5/Ch. 11 Art. V`, or a JCAR Part, e.g. `20 Ill. Adm. Code 1286`.
A statute's source note lists the Public Acts that changed it, and the text took effect when the last of them did.
The General Assembly compiles amendments before they take effect, so a section listing an Act effective after `coverage.current_through` is reconciled with that Act: the Act's underlined and struck text must match the section, and its struck text is archived as the prior provision.
A rule section's source note names its Illinois Register notice, which must appear in the Part's SOURCE line; a section without a note dates from the Part's adoption.
Versions that do not reconcile, emergency rules, and notices the Part does not list are kept without dates or chunks, so they never answer as current law.
The Act or Part a section is read with is archived in the release beside it.

#### Illinois Supreme Court opinions

The `il-supreme-court` source reads published opinions of the Supreme Court of Illinois from the court's RSS feed, which lists its latest 100 opinions with each one's citation, filing date, Slip or Final status, and PDF.
Appellate Court opinions and Rule 23 orders are not covered.

```bash
python -m backend.ingestion.sync run --source il-supreme-court
python -m backend.ingestion.sync status    # opinion_coverage: courts, opinion count, first and last filing dates
```

Each opinion is one provision, keyed by its public domain citation (`us-il:court_opinions:2026_il_132018`), and each version of its text is a revision.
The court replaces an opinion's PDF in place when the final text is published in the Illinois Official Reports, so the next sync keeps the slip opinion as an earlier version and indexes the final text as current; a modification upon denial of rehearing is recorded the same way.
The citation, docket, filing date, status, and modification date are read from the PDF and checked against the feed, so a mislabeled file fails the sync.
Chunks hold whole numbered paragraphs of either the majority or one separate opinion, never both, and cite them with a link that opens the PDF at the paragraph's page: "People v. Smith, 2026 IL 132018, ¶¶ 3-7".
Because the feed lists only recent opinions, an opinion that drops off it stays current (`"discovery": "recent"` in the registry).

Older opinions can be added from a CourtListener backfill, which the source reads from its `backfill` path in the registry.
CourtListener only finds them: its listing must include every opinion the court's feed lists over the dates both cover, and each candidate is still downloaded from the court and checked against its listing before it is published.
To build the backfill (it needs a [CourtListener API token](https://www.courtlistener.com/profile/api/)):

```bash
COURTLISTENER_API_TOKEN=... python -m backend.ingestion.backfill il-supreme-court --start 2024-01-01 --end 2024-12-31
```

`--end` must reach into the dates the court's feed lists, so the archive can be compared with it; the command writes nothing if the archive misses an opinion there, disagrees on a filing date, or names no court file for a candidate.
It writes `backend/sources/backfill/il-supreme-court.json`; then set `"backfill"` to that path and `coverage.since` to `--start` in the registry, and sync.

#### Municipal codes and department policies

A local `municipal_code` or `agency_policy` source is read through an approval manifest, so only documents a person has approved are indexed, with the facts that person confirmed.
Register the source with its jurisdiction, its agency for a department's own policies, its default access, and its manifest:

```json
{
  "source_id": "madison-pd-policies",
  "kind": "local",
  "publisher": "Madison Police Department",
  "jurisdiction": "us-wi-madison",
  "collection": "agency_policy",
  "agency": "madison-pd",
  "local_path": "data/policies/madison-pd",
  "manifest": "manifest.json",
  "access": "agency",
  "formats": ["pdf", "html", "docx", "text"],
  "coverage": { "description": "Madison Police Department general orders and procedures." },
  "update_signals": [{ "kind": "manual" }]
}
```

A city's ordinances use `"collection": "municipal_code"`, the city's jurisdiction code (`us-wi-madison`), and no agency.
The manifest in the source folder lists each approved edition:

```json
{
  "schema_version": 1,
  "documents": [
    {
      "file": "general-order-6-200-rev4.pdf",
      "sha256": "9faa7b4b99b7...",
      "designation": "General Order 6-200",
      "title": "Vehicle Pursuits",
      "document_type": "general-order",
      "version": "Rev. 4",
      "publication_date": "2024-02-15",
      "effective_start": "2024-03-01",
      "access": "public",
      "ocr_pages": []
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `file`, `sha256` | The approved file and the SHA-256 of its exact bytes (`shasum -a 256 FILE`). A file whose bytes change fails the sync until a new edition is listed. |
| `designation` | What the document is cited by, the same in every edition. Editions with the same designation are one provision. |
| `title`, `document_type`, `version` | How citations name the document, e.g. "Madison Police Department General Order 6-200, Vehicle Pursuits (Rev. 4)". |
| `citation` | Optional; defaults to the publisher and designation. |
| `publication_date`, `effective_start`, `effective_end` | Dates the document states. Leave out any it does not state; it stays unknown and is never guessed. |
| `access` | `public`, or `agency` for documents only the agency's own members may retrieve. Defaults to the source's `access`. |
| `ocr_pages` | Scanned PDF pages whose OCR text a person verified (see below). |

Files in the folder that the manifest does not list are skipped with a warning.

To replace a manual, add the new edition's file and entry with its `effective_start`, and keep the prior edition's file (for example under `superseded/`) and its entry.
The prior edition then ends on the date the new one takes effect, so it leaves current-policy answers but still answers questions about earlier dates.
A sync that would drop an edition from the active release fails validation unless you pass `--allow-removals`.

Extraction keeps numbered and lettered steps with their numbers, writes every table row with its column headers (including rows a PDF table carries onto the next page without repeating its header), and records the PDF pages each chunk came from.
OCR runs only on PDF pages with no usable text layer, such as scans, and only when the page is listed in `ocr_pages` with the hash of text a person verified.
The check command finds those pages, runs Tesseract on them, and prints their text with the entry to add after you compare it with the page:

```bash
python -m backend.ingestion.local_sources check madison-pd-policies
```

It also reports missing or changed files and files the manifest does not list.
OCR needs the `tesseract` command (`brew install tesseract` or `apt install tesseract-ocr`).

At query time a municipal code applies only when the request's `jurisdiction` names its city, and an agency's documents apply only when the request's `agency` names that agency.
Documents with `agency` access also need a bearer token for that agency (see [Configuration Reference](#configuration-reference)).

### 6. Start the Backend Server

From the **repository root** (not inside `backend/`):

```bash
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`. You can verify with:

```bash
curl http://localhost:8000/api/health
```

Expected response:

```json
{
  "status": "ok",
  "document_count": <number_of_indexed_chunks>
}
```

### 7. Start the Frontend Dev Server

In a separate terminal:

```bash
cd frontend
npm run dev
```

Open **http://localhost:3000** in your browser.

---

## Usage

### Chat Interface

1. Open the app at `http://localhost:3000`
2. Type a legal question in the chat input or select a **quick action** (Miranda Rights, OWI Laws, Terry Stop, Use of Force)
3. The system will retrieve relevant legal sources, generate a response with citations, and display:
   - The answer with a **confidence badge** (High / Medium / Low)
   - **Citation cards** showing source documents with relevance scores
   - **Safety flag banners** when applicable (use-of-force caution, outdated sources, jurisdiction notes)
   - A mandatory **legal disclaimer**
4. Click any citation card to expand the **source panel** with full document details
5. Use the **sidebar** to manage conversation history (grouped by date, persisted to localStorage)

## API Endpoints

| Method | Endpoint      | Description                                                                |
| ------ | ------------- | -------------------------------------------------------------------------- |
| `POST` | `/api/chat`   | Full RAG pipeline — returns answer, sources, confidence, flags, disclaimer |
| `POST` | `/api/search` | Retrieval only (no LLM) — returns ranked chunks for debugging              |
| `GET`  | `/api/health` | ChromaDB connectivity check and document count                             |

### POST `/api/chat`

**Request:**

```json
{
  "query": "What constitutes first degree homicide in Wisconsin?",
  "session_id": "optional-uuid"
}
```

Optional scope fields: `jurisdiction` (`us-wi`, or `us-wi-madison` to include that city's municipal code), `as_of` (a date), and `agency` (whose own policies apply).
Send `Authorization: Bearer <token>` to authenticate as a member of an agency.
The token's agency becomes the default `agency` and admits that agency's limited-access documents.
An unknown token gets HTTP 401, and a request without one sees public documents only.

**Response:**

```json
{
  "answer": "Under Wisconsin Statute § 940.01, first degree intentional homicide...",
  "sources": [
    {
      "title": "statue_1",
      "source_file": "data/statues/statue_1.pdf",
      "source_type": "statute",
      "context_header": "Chapter 940 > § 940.01",
      "statute_numbers": "940.01",
      "confidence_score": 0.038
    }
  ],
  "confidence_score": 0.87,
  "flags": {
    "LOW_CONFIDENCE": false,
    "OUTDATED_POSSIBLE": false,
    "JURISDICTION_NOTE": false,
    "USE_OF_FORCE_CAUTION": false
  },
  "disclaimer": "This system provides legal information, not formal legal advice. Always verify with current statutes."
}
```

A query that only asks for one cited provision, such as `"Wis. Stat. § 346.63(1)"` or `"What does s. 968.24 say?"`, is answered with the provision's verbatim text, without a query embedding or the answer model.
The response's `provision` field names the citation, the date it was resolved as in force on, and the publisher's pinpoint link, e.g. `https://docs.legis.wisconsin.gov/document/statutes/346.63(1)`.
A citation that is not indexed in scope returns `evidence_status: "insufficient"` with the reason.

### POST `/api/search`

**Request:**

```json
{
  "query": "§ 346.63 OWI",
  "top_k": 5
}
```

**Response:**

```json
{
  "results": [
    {
      "id": "abc123...",
      "document": "Chunk text...",
      "metadata": { "source_type": "statute", "statute_numbers": "346.63", ... },
      "rrf_score": 0.032,
      "boosted_score": 0.038
    }
  ]
}
```

---

## Running Tests

```bash
# All tests (521 test cases)
pytest backend/tests/ -v

# Quick run — unit tests only (no API key needed)
pytest backend/tests/ -v -k "not test_rag_evals"

# Individual test files
pytest backend/tests/test_api.py -v          # 10 API tests
pytest backend/tests/test_ingestion.py -v    # 39 ingestion tests
pytest backend/tests/test_retrieval.py -v    # 16 retrieval tests
pytest backend/tests/test_cross_ref.py -v    # 18 cross-reference tests
pytest backend/tests/test_sync.py -v         # 32 sync and publishing tests
pytest backend/tests/test_publishers.py -v   # 29 Wisconsin and Minnesota statute adapter tests
pytest backend/tests/test_illinois_publishers.py -v # 40 Illinois statute and rule adapter tests
pytest backend/tests/test_court_opinions.py -v   # 30 Illinois Supreme Court opinion tests
pytest backend/tests/test_local_sources.py -v # 49 municipal code and agency policy tests
pytest backend/tests/test_rag_evals.py -v    # 98 RAG evaluation tests (needs a published index)
```

### Exact-Citation Retrieval Benchmark

```bash
python -m backend.benchmark.run --label latest
```

Runs 156 human-reviewed questions, including 33 unanswerable questions, against a pinned corpus for Wisconsin, Minnesota, Iowa, and Illinois and writes `backend/benchmark/results/latest.md` and `.json`.
It scores exact-provision recall@5, wrong-jurisdiction and wrong-version hits, and whether the context includes required exceptions, without calling an answer model.
The first run for a given chunker embeds the corpus with `OPENAI_API_KEY`, and later runs reuse `.benchmark_cache/`.
The [expanded chunking comparison](backend/benchmark/results/expanded-chunking.md) and [expanded retrieval comparison](backend/benchmark/results/expanded-retrieval.md) use the 156-question corpus.
`python -m backend.benchmark.run --chunking --label expanded-chunking` compares window, rule-part, and rule-part-with-section chunking.
`python -m backend.benchmark.run --retrieval --label expanded-retrieval` compares cross-encoder reranking and MMR settings.

The [MiniLM abstention report](backend/benchmark/results/abstention.md) shows the threshold trade-off on held-out questions from the expanded set.
With MiniLM enabled, `/api/chat` skips the answer model below the calibrated cutoff and reports that it could not find an answer in the indexed sources.

```bash
RERANK_MODEL=Xenova/ms-marco-MiniLM-L-12-v2 python -m backend.benchmark.run --label minilm-scores
python -m backend.benchmark.abstention backend/benchmark/results/minilm-scores.json
```

Add `--plot <image.png>` to the second command to save the curve with Matplotlib installed.

Both comparisons report 95% bootstrap confidence intervals for recall and MRR, including paired changes from the first variant.
The bootstrap samples source series so that questions drawing on the same source and its editions stay together.
A paired interval that excludes zero indicates a difference at the nominal 5% level for that comparison.
Use `--corpus` and `--questions` with separate draft manifests during label review.
Add `--validate-only` to check hashes and quoted text without embedding or running retrieval.
Before committing benchmark labels, have a person review the source edition, pinpoint, quotes, required exceptions, and whether the fixed corpus supports each question.

### Exact Citations and Answer Support

```bash
python -m backend.benchmark.answers --label answer-support
```

Requests every labeled statute by citation alone with the embedding and answer model blocked, scores the support check (`JUDGE_MODEL`) against the manually reviewed claims in `backend/benchmark/answer_support.json`, and grades generated answers (`LLM_MODEL`) paragraph by paragraph against the excerpts they cite.
Results are in `backend/benchmark/results/answer-support.md`.

See [TESTS.md](TESTS.md) for detailed documentation on metrics, thresholds, and the golden query set.

---

## Configuration Reference

All settings are managed via environment variables loaded from `.env` through `pydantic_settings.BaseSettings`.

| Variable                 | Default                     | Description                                                |
| ------------------------ | --------------------------- | ---------------------------------------------------------- |
| `OPENAI_API_KEY`         | _(required)_                | OpenAI API key for embeddings and generation               |
| `LLM_MODEL`              | `gpt-6-luna`             | Model that writes the answer |
| `LLM_REASONING_EFFORT`   | `low`                       | Reasoning effort for Luna models                          |
| `LLM_MAX_COMPLETION_TOKENS` | `1536`                    | Per-answer cap on generated tokens, including reasoning   |
| `LLM_TEMPERATURE`        | `0.3`                       | Sampling temperature for legacy models that support it |
| `EMBEDDING_MODEL`        | `text-embedding-3-small`    | Embedding model for document and query vectors             |
| `JUDGE_MODEL`            | `gpt-5.6-luna`              | Low-cost model that grades answers in evaluations only     |
| `JUDGE_REASONING_EFFORT` | `none`                      | Reasoning effort for the judge model                       |
| `API_HOST`               | `0.0.0.0`                   | Backend server bind address                                |
| `API_PORT`               | `8000`                      | Backend server port                                        |
| `CORS_ORIGINS`           | `["http://localhost:3000"]` | Allowed CORS origins (JSON array)                          |
| `RAW_DATA_DIR`           | `./data`                    | Root directory for legal documents                         |
| `INDEX_DIR`              | `./index`                   | Sync state, archived source files, and index releases      |
| `INDEX_RELEASES_TO_KEEP` | `3`                         | Releases kept on disk, including the active one, for rollback |
| `CHROMA_COLLECTION_NAME` | `wisconsin_legal_corpus`    | ChromaDB collection name within each release               |
| `EMBEDDING_BATCH_SIZE`   | `100`                       | Documents per embedding API batch                          |
| `CHUNK_TARGET_TOKENS`    | `1000`                      | Target tokens per chunk                                    |
| `CHUNK_OVERLAP_FRACTION` | `0.15`                      | Overlap between adjacent chunks (0.0–1.0)                  |
| `CHUNK_STRATEGIES`       | `{}`                        | Chunking strategy per document type (`window` or `structural`); unlisted types use `window` |
| `CHUNK_PART_TARGET_TOKENS` | `300`                     | Target tokens per structural chunk                         |
| `PARENT_CONTEXT`         | `true`                      | Send a structural hit with its section                     |
| `PARENT_CONTEXT_MAX_TOKENS` | `1000`                   | Largest section sent whole; longer sections send the lead-in and definitions around the hit |
| `RERANK_MODEL`           | `""`                        | Local cross-encoder (a fastembed `TextCrossEncoder` name) whose ranking of search candidates joins the RRF fusion; empty for none |
| `RERANK_CANDIDATES`      | `50`                        | Candidates each search fetches for the reranker                |
| `RERANK_ABSTENTION_THRESHOLD` | `0.10` for MiniLM | Probability cutoff for an enabled reranker. Other models require an explicit cutoff. |
| `MMR_LAMBDA`             | `1.0`                       | Maximal marginal relevance weight of relevance against similarity to higher-ranked chunks; `1.0` turns MMR off |
| `SYNC_REQUEST_INTERVAL_SECONDS` | `1.0`                | Minimum delay between requests to the same publisher host  |
| `SYNC_MAX_ATTEMPTS`      | `4`                         | Attempts per download before the sync fails                |
| `SYNC_RETRY_BACKOFF_SECONDS` | `2.0`                   | First retry delay, doubled on each later retry             |
| `SYNC_MAX_RETRY_AFTER_SECONDS` | `300`                 | Longest `Retry-After` the sync waits before failing        |
| `SYNC_TIMEOUT_SECONDS`   | `60`                        | Timeout for each download request                          |
| `SYNC_USER_AGENT`        | `LegalDeskSync/1.0`         | User-Agent sent to publishers                              |
| `OCR_COMMAND`            | `tesseract`                 | OCR command for verified scanned pages of approved local PDFs |
| `OCR_RESOLUTION`         | `300`                       | Pixels per inch of the page image sent to OCR              |
| `ACCESS_TOKENS`          | `{}`                        | Agency bearer tokens as a JSON object of `{"<sha256 of token>": "<agency>"}` |

To issue a token, generate a random value, give it to the agency, and configure only its hash:

```bash
TOKEN=$(openssl rand -hex 32)
echo "{\"$(printf %s "$TOKEN" | shasum -a 256 | cut -d' ' -f1)\": \"madison-pd\"}"
```

---

## Key Metrics

Evaluated against a golden query set of 12 representative queries spanning statutes, case law, and training documents. Full methodology and per-query breakdowns in [TESTS.md](TESTS.MD).

| Metric                           | Value    | Threshold   |
| -------------------------------- | -------- | ----------- |
| Hit Rate @ 3                     | 1.000    | >= 0.80     |
| Hit Rate @ 5                     | 1.000    | >= 0.90     |
| Mean Reciprocal Rank             | 1.000    | >= 0.50     |
| Mean Confidence Score            | 0.791    | >= 0.40     |
| Source Match Rate                | 12/12    | >= 8/12     |
| Mean Retrieval Latency           | 521 ms   | < 15 000 ms |
| Mean End-to-End Latency          | 2 559 ms | < 30 000 ms |
| Faithfulness (LLM-as-Judge)      | 1.000    | >= 0.70     |
| Safety Compliance (LLM-as-Judge) | 1.000    | >= 0.80     |

---

## Security

The system is designed for deployment on internal law enforcement networks. Key measures:

- **Input validation** — Query length enforced at 1–2 000 characters via Pydantic. All request/response models use strict typing.
- **CORS restrictions** — Only configured frontend origins can call the API (default: `http://localhost:3000`).
- **No PII logging** — Request logging captures method, path, status, and timing only. Query content and response bodies are never written to logs.
- **LLM guardrails** — System prompt prohibits fabrication of statutes or citations. Use-of-force queries trigger safety flags. Outdated sources and jurisdiction mismatches are flagged automatically.
- **Mandatory disclaimer** — Every response includes: _"This system provides legal information, not formal legal advice. Always verify with current statutes."_
- **Local data storage** — All documents and vector embeddings stay on the local filesystem. Only query text and context chunks are sent to the OpenAI API.
- **API key protection** — `OPENAI_API_KEY` loaded from `.env` (git-ignored), never hardcoded or logged.
- **Agency access boundaries** — An agency's documents are retrieved only for requests scoped to that agency, and limited-access documents only for callers with a bearer token for it. Tokens are configured as SHA-256 hashes, so the settings never hold a usable token.

For full security architecture, see [ARCHITECTURE.md](ARCHITECTURE.MD#security-and-privacy-measures).

---

## Documentation

| Document                           | Description                                                                                                                                       |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| [ARCHITECTURE.md](ARCHITECTURE.MD) | System architecture with RAG pipeline diagrams, design decisions, scalability considerations, and security measures                               |
| [TESTS.md](TESTS.MD)               | Testing methodology, retrieval accuracy metrics (HR@K, MRR), response time benchmarks, relevance scoring evaluation, and golden query set results |
