"""Exercise the Illinois statute and rule adapters from discovery through release and retrieval.

See ``backend.tests.publisher_harness`` for the fake publishers they sync
from. The Wisconsin and Minnesota pilots sync beside Illinois, so the
labeled questions run current and historical retrieval across all three.
"""

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest

from backend.benchmark.dataset import squash
from backend.config import settings
from backend.ingestion.fetch import tls_context
from backend.ingestion.publishers.illinois import (
    IllinoisAdminCodeAdapter,
    IllinoisStatutesAdapter,
    il_part_page,
    il_section_page,
    il_source_note,
)
from backend.retrieval.hybrid_search import invalidate_corpus_cache
from backend.retrieval.scope import RetrievalScope
from backend.sources.models import AsOfStatus, ProvisionRevision, RevisionStatus, resolve_as_of
from backend.tests.publisher_harness import (
    FIXTURES,
    IL,
    IL_FTP,
    IL_JCAR,
    IL_RULE_PAGES,
    IL_RULE_PAGES_AMENDED,
    IL_SECTIONS,
    IL_STATUTE_PAGES,
    IL_STATUTE_PAGES_AMENDED,
    RULE_PAGES,
    RULE_PAGES_AMENDED,
    RULE_PDFS,
    STATUTE_PAGES,
    STATUTE_PAGES_AMENDED,
    STATUTE_PDFS,
    Pilot,
)

IL_SOURCES = ("il-statutes", "il-admin-code")
SANCTIONS = "us-il:statutes:625_ilcs_5/11-501.01"
QUESTIONING = "us-il:statutes:725_ilcs_5/107-14"
OBSERVATION = "us-il:administrative_code:20_ill._adm._code_1286.310"
PA_104_695 = f"{IL_FTP}/Public%20Acts/104/104-0695.htm"
PA_104_900 = f"{IL_FTP}/Public%20Acts/104/104-0900.htm"
TODAY = date(2026, 12, 8)


def _pilot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sources: tuple[str, ...], pages: dict[str, str],
) -> Iterator[Pilot]:
    pilot = Pilot(tmp_path, sources, pages, {**STATUTE_PDFS, **RULE_PDFS})
    monkeypatch.setattr(settings, "INDEX_DIR", str(pilot.root))
    invalidate_corpus_cache()
    yield pilot
    invalidate_corpus_cache()


@pytest.fixture
def pilot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Pilot]:
    yield from _pilot(tmp_path, monkeypatch, IL_SOURCES, {**IL_STATUTE_PAGES, **IL_RULE_PAGES})


def _hits(pilot: Pilot, query: str, scope: RetrievalScope, provision_id: str) -> set[str]:
    """The revisions of ``provision_id`` that retrieval returns in ``scope``."""
    invalidate_corpus_cache()
    results = pilot.search(query, scope)
    return {r["metadata"]["revision_id"] for r in results if r["metadata"]["provision_id"] == provision_id}


def _by_start(revisions: list[ProvisionRevision]) -> list[ProvisionRevision]:
    return sorted(revisions, key=lambda r: r.effective_start or date.min)


def _serve(pilot: Pilot, tmp_path: Path, url: str, fixture: str, old: str, new: str) -> None:
    """Serve a copy of ``fixture`` with ``old`` replaced by ``new`` at ``url``."""
    text = (FIXTURES / fixture).read_text(encoding="latin-1")
    assert text.count(old) == 1, old
    path = tmp_path / f"edited-{fixture}"
    path.write_text(text.replace(old, new), encoding="latin-1")
    pilot.publishers.pages[url] = str(path)


def test_discovers_sections_and_keeps_the_files_they_are_read_with(pilot: Pilot):
    first = pilot.run()
    assert first.published
    documents = {
        str(item.document.locations[0].url) for item in pilot.store.active_manifest().documents["il-statutes"]
    }
    assert {f"{IL_FTP}/ILCS/aReadMe/Section%20Sequence.txt", PA_104_695} <= documents
    assert f"{IL_SECTIONS}/062500050K11-417.htm" not in documents  # Art. IV, outside the coverage

    (dui,) = pilot.revisions("us-il:statutes:625_ilcs_5/11-501")
    assert dui.canonical_citation == "625 ILCS 5/11-501"
    assert str(dui.publisher_url) == f"{IL_SECTIONS}/062500050K11-501.htm"
    assert [level.label for level in dui.hierarchy] == ["625 ILCS 5/", "625 ILCS 5/Ch. 11", "625 ILCS 5/Ch. 11 Art. V"]
    assert dui.history_note == "P.A. 101-363, eff. 8-9-19; 102-982, eff. 7-1-23"
    assert [u.effective_date for u in dui.updates] == [date(2019, 8, 9), date(2023, 7, 1)]
    assert dui.effective_start == date(2023, 7, 1)
    assert dui.text.startswith("(a) A person shall not drive or be in actual physical control")

    (repealed,) = pilot.revisions("us-il:statutes:625_ilcs_5/11-504")
    assert (repealed.status, repealed.effective_start) == (RevisionStatus.REPEALED, date(2008, 1, 1))
    (warrant,) = pilot.revisions("us-il:statutes:725_ilcs_5/108-13")
    assert (warrant.heading, warrant.effective_start) == ("When warrant may be executed.", None)

    (adopted,) = pilot.revisions("us-il:administrative_code:20_ill._adm._code_1286.30")
    assert adopted.effective_start == date(2001, 2, 1)
    assert adopted.history_note == "adopted at 25 Ill. Reg. 3023, effective February 1, 2001"
    (observation,) = pilot.revisions(OBSERVATION)
    assert observation.effective_start == date(2004, 6, 30)
    assert [level.label for level in observation.hierarchy] == ["Title 20", "Chapter II", "Part 1286", "Subpart D"]
    assert str(observation.hierarchy[2].url) == f"{IL_JCAR}/EntirePart?titlepart=02001286"
    assert str(observation.publisher_url) == f"{IL}/commission/jcar/admincode/020/020012860D03100R.html"
    # The Part's authority cites the statutes the rule implements.
    assert "us-il:statutes:625_ilcs_5/11-501.2" in observation.cites
    (training,) = pilot.revisions("us-il:administrative_code:20_ill._adm._code_1720.100")
    assert (training.status, training.effective_start) == (RevisionStatus.REPEALED, date(2023, 6, 23))

    unchanged = pilot.run()
    assert (unchanged.release_id, unchanged.published) == (first.release_id, False)
    assert (unchanged.embeddings_created, unchanged.extractions_built) == (0, 0)


def test_public_act_dates_both_versions_the_page_shows(pilot: Pilot):
    pilot.run()
    before, after = _by_start(pilot.revisions(SANCTIONS))
    assert (before.effective_start, before.effective_end) == (date(2025, 6, 16), date(2027, 1, 1))
    assert (after.effective_start, after.effective_end) == (date(2027, 1, 1), None)
    assert resolve_as_of([before, after], TODAY).revision == before
    assert resolve_as_of([before, after], date(2027, 1, 1)).revision == after

    query = "625 ILCS 5/11-501.01 additional administrative sanctions Secretary of State Police DUI Fund"
    assert _hits(pilot, query, RetrievalScope("us-il", TODAY), SANCTIONS) == {before.revision_id}
    assert _hits(pilot, query, RetrievalScope("us-il", date(2027, 2, 1)), SANCTIONS) == {after.revision_id}


def test_text_compiled_ahead_of_its_act_is_rebuilt_from_the_act(pilot: Pilot):
    pilot.run()
    (original,) = pilot.revisions(QUESTIONING)
    pilot.publishers.pages.update(IL_STATUTE_PAGES_AMENDED)
    assert pilot.run().published

    prior, amended = _by_start(pilot.revisions(QUESTIONING))
    # The Act's struck text is the original page's text, so it is the same revision, now with an end.
    assert prior.revision_id == original.revision_id
    assert (prior.effective_start, prior.effective_end) == (date(2016, 1, 1), date(2027, 7, 1))
    assert prior.history_note == "P.A. 99-352, eff. 1-1-16"
    assert (amended.effective_start, amended.effective_end) == (date(2027, 7, 1), None)
    assert "shall inform the person of the reason for the stop" in amended.text
    documents = pilot.store.active_manifest().documents["il-statutes"]
    assert PA_104_900 in {str(item.document.locations[0].url) for item in documents}
    # The earlier copy of the page holds no revision of its own, so it is not kept.
    assert sum(str(item.document.locations[0].url).endswith("107-14.htm") for item in documents) == 1

    query = "725 ILCS 5/107-14 temporary questioning demand name address explanation"
    assert _hits(pilot, query, RetrievalScope("us-il", TODAY), QUESTIONING) == {prior.revision_id}
    assert _hits(pilot, query, RetrievalScope("us-il", date(2027, 8, 1)), QUESTIONING) == {amended.revision_id}


def test_versions_an_act_does_not_reconcile_stay_out_of_current_law(pilot: Pilot, tmp_path: Path):
    # The Act's new text differs from the "after" version by one word.
    _serve(pilot, tmp_path, PA_104_695, "il-pa-104-0695.htm", "(c) (Blank).", "(c) (Reserved).")
    pilot.run()
    versions = pilot.revisions(SANCTIONS)
    assert len(versions) == 2
    # Neither version states when it took effect, though the later note still dates the earlier one's end.
    assert all(v.effective_start is None for v in versions)
    for day in (TODAY, date(2027, 2, 1)):
        assert resolve_as_of(versions, day).status is AsOfStatus.UNKNOWN
    rows = pilot.store.keyword_rows(pilot.store.active_id())
    assert not [row for row in rows if row.metadata["provision_id"] == SANCTIONS]
    query = "625 ILCS 5/11-501.01 additional administrative sanctions"
    for day in (TODAY, date(2027, 2, 1)):
        assert _hits(pilot, query, RetrievalScope("us-il", day), SANCTIONS) == set()


def test_text_ahead_of_an_act_that_does_not_print_it_has_no_prior_version(pilot: Pilot, tmp_path: Path):
    pilot.publishers.pages.update(IL_STATUTE_PAGES_AMENDED)
    _serve(
        pilot, tmp_path, PA_104_900, "il-pa-104-0900.htm",
        "vicinity of where the person was stopped.", "vicinity of the stop.",
    )
    pilot.run()
    (shown,) = pilot.revisions(QUESTIONING)
    assert shown.effective_start == date(2027, 7, 1)
    query = "725 ILCS 5/107-14 temporary questioning demand name address explanation"
    assert _hits(pilot, query, RetrievalScope("us-il", TODAY), QUESTIONING) == set()
    assert _hits(pilot, query, RetrievalScope("us-il", date(2027, 8, 1)), QUESTIONING) == {shown.revision_id}


def test_rule_notices_date_an_amendment_and_end_the_text_it_replaces(pilot: Pilot):
    pilot.run()
    (original,) = pilot.revisions(OBSERVATION)
    pilot.publishers.pages.update(IL_RULE_PAGES_AMENDED)
    assert pilot.run().published

    earlier, later = _by_start(pilot.revisions(OBSERVATION))
    assert earlier.revision_id == original.revision_id
    assert (earlier.effective_start, earlier.effective_end) == (date(2004, 6, 30), date(2027, 1, 15))
    assert (later.effective_start, later.history_note) == (
        date(2027, 1, 15), "Amended at 51 Ill. Reg. 1234, effective January 15, 2027",
    )
    # A section the notice did not change keeps one revision.
    assert len(pilot.revisions("us-il:administrative_code:20_ill._adm._code_1286.210")) == 1


def test_rule_notice_the_part_does_not_list_stays_out_of_current_law(pilot: Pilot, tmp_path: Path):
    url = f"{IL}/commission/jcar/admincode/020/020012860C02100R.html"
    _serve(pilot, tmp_path, url, "il-jcar-020012860C02100R.html", "14363", "14999")
    pilot.run()
    (approval,) = pilot.revisions("us-il:administrative_code:20_ill._adm._code_1286.210")
    assert (approval.effective_start, approval.history_note) == (
        None, "Amended at 46 Ill. Reg. 14999, effective July 28, 2022",
    )
    query = "20 Ill. Adm. Code 1286.210 evidentiary instrument approval"
    assert _hits(pilot, query, RetrievalScope("us-il", TODAY), approval.provision_id) == set()


@pytest.fixture
def three_states(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Pilot]:
    sources = ("wi-statutes", "mn-statutes", "wi-admin-code", "mn-rules", *IL_SOURCES)
    yield from _pilot(
        tmp_path, monkeypatch, sources, {**STATUTE_PAGES, **RULE_PAGES, **IL_STATUTE_PAGES, **IL_RULE_PAGES},
    )


THREE_STATE_QUESTIONS = [
    *json.loads((FIXTURES / "questions.json").read_text())["questions"],
    *json.loads((FIXTURES / "il-questions.json").read_text())["questions"],
]


@pytest.mark.parametrize("question", THREE_STATE_QUESTIONS, ids=lambda q: q["id"])
def test_current_and_historical_retrieval_across_three_states(three_states: Pilot, question: dict):
    three_states.run()
    if question["release"] == "amended":
        three_states.publishers.pages.update({
            **STATUTE_PAGES_AMENDED, **RULE_PAGES_AMENDED, **IL_STATUTE_PAGES_AMENDED, **IL_RULE_PAGES_AMENDED,
        })
        three_states.run()
    invalidate_corpus_cache()
    scope = RetrievalScope(
        question["jurisdiction"], date.fromisoformat(question["as_of"]), historical=question.get("historical", False),
    )
    results = three_states.search(question["question"], scope)
    assert {r["metadata"]["state_code"] for r in results} <= {question["jurisdiction"]}
    hits = [squash(r["document"]) for r in results if r["metadata"]["provision_id"] == question["provision_id"]]
    if question["expect"] is None:
        assert hits == []
        return
    assert any(squash(question["expect"]) in hit for hit in hits)
    if question.get("reject"):
        assert not any(squash(question["reject"]) in hit for hit in hits)


# ---------------------------------------------------------------------------
# Reading publisher pages
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("note", "start", "repealed"), [
    # Acts are listed by number, not date: the later of the two dates is when the text took effect.
    ("P.A. 101-652, eff. 7-1-21; 102-28, eff. 6-25-21.", date(2021, 7, 1), None),
    ("P.A. 89-234, eff. 1-1-96.", date(1996, 1, 1), None),
    ("P.A. 103-154, eff. 6-30-23; revised 7-22-24.", date(2023, 6, 30), None),
    ("Laws 1963, p. 2836.", None, None),
    ("P.A. 101-27, eff. 6-25-19; 83-693.", None, None),
    ("P.A. 83-831. Repealed by P.A. 95-310, eff. 1-1-08.", None, date(2008, 1, 1)),
    ("P.A. 102-538, eff. 8-20-21. Repealed internally, eff. 7-1-21", date(2021, 8, 20), date(2021, 7, 1)),
])
def test_source_note_dates(note: str, start: date | None, repealed: date | None):
    source = il_source_note(note)
    assert (source.start, source.repealed) == (start, repealed)


def test_source_note_in_an_unknown_form_fails_the_extraction():
    with pytest.raises(ValueError, match="unrecognized source note entry"):
        il_source_note("P.A. 104-12, eff. see Section 99.")


def _statute_sections(pilot: Pilot, fixture: str, edits: dict[str, str], related: dict[str, Path] | None = None):
    html = (FIXTURES / fixture).read_text(encoding="latin-1")
    for old, new in edits.items():
        assert old in html, old
        html = html.replace(old, new)
    entry = pilot.registry.get("il-statutes")
    page = il_section_page(html.encode("latin-1"))
    return IllinoisStatutesAdapter().sections(entry, page, "https://www.ilga.gov/x", related or {})


def test_versions_the_assembly_could_not_combine_stay_out_of_current_law(pilot: Pilot):
    sections = _statute_sections(pilot, "il-625-5-11-501.01.htm", {
        "Text of Section before amendment by P.A. 104-695": "Text of Section from P.A. 104-2",
        "Text of Section after amendment by P.A. 104-695": "Text of Section from P.A. 104-695",
    })
    assert [(s.resolved, s.effective_start, s.effective_end) for s in sections] == [(False, None, None)] * 2


def test_scheduled_repeal_ends_the_section(pilot: Pilot):
    (section,) = _statute_sections(pilot, "il-725-5-108-13.htm", {
        "(from Ch. 38, par. 108-13)</font></code>": (
            "(from Ch. 38, par. 108-13)</font></code>"
            "<br><code>(Section scheduled to be repealed on January 1, 2028)</code>"
        ),
    })
    assert (section.effective_start, section.effective_end) == (None, date(2028, 1, 1))


def test_emergency_rule_stays_out_of_current_law(pilot: Pilot):
    html = (FIXTURES / "il-jcar-020012860D03100R.html").read_bytes().decode("cp1252")
    html = html.replace("Amended at 28 Ill.", "Emergency amendment at 28 Ill.")
    part_url = f"{IL_JCAR}/EntirePart?titlepart=02001286"
    part = il_part_page((FIXTURES / "il-jcar-part-1286.html").read_bytes(), part_url)
    entry = pilot.registry.get("il-admin-code")
    section = IllinoisAdminCodeAdapter().section(entry, html.encode("cp1252"), "https://www.ilga.gov/x", part, "20")
    assert (section.resolved, section.effective_start) == (False, None)


def test_tls_context_supplies_the_intermediate_ilga_leaves_out():
    names = {dict(item[0] for item in cert["subject"]).get("commonName") for cert in tls_context().get_ca_certs()}
    assert "Sectigo Public Server Authentication CA OV R40" in names
