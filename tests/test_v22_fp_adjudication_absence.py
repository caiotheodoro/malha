"""D190: the adjudicator who does not return or leaves cells empty, the ledger of receipts,
and what unresolved items leave open. Offline; placeholder codes in temporary directories
only."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


A = _load("fp_adjudication_absence")
H = _load("fp_adjudication_rehearsal")
D = _load("fp_adjudication_design")
P = _load("fp_protocol")


@pytest.fixture(scope="module")
def built():
    return A.files()


@pytest.fixture(scope="module")
def con():
    return json.loads((REPO / A.CONSEQ).read_text())


def test_committed_files_are_what_the_script_writes(built):
    files, rec = built
    assert rec["ok"]
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, rel
    assert A.leaks(files) == []
    assert os.access(REPO / A.STEPS_SH, os.X_OK)


def test_every_group_is_there_and_the_limits_are_named(built):
    _files, rec = built
    groups = {r["group"] for r in rec["rows"]}
    assert groups == {"missing", "withdrawal_refused", "withdrawal_altered", "abstain",
                      "ledger", "ledger_altered", "repository"}
    assert rec["findings"] == ["M02", "M08", "M11", "B02"]
    assert rec["not_seen"] == ["C03", "C06"]
    assert rec["abstentions"][0]["n_left_empty"] == \
        rec["n_items_on_the_placeholder_sheet"]
    assert all(x["reading_then_waits_on"] == "raters" for x in rec["abstentions"])
    assert not rec["holds_a_code_or_an_item"]
    assert rec["protocol_sha256"] == P.protocol_sha256()


def test_verify_offline_and_what_it_refuses(monkeypatch):
    assert A.verify_offline() == []
    rec = json.loads((REPO / A.RECORD).read_text())
    real = Path.read_text

    def altered(edit):
        def read(self, *a, **k):
            text = real(self, *a, **k)
            if self.resolve() == (REPO / A.RECORD).resolve():
                d = json.loads(text)
                edit(d)
                return A._dump(d)
            return text
        return read

    for edit in (lambda d: d.update(ok=False), lambda d: d["rows"][0].update(ok=False),
                 lambda d: d.update(protocol_sha256="0" * 64),
                 lambda d: d["commands"].pop()):
        with monkeypatch.context() as m:
            m.setattr(Path, "read_text", altered(edit))
            assert A.verify_offline(), edit
    assert rec["ok"]


def test_the_repository_holds_no_review_to_withdraw_or_reveal(tmp_path):
    for words in (["withdraw", "--a", "x1", "--b", "x2", "--adjudicator", "x3", "--reason",
                   A.REASONS[0], "--dry-run"],
                  ["reveal", "--a", "x1", "--b", "x2", "--adjudicator", "x3"]):
        try:
            code = A.main(words)
        except SystemExit as ex:
            code = ex.code
        assert code not in (0, None), words
    with pytest.raises(SystemExit):
        A.do(REPO / "results", "withdraw", reason=A.REASONS[0])
    assert P.verify()["state"] == "not_started"


def test_ledger_chain_rules():
    def entry(entries, step, tree):
        e = {"schema": A.LEDGER_SCHEMA, "seq": len(entries), "step": step, "at": "2000-01-01",
             "prev_sha256": entries[-1]["entry_sha256"] if entries else A._genesis(),
             "tree_sha256": tree}
        e["entry_sha256"] = A._sha(A._canon(e))
        return [*entries, e]

    es = entry(entry(entry([], "lock", "t1"), "open", "t2"), "issue", "t3")
    assert A.ledger_problems(es, "t3", es[-1]["entry_sha256"]) == []
    assert [x[:3] for x in A.ledger_problems(es, "t2")] == ["C05"]
    assert "entry 1" in A.ledger_problems(es, "t2")[0]
    assert [x[:3] for x in A.ledger_problems(es[:2], "t2", es[-1]["entry_sha256"])] == ["C06"]
    assert any(x.startswith("C03") for x in A.ledger_problems(entry(es, "lock", "t4")))
    assert any(x.startswith("C04") for x in A.ledger_problems(entry(es, "apply", "t1")))
    assert any(x.startswith("C02") for x in A.ledger_problems(entry(es, "judge", "t4")))
    assert any(x.startswith("C01") for x in A.ledger_problems([es[0], es[2]]))
    assert any(x.startswith("C01") for x in A.ledger_problems(
        [{**es[0], "tree_sha256": "t9"}, *es[1:]]))


def test_placement_and_share_left_open(con):
    audit = json.loads((REPO / A.AUDIT_JSON).read_text())
    dom = D._domains(audit)
    for c in con["contrasts"].values():
        if "by_n_unresolved" not in c:
            continue
        st = dom[c["cell"]]["agent_originated"]
        N = sum(s["size"] for s in st)
        assert c["n_items_both_raters_judge"] == sum(s["reliability"] for s in st)
        assert len(c["by_n_unresolved"]) == c["n_items_both_raters_judge"] + 1
        prev = {"most": -1.0, "least": -1.0}
        for x in c["by_n_unresolved"]:
            hi, lo = (x["where_one_item_moves_the_share_most"],
                      x["where_one_item_moves_the_share_least"])
            for one in (hi, lo):
                assert sum(one["per_stratum"]) == x["n_unresolved"]
                assert all(u <= s["reliability"] for u, s in
                           zip(one["per_stratum"], st, strict=True))
                assert one["share_left_open"] == pytest.approx(sum(
                    u * s["size"] / s["sampled"] / N
                    for u, s in zip(one["per_stratum"], st, strict=True)), abs=1e-4)
            assert hi["share_left_open"] >= lo["share_left_open"] - 1e-9
            assert hi["share_left_open"] > prev["most"]
            prev["most"] = hi["share_left_open"]
        full = c["by_n_unresolved"][-1]
        assert full["where_one_item_moves_the_share_most"]["per_stratum"] == \
            full["where_one_item_moves_the_share_least"]["per_stratum"]
        with pytest.raises(ValueError):
            A.placement(st, c["n_items_both_raters_judge"] + 1, True)


def test_unresolved_items_never_place_more_shares_and_zero_is_d181(con):
    assert A.agrees_with_d181(con) == []
    for c in con["contrasts"].values():
        if "by_n_unresolved" not in c:
            continue
        for name in ("where_one_item_moves_the_share_most",
                     "where_one_item_moves_the_share_least"):
            for kind in ("normal", "exact_bounds"):
                ns = [x[name][kind]["n_scenario_shares_not_placed_on_either_side"]
                      for x in c["by_n_unresolved"]]
                assert ns == sorted(ns), (name, kind)


def test_reveal_rows_follow_d181(con):
    lim = json.loads((REPO / A.LIMITS_JSON).read_text())["reveal"]
    assert con["reveal"]["smallest_n_at_which_any_outcome_is_below_alpha"] == \
        lim["smallest_n_at_which_any_outcome_is_below_alpha"]
    for r, ref in zip(con["reveal"]["rows"], lim["preferences"], strict=True):
        need = ref["smallest_n_from_which_the_power_stays_at_or_above_it"]
        assert r["answered_items_needed"] == need
        for m, left in r["empty_cells_a_sheet_can_carry"].items():
            assert left == (int(m) - need if need is not None and int(m) >= need else None)


def test_the_commands_file_is_the_list_and_the_packet_names_every_reason(built):
    files, rec = built
    sh = files[A.STEPS_SH]
    assert sum(ln.startswith("step ") for ln in sh.splitlines()) == len(A.CLI)
    assert [c["command"] for c in rec["commands"]] == [c[0].lstrip("!") for c in A.CLI]
    assert subprocess.run(["bash", "-n", str(REPO / A.STEPS_SH)], check=False).returncode == 0
    assert all(f"`{r}`" in files[A.PACKET_MD] for r in A.REASONS)
    assert all(f"- {i}:" in files[A.PACKET_MD] for i in (*rec["findings"], *rec["not_seen"]))


def test_nothing_of_d116_d163_d172_or_d181_is_edited():
    base = "origin/hillclimb/w12-integrated-malha"
    if subprocess.run(["git", "rev-parse", "--verify", "-q", base], cwd=REPO, check=False,
                      capture_output=True).returncode:
        pytest.skip("the wave-12 integrated head is not in this clone")
    kept = ["scripts/fp_protocol.py", "scripts/fp_review.py", "scripts/fp_execution.py",
            "scripts/fp_machine_dry_run.py", "scripts/fp_adjudication_design.py",
            "scripts/fp_adjudication_rehearsal.py", "results/v22/fp_audit/protocol",
            "results/v22/fp_audit/execution", "results/v22/fp_audit/adjudication_design",
            "results/v22/fp_audit/adjudication_rehearsal", "results/v22/fp_audit/verdicts",
            "results/v22/fp_audit/fp_audit.json", "src", "taxonomy.json", "CONTRACTS.md",
            "AGENTS.md"]
    out = subprocess.run(["git", "diff", "--name-only", base, "--", *kept], cwd=REPO,
                         capture_output=True, text=True, check=True).stdout
    assert out == ""
    assert D.verify_offline() == [] and H.verify_offline() == []
