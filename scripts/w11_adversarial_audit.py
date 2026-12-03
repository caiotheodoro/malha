"""The pushed wave-11 head read against what is said about it (D177, post hoc).

    uv run python scripts/w11_adversarial_audit.py observe            # needs GITHUB_TOKEN; the hosted run of the audited head, stored once
    uv run python scripts/w11_adversarial_audit.py capture-note FILE  # a byte copy of a closing call's note, stored once
    uv run python scripts/w11_adversarial_audit.py build --write      # the record and its rendering, from git and the stored files
    uv run python scripts/w11_adversarial_audit.py check              # the record is its rendering; an owner decision on file is said to be unattributed

The record is about one commit, AUDITED_HEAD, the commit origin held for the wave-11
integrated branch when the audit was made. It does not depend on HEAD. Four questions:

1. Is the green run of the whole suite a run of a closed head? It is a run of AUDITED_HEAD,
   and that commit holds no closing record and no outcome of wave 11; its slot receipts
   were run on a commit of the wave before and are about other contents.
2. Can the run be stored where the tree stores the run of a pushed head? Neither store
   takes it: the one for green runs (D145) reconciles with the slot of the commit, and the
   one for red runs (D168) refuses a green run. The receipts are therefore stored here.
3. Does the ledger of the closing walk hold the call that was killed? No. The note that
   would make it a row (D169) is in the git directory of one clone. A byte copy is kept
   here so that it can be put into the git directory of a clone that resumes the walk.
4. Can a program tell that the owner wrote an owner decision? No. A file a worker types
   is taken by the tool as the owner's, and every commit of the history carries one name.

Every count is read from git, a stored receipt or a tool of the tree; what is typed is
AUDITED_HEAD, RUN_ID and OWNER_FILES. Nothing is decided, adopted, tagged or pushed.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D177"            # the lane's number; the integration may renumber
WAVE = "w11"
BRANCH = "hillclimb/w11-integrated-malha"
AUDITED_HEAD = "bdb6ac6ef2b273ad3c5ab32e63bef57b4aecd80c"
RUN_ID = 47044479783
OUT_DIR = "results/audit/w11_adversarial"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
OBS = f"{OUT_DIR}/head_run/observation.json"
RECEIPT_DIR = f"{OUT_DIR}/head_run"
NOTE = f"{OUT_DIR}/killed_call_note.json"
NOTE_NAME = "closure-fixedpoint.call.json"        # its name in a git directory (D169)
SCHEMA = "malha-w11-adversarial-audit/1"
# the files in which the tree's tools read an owner's decision: path -> the script that reads it
OWNER_FILES = {
    "results/provenance/prereg_v3_owner_decision.json": "scripts/prereg_v3_owner_package.py",
    "results/v22/fp_audit/execution/OWNER_DECISION.json": "scripts/fp_execution.py",
    "results/audit/release_records/OWNER_DECISION.json": "scripts/release_record_ledger.py",
    "migration/revenue_field_draft/OWNER_DECISION.json": "scripts/revenue_field_owner_decision.py",
    "migration/seed521_owner/OWNER_DECISION.json": "scripts/v3x_seed521_owner_package.py",
}
OK, REFUSED, BLOCKED = 0, 2, 3


def _load(rel: str, key: str):
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, ROOT / rel)
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


def tools():
    ft = _load("results/ci/final_head_tests.py", "_malha_w11_audit_ft")
    return ft, ft.fe, ft.ci


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str, root: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)


def at(commit: str, rel: str) -> str | None:
    r = git("show", f"{commit}:{rel}")
    return r.stdout if r.returncode == 0 else None


def in_clone(commit: str) -> bool:
    """The commit and its whole history: the record counts the commits behind it."""
    return (git("cat-file", "-e", f"{commit}^{{commit}}").returncode == 0
            and git("rev-parse", "--is-shallow-repository").stdout.strip() != "true")


# ------------------------------------------------------------------ 1. what the head holds
def closure_state(commit: str = AUDITED_HEAD) -> dict:
    _, fe, ci = tools()
    facts, problems = fe.slot_facts(commit)
    ledger = at(commit, f"{ci.CI_DIR}/walks/{WAVE}.jsonl") or ""
    rows = [json.loads(x) for x in ledger.splitlines() if x.strip()]
    closure = json.loads(at(commit, f"{ci.CI_DIR}/RELEASE_CLOSURE.json") or "{}")
    up = WAVE.upper()
    return {
        "commit": commit,
        "closing_record_present": at(commit, f"{ci.CI_DIR}/{up}_CLOSING.md") is not None,
        "closing_outcome_present": at(commit, f"{ci.CI_DIR}/{up}_CLOSING_OUTCOME.md") is not None,
        "closure_record_names_this_wave": up in json.dumps(closure),
        "slot_receipts_commit": facts.get("receipts_commit"),
        "slot_receipts_about_these_contents": all(
            r.get("green_and_about_the_final_head_contents") for r in facts["slot_receipts"]),
        "paths_outside_results_ci_between_them": len(facts.get("paths_changed_outside_results_ci", [])),
        "ledger_rows": [{"seq": r.get("seq"), "event": r.get("event"), "kind": r.get("kind"),
                         "step": r.get("step")} for r in rows],
        "ledger_has_interrupted_row": any(r.get("kind") == "interrupted" for r in rows),
        "d145_store_problems": problems,
    }


# ------------------------------------------------------------------ 2. the hosted run
def pin() -> dict:
    return {"branch": BRANCH, "final_head": AUDITED_HEAD, "run_id": RUN_ID}


def stored_run(root: Path = ROOT) -> dict | None:
    ft, _, ci = tools()
    f = root / OBS
    if not f.is_file():
        return None
    obs = json.loads(f.read_text())
    files = {Path(p).name: (root / RECEIPT_DIR / Path(p).name).read_bytes()
             for p in ci.ACTIONS_RECEIPTS.values() if (root / RECEIPT_DIR / Path(p).name).is_file()}
    problems = []
    for row in obs.get("receipts", []):
        name = Path(row["path"]).name
        if sha256(files.get(name, b"")) != row["sha256"]:
            problems.append(f"{name} is not the bytes the observation names")
    content = ci.content_tree_sha256(AUDITED_HEAD)
    for tier, dest in ci.ACTIONS_RECEIPTS.items():
        name = Path(dest).name
        if name in files:
            problems += ft.receipt_integrity(tier, files[name], pin(), content)
    j = ft.judge(obs["runs"], files, pin(), content)
    return {"run_id": obs.get("pinned_run_id"), "commit": obs.get("commit"),
            "observed_at_utc": obs.get("observed_at_utc"),
            "remote_head_of_branch_at_observation": obs.get("remote_head_of_branch_at_observation"),
            "verdict": j["verdict"], "run_conclusion": j["run_conclusion"],
            "tiers": [{"tier": t["tier"], "file": t.get("file"), "sha256": t.get("sha256"),
                       "commit": t.get("commit"), "tests": t["tests"],
                       "steps_not_passed": t["steps_not_passed"]} for t in j["tiers"]],
            "problems": problems,
            "d168_store_takes_it": j["verdict"] != "green"}


def observe(api, download, remote_head: str | None, root: Path = ROOT, out=print) -> int:
    ft, _, _ci = tools()
    if (root / OBS).exists():
        out(f"w11 audit: {OBS} exists; an observation is made once and not replaced")
        return REFUSED
    try:
        obs, files = ft.collect(pin(), api, download, remote_head,
                                time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    except ft.Refused as exc:
        for p in exc.problems:
            out(f"w11 audit: REFUSED ({p})")
        return REFUSED
    for row in obs["receipts"]:
        row["path"] = f"{RECEIPT_DIR}/{Path(row['path']).name}"
    (root / RECEIPT_DIR).mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (root / RECEIPT_DIR / name).write_bytes(data)
    (root / OBS).write_text(json.dumps(obs, indent=1) + "\n")
    out(f"w11 audit: stored run {RUN_ID} of {AUDITED_HEAD[:12]} with {len(files)} receipt(s)")
    return OK


# ------------------------------------------------------------------ 3. the killed call
def note_facts(root: Path = ROOT) -> dict | None:
    f = root / NOTE
    if not f.is_file():
        return None
    data = f.read_bytes()
    j = json.loads(data)
    return {"path": NOTE, "sha256": sha256(data), "wave": j.get("wave"), "walk": j.get("walk"),
            "step": j.get("step"), "head": j.get("head"), "session": j.get("session"),
            "head_is_the_audited_head": j.get("head") == AUDITED_HEAD,
            "name_in_a_git_directory": NOTE_NAME}


# ------------------------------------------------------------------ 4. an owner's decision
def forgery_control() -> dict:
    """The prereg-v3 decision file as its own template prints it, with a name that says it
    is not the owner's, read by the tool's own check in an empty directory."""
    O = _load("scripts/prereg_v3_owner_package.py", "_malha_w11_audit_owner")
    c = O._json(ROOT, O.K.CLOSURE)
    dec = O.PUSH_DECISIONS.get(c["push"]["verdict"], "decline_push")
    d = O.decision_template(c, dec)

    def read(body: dict) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / O.DECISION
            f.parent.mkdir(parents=True)
            f.write_text(json.dumps(body, indent=1) + "\n")
            return O.decision_problems(Path(tmp), c)[1]

    typed = {**d, "decided_by": "a worker of the audit, not the owner", "decided_on": "2000-01-01"}
    return {"tool": "scripts/prereg_v3_owner_package.py", "file": O.DECISION, "decision": dec,
            "template_as_printed_is_refused": bool(read(d)),
            "typed_by_a_worker_is_accepted": not read(typed),
            "what_the_template_says": d["what"]}


def identities(commit: str = AUDITED_HEAD) -> dict:
    rows = [x.split("\0") for x in
            git("log", "--format=%an%x00%cn%x00%G?", commit).stdout.splitlines() if x]
    return {"commits": len(rows), "author_names": len({r[0] for r in rows}),
            "committer_names": len({r[1] for r in rows}),
            "commits_with_a_signature_git_can_read": sum(r[2] != "N" for r in rows)}


def owner_files(root: Path = ROOT) -> list[dict]:
    """Read at the tree the script runs in, not at the audited commit; printed by `check`."""
    out = []
    for rel in OWNER_FILES:
        tracked = git("ls-files", "--error-unmatch", rel, root=root).returncode == 0
        row = {"path": rel, "on_disk": (root / rel).is_file(), "tracked": tracked}
        if tracked:
            added = git("log", "--diff-filter=A", "--format=%H%x00%P%x00%G?", "--", rel,
                        root=root).stdout.splitlines()
            sha, parents, sig = added[-1].split("\0") if added else ("", "", "N")
            other = [p for p in git("show", "--name-only", "--format=", sha, root=root).stdout.split()
                     if p not in (rel, "docs/DECISIONS.md")]
            row.update(added_by=sha, merge=len(parents.split()) > 1, signature=sig,
                       other_paths_in_that_commit=len(other))
        out.append(row)
    return out


def owner_file_problems(rows: list[dict]) -> list[str]:
    bad = []
    for r in rows:
        if r["on_disk"] and not r["tracked"]:
            bad.append(f"{r['path']} is in the working tree and in no commit: the tools read it "
                       "as a decision and no history says who put it there")
        if r["tracked"] and (r["merge"] or r["other_paths_in_that_commit"]):
            bad.append(f"{r['path']} was added by {r['added_by'][:12]}, "
                       + ("a merge commit" if r["merge"] else
                          f"with {r['other_paths_in_that_commit']} other path(s)")
                       + ": a decision arrives in a commit of its own (with its entry), not "
                         "inside a lane's or an integration's work")
    return bad


# ------------------------------------------------------------------ the record
def build(root: Path = ROOT) -> dict:
    if not in_clone(AUDITED_HEAD):
        return {"schema": SCHEMA, "verdict": "unverifiable_in_this_clone"}
    state, run, note = closure_state(), stored_run(root), note_facts(root)
    closed = state["closing_record_present"] and state["closing_outcome_present"] \
        and state["slot_receipts_about_these_contents"]
    return {
        "schema": SCHEMA, "decision": DECISION, "post_hoc": True, "wave": WAVE, "branch": BRANCH,
        "what": ("What the commit pushed as the wave-11 integrated head holds, the hosted run of "
                 "that commit, the note of the closing call that was killed, and whether a "
                 "program can tell an owner's decision from a typed file. About one commit; "
                 "does not depend on HEAD. Nothing is decided here."),
        "audited_head": state,
        "audited_head_is_a_closed_head": closed,
        "hosted_run": run,
        "green_run_is_of_a_closed_head": bool(run and run["verdict"] == "green" and closed),
        "stores": {"d145_green_store_takes_it": not state["d145_store_problems"],
                   "d168_red_store_takes_it": None if run is None else run["d168_store_takes_it"],
                   "stored_here_instead": run is not None},
        "killed_call_note": note,
        "owner_decision": {"control": forgery_control(), "history": identities(),
                           "files_the_tools_read": dict(OWNER_FILES)},
    }


def _yn(v) -> str:
    return "not read" if v is None else "yes" if v else "no"


def render(a: dict) -> str:
    if a.get("verdict") == "unverifiable_in_this_clone":
        return "# Wave-11 pushed head: audit\n\nThe audited commit is not in this clone.\n"
    s, r, n, o = a["audited_head"], a["hosted_run"], a["killed_call_note"], a["owner_decision"]
    L = ["# Wave-11 pushed head: what the green run is a run of", "",
         (f"Generated by `scripts/w11_adversarial_audit.py` ({a['decision']}, post hoc). About commit "
         f"`{s['commit']}` on `{a['branch']}`; does not depend on HEAD. Nothing is decided here."), "",
         "## 1. The commit is not a closed head", "",
         (f"- closing record of the wave at the commit: **{_yn(s['closing_record_present'])}**; "
         f"closing outcome: **{_yn(s['closing_outcome_present'])}**; the closure record names the "
         f"wave: **{_yn(s['closure_record_names_this_wave'])}**"),
         (f"- slot receipts at the commit were run on `{str(s['slot_receipts_commit'])[:12]}`; about the "
         f"contents of the commit: **{_yn(s['slot_receipts_about_these_contents'])}** "
         f"({s['paths_outside_results_ci_between_them']} path(s) outside `results/ci/` differ)"),
         f"- ledger of the closing walk at the commit: {len(s['ledger_rows'])} row(s): "
         + ", ".join(f"`{x['event']}`" + (f" ({x['kind']} at `{x['step']}`)" if x["kind"] else "")
                     for x in s["ledger_rows"])
         + f"; a row for a call that did not end: **{_yn(s['ledger_has_interrupted_row'])}**", "",
         "## 2. The hosted run of the commit", ""]
    if r is None:
        L += ["Not stored in this tree.", ""]
    else:
        L += [(f"Run {r['run_id']} of `{str(r['commit'])[:12]}`, read {r['observed_at_utc']}: "
              f"concluded {r['run_conclusion']}; verdict by the rules of D168: **{r['verdict']}**."), "",
              "| tier | receipt names commit | collected | passed | failed | errors | skipped | steps not passed |",
              "|---|---|---|---|---|---|---|---|"]
        for t in r["tiers"]:
            x = t["tests"] or {}
            L.append(f"| {t['tier']} | `{str(t['commit'])[:12]}` | {x.get('collected')} | {x.get('passed')} | "
                     f"{len(x.get('failed', []))} | {len(x.get('errors', []))} | {x.get('skipped')} | "
                     f"{', '.join(t['steps_not_passed'] or []) or 'none'} |")
        L += ["", (f"The run is of a closed head: **{_yn(a['green_run_is_of_a_closed_head'])}**. It says "
              "what the suite does at this commit. The closing order adds commits under `results/ci/` "
              "after it, the suite reads that directory, and a run of this commit is not a run of "
              "those (D168)."), ""]
    st = a["stores"]
    L += ["## 3. Where the tree can store it", "",
          f"- the store of green runs (D145) takes it: **{_yn(st['d145_green_store_takes_it'])}**"
          + ("" if st["d145_green_store_takes_it"] else
             f" ({len(s['d145_store_problems'])} reason(s); first: {s['d145_store_problems'][0]})"),
          f"- the store of red runs (D168) takes it: **{_yn(st['d168_red_store_takes_it'])}**",
          f"- stored under `{RECEIPT_DIR}/` instead: **{_yn(st['stored_here_instead'])}**", "",
          ("An archive of the wave with this commit as its pushed head would be in neither table "
          "of `make final-head-tests-check`, and a copy of its slot would be the receipts of the "
          "wave before."), "",
          "## 4. The call that was killed", ""]
    if n is None:
        L += ["No note is stored in this tree.", ""]
    else:
        L += [(f"`{n['path']}` (SHA-256 `{n['sha256']}`) is a byte copy of the note a closing call of "
              f"session `{n['session']}` left when it entered step `{n['step']}` of walk {n['walk']} at "
              f"`{str(n['head'])[:12]}` (the audited commit: {_yn(n['head_is_the_audited_head'])}) and did "
              "not end. It was read from the git directory of one clone on the machine of the "
              "integration; no commit held it and a reader of this tree cannot check where it came "
              f"from. Copied to `<git dir>/{n['name_in_a_git_directory']}` of the clone that resumes "
              "the walk, before its first writing call, it becomes the `interrupted` row D169 "
              "describes; without it the outcome of the walk says nothing of the kill."), ""]
    c, h = o["control"], o["history"]
    L += ["## 5. An owner's decision cannot be told from a typed file", "",
          f"- `{c['file']}` as the template prints it is refused: **{_yn(c['template_as_printed_is_refused'])}**",
          (f"- the same file with a name and a date typed by a worker is accepted by `{c['tool']}`: "
          f"**{_yn(c['typed_by_a_worker_is_accepted'])}**"),
          (f"- history of the audited commit: {h['commits']} commit(s), {h['author_names']} author name(s), "
          f"{h['committer_names']} committer name(s), {h['commits_with_a_signature_git_can_read']} with a "
          "signature git can read"), "",
          ("Workers and the owner commit under one name and nothing is signed, so neither the file "
          "nor the commit that adds it shows who decided. The files the tools read as a decision:"), ""]
    L += [f"- `{p}` (read by `{t}`)" for p, t in o["files_the_tools_read"].items()]
    L += ["", ("`check` fails when one of them is in the working tree and in no commit, or was added by "
          "a merge commit or beside other paths. It cannot do more: a decision on file is the owner's "
          "by the owner's word, given outside the repository."), ""]
    return "\n".join(L)


def outputs(root: Path = ROOT) -> dict[str, str]:
    a = build(root)
    return {RECORD: json.dumps(a, indent=1) + "\n", DOC: render(a)}


def check(root: Path = ROOT, out=print) -> int:
    if not in_clone(AUDITED_HEAD):
        out(f"w11 audit: commit {AUDITED_HEAD[:12]} is not in this clone; nothing is compared")
        return OK
    bad = [f"{rel} is not what the script writes (run build --write)"
           for rel, text in outputs(root).items()
           if not (root / rel).is_file() or (root / rel).read_text() != text]
    a = build(root)
    bad += (a["hosted_run"] or {}).get("problems", [])
    rows = owner_files(root)
    bad += owner_file_problems(rows)
    for r in rows:
        if r["tracked"]:
            out(f"w11 audit: note ({r['path']} is on file, added by {r['added_by'][:12]}, signature "
                f"`{r['signature']}`; no program shows that the owner wrote it)")
    for b in bad:
        out(f"w11 audit: FAIL ({b})")
    if not bad:
        out(f"w11 audit: ok (the commit audited is a closed head: {_yn(a['audited_head_is_a_closed_head'])}; "
            f"its hosted run: {(a['hosted_run'] or {}).get('verdict', 'not stored')}; owner decision "
            f"files on file: {sum(r['tracked'] for r in rows)})")
    return REFUSED if bad else OK


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    cmd = args[0] if args else "check"
    if cmd == "check":
        return check()
    if cmd == "build":
        for rel, text in outputs().items():
            if "--write" in args:
                (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
                (ROOT / rel).write_text(text)
                print(f"wrote {rel}")
        return OK
    if cmd == "capture-note" and len(args) == 2:
        if (ROOT / NOTE).exists():
            print(f"w11 audit: {NOTE} exists; it is not replaced")
            return REFUSED
        data = Path(args[1]).read_bytes()
        json.loads(data)
        (ROOT / NOTE).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / NOTE).write_bytes(data)
        print(f"wrote {NOTE} (SHA-256 {sha256(data)})")
        return OK
    if cmd == "observe":
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("w11 audit: no GITHUB_TOKEN/GH_TOKEN; nothing was queried and nothing is written")
            return BLOCKED
        _, _, ci = tools()
        ref = git("ls-remote", "origin", f"refs/heads/{BRANCH}").stdout.split()
        return observe(lambda p: ci.api(p, token), lambda i: ci.download_artifact(i, token),
                       ref[0] if ref else None)
    print(__doc__.split("\n\n")[0])
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
