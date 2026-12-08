"""Tests for exact citation lookup (no API calls).

The statute fixtures are chunked with the production chunker at a small
window size, so a section spans several overlapping chunks and the lookup
has to rebuild it from their spans.
"""

from datetime import date
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.generation.formatter import compute_response_metadata, format_provision_response
from backend.ingestion.chunking import chunk_document
from backend.ingestion.metadata import DocumentScope, extract_metadata
from backend.ingestion.normalizer import normalize_text
from backend.ingestion.parser import ParsedDocument, ParsedPage
from backend.main import app
from backend.retrieval.citations import find_citations, is_lookup_only, unambiguous_citation
from backend.retrieval.hybrid_search import CorpusSnapshot
from backend.retrieval.pipeline import lookup_citations, retrieve
from backend.retrieval.provisions import LookupStatus, resolve_provision
from backend.retrieval.scope import RetrievalScope
from backend.sources.citation_styles import citation_style

WI = RetrievalScope("us-wi", date(2026, 12, 7))
MN = RetrievalScope("us-mn", date(2026, 12, 7))

# Wisconsin layout: a table of contents, captions that run on into the first
# subsection, references such as "sub. (2)" and a wrapped "par.\n(a)", a
# history note, and annotations.
WI_940 = """\
CHAPTER 940
940.01 First-degree intentional homicide.
940.02 First-degree reckless homicide.
940.01 First-degree intentional homicide. (1) OF-
FENSES. (a) Except as provided in sub. (2), whoever causes the
death of another human being with intent to kill that person or an-
other is guilty of a Class A felony.
(b) Except as provided in sub. (2), whoever causes the death
of an unborn child with intent to kill that unborn child is guilty of
a Class A felony.
(2) MITIGATING CIRCUMSTANCES. The following are affir-
mative defenses to prosecution under this section which mitigate
the offense to 2nd-degree intentional homicide under s. 940.05:
(a) Adequate provocation. Death was caused under the influ-
ence of adequate provocation as defined in s. 939.44.
(b) Unnecessary defensive force. Death was caused because
the actor believed the force used was necessary under par.
(a) 3., if either belief was unreasonable.
(3) In prosecutions under sub. (1), it is sufficient to allege and
prove that the defendant caused the death of the victim.
History: 1987 a. 399; 1997 a. 295.
A defendant may not be convicted under sub. (2) when the jury finds
the defense was disproved. State v. Example, 1 Wis. 2d 1 (1990).
940.02 First-degree reckless homicide. (1) Whoever recklessly
causes the death of another human being under circumstances
which show utter disregard for human life is guilty of a Class B
felony.
History: 1987 a. 399.
"""

# Minnesota layout: "§" glyphs before each subdivision.
MN_609 = """\
609.185 MURDER IN THE FIRST DEGREE.

§

Subdivision 1.
Crimes.

(a) Whoever does any of the following is guilty of murder in the first degree:

(1) causes the death of a human being with premeditation and with intent to effect the death of the person or of another;

(2) causes the death of a human being while committing or attempting to commit criminal sexual conduct.

§

Subd. 2.
Sentence.

A person convicted of murder in the first degree shall be sentenced to imprisonment for life.
"""


def _chunks(text: str, file_name: str, scope: DocumentScope) -> tuple[list[str], list[str], list[dict]]:
    normalized = normalize_text(text)
    parsed = ParsedDocument(
        file_path=f"/corpus/{file_name}",
        file_name=file_name,
        subfolder="statute",
        pages=[ParsedPage(page_number=1, text=normalized)],
        full_text=normalized,
        total_pages=1,
    )
    chunks = chunk_document(parsed, normalized, target_tokens=60, overlap_fraction=0.2, strategy="window")
    metas = [extract_metadata(c, parsed, scope) for c in chunks]
    documents = [f"{c.context_header}\n\n{c.text}" for c in chunks]
    return [m["doc_id"] for m in metas], documents, metas


def _snapshot(*files: tuple[str, str, DocumentScope]) -> CorpusSnapshot:
    ids, documents, metas = [], [], []
    for text, name, scope in files:
        file_ids, file_documents, file_metas = _chunks(text, name, scope)
        ids += file_ids
        documents += file_documents
        metas += file_metas
    return CorpusSnapshot(ids, documents, metas, None)


@pytest.fixture(scope="module")
def snapshot() -> CorpusSnapshot:
    return _snapshot(
        (WI_940, "ch940.pdf", DocumentScope(jurisdiction="us-wi")),
        (MN_609, "609.185.html", DocumentScope(jurisdiction="us-mn")),
    )


def _resolve(query: str, scope: RetrievalScope, snapshot: CorpusSnapshot):
    citation = unambiguous_citation(query)
    assert citation is not None
    return resolve_provision(citation, scope, snapshot)


class TestParsing:
    @pytest.mark.parametrize("query, section, pinpoint, jurisdiction, named", [
        ("Wis. Stat. § 346.63(1)(a)", "346.63", ("1", "a"), "us-wi", False),
        ("Wis. Stats. s. 346.63 (2m)", "346.63", ("2m",), "us-wi", False),
        ("What does s. 968.24 say?", "968.24", (), None, False),
        ("show me 943.20(1)(a)", "943.20", ("1", "a"), None, False),
        ("Minn. Stat. § 169a.20, subd. 1(6)", "169A.20", ("1", "6"), "us-mn", True),
        ("Minnesota Statutes section 609.52, subd. 2(a)(1)", "609.52", ("2", "a", "1"), "us-mn", True),
        ("Minn. Stat. § 609.185(a)(1)", "609.185", ("a", "1"), "us-mn", False),
        ("Iowa Code § 321J.2(2)(c)", "321J.2", ("2", "c"), "us-ia", False),
    ])
    def test_parses_citation_forms(self, query, section, pinpoint, jurisdiction, named):
        citation = unambiguous_citation(query)
        assert citation is not None
        assert (citation.section, citation.pinpoint, citation.jurisdiction, citation.named) == (
            section, pinpoint, jurisdiction, named,
        )

    @pytest.mark.parametrize("query", [
        "Is a BAC of 0.08 illegal?",
        "The fine was $12.50.",
        "Version 1.2.3 of the policy",
        "What is the speed limit in a school zone?",
    ])
    def test_ordinary_numbers_are_not_citations(self, query):
        assert find_citations(query) == []

    def test_several_provisions_are_not_one_citation(self):
        assert unambiguous_citation("Compare § 940.01 with § 940.02") is None
        assert unambiguous_citation("§ 940.01 and again s. 940.01") is not None


class TestLookupOnly:
    @pytest.mark.parametrize("query", [
        "Wis. Stat. § 346.63(1)",
        "What does s. 968.24 say?",
        "Show me the full text of Wis. Stat. § 940.01(1)(a), please",
        "Pull up Minn. Stat. § 169A.20, subd. 1",
        "Wis. Stat. § 940.01 as of June 2023",
    ])
    def test_requests_for_text(self, query):
        citation = unambiguous_citation(query)
        assert citation is not None and is_lookup_only(query, citation)

    @pytest.mark.parametrize("query", [
        "What does Wis. Stat. § 346.63(1) prohibit?",
        "What does Wis. Stat. § 968.24 allow a law enforcement officer to do?",
        "What is the penalty under § 940.01?",
        "Does § 940.01 apply to an unborn child?",
    ])
    def test_questions_about_a_provision(self, query):
        citation = unambiguous_citation(query)
        assert citation is not None and not is_lookup_only(query, citation)


class TestCitationStyles:
    def test_wisconsin_links_each_pinpoint(self):
        style = citation_style("us-wi")
        assert style.format("346.63", ("1", "a")) == "Wis. Stat. § 346.63(1)(a)"
        assert style.publisher_url("346.63", ("1", "a")) == (
            "https://docs.legis.wisconsin.gov/document/statutes/346.63(1)(a)"
        )

    def test_minnesota_anchors_only_subdivisions(self):
        style = citation_style("us-mn")
        assert style.format("169A.20", ("1", "6"), named=True) == "Minn. Stat. § 169A.20, subd. 1(6)"
        assert style.publisher_url("169A.20", ("1", "6"), named=True) == (
            "https://www.revisor.mn.gov/statutes/cite/169A.20#stat.169A.20.1"
        )
        assert style.format("609.185", ("a", "1")) == "Minn. Stat. § 609.185(a)(1)"
        assert style.publisher_url("609.185", ("a", "1")) == "https://www.revisor.mn.gov/statutes/cite/609.185"

    def test_iowa_links_the_section(self):
        assert citation_style("us-ia").publisher_url("321J.2", ("2", "c")) == (
            "https://www.legis.iowa.gov/docs/code/321J.2.pdf"
        )

    def test_unknown_jurisdiction_has_no_link(self):
        style = citation_style("us-il")
        assert style.format("5", ("1",)) == "§ 5(1)"
        assert style.publisher_url("5", ("1",)) is None

    def test_labels_take_the_next_level_that_fits(self):
        levels = citation_style("us-mn").levels
        assert citation_style("us-mn").pinpoint_levels(("2", "a", "1"), named=True) == list(levels)
        assert citation_style("us-mn").pinpoint_levels(("a", "1")) == list(levels[1:])
        assert citation_style("us-wi").pinpoint_levels(("a", "1")) is not None
        assert citation_style("us-ia").pinpoint_levels(("x", "y", "z")) is None


class TestSourceText:
    def test_rebuilds_the_normalized_text_from_overlapping_chunks(self, snapshot: CorpusSnapshot):
        text = snapshot.source_text("/corpus/ch940.pdf")
        assert text is not None
        assert text.strip() == normalize_text(WI_940).strip()

    def test_disagreeing_chunks_give_no_text(self):
        ids, documents, metas = _chunks(WI_940, "ch940.pdf", DocumentScope(jurisdiction="us-wi"))
        # The first chunk that starts inside the one before it.
        i = next(i for i in range(1, len(metas)) if metas[i]["start_char"] < metas[i - 1]["end_char"])
        header = metas[i]["context_header"]
        body = documents[i][len(header) + 2:]
        documents[i] = f"{header}\n\nX{body[1:]}"
        assert CorpusSnapshot(ids, documents, metas, None).source_text("/corpus/ch940.pdf") is None


class TestResolveProvision:
    def test_resolves_a_pinpoint_with_its_lead_ins(self, snapshot: CorpusSnapshot):
        lookup = _resolve("Wis. Stat. § 940.01(1)(a)", WI, snapshot)
        provision = lookup.provision
        assert lookup.status is LookupStatus.RESOLVED and provision is not None
        assert provision.citation == "Wis. Stat. § 940.01(1)(a)"
        assert provision.provision_id == "us-wi:statutes:940.01"
        assert provision.heading == "940.01 First-degree intentional homicide."
        assert provision.text.startswith("(a) Except as provided in sub. (2)")
        assert provision.text.endswith("Class A felony.")
        # The caption runs on into the pinpoint, so the excerpt is one slice.
        assert provision.excerpt.startswith("940.01 First-degree intentional homicide. (1) OF-\nFENSES. (a)")
        assert "[...]" not in provision.excerpt
        assert provision.excerpt in provision.section_text
        assert provision.publisher_url == "https://docs.legis.wisconsin.gov/document/statutes/940.01(1)(a)"

    def test_marks_left_out_text_between_lead_ins(self, snapshot: CorpusSnapshot):
        provision = _resolve("Wis. Stat. § 940.01(2)(b)", WI, snapshot).provision
        assert provision is not None
        pieces = provision.excerpt.split("\n[...]\n")
        assert pieces[0] == "940.01 First-degree intentional homicide."
        assert pieces[1].startswith("(2) MITIGATING CIRCUMSTANCES.") and pieces[1].endswith("s. 940.05:")
        assert pieces[2] == provision.text
        # A wrapped "par.\n(a)" is a reference, not the start of a paragraph.
        assert provision.text.startswith("(b) Unnecessary defensive force.")
        assert provision.text.endswith("if either belief was unreasonable.")
        assert all(piece in provision.section_text for piece in pieces)

    def test_references_are_not_pinpoints(self, snapshot: CorpusSnapshot):
        provision = _resolve("Wis. Stat. § 940.01(1)", WI, snapshot).provision
        assert provision is not None
        assert provision.text.startswith("(1) OF-\nFENSES.")
        assert provision.text.endswith("a Class A felony.")
        assert "(2) MITIGATING" not in provision.text

    def test_section_skips_the_table_of_contents_and_ends_at_the_history_note(self, snapshot: CorpusSnapshot):
        provision = _resolve("What does s. 940.01 say?", WI, snapshot).provision
        assert provision is not None
        assert provision.text == provision.section_text
        assert provision.section_text.startswith("940.01 First-degree intentional homicide. (1)")
        assert provision.section_text.endswith("caused the death of the victim.")

    def test_last_section_of_the_file(self, snapshot: CorpusSnapshot):
        provision = _resolve("Wis. Stat. § 940.02(1)", WI, snapshot).provision
        assert provision is not None
        assert provision.text.endswith("is guilty of a Class B\nfelony.")

    def test_minnesota_subdivisions_and_clauses(self, snapshot: CorpusSnapshot):
        provision = _resolve("Minn. Stat. § 609.185, subd. 1(a)(2)", MN, snapshot).provision
        assert provision is not None
        assert provision.text.startswith("(2) causes the death of a human being while committing")
        # Only a "§" glyph separates the heading from subdivision 1, so they are one slice.
        assert provision.excerpt.startswith("609.185 MURDER IN THE FIRST DEGREE.\n\n§\n\nSubdivision 1.\nCrimes.")
        assert provision.excerpt.endswith("in the first degree:\n[...]\n" + provision.text)
        assert provision.publisher_url == "https://www.revisor.mn.gov/statutes/cite/609.185#stat.609.185.1"

        subdivision = _resolve("Minn. Stat. § 609.185, subd. 1", MN, snapshot).provision
        assert subdivision is not None
        # The "§" before the next subdivision is not part of this one.
        assert subdivision.text.endswith("criminal sexual conduct.")

    def test_clauses_that_run_on_in_one_line(self):
        # Publisher HTML collapses each subdivision onto one line.
        run_on = (
            "169A.20 DRIVING WHILE IMPAIRED.\n"
            "Subdivision 1. Crime. It is a crime to drive when: (1) the person is under the influence of "
            "alcohol; (2) the person is impaired as named in clauses (1) to (3) or (8); or (8) the person "
            "is under the influence of cannabis.\n"
            "Subd. 2. Sentence. A person is guilty of a misdemeanor.\n"
        )
        snapshot = _snapshot((run_on, "169A.20.html", DocumentScope(jurisdiction="us-mn")))
        second = _resolve("Minn. Stat. § 169A.20, subd. 1(2)", MN, snapshot).provision
        assert second is not None
        assert second.text == "(2) the person is impaired as named in clauses (1) to (3) or (8); or"
        last = _resolve("Minn. Stat. § 169A.20, subd. 1(8)", MN, snapshot).provision
        assert last is not None and last.text == "(8) the person is under the influence of cannabis."

    def test_missing_pinpoint_is_not_the_whole_section(self, snapshot: CorpusSnapshot):
        lookup = _resolve("Wis. Stat. § 940.01(9)", WI, snapshot)
        assert lookup.status is LookupStatus.PINPOINT_NOT_FOUND and lookup.provision is None
        assert "could not be located" in lookup.describe_miss()

    def test_unindexed_section(self, snapshot: CorpusSnapshot):
        lookup = _resolve("Wis. Stat. § 941.20", WI, snapshot)
        assert lookup.status is LookupStatus.NOT_FOUND
        assert lookup.describe_miss() == (
            "Wis. Stat. § 941.20 is not in the indexed sources for Wisconsin (us-wi) law in force on 2026-12-07."
        )

    def test_other_states_text_never_answers(self, snapshot: CorpusSnapshot):
        assert _resolve("Minn. Stat. § 940.01", WI, snapshot).status is LookupStatus.NOT_FOUND
        assert _resolve("940.01", MN, snapshot).status is LookupStatus.NOT_FOUND

    def test_superseded_and_undated_editions_are_out_of_scope(self):
        superseded = _snapshot((WI_940, "ch940-old.pdf", DocumentScope(jurisdiction="us-wi", superseded=True)))
        assert _resolve("Wis. Stat. § 940.01", WI, superseded).status is LookupStatus.NOT_FOUND
        current = _snapshot((WI_940, "ch940.pdf", DocumentScope(jurisdiction="us-wi")))
        past = RetrievalScope("us-wi", date(2023, 6, 1), historical=True)
        # The edition records no effective dates, so it cannot be shown to apply then.
        assert _resolve("Wis. Stat. § 940.01", past, current).status is LookupStatus.NOT_FOUND

    def test_dated_edition_resolves_on_a_past_date(self):
        dated = _snapshot((WI_940, "ch940.pdf", DocumentScope(jurisdiction="us-wi", effective_start=date(2022, 1, 1))))
        past = RetrievalScope("us-wi", date(2023, 6, 1), historical=True)
        assert _resolve("Wis. Stat. § 940.01", past, dated).status is LookupStatus.RESOLVED

    def test_copies_that_differ_only_in_line_breaks_agree(self):
        reflowed = WI_940.replace("an-\nother is guilty", "another is guilty")
        snapshot = _snapshot(
            (WI_940, "ch940.pdf", DocumentScope(jurisdiction="us-wi")),
            (reflowed, "ch940.html", DocumentScope(jurisdiction="us-wi")),
        )
        assert _resolve("Wis. Stat. § 940.01(1)(a)", WI, snapshot).status is LookupStatus.RESOLVED

    def test_copies_with_different_text_are_ambiguous(self):
        amended = WI_940.replace("Class A felony.\n(b)", "Class B felony.\n(b)")
        snapshot = _snapshot(
            (WI_940, "ch940.pdf", DocumentScope(jurisdiction="us-wi")),
            (amended, "ch940-amended.pdf", DocumentScope(jurisdiction="us-wi")),
        )
        lookup = _resolve("Wis. Stat. § 940.01(1)(a)", WI, snapshot)
        assert lookup.status is LookupStatus.AMBIGUOUS
        # Another pinpoint with the same text in both still resolves.
        assert _resolve("Wis. Stat. § 940.01(2)(a)", WI, snapshot).status is LookupStatus.RESOLVED

    def test_ranked_chunk_marks_where_the_section_goes_on(self, snapshot: CorpusSnapshot):
        provision = _resolve("Wis. Stat. § 940.01(1)(a)", WI, snapshot).provision
        assert provision is not None
        chunk = provision.as_ranked_chunk(0.03)
        assert chunk["document"] == f"{provision.excerpt}\n[...]"
        assert chunk["exact_citation"] and chunk["metadata"]["citation"] == "Wis. Stat. § 940.01(1)(a)"
        assert chunk["metadata"]["parent_id"] == ""
        assert set(chunk["chunk_ids"]) <= set(snapshot.ids)
        whole = provision.as_ranked_chunk(1.0, whole_section=True)
        assert whole["document"] == provision.section_text
        short = provision.as_ranked_chunk(0.03, max_tokens=20)
        assert short["document"].endswith("\n[...]") and short["document"][:-6] in provision.excerpt


class TestRetrievalPinning:
    def test_cited_provision_leads_the_ranking(self, snapshot: CorpusSnapshot):
        hits = [
            {"id": snapshot.ids[0], "document": snapshot.documents[0], "metadata": snapshot.metadatas[0],
             "rrf_score": 0.02, "boosted_score": 0.02},
        ]
        query = "What does Wis. Stat. § 940.01(1)(a) prohibit?"
        with (
            patch("backend.retrieval.pipeline.embed_query", return_value=[0.0]),
            patch("backend.retrieval.pipeline.execute_hybrid_search", return_value=hits),
            patch("backend.retrieval.pipeline.apply_relevance_boost", side_effect=lambda results, _: results),
            patch("backend.retrieval.provisions.get_corpus_snapshot", return_value=snapshot),
            patch("backend.retrieval.context.get_corpus_snapshot", return_value=snapshot),
            patch("backend.retrieval.cross_ref.get_corpus_snapshot", return_value=snapshot),
        ):
            result = retrieve(query, (WI,))
        top = result.ranked[0]
        assert top["exact_citation"] and top["boosted_score"] == 0.02
        assert result.passages[0]["citation"] == "Wis. Stat. § 940.01(1)(a)"
        assert result.passages[0]["publisher_url"].endswith("940.01(1)(a)")
        assert [lookup.status for lookup in result.lookups] == [LookupStatus.RESOLVED]

    def test_citations_to_another_state_are_not_looked_up(self, snapshot: CorpusSnapshot):
        citations = find_citations("Compare Wis. Stat. § 940.01 with Minn. Stat. § 609.185")
        with patch("backend.retrieval.provisions.get_corpus_snapshot", return_value=snapshot):
            lookups = lookup_citations(citations, MN)
        assert [lookup.citation for lookup in lookups] == ["Minn. Stat. § 609.185"]


class TestChatExactLookup:
    client = TestClient(app)

    def _post(self, query: str, snapshot: CorpusSnapshot, **scope_fields):
        with (
            patch("backend.api.routes.indexed_jurisdictions", return_value={"us-wi", "us-mn"}),
            patch("backend.retrieval.provisions.get_corpus_snapshot", return_value=snapshot),
            patch("backend.retrieval.hybrid_search.generate_embeddings", side_effect=AssertionError("embedded")),
            patch("backend.api.routes.generate_response", side_effect=AssertionError("generated")),
        ):
            return self.client.post("/api/chat", json={"query": query, **scope_fields})

    def test_returns_the_verbatim_provision_without_models(self, snapshot: CorpusSnapshot):
        resp = self._post("Wis. Stat. § 940.01(2)(a)", snapshot)
        assert resp.status_code == 200
        data = resp.json()
        assert data["evidence_status"] == "supported"
        assert data["provision"] == {
            "citation": "Wis. Stat. § 940.01(2)(a)",
            "provision_id": "us-wi:statutes:940.01",
            "heading": "940.01 First-degree intentional homicide.",
            "jurisdiction": "us-wi",
            "as_of": date.today().isoformat(),
            "publisher_url": "https://docs.legis.wisconsin.gov/document/statutes/940.01(2)(a)",
        }
        [paragraph] = data["answer_paragraphs"]
        [source] = data["sources"]
        [citation] = paragraph["citations"]
        assert paragraph["text"] == data["answer"]
        assert citation["chunk_id"] == source["chunk_id"]
        assert citation["quote"].startswith("(a) Adequate provocation.")
        assert citation["quote"] in source["document"]
        assert source["document"].startswith("940.01 First-degree intentional homicide. (1)")
        assert source["citation"] == "Wis. Stat. § 940.01(2)(a)"

    def test_statute_lookup_excludes_a_municipal_section_with_the_same_number(self):
        corpus = _snapshot(
            (WI_940, "ch940.pdf", DocumentScope(jurisdiction="us-wi")),
            ("940.01 Local parking rules.", "ordinance.html", DocumentScope(jurisdiction="us-wi-madison")),
        )
        for metadata in corpus.metadatas:
            if metadata["jurisdiction_code"] == "us-wi-madison":
                metadata["source_type"] = "ordinance"

        response = self._post("Wis. Stat. § 940.01", corpus, jurisdiction="us-wi-madison")
        assert response.status_code == 200
        data = response.json()
        assert data["scope"]["locality"] == "us-wi-madison"
        assert data["evidence_status"] == "supported"
        assert "First-degree intentional homicide" in data["answer"]

    def test_unresolved_lookup_reports_insufficient_evidence(self, snapshot: CorpusSnapshot):
        data = self._post("Show me Wis. Stat. § 940.01(9)", snapshot).json()
        assert data["evidence_status"] == "insufficient"
        assert data["provision"] is None and data["answer_paragraphs"] == []
        assert "could not be located" in data["answer"]

    def test_a_question_about_the_provision_goes_to_the_answer_model(self, snapshot: CorpusSnapshot):
        with patch("backend.api.routes.retrieve", side_effect=RuntimeError("retrieval ran")) as retrieval:
            resp = self._post("Does Wis. Stat. § 940.01 apply to an unborn child?", snapshot)
        assert resp.status_code == 500 and retrieval.called


class TestProvisionResponse:
    def test_rejects_a_quote_that_is_not_in_the_passage(self):
        passage = {"id": "c1", "document": "940.01 First-degree intentional homicide."}
        with pytest.raises(ValueError):
            format_provision_response(passage, "anything", "(1) Whoever kills", "q")

    def test_pinpointed_keywords_match_the_section(self):
        results = [{"metadata": {"statute_numbers": "346.63,346.65", "source_file": "a"}, "rrf_score": 0.0}]
        with_section = compute_response_metadata(results, "", {"exact_keywords": ["346.63(1)"]})
        without = compute_response_metadata(results, "", {"exact_keywords": ["940.01(1)"]})
        assert with_section["confidence_score"] - without["confidence_score"] == pytest.approx(0.25)
