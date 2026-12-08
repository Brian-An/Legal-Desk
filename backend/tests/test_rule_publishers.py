"""Exercise the rule publishers from catalog discovery through release and retrieval."""

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from backend.config import settings
from backend.generation.prompt import build_prompt
from backend.ingestion.sync import SyncError
from backend.retrieval.context import build_context_window
from backend.retrieval.cross_ref import fetch_cross_referenced_chunks
from backend.retrieval.hybrid_search import invalidate_corpus_cache
from backend.retrieval.scope import RetrievalScope
from backend.sources.models import AsOfStatus, resolve_as_of
from backend.tests.publisher_harness import (
    FIXTURES,
    MN,
    RULE_PAGES,
    RULE_PAGES_AMENDED,
    RULE_PDFS,
    STATUTE_PAGES,
    STATUTE_PDFS,
    WI,
    Pilot,
)

RULE_SOURCES = ("wi-admin-code", "mn-rules")
WI_TEST = "us-wi:administrative_code:trans_311.06"
MN_TEST = "us-mn:administrative_code:7502.0425"


@pytest.fixture
def pilot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Pilot]:
    pilot = Pilot(
        tmp_path, (*RULE_SOURCES, "wi-statutes", "mn-statutes"),
        {**STATUTE_PAGES, **RULE_PAGES}, {**STATUTE_PDFS, **RULE_PDFS},
    )
    monkeypatch.setattr(settings, "INDEX_DIR", str(pilot.root))
    invalidate_corpus_cache()
    yield pilot
    invalidate_corpus_cache()


def test_discovers_chapters_and_preserves_parent_and_pinpoint_links(pilot: Pilot):
    first = pilot.run()
    assert first.published
    manifest = pilot.store.active_manifest()
    for source_id in RULE_SOURCES:
        assert sorted(item.document.format.value for item in manifest.documents[source_id]) == [
            "html", "html", "pdf", "pdf",
        ]
    requested = {str(request.url) for request in pilot.publishers.requests}
    assert {
        f"{WI}/code/admin_code", f"{MN}/rules/numerical/",
        f"{MN}/rules/7502/", f"{MN}/rules/6700/",
    } <= requested

    (wi,) = pilot.revisions(WI_TEST)
    assert [str(level.url) for level in wi.hierarchy] == [
        f"{WI}/code/admin_code/trans", f"{WI}/code/admin_code/trans/311",
    ]
    assert str(wi.publisher_url) == f"{WI}/document/administrativecode/Trans%20311.06"
    assert any(str(anchor.url) == f"{wi.publisher_url}(3)(a)" for anchor in wi.anchors)

    (mn,) = pilot.revisions("us-mn:administrative_code:6700.0601")
    assert [str(level.url) for level in mn.hierarchy[:2]] == [
        f"{MN}/rules/agency/163", f"{MN}/rules/6700/",
    ]
    assert str(mn.publisher_url) == f"{MN}/rules/6700.0601"
    assert any(
        a.label == "subp. 1, item A" and a.url_fragment == "rule.6700.0601.1.A"
        for a in mn.anchors
    )

    unchanged = pilot.run()
    assert unchanged.release_id == first.release_id
    assert not unchanged.published
    assert (unchanged.embeddings_created, unchanged.extractions_built) == (0, 0)


def test_amendments_keep_effective_dates_separate_from_postings(pilot: Pilot):
    initial = pilot.run()
    pilot.publishers.pages.update(RULE_PAGES_AMENDED)
    amended = pilot.run()
    assert amended.published and amended.release_id != initial.release_id
    assert 0 < amended.embeddings_created < initial.embeddings_created
    manifest = pilot.store.active_manifest()
    mn_pdf_urls = [
        str(item.document.locations[0].url)
        for item in manifest.documents["mn-rules"]
        if item.current and item.document.format.value == "pdf"
    ]
    assert f"{MN}/rules/pdf/7502/2027-01-12%2009:15:02+00:00" in mn_pdf_urls

    boundary = date(2027, 1, 1)
    wi = pilot.revisions(WI_TEST)
    before = resolve_as_of(wi, date(2026, 12, 31))
    after = resolve_as_of(wi, boundary)
    assert before.status is after.status is AsOfStatus.IN_FORCE
    assert before.revision.effective_end == after.revision.effective_start == boundary
    assert after.revision.updates[-1].effective_date == boundary
    assert after.revision.publication_date is None

    for day, revision in [(date(2026, 12, 31), before.revision), (boundary, after.revision)]:
        scope = RetrievalScope("us-wi", day, historical=True)
        results = pilot.search("Trans 311.06 breath test observation period", scope)
        assert {hit["metadata"]["revision_id"] for hit in results if hit["metadata"]["provision_id"] == WI_TEST} == {
            revision.revision_id,
        }

    older, newer = sorted(pilot.revisions(MN_TEST), key=lambda r: r.publication_date or date.min)
    assert (older.publication_date, newer.publication_date) == (date(2012, 3, 20), date(2027, 1, 12))
    assert "Intoxilyzer 9000" in newer.text and "Intoxilyzer 9000" not in older.text
    assert newer.updates[-1].citation == "51 SR 812"
    assert newer.updates[-1].effective_date is None
    assert all(r.effective_start is None and r.effective_end is None for r in (older, newer))
    assert resolve_as_of([older, newer], date(2027, 2, 1)).status is AsOfStatus.UNKNOWN


def test_missing_part_leaves_the_active_release_in_place(pilot: Pilot, tmp_path: Path):
    first = pilot.run()
    page = BeautifulSoup((FIXTURES / "mn-rules-7502.html").read_bytes(), "html.parser")
    page.find(id="rule.7502.0425").decompose()
    broken = tmp_path / "missing-part.html"
    broken.write_text(str(page))
    pilot.publishers.pages[f"{MN}/rules/7502/full"] = str(broken)
    with pytest.raises(SyncError, match=r"table of parts lists 7502\.0425"):
        pilot.run()
    assert pilot.store.active_id() == first.release_id


def test_statute_link_to_rule_keeps_its_collection(pilot: Pilot, tmp_path: Path):
    # A synthetic publisher link exercises the reverse of a rule's authority citation.
    html = (FIXTURES / "mn-169A.html").read_text()
    linked = tmp_path / "mn-169A-with-rule-link.html"
    linked.write_text(html.replace(
        "The commissioner may adopt rules to carry out the provisions of this chapter.",
        'The commissioner may adopt rules to carry out the provisions of this chapter. '
        'See <a href="/rules/7502.0425">Minnesota Rules, part 7502.0425</a>.',
        1,
    ))
    pilot.publishers.pages[f"{MN}/statutes/cite/169A/full"] = str(linked)
    pilot.run()
    (statute,) = pilot.revisions("us-mn:statutes:169a.75")
    (rule,) = pilot.revisions(MN_TEST)
    assert rule.provision_id in statute.cites
    assert statute.provision_id in rule.cites
    assert str(rule.publisher_url) == f"{MN}/rules/7502.0425"


@pytest.mark.parametrize(
    "question",
    json.loads((FIXTURES / "rule-questions.json").read_text()),
    ids=lambda q: q["id"],
)
def test_rule_and_statute_keep_distinct_identities_in_answer_context(pilot: Pilot, question: dict[str, str]):
    pilot.run()
    scope = RetrievalScope(question["jurisdiction"], date(2026, 12, 8))
    results = pilot.search(question["question"], scope)
    hits = {}
    for result in results:
        hits.setdefault(result["metadata"]["provision_id"], result)
    selected = [hits[question["provision"]], hits[question["confuser"]]]
    expected = question["source_type"]
    actual = [hit["metadata"]["source_type"] for hit in selected]
    assert actual == [expected, "statute" if expected == "administrative_rule" else "administrative_rule"]

    sources = build_context_window(selected, scope)["sources"]
    prompt = build_prompt(question["question"], sources, (scope,))
    passages = json.loads(prompt.split("PASSAGES:\n", 1)[1].split("\n\nQUESTION:", 1)[0])
    assert {p["title"]: p["source_type"] for p in passages} == {
        hit["metadata"]["title"]: source_type for hit, source_type in zip(selected, actual, strict=True)
    }


@pytest.mark.parametrize(("jurisdiction", "statute", "rule"), [
    ("us-wi", "346.03", "us-wi:administrative_code:les_3.07"),
    ("us-mn", "169A.75", MN_TEST),
])
def test_statute_reference_resolves_to_statute_text(pilot: Pilot, jurisdiction: str, statute: str, rule: str):
    pilot.run()
    (revision,) = pilot.revisions(rule)
    target = f"{jurisdiction}:statutes:{statute.lower()}"
    assert target in revision.cites
    results = fetch_cross_referenced_chunks([statute], RetrievalScope(jurisdiction, date(2026, 12, 8)))
    assert results[0]["metadata"]["provision_id"] == target
    assert all(result["metadata"]["source_type"] == "statute" for result in results)
