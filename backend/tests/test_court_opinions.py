"""Supreme Court of Illinois opinions: parsing, versions, the recent-only feed, and the verified backfill."""

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from backend.config import settings
from backend.index.releases import IndexStore
from backend.ingestion.backfill import (
    ArchiveRecord,
    BackfillError,
    build_backfill,
    merge_duplicates,
    verify_coverage,
)
from backend.ingestion.opinions import OpinionRole
from backend.ingestion.parser import parse_pdf
from backend.ingestion.publishers.illinois_courts import (
    IllinoisSupremeCourtAdapter,
    court_file_url,
    parse_feed,
    parse_opinion,
)
from backend.ingestion.state import SyncState
from backend.ingestion.sync import SyncError, Syncer, _prefer_final_versions, opinion_coverage
from backend.retrieval.hybrid_search import execute_hybrid_search, invalidate_corpus_cache
from backend.retrieval.query_expand import enhance_query
from backend.retrieval.scope import RetrievalScope
from backend.sources.models import (
    FileFormat,
    OpinionBackfill,
    OpinionListing,
    OpinionStatus,
    SourceDocument,
    SourceLocation,
    SourceRegistry,
    SourceRegistryEntry,
)
from backend.sources.registry import load_registry
from backend.tests.opinion_fixtures import FEED_URL, IL, OpinionPdf, feed, feed_item
from backend.tests.publisher_harness import FakePublishers, embed

SOURCE = "il-supreme-court"
TODAY = date(2026, 12, 8)

# The feed links each file by name; the court serves it at its resource's own address.
DOE_URL = f"{IL}/resources/1111/People v. Doe 2026 IL 130101.pdf"
ROE_URL = f"{IL}/resources/2222/Roe v. Village of Example 2025 IL 130202.pdf"
POE_URL = f"{IL}/resources/3333/People v. Poe 2024 IL 130303.pdf"
DOE_FILE, ROE_FILE, POE_FILE = (f"{IL}/resources/{n}/file" for n in ("1111", "2222", "3333"))
MOE_URL = f"{IL}/resources/4444/file"

DOE_SLIP = OpinionPdf(
    citation="2026 IL 130101", docket="130101", filed=date(2026, 11, 19), caption="People v. Doe",
    majority=[
        "The defendant challenges the denial of his motion to suppress evidence found during a traffic stop.",
        "BACKGROUND",
        "An officer stopped the defendant's car for a missing rear registration light and smelled burnt cannabis. "
        "See People v. Example, 2018 IL 121939, ¶ 57.",
        "ANALYSIS",
        "The odor of burnt cannabis alone does not supply probable cause to search a vehicle.",
        "We reverse the judgment of the appellate court.",
    ],
    separate=[
        ("JUSTICE ROE, dissenting:", [
            "I would hold that the odor of burnt cannabis supplies probable cause to search a vehicle.",
            "I respectfully dissent.",
        ]),
    ],
)
DOE_FINAL = OpinionPdf(**{
    **DOE_SLIP.__dict__,
    "final": True,
    "majority": [*DOE_SLIP.majority[:4], "The odor of burnt cannabis, standing alone, does not supply probable cause.", DOE_SLIP.majority[5]],
})
ROE = OpinionPdf(
    citation="2025 IL 130202", docket="130202", filed=date(2025, 6, 26), caption="Roe v. Village of Example",
    final=True, modified=date(2025, 9, 22),
    majority=["The village's tort immunity extends to supervising a gym class.", "Affirmed."],
    separate=[("JUSTICE DOE, specially concurring:", ["I join the judgment but not its reasoning."])],
)
POE = OpinionPdf(
    citation="2024 IL 130303", docket="130303", filed=date(2024, 11, 14), caption="People v. Poe",
    final=True, majority=["A traffic stop may last only as long as its mission requires.", "Reversed."],
)
MOE = OpinionPdf(
    citation="2024 IL 129404", docket="129404", filed=date(2024, 3, 21), caption="People v. Moe",
    final=True, majority=["An officer may order a driver out of a lawfully stopped car.", "Affirmed."],
)


def _items(*, doe: str = "Slip", with_poe: bool = True) -> list[str]:
    items = [
        feed_item("People v. Doe", "2026 IL 130101", date(2026, 11, 19), doe, DOE_URL,
                  notes=f'<a href="{IL}/resources/9999/People v. Doe SUM.pdf" target="blank">Summary</a>'),
        feed_item("People v. Ignored", "2026 IL App (1st) 250845-U", date(2026, 11, 20), "Slip",
                  f"{IL}/resources/8888/file", court="First District Appellate Court", decision_type="Rule 23"),
        feed_item("Roe v. Village of Example", "2025 IL 130202", date(2025, 6, 26), "Final", ROE_URL,
                  notes="Modified Upon Denial of Rehearing 09/22/25"),
    ]
    if with_poe:
        items.append(feed_item("People v. Poe", "2024 IL 130303", date(2024, 11, 14), "Final", POE_URL))
    return items


def _listing(pdf: OpinionPdf, case_name: str, **overrides) -> OpinionListing:
    return OpinionListing(**{
        "court": "Supreme Court of Illinois",
        "citation": pdf.citation,
        "case_name": case_name,
        "filed": pdf.filed,
        "listed_at": FEED_URL,
        **overrides,
    })


def _parse(pdf: OpinionPdf, case_name: str, tmp_path: Path, **overrides):
    path = tmp_path / "opinion.pdf"
    path.write_bytes(pdf.pdf())
    return parse_opinion([page.text for page in parse_pdf(str(path)).pages], _listing(pdf, case_name, **overrides))


def parse_opinion_revision(pdf: OpinionPdf, path: Path):
    """The revision a sync would extract from ``pdf``."""
    path.write_bytes(pdf.pdf())
    location = SourceLocation(
        url=DOE_FILE, retrieved_at=datetime(2026, 12, 8, tzinfo=UTC), listing=_listing(pdf, "People v. Doe"),
    )
    document = SourceDocument(sha256="0" * 64, source_id=SOURCE, format=FileFormat.PDF, locations=(location,))
    adapter = IllinoisSupremeCourtAdapter()
    (revision,) = adapter.extract(load_registry().get(SOURCE), document, path, location, {}).revisions
    return revision


def _backfill(*candidates: tuple[OpinionPdf, str, str], start=date(2024, 1, 1), end=date(2024, 12, 31)) -> dict:
    return {
        "schema_version": 1,
        "source_id": SOURCE,
        "archive": "CourtListener",
        "archive_url": "https://www.courtlistener.com/api/rest/v4/clusters/?docket__court__id=ill",
        "court": "Supreme Court of Illinois",
        "start": start.isoformat(),
        "end": end.isoformat(),
        "verification": {
            "official_listing": FEED_URL,
            "start": "2024-11-15",
            "end": "2024-12-31",
            "official_opinions": 1,
            "matched": 1,
            "verified_at": "2026-12-08T00:00:00Z",
        },
        "candidates": [
            {
                "listing": _listing(pdf, name, listed_at=f"https://www.courtlistener.com/opinion/{pdf.docket}/x/").model_dump(mode="json"),
                "url": url,
            }
            for pdf, name, url in candidates
        ],
    }


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


class TestParser:
    def test_reads_slip_facts_parts_and_paragraph_pages(self, tmp_path):
        opinion = _parse(DOE_SLIP, "People v. Doe", tmp_path)
        assert opinion.facts.status is OpinionStatus.SLIP
        assert (opinion.facts.docket_number, opinion.facts.filed) == ("130101", date(2026, 11, 19))
        majority, dissent = opinion.parts
        assert [p.number for p in majority.paragraphs] == [1, 2, 3, 4, 5, 6]
        assert (dissent.role, dissent.author, dissent.label) == (OpinionRole.DISSENT, "Roe", "JUSTICE ROE, dissenting")
        assert [p.number for p in dissent.paragraphs] == [7, 8]
        # A wrapped citation's "¶ 57" stays text of paragraph 3.
        assert "¶ 57" in majority.paragraphs[2].text

    def test_reads_final_facts_and_rehearing_modification(self, tmp_path):
        opinion = _parse(ROE, "Roe v. Village of Example", tmp_path)
        assert opinion.facts.status is OpinionStatus.FINAL
        assert opinion.facts.modified == date(2025, 9, 22)
        assert [(p.role, p.author) for p in opinion.parts] == [
            (OpinionRole.MAJORITY, None), (OpinionRole.CONCURRENCE, "Doe"),
        ]

    def test_paragraphs_record_the_pages_they_span(self, tmp_path):
        long = OpinionPdf(**{**POE.__dict__, "majority": [f"Sentence {i} of a long record." * 30 for i in range(4)]})
        opinion = _parse(long, "People v. Poe", tmp_path)
        pages = [(p.start_page, p.end_page) for p in opinion.parts[0].paragraphs]
        assert pages[0][0] == 1 and pages[-1][1] > 1
        assert any(start < end for start, end in pages)

    @pytest.mark.parametrize("override, message", [
        ({"citation": "2026 IL 130199"}, "citation"),
        ({"filed": date(2026, 11, 20)}, "filing date"),
        ({"docket_number": "130199"}, "docket"),
        ({"court": "Appellate Court of Illinois"}, "court"),
    ])
    def test_a_listing_that_disagrees_with_the_text_fails(self, tmp_path, override, message):
        with pytest.raises(ValueError, match=message):
            _parse(DOE_SLIP, "People v. Doe", tmp_path, **override)

    def test_unrecognized_layout_fails(self, tmp_path):
        with pytest.raises(ValueError, match="no OPINION line"):
            parse_opinion(["2026 IL 130101\n(Docket No. 130101)\nOpinion filed November 19, 2026.\n¶ 1 Text."],
                          _listing(DOE_SLIP, "People v. Doe"))

    def test_files_are_addressed_by_their_court_resource(self):
        # The court refuses a file name holding "&", however it is encoded.
        assert court_file_url(f"{IL}/resources/583f/Mercado v. S&C Electric Co., 2025 IL 129526.pdf") == f"{IL}/resources/583f/file"
        assert court_file_url(f"{IL}/resources/583f/file") == f"{IL}/resources/583f/file"

    def test_feed_lists_only_the_courts_published_opinions(self):
        listed = parse_feed(feed(*_items()), FEED_URL)
        assert [listing.citation for _, listing in listed] == ["2026 IL 130101", "2025 IL 130202", "2024 IL 130303"]
        url, doe = listed[0]
        assert url == DOE_FILE
        assert (doe.case_name, doe.status, doe.notes) == ("People v. Doe", OpinionStatus.SLIP, "Summary")
        assert listed[1][1].notes == "Modified Upon Denial of Rehearing 09/22/25"


# ---------------------------------------------------------------------------
# Syncing the feed and backfill
# ---------------------------------------------------------------------------


class Court:
    """A syncer for the court's source over a fake court website."""

    def __init__(self, tmp_path: Path, backfill: dict | None = None):
        self.tmp_path = tmp_path
        self.root = tmp_path / "index"
        self.feed_path = tmp_path / "feed.xml"
        self.set_feed(_items())
        self.publishers = FakePublishers(
            {FEED_URL: str(self.feed_path)},
            {DOE_FILE: DOE_SLIP.pdf(), ROE_FILE: ROE.pdf(), POE_FILE: POE.pdf(), MOE_URL: MOE.pdf()},
        )
        entry = load_registry().get(SOURCE)
        if backfill is not None:
            (tmp_path / "backfill.json").write_text(json.dumps(backfill))
        if backfill is not None:
            # As the backfill command asks: point the source at the file and extend its covered dates.
            entry = entry.model_copy(update={
                "backfill": "backfill.json",
                "coverage": entry.coverage.model_copy(update={"since": date.fromisoformat(backfill["start"])}),
            })
        self.entry = entry
        self.registry = SourceRegistry(schema_version=1, sources=(self.entry,))

    def set_feed(self, items: list[str]) -> None:
        self.feed_path.write_bytes(feed(*items))

    def run(self, **kwargs):
        fetcher = self.publishers.fetcher(self.root / "archive")
        state = SyncState(self.root / "state.sqlite3")
        adapters = {SOURCE: IllinoisSupremeCourtAdapter(repo_root=self.tmp_path)}
        try:
            return Syncer(self.registry, self.root, fetcher, state, adapters=adapters, embed=embed).run(**kwargs)
        finally:
            fetcher.close()
            state.close()

    @property
    def store(self) -> IndexStore:
        return IndexStore(self.root)

    def revisions(self, citation: str):
        store = self.store
        provision_id = f"us-il:court_opinions:{citation.lower().replace(' ', '_')}"
        return [r for r in store.revisions(store.active_id()) if r.provision_id == provision_id]

    def rows(self, citation: str):
        return [row for row in self.store.keyword_rows(self.store.active_id())
                if row.metadata["case_citations"].startswith(citation)]

    def search(self, query: str) -> list[dict]:
        scope = RetrievalScope("us-il", TODAY)
        with patch("backend.retrieval.hybrid_search.generate_embeddings", side_effect=embed):
            return execute_hybrid_search(enhance_query(query), scope, n_results=50)


@pytest.fixture
def court(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Court]:
    court = Court(tmp_path)
    monkeypatch.setattr(settings, "INDEX_DIR", str(court.root))
    invalidate_corpus_cache()
    yield court
    invalidate_corpus_cache()


class TestSync:
    def test_indexes_opinions_with_paragraph_citations_and_part_boundaries(self, court):
        summary = court.run()
        assert summary.published
        (doe,) = court.revisions("2026 IL 130101")
        assert doe.canonical_citation == "People v. Doe, 2026 IL 130101"
        assert doe.opinion.status is OpinionStatus.SLIP and doe.edition == "Slip opinion"
        assert doe.effective_start == doe.publication_date == date(2026, 11, 19)
        assert [a.label for a in doe.anchors][:2] == ["¶ 1", "¶ 2"]
        assert all(a.pdf_page and a.url_fragment == f"page={a.pdf_page}" for a in doe.anchors)

        rows = court.rows("2026 IL 130101")
        assert {row.metadata["opinion_role"] for row in rows} == {"majority", "dissent"}
        for row in rows:
            meta = row.metadata
            # A chunk holds paragraphs of one part only, and cites them.
            pinpoint = f"¶ {meta['paragraph_start']}" if meta["paragraph_start"] == meta["paragraph_end"] \
                else f"¶¶ {meta['paragraph_start']}-{meta['paragraph_end']}"
            assert meta["citation"] == f"People v. Doe, 2026 IL 130101, {pinpoint}"
            assert (meta["paragraph_start"] >= 7) == (meta["opinion_role"] == "dissent")
            assert meta["publisher_url"] == f"{DOE_FILE}#page={meta['start_page']}"
            assert meta["docket_number"] == "130101" and meta["filed"] == 20261119
        dissent = next(row for row in rows if row.metadata["opinion_role"] == "dissent")
        assert "JUSTICE ROE, dissenting" in dissent.document.split("\n\n")[0]

        (roe,) = court.revisions("2025 IL 130202")
        assert roe.opinion.modified == date(2025, 9, 22)
        assert roe.history_note == "Modified upon denial of rehearing 2025-09-22"

        manifest = court.store.active_manifest()
        coverage = opinion_coverage(manifest, court.store.revisions(manifest.release_id))
        assert coverage[SOURCE] == {
            "courts": ["Supreme Court of Illinois"],
            "opinions": 3,
            "first_filed": "2024-11-14",
            "last_filed": "2026-11-19",
        }

    def test_final_text_replaces_the_slip_opinion_and_keeps_it_as_history(self, court):
        first = court.run()
        court.publishers.pdfs[DOE_FILE] = DOE_FINAL.pdf()
        court.set_feed(_items(doe="Final"))
        second = court.run()
        assert second.published and second.release_id != first.release_id

        slip, final = sorted(court.revisions("2026 IL 130101"), key=lambda r: r.opinion.rank())
        assert (slip.opinion.status, final.opinion.status) == (OpinionStatus.SLIP, OpinionStatus.FINAL)
        superseded = {row.metadata["revision_id"]: row.metadata["superseded"] for row in court.rows("2026 IL 130101")}
        assert superseded[slip.revision_id] is True and superseded[final.revision_id] is False

        hits = [hit for hit in court.search("odor of burnt cannabis probable cause")
                if hit["metadata"]["provision_id"].endswith("2026_il_130101")]
        assert hits and {hit["metadata"]["revision_id"] for hit in hits} == {final.revision_id}
        assert any("standing alone" in hit["document"] for hit in hits)

        unchanged = court.run()
        assert not unchanged.published and unchanged.embeddings_created == 0

    def test_opinions_that_drop_off_the_feed_stay_current(self, court):
        court.run()
        court.set_feed(_items(with_poe=False))
        before = len(court.publishers.requests)
        summary = court.run()
        assert summary.release_id is not None
        (poe,) = court.revisions("2024 IL 130303")
        assert not any(row.metadata["superseded"] for row in court.rows("2024 IL 130303"))
        manifest = court.store.active_manifest()
        assert all(item.current for item in manifest.documents[SOURCE])
        assert POE_FILE not in [str(r.url) for r in court.publishers.requests[before:]]

    def test_an_opinion_relisted_at_a_new_address_replaces_its_earlier_file(self, court):
        court.run()
        corrected = OpinionPdf(**{**DOE_SLIP.__dict__, "majority": [*DOE_SLIP.majority[:5], "Reversed and remanded."]})
        moved = f"{IL}/resources/5555/People v. Doe 2026 IL 130101.pdf"
        court.publishers.pdfs[f"{IL}/resources/5555/file"] = corrected.pdf()
        items = _items()
        items[0] = feed_item("People v. Doe", "2026 IL 130101", date(2026, 11, 19), "Slip", moved)
        court.set_feed(items)
        assert court.run().published

        assert len(court.revisions("2026 IL 130101")) == 2
        current = {row.metadata["revision_id"] for row in court.rows("2026 IL 130101") if not row.metadata["superseded"]}
        (preferred,) = [r for r in court.revisions("2026 IL 130101") if r.revision_id in current]
        assert "Reversed and remanded." in preferred.text
        manifest = court.store.active_manifest()
        assert [str(i.document.locations[0].url) for i in manifest.documents[SOURCE] if not i.current] == [DOE_FILE]

    def test_equal_current_versions_are_a_conflict(self, tmp_path):
        slip, edited = (
            parse_opinion_revision(pdf, tmp_path / f"{n}.pdf")
            for n, pdf in enumerate([DOE_SLIP, OpinionPdf(**{**DOE_SLIP.__dict__, "majority": ["Reversed."]})])
        )
        revisions = {r.revision_id: r for r in (slip, edited)}
        with pytest.raises(SyncError, match="2 current versions"):
            _prefer_final_versions(revisions, [], current=set(revisions))
        # An earlier copy loses to the current file.
        assert _prefer_final_versions(revisions, [], current={edited.revision_id}) == []


class TestBackfillSync:
    def test_backfill_adds_older_opinions_and_skips_ones_the_feed_lists(self, tmp_path, monkeypatch):
        poe_elsewhere = f"{IL}/resources/3334/file"
        court = Court(tmp_path, _backfill(
            (MOE, "People v. Moe", MOE_URL),
            (POE, "People v. Poe", poe_elsewhere),
        ))
        monkeypatch.setattr(settings, "INDEX_DIR", str(court.root))
        assert court.run().published
        (moe,) = court.revisions("2024 IL 129404")
        assert moe.opinion.filed == date(2024, 3, 21)
        assert str(moe.publisher_url) == MOE_URL
        manifest = court.store.active_manifest()
        (moe_document,) = [i.document for i in manifest.documents[SOURCE] if i.document.locations[0].url == moe.publisher_url]
        assert str(moe_document.locations[0].listing.listed_at) == "https://www.courtlistener.com/opinion/129404/x/"
        # Poe is listed by the feed and the backfill: one download, one revision.
        requested = [str(r.url) for r in court.publishers.requests]
        assert poe_elsewhere not in requested
        assert len(court.revisions("2024 IL 130303")) == 1

    def test_a_candidate_whose_text_disagrees_stops_the_sync(self, tmp_path, monkeypatch):
        court = Court(tmp_path, _backfill((MOE, "People v. Moe", MOE_URL)))
        court.publishers.pdfs[MOE_URL] = OpinionPdf(**{**MOE.__dict__, "docket": "129405", "citation": "2024 IL 129405"}).pdf()
        monkeypatch.setattr(settings, "INDEX_DIR", str(court.root))
        with pytest.raises(SyncError, match="disagrees with its listing"):
            court.run()
        assert court.store.active_id() is None

    def test_opinions_outside_the_covered_dates_fail_validation(self, tmp_path, monkeypatch):
        court = Court(tmp_path)
        court.entry = court.entry.model_copy(update={
            "coverage": court.entry.coverage.model_copy(update={"since": date(2025, 1, 1)}),
        })
        court.registry = SourceRegistry(schema_version=1, sources=(court.entry,))
        monkeypatch.setattr(settings, "INDEX_DIR", str(court.root))
        with pytest.raises(Exception, match="opinions outside its coverage: 2024 IL 130303"):
            court.run()


# ---------------------------------------------------------------------------
# The backfill contract and builder
# ---------------------------------------------------------------------------


class TestBackfillContract:
    def test_rejects_a_citation_or_file_listed_twice(self):
        with pytest.raises(ValidationError, match="citation listed more than once"):
            OpinionBackfill.model_validate(_backfill((MOE, "People v. Moe", MOE_URL), (MOE, "People v. Moe", f"{MOE_URL}2")))
        with pytest.raises(ValidationError, match="url listed more than once"):
            OpinionBackfill.model_validate(_backfill((MOE, "People v. Moe", MOE_URL), (POE, "People v. Poe", MOE_URL)))

    def test_rejects_an_unverified_archive(self):
        data = _backfill((MOE, "People v. Moe", MOE_URL))
        data["verification"]["matched"] = 0
        with pytest.raises(ValidationError, match="matched 0 of the court's 1"):
            OpinionBackfill.model_validate(data)

    def test_rejects_candidates_outside_the_window(self):
        with pytest.raises(ValidationError, match="filed outside"):
            OpinionBackfill.model_validate(_backfill((MOE, "People v. Moe", MOE_URL), start=date(2024, 6, 1)))

    def test_backfill_files_must_be_the_courts_own(self, tmp_path):
        court = Court(tmp_path, _backfill((MOE, "People v. Moe", "https://storage.courtlistener.com/pdf/moe.pdf")))
        with pytest.raises(ValueError, match="must be the court's own"):
            court.run()

    def test_only_court_opinion_sources_take_a_backfill(self):
        statutes = load_registry().get("wi-statutes").model_dump()
        with pytest.raises(ValidationError, match="only an official court opinion source can have a backfill"):
            SourceRegistryEntry.model_validate({**statutes, "backfill": "backfill.json"})


def _record(citation: str, filed: date, url: str | None = "x") -> ArchiveRecord:
    listing = OpinionListing(
        court="Supreme Court of Illinois", citation=citation, case_name="A v. B", filed=filed,
        listed_at=f"https://www.courtlistener.com/opinion/{citation.split()[-1]}/x/",
    )
    return ArchiveRecord(listing=listing, official_url=None if url is None else f"{IL}/resources/{citation.split()[-1]}/file")


class TestBackfillBuilder:
    official = [
        _listing(POE, "People v. Poe"),  # the feed's oldest day, which the feed may list only in part
        _listing(MOE, "People v. Moe", citation="2024 IL 130404", filed=date(2024, 12, 5)),
        _listing(DOE_SLIP, "People v. Doe"),
    ]
    now = datetime(2026, 12, 8, tzinfo=UTC)

    def test_verifies_the_window_both_cover_past_the_feeds_oldest_day(self):
        records = [_record("2024 IL 129404", date(2024, 3, 21)), _record("2024 IL 130404", date(2024, 12, 5))]
        verified = verify_coverage(records, self.official, FEED_URL, date(2024, 1, 1), date(2024, 12, 31), self.now)
        assert (verified.start, verified.end, verified.official_opinions) == (date(2024, 11, 15), date(2024, 12, 31), 1)

    def test_an_archive_missing_an_official_opinion_is_rejected(self):
        records = [_record("2024 IL 129404", date(2024, 3, 21))]
        with pytest.raises(BackfillError, match="lacks 1 of the 1 opinions .* 2024 IL 130404"):
            verify_coverage(records, self.official, FEED_URL, date(2024, 1, 1), date(2024, 12, 31), self.now)

    def test_an_archive_with_a_different_filing_date_is_rejected(self):
        records = [_record("2024 IL 130404", date(2024, 12, 6))]
        with pytest.raises(BackfillError, match="lacks 1"):
            verify_coverage(records, self.official, FEED_URL, date(2024, 1, 1), date(2024, 12, 31), self.now)

    def test_a_window_the_feed_does_not_reach_cannot_be_verified(self):
        with pytest.raises(BackfillError, match="shares no complete day"):
            verify_coverage([], self.official, FEED_URL, date(2024, 1, 1), date(2024, 11, 14), self.now)

    def test_duplicate_archive_records_merge_by_citation(self):
        scraped = _record("2024 IL 129404", date(2024, 3, 21), url=None)
        reporter = _record("2024 IL 129404", date(2024, 3, 21))
        assert merge_duplicates([scraped, reporter]) == [reporter]
        with pytest.raises(BackfillError, match="as filed on 2024-03-21 .* and on 2024-03-22"):
            merge_duplicates([reporter, _record("2024 IL 129404", date(2024, 3, 22))])

    def test_builds_candidates_from_the_archive_search(self):
        def case(id: int, name: str, filed: str, citations: list[str], downloads: list[str | None]) -> dict:
            return {
                "absolute_url": f"/opinion/{id}/x/", "caseName": name, "dateFiled": filed, "citation": citations,
                "docketNumber": citations[0].split()[-1] if citations else "", "opinions": [{"download_url": d} for d in downloads],
            }

        pages = {
            "first": {"results": [
                # The archive's scraped copy and reporter copy of one opinion.
                case(1, "People v. Moe", "2024-03-21", ["2024 IL 129404"], ["https://storage.courtlistener.com/pdf/moe.pdf"]),
                case(2, "People v. Moe", "2024-03-21", ["2024 IL 129404", "238 N.E.3d 1050"], [None, f"{IL}/resources/0fc9/file"]),
            ], "next": "https://cl/search/?cursor=2"},
            "https://cl/search/?cursor=2": {"results": [
                # An order with no public domain citation is not a published opinion.
                case(3, "People v. Order", "2024-11-27", [], [None]),
                case(4, "People v. X", "2024-12-05", ["2024 IL 130404"], [f"{IL}/resources/4444/People v. X 2024 IL 130404.pdf"]),
            ], "next": None},
        }

        def get_json(url: str) -> dict:
            return pages["first"] if "/search/?type=o" in url else pages[url]

        items = [feed_item("People v. X", "2024 IL 130404", date(2024, 12, 5), "Final", f"{IL}/resources/4444/x.pdf"),
                 feed_item("People v. Poe", "2024 IL 130303", date(2024, 11, 14), "Final", POE_URL)]
        entry = load_registry().get(SOURCE)
        backfill = build_backfill(entry, get_json, feed(*items), date(2024, 1, 1), date(2024, 12, 31), self.now)
        assert [(c.listing.citation, c.listing.docket_number, str(c.url)) for c in backfill.candidates] == [
            ("2024 IL 129404", "129404", f"{IL}/resources/0fc9/file"),
            ("2024 IL 130404", "130404", f"{IL}/resources/4444/file"),
        ]
        assert backfill.verification.official_opinions == backfill.verification.matched == 1

    def test_a_record_the_court_does_not_serve_stops_the_build(self):
        def get_json(url: str) -> dict:
            return {"results": [{"absolute_url": "/opinion/1/moe/", "caseName": "People v. Moe", "dateFiled": "2024-12-05",
                                 "citation": ["2024 IL 130404"], "docketNumber": "130404",
                                 "opinions": [{"download_url": "https://storage.courtlistener.com/pdf/moe.pdf"}]}], "next": None}

        items = [feed_item("People v. Moe", "2024 IL 130404", date(2024, 12, 5), "Final", MOE_URL),
                 feed_item("People v. Poe", "2024 IL 130303", date(2024, 11, 14), "Final", POE_URL)]
        with pytest.raises(BackfillError, match="records no file on www.illinoiscourts.gov for 2024 IL 130404"):
            build_backfill(load_registry().get(SOURCE), get_json, feed(*items), date(2024, 1, 1), date(2024, 12, 31), self.now)
