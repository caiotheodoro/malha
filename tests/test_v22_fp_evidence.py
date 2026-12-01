"""The evidence sheets and the verdict-sheet checker of the false-positive hand audit (D071).

No verdict in this file is a judgment of any claim: the filled sheets below are fixtures
written to a temporary directory to exercise the checker, with codes chosen by position.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "results" / "v22" / "fp_audit"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


E = _load("build_v22_fp_evidence")
C = _load("check_v22_fp_verdicts")
A = _load("build_v22_fp_audit")


@pytest.fixture(scope="module")
def evidence() -> list[dict]:
    return [json.loads(x) for x in (OUT / "evidence" / "evidence.jsonl").read_text().splitlines()]


# ---------------------------------------------------------------- evidence
def test_committed_evidence_is_consistent_with_sheet_and_manifests():
    assert E.check_offline() == []


def test_evidence_is_blind_and_holds_no_verdict(evidence):
    key = {r["fp_id"]: r for r in csv.DictReader((OUT / "sheets" / "key.csv").open())}
    secret_cols = [c for c in next(iter(key.values())) if c not in ("fp_id", "audit_order")]
    banned = {"verdict", "defensible", "arm", "model", "category", "episode_id", *secret_cols}

    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from keys(v)
        elif isinstance(o, list):
            for v in o:
                yield from keys(v)

    for e in evidence:
        assert not (set(keys(e)) & banned), e["fp_id"]
    codes = set(A.VERDICTS_CODEBOOK)
    for p in (OUT / "evidence" / "sheets").glob("*.md"):
        text = p.read_text()
        assert not any(c in text for c in codes), p.name


def test_world_reader_refuses_truth_files(tmp_path):
    for rel in ("efd_contrib.txt", "ecd.txt", "postings.jsonl", "defects.json"):
        (tmp_path / rel).write_text("")
    w = E.World(tmp_path)
    for rel in ("defects.json", "truth/defects.json", "world.json", "docs/../defects.json"):
        with pytest.raises(E.ForbiddenRead):
            w._read(rel)


def test_refuses_to_generate_into_the_committed_pool():
    with pytest.raises(SystemExit):
        E.ensure_worlds(REPO / "results" / "v22" / "pool" / "x", [("v22", "clean", 601)], 1)


def test_token_extraction():
    assert E.amounts("R$ 1.891,76 e 1452.93; conta 4.02.08") == {"1891.76", "1452.93"}
    assert "2025-06-15" in E.dates("em 15/06/2025")
    assert "2025-06-15" in E.dates("2025-06-15")
    kinds = {k for k, _n, _s in E.claim_tokens(
        'NF-000012 CNPJ 99905666000156 "Hospedagem viagem" conta 4.02.08 CFOP 1556')}
    assert {"cnpj", "quoted_text", "account"} <= kinds


def test_manifest_counts_recompute_from_evidence(evidence):
    man = json.loads((OUT / "evidence" / "EVIDENCE_MANIFEST.json").read_text())
    assert man["n_items"] == len(evidence) == len(E.read_sheet())
    cits = [c for e in evidence for c in e["citations"]]
    assert man["citations"]["n"] == len(cits)
    assert man["citations"]["by_status"]["resolved"] == sum(
        c["status"] == "resolved" for c in cits)
    assert man["items_with_every_citation_resolved"] == sum(
        e["checks"]["n_citations_resolved"] == e["checks"]["n_citations"] for e in evidence)
    assert man["status"] == "post_hoc"
    assert len(man["world_hashes"]) == man["n_worlds"] == len(E.worlds_needed(E.read_sheet()))


def test_one_item_rebuilds_from_a_regenerated_world(tmp_path, evidence):
    """End to end on one clean world: regenerate, match the committed hash, and get the
    committed evidence record back."""
    rows = E.read_sheet()
    row = next(r for r in rows if r["noise"] == "clean")
    worlds = E.ensure_worlds(tmp_path, [(row["pool"], "clean", row["seed"])], workers=1)
    k = f"{row['pool']}/clean/seed{row['seed']}"
    w = E.World(E.world_dir(tmp_path, row["pool"], "clean", row["seed"]))
    opened: list[str] = []
    watching = [True]
    sys.addaudithook(lambda ev, args: opened.append(str(args[0]))
                     if ev == "open" and watching[0] else None)
    got = E.evidence_for(w, row, worlds["world_hashes"][k])
    watching[0] = False
    in_world = [Path(p).resolve().relative_to(w.root.resolve()).as_posix() for p in opened
                if w.root.resolve() in Path(p).resolve().parents]
    assert in_world, "the audit hook saw no read"
    assert all(E.WORLD_READABLE.match(p) for p in in_world), in_world
    assert not [p for p in opened if p.endswith(("key.csv", "fp_population.jsonl"))]
    want = next(e for e in evidence if e["fp_id"] == row["fp_id"])
    assert json.loads(json.dumps(got)) == want


# ---------------------------------------------------------------- checker
def test_committed_verdict_directory_is_empty_and_passes():
    rep = C.check_dir()
    assert rep["n_files"] == 0 and rep["n_errors"] == 0
    assert not list((OUT / "verdicts").glob("*.csv"))
    assert not list((OUT / "verdicts").glob("*.attest.json"))


def test_checker_reads_columns_and_codes_from_the_audit_script():
    assert C.SHEET_COLUMNS == A.SHEET_COLUMNS
    assert C.CODES == list(A.VERDICTS_CODEBOOK)


@pytest.mark.parametrize("name", ["gpt-5", "claude", "devin", "auto", "llm_judge", "ai"])
def test_model_names_are_refused(name, tmp_path):
    assert C.looks_like_a_model(name)
    with pytest.raises(SystemExit):
        C.write_template(name, "primary", tmp_path)


def _fixture(tmp_path, who="fixture_person", sheet="primary", n=6, attest=True, edit=None):
    """A filled sheet for the checker to read. Codes are assigned by position; they are
    not judgments."""
    assert not C.looks_like_a_model(who)
    csv_path, att = C.write_template(who, sheet, tmp_path)
    cols, rows = C.read_csv(csv_path)
    for i, r in enumerate(rows[:n]):
        r.update(verdict=C.CODES[i % len(C.CODES)], auditor=who, date="2026-01-02",
                 evidence_checked=f"opened image and records of {r['citations']}",
                 notes="fixture note")
    if edit:
        edit(rows)
    with csv_path.open("w", newline="") as f:
        w = csv.DictWriter(f, cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    a = json.loads(att.read_text())
    assert a["judged_by_a_person"] is None, "the template must not pre-answer"
    if attest:
        a.update(judged_by_a_person=True, opened_key_or_truth_before_finishing=False,
                 model_assistance="none", read_a_claim_outside_the_blind_view=False,
                 signed_on="2026-01-02")
        att.write_text(json.dumps(a))
    else:
        att.unlink()
    return csv_path


def _one(tmp_path):
    rep = C.check_dir(tmp_path)
    return rep, rep["files"][0]


def test_wellformed_partial_sheet_has_no_errors(tmp_path):
    _fixture(tmp_path)
    rep, f = _one(tmp_path)
    assert f["errors"] == [] and f["n_judged"] == 6 and f["sheet"] == "primary"
    assert rep["evidence_available"]


def test_template_is_the_issued_sheet_with_blank_verdicts(tmp_path):
    p, att = C.write_template("fixture_person", "reliability", tmp_path)
    assert p.read_bytes() == (OUT / "sheets" / "sheet_reliability.csv").read_bytes()
    assert all(not r["verdict"] for r in C.read_csv(p)[1])
    assert json.loads(att.read_text())["sheet_sha256"] == hashlib.sha256(p.read_bytes()).hexdigest()
    with pytest.raises(SystemExit):
        C.write_template("fixture_person", "reliability", tmp_path)
    assert C.check_dir(tmp_path)["n_errors"] == 0  # blank sheet: nothing judged, nothing owed


@pytest.mark.parametrize(("edit", "needle"), [
    (lambda rows: rows[0].update(detail="x"), "issued column(s) altered"),
    (lambda rows: rows[0].update(verdict="plausible"), "not in the codebook"),
    (lambda rows: rows[1].update(date="02/01/2026"), "YYYY-MM-DD"),
    (lambda rows: rows[1].update(evidence_checked=""), "needs evidence_checked"),
    (lambda rows: rows[1].update(auditor="someone_else"), "is not the file name"),
    (lambda rows: rows.pop(), "not exactly the rows"),
    (lambda rows: rows.reverse(), "not in the issued order"),
])
def test_errors(tmp_path, edit, needle):
    _fixture(tmp_path, edit=edit)
    _rep, f = _one(tmp_path)
    assert any(needle in e for e in f["errors"]), f["errors"]


def test_attestation_is_required_and_must_say_a_person_judged(tmp_path):
    p = _fixture(tmp_path, attest=False)
    _rep, f = _one(tmp_path)
    assert any("attestation" in e for e in f["errors"])
    att = p.with_name("fixture_person.attest.json")
    good = {"auditor": "fixture_person", "sheet": "primary",
            "sheet_sha256": hashlib.sha256(
                (OUT / "sheets" / "sheet_primary.csv").read_bytes()).hexdigest(),
            "judged_by_a_person": False, "opened_key_or_truth_before_finishing": True,
            "model_assistance": "a model proposed the codes",
            "read_a_claim_outside_the_blind_view": False, "signed_on": "2026-01-02"}
    att.write_text(json.dumps(good))
    _rep, f = _one(tmp_path)
    assert any("judged_by_a_person must be true" in e for e in f["errors"])
    assert sum(c == "W09" for c, _ in f["warnings"]) == 2
    att.write_text(json.dumps({**good, "judged_by_a_person": True, "sheet_sha256": "0" * 64}))
    _rep, f = _one(tmp_path)
    assert any("sheet_sha256" in e for e in f["errors"])


def test_warnings_fire_and_do_not_change_verdicts(tmp_path, evidence):
    by_id = {e["fp_id"]: e for e in evidence}

    def edit(rows):
        for r in rows[:6]:
            r.update(evidence_checked="looked", notes="")
        rows[7].update(notes="stray text")

    p = _fixture(tmp_path, edit=edit)
    before = p.read_bytes()
    _rep, f = _one(tmp_path)
    codes = {c for c, _ in f["warnings"]}
    assert {"W01", "W05", "W08"} <= codes
    rows = C.read_csv(p)[1][:6]
    if any("docs/scans/" in r["citations"] for r in rows):
        assert "W02" in codes
    assert f["errors"] == []
    assert p.read_bytes() == before
    assert all(r["fp_id"] in by_id for r in rows)
    assert C.main(["--verdicts", str(tmp_path)]) == 0
    assert C.main(["--verdicts", str(tmp_path), "--strict"]) == 1


def test_repeated_claim_with_two_codes_is_flagged(tmp_path, evidence):
    sig: dict[str, list[str]] = {}
    for e in evidence:
        sig.setdefault(e["claim_signature"], []).append(e["fp_id"])
    pair = next(v for v in sig.values() if len(v) > 1)[:2]

    def edit(rows):
        for r in rows:
            if r["fp_id"] in pair:
                r.update(verdict=C.CODES[pair.index(r["fp_id"])], auditor="fixture_person",
                         date="2026-01-02", evidence_checked="x", notes="n")

    _fixture(tmp_path, n=0, edit=edit)
    _rep, f = _one(tmp_path)
    assert any(c == "W06" and all(i in where for i in pair) for c, where in f["warnings"])


def test_disagreement_sheet_leaves_resolution_blank(tmp_path):
    _fixture(tmp_path, who="fixture_person")

    def shift(rows):
        for i, r in enumerate(rows[:6]):
            r["verdict"] = C.CODES[(i + (i % 2)) % len(C.CODES)]

    _fixture(tmp_path, who="fixture_second", edit=shift)
    rep = C.check_dir(tmp_path)
    (pair,) = rep["pairs"]
    assert pair["n_shared"] == 6 and pair["n_disagree"] == 3
    out = list(csv.DictReader(C.disagreements_csv(rep, tmp_path).splitlines()))
    assert len(out) == 3
    assert all(r["resolved_verdict"] == r["resolved_by"] == r["resolved_on"] == "" for r in out)


def test_audit_script_still_reports_not_done():
    rep = json.loads((OUT / "fp_audit.json").read_text())
    assert "Not done" in (OUT / "REPORT.md").read_text()
    assert json.dumps(rep).count("fixture_person") == 0
