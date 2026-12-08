"""Build a verified backfill of older court opinions from a secondary archive.

    COURTLISTENER_API_TOKEN=... python -m backend.ingestion.backfill SOURCE_ID --start YYYY-MM-DD --end YYYY-MM-DD

A court's feed lists only its latest opinions, so older ones are found in a
secondary archive, CourtListener. The archive is used only to find them:

- Coverage: the archive's listing is compared with the court's own feed
  over the dates both cover. Unless the archive lists every opinion the
  court lists there, with the same citation and filing date, no backfill
  is written, since gaps there suggest gaps earlier too. The feed's oldest
  day is left out of the comparison, because the feed can stop partway
  through it.
- Records: the archive can hold one opinion twice, such as a scraped copy
  and a reporter's. Records are merged by citation, and records that
  disagree on the filing date stop the build. Records with no public
  domain citation, such as orders on petitions for leave to appeal, are
  not published opinions and are skipped.
- Text: each candidate names the court's own file, which the archive
  records as the opinion's download URL. A candidate the court does not
  serve stops the build, since the archive's copy is not the court's text.

The result is written to the source's ``backfill`` path, by default
``backend/sources/backfill/<source_id>.json``, and a sync downloads each
candidate from the court and checks its text against the candidate before
publishing it.
"""

import argparse
import json
import logging
import os
import re
import tempfile
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx

from backend.config import settings
from backend.ingestion.archive import Archive
from backend.ingestion.fetch import FetchError, Fetcher
from backend.ingestion.publishers.illinois_courts import COURT, court_file_url, parse_feed
from backend.sources.models import (
    BackfillCandidate,
    BackfillVerification,
    OpinionBackfill,
    OpinionListing,
    SourceRegistryEntry,
)
from backend.sources.registry import REPO_ROOT, load_registry

logger = logging.getLogger(__name__)

ARCHIVE = "CourtListener"
API_ROOT = "https://www.courtlistener.com/api/rest/v4/"
SITE_ROOT = "https://www.courtlistener.com"
# CourtListener's court ID, its public domain citation reporter, and the
# court's own name, for each source a backfill can be built for.
ARCHIVE_COURTS: dict[str, tuple[str, str, str]] = {
    "il-supreme-court": ("ill", "IL", COURT),
}
# CourtListener asks API clients to keep well under its hourly limit.
_ARCHIVE_REQUEST_INTERVAL_SECONDS = 3.0

GetJson = Callable[[str], dict]


class BackfillError(Exception):
    """The archive's listing cannot be trusted or used; no backfill was written."""


@dataclass(frozen=True)
class ArchiveRecord:
    listing: OpinionListing
    # The court's own file for the opinion, as the archive records it; None when it records none there.
    official_url: str | None


def _pages(get_json: GetJson, url: str) -> Iterator[dict]:
    while url:
        page = get_json(url)
        yield from page["results"]
        url = page.get("next") or ""


def archive_records(
    get_json: GetJson,
    source_id: str,
    start: date,
    end: date,
    official_host: str,
) -> list[ArchiveRecord]:
    """The archive's published opinions of the source's court filed from ``start`` through ``end``.

    The archive's case law search returns each case with its citations,
    docket, and every opinion's download URL, so one request covers a page
    of cases.
    """
    court_id, reporter, court = ARCHIVE_COURTS[source_id]
    public_domain = re.compile(rf"^\d{{4}} {re.escape(reporter)} \d+$")
    query = urlencode({
        "type": "o",
        "court": court_id,
        "filed_after": start.isoformat(),
        "filed_before": end.isoformat(),
        "order_by": "dateFiled asc",
    })
    records: list[ArchiveRecord] = []
    skipped = 0
    for case in _pages(get_json, f"{API_ROOT}search/?{query}"):
        citation = next((c for c in case["citation"] if public_domain.match(c)), None)
        if citation is None:
            skipped += 1
            continue
        downloads = [o.get("download_url") or "" for o in case["opinions"]]
        official = next((url for url in downloads if urlsplit(url).hostname == official_host), None)
        records.append(ArchiveRecord(
            listing=OpinionListing(
                court=court,
                citation=citation,
                case_name=case["caseName"],
                docket_number=case.get("docketNumber") or None,
                filed=date.fromisoformat(case["dateFiled"]),
                listed_at=f"{SITE_ROOT}{case['absolute_url']}",
            ),
            official_url=court_file_url(official) if official else None,
        ))
    logger.info(f"{ARCHIVE}: {len(records)} opinions with a {reporter} citation, {skipped} other records skipped")
    return records


def merge_duplicates(records: Sequence[ArchiveRecord]) -> list[ArchiveRecord]:
    """One record per citation, preferring one that names the court's file."""
    merged: dict[str, ArchiveRecord] = {}
    for record in records:
        citation = record.listing.citation
        seen = merged.get(citation)
        if seen is None:
            merged[citation] = record
            continue
        if seen.listing.filed != record.listing.filed:
            raise BackfillError(
                f"{ARCHIVE} lists {citation} as filed on {seen.listing.filed} "
                f"({seen.listing.listed_at}) and on {record.listing.filed} ({record.listing.listed_at})"
            )
        if seen.official_url is None and record.official_url is not None:
            merged[citation] = record
    return list(merged.values())


def verify_coverage(
    records: Sequence[ArchiveRecord],
    official: Sequence[OpinionListing],
    official_listing: str,
    start: date,
    end: date,
    now: datetime,
) -> BackfillVerification:
    """Compare the archive with the court's listing over the dates both cover past the feed's oldest day."""
    if not official:
        raise BackfillError(f"{official_listing} lists no opinions to compare the archive with")
    window_start = max(start, min(o.filed for o in official) + timedelta(days=1))
    window_end = min(end, max(o.filed for o in official))
    expected = [o for o in official if window_start <= o.filed <= window_end]
    if not expected:
        raise BackfillError(
            f"the backfill window {start}..{end} shares no complete day with {official_listing}; "
            "extend --end into the dates the court's feed lists"
        )
    listed = {r.listing.citation: r.listing for r in records}
    missing = [
        o.citation for o in expected
        if o.citation not in listed or listed[o.citation].filed != o.filed
    ]
    if missing:
        raise BackfillError(
            f"{ARCHIVE} lacks {len(missing)} of the {len(expected)} opinions {official_listing} lists "
            f"from {window_start} through {window_end}: {', '.join(missing)}"
        )
    return BackfillVerification(
        official_listing=official_listing,
        start=window_start,
        end=window_end,
        official_opinions=len(expected),
        matched=len(expected),
        verified_at=now,
    )


def build_backfill(
    entry: SourceRegistryEntry,
    get_json: GetJson,
    feed: bytes,
    start: date,
    end: date,
    now: datetime,
) -> OpinionBackfill:
    """Verified candidates for ``entry`` filed from ``start`` through ``end``."""
    if entry.source_id not in ARCHIVE_COURTS:
        raise BackfillError(f"no archive court is known for {entry.source_id}")
    feed_url = str(entry.discovery_url)
    official_host = urlsplit(feed_url).hostname or ""
    records = merge_duplicates(archive_records(get_json, entry.source_id, start, end, official_host))
    verification = verify_coverage(records, [listing for _, listing in parse_feed(feed, feed_url)], feed_url, start, end, now)
    unserved = [r.listing.citation for r in records if r.official_url is None]
    if unserved:
        raise BackfillError(f"{ARCHIVE} records no file on {official_host} for {', '.join(unserved)}")
    court_id = ARCHIVE_COURTS[entry.source_id][0]
    return OpinionBackfill(
        schema_version=1,
        source_id=entry.source_id,
        archive=ARCHIVE,
        archive_url=f"{API_ROOT}search/?{urlencode({'type': 'o', 'court': court_id, 'filed_after': start.isoformat(), 'filed_before': end.isoformat()})}",
        court=ARCHIVE_COURTS[entry.source_id][2],
        start=start,
        end=end,
        verification=verification,
        candidates=tuple(
            BackfillCandidate(listing=r.listing, url=r.official_url)
            for r in sorted(records, key=lambda r: (r.listing.filed, r.listing.citation))
            if r.official_url is not None
        ),
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.ingestion.backfill", description=__doc__.split("\n\n")[0])
    parser.add_argument("source_id", choices=sorted(ARCHIVE_COURTS))
    parser.add_argument("--start", type=date.fromisoformat, required=True, help="earliest filing date, inclusive")
    parser.add_argument("--end", type=date.fromisoformat, required=True,
                        help="latest filing date, inclusive; must reach into the dates the court's feed lists")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    token = os.environ.get("COURTLISTENER_API_TOKEN")
    if not token:
        logger.error("set COURTLISTENER_API_TOKEN to a CourtListener API token")
        return 1
    entry = load_registry().get(args.source_id)

    with tempfile.TemporaryDirectory() as scratch:
        # Nothing is archived here; the fetcher is used for its pacing and retries.
        official = Fetcher.create(Archive(Path(scratch)))
        archive = Fetcher(
            httpx.Client(
                headers={"User-Agent": settings.SYNC_USER_AGENT, "Authorization": f"Token {token}"},
                timeout=settings.SYNC_TIMEOUT_SECONDS,
                follow_redirects=True,
            ),
            Archive(Path(scratch)),
            min_interval=_ARCHIVE_REQUEST_INTERVAL_SECONDS,
        )
        try:
            feed = official.get_bytes(str(entry.discovery_url))
            backfill = build_backfill(
                entry, lambda url: json.loads(archive.get_bytes(url)), feed, args.start, args.end, datetime.now(UTC),
            )
        except (BackfillError, FetchError) as exc:
            logger.error(str(exc))
            return 1
        finally:
            official.close()
            archive.close()

    relative = entry.backfill or f"backend/sources/backfill/{entry.source_id}.json"
    path = REPO_ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(backfill.model_dump_json(indent=2) + "\n")
    verified = backfill.verification
    print(
        f"Wrote {len(backfill.candidates)} candidates filed {backfill.start} through {backfill.end} to {path}; "
        f"{ARCHIVE} listed all {verified.official_opinions} opinions the court's feed lists "
        f"from {verified.start} through {verified.end}"
    )
    if entry.backfill is None or entry.coverage.since != backfill.start:
        print(
            f'To publish it, set "backfill": "{relative}" on {entry.source_id} in the registry, '
            f'and "coverage.since" to "{backfill.start.isoformat()}" with a description of the dates now covered'
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
