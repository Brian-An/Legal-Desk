"""Polite HTTP downloads for source sync.

Requests to one host are spaced by a minimum interval, transient failures
are retried with exponential backoff (honoring Retry-After), and files that
carry an ETag or Last-Modified are re-requested conditionally so unchanged
files are not downloaded again.

Certificates are checked against certifi's roots. Some publishers send
their certificate without the intermediate that signed it, which browsers
fetch on their own but Python does not, so ``certs/intermediates.pem``
supplies those intermediates. Each still has to chain to a certifi root.
"""

import logging
import ssl
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import TypeVar

import certifi
import httpx

from backend.config import settings
from backend.ingestion.archive import Archive
from backend.sources.models import FileFormat

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Intermediates that publishers leave out of their TLS handshake: the Illinois
# General Assembly's *.ilga.gov hosts send only their own certificate.
INTERMEDIATE_CERTIFICATES = Path(__file__).parent / "certs" / "intermediates.pem"

# Statuses worth retrying: rate limiting and transient server failures.
RETRYABLE_STATUSES = frozenset({408, 425, 429, 500, 502, 503, 504})


class FetchError(Exception):
    """A request failed after its retries, or returned an unusable response."""


@dataclass(frozen=True)
class CachedResponse:
    """What the last successful download of a URL returned."""

    sha256: str
    etag: str | None = None
    last_modified: str | None = None


@dataclass(frozen=True)
class Download:
    sha256: str
    # False when the server answered 304 Not Modified and the archived copy was reused.
    downloaded: bool
    etag: str | None
    last_modified: str | None


class HostRateLimiter:
    """Spaces requests to each host by at least ``min_interval`` seconds."""

    def __init__(
        self,
        min_interval: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.min_interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._last_request: dict[str, float] = {}

    def wait(self, host: str) -> None:
        last = self._last_request.get(host)
        if last is not None:
            remaining = self.min_interval - (self._clock() - last)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request[host] = self._clock()


def tls_context() -> ssl.SSLContext:
    """certifi's roots, plus the intermediates that some publishers do not send."""
    context = ssl.create_default_context(cafile=certifi.where())
    context.load_verify_locations(cafile=INTERMEDIATE_CERTIFICATES)
    return context


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    """Seconds to wait from a Retry-After header (delta-seconds or an HTTP date)."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - (now or datetime.now(UTC))).total_seconds())


class Fetcher:
    def __init__(
        self,
        client: httpx.Client,
        archive: Archive,
        *,
        min_interval: float | None = None,
        max_attempts: int | None = None,
        backoff: float | None = None,
        max_retry_after: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.client = client
        self.archive = archive
        self.max_attempts = max_attempts or settings.SYNC_MAX_ATTEMPTS
        self.backoff = settings.SYNC_RETRY_BACKOFF_SECONDS if backoff is None else backoff
        self.max_retry_after = (
            settings.SYNC_MAX_RETRY_AFTER_SECONDS if max_retry_after is None else max_retry_after
        )
        self._sleep = sleep
        self.rate_limiter = HostRateLimiter(
            settings.SYNC_REQUEST_INTERVAL_SECONDS if min_interval is None else min_interval,
            clock=clock,
            sleep=sleep,
        )

    @classmethod
    def create(cls, archive: Archive, **kwargs) -> "Fetcher":
        client = httpx.Client(
            headers={"User-Agent": settings.SYNC_USER_AGENT},
            timeout=settings.SYNC_TIMEOUT_SECONDS,
            follow_redirects=True,
            verify=tls_context(),
        )
        return cls(client, archive, **kwargs)

    def close(self) -> None:
        self.client.close()

    def get_bytes(self, url: str) -> bytes:
        """Fetch a small resource, such as a catalog page, into memory."""
        return self._with_retries(url, {}, lambda response: response.read())

    def download(
        self,
        url: str,
        file_format: FileFormat,
        previous: CachedResponse | None = None,
    ) -> Download:
        """Download ``url`` into the archive, conditionally when validators are known.

        A 304 reuses the previously archived bytes. If that copy is missing or
        corrupt, the file is downloaded again unconditionally.
        """
        headers: dict[str, str] = {}
        reusable = previous is not None and self.archive.contains(previous.sha256, file_format)
        if previous is not None and reusable:
            if previous.etag:
                headers["If-None-Match"] = previous.etag
            if previous.last_modified:
                headers["If-Modified-Since"] = previous.last_modified

        def handle(response: httpx.Response) -> Download:
            if response.status_code == 304:
                if previous is None or not reusable:
                    raise FetchError(f"{url} answered 304 to an unconditional request")
                return Download(
                    sha256=previous.sha256,
                    downloaded=False,
                    etag=response.headers.get("ETag", previous.etag),
                    last_modified=response.headers.get("Last-Modified", previous.last_modified),
                )
            sha256 = self.archive.store_chunks(response.iter_bytes(), file_format)
            return Download(
                sha256=sha256,
                downloaded=True,
                etag=response.headers.get("ETag"),
                last_modified=response.headers.get("Last-Modified"),
            )

        return self._with_retries(url, headers, handle)

    def _with_retries(
        self,
        url: str,
        headers: dict[str, str],
        handle: Callable[[httpx.Response], T],
    ) -> T:
        host = httpx.URL(url).host
        for attempt in range(1, self.max_attempts + 1):
            self.rate_limiter.wait(host)
            retry_after: float | None = None
            try:
                with self.client.stream("GET", url, headers=headers) as response:
                    if response.status_code in RETRYABLE_STATUSES:
                        retry_after = parse_retry_after(response.headers.get("Retry-After"))
                        failure = f"HTTP {response.status_code}"
                    elif response.status_code == 304 or response.is_success:
                        return handle(response)
                    else:
                        raise FetchError(f"GET {url} failed with HTTP {response.status_code}")
            except httpx.TransportError as exc:
                failure = f"{type(exc).__name__}: {exc}"

            if attempt == self.max_attempts:
                raise FetchError(f"GET {url} failed after {attempt} attempts ({failure})")
            if retry_after is not None and retry_after > self.max_retry_after:
                raise FetchError(f"GET {url} asked to retry after {retry_after:.0f}s ({failure})")
            delay = max(self.backoff * 2 ** (attempt - 1), retry_after or 0.0)
            logger.warning(f"GET {url} attempt {attempt} failed ({failure}); retrying in {delay:.1f}s")
            self._sleep(delay)
        raise AssertionError("unreachable")
