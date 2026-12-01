"""The blind view of the false-positive hand audit (D099).

No verdict in this file is a judgment of any claim and no answer is a person's. Filled
sheets, guesses and terminal answers are fixtures in temporary directories, by position.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import subprocess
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


V = _load("fp_blind_view")
W = _load("fp_blind_view_audit")
B = _load("fp_blinding_audit")
R = _load("fp_review")
C = _load("check_v22_fp_verdicts")
E = _load("build_v22_fp_evidence")


class Script:
    """A scripted terminal. It is a fixture, not a reviewer."""

    def __init__(self, answers):
        self.answers, self.out = list(answers), []

    def say(self, text=""):
        self.out.append(text)

    def page(self, text):
        self.out.append(text)

    def ask(self, prompt):
        if not self.answers:
            raise AssertionError(f"script exhausted at: {prompt}")
        return self.answers.pop(0)


# ---------------------------------------------------------------- the function
@pytest.mark.parametrize("issued, shown", [
    ("adjudicated warn_0007: num_lcto 9 ausente", "num_lcto 9 ausente"),
    ("PREPASS-OCR-RULES: ocr_rules: scan total 1 != filed 2", "scan total 1 != filed 2"),
    ("PREPASS-BOOK4: book4: x", "x"),
    ("MALHA-SEQ-GAP: gap at 3", "gap at 3"),
    ("INV-LCTO-BAL: adjudicated warn_0001: y", "y"),
    ("TRAVEL-000067: recibo emitido por empresa", "TRAVEL-000067: recibo emitido por empresa"),
    ("NFE-000194 (dt_doc 12/12/2025)", "NFE-000194 (dt_doc 12/12/2025)"),
    ("", ""),
    ("  texto com espaço inicial", "  texto com espaço inicial"),
])
def test_only_a_wrapper_at_the_front_is_removed(issued, shown):
    assert V.blind_detail(issued) == shown
    assert V.blind_detail(shown) == shown                      # idempotent
    assert not V.scan(shown)


def test_scan_finds_wrapper_words_anywhere_and_not_world_or_document_ids():
    for t in ("see warn_0003", "o Pre-Pass disse", "pré-passo", "x MALHA-DOC-VAL y",
              "ocr_rules", "regra malha_rules_book4"):
        assert V.scan(t), t
    for t in ("malha-2025-00638", "TRAVEL-000102", "NFE-000193-CANH.png", "L1 e L2", ""):
        assert not V.scan(t), t


def test_view_changes_the_claim_text_only_and_only_by_removing_a_prefix():
    for name, src in V.SOURCES.items():
        issued = V.read_issued(src)
        shown = V.read_issued(OUT / "blind_view" / name)
        assert [list(r) for r in shown] == [V.ISSUED] * len(issued)
        for a, b in zip(issued, shown, strict=True):
            assert all(a[k] == b[k] for k in V.ISSUED if k != "detail")
            assert a["detail"].endswith(b["detail"])
            assert not V.scan(b["detail"])
            assert bool(a["detail"].strip()) == bool(b["detail"].strip())


# ---------------------------------------------------------------- committed files
def test_committed_view_is_current_and_clean():
    files, problems = V.build()
    assert problems == []
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, f"stale: {rel}"
    m = json.loads((OUT / "blind_view" / "BLIND_VIEW_MANIFEST.json").read_text())
    assert m["ok"] and m["view"] == V.VIEW and m["decision"] == "D099"
    assert m["status"] == "post_hoc"
    for name, s in m["sheets"].items():
        assert s["source_sha256"] == hashlib.sha256(V.SOURCES[name].read_bytes()).hexdigest()
        assert s["n_rows_with_a_wrapper_word_left"] == 0


def test_view_names_no_changed_row_no_origin_and_holds_no_verdict():
    """A list of the rows the view changed would be a list of origins."""
    key = list(csv.DictReader(B.KEY.open()))
    evid = [json.loads(x) for x in (OUT / "evidence" / "evidence.jsonl").read_text().splitlines()]
    for name in ("BLIND_VIEW_MANIFEST.json", "BLIND_VIEW_AUDIT.json", "BLIND_VIEW_AUDIT.md"):
        text = (OUT / "blind_view" / name).read_text()
        assert not any(r["fp_id"] in text for r in key), name
        assert not any(e["claim_sha256"] in text for e in evid), name
        assert not any(c in text for c in C.CODES), name
        assert not any(r["claimed_class"] in text for r in V.read_issued(B.SHEET)), name
        assert "w=" not in text and "class=" not in text and "rec=" not in text
        assert not V.scan(text), name
    md = (OUT / "blind_view" / "BLIND_VIEW_AUDIT.md").read_text()
    assert not any(r["arm"] in md or r["category"] in md for r in key)
    assert sorted(p.name for p in (OUT / "blind_view").iterdir()) == [
        "BLIND_VIEW_AUDIT.json", "BLIND_VIEW_AUDIT.md", "BLIND_VIEW_MANIFEST.json", "README.md",
        "sheet_primary.csv", "sheet_rehearsal.csv", "sheet_reliability.csv"]


def test_issued_evidence_is_untouched_and_the_d092_report_is_kept():
    """The view is beside the issued files, not in place of them."""
    assert E.check_offline() == []
    d092 = json.loads((OUT / "blinding" / "BLINDING_AUDIT.json").read_text())
    rep = json.loads((OUT / "blind_view" / "BLIND_VIEW_AUDIT.json").read_text())
    assert d092["decision"] == "D092"
    assert rep["inputs"]["results/v22/fp_audit/blinding/BLINDING_AUDIT.json"] == B.sha256_file(
        OUT / "blinding" / "BLINDING_AUDIT.json")
    for t in B.TARGETS:
        assert rep["as_issued_d092"][t]["feature_sets"] == d092["program_guess"][t]["feature_sets"]
    out = subprocess.run(["git", "status", "--porcelain", "--", "results/v22/fp_audit/sheets",
                          "results/v22/fp_audit/evidence", "results/v22/fp_audit/fp_audit.json",
                          "results/v22/fp_audit/fp_population.jsonl",
                          "results/v22/fp_audit/blinding"], cwd=REPO, capture_output=True,
                         text=True, check=False)
    assert out.returncode != 0 or out.stdout == ""


def test_audit_report_recomputes(monkeypatch):
    """Everything but the permutation p-values; the rebuild's --check recomputes those too."""
    monkeypatch.setattr(B, "N_PERMUTATIONS", 3)
    rep = json.loads((OUT / "blind_view" / "BLIND_VIEW_AUDIT.json").read_text())
    assert rep["wrapper_words"] == W.wrapper_counts()
    assert all(v["in_the_view"] == 0 for v in rep["wrapper_words"].values())
    shown = W.load(True)
    sub, n = W.shared_class_items(shown)
    assert n == rep["origin_within_shared_classes"]["n_shared_classes"]
    for got, want in ((B.evaluate(shown, "origin"), rep["in_the_view"]["origin"]),
                      (B.evaluate(sub, "origin"),
                       rep["origin_within_shared_classes"]["in_the_view"])):
        assert got["classes"] == want["classes"]
        for name, f in got["feature_sets"].items():
            for k in ("n_features", "accuracy", "balanced_accuracy"):
                assert f[k] == want["feature_sets"][name][k], (name, k)
    assert rep["verdicts_by_whether_the_origin_was_identified"]["status"] == "not_done"
    assert (OUT / "blind_view" / "BLIND_VIEW_AUDIT.md").read_text() == W.report_md(rep)


def test_shared_class_items_have_both_origins_in_every_class():
    sub, n = W.shared_class_items(W.load(True))
    by = {}
    for it in sub:
        by.setdefault(it["klass"], set()).add(it["origin"])
    assert len(by) == n and all(o == set(B.ORIGINS) for o in by.values())


# ---------------------------------------------------------------- what a reviewer is shown
def _wrapped_items(which="sample"):
    return [it for it in R.load_items(which) if V.scan(it["row"]["detail"])]


def test_review_screen_and_paged_sheet_show_the_view_for_every_item():
    for which in ("sample", "rehearsal"):
        for it in R.load_items(which):
            screen = R.render_item(it, "k", None)
            sheet = R.shown_sheet(it)
            assert not V.scan(screen) and not V.scan(sheet), it["row"]["fp_id"]
            assert str(it["sheet_file"].relative_to(REPO)) not in screen
            if V.blind_detail(it["row"]["detail"]) == it["row"]["detail"]:
                assert sheet == it["sheet_file"].read_text()
    it = _wrapped_items()[0]                    # the fixture needs one; the test names none
    issued, shown = it["sheet_file"].read_text(), R.shown_sheet(it)
    a, b = issued.splitlines(), shown.splitlines()
    assert len(a) == len(b) and sum(x != y for x, y in zip(a, b, strict=True)) == 1


def test_a_sheet_that_does_not_quote_its_claim_is_refused():
    it = _wrapped_items()[0]
    with pytest.raises(SystemExit, match="exactly once"):
        V.blind_sheet_md("# no quote here\n", it["row"]["detail"])


def test_review_files_the_issued_row_and_logs_the_view(tmp_path):
    it = _wrapped_items()[0]
    fp = it["row"]["fp_id"]
    steps = R.checklist(it, R.repeats_of(R.load_items("sample"))[fp])
    answers = ["s"] + ["y"] * len(steps) + [min(C.CODES), "y", "", "fixture note"]
    io_ = Script(answers)
    R.review(io_, "fixture_person", "primary", tmp_path, None, only=fp,
             today=lambda: "2026-01-02", now=lambda: "2026-01-02T00:00:00+00:00")
    assert not any(V.scan(x) for x in io_.out)                       # nothing shown carries one
    _cols, rows = C.read_csv(tmp_path / "fixture_person.csv")
    issued = C.issued_sheets()["primary"]["rows"]
    assert all(r[c] == issued[r["fp_id"]][c] for r in rows for c in C.ISSUED)
    (ev,) = [json.loads(x) for x in (tmp_path / "fixture_person.session.jsonl").read_text()
             .splitlines()]
    assert ev["claim_view"] == V.VIEW
    assert not [e for e in C.check_file(tmp_path / "fixture_person.csv", C.issued_sheets(),
                                        C.load_evidence())["errors"] if "attest" not in e]


def test_attestation_asks_about_reading_outside_the_view(tmp_path):
    C.write_template("fixture_person", "primary", tmp_path)
    att = tmp_path / "fixture_person.attest.json"
    assert json.loads(att.read_text())["read_a_claim_outside_the_blind_view"] is None
    _cols, rows = C.read_csv(tmp_path / "fixture_person.csv")
    rows[0].update(verdict=min(C.CODES), auditor="fixture_person", date="2026-01-02",
                   evidence_checked="fixture", notes="fixture")
    R._write_csv(tmp_path / "fixture_person.csv", rows)
    R.attest(Script(["y", "n", "none", "y"]), "fixture_person", tmp_path,
             today=lambda: "2026-01-02")
    f = C.check_file(tmp_path / "fixture_person.csv", C.issued_sheets(), C.load_evidence())
    assert not [e for e in f["errors"] if "attest" in e]
    assert ("W10", att.name) in f["warnings"]
    a = json.loads(att.read_text())
    del a["read_a_claim_outside_the_blind_view"]                     # an old-form attestation
    att.write_text(json.dumps(a))
    f = C.check_file(tmp_path / "fixture_person.csv", C.issued_sheets(), C.load_evidence())
    assert any("unanswered: read_a_claim_outside_the_blind_view" in e for e in f["errors"])


def test_guess_shows_the_view(tmp_path):
    it = _wrapped_items()[0]
    rows = list(csv.DictReader(C.SHEETS["primary"].open()))
    for r in rows:
        if r["fp_id"] == it["row"]["fp_id"]:
            r.update(verdict=min(C.CODES), auditor="fixture_person", date="2026-01-02",
                     evidence_checked="fixture")
    with (tmp_path / "fixture_person.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (tmp_path / "fixture_person.attest.json").write_text(json.dumps(
        {"auditor": "fixture_person", "signed_on": "2026-01-02"}))
    io_ = Script(["d"])
    B.guess(io_, "fixture_person", tmp_path, tmp_path / "b", today=lambda: "2026-01-03",
            recon=tmp_path / "none")
    shown = [x for x in io_.out if x.startswith("\n--- item")]      # the question names origins
    assert len(shown) == 1 and not V.scan(shown[0])
    assert V.blind_detail(it["row"]["detail"]) in shown[0]
    assert not any(it["row"]["detail"] in x for x in io_.out)


# ---------------------------------------------------------------- guesses and the lock
def _pair(tmp_path):
    v = tmp_path / "verdicts"
    v.mkdir()
    rel = C.issued_sheets()["reliability"]["order"]
    for who, sheet, shift in (("fixture_first", "primary", 0), ("fixture_second", "reliability", 1)):
        C.write_template(who, sheet, v)
        _cols, rows = C.read_csv(v / f"{who}.csv")
        k = 0
        for r in rows:
            if r["fp_id"] in rel:
                r.update(verdict=sorted(C.CODES)[(k + shift) % len(C.CODES)], auditor=who,
                         date="2026-01-02", evidence_checked="fixture", notes="fixture")
                k += 1
        R._write_csv(v / f"{who}.csv", rows)
        R.attest(Script(["y", "n", "none", "n"]), who, v, today=lambda: "2026-01-02")
    return v, tmp_path / "recon", tmp_path / "guesses"


def _guess_file(g, who, text="fixture\n"):
    g.mkdir(exist_ok=True)
    (g / f"{who}.origin_guess.csv").write_text(text)


def test_lock_wants_both_guesses_and_freezes_them(tmp_path):
    v, out, g = _pair(tmp_path)
    with pytest.raises(SystemExit, match="no origin guess recorded by fixture_first, fixture_s"):
        R.recon_lock(v, "fixture_first", "fixture_second", out, guess_dir=g)
    _guess_file(g, "fixture_first")
    with pytest.raises(SystemExit, match="no origin guess recorded by fixture_second"):
        R.recon_lock(v, "fixture_first", "fixture_second", out, guess_dir=g)
    assert not out.exists()
    _guess_file(g, "fixture_second")
    lock = R.recon_lock(v, "fixture_first", "fixture_second", out, guess_dir=g,
                        today=lambda: "2026-01-03")
    lk = json.loads(lock.read_text())
    assert lk["locked_without_an_origin_guess_by"] == []
    assert lk["origin_guess_files"] == {
        w: hashlib.sha256(b"fixture\n").hexdigest() for w in ("fixture_first", "fixture_second")}
    R.recon_open(v, "fixture_first", "fixture_second", out, g)
    assert R.recon_check(v, "fixture_first", "fixture_second", out, g)["errors"] == []
    _guess_file(g, "fixture_second", "edited after the lock\n")
    rep = R.recon_check(v, "fixture_first", "fixture_second", out, g)
    assert any("fixture_second.origin_guess.csv was changed" in e for e in rep["errors"])


def test_lock_without_a_guess_is_recorded_warned_and_closes_the_guess(tmp_path):
    v, out, g = _pair(tmp_path)
    _guess_file(g, "fixture_first")
    lock = R.recon_lock(v, "fixture_first", "fixture_second", out, guess_dir=g,
                        allow_no_guess=True, today=lambda: "2026-01-03")
    assert json.loads(lock.read_text())["locked_without_an_origin_guess_by"] == ["fixture_second"]
    R.recon_open(v, "fixture_first", "fixture_second", out, g)
    rep = R.recon_check(v, "fixture_first", "fixture_second", out, g)
    assert ("R04", "fixture_second") in rep["warnings"] and rep["errors"] == []
    with pytest.raises(SystemExit, match="before the reconciliation lock"):
        B.guess(Script([]), "fixture_second", v, g, recon=out)
    _guess_file(g, "fixture_second")                                 # written by hand anyway
    rep = R.recon_check(v, "fixture_first", "fixture_second", out, g)
    assert any("fixture_second.origin_guess.csv was added after the lock" in e
               for e in rep["errors"])


def test_verdicts_by_guess_counts_and_is_empty_in_the_repository(tmp_path):
    assert W.verdicts_by_guess(W.load(False), OUT / "verdicts", B.read_guesses())["status"] \
        == "not_done"
    v, _out, g = _pair(tmp_path)
    judged = [r for r in C.read_csv(v / "fixture_first.csv")[1] if r["verdict"]]
    g.mkdir()
    with (g / "fixture_first.origin_guess.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, B.GUESS_COLUMNS, lineterminator="\n")
        w.writeheader()
        for i, r in enumerate(judged):
            w.writerow({"audit_order": r["audit_order"], "fp_id": r["fp_id"],
                        "origin_guess": list(B.GUESS_LETTERS.values())[i % 3],
                        "auditor": "fixture_first", "date": "2026-01-03"})
    t = W.verdicts_by_guess(W.load(False), v, B.read_guesses(g))
    assert t["status"] == "recorded" and list(t["reviewers"]) == ["fixture_first"]
    rows = t["reviewers"]["fixture_first"]
    assert sum(r["n"] for r in rows) == len(judged)
    assert all(0 <= r["n_defensible"] <= r["n"] for r in rows)
    assert not any(c in json.dumps(t) for c in C.CODES)


# ---------------------------------------------------------------- the packet
def _packet(tmp_path, pages):
    """A packet without scans: enough for the page checks. Not a reading packet."""
    p = tmp_path / "packet"
    p.mkdir(parents=True)
    for name, md in pages.items():
        (p / (name[:-3] + ".html")).write_text("<pre>" + __import__("html").escape(md) + "</pre>")
    (p / "index.html").write_text("<ol></ol>")
    return p


def test_packet_check_wants_the_view_on_every_page(tmp_path):
    shown = V.shown_sheets("sample")
    rep = V.packet_check(_packet(tmp_path / "a", shown))
    assert rep["n_pages"] == len(shown)
    assert rep["n_pages_not_in_the_view"] == 0 and rep["n_pages_with_a_wrapper_word"] == 0
    issued = {n: (V.EVIDENCE_SHEETS["sample"] / n).read_text() for n in shown}
    rep = V.packet_check(_packet(tmp_path / "b", issued))               # the D071 packet
    n = sum(V.scan(t) for t in issued.values())
    assert n and rep["n_pages_with_a_wrapper_word"] == n == rep["n_pages_not_in_the_view"]
    assert rep["ok"] is False


# ---------------------------------------------------------------- separation
def test_the_view_and_the_review_program_never_open_the_key():
    for name in ("fp_blind_view", "fp_review"):
        src = (REPO / "scripts" / f"{name}.py").read_text()
        assert "fp_blind_view_audit" not in src and "fp_blinding_audit" not in src, name
        assert 'key.csv")' not in src and '"key.csv"' not in src.replace(
            'PACKET_FORBIDDEN = ("key.csv"', ""), name
        assert ".KEY" not in src and "KEY =" not in src, name
    assert "fp_population" not in (REPO / "scripts" / "fp_blind_view.py").read_text().replace(
        '"fp_population.jsonl"', "")
