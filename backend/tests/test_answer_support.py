"""Tests for the reviewed answer-support set and exact lookups on the benchmark corpus (no API calls)."""

from datetime import date
from unittest.mock import patch

import pytest

from backend.benchmark.corpus import ChunkedDocument, chunk_corpus, source_file_to_document_id
from backend.benchmark.dataset import load_corpus, load_questions, squash
from backend.benchmark.support import (
    SupportLabel,
    SupportSet,
    check_support,
    load_support_set,
    validate_support_set,
)
from backend.ingestion.extract import embedding_text
from backend.retrieval.citations import unambiguous_citation
from backend.retrieval.hybrid_search import CorpusSnapshot
from backend.retrieval.provisions import LookupStatus, resolve_provision
from backend.retrieval.scope import RetrievalScope


@pytest.fixture(scope="module")
def chunked() -> list[ChunkedDocument]:
    return chunk_corpus(load_corpus())


class TestSupportSet:
    def test_reviewed_set_matches_the_corpus(self, chunked: list[ChunkedDocument]):
        texts = {item.document.id: item.normalized_text for item in chunked}
        assert validate_support_set(load_support_set(), load_corpus(), load_questions(), texts) == []

    def test_reviewed_set_covers_unanswerable_questions(self):
        questions = {q.id: q for q in load_questions()}
        graded = [questions[qid].category.value for qid in load_support_set().questions]
        assert "unanswerable" in graded and len(set(graded)) > 2

    def test_validation_flags_unknown_questions_and_missing_excerpts(self):
        label = SupportLabel(
            id="c", question="wi-stop-968.24", document="wi-stats-ch968-2023-24",
            claim="An officer may stop a person.", excerpts=("not in the statute",), supported=True,
        )
        support = SupportSet(
            reviewed="2026-12-08",
            questions=("wi-stop-968.24", "no-such-question"),
            claims=(label, label.model_copy(update={"id": "d", "supported": False})),
        )
        problems = validate_support_set(
            support, load_corpus(), load_questions(), {"wi-stats-ch968-2023-24": "968.24 Temporary questioning."},
        )
        assert "questions: unknown benchmark question 'no-such-question'" in problems
        assert any(p.startswith("c: excerpt not in wi-stats-ch968-2023-24") for p in problems)

    def test_a_set_needs_both_verdicts(self):
        label = SupportLabel(id="c", question="q", document="d", claim="x", excerpts=("y",), supported=True)
        with pytest.raises(ValueError):
            SupportSet(reviewed="2026-12-08", questions=("q",), claims=(label,))


class TestCheckSupport:
    @pytest.mark.parametrize("reply, verdict", [
        ('{"supported": true}', True),
        (' {"supported": false}\n', False),
        ('{"supported": "yes"}', None),
        ("Supported.", None),
    ])
    def test_reads_the_verdict(self, reply: str, verdict: bool | None):
        with patch("backend.benchmark.support.generate_response", return_value=reply) as model:
            assert check_support("A claim.", ["An  excerpt\nsplit across lines."]) is verdict
        prompt = model.call_args.args[0]
        assert "A claim." in prompt and "- An excerpt split across lines." in prompt


class TestBenchmarkCorpusLookups:
    """Every current statute provision labeled in questions.json resolves from the index alone."""

    def test_labeled_provisions_resolve_with_their_quotes(self, chunked: list[ChunkedDocument]):
        metas = [meta for item in chunked for meta in item.metadata]
        documents = [embedding_text(chunk) for item in chunked for chunk in item.chunks]
        snapshot = CorpusSnapshot([m["doc_id"] for m in metas], documents, metas, None)
        corpus = load_corpus()
        docs = corpus.by_id()
        source_ids = source_file_to_document_id(corpus)

        checked = 0
        for question in load_questions():
            if question.as_of is not None:
                continue
            for label in question.labels:
                citation = unambiguous_citation(label.citation)
                if citation is None or citation.jurisdiction is None or "history note" in label.citation:
                    continue
                assert docs[label.document].superseded_by is None
                lookup = resolve_provision(citation, RetrievalScope(citation.jurisdiction, date(2026, 12, 8)), snapshot)
                provision = lookup.provision
                assert lookup.status is LookupStatus.RESOLVED and provision is not None, label.citation
                assert source_ids[provision.source_file] == label.document, label.citation
                for quote in label.quotes:
                    assert squash(quote) in squash(provision.section_text), (label.citation, quote)
                assert provision.text in provision.section_text and provision.publisher_url
                checked += 1
        assert checked >= 30
