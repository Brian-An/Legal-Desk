"""Tests for incremental sync, embedding reuse, and index publishing (no API calls).

A fake publisher serves a catalog page and statute files through
``httpx.MockTransport``; a fixture adapter reads them, and embeddings come
from a deterministic local function.
"""

import hashlib
import json
from datetime import UTC, date, datetime
from email.utils import format_datetime
from pathlib import Path

import httpx
import pytest
from bs4 import BeautifulSoup

from backend.config import settings
from backend.index.releases import (
    IndexNotPublishedError,
    IndexStore,
    ReleaseManifest,
    open_active_index,
)
from backend.index.validate import ReleaseValidationError, validate_release
from backend.ingestion.adapters import DiscoveredFile, LocalFolderAdapter, RelatedFiles
from backend.ingestion.archive import Archive, ArchiveError
from backend.ingestion.extract import Extraction, IndexedChunk, chunk_metadata
from backend.ingestion.fetch import (
    CachedResponse,
    Fetcher,
    FetchError,
    HostRateLimiter,
    parse_retry_after,
)
from backend.ingestion.state import SyncState
from backend.ingestion.sync import Syncer, SyncError
from backend.retrieval.hybrid_search import get_corpus_snapshot, invalidate_corpus_cache
from backend.sources.models import (
    FileFormat,
    ProvisionRevision,
    SourceDocument,
    SourceLocation,
    SourceRegistry,
    SourceRegistryEntry,
    make_provision_id,
)

HOST = "https://wi.example.org"
CATALOG = f"{HOST}/statutes"

CHAPTER_900 = """<html><body>
<section id="900.10" data-effective="2021-07-01"><h2>900.10 Fixture speed limit.</h2>
<p>(1) No person may drive faster than 55 miles per hour on a fixture road.</p></section>
<section id="900.20" data-effective="2019-01-01"><h2>900.20 Fixture lamp rule.</h2>
<p>(1) Every fixture vehicle shall display one lamp.</p></section>
</body></html>"""

CHAPTER_900_AMENDED = CHAPTER_900.replace("55 miles", "65 miles").replace("2021-07-01", "2024-03-01")

CHAPTER_901 = """<html><body>
<section id="901.01" data-effective="2020-01-01"><h2>901.01 Fixture permit.</h2>
<p>A fixture permit is valid for one year.</p></section>
</body></html>"""


def _registry(tmp_path: Path, units: tuple[str, ...] = ("900", "901")) -> SourceRegistry:
    return SourceRegistry.model_validate({
        "schema_version": 1,
        "sources": [
            {
                "source_id": "wi-fixture-statutes",
                "kind": "official",
                "publisher": "Fixture publisher",
                "jurisdiction": "us-wi",
                "collection": "statutes",
                "discovery_url": CATALOG,
                "formats": ["html"],
                "coverage": {"description": "Fixture chapters.", "units": list(units)},
                "update_signals": [{"kind": "http_validators"}],
            },
            {
                "source_id": "local-fixture-training",
                "kind": "local",
                "publisher": "Locally supplied",
                "jurisdiction": "us-wi",
                "collection": "training",
                "local_path": "training",
                "formats": ["html"],
                "coverage": {"description": "Fixture training notes."},
                "update_signals": [{"kind": "manual"}],
            },
        ],
    })


class FakePublisher:
    """Serves a catalog of chapter files with ETags, and records every request."""

    def __init__(self):
        self.files: dict[str, str] = {"900.html": CHAPTER_900, "901.html": CHAPTER_901}
        self.catalog_body: str | None = None
        self.file_overrides: dict[str, httpx.Response] = {}
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if url == CATALOG:
            body = self.catalog_body
            if body is None:
                body = "".join(f'<a href="/statutes/{name}">{name}</a>' for name in self.files)
            return httpx.Response(200, text=body)
        name = url.rsplit("/", 1)[1]
        if name in self.file_overrides:
            return self.file_overrides[name]
        if name not in self.files:
            return httpx.Response(404)
        etag = '"' + hashlib.sha256(self.files[name].encode()).hexdigest()[:16] + '"'
        if request.headers.get("If-None-Match") == etag:
            return httpx.Response(304, headers={"ETag": etag})
        return httpx.Response(200, text=self.files[name], headers={"ETag": etag})

    def file_requests(self) -> list[httpx.Request]:
        return [r for r in self.requests if str(r.url) != CATALOG]


class FixtureStatuteAdapter:
    """Reads the fake publisher: one revision and one chunk per <section>."""

    version = "fixture-1"

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        soup = BeautifulSoup(fetcher.get_bytes(str(entry.discovery_url)), "html.parser")
        return [DiscoveredFile(format=FileFormat.HTML, url=f"{HOST}{a['href']}") for a in soup.find_all("a")]

    def requirements(self, entry: SourceRegistryEntry, document: SourceDocument, path: Path) -> list[DiscoveredFile]:
        return []

    def extract(
        self,
        entry: SourceRegistryEntry,
        document: SourceDocument,
        path: Path,
        location: SourceLocation,
        related: RelatedFiles,
    ) -> Extraction:
        soup = BeautifulSoup(path.read_text(), "html.parser")
        revisions, chunks = [], []
        for section in soup.find_all("section"):
            designation = section["id"]
            heading = section.h2.get_text(strip=True)
            body = section.p.get_text(strip=True)
            revision = ProvisionRevision(
                provision_id=make_provision_id(entry.jurisdiction, entry.collection, designation),
                text=body,
                canonical_citation=f"Wis. Stat. § {designation}",
                heading=heading,
                publisher_url=f"{location.url}#{designation}",
                source_sha256=document.sha256,
                effective_start=date.fromisoformat(section["data-effective"]),
            )
            chunk_id = f"{revision.revision_id}#0"
            revisions.append(revision)
            chunks.append(IndexedChunk(
                id=chunk_id,
                revision_id=revision.revision_id,
                document=f"{heading}\n\n{body}",
                metadata=chunk_metadata(entry, revision, location, chunk_id, {"superseded": False}),
            ))
        return Extraction(revisions=tuple(revisions), chunks=tuple(chunks))

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""


def fake_embed(texts: list[str]) -> list[list[float]]:
    return [[b / 255 for b in hashlib.sha256(t.encode()).digest()[:8]] for t in texts]


class Harness:
    """A syncer over the fake publisher and a temporary index directory."""

    def __init__(self, tmp_path: Path, registry: SourceRegistry | None = None):
        self.tmp_path = tmp_path
        self.publisher = FakePublisher()
        self.registry = registry or _registry(tmp_path)
        self.root = tmp_path / "index"
        self.embedded: list[str] = []
        training = tmp_path / "training"
        training.mkdir(exist_ok=True)
        (training / "pursuit.html").write_text(
            "<html><body><h1>PURSUIT POLICY</h1><p>Officers end a pursuit when the risk "
            "to the public outweighs the need to apprehend.</p></body></html>"
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.embedded.extend(texts)
        return fake_embed(texts)

    def syncer(self, embed=None) -> Syncer:
        archive = Archive(self.root / "archive")
        client = httpx.Client(transport=httpx.MockTransport(self.publisher.handler))
        fetcher = Fetcher(client, archive, min_interval=0, backoff=0, sleep=lambda _: None)
        state = SyncState(self.root / "state.sqlite3")
        return Syncer(
            self.registry,
            self.root,
            fetcher,
            state,
            adapters={
                "wi-fixture-statutes": FixtureStatuteAdapter(),
                "local-fixture-training": LocalFolderAdapter(repo_root=self.tmp_path),
            },
            embed=embed or self.embed,
            repo_root=self.tmp_path,
        )

    def run(self, **kwargs):
        syncer = self.syncer(kwargs.pop("embed", None))
        try:
            return syncer.run(**kwargs)
        finally:
            syncer.fetcher.close()
            syncer.state.close()

    @property
    def store(self) -> IndexStore:
        return IndexStore(self.root)

    def active_chunks(self) -> dict[str, dict]:
        store = self.store
        return {row.id: row.metadata for row in store.keyword_rows(store.active_id())}


@pytest.fixture
def harness(tmp_path) -> Harness:
    return Harness(tmp_path)


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------


class TestFetcher:
    def _fetcher(self, tmp_path, handler, **kwargs) -> tuple[Fetcher, list[float]]:
        sleeps: list[float] = []
        client = httpx.Client(transport=httpx.MockTransport(handler))
        kwargs.setdefault("min_interval", 0)
        kwargs.setdefault("backoff", 1.0)
        fetcher = Fetcher(client, Archive(tmp_path / "archive"), sleep=sleeps.append, **kwargs)
        return fetcher, sleeps

    def test_rate_limiter_spaces_requests_per_host(self):
        now = [0.0]
        sleeps: list[float] = []

        def sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds

        limiter = HostRateLimiter(2.0, clock=lambda: now[0], sleep=sleep)
        limiter.wait("a.example.org")
        limiter.wait("b.example.org")
        now[0] += 0.5
        limiter.wait("a.example.org")
        assert sleeps == [1.5]

    def test_retries_transient_failures_honoring_retry_after(self, tmp_path):
        responses = iter([
            httpx.Response(503, headers={"Retry-After": "7"}),
            httpx.Response(429),
            httpx.Response(200, content=b"<html>ok</html>"),
        ])
        fetcher, sleeps = self._fetcher(tmp_path, lambda request: next(responses))
        download = fetcher.download(f"{HOST}/a.html", FileFormat.HTML)
        assert download.downloaded
        assert sleeps == [7.0, 2.0]
        assert fetcher.archive.verified_path(download.sha256, FileFormat.HTML).read_bytes() == b"<html>ok</html>"

    def test_retries_transport_errors_then_gives_up(self, tmp_path):
        def handler(request):
            raise httpx.ConnectError("refused", request=request)

        fetcher, sleeps = self._fetcher(tmp_path, handler, max_attempts=3)
        with pytest.raises(FetchError, match="after 3 attempts"):
            fetcher.download(f"{HOST}/a.html", FileFormat.HTML)
        assert sleeps == [1.0, 2.0]

    def test_does_not_retry_client_errors(self, tmp_path):
        fetcher, sleeps = self._fetcher(tmp_path, lambda request: httpx.Response(404))
        with pytest.raises(FetchError, match="HTTP 404"):
            fetcher.download(f"{HOST}/a.html", FileFormat.HTML)
        assert sleeps == []

    def test_refuses_a_retry_after_beyond_the_limit(self, tmp_path):
        fetcher, _ = self._fetcher(
            tmp_path, lambda request: httpx.Response(429, headers={"Retry-After": "3600"}), max_retry_after=60,
        )
        with pytest.raises(FetchError, match="retry after 3600s"):
            fetcher.download(f"{HOST}/a.html", FileFormat.HTML)

    def test_parses_http_date_retry_after(self):
        now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        later = format_datetime(datetime(2026, 12, 7, 12, 0, 30, tzinfo=UTC), usegmt=True)
        assert parse_retry_after(later, now=now) == 30
        assert parse_retry_after("soon") is None

    def test_conditional_request_reuses_archived_copy(self, tmp_path):
        seen: list[httpx.Request] = []

        def handler(request):
            seen.append(request)
            if request.headers.get("If-None-Match") == '"v1"':
                return httpx.Response(304)
            headers = {"ETag": '"v1"', "Last-Modified": "Mon, 01 Dec 2026 00:00:00 GMT"}
            return httpx.Response(200, content=b"body", headers=headers)

        fetcher, _ = self._fetcher(tmp_path, handler)
        first = fetcher.download(f"{HOST}/a.html", FileFormat.HTML)
        cached = CachedResponse(first.sha256, first.etag, first.last_modified)
        second = fetcher.download(f"{HOST}/a.html", FileFormat.HTML, cached)
        assert (second.downloaded, second.sha256, second.etag) == (False, first.sha256, '"v1"')
        assert seen[1].headers["If-Modified-Since"] == "Mon, 01 Dec 2026 00:00:00 GMT"

    def test_missing_archive_copy_forces_a_full_download(self, tmp_path):
        seen: list[httpx.Request] = []

        def handler(request):
            seen.append(request)
            return httpx.Response(200, content=b"body", headers={"ETag": '"v1"'})

        fetcher, _ = self._fetcher(tmp_path, handler)
        stale = CachedResponse(sha256="0" * 64, etag='"v1"')
        assert fetcher.download(f"{HOST}/a.html", FileFormat.HTML, stale).downloaded
        assert "If-None-Match" not in seen[0].headers

    def test_rejects_an_empty_body(self, tmp_path):
        fetcher, _ = self._fetcher(tmp_path, lambda request: httpx.Response(200, content=b""))
        with pytest.raises(ArchiveError, match="empty"):
            fetcher.download(f"{HOST}/a.html", FileFormat.HTML)
        assert not any((tmp_path / "archive").rglob("*.html"))


class TestArchive:
    def test_detects_a_tampered_file(self, tmp_path):
        archive = Archive(tmp_path)
        sha256 = archive.store_chunks([b"original"], FileFormat.TEXT)
        archive.path_for(sha256, FileFormat.TEXT).write_bytes(b"altered")
        assert not archive.contains(sha256, FileFormat.TEXT)
        with pytest.raises(ArchiveError, match="hashes to"):
            archive.verified_path(sha256, FileFormat.TEXT)

    def test_local_file_is_copied_once(self, tmp_path):
        source = tmp_path / "a.txt"
        source.write_bytes(b"text")
        archive = Archive(tmp_path / "archive")
        sha256 = archive.store_file(source, FileFormat.TEXT)
        path = archive.path_for(sha256, FileFormat.TEXT)
        mtime = path.stat().st_mtime_ns
        assert archive.store_file(source, FileFormat.TEXT) == sha256
        assert path.stat().st_mtime_ns == mtime


class TestSyncState:
    def test_resyncing_a_location_keeps_its_first_retrieval(self, tmp_path):
        state = SyncState(tmp_path / "state.sqlite3")
        first = SourceLocation(url=f"{HOST}/a.html", retrieved_at=datetime(2026, 1, 1, tzinfo=UTC))
        again = SourceLocation(url=f"{HOST}/a.html", retrieved_at=datetime(2026, 2, 1, tzinfo=UTC))
        mirror = SourceLocation(url=f"{HOST}/b.html", retrieved_at=datetime(2026, 3, 1, tzinfo=UTC))

        def doc(location):
            return SourceDocument(sha256="a" * 64, source_id="s", format=FileFormat.HTML, locations=(location,))

        assert state.record_document(doc(first)).locations == (first,)
        assert state.record_document(doc(again)).locations == (first,)
        assert state.record_document(doc(mirror)).locations == (first, mirror)

    def test_embeddings_are_keyed_by_model(self, tmp_path):
        state = SyncState(tmp_path / "state.sqlite3")
        state.record_embeddings("model-a", {"h": [0.5, 0.25]})
        assert state.cached_embeddings("model-a", ["h", "missing"]) == {"h": [0.5, 0.25]}
        assert state.cached_embeddings("model-b", ["h"]) == {}


# ---------------------------------------------------------------------------
# Sync and publishing
# ---------------------------------------------------------------------------


class TestSync:
    def test_first_run_publishes_every_source(self, harness):
        summary = harness.run()
        assert summary.published
        assert summary.files_downloaded == 2 and summary.files_local == 1
        assert summary.embeddings_created == summary.chunks == 4
        assert harness.store.active_id() == summary.release_id

        chunks = harness.active_chunks()
        speed = next(m for m in chunks.values() if m["provision_id"] == "us-wi:statutes:900.10")
        assert speed["effective_start"] == 20210701 and speed["state_code"] == "us-wi"
        assert speed["publisher_url"] == f"{HOST}/statutes/900.html#900.10"
        assert speed["jurisdiction_code"] == "us-wi" and speed["superseded"] is False
        training = next(m for m in chunks.values() if m["source_id"] == "local-fixture-training")
        assert training["provision_id"] == "us-wi:training:pursuit"
        assert training["source_file"] == "training/pursuit.html"
        assert training["effective_start"] == 0 and training["agency"] == ""

    def test_unchanged_second_run_creates_no_embeddings(self, harness):
        first = harness.run()
        harness.embedded.clear()
        harness.publisher.requests.clear()

        second = harness.run()
        assert harness.embedded == []
        assert (second.embeddings_created, second.embeddings_reused) == (0, 4)
        assert (second.files_downloaded, second.files_not_modified) == (0, 2)
        assert second.extractions_built == 0
        assert not second.published and second.release_id == first.release_id
        assert all("If-None-Match" in r.headers for r in harness.publisher.file_requests())

    def test_amendment_publishes_and_keeps_the_earlier_revision(self, harness):
        first = harness.run()
        harness.publisher.files["900.html"] = CHAPTER_900_AMENDED
        harness.embedded.clear()

        second = harness.run()
        assert second.published and second.release_id != first.release_id
        # Only the amended section is new text.
        assert second.embeddings_created == 1 and harness.embedded[0].endswith("65 miles per hour on a fixture road.")

        speed = {
            m["effective_start"]: m
            for m in harness.active_chunks().values()
            if m["provision_id"] == "us-wi:statutes:900.10"
        }
        assert speed[20240301]["superseded"] is False
        assert speed[20210701]["superseded"] is True
        manifest = harness.store.active_manifest()
        flags = sorted(item.current for item in manifest.documents["wi-fixture-statutes"])
        assert flags == [False, True, True]

    def test_empty_catalog_leaves_the_active_index_intact(self, harness):
        first = harness.run()
        harness.publisher.catalog_body = "<html><body>Temporarily unavailable</body></html>"
        with pytest.raises(SyncError, match="discovery found no files"):
            harness.run()
        assert harness.store.active_id() == first.release_id

    def test_incomplete_catalog_fails_validation_and_keeps_the_active_index(self, harness):
        first = harness.run()
        del harness.publisher.files["901.html"]
        with pytest.raises(ReleaseValidationError) as failure:
            harness.run()
        problems = "\n".join(failure.value.problems)
        assert "us-wi:statutes:901.01" in problems
        assert "covered units 901" in problems
        assert harness.store.active_id() == first.release_id
        assert sorted(p.name for p in harness.store.releases_dir.iterdir()) == [first.release_id]

    def test_empty_file_response_leaves_the_active_index_intact(self, harness):
        first = harness.run()
        harness.publisher.files["900.html"] = CHAPTER_900_AMENDED
        harness.publisher.file_overrides["900.html"] = httpx.Response(200, content=b"")
        with pytest.raises(ArchiveError, match="empty"):
            harness.run()
        assert harness.store.active_id() == first.release_id

    def test_allow_removals_publishes_a_deliberate_removal(self, tmp_path):
        harness = Harness(tmp_path, _registry(tmp_path, units=("900",)))
        harness.run()
        del harness.publisher.files["901.html"]
        with pytest.raises(ReleaseValidationError):
            harness.run()
        assert harness.run(allow_removals=True).published

    def test_failed_embedding_batch_resumes_without_re_embedding(self, harness, monkeypatch):
        monkeypatch.setattr(settings, "EMBEDDING_BATCH_SIZE", 1)
        calls = []

        def flaky(texts):
            calls.append(texts)
            if len(calls) == 3:
                raise RuntimeError("rate limited")
            return fake_embed(texts)

        with pytest.raises(RuntimeError, match="rate limited"):
            harness.run(embed=flaky)
        assert harness.store.active_id() is None

        summary = harness.run()
        assert (summary.embeddings_reused, summary.embeddings_created) == (2, 2)
        assert summary.extractions_reused == 3 and summary.published

    def test_syncing_one_source_carries_the_others_forward(self, harness):
        harness.run()
        (harness.tmp_path / "training" / "pursuit.html").write_text(
            "<html><body><h1>PURSUIT POLICY</h1><p>Revised pursuit guidance.</p></body></html>"
        )
        harness.publisher.requests.clear()
        summary = harness.run(source_ids=["local-fixture-training"])
        assert summary.published and harness.publisher.requests == []
        sources = {m["source_id"] for m in harness.active_chunks().values()}
        assert sources == {"wi-fixture-statutes", "local-fixture-training"}

    def test_parse_failure_names_the_file_and_publishes_nothing(self, harness):
        (harness.tmp_path / "training" / "empty.html").write_text("<html><body>   </body></html>")
        with pytest.raises(SyncError, match="training/empty.html"):
            harness.run()
        assert harness.store.active_id() is None


class TestReleases:
    def test_rollback_restores_the_previous_release_for_serving(self, harness, monkeypatch):
        first = harness.run()
        harness.publisher.files["900.html"] = CHAPTER_900_AMENDED
        second = harness.run()
        monkeypatch.setattr(settings, "INDEX_DIR", str(harness.root))
        invalidate_corpus_cache()

        assert open_active_index().release_id == second.release_id
        assert len(get_corpus_snapshot().ids) == 5

        assert harness.store.rollback() == first.release_id
        active = open_active_index()
        assert active.release_id == first.release_id and active.collection.count() == 4
        assert len(get_corpus_snapshot().ids) == 4
        assert harness.store.previous_id() == second.release_id

    def test_open_active_index_requires_a_published_release(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "INDEX_DIR", str(tmp_path))
        with pytest.raises(IndexNotPublishedError, match="backend.ingestion.sync"):
            open_active_index()

    def test_prune_keeps_the_active_and_rollback_releases(self, harness, monkeypatch):
        monkeypatch.setattr(settings, "INDEX_RELEASES_TO_KEEP", 2)
        ids = [harness.run().release_id]
        for speed in ("65", "70", "75"):
            harness.publisher.files["900.html"] = CHAPTER_900.replace("55", speed)
            ids.append(harness.run(allow_removals=True).release_id)
        remaining = sorted(p.name for p in harness.store.releases_dir.iterdir())
        assert remaining == ids[-2:]
        assert harness.store.rollback() == ids[-2]

    def test_activate_refuses_an_incomplete_release(self, harness):
        (harness.store.releases_dir / "partial").mkdir(parents=True)
        with pytest.raises(ValueError, match="incomplete"):
            harness.store.activate("partial")


class TestValidation:
    def _revalidate(self, harness, **changes) -> list[str]:
        store = harness.store
        manifest = store.active_manifest()
        return validate_release(
            store,
            manifest.model_copy(update=changes),
            registry=harness.registry,
            archive=Archive(harness.root / "archive"),
        )

    def test_published_release_is_valid(self, harness):
        harness.run()
        assert self._revalidate(harness) == []

    def test_count_mismatch_is_reported(self, harness):
        harness.run()
        problems = self._revalidate(harness, record_count=99)
        assert any("vector index has 4 chunks, expected 99" in p for p in problems)

    def test_publisher_link_must_match_the_source_host(self, harness):
        harness.run()
        store = harness.store
        path = store.release_dir(store.active_id()) / "revisions.jsonl"
        lines = path.read_text().replace("wi.example.org/statutes/900.html#", "evil.example.com/900.html#")
        path.write_text(lines)
        problems = self._revalidate(harness)
        assert any("evil.example.com" in p for p in problems)

    def test_tampered_archive_is_reported(self, harness):
        harness.run()
        archived = next((harness.root / "archive").rglob("*.html"))
        archived.write_text("altered")
        assert any("hashes to" in p for p in self._revalidate(harness))

    def test_manifest_round_trips(self, harness):
        harness.run()
        manifest = harness.store.active_manifest()
        assert ReleaseManifest.model_validate_json(manifest.model_dump_json()) == manifest
        status = json.loads(manifest.model_dump_json())
        assert status["record_count"] == 4
