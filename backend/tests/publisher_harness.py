"""A fake publisher and a syncer over it, shared by the publisher adapter tests.

The fixtures are the publishers' own pages, trimmed to a few sections with
their markup intact, plus copies carrying a made-up later amendment. A mock
transport serves them at the real publisher URLs, and a deterministic
bag-of-words embedding stands in for the embedding API, so discovery,
download, extraction, publishing, and scoped search all run for real.
"""

import hashlib
import math
from pathlib import Path
from unittest.mock import patch

import httpx

from backend.index.releases import IndexStore
from backend.ingestion.archive import Archive
from backend.ingestion.fetch import Fetcher
from backend.ingestion.state import SyncState
from backend.ingestion.sync import Syncer, SyncSummary
from backend.retrieval.hybrid_search import execute_hybrid_search
from backend.retrieval.query_expand import enhance_query
from backend.retrieval.scope import RetrievalScope
from backend.sources.models import ProvisionRevision, SourceRegistry
from backend.sources.registry import load_registry

FIXTURES = Path(__file__).parent / "fixtures" / "publishers"
WI = "https://docs.legis.wisconsin.gov"
MN = "https://www.revisor.mn.gov"

STATUTE_PAGES = {
    f"{WI}/statutes/statutes/346?view=section": "wi-346.html",
    f"{WI}/statutes/statutes/968?view=section": "wi-968.html",
    f"{MN}/statutes/cite/169A/full": "mn-169A.html",
    f"{MN}/statutes/cite/626/full": "mn-626.html",
}
STATUTE_PAGES_AMENDED = {
    **STATUTE_PAGES,
    f"{WI}/statutes/statutes/346?view=section": "wi-346-amended.html",
    f"{MN}/statutes/cite/169A/full": "mn-169A-amended.html",
}
STATUTE_PDFS = {
    f"{WI}/document/statutes/{chapter}.pdf": f"%PDF-1.7 chapter {chapter} fixture".encode()
    for chapter in ("346", "968")
}

# The rule catalogs and chapters, at the addresses the catalogs link them by.
RULE_PAGES = {
    f"{WI}/code/admin_code": "wi-admin-code.html",
    f"{WI}/document/administrativecode/Trans": "wi-admin-trans.html",
    f"{WI}/document/administrativecode/LES": "wi-admin-les.html",
    f"{WI}/document/administrativecode/ch.%20Trans%20311?view=section": "wi-trans-311.html",
    f"{WI}/document/administrativecode/ch.%20LES%203?view=section": "wi-les-3.html",
    f"{MN}/rules/numerical/": "mn-rules-numerical.html",
    f"{MN}/rules/7502/": "mn-rules-7502-parts.html",
    f"{MN}/rules/7502/full": "mn-rules-7502.html",
    f"{MN}/rules/6700/": "mn-rules-6700-parts.html",
    f"{MN}/rules/6700/full": "mn-rules-6700.html",
}
RULE_PAGES_AMENDED = {
    **RULE_PAGES,
    f"{WI}/document/administrativecode/ch.%20Trans%20311?view=section": "wi-trans-311-amended.html",
    f"{MN}/rules/7502/": "mn-rules-7502-parts-amended.html",
    f"{MN}/rules/7502/full": "mn-rules-7502-amended.html",
}
RULE_PDFS = {
    url: f"%PDF-1.7 {url.rsplit('/', 2)[-2:]} fixture".encode()
    for url in (
        f"{WI}/document/administrativecode/ch.%20Trans%20311.pdf",
        f"{WI}/document/administrativecode/ch.%20LES%203.pdf",
        f"{MN}/rules/pdf/7502/2014-01-18%2007:47:25+00:00",
        f"{MN}/rules/pdf/7502/2027-01-12%2009:15:02+00:00",
        f"{MN}/rules/pdf/6700/2025-01-17%2011:24:46+00:00",
    )
}


def embed(texts: list[str]) -> list[list[float]]:
    """A deterministic bag-of-words embedding: shared words mean nearby vectors."""
    vectors = []
    for text in texts:
        vector = [0.0] * 64
        for word in text.lower().split():
            vector[int(hashlib.sha256(word.strip(".,;:?§()").encode()).hexdigest(), 16) % 64] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        vectors.append([v / norm for v in vector])
    return vectors


def registry_of(*source_ids: str) -> SourceRegistry:
    registry = load_registry()
    return SourceRegistry(schema_version=1, sources=tuple(registry.get(source_id) for source_id in source_ids))


def _key(url: str) -> str:
    """A URL as httpx sends it, so fixture addresses match requests."""
    return str(httpx.URL(url))


class FakePublishers:
    """Serves fixture pages at the publishers' URLs and PDFs with ETags, and records requests.

    ``pages`` maps a URL to a fixture name, or to the path of a page a test wrote.
    """

    def __init__(self, pages: dict[str, str], pdfs: dict[str, bytes]):
        self.pages = dict(pages)
        self.pdfs = dict(pdfs)
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        pdfs = {_key(key): body for key, body in self.pdfs.items()}
        pages = {_key(key): name for key, name in self.pages.items()}
        if url in pdfs:
            etag = '"' + hashlib.sha256(pdfs[url]).hexdigest()[:16] + '"'
            if request.headers.get("If-None-Match") == etag:
                return httpx.Response(304, headers={"ETag": etag})
            return httpx.Response(200, content=pdfs[url], headers={"ETag": etag})
        if url in pages:
            # Like both publishers, the HTML pages send no validators.
            return httpx.Response(200, content=(FIXTURES / pages[url]).read_bytes())
        return httpx.Response(404)

    def fetcher(self, archive_root: Path) -> Fetcher:
        client = httpx.Client(transport=httpx.MockTransport(self.handler))
        return Fetcher(client, Archive(archive_root), min_interval=0, backoff=0, sleep=lambda _: None)


class Pilot:
    """A syncer for some official sources over the fake publishers."""

    def __init__(self, tmp_path: Path, source_ids: tuple[str, ...], pages: dict[str, str], pdfs: dict[str, bytes]):
        self.root = tmp_path / "index"
        self.publishers = FakePublishers(pages, pdfs)
        self.registry = registry_of(*source_ids)
        self.embedded: list[str] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.embedded.extend(texts)
        return embed(texts)

    def run(self, **kwargs) -> SyncSummary:
        fetcher = self.publishers.fetcher(self.root / "archive")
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
        with patch("backend.retrieval.hybrid_search.generate_embeddings", side_effect=embed):
            return execute_hybrid_search(enhance_query(query), scope, n_results=50)
