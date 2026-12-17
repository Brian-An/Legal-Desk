"""Tests for cross-encoder reranking, MMR ordering, and how they feed ranking and confidence."""

from datetime import date
from unittest.mock import patch

import pytest

from backend.config import settings
from backend.generation.formatter import compute_response_metadata
from backend.retrieval.mmr import mmr_order
from backend.retrieval.pipeline import RetrievalResult, ScopedEvidence, rank
from backend.retrieval.rerank import rerank, windows
from backend.retrieval.scope import RetrievalScope

_ENHANCED = {"original": "test", "corrected_text": "test", "exact_keywords": [], "chapter_hints": []}


def _hit(chunk_id: str, score: float, **extra) -> dict:
    return {"id": chunk_id, "document": f"text of {chunk_id}", "metadata": {}, "boosted_score": score, **extra}


class _Encoder:
    """Stands in for a TextCrossEncoder, scoring documents by a fixed logit each."""

    def __init__(self, logits: dict[str, float]):
        self.logits = logits
        self.queries: list[str] = []

    def rerank(self, query: str, documents: list[str]):
        self.queries.append(query)
        return [self.logits[d] for d in documents]


class TestRerank:
    def test_fuses_the_cross_encoder_ranking_into_rrf(self):
        candidates = [_hit(c, 0, rrf_score=s) for c, s in (("a", 1 / 61 + 1 / 61), ("b", 1 / 62), ("c", 1 / 63))]
        encoder = _Encoder({"text of a": -2.0, "text of b": 3.0, "text of c": 0.0})
        with patch("backend.retrieval.rerank._encoder", return_value=encoder):
            result = rerank("a query", candidates, "model")
        # b gains 1/61 and passes c; a, first in both searches, keeps the lead.
        assert [r["id"] for r in result] == ["a", "b", "c"]
        assert result[1]["rrf_score"] == pytest.approx(1 / 62 + 1 / 61)
        assert result[2]["rerank_score"] == pytest.approx(0.5)
        assert all(0 < r["rerank_score"] < 1 for r in result)
        assert encoder.queries == ["a query"]

    def test_scores_a_long_chunk_by_its_best_window(self):
        long = {"id": "long", "document": "940.01\n\nfiller\nanswer", "metadata": {"context_header": "940.01"}}
        short = {"id": "short", "document": "other", "metadata": {}}
        encoder = _Encoder({"940.01\n\nfiller": -3.0, "940.01\n\nanswer": 2.0, "other": 0.0})
        with patch("backend.retrieval.rerank._encoder", return_value=encoder), \
                patch("backend.retrieval.rerank.WINDOW_TOKENS", 1):
            result = rerank("q", [short, long], "model")
        assert result[0]["id"] == "long"
        assert result[0]["rerank_score"] == pytest.approx(1 / (1 + 2.718281828 ** -2.0))

    def test_empty_candidates_skip_the_model(self):
        with patch("backend.retrieval.rerank._encoder") as encoder:
            assert rerank("q", [], "model") == []
        encoder.assert_not_called()



class TestWindows:
    def test_packs_whole_lines_under_the_header(self):
        chunk = {
            "document": "Header\n\n(1) one two\n(2) three four\n(3) five",
            "metadata": {"context_header": "Header"},
        }
        assert windows(chunk, max_tokens=12) == ["Header\n\n(1) one two\n(2) three four", "Header\n\n(3) five"]

    def test_short_chunk_is_one_window(self):
        chunk = {"document": "just text", "metadata": {}}
        assert windows(chunk, max_tokens=384) == ["just text"]

    def test_overlong_line_gets_its_own_window(self):
        chunk = {"document": "short\n" + "word " * 50 + "\nend", "metadata": {}}
        assert len(windows(chunk, max_tokens=10)) == 3


class TestMMR:
    def test_lambda_one_keeps_the_order(self):
        ranked = [_hit("a", 3), _hit("b", 2), _hit("c", 1)]
        assert mmr_order(ranked, {"a": [1, 0], "b": [1, 0], "c": [0, 1]}, 1.0) == ranked

    def test_demotes_a_near_duplicate(self):
        ranked = [_hit("a", 1.0), _hit("a-overlap", 0.9), _hit("other", 0.8), _hit("tail", 0.5)]
        embeddings = {"a": [1, 0, 0], "a-overlap": [0.99, 0.1, 0], "other": [0, 1, 0], "tail": [0, 0, 1]}
        result = mmr_order(ranked, embeddings, 0.7)
        assert [r["id"] for r in result] == ["a", "other", "a-overlap", "tail"]

    def test_keeps_relevance_order_among_distinct_chunks(self):
        ranked = [_hit("a", 1.0), _hit("b", 0.9), _hit("c", 0.8)]
        embeddings = {"a": [1, 0, 0], "b": [0, 1, 0], "c": [0, 0, 1]}
        assert [r["id"] for r in mmr_order(ranked, embeddings, 0.5)] == ["a", "b", "c"]

    def test_chunk_without_embedding_counts_as_distinct(self):
        ranked = [_hit("a", 1.0), _hit("a-overlap", 0.9), _hit("unembedded", 0.8), _hit("tail", 0.5)]
        embeddings = {"a": [1, 0], "a-overlap": [1, 0], "tail": [0, 1]}
        result = mmr_order(ranked, embeddings, 0.7)
        assert [r["id"] for r in result] == ["a", "unembedded", "a-overlap", "tail"]

    def test_scores_are_left_unchanged(self):
        ranked = [_hit("a", 1.0), _hit("b", 0.9), _hit("c", 0.8)]
        result = mmr_order(ranked, {"a": [1, 0], "b": [1, 0], "c": [0, 1]}, 0.5)
        assert sorted(r["boosted_score"] for r in result) == [0.8, 0.9, 1.0]


class TestRank:
    @pytest.fixture(autouse=True)
    def _restore_settings(self):
        saved = settings.RERANK_MODEL, settings.MMR_LAMBDA
        yield
        settings.RERANK_MODEL, settings.MMR_LAMBDA = saved

    def test_reranks_with_the_corrected_query_before_keeping_n_results(self):
        settings.RERANK_MODEL, settings.MMR_LAMBDA = "model", 1.0
        candidates = [{"id": c, "document": f"text of {c}", "metadata": {}, "rrf_score": 0.03} for c in "abc"]
        encoder = _Encoder({"text of a": -1.0, "text of b": 0.0, "text of c": 2.0})
        enhanced = {**_ENHANCED, "corrected_text": "operating while intoxicated"}
        with patch("backend.retrieval.rerank._encoder", return_value=encoder):
            result = rank(candidates, enhanced, n_results=2)
        assert [r["id"] for r in result] == ["c", "b"]
        assert encoder.queries == ["operating while intoxicated"]

    def test_mmr_reorders_with_stored_embeddings(self):
        settings.RERANK_MODEL, settings.MMR_LAMBDA = "", 0.5
        candidates = [{"id": c, "document": "", "metadata": {}, "rrf_score": s} for c, s in
                      (("a", 0.03), ("a-overlap", 0.029), ("other", 0.028))]
        embeddings = {"a": [1.0, 0.0], "a-overlap": [1.0, 0.05], "other": [0.0, 1.0]}
        with patch("backend.retrieval.pipeline.chunk_embeddings", return_value=embeddings) as lookup:
            result = rank(candidates, _ENHANCED, n_results=3)
        assert [r["id"] for r in result] == ["a", "other", "a-overlap"]
        lookup.assert_called_once_with(["a", "a-overlap", "other"])

    def test_defaults_skip_reranking_and_mmr(self):
        settings.RERANK_MODEL, settings.MMR_LAMBDA = "", 1.0
        candidates = [{"id": "a", "document": "", "metadata": {}, "rrf_score": 0.03}]
        with patch("backend.retrieval.pipeline.rerank") as reranker, \
                patch("backend.retrieval.pipeline.chunk_embeddings") as lookup:
            rank(candidates, _ENHANCED, n_results=20)
        reranker.assert_not_called()
        lookup.assert_not_called()


class TestScopeMerge:
    def test_keeps_each_scopes_order(self):
        wi = RetrievalScope("us-wi", date(2026, 12, 7))
        mn = RetrievalScope("us-mn", date(2026, 12, 7))
        # MMR put "wi-b" ahead of the higher-scored "wi-c".
        wi_ranked = [_hit("wi-a", 0.9), _hit("wi-b", 0.2), _hit("wi-c", 0.5)]
        mn_ranked = [_hit("mn-a", 0.6), _hit("mn-b", 0.1)]
        result = RetrievalResult({}, (ScopedEvidence(wi, wi_ranked, {}), ScopedEvidence(mn, mn_ranked, {})))
        assert [r["id"] for r in result.ranked] == ["wi-a", "mn-a", "wi-b", "wi-c", "mn-b"]


class TestConfidenceScale:
    def _results(self, **extra) -> list[dict]:
        return [
            {"id": str(i), "document": "", "metadata": {"source_file": "f.pdf"}, **extra}
            for i in range(5)
        ]

    def test_rrf_scores_score_as_before(self):
        # Base 0.20, full top relevance 0.30, one distinct file 0.10.
        metadata = compute_response_metadata(self._results(boosted_score=0.04), "", {})
        assert metadata["confidence_score"] == pytest.approx(0.60)

    def test_reranked_scores_count_against_the_three_list_maximum(self):
        # 0.033 tops two-list RRF; the same score is two thirds of the
        # three-list maximum once the reranker's ranking is fused in.
        two_lists = compute_response_metadata(self._results(boosted_score=0.033), "", {})
        three_lists = compute_response_metadata(self._results(boosted_score=0.033, rerank_score=0.9), "", {})
        assert two_lists["confidence_score"] == pytest.approx(0.20 + 0.30 + 0.10)
        assert three_lists["confidence_score"] == pytest.approx(0.20 + 0.30 * 2 / 3 + 0.10)
