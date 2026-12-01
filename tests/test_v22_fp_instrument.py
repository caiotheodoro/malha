"""The review instrument of the false-positive hand audit (D082).

No verdict in this file is a judgment of any claim, and no answer is a person's. The filled
sheets, the scripted terminal answers and the resolutions below are fixtures written to a
temporary directory to exercise the program, with codes chosen by position.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import shutil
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


R = _load("fp_review")
P = _load("build_v22_fp_rehearsal")
C = _load("check_v22_fp_verdicts")
A = _load("build_v22_fp_audit")
BANNED_KEYS = {"verdict", "defensible", "arm", "model", "category", "cell", "episode",
               "stratum", "injected_classes_in_world", "texture_kinds", "prepass_arm"}


def _keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from _keys(v)


class Script:
    """A scripted terminal for the tests. It is a fixture, not a reviewer."""

    def __init__(self, answers):
        self.answers, self.out, self.prompts = list(answers), [], []

    def say(self, text=""):
        self.out.append(text)

    def page(self, text):
        self.out.append(text)

    def ask(self, prompt):
        self.prompts.append(prompt)
        if not self.answers:
            raise AssertionError(f"script exhausted at: {prompt}")
        return self.answers.pop(0)


@pytest.fixture(autouse=True)
def _fixture_guesses(tmp_path_factory, monkeypatch):
    """D099: a lock wants each rater's origin-guess sheet. These are placeholder files in a
    temporary directory; the review program hashes them and never reads them."""
    g = tmp_path_factory.mktemp("fixture_guesses")
    for who in ("fixture_first", "fixture_second"):
        (g / f"{who}.origin_guess.csv").write_text(f"placeholder for {who}\n")
    monkeypatch.setattr(R, "GUESS_DIR", g)
    return g


def _steps(which, n):
    items = R.load_items(which)
    rep = R.repeats_of(items)
    return [R.checklist(it, rep[it["row"]["fp_id"]]) for it in items[:n]]


# ---------------------------------------------------------------- readiness
def test_committed_instrument_files_are_current():
    for rel, text in R.build_outputs().items():
        assert (REPO / rel).read_text() == text, f"stale: {rel}"


def test_readiness_says_ready_and_recomputes():
    r = R.readiness()
    n = len(list(csv.DictReader((OUT / "sheets" / "sheet_primary.csv").open())))
    assert r["ready"] and r["n_items"] == n and r["n_items_with_a_gap"] == 0
    assert sum(t["n_items"] for t in r["tiers"].values()) == n
    man = json.loads((OUT / "evidence" / "EVIDENCE_MANIFEST.json").read_text())
    assert r["items_by_action"]["search_file_by_hand"] <= man["citations"]["by_status"]["not_found"]
    assert r["items_by_action"]["judge_on_class_and_citations_alone"] == \
        man["n_items_without_claim_text"]
    assert r["repeated_claims"]["n_groups"] == man["repeated_claims"]["n_groups"]
    assert r["reliability_subsample"]["n_with_complete_evidence"] == \
        r["reliability_subsample"]["n_items"]


def test_instrument_outputs_are_blind_and_hold_no_verdict():
    for rel, text in R.build_outputs().items():
        if rel.endswith(".md"):
            continue
        objs = [json.loads(x) for x in text.splitlines()] if rel.endswith("l") else [json.loads(text)]
        assert not (set(_keys(objs)) & BANNED_KEYS), rel
    key = {r["fp_id"]: r for r in csv.DictReader((OUT / "sheets" / "key.csv").open())}
    arms = {r["arm"] for r in key.values()} | {r["category"] for r in key.values()}
    blob = "".join(t for rel, t in R.build_outputs().items() if "READINESS" not in rel)
    assert not any(a in blob for a in arms)


def test_instrument_never_opens_key_population_or_verdicts(monkeypatch):
    opened = []
    for name in ("read_text", "read_bytes", "open"):
        orig = getattr(Path, name)

        def spy(self, *a, _orig=orig, **k):
            opened.append(str(self))
            return _orig(self, *a, **k)

        monkeypatch.setattr(Path, name, spy)
    R.build_outputs()
    R.auto_walk("sample", None)
    assert opened
    bad = [p for p in opened if p.endswith(("key.csv", "fp_population.jsonl", "defects.json",
                                            "world.json")) or "/truth/" in p or "/verdicts/" in p]
    assert not bad


def test_readiness_reports_gaps(tmp_path, monkeypatch):
    ev = tmp_path / "evidence"
    shutil.copytree(OUT / "evidence", ev)
    sheet = tmp_path / "sheet.csv"
    rows = list(csv.DictReader((OUT / "sheets" / "sheet_primary.csv").open()))
    rows[0]["detail"] += " altered"
    with sheet.open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    victim = min((ev / "sheets").glob("002_*.md"))
    victim.unlink()
    lines = (ev / "evidence.jsonl").read_text().splitlines()
    (ev / "evidence.jsonl").write_text("\n".join(lines[:2] + lines[3:]) + "\n")
    monkeypatch.setitem(R.SETS, "sample", {"sheet": sheet, "evidence": ev})
    per = [R.item_readiness(it) for it in R.load_items("sample")]
    assert any("not the claim" in g for g in per[0]["gaps"])
    assert "evidence sheet file missing" in per[1]["gaps"]
    assert per[2]["gaps"] == ["no evidence record"]
    assert not any(p["gaps"] for p in per[3:])


def test_live_check_compares_image_hashes(tmp_path):
    lv = R.live_check(tmp_path)
    assert not lv["ok"] and lv["n_identical"] == 0 and lv["worlds_missing"]
    it = next(x for x in R.load_items("sample") if R.images_of(x["ev"]))
    wd = R.world_path(tmp_path, it["ev"])
    for im in R.images_of(it["ev"]):
        (wd / im["file"]).parent.mkdir(parents=True, exist_ok=True)
        (wd / im["file"]).write_bytes(b"not the image")
    lv = R.live_check(tmp_path)
    assert any(x.startswith(it["ev"]["fp_id"]) for x in lv["images_differing"])


# ---------------------------------------------------------------- live receipt (D092)
def test_committed_live_receipt_is_complete_and_about_this_evidence():
    assert R.live_receipt_problems() == []
    rec = json.loads((REPO / R.LIVE_RECEIPT).read_text())
    assert rec["ok"] and sorted(rec["sets"]) == sorted(R.SETS)
    r = R.readiness()
    s = rec["sets"]["sample"]
    assert s["n_items"] == r["n_items"] and s["n_worlds"] == r["worlds"]["n"]
    assert s["n_image_references"] == sum(r["n_images_to_open"].values())
    assert s["n_image_references_identical"] == s["n_image_references"]
    assert rec["observed_on"]["tesseract_version"].startswith("5.")
    assert not (set(_keys(rec)) & BANNED_KEYS)
    key = {r["fp_id"]: r for r in csv.DictReader((OUT / "sheets" / "key.csv").open())}
    text = (REPO / R.LIVE_RECEIPT).read_text() + (REPO / R.LIVE_RECEIPT_MD).read_text()
    assert not any(r["arm"] in text or r["category"] in text for r in key.values())
    assert not any(c in text for c in C.CODES)
    assert "/home/" not in text and "results/generated" not in text


def test_live_receipt_goes_stale_with_the_evidence(tmp_path, monkeypatch):
    ev = tmp_path / "evidence"
    shutil.copytree(OUT / "evidence", ev)
    lines = (ev / "evidence.jsonl").read_text().splitlines()
    n = next(i for i, x in enumerate(lines) if R.images_of(json.loads(x)))
    e = json.loads(lines[n])
    for c in e["citations"]:
        if c.get("image_sha256"):
            c["image_sha256"] = "0" * 64
    for lk in e["linked"]:
        for sc in lk["scans"]:
            sc["image_sha256"] = "0" * 64
    lines[n] = json.dumps(e, sort_keys=True, ensure_ascii=False)
    (ev / "evidence.jsonl").write_text("\n".join(lines) + "\n")
    monkeypatch.setitem(R.SETS, "sample", {"sheet": R.SETS["sample"]["sheet"], "evidence": ev})
    probs = R.live_receipt_problems()
    assert any("sample.image_list_sha256" in x and "stale" in x for x in probs)
    assert any("sample.evidence_jsonl_sha256" in x for x in probs)


def test_live_receipt_must_exist_and_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "LIVE_RECEIPT", "results/generated/absent/LIVE_IMAGE_CHECK.json")
    assert any("missing" in x for x in R.live_receipt_problems())
    rec = json.loads((OUT / "instrument" / "LIVE_IMAGE_CHECK.json").read_text())
    rec["ok"] = False
    rec["sets"]["rehearsal"]["n_image_references_identical"] -= 1
    rel = tmp_path.relative_to(tmp_path.anchor)
    monkeypatch.setattr(R, "REPO", Path(tmp_path.anchor))
    monkeypatch.setattr(R, "LIVE_RECEIPT", str(rel / "r.json"))
    monkeypatch.setattr(R, "LIVE_RECEIPT_MD", str(rel / "r.md"))
    (tmp_path / "r.json").write_text(json.dumps(rec))
    probs = R.live_receipt_problems()
    assert any("did not pass" in x for x in probs)
    assert any("rehearsal is not complete" in x for x in probs)
    assert any("not the rendering" in x for x in probs)


def test_receipt_is_not_written_without_a_pool():
    with pytest.raises(SystemExit, match="--receipt needs --pool"):
        R.main(["readiness", "--check", "--receipt"])


def test_packet_check_finds_what_is_wrong(tmp_path):
    items = [it for it in R.load_items("sample") if it["ev"]]
    with_img = next(it for it in items[1:] if R.images_of(it["ev"]))
    for it in items[1:]:
        (tmp_path / (it["sheet_file"].name[:-3] + ".html")).write_text("<pre>page</pre>")
    ev = with_img["ev"]
    d = tmp_path / "scans" / f"{ev['pool']}_{ev['noise']}_seed{ev['seed']}"
    d.mkdir(parents=True)
    (d / Path(R.images_of(ev)[0]["file"]).name).write_bytes(b"not the image")
    (d / "stray.png").write_bytes(b"x")
    (tmp_path / "key.csv").write_text("fp_id,arm\n")
    page = tmp_path / (items[2]["sheet_file"].name[:-3] + ".html")
    page.write_text("<pre>" + R._arm_tokens()[0] + "</pre>")
    pk = R.packet_check(tmp_path)
    assert not pk["ok"] and not pk["index_present"]
    assert pk["items_without_a_page"] == [items[0]["ev"]["fp_id"]]
    assert any(x.startswith(ev["fp_id"]) for x in pk["images_differing"])
    assert pk["images_missing"] and "key.csv" in pk["forbidden_files"]
    assert any(x.endswith("stray.png") for x in pk["images_not_named_by_the_evidence"])
    assert pk["pages_naming_an_arm_or_model"] == [items[2]["ev"]["fp_id"]]


# ---------------------------------------------------------------- checklist
def test_checklist_covers_every_citation():
    items = R.load_items("sample")
    rep = R.repeats_of(items)
    for it in items:
        steps = R.checklist(it, rep[it["row"]["fp_id"]])
        ids = [s["id"] for s in steps]
        assert ids[0] == "claim" and ids[-1] == "decide" and len(set(ids)) == len(ids)
        for n, c in enumerate(it["ev"]["citations"], 1):
            kind = ("lookup" if c["status"] != "resolved" else
                    "image" if c["family"] == "scan" else "record")
            assert f"{kind}:{n}" in ids
        assert not any(code in s["text"] for s in steps for code in C.CODES)


def test_decision_order_is_the_codebook_and_the_guide():
    assert sorted(c for _l, c, _t in R.DECISION_ORDER) == sorted(A.VERDICTS_CODEBOOK)
    guide = (REPO / "docs" / "FP_AUDIT_REVIEWER.md").read_text()
    table = guide[guide.index("| step | question | if yes |"):]
    assert [c for _l, c, _t in R.DECISION_ORDER] == \
        [x.split("`")[1] for x in table.splitlines()[2:7]]


# ---------------------------------------------------------------- practice set
def test_practice_set_is_consistent_disjoint_and_blind():
    assert P.check_offline() == []
    rows = list(csv.DictReader((OUT / "rehearsal" / "sheet_rehearsal.csv").open()))
    assert rows and list(rows[0]) == P.COLUMNS and "verdict" not in rows[0]
    sample = list(csv.DictReader((OUT / "sheets" / "sheet_primary.csv").open()))
    assert not {r["fp_id"] for r in rows} & {r["fp_id"] for r in sample}
    assert not {(r["pool"], r["seed"]) for r in rows} & {(r["pool"], r["seed"]) for r in sample}
    evs = [json.loads(x) for x in (OUT / "rehearsal" / "evidence.jsonl").read_text().splitlines()]
    assert not set(_keys(evs)) & BANNED_KEYS
    pop = {x["fp_id"]: x for x in map(json.loads, (OUT / "fp_population.jsonl").read_text()
                                      .splitlines())}
    secrets = {pop[r["fp_id"]]["arm"] for r in rows} | {pop[r["fp_id"]]["category"] for r in rows}
    for p in (OUT / "rehearsal").rglob("*"):
        if p.is_file():
            text = p.read_text()
            assert not any(s in text for s in secrets), p.name
            if p.suffix == ".md":
                assert "PRACTICE ITEM" in text and "Enter the verdict" not in text
    assert all(not x["sampled"] for x in (pop[r["fp_id"]] for r in rows))


def test_practice_set_leaves_the_d064_artifacts_alone():
    assert A.main(["--check"]) == 0


# ---------------------------------------------------------------- rehearsal
def test_rehearsal_stores_no_verdict_and_refuses_one(tmp_path):
    steps = _steps("rehearsal", 2)
    answers = []
    for st in steps:
        answers += ["y"] * len(st)
        answers += [f"I think this is a {C.CODES[0]}", "the sheet printed everything", ""]
    answers += ["q"]
    io_ = Script(answers)
    log = tmp_path / "log.json"
    rec = R.rehearse(io_, None, log)
    assert rec["n_items_walked"] == 2 and rec["holds_verdicts"] is False
    text = log.read_text()
    assert not any(c in text for c in C.CODES) and "verdict" not in set(_keys(json.loads(text)))
    assert any("stores no verdict" in o for o in io_.out)
    assert not any("your verdict" in p for p in io_.prompts)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["log.json"]


def test_a_person_cannot_rehearse_on_the_sample():
    with pytest.raises(SystemExit, match="practice items only"):
        R.rehearse(Script([]), None, None, which="sample")


@pytest.mark.parametrize("which", ["sample", "rehearsal"])
def test_program_walk_reaches_every_item(which):
    w = R.auto_walk(which, None)
    assert w["ok"] and w["n_items"] == len(R.load_items(which))
    assert w["steps_by_kind"]["claim"] == w["steps_by_kind"]["decide"] == w["n_items"]


# ---------------------------------------------------------------- review
def _scripted_review(tmp_path, who, sheet, n, shift=0):
    """Fixture: `n` rows filled through the review loop, codes by position."""
    order = C.issued_sheets()[sheet]["order"]
    by_id = {it["row"]["fp_id"]: it for it in R.load_items("sample")}
    rep = R.repeats_of(list(by_id.values()))
    answers = []
    for i, fp in enumerate(order[:n]):
        answers += ["y"] * len(R.checklist(by_id[fp], rep[fp]))
        answers += [C.CODES[(i + shift * (i % 2)) % len(C.CODES)], "y", "", "fixture note"]
    if n < len(order):
        answers += ["q"]
    io_ = Script(answers)
    out = R.review(io_, who, sheet, tmp_path, None, today=lambda: "2026-01-02",
                   now=lambda: "2026-01-02T00:00:00+00:00")
    assert not io_.answers
    return out, io_


def _attest(tmp_path, who):
    R.attest(Script(["y", "n", "none", "n"]), who, tmp_path, today=lambda: "2026-01-02")


def test_review_loop_writes_a_sheet_the_checker_accepts(tmp_path):
    out, _io = _scripted_review(tmp_path, "fixture_person", "primary", 5)
    assert out["n_recorded"] == 5
    assert any("attest" in e for e in out["check"]["errors"])       # unanswered until asked
    _attest(tmp_path, "fixture_person")
    rep = C.check_dir(tmp_path)
    (f,) = rep["files"]
    assert f["errors"] == [] and f["n_judged"] == 5
    assert not [w for w in f["warnings"] if w[0] in ("W01", "W02", "W07", "W08")]
    _cols, rows = C.read_csv(tmp_path / "fixture_person.csv")
    issued = C.issued_sheets()["primary"]["rows"]
    assert all(r[c] == issued[r["fp_id"]][c] for r in rows for c in C.ISSUED)
    log = [json.loads(x) for x in (tmp_path / "fixture_person.session.jsonl").read_text()
           .splitlines()]
    assert [e["fp_id"] for e in log] == [r["fp_id"] for r in rows[:5]]
    assert not any(c in json.dumps(log) for c in C.CODES)           # the log holds no code


def test_review_has_no_default_verdict_and_resumes(tmp_path):
    it = R.load_items("sample")[0]
    n = len(R.checklist(it, R.repeats_of(R.load_items("sample"))[it["row"]["fp_id"]]))
    io_ = Script(["y"] * n + ["", "maybe", "b", "n", "q"])           # nothing confirmed
    out = R.review(io_, "fixture_person", "primary", tmp_path, None)
    assert out["n_recorded"] == 0 and out["check"]["n_judged"] == 0
    assert (tmp_path / "fixture_person.csv").read_bytes() == C.SHEETS["primary"].read_bytes()
    out, _ = _scripted_review(tmp_path, "fixture_person", "primary", 2)
    assert out["check"]["n_judged"] == 2
    io_ = Script(["q"])
    R.review(io_, "fixture_person", "primary", tmp_path, None)
    assert "2 of 218 judged" in io_.out[0] or "2 of " in io_.out[0]
    assert "audit order 3" in io_.out[1]


def test_review_and_attest_need_a_terminal(tmp_path, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    for argv in (["review", "--auditor", "fixture_person", "--verdicts", str(tmp_path)],
                 ["attest", "--auditor", "fixture_person", "--verdicts", str(tmp_path)],
                 ["rehearse"]):
        with pytest.raises(SystemExit, match="terminal"):
            R.main(argv)
    assert list(tmp_path.iterdir()) == []


def test_review_refuses_a_model_name(tmp_path):
    with pytest.raises(SystemExit):
        R.review(Script([]), "gpt-5", "primary", tmp_path, None)


def test_status_prints_counts_and_no_code(tmp_path):
    _scripted_review(tmp_path, "fixture_person", "primary", 3)
    s = R.status(tmp_path)
    assert s["sheets"][0]["n_judged"] == 3 and s["sheets"][0]["attested"] is False
    assert not any(c in json.dumps(s) for c in C.CODES)


# ---------------------------------------------------------------- reconciliation
@pytest.fixture()
def pair(tmp_path):
    """Two fixture sheets that cover the reliability subsample, codes by position."""
    v = tmp_path / "verdicts"
    v.mkdir()
    n_rel = len(C.issued_sheets()["reliability"]["order"])
    last = max(C.issued_sheets()["primary"]["order"].index(i)
               for i in C.issued_sheets()["reliability"]["order"]) + 1
    _scripted_review(v, "fixture_first", "primary", last)
    _scripted_review(v, "fixture_second", "reliability", n_rel, shift=1)
    for who in ("fixture_first", "fixture_second"):
        _attest(v, who)
    return v, tmp_path / "recon"


def _fill(ws, edit):
    rows = list(csv.DictReader(ws.open()))
    for i, r in enumerate(rows):
        edit(i, r)
    with ws.open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def test_reconciliation_needs_a_lock_and_never_edits_the_sheets(pair):
    v, out = pair
    with pytest.raises(SystemExit, match="no lock"):
        R.recon_open(v, "fixture_first", "fixture_second", out)
    before = {p.name: p.read_bytes() for p in v.iterdir()}
    kappa = A.cohen_kappa(*A.read_verdicts(
        v, {i: {} for i in C.issued_sheets()["primary"]["order"]}).values())
    lock = R.recon_lock(v, "fixture_first", "fixture_second", out, today=lambda: "2026-01-03")
    lk = json.loads(lock.read_text())
    assert lk["n_reliability_items_not_judged_by_both"] == 0 and lk["disagree_ids"]
    with pytest.raises(SystemExit, match="not rewritten"):
        R.recon_lock(v, "fixture_first", "fixture_second", out)
    ws = R.recon_open(v, "fixture_first", "fixture_second", out)
    rep = R.recon_check(v, "fixture_first", "fixture_second", out)
    assert rep["errors"] == [] and rep["n_resolved"] == 0
    assert {c for c, _w in rep["warnings"]} == {"R03"}

    def resolve(i, r):
        if i % 3 == 2:
            return                                                    # left open
        r.update(resolved_verdict=r["verdict_a"] if i % 3 == 0 else C.CODES[0],
                 resolved_by="fixture_first+fixture_second", resolved_on="2026-01-04",
                 resolution_notes="fixture resolution")

    _fill(ws, resolve)
    rep = R.recon_check(v, "fixture_first", "fixture_second", out)
    assert rep["errors"] == []
    assert rep["n_resolved"] + rep["n_unresolved"] == rep["n_disagree"] == len(lk["disagree_ids"])
    assert sum(rep["resolved_toward"].values()) == rep["n_resolved"]
    assert {p.name: p.read_bytes() for p in v.iterdir()} == before
    assert A.cohen_kappa(*A.read_verdicts(
        v, {i: {} for i in C.issued_sheets()["primary"]["order"]}).values()) == kappa
    assert R.main(["reconcile", "check", "--a", "fixture_first", "--b", "fixture_second",
                   "--verdicts", str(v), "--dir", str(out)]) == 0
    assert (out / "fixture_first__fixture_second.reconciliation.json").is_file()


@pytest.mark.parametrize("edit,needle", [
    (lambda i, r: r.update(resolved_verdict="plausible", resolved_by="x+y",
                           resolved_on="2026-01-04", resolution_notes="n"), "codebook"),
    (lambda i, r: r.update(resolved_verdict=r["verdict_a"], resolved_by="fixture_first",
                           resolved_on="2026-01-04", resolution_notes="n"), "one rater alone"),
    (lambda i, r: r.update(resolved_verdict=r["verdict_a"], resolved_by="gpt-5",
                           resolved_on="2026-01-04", resolution_notes="n"), "model"),
    (lambda i, r: r.update(resolved_verdict=r["verdict_a"],
                           resolved_by="fixture_first fixture_second",
                           resolved_on="2026-01-01", resolution_notes="n"), "before the lock"),
    (lambda i, r: r.update(resolved_verdict=r["verdict_a"],
                           resolved_by="fixture_first fixture_second",
                           resolved_on="2026-01-04"), "resolution_notes"),
    (lambda i, r: r.update(verdict_b=r["verdict_a"]), "altered"),
    (lambda i, r: r.update(resolution_notes="talked"), "without a resolved_verdict"),
])
def test_reconciliation_errors(pair, edit, needle):
    v, out = pair
    R.recon_lock(v, "fixture_first", "fixture_second", out, today=lambda: "2026-01-03")
    ws = R.recon_open(v, "fixture_first", "fixture_second", out)
    _fill(ws, edit)
    rep = R.recon_check(v, "fixture_first", "fixture_second", out)
    assert any(needle in e for e in rep["errors"]), rep["errors"][:2]


def test_third_person_may_adjudicate_and_one_sided_resolution_is_flagged(pair):
    v, out = pair
    R.recon_lock(v, "fixture_first", "fixture_second", out, today=lambda: "2026-01-03")
    ws = R.recon_open(v, "fixture_first", "fixture_second", out)
    _fill(ws, lambda i, r: r.update(resolved_verdict=r["verdict_a"], resolved_by="fixture_third",
                                    resolved_on="2026-01-04", resolution_notes="fixture"))
    rep = R.recon_check(v, "fixture_first", "fixture_second", out)
    assert rep["errors"] == [] and ("R02", "a") in rep["warnings"]
    assert rep["resolved_toward"]["b"] == 0


def test_editing_an_independent_sheet_after_the_lock_fails(pair):
    v, out = pair
    R.recon_lock(v, "fixture_first", "fixture_second", out, today=lambda: "2026-01-03")
    R.recon_open(v, "fixture_first", "fixture_second", out)
    p = v / "fixture_second.csv"
    p.write_text(p.read_text().replace("fixture note", "changed my mind", 1))
    rep = R.recon_check(v, "fixture_first", "fixture_second", out)
    assert any("changed after the lock" in e for e in rep["errors"])
    assert R.main(["reconcile", "check", "--a", "fixture_first", "--b", "fixture_second",
                   "--verdicts", str(v), "--dir", str(out)]) == 1


def test_lock_refuses_errors_and_partial_coverage(tmp_path):
    v = tmp_path / "v"
    v.mkdir()
    _scripted_review(v, "fixture_first", "primary", 4)
    _scripted_review(v, "fixture_second", "reliability", 2, shift=1)
    with pytest.raises(SystemExit, match="checker errors"):                  # no attestation yet
        R.recon_lock(v, "fixture_first", "fixture_second", tmp_path / "r")
    for who in ("fixture_first", "fixture_second"):
        _attest(v, who)
    with pytest.raises(SystemExit, match="not judged by"):
        R.recon_lock(v, "fixture_first", "fixture_second", tmp_path / "r")
    lock = R.recon_lock(v, "fixture_first", "fixture_second", tmp_path / "r", allow_partial=True)
    assert json.loads(lock.read_text())["n_reliability_items_not_judged_by_both"] > 0


# ---------------------------------------------------------------- the repository holds no verdict
def test_repository_holds_no_verdict_no_lock_and_no_rehearsal_log():
    assert sorted(p.name for p in (OUT / "verdicts").iterdir()) == ["README.md"]
    assert sorted(p.name for p in (OUT / "reconciliation").iterdir()) == ["README.md"]
    assert R.status(OUT / "verdicts") == {"hand_audit": "not_done", "sheets": [], "locks": []}
    assert json.loads((OUT / "fp_audit.json").read_text())["hand_audit"]["status"] == "not_done"
    tracked = (OUT / "rehearsal").rglob("*")
    assert not any("log" in p.name.casefold() for p in tracked)
