"""Tests for the API layer (routes, middleware, response format)."""

from dataclasses import replace
from datetime import date
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.config import MINILM_RERANK_MODEL, settings
from backend.main import app
from backend.generation.formatter import DISCLAIMER
from backend.retrieval.pipeline import RetrievalResult, ScopedEvidence
from backend.retrieval.scope import RetrievalScope


client = TestClient(app)

# Shared mock return values
_MOCK_ENHANCED = {
    "original": "What is OWI?",
    "corrected_text": "What is OWI (Operating While Intoxicated)?",
    "exact_keywords": [],
    "semantic_query": "What is OWI (Operating While Intoxicated)?",
    "chapter_hints": [],
}

_MOCK_SEARCH_RESULTS = [
    {
        "id": "c1",
        "document": "OWI is defined under section 346.63...",
        "metadata": {
            "doc_id": "c1",
            "source_type": "statute",
            "jurisdiction": "state",
            "superseded": False,
            "title": "statue_2",
            "source_file": "data/statues/statue_2.pdf",
            "statute_numbers": "346.63",
            "case_citations": "",
            "chapter_numbers": "346",
            "context_header": "Chapter 346 > § 346.63",
            "start_page": 1,
            "token_count": 50,
        },
        "rrf_score": 0.030,
        "boosted_score": 0.036,
    },
]

_MOCK_CONTEXT = {
    "context_text": "OWI is defined under section 346.63...",
    "sources": [{
        "id": "c1",
        "document": "OWI is defined under section 346.63...",
        "source_file": "data/statues/statue_2.pdf",
        "context_header": "Chapter 346 > § 346.63",
        "statute_numbers": "346.63",
        "source_type": "statute",
        "start_page": 1,
        "title": "statue_2",
    }],
    "cross_refs_followed": [],
    "total_tokens": 50,
}

_MOCK_LLM_RESPONSE = '{"answer_text": "OWI stands for Operating While Intoxicated under Wisconsin Statute 346.63.", "source_list": [{"title": "statue_2", "source_file": "data/statues/statue_2.pdf", "context_header": "Chapter 346 > § 346.63", "relevance": "Defines OWI"}]}'

_MOCK_FORMATTED = {
    "answer": f"OWI stands for Operating While Intoxicated under Wisconsin Statute 346.63.\n\n{DISCLAIMER}",
    "sources": [{"title": "statue_2", "source_file": "data/statues/statue_2.pdf", "context_header": "Chapter 346 > § 346.63", "relevance": "Defines OWI"}],
    "confidence_score": 0.75,
    "flags": {"LOW_CONFIDENCE": False, "OUTDATED_POSSIBLE": False, "JURISDICTION_NOTE": False, "USE_OF_FORCE_CAUTION": False},
    "disclaimer": DISCLAIMER,
}


_MOCK_RETRIEVAL = RetrievalResult(
    enhanced=_MOCK_ENHANCED,
    evidence=(ScopedEvidence(RetrievalScope("us-wi", date(2026, 12, 7)), _MOCK_SEARCH_RESULTS, _MOCK_CONTEXT),),
)


def _patch_retrieval():
    """Patches for scope resolution and retrieval against a Wisconsin-only index."""
    return [
        patch("backend.api.routes.indexed_jurisdictions", return_value={"us-wi"}),
        patch("backend.api.routes.retrieve", return_value=_MOCK_RETRIEVAL),
    ]


def _patch_pipeline():
    """Return a stack of patches for the full RAG pipeline."""
    return [
        *_patch_retrieval(),
        patch("backend.api.routes.generate_response", return_value=_MOCK_LLM_RESPONSE),
        patch("backend.api.routes.format_response", return_value=_MOCK_FORMATTED),
    ]


class TestHealthEndpoint:
    @patch("backend.api.routes.open_active_index")
    def test_health_returns_ok(self, mock_open_index):
        mock_open_index.return_value.collection.count.return_value = 42

        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["collection_count"] == 42

    @patch("backend.api.routes.open_active_index", side_effect=Exception("db down"))
    def test_health_degraded_on_error(self, mock_open_index):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "degraded"


class TestChatEndpoint:
    @pytest.mark.parametrize(
        ("model", "probability", "abstains"),
        [("custom", 0.49, True), ("custom", 0.50, False), ("", None, False)],
    )
    def test_reranker_cutoff(self, monkeypatch, model, probability, abstains):
        monkeypatch.setattr(settings, "RERANK_MODEL", model)
        monkeypatch.setattr(settings, "RERANK_ABSTENTION_THRESHOLD", 0.50)
        evidence = _MOCK_RETRIEVAL.evidence[0]
        if probability is None:
            ranked = [{**evidence.ranked[0], "boosted_score": 0.0033}]
        else:
            # Fused rank and reranker probability can order the hits differently.
            ranked = [
                {**evidence.ranked[0], "rerank_score": 0.01},
                {**evidence.ranked[0], "id": "c2", "boosted_score": 0.03, "rerank_score": probability},
            ]
        retrieval = replace(_MOCK_RETRIEVAL, evidence=(replace(evidence, ranked=ranked),))
        draft = '{"complete":true,"paragraphs":[{"text":"A supported answer.","citations":[{"passage":1,"excerpt":1}]}]}'

        with patch("backend.api.routes.indexed_jurisdictions", return_value={"us-wi"}), \
                patch("backend.api.routes.retrieve", return_value=retrieval), \
                patch("backend.api.routes.generate_response", return_value=draft) as generate:
            response = client.post("/api/chat", json={"query": "What is OWI?"})
        assert response.status_code == 200
        data = response.json()
        assert data["confidence_score"] == (0.33 if probability is None else probability)
        if abstains:
            generate.assert_not_called()
            assert data["evidence_status"] == "insufficient"
            assert "indexed sources" in data["answer"]
            assert data["flags"]["LOW_CONFIDENCE"]
            assert data["sources"] == data["answer_paragraphs"] == []
        else:
            generate.assert_called_once()
            assert data["evidence_status"] == "supported"
            assert data["flags"]["LOW_CONFIDENCE"] is (probability is None)

    def test_minilm_has_a_default_cutoff(self, monkeypatch):
        monkeypatch.setattr(settings, "RERANK_MODEL", MINILM_RERANK_MODEL)
        monkeypatch.setattr(settings, "RERANK_ABSTENTION_THRESHOLD", None)
        assert settings.rerank_abstention_threshold is not None

    def test_chat_success(self):
        patches = _patch_pipeline()
        for p in patches:
            p.start()
        try:
            resp = client.post("/api/chat", json={"query": "What is OWI?"})
            assert resp.status_code == 200
            data = resp.json()
            assert "answer" in data
            assert "sources" in data
            assert "confidence_score" in data
            assert "flags" in data
            assert "disclaimer" in data
            assert data["scope"]["jurisdictions"] == ["us-wi"]
        finally:
            for p in patches:
                p.stop()

    def test_chat_empty_query_returns_422(self):
        resp = client.post("/api/chat", json={"query": ""})
        assert resp.status_code == 422

    def test_chat_disclaimer_present(self):
        patches = _patch_pipeline()
        for p in patches:
            p.start()
        try:
            resp = client.post("/api/chat", json={"query": "What is OWI?"})
            data = resp.json()
            assert DISCLAIMER in data["disclaimer"]
        finally:
            for p in patches:
                p.stop()

    def test_chat_response_structure(self):
        patches = _patch_pipeline()
        for p in patches:
            p.start()
        try:
            resp = client.post("/api/chat", json={"query": "test query"})
            data = resp.json()
            # Verify flags structure
            flags = data["flags"]
            for key in ["LOW_CONFIDENCE", "OUTDATED_POSSIBLE", "JURISDICTION_NOTE", "USE_OF_FORCE_CAUTION"]:
                assert key in flags
            # Verify confidence score range
            assert 0.0 <= data["confidence_score"] <= 1.0
        finally:
            for p in patches:
                p.stop()


class TestSearchEndpoint:
    def _post(self, payload: dict):
        patches = _patch_retrieval()
        for p in patches:
            p.start()
        try:
            return client.post("/api/search", json=payload)
        finally:
            for p in patches:
                p.stop()

    def test_search_success(self):
        resp = self._post({"query": "OWI"})
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert "enhanced_query" in data
        assert data["scope"]["jurisdictions"] == ["us-wi"]
        assert len(data["results"]) > 0

    def test_search_result_structure(self):
        data = self._post({"query": "OWI"}).json()
        result = data["results"][0]
        assert "id" in result
        assert "document" in result
        assert "metadata" in result
        assert "score" in result

    def test_search_rejects_invalid_jurisdiction(self):
        resp = client.post("/api/search", json={"query": "OWI", "jurisdiction": "Wisconsin"})
        assert resp.status_code == 422

    def test_search_empty_query_returns_422(self):
        resp = client.post("/api/search", json={"query": ""})
        assert resp.status_code == 422
