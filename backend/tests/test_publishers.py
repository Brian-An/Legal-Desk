"""Tests for the Wisconsin and Minnesota statute adapters (no network or API calls).

The fixtures are the publishers' own chapter pages, trimmed to a few
sections with their markup intact, plus copies carrying a made-up later
amendment. A mock transport serves them at the real publisher URLs, and a
deterministic bag-of-words embedding stands in for the embedding API, so
discovery, download, extraction, publishing, and scoped search all run for
real.
"""

import hashlib
import json
import math
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import httpx
import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from backend.benchmark.dataset import squash
from backend.config import settings
from backend.index.releases import IndexStore
from backend.ingestion.archive import Archive
from backend.ingestion.fetch import Fetcher
from backend.ingestion.publishers import (
    PUBLISHER_ADAPTERS,
    MinnesotaStatutesAdapter,
    WisconsinStatutesAdapter,
)
from backend.ingestion.state import SyncState
from backend.ingestion.sync import Syncer, SyncError
from backend.main import app
from backend.retrieval.hybrid_search import execute_hybrid_search, invalidate_corpus_cache
from backend.retrieval.query_expand import enhance_query
from backend.retrieval.scope import RetrievalScope
from backend.sources.models import (
    AsOfStatus,
    ProvisionRevision,
    RevisionStatus,
    SourceRegistry,
    resolve_as_of,
)
from backend.sources.registry import load_registry

FIXTURES = Path(__file__).parent / "fixtures" / "publishers"
WI = "https://docs.legis.wisconsin.gov"
MN = "https://www.revisor.mn.gov"

INITIAL = {
    f"{WI}/statutes/statutes/346?view=section": "wi-346.html",
    f"{WI}/statutes/statutes/968?view=section": "wi-968.html",
    f"{MN}/statutes/cite/169A/full": "mn-169A.html",
    f"{MN}/statutes/cite/626/full": "mn-626.html",
}
AMENDED = {
    **INITIAL,
    f"{WI}/statutes/statutes/346?view=section": "wi-346-amended.html",
    f"{MN}/statutes/cite/169A/full": "mn-169A-amended.html",
}
PDFS = {f"{WI}/document/statutes/{chapter}.pdf": f"%PDF-1.7 chapter {chapter} fixture".encode() for chapter in ("346", "968")}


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


def _pilot_registry() -> SourceRegistry:
    registry = load_registry()
    return SourceRegistry(
        schema_version=1,
        sources=tuple(registry.get(source_id) for source_id in ("wi-statutes", "mn-statutes")),
    )


class Publishers:
    """Serves the fixture pages at the publishers' URLs, the PDFs with ETags, and records requests."""

    def __init__(self):
        self.pages = dict(INITIAL)
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if url in PDFS:
            etag = '"' + hashlib.sha256(PDFS[url]).hexdigest()[:16] + '"'
            if request.headers.get("If-None-Match") == etag:
                return httpx.Response(304, headers={"ETag": etag})
            return httpx.Response(200, content=PDFS[url], headers={"ETag": etag})
        if url in self.pages:
            # Like both publishers, the HTML pages send no validators.
            return httpx.Response(200, content=(FIXTURES / self.pages[url]).read_bytes())
        return httpx.Response(404)


class Pilot:
    """A syncer for the pilot sources over the fixture publishers."""

    def __init__(self, tmp_path: Path):
        self.root = tmp_path / "index"
        self.publishers = Publishers()
        self.registry = _pilot_registry()
        self.embedded: list[str] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.embedded.extend(texts)
        return _embed(texts)

    def run(self, **kwargs):
        client = httpx.Client(transport=httpx.MockTransport(self.publishers.handler))
        fetcher = Fetcher(client, Archive(self.root / "archive"), min_interval=0, backoff=0, sleep=lambda _: None)
        state = SyncState(self.root / "state.sqlite3")
        try:
            return Syncer(self.registry, self.root, fetcher, state, embed=self.embed).run(**kwargs)
        finally:
            fetcher.close()
            state.close()

    @property
    def store(self) -> IndexStore:
        return IndexStore(self.root)

    def revisions(self, provision_id: str) -> list[ProvisionRevision]:
        store = self.store
        return [r for r in store.revisions(store.active_id()) if r.provision_id == provision_id]

    def search(self, query: str, scope: RetrievalScope) -> list[dict]:
        with patch("backend.retrieval.hybrid_search.generate_embeddings", side_effect=_embed):
            return execute_hybrid_search(enhance_query(query), scope, n_results=50)


@pytest.fixture
def pilot(tmp_path, monkeypatch) -> Pilot:
    pilot = Pilot(tmp_path)
    monkeypatch.setattr(settings, "INDEX_DIR", str(pilot.root))
    invalidate_corpus_cache()
    yield pilot
    invalidate_corpus_cache()


def _parse(adapter, source_id: str, fixture: str):
    return adapter.parse(_pilot_registry().get(source_id), (FIXTURES / fixture).read_bytes())


def _section(page, designation: str, **dates):
    matches = [
        s for s in page.sections
        if s.designation == designation and all(getattr(s, k) == v for k, v in dates.items())
    ]
    assert len(matches) == 1, [(s.designation, s.effective_start, s.effective_end) for s in matches]
    return matches[0]


# ---------------------------------------------------------------------------
# Parsing publisher pages
# ---------------------------------------------------------------------------


class TestWisconsinParser:
    def test_reads_sections_with_subsection_links_and_history(self):
        page = _parse(WisconsinStatutesAdapter(), "wi-statutes", "wi-346.html")
        assert (page.edition, page.publication_date) == ("2023-24", date(2026, 12, 4))

        reckless = _section(page, "346.62")
        assert reckless.heading == "Reckless driving."
        assert reckless.publisher_url == f"{WI}/document/statutes/346.62"
        assert reckless.history_note == "1987 a. 399; 1997 a. 135."
        assert [p.label for p in reckless.parts] == ["(1)", "(1)(a)", "(1)(b)", "(1)(c)", "(1)(d)", "(2)", "(2m)", "(3)", "(4)"]
        two = reckless.parts[5]
        assert two.url == f"{WI}/document/statutes/346.62(2)"
        assert two.text == "(2) No person may endanger the safety of any person or property by the negligent operation of a vehicle."
        # Annotations are editorial, not statutory text.
        assert "Annotation" not in reckless.text and "State v." not in reckless.text

    def test_effective_date_note_splits_the_prior_and_shown_text(self):
        page = _parse(WisconsinStatutesAdapter(), "wi-statutes", "wi-346.html")
        prior = _section(page, "346.505", effective_end=date(2027, 1, 4))
        shown = _section(page, "346.505", effective_start=date(2027, 1, 4))
        assert prior.effective_start is None and shown.effective_end is None
        assert "urges the police, sheriff’s and traffic departments" in prior.parts[0].text
        assert "urges the police department, sheriff’s office, and traffic departments" in shown.parts[0].text
        # Only the noted subsection differs.
        assert prior.parts[0].label == shown.parts[0].label == "(1)"
        assert prior.parts[1:] == shown.parts[1:]
        assert "Effective date" not in prior.text + shown.text

    def test_statutory_forms_link_the_chapter_pdf(self):
        page = _parse(WisconsinStatutesAdapter(), "wi-statutes", "wi-968.html")
        form = _section(page, "968.23")
        assert [(a.label, str(a.url)) for a in form.extra_anchors] == [("chapter PDF", f"{WI}/document/statutes/968.pdf")]
        # The form's lines stay in the text, in reading order.
        lines = form.text.split("\n")
        assert lines[1] == "STATE OF WISCONSIN,"
        assert lines[-1] == "...., Sheriff (or peace officer)"
        assert _section(page, "968.24").extra_anchors == ()

    def test_unrecognized_effective_date_note_fails(self):
        html = (FIXTURES / "wi-346.html").read_text().replace("is shown as amended eff.", "is shown as renumbered eff.")
        with pytest.raises(ValueError, match="346.505: unrecognized effective-date note"):
            WisconsinStatutesAdapter().parse(_pilot_registry().get("wi-statutes"), html.encode())

    def test_discovers_html_and_pdf_per_covered_chapter(self):
        files = WisconsinStatutesAdapter().discover(_pilot_registry().get("wi-statutes"), fetcher=None)
        assert [(f.format.value, f.url) for f in files] == [
            ("html", f"{WI}/statutes/statutes/346?view=section"),
            ("pdf", f"{WI}/document/statutes/346.pdf"),
            ("html", f"{WI}/statutes/statutes/968?view=section"),
            ("pdf", f"{WI}/document/statutes/968.pdf"),
        ]


class TestMinnesotaParser:
    def test_reads_sections_with_subdivision_fragments_and_history(self):
        page = _parse(MinnesotaStatutesAdapter(), "mn-statutes", "mn-169A.html")
        assert page.edition == "2026"

        dwi = _section(page, "169A.20")
        assert dwi.heading == "DRIVING WHILE IMPAIRED."
        assert dwi.publisher_url == f"{MN}/statutes/cite/169A.20"
        assert dwi.history_note.startswith("2000 c 478 art 1 s 7;")
        assert [(p.label, p.url_fragment) for p in dwi.parts[:2]] == [
            ("subd. 1", "stat.169A.20.1"), ("subd. 1a", "stat.169A.20.1a"),
        ]
        assert dwi.parts[0].text.startswith("Subdivision 1. Driving while impaired crime; motor vehicle. It is a crime")
        assert "§" not in dwi.text

        citation = _section(page, "169A.50")
        assert citation.parts[0].text == "Sections 169A.50 to 169A.53 may be cited as the Implied Consent Law."

    def test_repealed_stubs_become_repealed_revisions(self):
        repealed = _section(_parse(MinnesotaStatutesAdapter(), "mn-statutes", "mn-169A.html"), "169A.07")
        assert repealed.status is RevisionStatus.REPEALED
        assert repealed.text == "MS 2017 Supp [Repealed, 2018 c 183 s 6]"

    def test_effective_note_dates_the_section(self):
        page = _parse(MinnesotaStatutesAdapter(), "mn-statutes", "mn-626.html")
        reporting = _section(page, "626.5537")
        assert (reporting.effective_start, reporting.effective_end) == (date(2028, 1, 1), None)
        assert _section(page, "626.14").effective_start is None

    def test_unrecognized_note_fails(self):
        html = (FIXTURES / "mn-626.html").read_text().replace("is effective January 1, 2028", "applies from 2028")
        with pytest.raises(ValueError, match="626.5537: unrecognized note"):
            MinnesotaStatutesAdapter().parse(_pilot_registry().get("mn-statutes"), html.encode())

    def test_discovers_one_full_chapter_page_per_covered_chapter(self):
        files = MinnesotaStatutesAdapter().discover(_pilot_registry().get("mn-statutes"), fetcher=None)
        assert [f.url for f in files] == [f"{MN}/statutes/cite/169A/full", f"{MN}/statutes/cite/626/full"]


def test_registry_pilot_sources_have_adapters_and_stated_editions():
    registry = load_registry()
    for source_id in ("wi-statutes", "mn-statutes"):
        assert source_id in PUBLISHER_ADAPTERS
        assert registry.get(source_id).coverage.edition
    assert registry.get("wi-statutes").coverage.units == ("346", "968")
    assert registry.get("mn-statutes").coverage.units == ("169A", "626")


# ---------------------------------------------------------------------------
# Syncing the pilot
# ---------------------------------------------------------------------------


class TestPilotSync:
    def test_archives_every_file_and_indexes_sections(self, pilot):
        summary = pilot.run()
        assert summary.published
        assert (summary.files_downloaded, summary.documents) == (6, 6)
        manifest = pilot.store.active_manifest()
        formats = sorted(item.document.format.value for item in manifest.documents["wi-statutes"])
        assert formats == ["html", "html", "pdf", "pdf"]
        archive = Archive(pilot.root / "archive")
        for url, body in PDFS.items():
            (document,) = [
                item.document for item in manifest.documents["wi-statutes"]
                if str(item.document.locations[0].url) == url
            ]
            assert archive.verified_path(document.sha256, document.format).read_bytes() == body

        chunks = {row.id: row for row in pilot.store.keyword_rows(manifest.release_id)}
        (dwi,) = [r for r in pilot.revisions("us-mn:statutes:169a.20")]
        dwi_chunks = [row for row in chunks.values() if row.metadata["revision_id"] == dwi.revision_id]
        assert dwi_chunks and all(row.metadata["source_file"] == f"{MN}/statutes/cite/169A.20" for row in dwi_chunks)
        assert {row.metadata["title"] for row in dwi_chunks} == {"Minn. Stat. § 169A.20"}
        # The context header and heading line name the section in what is embedded.
        assert dwi_chunks[0].document.startswith("169A.20\n\n169A.20 DRIVING WHILE IMPAIRED.\nSubdivision 1.")
        # Repealed sections keep their provision but are not retrievable.
        (repealed,) = pilot.revisions("us-mn:statutes:169a.07")
        assert repealed.status is RevisionStatus.REPEALED
        assert not any(row.metadata["provision_id"] == "us-mn:statutes:169a.07" for row in chunks.values())

    def test_unchanged_sources_produce_no_new_embeddings_or_release(self, pilot):
        first = pilot.run()
        embedded = len(pilot.embedded)
        second = pilot.run()
        assert len(pilot.embedded) == embedded
        assert (second.embeddings_created, second.extractions_built) == (0, 0)
        assert second.embeddings_reused == first.embeddings_created
        assert not second.published and second.release_id == first.release_id
        assert second.files_not_modified == 2  # the PDFs; the HTML pages send no validators

    def test_republished_pages_with_unchanged_text_reuse_everything(self, pilot):
        first = pilot.run()
        # A new publication date changes the page bytes but no section text.
        original = (FIXTURES / "wi-968.html").read_text()
        republished = pilot.root.parent / "wi-968-republished.html"
        republished.write_text(original.replace("(Published 12-4-26)", "(Published 1-15-27)"))
        pilot.publishers.pages[f"{WI}/statutes/statutes/968?view=section"] = str(republished)

        second = pilot.run()
        assert second.embeddings_created == 0
        manifest = pilot.store.active_manifest()
        # The earlier copy holds no revision of its own, so it is not kept.
        assert sum(not item.current for item in manifest.documents["wi-statutes"]) == 0
        assert manifest.revision_count == pilot.store.active_manifest().revision_count
        assert second.revisions == first.revisions

    def test_source_links_open_the_intended_provisions(self, pilot):
        pilot.run()
        store = pilot.store
        pages = {url: BeautifulSoup((FIXTURES / name).read_bytes(), "html.parser") for url, name in INITIAL.items()}
        wi_targets = {
            a["href"] for soup in pages.values() for a in soup.select("div[data-section] > a.reference")
        }
        mn_ids = {tag["id"].strip() for soup in pages.values() for tag in soup.select("[id^='stat.']")}

        checked = 0
        for revision in store.revisions(store.active_id()):
            url = str(revision.publisher_url)
            designation = revision.provision_id.split(":")[2]
            if url.startswith(WI):
                assert urlsplit(url).path in wi_targets
                for anchor in revision.anchors:
                    if anchor.label == "chapter PDF":
                        assert str(anchor.url) in PDFS
                    else:
                        assert urlsplit(str(anchor.url)).path == f"/document/statutes/{revision.canonical_citation.split()[-1]}{anchor.label}"
                        assert urlsplit(str(anchor.url)).path in wi_targets
                        checked += 1
            else:
                assert url == f"{MN}/statutes/cite/{revision.canonical_citation.split()[-1]}"
                assert f"stat.{revision.canonical_citation.split()[-1]}" in mn_ids, designation
                for anchor in revision.anchors:
                    assert anchor.url_fragment in mn_ids
                    assert anchor.url_fragment.startswith(f"stat.{revision.canonical_citation.split()[-1]}.")
                    checked += 1
        assert checked > 20

    def test_missing_chapter_fails_without_publishing(self, pilot):
        del pilot.publishers.pages[f"{MN}/statutes/cite/626/full"]
        with pytest.raises(Exception, match="HTTP 404"):
            pilot.run()
        assert pilot.store.active_id() is None

    def test_unrecognized_note_stops_the_sync(self, pilot):
        broken = pilot.root.parent / "mn-626-broken.html"
        broken.write_text((FIXTURES / "mn-626.html").read_text().replace("is effective", "may take effect"))
        pilot.publishers.pages[f"{MN}/statutes/cite/626/full"] = str(broken)
        with pytest.raises(SyncError, match="626.5537: unrecognized note"):
            pilot.run()
        assert pilot.store.active_id() is None


# ---------------------------------------------------------------------------
# Replaying an amendment
# ---------------------------------------------------------------------------


class TestAmendmentReplay:
    def test_amendment_updates_current_text_and_keeps_the_earlier_version(self, pilot):
        first = pilot.run()
        pilot.publishers.pages = dict(AMENDED)
        second = pilot.run()
        assert second.published and second.release_id != first.release_id
        # Only the changed sections were embedded again.
        assert 0 < second.embeddings_created < first.embeddings_created

        # Minnesota states no effective dates: the earlier copy is kept, superseded.
        mn_dwi = pilot.revisions("us-mn:statutes:169a.20")
        assert len(mn_dwi) == 2
        manifest = pilot.store.active_manifest()
        earlier = [item for item in manifest.documents["mn-statutes"] if not item.current]
        assert [str(item.document.locations[0].url) for item in earlier] == [f"{MN}/statutes/cite/169A/full"]
        assert resolve_as_of(mn_dwi, date(2026, 12, 1)).status is AsOfStatus.UNKNOWN

        # Wisconsin states the date: both versions resolve by date.
        wi_reckless = pilot.revisions("us-wi:statutes:346.62")
        before = resolve_as_of(wi_reckless, date(2027, 1, 20))
        after = resolve_as_of(wi_reckless, date(2027, 3, 1))
        assert before.status is AsOfStatus.UNKNOWN  # the prior text's start is not stated
        assert after.status is AsOfStatus.IN_FORCE and "mobile phone" in after.revision.text
        assert any(r.effective_end == date(2027, 2, 1) and "mobile phone" not in r.text for r in wi_reckless)

    def test_exact_chat_lookup_uses_the_scoped_publisher_revision(self, pilot):
        pilot.run()
        pilot.publishers.pages = dict(AMENDED)
        assert pilot.run().published
        with (
            TestClient(app) as client,
            patch("backend.retrieval.scope.date", wraps=date) as calendar,
            patch("backend.retrieval.hybrid_search.generate_embeddings", side_effect=AssertionError("embedded")),
            patch("backend.api.routes.generate_response", side_effect=AssertionError("generated")),
        ):
            calendar.today.return_value = date(2027, 1, 15)
            query = "Wis. Stat. § 346.62(2)"
            prior = client.post("/api/chat", json={"query": query, "as_of": "2027-01-20"})
            amended = client.post("/api/chat", json={"query": query, "as_of": "2027-03-01"})
            clause = client.post("/api/chat", json={"query": "Minn. Stat. § 169A.20, subd. 1(2)"})

        assert prior.status_code == amended.status_code == clause.status_code == 200
        prior_data = prior.json()
        assert prior_data["evidence_status"] == "supported"
        assert "by the negligent operation of a vehicle." in prior_data["answer"]
        assert "mobile phone" not in prior_data["answer"]
        amended_data = amended.json()
        assert amended_data["evidence_status"] == "supported"
        assert "while holding a mobile phone" in amended_data["answer"]
        assert amended_data["provision"]["publisher_url"] == f"{WI}/document/statutes/346.62(2)"
        clause_data = clause.json()
        assert clause_data["evidence_status"] == "supported"
        assert "(2) the person is under the influence of a controlled substance" in clause_data["answer"]
        assert "(3) the person" not in clause_data["answer"]
        assert clause_data["provision"]["publisher_url"] == f"{MN}/statutes/cite/169A.20#stat.169A.20.1"

    @pytest.mark.parametrize(
        "question",
        json.loads((FIXTURES / "questions.json").read_text())["questions"],
        ids=lambda q: q["id"],
    )
    def test_labeled_questions_distinguish_the_two_states(self, pilot, question):
        pilot.run()
        if question["release"] == "amended":
            pilot.publishers.pages = dict(AMENDED)
            pilot.run()
        invalidate_corpus_cache()
        scope = RetrievalScope(
            question["jurisdiction"], date.fromisoformat(question["as_of"]), historical=question.get("historical", False),
        )
        results = pilot.search(question["question"], scope)
        assert {r["metadata"]["state_code"] for r in results} <= {question["jurisdiction"]}
        hits = [squash(r["document"]) for r in results if r["metadata"]["provision_id"] == question["provision_id"]]
        if question["expect"] is None:
            assert hits == []
            return
        assert any(squash(question["expect"]) in hit for hit in hits)
        if question.get("reject"):
            assert not any(squash(question["reject"]) in hit for hit in hits)
