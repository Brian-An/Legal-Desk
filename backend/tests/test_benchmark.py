"""Tests for the exact-citation retrieval benchmark (no API calls)."""

from datetime import date
from unittest.mock import patch

import httpx
import pytest
from openai import APIConnectionError
from pydantic import ValidationError

from backend.benchmark.abstention import Score, curve, operating_point, split
from backend.benchmark.dataset import (
    Category,
    Corpus,
    CorpusDocument,
    ProvisionLabel,
    Question,
    find_missing_quotes,
    load_corpus,
    load_questions,
    squash,
    validate_labels,
    verify_corpus_files,
)
from backend.benchmark.metrics import (
    RetrievedChunk,
    evaluate_question,
    provision_chunk_coverage,
    provision_matches,
    summarize,
)
from backend.benchmark.run import _run_question_with_retries
from backend.benchmark.uncertainty import ScoredQuestion, bootstrap_comparison
from backend.retrieval.scope import state_code


def _doc(doc_id: str, jurisdiction: str, series: str, superseded_by: str | None = None) -> CorpusDocument:
    return CorpusDocument(
        id=doc_id,
        path=f"{doc_id}.pdf",
        sha256="0" * 64,
        source_type="statute",
        jurisdiction=jurisdiction,
        series=series,
        edition=doc_id,
        superseded_by=superseded_by,
    )


@pytest.fixture
def corpus() -> Corpus:
    return Corpus(
        name="test",
        documents=(
            _doc("wi-940-old", "us-wi", "wi-940", superseded_by="wi-940-new"),
            _doc("wi-940-new", "us-wi", "wi-940"),
            _doc("wi-346", "us-wi", "wi-346"),
            _doc("mn-169a", "us-mn", "mn-169a"),
        ),
    )


BATTERY = ProvisionLabel(
    citation="Wis. Stat. § 940.60(1)",
    provision_id="us-wi:statutes:940.60",
    pinpoint="(1)",
    document="wi-940-new",
    quotes=("(1) BATTERY. Whoever causes bodily harm", "is guilty of a Class A misdemeanor"),
)
INTRO_EXCEPTION = ProvisionLabel(
    citation="Wis. Stat. § 940.60 (introduction)",
    provision_id="us-wi:statutes:940.60",
    document="wi-940-new",
    quotes=("Except as provided in s. 940.61",),
)
BATTERY_TEXT = (
    "940.60 Battery. Except as provided in s. 940.61:\n(1) BATTERY. Whoever causes\n"
    "bodily harm to another ... is guilty of a Class A\nmisdemeanor."
)


def _question(**overrides) -> Question:
    fields = {
        "id": "q",
        "category": Category.AMENDED,
        "question": "What is battery?",
        "jurisdiction": "us-wi",
        "provisions": (BATTERY,),
    }
    return Question(**(fields | overrides))


def _chunk(document_id: str, text: str = "unrelated") -> RetrievedChunk:
    return RetrievedChunk(document_id=document_id, text=text)


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------

class TestProvisionMatching:
    def test_squash_ignores_whitespace_and_typographic_punctuation(self):
        assert squash("Klos’s  first−degree\n“D”") == squash("Klos's first-degree \"D\"")

    def test_match_requires_every_quote(self):
        assert provision_matches(_chunk("wi-940-new", BATTERY_TEXT), BATTERY)
        assert not provision_matches(_chunk("wi-940-new", BATTERY_TEXT[:80]), BATTERY)

    def test_match_survives_dropped_spaces(self):
        text = "(1)BATTERY.Whoevercausesbodilyharm toanother isguiltyofaClassAmisdemeanor"
        assert provision_matches(_chunk("wi-940-new", text), BATTERY)

    def test_same_text_in_another_edition_does_not_match(self):
        assert not provision_matches(_chunk("wi-940-old", BATTERY_TEXT), BATTERY)


# ---------------------------------------------------------------------------
# Expected editions
# ---------------------------------------------------------------------------

class TestExpectedEditions:
    def test_uncited_series_expect_their_current_edition(self, corpus: Corpus):
        question = _question(provisions=(ProvisionLabel(
            citation="Wis. Stat. § 346.63", provision_id="us-wi:statutes:346.63",
            document="wi-346", quotes=("x",),
        ),))
        assert question.expected_editions(corpus)["wi-940"] == {"wi-940-new"}

    def test_cited_edition_replaces_the_current_one(self, corpus: Corpus):
        old = BATTERY.model_copy(update={"document": "wi-940-old"})
        question = _question(as_of=date(2023, 6, 1), provisions=(old,))
        assert question.expected_editions(corpus)["wi-940"] == {"wi-940-old"}

    def test_superseded_by_must_name_an_edition_in_the_series(self):
        with pytest.raises(ValidationError):
            Corpus(name="bad", documents=(
                _doc("a", "us-wi", "s1", superseded_by="b"),
                _doc("b", "us-wi", "s2"),
            ))


# ---------------------------------------------------------------------------
# Question scoring
# ---------------------------------------------------------------------------

class TestEvaluateQuestion:
    def test_exact_provision_found_in_top_k(self, corpus: Corpus):
        ranked = [_chunk("wi-346"), _chunk("wi-940-new", BATTERY_TEXT)]
        result = evaluate_question(_question(), corpus, ranked, [], 0.7, False, k=5)
        assert result.recall_at_k == 1.0
        assert result.first_relevant_rank == 2

    def test_provision_outside_top_k_is_a_miss_but_ranked(self, corpus: Corpus):
        ranked = [_chunk("wi-346", f"filler {i}") for i in range(5)] + [_chunk("wi-940-new", BATTERY_TEXT)]
        result = evaluate_question(_question(), corpus, ranked, [], 0.7, False, k=5)
        assert result.recall_at_k == 0.0
        assert result.provisions_missed == [BATTERY.citation]
        assert result.first_relevant_rank == 6

    def test_superseded_edition_counts_as_wrong_version(self, corpus: Corpus):
        result = evaluate_question(_question(), corpus, [_chunk("wi-940-old", BATTERY_TEXT)], [], 0.7, False)
        assert result.recall_at_k == 0.0
        assert result.wrong_version_hits == 1
        assert result.wrong_jurisdiction_hits == 0

    def test_historical_question_treats_the_current_edition_as_wrong(self, corpus: Corpus):
        old = BATTERY.model_copy(update={"document": "wi-940-old"})
        question = _question(as_of=date(2023, 6, 1), provisions=(old,))
        ranked = [_chunk("wi-940-old", BATTERY_TEXT), _chunk("wi-940-new", BATTERY_TEXT)]
        result = evaluate_question(question, corpus, ranked, [], 0.7, False)
        assert result.recall_at_k == 1.0
        assert result.wrong_version_hits == 1

    def test_other_state_counts_only_as_wrong_jurisdiction(self, corpus: Corpus):
        question = _question(jurisdiction="us-mn", provisions=(ProvisionLabel(
            citation="Minn. Stat. § 169A.20", provision_id="us-mn:statutes:169a.20",
            document="mn-169a", quotes=("It is a crime",),
        ),))
        ranked = [_chunk("wi-940-old", BATTERY_TEXT), _chunk("mn-169a", "It is a crime")]
        result = evaluate_question(question, corpus, ranked, [], 0.7, False)
        assert result.wrong_jurisdiction_hits == 1
        assert result.wrong_version_hits == 0

    def test_exception_coverage_reads_the_context_window(self, corpus: Corpus):
        question = _question(category=Category.EXCEPTION, exceptions=(INTRO_EXCEPTION,))
        ranked = [_chunk("wi-940-new", BATTERY_TEXT)]
        covered = evaluate_question(question, corpus, ranked, ranked, 0.7, False)
        missing = evaluate_question(question, corpus, ranked, [], 0.7, False)
        assert covered.exception_coverage == 1.0
        assert missing.exception_coverage == 0.0
        assert missing.exceptions_missed == [INTRO_EXCEPTION.citation]

    def test_unanswerable_question_has_no_recall(self, corpus: Corpus):
        question = _question(category=Category.UNANSWERABLE, jurisdiction="us-il", provisions=())
        result = evaluate_question(question, corpus, [_chunk("wi-346")], [], 0.3, True)
        assert result.recall_at_k is None
        assert result.wrong_jurisdiction_hits == 1


class TestSummaries:
    def test_summary_averages_only_answerable_questions(self, corpus: Corpus):
        hit = evaluate_question(_question(id="a"), corpus, [_chunk("wi-940-new", BATTERY_TEXT)], [], 0.7, False)
        miss = evaluate_question(_question(id="b"), corpus, [_chunk("wi-346")], [], 0.7, False)
        none = evaluate_question(
            _question(id="c", category=Category.UNANSWERABLE, provisions=()), corpus, [], [], 0.0, True,
        )
        summary = summarize([hit, miss, none])
        assert summary.recall_at_k == 0.5
        assert summary.mrr == 0.5
        assert summary.low_confidence_rate == pytest.approx(1 / 3)
        assert summary.low_confidence_answerable == 0.0
        assert summary.low_confidence_unanswerable == 1.0

    def test_context_recall_scores_the_passages_sent(self, corpus: Corpus):
        sent = _chunk("wi-940-new", BATTERY_TEXT)
        in_context = evaluate_question(_question(id="a"), corpus, [], [sent], 0.7, False)
        ranked_only = evaluate_question(_question(id="b"), corpus, [sent], [], 0.7, False)
        assert (in_context.recall_at_k, in_context.context_recall) == (0.0, 1.0)
        assert (ranked_only.recall_at_k, ranked_only.context_recall) == (1.0, 0.0)
        assert summarize([in_context, ranked_only]).context_recall == 0.5

    def test_chunk_coverage_reports_split_provisions(self):
        question = _question(exceptions=(INTRO_EXCEPTION,))
        chunks = [
            _chunk("wi-940-new", "940.60 Battery. Except as provided in s. 940.61: (1) BATTERY. Whoever causes"),
            _chunk("wi-940-new", "bodily harm to another is guilty of a Class A misdemeanor"),
        ]
        total, split = provision_chunk_coverage((question,), chunks)
        assert total == 2
        assert split == [BATTERY.citation]


class TestAbstentionCalibration:
    def test_holdout_keeps_source_editions_together(self):
        scores = [
            Score(f"{series}-{edition}", series, 0.90)
            for series in ("law-a", "law-b") for edition in ("old", "new")
        ] + [Score("absent-a", None, 0.10), Score("absent-b", None, 0.10)]
        calibration, held_out = split(scores)
        assert len(calibration) == len(held_out) == 3
        assert {s.source_series for s in calibration if s.source_series}.isdisjoint(
            s.source_series for s in held_out if s.source_series
        )

    def test_cutoff_respects_the_false_abstention_limit(self):
        scores = [Score(f"answer-{i}", "law", probability) for i, probability in enumerate([0.30] + [0.90] * 9)]
        scores += [Score("absent-a", None, 0.35), Score("absent-b", None, 0.90)]
        selected = operating_point(curve(scores))
        assert selected.threshold == 0.36
        assert selected.answerable_flagged == selected.unanswerable_flagged == 1


# ---------------------------------------------------------------------------
# Label shape
# ---------------------------------------------------------------------------

class TestLabelShape:
    def test_unanswerable_question_rejects_provisions(self):
        with pytest.raises(ValidationError):
            _question(category=Category.UNANSWERABLE)

    def test_exception_question_requires_exceptions(self):
        with pytest.raises(ValidationError):
            _question(category=Category.EXCEPTION)

    def test_jurisdiction_codes_follow_the_source_contract(self):
        with pytest.raises(ValidationError):
            _question(jurisdiction="US-WI")


# ---------------------------------------------------------------------------
# The committed corpus and labels
# ---------------------------------------------------------------------------

class TestCommittedDataset:
    def test_corpus_files_match_pinned_hashes(self):
        assert verify_corpus_files(load_corpus()) == []

    def test_labels_are_consistent_with_the_corpus(self):
        assert validate_labels(load_corpus(), load_questions()) == []

    def test_every_category_is_covered(self):
        assert {q.category for q in load_questions()} == set(Category)

    def test_validation_flags_a_superseded_citation_without_as_of(self):
        label = ProvisionLabel(
            citation="Wis. Stat. § 940.19(1)", provision_id="us-wi:statutes:940.19",
            document="wi-stats-ch940-2021-22", quotes=("940.19",),
        )
        problems = validate_labels(load_corpus(), (_question(provisions=(label,)),))
        assert any("superseded" in p for p in problems)

    @pytest.mark.parametrize("provision_id, problem", [
        ("us-mn:statutes:940.60", "is not in us-wi"),
        ("us-wi:session_laws:940.60", "is invalid"),
        ("us-wi:statutes:§ 940.60", "should be"),
    ])
    def test_validation_flags_a_malformed_provision_id(self, provision_id: str, problem: str):
        label = BATTERY.model_copy(update={"provision_id": provision_id, "document": "wi-stats-ch940-2023-24"})
        problems = validate_labels(load_corpus(), (_question(provisions=(label,)),))
        assert any(problem in p for p in problems)

    def test_every_quote_occurs_in_its_document(self):
        """Parses every corpus PDF and HTML file, so it takes about 20 seconds."""
        from backend.benchmark.corpus import chunk_corpus

        texts = {item.document.id: item.normalized_text for item in chunk_corpus(load_corpus())}
        assert find_missing_quotes(load_questions(), texts) == []


def test_bootstrap_uses_paired_series_and_excludes_unanswerable_questions():
    def scored(qid: str, series: str, recall: float, rank: int | None) -> ScoredQuestion:
        return {"id": qid, "source_series": series, "recall_at_k": recall, "first_relevant_rank": rank}

    baseline = [scored("a", "first", 0, None), scored("b", "first", 1, 1), scored("c", "second", 0.5, 2)]
    variant = [scored("c", "second", 0.5, 2), scored("b", "first", 0, None), scored("a", "first", 1, 1)]
    baseline.append({"id": "unanswered", "source_series": None, "recall_at_k": None, "first_relevant_rank": None})
    assert bootstrap_comparison([baseline, variant], draws=100) == [
        ((0.5, 0.5), (0.5, 0.5), (0, 0), (0, 0)),
        ((0.5, 0.5), (0.5, 0.5), (0, 0), (0, 0)),
    ]


def test_bootstrap_distinguishes_clear_improvements_from_zero_change():
    baseline: list[ScoredQuestion] = [
        {"id": qid, "source_series": qid, "recall_at_k": 0.0, "first_relevant_rank": None}
        for qid in ("a", "b")
    ]
    improved: list[ScoredQuestion] = [
        {**q, "recall_at_k": 1.0, "first_relevant_rank": 1} for q in baseline
    ]
    assert bootstrap_comparison([baseline, improved], draws=100)[1] == ((1, 1), (1, 1), (1, 1), (1, 1))


def test_bootstrap_requires_the_same_answerable_questions():
    first: list[ScoredQuestion] = [
        {"id": "a", "source_series": "first", "recall_at_k": 1.0, "first_relevant_rank": 1},
    ]
    with pytest.raises(ValueError, match="same answerable questions"):
        bootstrap_comparison([first, []], draws=100)


def test_benchmark_retries_the_question_after_an_embedding_connection_error(corpus: Corpus):
    question = _question()
    today = date(2026, 12, 20)
    result = evaluate_question(question, corpus, [], [], confidence=0.0, low_confidence=True)
    error = APIConnectionError(request=httpx.Request("POST", "https://example.test/embeddings"))
    with (
        patch("backend.benchmark.run._run_question", side_effect=[error, result]) as run_question,
        patch("backend.benchmark.run.time.sleep") as sleep,
    ):
        assert _run_question_with_retries(question, corpus, {}, 5, today) is result

    assert run_question.call_count == 2
    run_question.assert_called_with(question, corpus, {}, 5, today)
    sleep.assert_called_once_with(5)


def test_committed_questions_cover_the_indexed_states_and_source_types():
    questions = load_questions()
    corpus = load_corpus().by_id()
    assert len(questions) >= 150
    assert sum(q.category is Category.UNANSWERABLE for q in questions) >= 30
    cited_documents = {label.document for q in questions for label in q.provisions}
    covered = {
        (state_code(corpus[doc_id].jurisdiction), corpus[doc_id].source_type)
        for doc_id in cited_documents
    }
    assert {
        (state, source_type)
        for state in {"us-wi", "us-mn", "us-ia", "us-il"}
        for source_type in {"statute", "rule", "case_law", "policy"}
    } <= covered
