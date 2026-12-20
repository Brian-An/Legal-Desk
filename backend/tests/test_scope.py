"""Tests for jurisdiction, agency, and as-of scoping across every retrieval path.

The regression corpus is published as a temporary index release with a
deterministic bag-of-words embedding, so vector search, BM25, and
cross-reference lookup all run for real without network access.
"""

import hashlib
import math
from datetime import date
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.benchmark.dataset import load_questions
from backend.config import settings
from backend.index.releases import IndexRecord, IndexStore
from backend.main import app
from backend.retrieval.context import build_context_window
from backend.retrieval.cross_ref import fetch_cross_referenced_chunks
from backend.retrieval.hybrid_search import (
    execute_hybrid_search,
    invalidate_corpus_cache,
)
from backend.retrieval.pipeline import retrieve
from backend.retrieval.query_expand import enhance_query
from backend.retrieval.scope import (
    RetrievalScope,
    mentioned_states,
    parse_as_of,
    resolve_scope,
    state_code,
)

TODAY = date(2026, 12, 7)


def _embed(texts: list[str]) -> list[list[float]]:
    """A deterministic bag-of-words embedding: shared words mean nearby vectors."""
    vectors = []
    for text in texts:
        vector = [0.0] * 64
        for word in text.lower().split():
            vector[int(hashlib.sha256(word.strip(".,;:?§()").encode()).hexdigest(), 16) % 64] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        vectors.append([v / norm for v in vector])
    return vectors


def _chunk(
    doc_id: str,
    text: str,
    state: str,
    statutes: str = "",
    chapters: str = "",
    start: int = 0,
    end: int = 0,
    superseded: bool = False,
    agency: str = "",
    source_type: str = "statute",
    access: str = "public",
    locality: str = "",
) -> dict:
    local = bool(agency or locality)
    return {
        "id": doc_id,
        "document": text,
        "metadata": {
            "doc_id": doc_id,
            "source_type": source_type,
            "jurisdiction": "local_department" if local else "state",
            "jurisdiction_code": locality or (f"{state}-{agency.split('-')[0]}" if agency else state),
            "state_code": state,
            "agency": agency,
            "access": access,
            "effective_start": start,
            "effective_end": end,
            "superseded": superseded,
            "title": doc_id,
            "source_file": f"{doc_id}.pdf",
            "chunk_index": 0,
            "start_page": 1,
            "end_page": 1,
            "context_header": doc_id,
            "statute_numbers": statutes,
            "case_citations": "",
            "chapter_numbers": chapters,
            "token_count": 40,
        },
    }


# Same-topic provisions in two states, a renumbered Wisconsin section with
# dated editions, an undated superseded edition, future-effective text, a
# Minnesota section that shares a Wisconsin section number, two agencies'
# policies on one topic, an agency's limited-access procedure, and two
# cities' ordinances on one topic.
CORPUS = [
    _chunk("wi-owi", "346.63 Operating under influence of intoxicant. No person may drive or operate "
           "a motor vehicle while under the influence of an intoxicant. For homicide by vehicle see § 940.01.",
           "us-wi", "346.63,940.01", "346"),
    _chunk("mn-dwi", "169A.20 Driving while impaired. It is a crime to drive or operate a motor vehicle "
           "while under the influence of alcohol.", "us-mn", "", "169A"),
    _chunk("wi-homicide", "940.01 First-degree intentional homicide. Whoever causes the death of another "
           "human being with intent to kill is guilty of a Class A felony.", "us-wi", "940.01(1)(a)", "940"),
    _chunk("mn-same-number", "940.01 Definitions for the Minnesota boating chapter. Watercraft means a "
           "contrivance used as a means of transport on water.", "us-mn", "940.01", "940"),
    _chunk("wi-battery-2021", "940.19 Battery. Whoever causes bodily harm to another by an act done with "
           "intent to cause bodily harm is guilty of a Class A misdemeanor.", "us-wi", "940.19", "940",
           start=20210101, end=20250810, superseded=True),
    _chunk("wi-battery-2025", "940.60 Battery. Whoever causes bodily harm to another by an act done with "
           "intent to cause bodily harm is guilty of a Class A misdemeanor.", "us-wi", "940.60", "940",
           start=20250810),
    _chunk("wi-battery-undated", "940.19 Battery (archive edition). Whoever causes bodily harm to another "
           "is guilty of a Class A misdemeanor.", "us-wi", "940.19", "940", superseded=True),
    _chunk("wi-owi-penalty-now", "346.65 Penalty for operating while intoxicated. A first offense is a "
           "civil forfeiture of not less than $150.", "us-wi", "346.65", "346", end=20270701),
    _chunk("wi-owi-penalty-2027", "346.65 Penalty for operating while intoxicated. A first offense is a "
           "civil forfeiture of not less than $300.", "us-wi", "346.65", "346", start=20270701),
    # An edition replaced by one posted before it takes effect: the sync records the replaced one's end.
    _chunk("wi-refusal-until-2027", "343.305 Implied consent. Refusing a chemical test revokes the operating "
           "privilege for one year.", "us-wi", "343.305", "343", start=20260101, end=20270301, superseded=True),
    _chunk("wi-refusal-2027", "343.305 Implied consent. Refusing a chemical test revokes the operating "
           "privilege for two years.", "us-wi", "343.305", "343", start=20270301),
    _chunk("madison-pursuit", "Vehicle pursuit policy. Officers may pursue only for a violent felony.",
           "us-wi", agency="madison-pd", source_type="policy"),
    _chunk("milwaukee-pursuit", "Vehicle pursuit policy. Officers may pursue for any felony or OWI.",
           "us-wi", agency="milwaukee-pd", source_type="policy"),
    _chunk("madison-pursuit-tactics", "Vehicle pursuit tactics. Stop sticks are deployed only by a "
           "trained officer at a staged location, under Wis. Stat. § 346.03.", "us-wi", "346.03",
           agency="madison-pd", source_type="policy", access="agency"),
    _chunk("madison-noise", "Noise ordinance. No person may operate a sound amplifier audible at 50 feet "
           "between 10 p.m. and 7 a.m.", "us-wi", locality="us-wi-madison", source_type="ordinance"),
    _chunk("milwaukee-noise", "Noise ordinance. No person may operate a sound amplifier audible at 100 feet "
           "between 11 p.m. and 7 a.m.", "us-wi", locality="us-wi-milwaukee", source_type="ordinance"),
]


@pytest.fixture()
def collection(tmp_path, monkeypatch):
    store = IndexStore(tmp_path)
    records = [
        IndexRecord(id=c["id"], document=c["document"], metadata=c["metadata"], embedding=vector)
        for c, vector in zip(CORPUS, _embed([c["document"] for c in CORPUS]), strict=True)
    ]
    manifest = store.stage(records, (), {}, "bag-of-words", collection_name="scope_regression")
    store.activate(manifest.release_id)
    monkeypatch.setattr(settings, "INDEX_DIR", str(tmp_path))
    invalidate_corpus_cache()
    with patch("backend.retrieval.hybrid_search.generate_embeddings", side_effect=_embed):
        yield store.open_active().collection
    invalidate_corpus_cache()


def _ids(results: list[dict]) -> set[str]:
    return {r["id"] for r in results}


def _search(query: str, scope: RetrievalScope) -> set[str]:
    return _ids(execute_hybrid_search(enhance_query(query), scope, n_results=20))


CURRENT_WI = RetrievalScope("us-wi", TODAY)
CURRENT_MN = RetrievalScope("us-mn", TODAY)


# ---------------------------------------------------------------------------
# One rule for ChromaDB and in-memory filtering
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("scope", [
    CURRENT_WI,
    CURRENT_MN,
    RetrievalScope("us-wi", date(2023, 6, 1), historical=True),
    RetrievalScope("us-wi", date(2019, 1, 1), historical=True),
    RetrievalScope("us-wi", date(2025, 8, 10), historical=True),
    RetrievalScope("us-wi", date(2027, 8, 1)),
    RetrievalScope("us-wi", TODAY, agency="madison-pd"),
    RetrievalScope("us-wi", TODAY, agency="madison-pd", authorized_agency="madison-pd"),
    RetrievalScope("us-wi", TODAY, agency="madison-pd", authorized_agency="milwaukee-pd"),
    RetrievalScope("us-wi", TODAY, locality="us-wi-madison"),
    RetrievalScope("us-wi", date(2023, 6, 1), historical=True, locality="us-wi-milwaukee", agency="milwaukee-pd"),
    RetrievalScope("us-il", TODAY),
], ids=str)
def test_chroma_where_matches_the_python_predicate(collection, scope):
    from_chroma = set(collection.get(where=scope.chroma_where())["ids"])
    in_memory = {c["id"] for c in CORPUS if scope.matches(c["metadata"])}
    assert from_chroma == in_memory


# ---------------------------------------------------------------------------
# Jurisdiction
# ---------------------------------------------------------------------------


class TestJurisdiction:
    def test_same_topic_in_two_states_stays_in_the_scoped_state(self, collection):
        query = "drive or operate a motor vehicle while under the influence"
        wi = _search(query, CURRENT_WI)
        mn = _search(query, CURRENT_MN)
        assert "wi-owi" in wi and "mn-dwi" not in wi
        assert "mn-dwi" in mn and not mn & {"wi-owi", "wi-homicide"}

    def test_bm25_ignores_out_of_scope_exact_matches(self, collection):
        # "169A.20" occurs only in the Minnesota chunk, so BM25 would rank it first unscoped.
        assert "mn-dwi" not in _search("169A.20 Driving while impaired", CURRENT_WI)

    def test_unindexed_state_retrieves_nothing(self, collection):
        assert _search("aggravated DUI", RetrievalScope("us-il", TODAY)) == set()

    def test_comparison_retrieves_each_state_separately(self, collection):
        resolution = resolve_scope(
            "Compare drunk driving laws in Wisconsin and Minnesota",
            indexed_jurisdictions={"us-wi", "us-mn"}, today=TODAY,
        )
        assert [s.jurisdiction for s in resolution.scopes] == ["us-wi", "us-mn"]

        result = retrieve("operate a motor vehicle under the influence", resolution.scopes)
        by_state = {e.scope.jurisdiction: e for e in result.evidence}
        assert {r["metadata"]["state_code"] for r in by_state["us-wi"].ranked} == {"us-wi"}
        assert {r["metadata"]["state_code"] for r in by_state["us-mn"].ranked} == {"us-mn"}
        # Combined passages keep both states, grouped in the order asked.
        states = [p["jurisdiction_code"] for p in result.passages]
        assert "us-wi" in states and "us-mn" in states
        assert states == sorted(states, key=["us-wi", "us-mn"].index)
        # Each scope gets half the context budget, so neither crowds out the other.
        assert all(e.context["total_tokens"] <= 2000 for e in result.evidence)


# ---------------------------------------------------------------------------
# Effective dates
# ---------------------------------------------------------------------------


class TestEffectiveDates:
    def test_current_query_excludes_superseded_and_future_text(self, collection):
        found = _search("battery bodily harm penalty operating while intoxicated", CURRENT_WI)
        assert {"wi-battery-2025", "wi-owi-penalty-now"} <= found
        assert not found & {"wi-battery-2021", "wi-battery-undated", "wi-owi-penalty-2027"}

    def test_replaced_edition_stays_current_until_its_recorded_end(self, collection):
        query = "implied consent refusing a chemical test revokes the operating privilege"
        assert {"wi-refusal-until-2027"} == _search(query, CURRENT_WI) & {"wi-refusal-until-2027", "wi-refusal-2027"}
        later = _search(query, RetrievalScope("us-wi", date(2027, 3, 1)))
        assert {"wi-refusal-2027"} == later & {"wi-refusal-until-2027", "wi-refusal-2027"}

    def test_future_date_includes_text_effective_by_then(self, collection):
        found = _search("penalty for operating while intoxicated", RetrievalScope("us-wi", date(2027, 8, 1)))
        assert "wi-owi-penalty-2027" in found and "wi-owi-penalty-now" not in found

    def test_historical_query_uses_the_edition_in_force(self, collection):
        found = _search("battery bodily harm", RetrievalScope("us-wi", date(2023, 6, 1), historical=True))
        assert found == {"wi-battery-2021"}

    def test_historical_query_switches_on_the_effective_date(self, collection):
        found = _search("battery bodily harm", RetrievalScope("us-wi", date(2025, 8, 10), historical=True))
        assert found == {"wi-battery-2025"}

    def test_historical_query_before_any_dated_edition_finds_nothing(self, collection):
        found = _search("battery bodily harm", RetrievalScope("us-wi", date(2019, 1, 1), historical=True))
        assert found == set()


# ---------------------------------------------------------------------------
# Cross-references
# ---------------------------------------------------------------------------


class TestCrossReferences:
    def test_same_section_number_in_another_state_is_not_followed(self, collection):
        chunks = fetch_cross_referenced_chunks(["940.01"], CURRENT_WI)
        assert _ids(chunks) == {"wi-owi", "wi-homicide"}

    def test_reference_resolves_in_the_citing_state(self, collection):
        assert _ids(fetch_cross_referenced_chunks(["940.01"], CURRENT_MN)) == {"mn-same-number"}

    def test_context_window_follows_references_within_scope(self, collection):
        owi = next(c for c in CORPUS if c["id"] == "wi-owi")
        context = build_context_window([owi], CURRENT_WI)
        assert context["cross_refs_followed"] == ["940.01"]
        assert [s["id"] for s in context["sources"]] == ["wi-owi", "wi-homicide"]

    def test_reference_skips_superseded_editions(self, collection):
        assert _ids(fetch_cross_referenced_chunks(["940.19"], CURRENT_WI)) == set()


# ---------------------------------------------------------------------------
# Agencies
# ---------------------------------------------------------------------------


class TestAgency:
    def test_no_agency_excludes_agency_policies(self, collection):
        assert not _search("vehicle pursuit policy", CURRENT_WI) & {"madison-pursuit", "milwaukee-pursuit"}

    def test_agency_sees_only_its_own_policy(self, collection):
        found = _search("vehicle pursuit policy", RetrievalScope("us-wi", TODAY, agency="madison-pd"))
        assert "madison-pursuit" in found and "milwaukee-pursuit" not in found

    def test_limited_access_needs_an_authenticated_member(self, collection):
        query = "vehicle pursuit tactics stop sticks"
        assert "madison-pursuit-tactics" not in _search(query, RetrievalScope("us-wi", TODAY, agency="madison-pd"))
        other = RetrievalScope("us-wi", TODAY, agency="madison-pd", authorized_agency="milwaukee-pd")
        assert "madison-pursuit-tactics" not in _search(query, other)
        member = RetrievalScope("us-wi", TODAY, agency="madison-pd", authorized_agency="madison-pd")
        assert "madison-pursuit-tactics" in _search(query, member)

    def test_membership_does_not_widen_the_agency_scope(self, collection):
        # A Madison member asking without an agency scope sees no agency documents.
        scope = RetrievalScope("us-wi", TODAY, authorized_agency="madison-pd")
        found = _search("vehicle pursuit tactics stop sticks", scope)
        assert not found & {"madison-pursuit", "madison-pursuit-tactics", "milwaukee-pursuit"}

    def test_cross_references_respect_access(self, collection):
        public = RetrievalScope("us-wi", TODAY, agency="madison-pd")
        assert not fetch_cross_referenced_chunks(["346.03"], public)
        member = RetrievalScope("us-wi", TODAY, agency="madison-pd", authorized_agency="madison-pd")
        assert [c["id"] for c in fetch_cross_referenced_chunks(["346.03"], member)] == ["madison-pursuit-tactics"]


# ---------------------------------------------------------------------------
# Municipal codes
# ---------------------------------------------------------------------------


class TestLocality:
    QUERY = "noise ordinance sound amplifier"

    def test_state_scope_excludes_every_city_code(self, collection):
        assert not _search(self.QUERY, CURRENT_WI) & {"madison-noise", "milwaukee-noise"}

    def test_locality_sees_only_its_own_code(self, collection):
        found = _search(self.QUERY, RetrievalScope("us-wi", TODAY, locality="us-wi-madison"))
        assert "madison-noise" in found and "milwaukee-noise" not in found

    def test_locality_keeps_state_law(self, collection):
        found = _search("drive or operate a motor vehicle", RetrievalScope("us-wi", TODAY, locality="us-wi-madison"))
        assert "wi-owi" in found

    def test_locality_must_be_within_the_state(self):
        with pytest.raises(ValueError, match="not within"):
            RetrievalScope("us-mn", TODAY, locality="us-wi-madison")


# ---------------------------------------------------------------------------
# Resolving the scope of a query
# ---------------------------------------------------------------------------


class TestResolveScope:
    INDEXED = {"us-wi", "us-mn", "us-ia"}

    def _resolve(self, query: str, **kwargs):
        kwargs.setdefault("indexed_jurisdictions", self.INDEXED)
        return resolve_scope(query, today=TODAY, **kwargs)

    def test_state_named_in_query(self):
        assert [s.jurisdiction for s in self._resolve("What is OWI in Wisconsin?").scopes] == ["us-wi"]

    def test_citation_forms_name_states(self):
        assert mentioned_states("Wis. Stat. § 346.63 and Minn. Stat. § 169A.20") == ["us-wi", "us-mn"]
        assert mentioned_states("625 ILCS 5/11-501") == ["us-il"]
        assert mentioned_states("2023 WI App 45") == ["us-wi"]

    def test_ambiguous_postal_codes_are_not_states(self):
        assert mentioned_states("Is a suspect IN custody when an officer says OR asks for ID?") == []

    def test_longer_state_names_win(self):
        assert mentioned_states("West Virginia and Arkansas") == ["us-wv", "us-ar"]

    def test_request_jurisdiction_applies_when_query_names_none(self):
        resolution = self._resolve("What is OWI?", jurisdiction="us-mn")
        assert [s.jurisdiction for s in resolution.scopes] == ["us-mn"]

    def test_query_state_overrides_request_jurisdiction(self):
        resolution = self._resolve("And in Iowa?", jurisdiction="us-wi")
        assert [s.jurisdiction for s in resolution.scopes] == ["us-ia"]

    def test_local_request_jurisdiction_scopes_its_state(self):
        resolution = self._resolve("What is OWI?", jurisdiction="us-wi-madison")
        assert [s.jurisdiction for s in resolution.scopes] == ["us-wi"]
        assert resolution.scopes[0].locality == "us-wi-madison"

    def test_locality_applies_only_to_its_own_state(self):
        resolution = self._resolve("Compare Wisconsin and Minnesota", jurisdiction="us-wi-madison")
        assert [(s.jurisdiction, s.locality) for s in resolution.scopes] == [
            ("us-wi", "us-wi-madison"), ("us-mn", None),
        ]
        resolution = self._resolve("And in Iowa?", jurisdiction="us-wi-madison")
        assert [(s.jurisdiction, s.locality) for s in resolution.scopes] == [("us-ia", None)]

    def test_authorized_agency_is_carried_to_every_scope(self):
        resolution = self._resolve(
            "Compare Wisconsin and Minnesota", agency="madison-pd", authorized_agency="madison-pd",
        )
        assert {s.authorized_agency for s in resolution.scopes} == {"madison-pd"}

    def test_single_state_index_needs_no_state(self):
        resolution = self._resolve("What is OWI?", indexed_jurisdictions={"us-wi"})
        assert [s.jurisdiction for s in resolution.scopes] == ["us-wi"]

    def test_multi_state_index_asks_for_the_state(self):
        resolution = self._resolve("What is OWI?")
        assert resolution.needs_jurisdiction
        assert resolution.jurisdiction_options == ("us-ia", "us-mn", "us-wi")

    def test_unindexed_state_is_noted(self):
        resolution = self._resolve("What is aggravated DUI in Illinois?")
        assert [s.jurisdiction for s in resolution.scopes] == ["us-il"]
        assert resolution.notes == ("No Illinois (us-il) sources are indexed.",)

    def test_current_by_default(self):
        scope = self._resolve("What is OWI in Wisconsin?").scopes[0]
        assert scope.as_of == TODAY and not scope.historical

    def test_past_date_is_historical(self):
        resolution = self._resolve("As of June 2023, what was battery in Wisconsin?")
        scope = resolution.scopes[0]
        assert scope.as_of == date(2023, 6, 1) and scope.historical
        assert resolution.notes == ('Read "June 2023" as 2023-06-01.',)

    def test_request_as_of_wins(self):
        scope = self._resolve("As of June 2023, Wisconsin battery?", as_of=date(2020, 2, 3)).scopes[0]
        assert scope.as_of == date(2020, 2, 3) and scope.historical

    def test_future_date_is_not_historical(self):
        scope = self._resolve("What will Wisconsin OWI penalties be on 2027-08-01?").scopes[0]
        assert scope.as_of == date(2027, 8, 1) and not scope.historical

    def test_agency_carries_into_every_scope(self):
        resolution = self._resolve("Pursuit in Wisconsin and Minnesota", agency="madison-pd")
        assert {s.agency for s in resolution.scopes} == {"madison-pd"}

    @pytest.mark.parametrize(("query", "expected"), [
        ("What was the law in 2019?", date(2019, 1, 1)),
        ("on March 3, 2021 or 2020-01-05", date(2021, 3, 3)),
        ("as of 2020-01-05", date(2020, 1, 5)),
        ("Sept. 9, 2024", date(2024, 9, 9)),
        ("What did 2023 WI App 45 hold?", None),
        ("Tell me about case 2023AP1664 decided in 2023AP", None),
        ("What is OWI?", None),
    ])
    def test_parse_as_of(self, query, expected):
        parsed = parse_as_of(query)
        assert (parsed.value if parsed else None) == expected

    def test_agrees_with_benchmark_labels(self):
        for question in load_questions():
            resolution = self._resolve(question.question, agency=question.agency)
            assert question.jurisdiction is not None, question.id
            assert [s.jurisdiction for s in resolution.scopes] == [state_code(question.jurisdiction)], question.id
            scope = resolution.scopes[0]
            assert scope.agency == question.agency, question.id
            assert (scope.as_of if scope.historical else None) == question.as_of, question.id


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


class TestChatScope:
    client = TestClient(app)

    def test_asks_for_the_state_when_the_index_has_several(self, collection):
        response = self.client.post("/api/chat", json={"query": "What is the penalty for OWI?"})
        data = response.json()
        assert response.status_code == 200
        assert data["evidence_status"] == "insufficient"
        assert data["scope"]["jurisdiction_options"] == ["us-mn", "us-wi"]
        assert "Which state's law" in data["answer"]

    def test_reports_an_unestablished_historical_version(self, collection):
        response = self.client.post("/api/chat", json={
            "query": "As of January 2019, what was battery in Wisconsin?",
        })
        data = response.json()
        assert data["evidence_status"] == "insufficient"
        assert data["scope"]["historical"] is True
        assert data["scope"]["as_of"] == "2019-01-01"
        assert "cannot establish which version" in data["answer"]

    def test_search_reports_its_scope(self, collection):
        response = self.client.post("/api/search", json={
            "query": "battery bodily harm", "jurisdiction": "us-wi", "as_of": "2023-06-01",
        })
        data = response.json()
        assert data["scope"]["jurisdictions"] == ["us-wi"]
        assert [r["id"] for r in data["results"]] == ["wi-battery-2021"]
