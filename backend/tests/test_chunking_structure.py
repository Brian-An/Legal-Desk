"""Tests for structure-based chunking and section context (no API calls).

The fixtures in ``fixtures/chunking`` keep one representative layout per
source type: statute rule parts, opinion paragraphs, and policy steps. A new
source of one of these types can be checked against its own structure by
adding a fixture in the same shape.
"""

import re
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest

from backend.benchmark.metrics import duplicated_chars
from backend.ingestion.chunking import Chunk, chunk_document, count_tokens
from backend.ingestion.metadata import DocumentScope, extract_metadata
from backend.ingestion.normalizer import normalize_text
from backend.ingestion.parser import ParsedDocument, ParsedPage
from backend.retrieval.context import build_context_window, section_passage
from backend.retrieval.hybrid_search import CorpusSnapshot
from backend.retrieval.scope import RetrievalScope

FIXTURES = Path(__file__).parent / "fixtures" / "chunking"
_WI = RetrievalScope("us-wi", date(2026, 12, 7))


def _document(name: str, subfolder: str) -> tuple[ParsedDocument, str]:
    text = normalize_text((FIXTURES / name).read_text(encoding="utf-8"))
    parsed = ParsedDocument(
        file_path=str(FIXTURES / name),
        file_name=name,
        subfolder=subfolder,
        pages=[ParsedPage(page_number=1, text=text)],
        full_text=text,
        total_pages=1,
    )
    return parsed, text


def _structural(name: str, subfolder: str, target_tokens: int) -> tuple[str, list[Chunk]]:
    parsed, text = _document(name, subfolder)
    return text, chunk_document(parsed, text, target_tokens=target_tokens, strategy="structural")


def _first_lines(chunks: list[Chunk]) -> list[str]:
    return [c.text.split("\n", 1)[0] for c in chunks]


def _assert_tiles_sections(text: str, chunks: list[Chunk]) -> None:
    """Chunks match their spans, never overlap, and leave out only whitespace."""
    covered = 0
    for chunk in chunks:
        assert text[chunk.start_char:chunk.end_char] == chunk.text
        assert chunk.start_char >= covered
        assert not text[covered:chunk.start_char].strip()
        covered = chunk.end_char
    assert not text[covered:].strip()


def _snapshot(chunks: list[Chunk], parsed: ParsedDocument) -> CorpusSnapshot:
    metas = [extract_metadata(c, parsed, DocumentScope(jurisdiction="us-wi")) for c in chunks]
    documents = [f"{c.context_header}\n\n{c.text}" for c in chunks]
    return CorpusSnapshot([m["doc_id"] for m in metas], documents, metas, None)


def _hit(snapshot: CorpusSnapshot, prefix: str) -> dict:
    """The snapshot chunk whose text starts with ``prefix``, as a search result."""
    for chunk_id, document, meta in zip(snapshot.ids, snapshot.documents, snapshot.metadatas):
        if document.split("\n\n", 1)[1].startswith(prefix):
            return {"id": chunk_id, "document": document, "metadata": meta, "boosted_score": 1.0}
    raise AssertionError(f"no chunk starts with {prefix!r}")


# ---------------------------------------------------------------------------
# Statute rule parts
# ---------------------------------------------------------------------------

class TestStatuteRuleParts:
    def test_chunks_start_at_subsections_and_tile_each_section(self):
        text, chunks = _structural("statute_rule_parts.txt", "statute", target_tokens=130)
        _assert_tiles_sections(text, chunks)
        for line in _first_lines(chunks):
            assert re.match(r"(SUBCHAPTER|\d{3}\.\d+ |\(\d+[a-z]*\)|\([a-z]{1,2}\)|History:)", line), line

    def test_chunks_stay_within_their_section(self):
        _, chunks = _structural("statute_rule_parts.txt", "statute", target_tokens=1000)
        # One chunk per section when each section fits, with a section's
        # history and annotations apart from its text.
        assert [c.text.split(" ", 1)[0] for c in chunks] == ["SUBCHAPTER", "346.62", "346.63", "History:", "346.635"]
        assert len({c.section_index for c in chunks}) == 5

    def test_oversized_subsection_splits_at_paragraphs(self):
        _, chunks = _structural("statute_rule_parts.txt", "statute", target_tokens=60)
        starts = _first_lines(chunks)
        assert any(line.startswith("(am) The person has a detectable amount") for line in starts)
        assert any(line.startswith("(d) In an action under par. (am)") for line in starts)

    def test_wrapped_citation_is_not_a_paragraph(self):
        """"In an action under par.\\n(a) 3." continues a sentence."""
        _, chunks = _structural("statute_rule_parts.txt", "statute", target_tokens=60)
        assert not any(line.startswith("(a) 3.") for line in _first_lines(chunks))
        assert not any(c.context_header.endswith("(2) > (a)") and c.text.startswith("(a) 3.") for c in chunks)

    def test_history_and_annotations_are_their_own_part(self):
        _, chunks = _structural("statute_rule_parts.txt", "statute", target_tokens=100)
        history = next(c for c in chunks if c.text.startswith("History:"))
        assert "State v. Koller" in history.text

    def test_window_chunks_keep_every_character(self):
        """The window splitter never skips text between one chunk and the next."""
        parsed, text = _document("statute_rule_parts.txt", "statute")
        chunks = chunk_document(parsed, text, target_tokens=40, overlap_fraction=0.15, strategy="window")
        squashed = re.sub(r"\s+", "", text)
        covered = [False] * len(text)
        for chunk in chunks:
            assert text[chunk.start_char:chunk.end_char] == chunk.text
            covered[chunk.start_char:chunk.end_char] = [True] * (chunk.end_char - chunk.start_char)
        assert re.sub(r"\s+", "", "".join(ch for ch, c in zip(text, covered) if c)) == squashed


class TestSectionContext:
    @pytest.fixture
    def corpus(self) -> CorpusSnapshot:
        parsed, text = _document("statute_rule_parts.txt", "statute")
        return _snapshot(chunk_document(parsed, text, target_tokens=60, strategy="structural"), parsed)

    def test_small_section_is_sent_whole(self, corpus: CorpusSnapshot):
        passage = section_passage(_hit(corpus, "(2) No person may endanger"), corpus, max_tokens=1000)
        assert passage is not None
        assert "“Bodily harm” has the meaning" in passage.text
        assert "[...]" not in passage.text

    def test_hit_in_a_long_section_brings_its_exception_and_definitions(self, corpus: CorpusSnapshot):
        hit = _hit(corpus, "(5) No person may drive or operate a commercial")
        passage = section_passage(hit, corpus, max_tokens=250)
        assert passage is not None
        text = passage.text
        # The lead-in's exception, the definitions, and the hit, in order.
        assert text.index("Except as provided in sub. (6)") < text.index("“Drive” means") < text.index("(5) No person")
        # Unrelated parts stay out.
        assert "valid prescription" not in text
        assert "[...]" in text
        assert count_tokens(text) <= 250 + 40  # the header and gap markers

    def test_section_context_leaves_out_annotations(self, corpus: CorpusSnapshot):
        passage = section_passage(_hit(corpus, "(6) This section does not apply"), corpus, max_tokens=1000)
        assert passage is not None
        assert "Except as provided in sub. (6)" in passage.text
        assert "State v. Koller" not in passage.text

    def test_definitions_are_dropped_before_the_lead_in(self, corpus: CorpusSnapshot):
        hit = _hit(corpus, "(5) No person may drive or operate a commercial")
        lead = corpus.sections[hit["metadata"]["parent_id"]][0]
        lead_and_hit = sum(int(corpus.metadatas[i]["token_count"]) for i in (lead, corpus.positions[hit["id"]]))
        passage = section_passage(hit, corpus, max_tokens=lead_and_hit)
        assert passage is not None
        assert "Except as provided in sub. (6)" in passage.text
        assert "“Drive” means" not in passage.text

    def test_hits_in_one_section_send_each_part_once(self, corpus: CorpusSnapshot):
        hits = [
            _hit(corpus, "(5) No person may drive or operate a commercial"),
            _hit(corpus, "(4) If a person is convicted"),
        ]
        with (
            patch("backend.retrieval.context.get_corpus_snapshot", return_value=corpus),
            patch("backend.retrieval.context.fetch_cross_referenced_chunks", return_value=[]),
            patch("backend.retrieval.context.settings.PARENT_CONTEXT_MAX_TOKENS", 250),
        ):
            context = build_context_window(hits, _WI, token_limit=4000)
        text = context["context_text"]
        assert text.count("Except as provided in sub. (6)") == 1
        assert text.count("“Drive” means") == 1
        assert text.count("(4) If a person is convicted") == 1
        sent = [chunk_id for source in context["sources"] for chunk_id in source["chunk_ids"]]
        assert len(sent) == len(set(sent))

    def test_parent_context_off_sends_the_hit_alone(self, corpus: CorpusSnapshot):
        hit = _hit(corpus, "(5) No person may drive or operate a commercial")
        with (
            patch("backend.retrieval.context.get_corpus_snapshot", return_value=corpus),
            patch("backend.retrieval.context.fetch_cross_referenced_chunks", return_value=[]),
            patch("backend.retrieval.context.settings.PARENT_CONTEXT", False),
        ):
            context = build_context_window([hit], _WI, token_limit=4000)
        assert context["context_text"] == hit["document"]

    def test_section_that_does_not_fit_the_budget_falls_back_to_the_hit(self, corpus: CorpusSnapshot):
        hit = _hit(corpus, "(5) No person may drive or operate a commercial")
        with (
            patch("backend.retrieval.context.get_corpus_snapshot", return_value=corpus),
            patch("backend.retrieval.context.fetch_cross_referenced_chunks", return_value=[]),
        ):
            context = build_context_window([hit], _WI, token_limit=count_tokens(hit["document"]))
        assert context["context_text"] == hit["document"]


# ---------------------------------------------------------------------------
# Opinion paragraphs and policy steps
# ---------------------------------------------------------------------------

class TestOpinionParagraphs:
    def test_chunks_start_at_numbered_paragraphs_or_headings(self):
        text, chunks = _structural("opinion_paragraphs.txt", "case_law", target_tokens=60)
        _assert_tiles_sections(text, chunks)
        for line in _first_lines(chunks):
            assert re.match(r"(¶\d+|[IVX]+\. |[A-Z]\. |Opinion of the Court)", line), line

    def test_paragraphs_are_never_split(self):
        _, chunks = _structural("opinion_paragraphs.txt", "case_law", target_tokens=60)
        for number in range(1, 8):
            assert sum(f"¶{number} " in c.text for c in chunks) == 1

    def test_headers_name_the_opinion_section(self):
        _, chunks = _structural("opinion_paragraphs.txt", "case_law", target_tokens=60)
        paragraph_6 = next(c for c in chunks if "¶6 " in c.text)
        assert "III. ANALYSIS" in paragraph_6.context_header


class TestPolicySteps:
    def test_chunks_start_at_steps_and_keep_sub_steps_with_their_step(self):
        text, chunks = _structural("policy_steps.txt", "training", target_tokens=40)
        _assert_tiles_sections(text, chunks)
        for line in _first_lines(chunks):
            assert re.match(r"(Section \d+:|\d+\.\d+ |\d+\. |[a-z]\. )", line), line
        step_3 = next(c for c in chunks if c.text.startswith("3. If the request is approved"))
        assert step_3.section_index == next(c for c in chunks if "quarter-hour" in c.text).section_index

    def test_steps_of_different_sections_never_share_a_chunk(self):
        _, chunks = _structural("policy_steps.txt", "training", target_tokens=1000)
        assert not any("4.1 Requesting" in c.text and "4.2 Sick Leave" in c.text for c in chunks)


# ---------------------------------------------------------------------------
# Duplicate accounting
# ---------------------------------------------------------------------------

class TestDuplicatedChars:
    def test_overlapping_spans_repeat_their_overlap(self):
        assert duplicated_chars([("a", 0, 100), ("a", 85, 200)]) == (215, 15)

    def test_contained_and_disjoint_spans(self):
        assert duplicated_chars([("a", 0, 100), ("a", 10, 20), ("a", 300, 310)]) == (120, 10)

    def test_spans_in_different_files_never_repeat(self):
        assert duplicated_chars([("a", 0, 100), ("b", 0, 100)]) == (200, 0)
