"""Tests for the source registry and versioned provision contract."""

import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from backend.sources.models import (
    AsOfStatus,
    Collection,
    ProvisionRevision,
    RevisionStatus,
    SourceDocument,
    SourceKind,
    SourceRegistry,
    make_provision_id,
    normalize_designation,
    resolve_as_of,
)
from backend.sources.registry import (
    find_local_source,
    hash_file,
    load_registry,
    merge_source_documents,
)

FIXTURES = Path(__file__).parent / "fixtures" / "sources"
REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def documents() -> list[SourceDocument]:
    raw = (FIXTURES / "documents.json").read_bytes()
    return TypeAdapter(list[SourceDocument]).validate_json(raw)


@pytest.fixture(scope="module")
def revisions() -> list[ProvisionRevision]:
    raw = (FIXTURES / "revisions.json").read_bytes()
    return TypeAdapter(list[ProvisionRevision]).validate_json(raw)


def _of(revisions: list[ProvisionRevision], provision_id: str) -> list[ProvisionRevision]:
    return [r for r in revisions if r.provision_id == provision_id]


def _raw_revision(index: int) -> dict:
    return json.loads((FIXTURES / "revisions.json").read_text())[index]


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


class TestRegistry:
    def test_project_registry_loads(self):
        registry = load_registry()
        wi = registry.get("wi-statutes")
        assert wi.jurisdiction == "us-wi"
        assert wi.collection is Collection.STATUTES
        assert wi.coverage.units == ("346", "968")
        assert registry.get("mn-statutes").update_signals[0].url is not None

    def test_project_local_sources_exist(self):
        for entry in load_registry().sources:
            if entry.kind is SourceKind.LOCAL:
                assert (REPO_ROOT / entry.local_path).is_dir(), entry.source_id

    def test_fixture_registry_loads(self):
        registry = load_registry(FIXTURES / "registry.json")
        assert [s.source_id for s in registry.sources] == [
            "wi-fixture-statutes",
            "mn-fixture-statutes",
            "local-fixture-statutes",
        ]

    def test_rejects_duplicate_source_ids(self):
        data = json.loads((FIXTURES / "registry.json").read_text())
        data["sources"].append(data["sources"][0])
        with pytest.raises(ValidationError, match="duplicate source_id"):
            SourceRegistry.model_validate(data)

    def test_official_source_needs_discovery_url(self):
        data = json.loads((FIXTURES / "registry.json").read_text())
        del data["sources"][0]["discovery_url"]
        with pytest.raises(ValidationError, match="needs a discovery_url"):
            SourceRegistry.model_validate(data)

    def test_local_source_needs_path(self):
        data = json.loads((FIXTURES / "registry.json").read_text())
        del data["sources"][2]["local_path"]
        with pytest.raises(ValidationError, match="needs a local_path"):
            SourceRegistry.model_validate(data)

    def test_change_list_signal_needs_url(self):
        data = json.loads((FIXTURES / "registry.json").read_text())
        del data["sources"][1]["update_signals"][0]["url"]
        with pytest.raises(ValidationError, match="needs a url"):
            SourceRegistry.model_validate(data)

    def test_rejects_unknown_fields(self):
        data = json.loads((FIXTURES / "registry.json").read_text())
        data["sources"][0]["current"] = True
        with pytest.raises(ValidationError):
            SourceRegistry.model_validate(data)

    def test_agency_policy_source_needs_agency(self):
        data = json.loads((FIXTURES / "registry.json").read_text())
        data["sources"][2]["collection"] = "agency_policy"
        data["sources"][2]["manifest"] = "manifest.json"
        with pytest.raises(ValidationError, match="needs an agency"):
            SourceRegistry.model_validate(data)
        data["sources"][2]["agency"] = "madison-pd"
        assert SourceRegistry.model_validate(data).sources[2].agency == "madison-pd"

    @pytest.mark.parametrize("collection", ["agency_policy", "municipal_code"])
    def test_local_policies_and_codes_need_a_manifest(self, collection):
        data = json.loads((FIXTURES / "registry.json").read_text())
        data["sources"][2].update(collection=collection, agency="madison-pd")
        with pytest.raises(ValidationError, match="needs a manifest"):
            SourceRegistry.model_validate(data)

    def test_only_local_sources_have_a_manifest(self):
        data = json.loads((FIXTURES / "registry.json").read_text())
        data["sources"][0]["manifest"] = "manifest.json"
        with pytest.raises(ValidationError, match="only a local source"):
            SourceRegistry.model_validate(data)

    def test_agency_access_needs_an_agency(self):
        data = json.loads((FIXTURES / "registry.json").read_text())
        data["sources"][2]["access"] = "agency"
        with pytest.raises(ValidationError, match="limits access to its agency"):
            SourceRegistry.model_validate(data)

    def test_finds_the_local_source_of_each_project_file(self):
        registry = load_registry()
        entry = find_local_source(registry, REPO_ROOT / "data" / "statute" / "statute_1.pdf")
        assert entry is not None and entry.source_id == "local-wi-statutes"
        assert find_local_source(registry, REPO_ROOT / "README.md") is None


# ---------------------------------------------------------------------------
# Source documents
# ---------------------------------------------------------------------------


class TestSourceDocuments:
    def test_fixture_hashes_match_files(self, documents):
        for document in documents:
            for location in document.locations:
                assert hash_file(FIXTURES / location.local_path) == document.sha256

    def test_duplicate_files_merge_into_one_document(self, documents):
        merged = merge_source_documents(documents)
        assert len(documents) == 5
        assert len(merged) == 4
        duplicate = next(d for d in merged if len(d.locations) == 2)
        assert [loc.local_path for loc in duplicate.locations] == [
            "files/wi-900-2024.html",
            "files/wi-900-2024 (copy).html",
        ]

    def test_merge_is_idempotent(self, documents):
        once = merge_source_documents(documents)
        assert merge_source_documents([*once, *documents]) == once

    def test_same_bytes_under_two_sources_is_an_error(self, documents):
        clash = documents[0].model_copy(update={"source_id": "mn-fixture-statutes"})
        with pytest.raises(ValueError, match="registered as"):
            merge_source_documents([documents[0], clash])

    def test_every_revision_points_at_an_archived_document(self, documents, revisions):
        hashes = {d.sha256 for d in documents}
        assert {r.source_sha256 for r in revisions} <= hashes


# ---------------------------------------------------------------------------
# Provision and revision identity
# ---------------------------------------------------------------------------


class TestIdentity:
    @pytest.mark.parametrize(
        ("designation", "expected"),
        [
            ("346.63", "346.63"),
            ("§ 346.63", "346.63"),
            ("Section 169A.20", "169a.20"),
            ("625 ILCS 5/11-501", "625_ilcs_5/11-501"),
        ],
    )
    def test_normalize_designation(self, designation, expected):
        assert normalize_designation(designation) == expected

    @pytest.mark.parametrize("designation", ["", "  ", "§", "12:34", "a@b"])
    def test_rejects_unusable_designation(self, designation):
        with pytest.raises(ValueError):
            normalize_designation(designation)

    def test_provision_id_is_stable_across_editions(self, revisions):
        speed = _of(revisions, "us-wi:statutes:900.10")
        assert len(speed) == 3
        assert make_provision_id("us-wi", Collection.STATUTES, "§ 900.10") == "us-wi:statutes:900.10"

    def test_amendment_gets_a_new_revision_id(self, revisions):
        original, amended, _ = _of(revisions, "us-wi:statutes:900.10")
        assert original.revision_id != amended.revision_id
        assert original.revision_id.startswith("us-wi:statutes:900.10@")

    def test_reflowed_duplicate_text_shares_a_revision_id(self, revisions):
        _, amended, reflowed = _of(revisions, "us-wi:statutes:900.10")
        assert amended.text != reflowed.text
        assert amended.revision_id == reflowed.revision_id

    def test_repeal_is_its_own_revision(self, revisions):
        active, repeal = _of(revisions, "us-wi:statutes:900.20")
        assert repeal.status is RevisionStatus.REPEALED
        assert repeal.revision_id != active.revision_id

    def test_same_section_number_in_two_states_differs(self):
        wi = make_provision_id("us-wi", Collection.STATUTES, "900.40")
        mn = make_provision_id("us-mn", Collection.STATUTES, "900.40")
        assert wi != mn

    def test_tampered_text_fails_to_load(self, revisions):
        stored = revisions[0].model_dump(mode="json")
        stored["text"] = "(1) No person may drive faster than 75 miles per hour on a fixture road."
        with pytest.raises(ValidationError, match="does not match the text"):
            ProvisionRevision.model_validate(stored)

    def test_revisions_are_immutable(self, revisions):
        with pytest.raises(ValidationError):
            revisions[0].effective_start = date(2000, 1, 1)


# ---------------------------------------------------------------------------
# Metadata preservation
# ---------------------------------------------------------------------------


class TestMetadata:
    def test_round_trip_preserves_metadata(self, revisions):
        original = revisions[1]
        restored = ProvisionRevision.model_validate_json(original.model_dump_json())
        assert restored == original
        assert restored.canonical_citation == "Wis. Stat. § 900.10"
        assert str(restored.publisher_url) == "https://wi.example.org/statutes/900.html#900.10"
        assert restored.publication_date == date(2024, 2, 15)
        assert restored.effective_start == date(2024, 3, 1)
        assert [a.url_fragment for a in restored.anchors] == ["900.10(1)", "900.10(2)"]

    def test_pdf_page_anchor(self, revisions):
        reflowed = _of(revisions, "us-wi:statutes:900.10")[2]
        assert reflowed.anchors[0].pdf_page == 3

    def test_anchor_needs_a_locator(self):
        data = _raw_revision(0)
        data["anchors"] = [{"label": "(1)"}]
        with pytest.raises(ValidationError, match="needs a url_fragment, a url, or a pdf_page"):
            ProvisionRevision.model_validate(data)

    def test_missing_effective_date_stays_unknown(self, revisions):
        (permit,) = _of(revisions, "us-mn:statutes:900.30")
        assert permit.publication_date == date(2026, 6, 1)
        assert permit.effective_start is None
        assert permit.in_force_on(date(2026, 12, 7)) is None

    def test_effective_end_must_follow_start(self):
        data = _raw_revision(0)
        data["effective_end"] = "2021-07-01"
        with pytest.raises(ValidationError, match="effective_end must be after"):
            ProvisionRevision.model_validate(data)


# ---------------------------------------------------------------------------
# As-of resolution
# ---------------------------------------------------------------------------


class TestResolveAsOf:
    def test_amended_provision_before_and_after(self, revisions):
        speed = _of(revisions, "us-wi:statutes:900.10")
        before = resolve_as_of(speed, date(2023, 1, 1))
        after = resolve_as_of(speed, date(2024, 3, 1))
        assert before.status is AsOfStatus.IN_FORCE
        assert "55 miles" in before.revision.text
        assert after.status is AsOfStatus.IN_FORCE
        assert "65 miles" in after.revision.text

    def test_before_first_revision(self, revisions):
        speed = _of(revisions, "us-wi:statutes:900.10")
        result = resolve_as_of(speed, date(2020, 1, 1))
        assert result.status is AsOfStatus.NOT_YET_EFFECTIVE

    def test_repealed_provision(self, revisions):
        lamp = _of(revisions, "us-wi:statutes:900.20")
        assert resolve_as_of(lamp, date(2024, 7, 31)).status is AsOfStatus.IN_FORCE
        repealed = resolve_as_of(lamp, date(2024, 8, 1))
        assert repealed.status is AsOfStatus.REPEALED
        assert repealed.revision.status is RevisionStatus.REPEALED

    def test_future_effective_amendment_is_not_current(self, revisions):
        fee = _of(revisions, "us-mn:statutes:900.40")
        today = resolve_as_of(fee, date(2026, 12, 7))
        assert today.status is AsOfStatus.IN_FORCE
        assert "$10" in today.revision.text
        assert "$15" in resolve_as_of(fee, date(2027, 8, 1)).revision.text

    def test_fetch_date_cannot_make_a_record_current(self, documents, revisions):
        (permit,) = _of(revisions, "us-mn:statutes:900.30")
        (source,) = [d for d in documents if d.sha256 == permit.source_sha256]
        fetched = source.locations[0].retrieved_at.date()
        for as_of in (fetched, date(2026, 12, 7), date(2030, 1, 1)):
            result = resolve_as_of([permit], as_of)
            assert result.status is AsOfStatus.UNKNOWN
            assert result.revision is None

    def test_undated_revision_blocks_a_dated_one(self, revisions):
        (permit,) = _of(revisions, "us-mn:statutes:900.30")
        dated = ProvisionRevision.model_validate(
            {**_raw_revision(5), "text": "A fixture permit is valid for six months.", "effective_start": "2020-01-01"}
        )
        result = resolve_as_of([dated, permit], date(2026, 12, 7))
        assert result.status is AsOfStatus.UNKNOWN

    def test_duplicate_revisions_collapse(self, revisions):
        speed = _of(revisions, "us-wi:statutes:900.10")
        result = resolve_as_of([*speed, *speed], date(2025, 1, 1))
        assert result.status is AsOfStatus.IN_FORCE

    def test_duplicates_with_conflicting_dates_are_unknown(self, revisions):
        _, amended, _ = _of(revisions, "us-wi:statutes:900.10")
        conflicting = ProvisionRevision.model_validate({**_raw_revision(2), "effective_start": "2024-04-01"})
        assert conflicting.revision_id == amended.revision_id
        result = resolve_as_of([amended, conflicting], date(2025, 1, 1))
        assert result.status is AsOfStatus.UNKNOWN

    def test_expired_provision(self):
        sunset = ProvisionRevision.model_validate({**_raw_revision(6), "effective_end": "2025-01-01"})
        assert resolve_as_of([sunset], date(2024, 12, 31)).status is AsOfStatus.IN_FORCE
        assert resolve_as_of([sunset], date(2025, 1, 1)).status is AsOfStatus.EXPIRED

    def test_undated_revision_that_ended(self, revisions):
        (permit,) = _of(revisions, "us-mn:statutes:900.30")
        ended = permit.model_copy(update={"effective_end": date(2026, 7, 1)})
        assert resolve_as_of([ended], date(2026, 6, 30)).status is AsOfStatus.UNKNOWN
        assert resolve_as_of([ended], date(2026, 7, 1)).status is AsOfStatus.EXPIRED

    def test_no_revisions(self):
        assert resolve_as_of([], date(2026, 1, 1)).status is AsOfStatus.UNKNOWN

    def test_rejects_mixed_provisions(self, revisions):
        with pytest.raises(ValueError, match="span several provisions"):
            resolve_as_of(revisions, date(2026, 1, 1))
