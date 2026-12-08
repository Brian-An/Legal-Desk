"""Tests for approved local sources: municipal codes and agency policies (no API calls).

The fixture tree (``fixtures/local_sources``) holds a Wisconsin statute,
three agencies' "Vehicle Pursuits" orders (two in Madison under the same
designation), two editions of one order, a limited-access procedure, two
cities' noise ordinances, and a policy passage that cites Wis. Stat.
§ 346.03. Each test syncs a copy of it into a temporary index with a
bag-of-words embedding, so retrieval runs for real without network access.
PDFs are built at test time by ``pdf_builder``.
"""

import hashlib
import json
import logging
import math
import shutil
from datetime import date
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.config import settings
from backend.index.releases import IndexStore
from backend.index.validate import ReleaseValidationError
from backend.ingestion.adapters import LocalFolderAdapter, SourceAdapter
from backend.ingestion.archive import Archive
from backend.ingestion.fetch import Fetcher
from backend.ingestion.local_sources import (
    ManifestAdapter,
    check_source,
    read_docx,
    read_html,
    render_table,
    tesseract_ocr,
    text_layer_unusable,
)
from backend.ingestion.state import SyncState
from backend.ingestion.sync import Syncer
from backend.main import app
from backend.retrieval.cross_ref import fetch_cross_referenced_chunks
from backend.retrieval.hybrid_search import execute_hybrid_search, invalidate_corpus_cache
from backend.retrieval.pipeline import retrieve
from backend.retrieval.query_expand import enhance_query
from backend.retrieval.scope import RetrievalScope
from backend.sources.models import LocalManifest, SourceRegistry, hash_text
from backend.sources.registry import load_registry
from backend.tests.pdf_builder import PdfPage, blank_scan, build_pdf

FIXTURES = Path(__file__).parent / "fixtures" / "local_sources"
TODAY = date(2026, 12, 7)

MADISON = "us-wi-madison"
PURSUIT_REV3 = "superseded/general-order-6-200-rev3.html"
PURSUIT_REV4 = "general-order-6-200-rev4.html"


def bag_of_words(texts: list[str]) -> list[list[float]]:
    """A deterministic embedding in which shared words mean nearby vectors."""
    vectors = []
    for text in texts:
        vector = [0.0] * 64
        for word in text.lower().split():
            vector[int(hashlib.sha256(word.strip(".,;:?§()").encode()).hexdigest(), 16) % 64] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        vectors.append([v / norm for v in vector])
    return vectors


class FakeOcr:
    """Returns canned text per page number and records which pages it read."""

    def __init__(self, pages: dict[int, str] | None = None):
        self.pages = pages or {}
        self.read: list[int] = []

    def __call__(self, page) -> str:
        self.read.append(page.page_number)
        return self.pages.get(page.page_number, "")


class Repo:
    """A copy of the fixture tree, synced into a temporary index and searchable."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        self.path = tmp_path / "repo"
        shutil.copytree(FIXTURES, self.path)
        self.root = tmp_path / "index"
        self.ocr = FakeOcr()
        monkeypatch.setattr(settings, "INDEX_DIR", str(self.root))

    @property
    def registry(self) -> SourceRegistry:
        return load_registry(self.path / "registry.json")

    def manifest_path(self, folder: str) -> Path:
        return self.path / folder / "manifest.json"

    def edit_manifest(self, folder: str, edit) -> None:
        path = self.manifest_path(folder)
        data = json.loads(path.read_text())
        edit(data["documents"])
        path.write_text(json.dumps(data, indent=2))

    def adapters(self) -> dict[str, SourceAdapter]:
        folder, approved = LocalFolderAdapter(repo_root=self.path), ManifestAdapter(repo_root=self.path, ocr=self.ocr)
        return {e.source_id: approved if e.manifest else folder for e in self.registry.sources}

    def sync(self, **kwargs):
        archive = Archive(self.root / "archive")
        client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(404)))
        fetcher = Fetcher(client, archive, min_interval=0, backoff=0, sleep=lambda _: None)
        state = SyncState(self.root / "state.sqlite3")
        syncer = Syncer(
            self.registry, self.root, fetcher, state,
            adapters=self.adapters(), embed=bag_of_words, repo_root=self.path,
        )
        try:
            return syncer.run(**kwargs)
        finally:
            fetcher.close()
            state.close()
            invalidate_corpus_cache()

    @property
    def store(self) -> IndexStore:
        return IndexStore(self.root)

    def chunks(self) -> dict[str, dict]:
        return {row.id: row.metadata for row in self.store.keyword_rows(self.store.active_id())}

    def revisions(self):
        return self.store.revisions(self.store.active_id())

    def search(self, query: str, scope: RetrievalScope) -> list[dict]:
        return execute_hybrid_search(enhance_query(query), scope, n_results=20)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    invalidate_corpus_cache()
    with patch("backend.retrieval.hybrid_search.generate_embeddings", side_effect=bag_of_words):
        yield Repo(tmp_path, monkeypatch)
    invalidate_corpus_cache()


@pytest.fixture
def synced(repo):
    repo.sync()
    return repo


def _scope(**kwargs) -> RetrievalScope:
    return RetrievalScope("us-wi", kwargs.pop("as_of", TODAY), **kwargs)


def _sources(results: list[dict]) -> set[str]:
    return {r["metadata"]["source_id"] for r in results}


def _titles(results: list[dict]) -> set[str]:
    return {r["metadata"]["title"] for r in results}


# ---------------------------------------------------------------------------
# The approval manifest
# ---------------------------------------------------------------------------


def _entry(**overrides) -> dict:
    return {
        "file": "go-6-200.html", "sha256": "a" * 64, "designation": "General Order 6-200",
        "title": "Vehicle Pursuits", "document_type": "general-order", "version": "Rev. 4", **overrides,
    }


def _manifest(*documents: dict) -> LocalManifest:
    return LocalManifest.model_validate({"schema_version": 1, "documents": list(documents)})


class TestManifest:
    def test_fixture_manifests_approve_their_files(self):
        registry = load_registry(FIXTURES / "registry.json")
        for entry in registry.sources:
            if entry.manifest is not None:
                assert ManifestAdapter(repo_root=FIXTURES).discover(entry, None), entry.source_id

    @pytest.mark.parametrize("file", ["../outside.pdf", "/etc/passwd", "a//b.pdf", "./a.pdf", "a\\b.pdf"])
    def test_files_stay_inside_the_source_folder(self, file):
        with pytest.raises(ValidationError, match="relative path inside the source folder"):
            _manifest(_entry(file=file))

    def test_rejects_a_file_or_hash_listed_twice(self):
        with pytest.raises(ValidationError, match="file listed more than once"):
            _manifest(_entry(), _entry(sha256="b" * 64, designation="SOP 1"))
        with pytest.raises(ValidationError, match="sha256 listed more than once"):
            _manifest(_entry(), _entry(file="copy.html", designation="SOP 1"))

    def test_editions_need_distinct_start_dates(self):
        rev3 = _entry(file="rev3.html", sha256="b" * 64, version="Rev. 3", effective_start="2021-01-04")
        with pytest.raises(ValidationError, match="distinct effective_start"):
            _manifest(rev3, _entry())
        with pytest.raises(ValidationError, match="distinct effective_start"):
            _manifest(rev3, _entry(effective_start="2021-01-04"))

    def test_an_edition_cannot_outlast_its_replacement(self):
        rev3 = _entry(file="rev3.html", sha256="b" * 64, effective_start="2021-01-04", effective_end="2024-06-01")
        with pytest.raises(ValidationError, match="ends after"):
            _manifest(rev3, _entry(effective_start="2024-03-01"))

    def test_replacement_ends_the_prior_edition(self):
        rev3 = _entry(file="rev3.html", sha256="b" * 64, version="Rev. 3", effective_start="2021-01-04")
        rev4 = _entry(designation="general order  6-200", effective_start="2024-03-01")
        manifest = _manifest(rev4, rev3)
        assert manifest.effective_end(manifest.documents[1]) == date(2024, 3, 1)
        assert manifest.effective_end(manifest.documents[0]) is None

    def test_rejects_an_ocr_page_listed_twice(self):
        page = {"page": 2, "text_sha256": "c" * 64}
        with pytest.raises(ValidationError, match="listed twice"):
            _manifest(_entry(ocr_pages=[page, page]))


# ---------------------------------------------------------------------------
# Reading documents
# ---------------------------------------------------------------------------


class TestReading:
    def test_html_steps_keep_their_numbers_in_order(self):
        text = read_html(FIXTURES / "madison-pd" / PURSUIT_REV4)
        steps = [line.split(" ", 1)[0] for line in text.splitlines() if line[:2] in ("1.", "2.", "3.", "4.", "a.", "b.")]
        assert steps == ["1.", "2.", "3.", "a.", "b.", "4."]
        assert "a. The supervisor may end the pursuit at any time." in text

    def test_html_table_rows_carry_their_headers(self):
        text = read_html(FIXTURES / "madison-pd" / PURSUIT_REV4)
        assert "Table: Unit | Responsibility" in text
        assert "Unit: Secondary unit; Responsibility: Takes over radio communication with dispatch." in text

    def test_render_table_names_blank_headers_and_skips_empty_rows(self):
        assert render_table(["Item", None], [["Firearm", "Gun box"], [None, ""]]) == (
            "Table: Item | Column 2\nItem: Firearm; Column 2: Gun box"
        )

    def test_word_list_numbers_and_tables(self, tmp_path):
        document = DocxDocument()
        document.add_paragraph("EVIDENCE HANDLING")
        for step in ("Photograph the item.", "Wear gloves.", "Seal the package."):
            document.add_paragraph(step, style="List Number")
        table = document.add_table(rows=2, cols=2)
        for cell, value in zip(table.rows[0].cells + table.rows[1].cells, ["Item", "Retention", "Firearm", "Until case closes"]):
            cell.text = value
        path = tmp_path / "evidence.docx"
        document.save(path)
        text = read_docx(path)
        assert "1. Photograph the item.\n\n2. Wear gloves.\n\n3. Seal the package." in text
        assert "Item: Firearm; Retention: Until case closes" in text

    def test_unusable_text_layers(self):
        assert text_layer_unusable("", has_images=True)
        assert not text_layer_unusable("", has_images=False)  # a blank page
        assert text_layer_unusable("(cid:12)(cid:7)(cid:9) Policy", has_images=False)
        assert not text_layer_unusable("1. Photograph the item where it was found before moving it.", has_images=True)


# ---------------------------------------------------------------------------
# PDF manuals: steps, tables, pages, and OCR
# ---------------------------------------------------------------------------

SCANNED_STEP = "5. Store the sealed package in the evidence locker before the end of the shift."


def _manual() -> bytes:
    """A four-page evidence manual: steps across a page break, a table that
    continues onto the next page without its header row, and a scanned page."""
    p1 = PdfPage().text(72, 60, "EVIDENCE HANDLING")
    p1.text(72, 90, "1. Photograph the item where it was found.").text(72, 110, "2. Wear gloves when you collect the item.")
    p2 = PdfPage().text(72, 40, "Evidence Manual", size=8)
    p2.text(72, 70, "3. Seal the package and sign across the seal as required by Wis. Stat. § 968.205.")
    p2.text(72, 100, "RETENTION SCHEDULE")
    widths = [150, 150, 150]
    p2.table(72, 120, widths, [["Item", "Packaging", "Retention"], ["Firearm", "Gun box", "Until case closes"]])
    p3 = PdfPage().text(72, 40, "Evidence Manual", size=8)
    p3.table(72, 60, widths, [["Narcotics", "Heat-sealed bag", "Five years"], ["Clothing", "Paper bag", "Two years"]])
    p3.text(72, 200, "4. Log the package in the evidence system.")
    return build_pdf([p1, p2, p3, PdfPage(scan=blank_scan())])


class PdfRepo:
    """A Madison PD source holding only the PDF manual, with its manifest built for it."""

    def __init__(self, repo: Repo):
        self.repo = repo
        folder = repo.path / "madison-pd"
        (folder / "evidence-manual.pdf").write_bytes(_manual())
        self.sha256 = hashlib.sha256((folder / "evidence-manual.pdf").read_bytes()).hexdigest()
        self.set_ocr_pages([])

    def set_ocr_pages(self, pages: list[dict]) -> None:
        def edit(documents: list[dict]) -> None:
            documents[:] = [{
                "file": "evidence-manual.pdf", "sha256": self.sha256, "designation": "Manual 4",
                "title": "Evidence Handling", "document_type": "procedure-manual", "version": "2025-01",
                "effective_start": "2025-01-06", "ocr_pages": pages,
            }]
        self.repo.edit_manifest("madison-pd", edit)
        registry = json.loads((self.repo.path / "registry.json").read_text())
        for source in registry["sources"]:
            if source["source_id"] == "madison-pd-policies":
                source["formats"] = ["pdf"]
        (self.repo.path / "registry.json").write_text(json.dumps(registry))

    def sync(self):
        return self.repo.sync(source_ids=["madison-pd-policies"], allow_removals=True)


@pytest.fixture
def pdf_repo(repo):
    return PdfRepo(repo)


def _verified(page: int, text: str) -> dict:
    return {"page": page, "text_sha256": hash_text(text)}


class TestPdfManual:
    def test_a_scanned_page_must_be_verified(self, pdf_repo):
        with pytest.raises(Exception, match="pages 4 have no usable text layer"):
            pdf_repo.sync()
        assert pdf_repo.repo.ocr.read == []

    def test_verified_ocr_is_indexed_with_its_page(self, pdf_repo):
        pdf_repo.repo.ocr.pages[4] = SCANNED_STEP
        pdf_repo.set_ocr_pages([_verified(4, SCANNED_STEP)])
        pdf_repo.sync()
        assert pdf_repo.repo.ocr.read == [4]  # pages with a text layer are never OCR'd
        chunks = pdf_repo.repo.chunks().values()
        scanned = [m for m in chunks if m["start_page"] <= 4 <= m["end_page"]]
        assert scanned

    def test_ocr_that_reads_differently_fails(self, pdf_repo):
        pdf_repo.repo.ocr.pages[4] = SCANNED_STEP.replace("locker", "lock er")
        pdf_repo.set_ocr_pages([_verified(4, SCANNED_STEP)])
        with pytest.raises(Exception, match="OCR of page 4 reads differently"):
            pdf_repo.sync()

    def test_ocr_is_refused_for_a_page_with_a_text_layer(self, pdf_repo):
        pdf_repo.repo.ocr.pages[4] = SCANNED_STEP
        pdf_repo.set_ocr_pages([_verified(4, SCANNED_STEP), _verified(2, "anything")])
        with pytest.raises(Exception, match="page 2 has a usable text layer"):
            pdf_repo.sync()

    def test_steps_tables_and_pages_survive(self, pdf_repo):
        pdf_repo.repo.ocr.pages[4] = SCANNED_STEP
        pdf_repo.set_ocr_pages([_verified(4, SCANNED_STEP)])
        pdf_repo.sync()
        (revision,) = [r for r in pdf_repo.repo.revisions() if r.provision_id.endswith(":madison-pd/manual_4")]
        text = revision.text
        # Steps keep their numbers and order across the page breaks.
        order = [text.index(f"{n}. ") for n in range(1, 6)]
        assert order == sorted(order)
        # The continued table rows carry the header the first page gave them.
        assert "Item: Narcotics; Packaging: Heat-sealed bag; Retention: Five years" in text
        assert [a.pdf_page for a in revision.anchors] == [1, 2, 3, 4]

        chunks = [m for m in pdf_repo.repo.chunks().values() if m["revision_id"] == revision.revision_id]
        assert min(m["start_page"] for m in chunks) == 1 and max(m["end_page"] for m in chunks) == 4
        citing = [m for m in chunks if "968.205" in m["statute_numbers"].split(",")]
        assert citing and all(m["start_page"] <= 2 <= m["end_page"] for m in citing)

    def test_check_reports_pages_to_verify(self, pdf_repo):
        pdf_repo.repo.ocr.pages[4] = SCANNED_STEP
        entry = pdf_repo.repo.registry.get("madison-pd-policies")
        report, ready = check_source(entry, pdf_repo.repo.path, pdf_repo.repo.ocr)
        assert not ready
        assert "  page 4: no usable text layer, OCR NEEDS VERIFICATION" in report
        assert f'    {{"page": 4, "text_sha256": "{hash_text(SCANNED_STEP)}"}}' in report
        assert f"    | {SCANNED_STEP}" in report
        # Files left in the folder but not in the manifest are reported with their hash.
        assert any(line.startswith(f"{PURSUIT_REV4}: NOT APPROVED (sha256 ") for line in report)

        pdf_repo.set_ocr_pages([_verified(4, SCANNED_STEP)])
        report, _ = check_source(entry, pdf_repo.repo.path, pdf_repo.repo.ocr)
        assert "  page 4: no usable text layer, OCR verified" in report

    @pytest.mark.skipif(shutil.which(settings.OCR_COMMAND) is None, reason="Tesseract is not installed")
    def test_tesseract_reads_a_scanned_page(self, tmp_path):
        import pdfplumber
        from PIL import Image, ImageDraw, ImageFont

        image = Image.new("L", (1700, 2200), 255)
        draw = ImageDraw.Draw(image)
        for i, line in enumerate(["5. Store the sealed package", "in the evidence locker."]):
            draw.text((150, 200 + i * 90), line, fill=0, font=ImageFont.load_default(size=56))
        path = tmp_path / "scan.pdf"
        image.save(path, "PDF", resolution=200)
        with pdfplumber.open(path) as pdf:
            text = tesseract_ocr(pdf.pages[0])
        assert "Store the sealed package" in text and "evidence locker" in text


# ---------------------------------------------------------------------------
# Sync: captured facts, approval, and replacement
# ---------------------------------------------------------------------------


class TestImport:
    def test_records_each_documents_facts(self, synced):
        chunks = list(synced.chunks().values())
        (sop,) = {m["revision_id"]: m for m in chunks if m["source_id"] == "madison-pd-policies"
                  and m["document_type"] == "standard-operating-procedure"}.values()
        assert sop["jurisdiction_code"] == MADISON and sop["state_code"] == "us-wi"
        assert sop["agency"] == "madison-pd" and sop["collection"] == "agency_policy"
        assert sop["source_type"] == "policy" and sop["edition"] == "2023-09"
        assert sop["effective_start"] == 20230901 and sop["effective_end"] == 0
        assert sop["access"] == "agency"  # the source default
        assert sop["title"] == "Madison Police Department SOP 6-210, Tire Deflation Devices (2023-09)"
        assert sop["source_file"] == "madison-pd/tire-deflation-devices.txt"

        noise = next(m for m in chunks if m["source_id"] == "madison-ordinances")
        assert noise["collection"] == "municipal_code" and noise["source_type"] == "ordinance"
        assert noise["agency"] == "" and noise["access"] == "public"
        assert noise["effective_start"] == 0  # the ordinance states none, so it stays unknown
        # Its own section number is not a statute citation.
        assert "24.08" not in noise["statute_numbers"].split(",")

        revision = next(r for r in synced.revisions() if r.canonical_citation.endswith("SOP 6-210"))
        assert (revision.edition, str(revision.access), revision.heading) == ("2023-09", "agency", "Tire Deflation Devices")

    def test_similarly_named_policies_are_distinct_provisions(self, synced):
        ids = {r.provision_id for r in synced.revisions() if r.heading == "Vehicle Pursuits"}
        assert ids == {
            "us-wi-madison:agency_policy:madison-pd/general_order_6-200",
            "us-wi-madison:agency_policy:uw-madison-pd/general_order_6-200",
            "us-wi-milwaukee:agency_policy:milwaukee-pd/sop_660",
        }

    def test_a_changed_file_is_not_approved(self, repo):
        (repo.path / "madison-pd" / PURSUIT_REV4).write_text("<p>Edited without approval.</p>")
        with pytest.raises(ValueError, match="changed since it was approved"):
            repo.sync()

    def test_a_missing_file_fails(self, repo):
        (repo.path / "madison-pd" / PURSUIT_REV4).unlink()
        with pytest.raises(FileNotFoundError, match="approved file"):
            repo.sync()

    def test_an_unlisted_file_is_not_indexed(self, repo, caplog):
        (repo.path / "milwaukee-pd" / "draft-sop-661.html").write_text("<p>Draft foot pursuit procedure.</p>")
        with caplog.at_level(logging.WARNING):
            repo.sync()
        assert "draft-sop-661.html is not in the manifest" in caplog.text
        assert not any("draft" in m["source_file"] for m in repo.chunks().values())

    def test_a_manifest_edit_rebuilds_the_extraction(self, synced):
        synced.edit_manifest("milwaukee-pd", lambda docs: docs[0].update(version="2023-02"))
        synced.sync()
        editions = {m["edition"] for m in synced.chunks().values() if m["source_id"] == "milwaukee-pd-policies"}
        assert editions == {"2023-02"}

    def test_a_document_cannot_open_access_beyond_its_agency(self, repo):
        repo.edit_manifest("madison-code", lambda docs: docs[0].update(access="agency"))
        with pytest.raises(Exception, match="limits access to an agency"):
            repo.sync()


class TestReplacement:
    QUERY = "vehicle pursuit authorization felony"

    def _madison_titles(self, repo: Repo, **scope) -> set[str]:
        return {t for t in _titles(repo.search(self.QUERY, _scope(agency="madison-pd", **scope))) if "6-200" in t}

    def test_replacing_a_manual_keeps_its_history(self, repo):
        rev4 = json.loads(repo.manifest_path("madison-pd").read_text())["documents"][1]
        repo.edit_manifest("madison-pd", lambda docs: docs.pop(1))
        repo.sync()
        assert self._madison_titles(repo) == {"Madison Police Department General Order 6-200, Vehicle Pursuits (Rev. 3)"}

        repo.edit_manifest("madison-pd", lambda docs: docs.insert(1, rev4))
        repo.sync()
        # Current-policy results show only the replacement...
        assert self._madison_titles(repo) == {"Madison Police Department General Order 6-200, Vehicle Pursuits (Rev. 4)"}
        # ...the prior edition answers for dates it covered...
        historical = self._madison_titles(repo, as_of=date(2022, 6, 1), historical=True)
        assert historical == {"Madison Police Department General Order 6-200, Vehicle Pursuits (Rev. 3)"}
        # ...and both remain revisions of one provision.
        editions = {r.edition: r for r in repo.revisions() if r.provision_id.endswith(":madison-pd/general_order_6-200")}
        assert set(editions) == {"Rev. 3", "Rev. 4"}
        assert editions["Rev. 3"].effective_end == date(2024, 3, 1)
        # The other agency's order with the same number is untouched.
        uw = repo.search(self.QUERY, _scope(agency="uw-madison-pd"))
        assert {s for s in _sources(uw) if s.endswith("-pd-policies")} == {"uw-madison-pd-policies"}

    def test_a_replacement_dated_later_leaves_the_current_edition_in_force(self, synced):
        titles = self._madison_titles(synced, as_of=date(2024, 2, 1))
        assert titles == {"Madison Police Department General Order 6-200, Vehicle Pursuits (Rev. 3)"}

    def test_dropping_a_prior_edition_needs_allow_removals(self, synced):
        (synced.path / "madison-pd" / PURSUIT_REV3).unlink()
        synced.edit_manifest("madison-pd", lambda docs: docs.pop(0))
        with pytest.raises(ReleaseValidationError, match="madison-pd-policies editions in the active release are missing"):
            synced.sync()
        synced.sync(allow_removals=True)
        editions = {r.edition for r in synced.revisions() if r.provision_id.endswith(":madison-pd/general_order_6-200")}
        assert editions == {"Rev. 4"}

    def test_overwriting_an_edition_in_place_keeps_its_entry_required(self, synced):
        path = synced.path / "milwaukee-pd" / "sop-660-vehicle-pursuits.html"
        path.write_text(path.read_text().replace("reckless driving", "reckless driving or fleeing"))
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        synced.edit_manifest("milwaukee-pd", lambda docs: docs[0].update(sha256=sha, version="2025-01"))
        with pytest.raises(Exception, match="keep a replaced edition's file and manifest entry"):
            synced.sync()


# ---------------------------------------------------------------------------
# Retrieval boundaries
# ---------------------------------------------------------------------------


class TestBoundaries:
    PURSUIT = "vehicle pursuits general order pursuit authorization"

    def test_each_agency_sees_only_its_own_pursuit_policy(self, synced):
        for agency, source in [
            ("madison-pd", "madison-pd-policies"),
            ("uw-madison-pd", "uw-madison-pd-policies"),
            ("milwaukee-pd", "milwaukee-pd-policies"),
        ]:
            found = _sources(synced.search(self.PURSUIT, _scope(agency=agency, locality=MADISON)))
            assert found & {"madison-pd-policies", "uw-madison-pd-policies", "milwaukee-pd-policies"} == {source}

    def test_no_agency_sees_no_policy(self, synced):
        found = _sources(synced.search(self.PURSUIT, _scope(locality=MADISON)))
        assert not any(source.endswith("-pd-policies") for source in found)

    def test_limited_procedure_needs_an_authenticated_member(self, synced):
        query = "tire deflation device barrier"
        public = _titles(synced.search(query, _scope(agency="madison-pd")))
        member = _titles(synced.search(query, _scope(agency="madison-pd", authorized_agency="madison-pd")))
        outsider = _titles(synced.search(query, _scope(agency="madison-pd", authorized_agency="uw-madison-pd")))
        sop = "Madison Police Department SOP 6-210, Tire Deflation Devices (2023-09)"
        assert sop in member and sop not in public and sop not in outsider

    def test_city_codes_apply_only_in_their_city(self, synced):
        query = "noise sound amplifying device audible"
        assert _sources(synced.search(query, _scope(locality=MADISON))) & {"madison-ordinances", "milwaukee-ordinances"} \
            == {"madison-ordinances"}
        assert _sources(synced.search(query, _scope(locality="us-wi-milwaukee"))) & {
            "madison-ordinances", "milwaukee-ordinances"} == {"milwaukee-ordinances"}
        assert not _sources(synced.search(query, _scope())) & {"madison-ordinances", "milwaukee-ordinances"}


class TestPolicyCitingStatute:
    def test_policy_records_the_statute_it_cites(self, synced):
        cited = {m["statute_numbers"] for m in synced.chunks().values()
                 if m["title"].endswith("(Rev. 4)") and "PURSUIT PROCEDURE" in m["context_header"]}
        assert cited == {"346.03"}

    def test_statute_query_without_an_agency_returns_the_statute_alone(self, synced):
        found = synced.search("346.03 authorized emergency vehicle siren", _scope())
        assert _sources(found) == {"fixture-wi-statutes"}

    def test_cross_reference_resolves_to_the_statute_text(self, synced):
        scope = _scope(agency="madison-pd")
        first = fetch_cross_referenced_chunks(["346.03"], scope)[0]
        assert first["metadata"]["source_id"] == "fixture-wi-statutes"

    def test_policy_answer_brings_in_the_cited_statute(self, synced):
        result = retrieve("pursuit procedure lights and siren", (_scope(agency="madison-pd"),))
        sources = [p["source_file"] for p in result.passages]
        assert "madison-pd/general-order-6-200-rev4.html" in sources
        assert "statutes/346-03.html" in sources


# ---------------------------------------------------------------------------
# API access
# ---------------------------------------------------------------------------

TOKEN = "madison-member-token"


class TestApiAccess:
    client = TestClient(app)
    QUERY = {"query": "tire deflation device barrier", "jurisdiction": MADISON, "agency": "madison-pd"}

    @pytest.fixture(autouse=True)
    def _tokens(self, monkeypatch):
        monkeypatch.setattr(settings, "ACCESS_TOKENS", {hashlib.sha256(TOKEN.encode()).hexdigest(): "madison-pd"})

    def _search(self, synced, headers=None, **body):
        response = self.client.post("/api/search", json={**self.QUERY, **body}, headers=headers or {})
        return response

    def _titles(self, response) -> set[str]:
        return {r["metadata"]["title"] for r in response.json()["results"]}

    def test_without_a_token_only_public_documents(self, synced):
        response = self._search(synced)
        assert response.status_code == 200
        assert not any("SOP 6-210" in t for t in self._titles(response))
        assert response.json()["scope"]["authorized_agency"] is None
        assert response.json()["scope"]["locality"] == MADISON

    def test_a_member_token_admits_limited_documents(self, synced):
        response = self._search(synced, headers={"Authorization": f"Bearer {TOKEN}"})
        assert any("SOP 6-210" in t for t in self._titles(response))
        assert response.json()["scope"]["authorized_agency"] == "madison-pd"

    def test_the_agency_defaults_to_the_callers(self, synced):
        body = {k: v for k, v in self.QUERY.items() if k != "agency"}
        response = self.client.post("/api/search", json=body, headers={"Authorization": f"Bearer {TOKEN}"})
        assert response.json()["scope"]["agency"] == "madison-pd"
        assert any("SOP 6-210" in t for t in self._titles(response))

    def test_a_member_of_one_agency_sees_only_public_documents_of_another(self, synced):
        response = self._search(synced, headers={"Authorization": f"Bearer {TOKEN}"}, agency="uw-madison-pd")
        assert response.status_code == 200
        assert not any("SOP 6-210" in t for t in self._titles(response))

    @pytest.mark.parametrize("header", ["Bearer wrong-token", "Basic " + TOKEN, "Bearer "])
    def test_an_invalid_token_is_rejected(self, synced, header):
        response = self._search(synced, headers={"Authorization": header})
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
