"""D131: the committed Hugging Face release files read together, the planned commands
and their credential scope, the stale-release attacks, and the gate that never uploads.

Nothing here builds the folder, contacts a remote or starts the pinned CLI."""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_hf_artifacts as hf
import hf_readiness as rd

PLAN = f"{rd.HF_INDEX}/UPLOAD_PLAN.json"


@pytest.fixture(scope="module")
def files():
    return rd.load(ROOT)


def by_id(rows):
    return {r["id"]: r for r in rows}


def test_committed_files_do_not_contradict_each_other(files):
    """True on every branch: a `fails` row means two committed files cannot both be true.
    `stale` and `lagging` are states of the closing order and are not asserted here."""
    rep = rd.read(ROOT)
    failing = [(r["id"], r["detail"]) for r in rep["rows"] if r["status"] == "fails"]
    assert failing == []
    assert rep["uploaded"] is False and rep["source_commit"]
    assert {r["status"] for r in rep["rows"]} <= set(rd.STATUSES)
    # a row that names a next command is a stale or unchecked one, and only those
    assert all((r["renew"] is not None) == (r["status"] in ("stale", "not_checked")) for r in rep["rows"])


def test_the_committed_plan_stays_inside_its_target(files):
    plan = json.loads(files[PLAN])
    assert rd.command_problems(plan) == []
    cl = rd.classify(plan)
    tgt = plan["target"]
    writes = [c for c in cl if c["credential"] == rd.WRITE]
    assert all(f"{tgt['repo_type']}s/{tgt['repo_id']}" in c["needs"] for c in writes)
    assert all(c["writes"] for c in writes)
    assert [c["kind"] for c in cl if c["credential"] == rd.IDENTITY] == ["auth whoami"]
    assert cl[0]["kind"] == "auth whoami" and cl[-1]["kind"] == "download" and cl[-1]["credential"] == rd.NONE
    assert not any(c["writes"] for c in cl if c["credential"] != rd.WRITE)


def test_the_printed_commands_are_the_plans_and_carry_no_credential(files):
    plan = json.loads(files[PLAN])
    text = rd.render_commands(plan)
    for s in plan["steps"]:
        assert s["command"] in text
    assert "Printed, not run" in text and "every command is inside the plan's target" in text
    assert not rd.TOKEN_SHAPE.search(text) and "auth login" not in text and "--token" not in text
    # the token is given to one process, from a file the operator names; never exported or stored here
    assert 'HF_TOKEN="$(cat "$MALHA_HF_TOKEN_FILE")" make hf-publish' in text
    assert "export HF_TOKEN" not in text
    plan["steps"][2]["command"] += " --delete '*'"
    assert "NOT PASSED; do not run these" in rd.render_commands(plan)


def test_every_stale_release_attack_is_seen(files):
    rows = rd.run_attacks(files)
    assert len(rows) == len(rd.ATTACKS) >= 50 and len({r["name"] for r in rows}) == len(rows)
    assert [r["name"] for r in rows if r["applicable"] and not r["seen"]] == []
    base = by_id(rd.consistency(files, dict(rd.CLEAN_GIT)))
    for r in rows:
        if not r["applicable"]:
            continue
        # where the committed row holds, the attack is what moved it
        if base[r["row"]]["status"] == "holds":
            assert r["seen"] and not r["vacuous"], r["name"]
    seen_rows = {r["row"] for r in rows if r["seen"] and not r["vacuous"]}
    # every row of the reading has at least one attack that moves it
    assert {i for i, row in base.items() if row["status"] == "holds"} <= seen_rows | {"index_readable"}
    assert {r["expected"] for r in rows} == {"fails", "stale", "not_checked", "lagging"}


def test_attacks_do_not_touch_the_files_they_are_given(files):
    before = dict(files)
    rd.run_attacks(files)
    assert files == before


def test_the_offline_proof_lags_only_behind_the_same_builder(files):
    """The package section is a source path, so it is about an earlier commit than the
    index. That is `lagging` only for an ancestor with the same builders; a builder that
    changed in between is `stale`, another line of work `fails`, an unknown commit is
    `not_checked`, and none of the three is `consistent`."""
    def status(**facts):
        rows = rd.consistency(files, {**rd.CLEAN_GIT, **facts})
        return by_id(rows)["offline_proof_package_commit"]["status"], rd.verdict(rows)

    proof = json.loads(files[rd.OFFLINE_PROOF])["package"]["source"]["commit"]
    src = json.loads(files[f"{rd.HF_INDEX}/MANIFEST.json"])["source"]["commit"]
    if proof != src:
        assert status()[0] == "lagging"
        assert status(builders_that_differ_between_them=["scripts/build_release.py"])[0] == "stale"
        assert status(proof_commit_is_ancestor_of_source=False) == ("fails", "fails")
        assert status(known=False)[0] == "not_checked"
        assert rd.verdict([{"status": "not_checked"}]) == "stale"
    # and git's own answer for this clone is one of the four
    facts = rd.git_facts(ROOT, proof, src)
    got = by_id(rd.consistency(files, facts))["offline_proof_package_commit"]["status"]
    assert got in ("holds", "lagging", "stale", "not_checked")


def test_verdict_and_exit_codes():
    assert rd.verdict([{"status": "holds"}, {"status": "lagging"}]) == "consistent"
    assert rd.verdict([{"status": "holds"}, {"status": "stale"}]) == "stale"
    assert rd.verdict([{"status": "stale"}, {"status": "fails"}]) == "fails"
    assert rd.EXIT == {"consistent": 0, "stale": 1, "fails": 2}
    # the gate's exit for "ready, no credential" is the publish command's
    assert rd.GATE_EXIT["ready_no_credential"] == hf.PUBLISH_EXIT["no_credentials"] == 3
    assert rd.GATE_EXIT["ready"] == 0 and rd.GATE_EXIT["not_ready"] == 2


def _gate(tmp_path, env, *, verdict="consistent", closure=(), audit=None, src="s" * 40):
    audit = audit or {"run": True, "commit": src, "n_checks": 1, "n_failed": 0, "audit_ok": True,
                      "against_index": "identical", "failed": []}
    rep = {"verdict": verdict, "source_commit": src,
           "rows": [{"id": "x", "status": "holds" if verdict == "consistent" else verdict, "detail": "", "what": "w"}]}
    return rd.gate(ROOT, tmp_path, env=env, closure=lambda repo: list(closure),
                   audit=lambda repo, folder, index: audit, reader=lambda repo: rep)


def test_gate_is_ready_only_with_everything_and_reads_no_token_value(tmp_path, capsys):
    secret = "marked-token-not-a-credential"
    no_cred = {"HF_HOME": str(tmp_path / "empty")}
    cred = {**no_cred, "HF_TOKEN": secret}
    g = _gate(tmp_path, no_cred)
    assert g["verdict"] == "ready_no_credential" and g["uploaded"] is False and g["reasons"] == []
    g = _gate(tmp_path, cred)
    assert g["verdict"] == "ready" and g["credentials"] == {"present": True, "sources": ["HF_TOKEN"]}
    assert secret not in json.dumps(g) and secret not in rd.render_gate(g)
    assert "cannot" in rd.render_gate(g) and "uploaded nothing" in rd.render_gate(g)
    # a credential never turns a head that is not ready into a ready one
    for kw in ({"verdict": "stale"}, {"verdict": "fails"}, {"closure": ["release ordering: OPEN"]},
               {"audit": {"run": False, "why": "no folder"}},
               {"audit": {"run": True, "commit": "s" * 40, "n_checks": 16, "n_failed": 1, "audit_ok": False,
                          "against_index": "identical", "failed": ["x"]}},
               {"audit": {"run": True, "commit": "s" * 40, "n_checks": 16, "n_failed": 0, "audit_ok": True,
                          "against_index": "gzip_only", "failed": []}},
               {"audit": {"run": True, "commit": "o" * 40, "n_checks": 16, "n_failed": 0, "audit_ok": True,
                          "against_index": "identical", "failed": []}}):
        for env in (cred, no_cred):
            g = _gate(tmp_path, env, **kw)
            assert g["verdict"] == "not_ready" and g["reasons"], kw
            assert "a credential does not change that" in rd.render_gate(g)


def test_gate_without_a_built_folder_says_so_and_does_not_build(tmp_path):
    au = rd.audit_folder(ROOT, tmp_path / "nothing", ROOT / rd.HF_INDEX)
    assert au["run"] is False and "HF_PUBLISH_FLAGS=--dry-run" in au["why"]
    assert not (tmp_path / "nothing").exists()


def _calls(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            yield (f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")), node


def test_the_script_has_no_way_to_upload_or_to_obtain_a_credential():
    src = (ROOT / "scripts/hf_readiness.py").read_text()
    tree = ast.parse(src)
    names = {n for n, _ in _calls(tree)}
    # nothing of the builder that plans against a remote, runs the CLI or uploads is called
    assert names & {"cmd_upload", "cmd_publish", "remote_state", "github_state", "check_cli", "urlopen",
                    "getpass", "input", "login", "write_text", "write_bytes", "open"} == set()
    # the only child processes are git
    for name, node in _calls(tree):
        if name == "run":
            assert ast.unparse(node.args[0]).startswith("['git'"), ast.unparse(node)
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not imported & {"urllib", "urllib.request", "http.client", "socket", "requests", "huggingface_hub",
                           "getpass"}
    # a token's value is never read: the environment is passed whole to the builder's presence check
    assert "environ[" not in src and "getenv" not in src and '.get("HF_TOKEN' not in src


def test_makefile_targets_exist_and_none_can_upload():
    mk = (ROOT / "Makefile").read_text()
    phony = mk.split("\n\n")[0]
    for target in ("hf-readiness", "hf-readiness-attacks", "hf-commands", "hf-upload-gate"):
        assert f"\n{target}:" in mk and target in phony, target
        recipe = mk.split(f"\n{target}:")[1].split("\n\n")[0]
        assert "scripts/hf_readiness.py" in recipe
        assert "publish" not in recipe.split("##")[0] and "hf-publish" not in recipe.split("\n", 1)[1]
    # no recipe and no workflow logs in, sets a token or passes one
    texts = {"Makefile": mk} | {p.name: p.read_text() for p in sorted((ROOT / ".github/workflows").glob("*.y*ml"))}
    for name, text in texts.items():
        recipes = "\n".join(ln for ln in text.splitlines() if ln.startswith("\t") or name != "Makefile")
        assert not re.search(r"auth\s+login|--token\b|HF_TOKEN\s*[:=]|HUGGING_FACE_HUB_TOKEN\s*[:=]|secrets\.HF", recipes), name


def test_the_runbook_names_the_commands_and_types_no_figure():
    doc = (ROOT / "docs/HF_UPLOAD_RUNBOOK.md").read_text()
    for needle in ("make hf-readiness", "make hf-readiness-attacks", "make hf-commands", "make hf-upload-gate",
                   "make hf-offline-proof", "make hf-cross-gzip-check", "make release-closure-check",
                   "make hf-remote-compare", "HF_PUBLISH_FLAGS=--dry-run", "MALHA_HF_TOKEN_FILE",
                   "lagging", rd.DECISION):
        assert needle in doc, needle
    # no digest, no commit and no count is typed: they are in the files the commands read
    assert not re.search(r"\b[0-9a-f]{12,}\b", doc)
    assert not re.search(r"\b\d{2,}\s+(?:files|rows|attacks|checks|builds|paths)\b", doc)
    assert not rd.TOKEN_SHAPE.search(doc) and "export HF_TOKEN=" not in doc
    # the runbook does not say the folder is on the hub
    import release_ordering as ro
    assert not [ln for ln in doc.splitlines() if ro.CLAIM.search(ln) and not ro.NOT_A_CLAIM.search(ln)]
