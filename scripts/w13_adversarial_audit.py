"""The wave-13 integrated head read against its verifier's report (D210, post hoc).

    GITHUB_TOKEN=... uv run python scripts/w13_adversarial_audit.py observe   # network, once; all or nothing
    uv run python scripts/w13_adversarial_audit.py build --write             # the record and its rendering
    uv run python scripts/w13_adversarial_audit.py check                     # write nothing; exit 1 on any failure

The verifier's verdict on AUDITED_HEAD is `ready`, with no blocking finding. This reads
what that verdict does not rest on. Each section is computed from git, from a committed
artifact, or from one stored answer of the Actions API.

1. The hosted run of the final head. The run is a success on its second attempt. The
   list of runs of a commit shows the last attempt only, so the programs that store a
   final head's run (results/ci/final_head_evidence.py, final_head_tests.py,
   receipt_index.py) read `run_attempt` and never an earlier attempt. `observe` stores
   every attempt of the run, the jobs of each, and every artifact with what its zip holds.
   The record says which attempt each job started in, which artifact names are held more
   than once, and which steps the API lists as unfinished in a job it calls a success.
   `check` refuses a stored final-push observation whose run was attempted more than once
   and has no such record.
2. The closing order and a generated record outside the layer. The census of
   scripts/revenue_field_decision_deepening.py read prose under results/ci/, which the
   order writes after the source is fixed: its record was stale at the closed head (the
   verifier, not blocking, 1). The section lists, from git, the prose files the order
   added after the record was built. The census no longer reads the layer; `check` fails
   if it does again. The same section reads the order of the receipts: each tracked receipt
   of the audited head names an earlier commit, and the paths changed between that commit
   and the audited head are listed (outside the layer, and programs).
3. The first screen of README.md said "is not cheaper" of a contrast whose field is
   `not_resolved` (the verifier, not blocking, 2). The sentence is held to the field by
   scripts/w12_adversarial_audit.py; this record shows the field and both sentences.
4. Check targets in no aggregate (the verifier, not blocking, 7). `make AGGREGATE` runs
   the targets typed in UNAGGREGATED; `check` fails when the Makefile target does not
   name each of them.
5. Probes: files that fit every rule a program recomputes and were written by no run.
   A local final-head bundle and a pool receipt are statements; the probes show how far
   a statement can be from a run and still read as consistent. They are not compared
   byte for byte: `check` fails when a probe the record calls refused is accepted now,
   and prints a probe that is refused now and was accepted when the record was built.

What is typed: AUDITED_HEAD, RUN_ID, UNAGGREGATED, the probes. Every count and reading
is read. Nothing is decided, adopted, tagged, uploaded or pushed; no program under
results/ci/ is changed, no entry of the log is edited, no registered reading moves.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D210"            # the lane's number; the integration may renumber
LANE = "adversarial-w13-closure-release-audit"
AUDITED_HEAD = "d1f32ae390174cd88bc20e8ccc47d1e0128515a8"
BRANCH = "hillclimb/w13-integrated-malha"
REPOSITORY = "caiotheodoro/malha"
RUN_ID = 47219036052         # the run of AUDITED_HEAD, as the verifier's report names it
OUT_DIR = "results/audit/w13_adversarial"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
HOSTED_DIR = f"{OUT_DIR}/hosted"
SCHEMA = "malha-w13-adversarial-audit/1"
OBS_SCHEMA = "malha-hosted-run-attempts/1"
LAYER = "results/ci"
DEEPENING = "results/revenue_field_deepening/deepening.json"
H5_SPLIT = "results/v22/h5_decomposition.json"
README = "README.md"
STALE_SENTENCE = "without the date-format class it is not cheaper (post hoc)"
AGGREGATE = "w13-unaggregated-checks"
# the check targets the verifier's report (not blocking, 7) found in no aggregate gate, and
# this lane's own
UNAGGREGATED = ("final-head-local-check", "final-head-export-rehearsal-check",
                "repro-pool-env-check", "repro-pool-controls",
                "fp-adjudication-absence-check", "revenue-field-deepening-check",
                "revenue-field-no-adoption", "w12-adversarial-audit-check",
                "w13-adversarial-audit-check")
RUN_KEYS = ("id", "event", "status", "conclusion", "head_branch", "head_sha", "run_attempt",
            "path", "created_at", "updated_at", "run_started_at")
JOB_KEYS = ("id", "name", "status", "conclusion", "run_attempt", "started_at", "completed_at")
STEP_KEYS = ("number", "name", "status", "conclusion")
ART_KEYS = ("id", "name", "expired", "created_at", "digest")
FINISHED = ("success", "skipped")


def git(*args: str, root: Path = ROOT) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout


def blob(commit: str, path: str, root: Path = ROOT) -> bytes | None:
    p = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=root, capture_output=True, check=False)
    return p.stdout if p.returncode == 0 else None


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_script(rel: str, root: Path = ROOT):
    key = "_w13_audit_" + re.sub(r"\W", "_", rel)
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, root / rel)
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


# --- 1. the hosted run of the final head ------------------------------------------------------

def obs_path(commit: str) -> str:
    return f"{HOSTED_DIR}/{commit}.json"


def _jobs(listing: dict) -> list[dict]:
    return [{**{k: j.get(k) for k in JOB_KEYS},
             "steps": [{k: s.get(k) for k in STEP_KEYS} for s in j.get("steps", [])]}
            for j in listing.get("jobs", [])]


def collect(api, download, now: str, commit: str = AUDITED_HEAD, run_id: int = RUN_ID) -> dict:
    """The observation. `api(path)` returns the JSON of one REST path, `download(id)` the zip
    of one artifact. Raises ValueError when the run is not of the commit."""
    base = f"/repos/{REPOSITORY}/actions/runs/{run_id}"
    run = api(base)
    if run.get("head_sha") != commit:
        raise ValueError(f"run {run_id} is of {run.get('head_sha')}, not of {commit}")
    attempts = []
    for n in range(1, int(run.get("run_attempt") or 1) + 1):
        a = api(f"{base}/attempts/{n}")
        attempts.append({**{k: a.get(k) for k in RUN_KEYS},
                         "jobs": _jobs(api(f"{base}/attempts/{n}/jobs?per_page=100"))})
    arts = []
    for a in api(f"{base}/artifacts?per_page=100").get("artifacts", []):
        row = {k: a.get(k) for k in ART_KEYS}
        if not a.get("expired"):
            data = download(a["id"])
            row["zip_sha256"] = sha256(data)
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                row["members"] = sorted(z.namelist())
                name = next((m for m in row["members"] if m.endswith("validation_receipt.json")), None)
                row["receipt"] = None
                if name:
                    raw = z.read(name)
                    r = json.loads(raw)
                    steps = r.get("steps", [])
                    row["receipt"] = {
                        "sha256": sha256(raw), "bytes": len(raw), "tier": r.get("tier"),
                        "commit": r.get("commit"), "content_tree_sha256": r.get("content_tree_sha256"),
                        "platform": r.get("platform"), "steps": len(steps),
                        "steps_passed": sum(s.get("status") == "passed" for s in steps),
                        "all_steps_passed": r.get("all_steps_passed"),
                        "failing_tests": len(r.get("failing_tests", [])),
                        "skipped_tests": len(r.get("skipped_tests", []))}
        arts.append(row)
    return {"schema": OBS_SCHEMA,
            "what": "one workflow run as the GitHub REST API returned it: every attempt, the jobs "
                    "of each attempt, the jobs the default listing gives, and every artifact with "
                    "the names in its zip; trimmed to the keys read here. No receipt is stored: "
                    "an artifact is named by the digest of its zip and of the receipt in it",
            "decision": DECISION, "repository": REPOSITORY, "branch": BRANCH, "commit": commit,
            "run_id": run_id, "observed_at_utc": now,
            "run": {k: run.get(k) for k in RUN_KEYS},
            "attempts": attempts,
            "jobs_default_listing": _jobs(api(f"{base}/jobs?per_page=100")),
            "artifacts": sorted(arts, key=lambda a: a["id"])}


def hosted_section(obs: dict) -> dict:
    out_attempts = []
    for a in obs["attempts"]:
        jobs = []
        for j in a["jobs"]:
            ran = bool(j["started_at"] and a["run_started_at"] and j["started_at"] >= a["run_started_at"])
            jobs.append({"name": j["name"], "conclusion": j["conclusion"], "started_at": j["started_at"],
                         "completed_at": j["completed_at"], "started_in_this_attempt": ran})
        out_attempts.append({"attempt": a["run_attempt"], "status": a["status"],
                             "conclusion": a["conclusion"], "run_started_at": a["run_started_at"],
                             "updated_at": a["updated_at"],
                             "jobs": sorted(jobs, key=lambda j: j["name"])})
    unfinished = [{"job": j["name"], "job_conclusion": j["conclusion"], "step": s["number"],
                   "status": s["status"], "conclusion": s["conclusion"]}
                  for j in obs["jobs_default_listing"] for s in j["steps"]
                  if s["conclusion"] not in FINISHED]
    by_name: dict[str, list[dict]] = {}
    for a in obs["artifacts"]:
        if a.get("expired"):
            continue
        made_in = max((x["run_attempt"] for x in obs["attempts"]
                       if x["run_started_at"] and a["created_at"] >= x["run_started_at"]), default=None)
        r = a.get("receipt")
        by_name.setdefault(a["name"], []).append({
            "id": a["id"], "created_at": a["created_at"], "created_during_attempt": made_in,
            "zip_digest": a["digest"], "digest_is_the_zip_downloaded": a["digest"] == "sha256:" + a["zip_sha256"],
            "holds_a_receipt": r is not None,
            **({"receipt_sha256": r["sha256"], "tier": r["tier"], "receipt_commit": r["commit"],
                "steps": r["steps"], "steps_passed": r["steps_passed"],
                "all_steps_passed": r["all_steps_passed"], "failing_tests": r["failing_tests"],
                "skipped_tests": r["skipped_tests"], "platform": r["platform"]} if r else {})})
    return {
        "observation": obs_path(obs["commit"]), "observed_at_utc": obs["observed_at_utc"],
        "commit": obs["commit"], "run_id": obs["run_id"],
        "run_as_listed": {k: obs["run"][k] for k in ("status", "conclusion", "run_attempt")},
        "attempts": out_attempts,
        "earlier_attempts_that_are_not_a_success":
            [a["run_attempt"] for a in obs["attempts"][:-1]
             if not (a["status"] == "completed" and a["conclusion"] == "success")],
        "jobs_of_the_last_attempt_that_did_not_start_in_it":
            sorted(j["name"] for j in out_attempts[-1]["jobs"] if not j["started_in_this_attempt"]),
        "steps_listed_unfinished_in_a_job_that_concluded": unfinished,
        "artifacts_by_name": dict(sorted(by_name.items())),
        "names_held_by_more_than_one_artifact": sorted(n for n, v in by_name.items() if len(v) > 1),
    }


def final_push_observations(root: Path = ROOT) -> list[str]:
    return [f for f in git("ls-files", "--", LAYER, root=root).split("\n")
            if f.endswith("/final_push_observation.json")]


def attempts_problems(root: Path = ROOT) -> list[str]:
    """A stored run of a final head that was attempted more than once needs its attempts."""
    bad = []
    for rel in final_push_observations(root):
        o = json.loads((root / rel).read_text())
        for r in o.get("runs", []):
            if isinstance(r.get("run_attempt"), int) and r["run_attempt"] > 1:
                p = root / obs_path(str(r.get("head_sha")))
                held = json.loads(p.read_text()) if p.is_file() else {}
                if held.get("run_id") != r.get("id") or len(held.get("attempts", [])) != r["run_attempt"]:
                    bad.append(f"{rel}: run {r.get('id')} of {str(r.get('head_sha'))[:12]} is attempt "
                               f"{r['run_attempt']} and {obs_path(str(r.get('head_sha')))} does not hold "
                               "every attempt of it: what an earlier attempt did is in no file")
    return bad


# --- 2. the closing order and a record outside the layer --------------------------------------

def closure_section(root: Path = ROOT) -> dict:
    dp = load_script("scripts/revenue_field_decision_deepening.py", root)
    built = git("log", "-1", "--format=%H", AUDITED_HEAD, "--", DEEPENING, root=root).strip()

    def layer_prose(commit: str) -> set[str]:
        return {f for f in git("ls-tree", "-r", "--name-only", commit, "--", LAYER, root=root).split("\n")
                if f.endswith(dp.PROSE_SUFFIXES)}
    added = sorted(layer_prose(AUDITED_HEAD) - layer_prose(built))
    old = json.loads(blob(AUDITED_HEAD, DEEPENING, root))["consequences"]["prose"]
    now = json.loads((root / DEEPENING).read_text())["consequences"]["prose"]
    return {
        "record": DEEPENING,
        "commit_that_last_wrote_the_record_before_the_audited_head": built,
        "prose_files_added_under_the_layer_after_it": added,
        "prose_suffixes": list(dp.PROSE_SUFFIXES),
        "not_read_at_the_audited_head": old.get("not_read"),
        "not_read_now": now.get("not_read"),
        # D205 (the dedicated lane, taken at the integration, D211) keeps `not_read` as it was
        # and states the layer as a prefix that is read and not counted
        "not_counted_prefix_at_the_audited_head": (old.get("not_counted") or {}).get("prefix"),
        "not_counted_prefix_now": (now.get("not_counted") or {}).get("prefix"),
        "receipt_order": receipt_order_section(root),
        "the_census_reads_the_layer_now": any(f.startswith(LAYER + "/") for f in dp._prose_files()),
        "what_this_does_not_hold": "a prose file a later commit adds outside the layer moves the count "
                                   "of files read as before; such a commit is source, and the order "
                                   "starts again after it",
    }


RECEIPTS = ("results/ci/validation_receipt.json", "results/ci/github_actions_receipt.json",
            "results/ci/github_actions_full_receipt.json")


def receipt_order_section(root: Path = ROOT) -> dict:
    """The tracked receipts of the audited head are of an earlier commit: the order commits
    them after the run they report. What they tested is the audited head only if nothing a
    test reads changed between the two. From git, at the audited head, so it does not move."""
    rows = []
    for rel in RECEIPTS:
        commit = json.loads(blob(AUDITED_HEAD, rel, root)).get("commit")
        known = isinstance(commit, str) and subprocess.run(
            ["git", "merge-base", "--is-ancestor", commit, AUDITED_HEAD], cwd=root,
            capture_output=True, check=False).returncode == 0
        changed = (git("diff", "--name-only", commit, AUDITED_HEAD, root=root).split() if known else None)
        rows.append({
            "receipt": rel, "commit_the_receipt_names": commit,
            "is_the_audited_head": commit == AUDITED_HEAD,
            "in_the_history_of_the_audited_head": known,
            "paths_changed_up_to_the_audited_head": changed,
            "outside_the_layer": None if changed is None else
            [f for f in changed if not f.startswith(LAYER + "/")],
            "programs_among_them": None if changed is None else
            [f for f in changed if f.endswith(".py")],
        })
    return {"receipts": rows,
            "what_this_does_not_hold": "a file under the layer that is not a program and that a "
                                       "test reads (a receipt, a ledger, a record) is among the paths "
                                       "changed; the suite at the audited head read other bytes of "
                                       "them than the receipted run did"}


# --- 3. the first screen of the README ---------------------------------------------------------

def h5_section(root: Path = ROOT) -> dict:
    w12 = load_script("scripts/w12_adversarial_audit.py", root)
    split = json.loads((root / H5_SPLIT).read_text())
    c = split["contrasts"]["without_surface_form_class"]
    fill = {"tp": split["groups"]["semantic"]["tp_b"], "n": split["groups"]["semantic"]["defects"]}
    readme = (root / README).read_text()
    old = (blob(AUDITED_HEAD, README, root) or b"").decode()
    return {
        "source": H5_SPLIT,
        "fields": {"contrasts.without_surface_form_class.decision": c["decision"],
                   "contrasts.without_surface_form_class.excludes_zero": c["excludes_zero"],
                   "contrasts.without_surface_form_class.point is below zero (against the agent)": c["point"] < 0},
        "sentence_at_the_audited_head": STALE_SENTENCE,
        "at_the_audited_head": STALE_SENTENCE in old,
        "in_the_readme_now": STALE_SENTENCE in readme,
        "sentence_held": w12.SCOPED.format(**fill),
        "held_sentence_in_the_readme_now": w12.SCOPED.format(**fill) in readme,
        "held_by": "scripts/w12_adversarial_audit.py (prose_problems)",
        "left_as_written": "CITATION.cff, .zenodo.json, paper/blog.md and paper/malha.tex say `is not cheaper` "
                           "of the same slice; the paper states the interval beside it. A change there "
                           "needs the PDFs, the arXiv manifest and the release metadata rebuilt",
    }


# --- 4. check targets in no aggregate -----------------------------------------------------------

def aggregate_prereqs(makefile: str) -> list[str] | None:
    m = re.search(rf"^{re.escape(AGGREGATE)}:((?:[^\n\\#]|\\\n)*)", makefile, re.MULTILINE)
    return None if m is None else m.group(1).replace("\\\n", " ").split()


def aggregate_problems(makefile: str) -> list[str]:
    got = aggregate_prereqs(makefile)
    if got is None:
        return [f"Makefile: no target `{AGGREGATE}`"]
    bad = [f"Makefile: `{AGGREGATE}` does not run `{t}`" for t in UNAGGREGATED if t not in got]
    bad += [f"Makefile: `{t}`, named by `{AGGREGATE}`, is not a target"
            for t in got if not re.search(rf"^{re.escape(t)}:", makefile, re.MULTILINE)]
    return bad


# --- 5. probes -----------------------------------------------------------------------------------

def _export_probes(root: Path) -> list[dict]:
    fx = load_script(f"{LAYER}/final_head_export.py", root)
    prog = f"{LAYER}/final_head_export.py verify"
    stored = fx.stored_files(root)
    if not stored:
        return []
    rel = stored[0]
    b = json.loads((root / rel).read_text())
    if not (isinstance(b.get("junit"), dict) and "cases" in b["junit"]):
        return []

    def run(x) -> str:
        return "accepted" if fx.verify(fx._dump(x), root)["state"] == "consistent" else "refused"
    out = []
    x = json.loads(json.dumps(b))
    x["junit"]["cases"] = sorted((c.partition("\t")[0] + "\t" + f"tests/test_no_such_file.py::test_{i}"
                                  for i, c in enumerate(x["junit"]["cases"])),
                                 key=lambda c: c.partition("\t")[::-2])
    x["junit"]["cases_sha256"] = fx.cases_sha256(x["junit"]["cases"])
    out.append({"id": "export_invented_ids", "kind": "forgery", "program": prog, "on": rel,
                "what": "every case id replaced by the id of a test no file holds, outcomes and counts "
                        "kept, cases re-hashed; verified without --collected", "outcome": run(x)})
    x = json.loads(json.dumps(b))
    x["junit"] = None
    out.append({"id": "export_no_case_list", "kind": "forgery", "program": prog, "on": rel,
                "what": "the case list removed: rows only", "outcome": run(x)})
    x = json.loads(json.dumps(b))
    x["junit"]["cases"][0] = "failed\t" + x["junit"]["cases"][0].partition("\t")[2]
    x["junit"]["cases_sha256"] = fx.cases_sha256(x["junit"]["cases"])
    out.append({"id": "export_one_case_failed", "kind": "control", "program": prog, "on": rel,
                "what": "one case turned failed, cases re-hashed (a control: the counts no longer fit "
                        "the row)", "outcome": run(x)})
    return out


def forged_pool_receipt(tracked: dict, commit: str, E) -> dict:
    """A receipt of a full reproduction, typed from the tracked refusal: the version the
    manifests name, a report in which every world matches, and a commit."""
    r = json.loads(json.dumps(tracked))
    obs = r["probe"]["observation"]
    obs["version"] = min({v for b in obs["manifest_builds"].values() for v in b})
    verdict = E.classify(obs, tuple(r["probe"]["noises"]))
    r["probe"].update(verdict=verdict, can_run=E.VERDICTS[verdict][0])
    report = {"worlds_regenerated": 1, "worlds_matching": 1, "all_selected_match": True, "mismatches": [],
              "covers_all_selected_slices_in_full": True, "tesseract_version": obs["version"]}
    r["pool_check"].update(called=True, exit_code=0, worlds_regenerated=1, worlds_matching=1, report=report)
    r.update(outcome="reproduced_full", reading=E.OUTCOMES["reproduced_full"], git_commit=commit)
    return r


def _pool_probes(root: Path) -> list[dict]:
    E = load_script("scripts/repro_pool_env.py", root)
    rel = "results/repro/pool_env/local_receipt.json"
    tracked = json.loads((root / rel).read_text())
    prog = "scripts/repro_pool_env.py check"

    def run(r) -> str:
        bad = E.receipt_problems(r, slot="local")
        bad += E.commit_problems(r, "local") if hasattr(E, "commit_problems") else []
        return "refused" if bad else "accepted"
    return [
        {"id": "pool_receipt_typed_no_commit", "kind": "forgery", "program": prog, "on": rel,
         "what": "the tracked refusal retyped as a full reproduction on the manifests' Tesseract, about a "
                 "commit no clone holds", "outcome": run(forged_pool_receipt(tracked, "0" * 40, E))},
        {"id": "pool_receipt_typed_real_commit", "kind": "forgery", "program": prog, "on": rel,
         "what": "the same retyped receipt about the audited head: no world was regenerated and every "
                 "field fits", "outcome": run(forged_pool_receipt(tracked, AUDITED_HEAD, E))},
    ]


def _fetch_probe(root: Path, obs: dict) -> list[dict]:
    fe = load_script(f"{LAYER}/final_head_evidence.py", root)
    pin = {"branch": obs["branch"], "final_head": obs["commit"], "run_id": obs["run_id"]}
    bad = fe.run_problems({**obs["run"], "jobs": obs["jobs_default_listing"]}, pin)
    return [{"id": "fetch_rules_on_the_stored_listing", "kind": "reading",
             "program": f"{LAYER}/final_head_evidence.py run_problems", "on": obs_path(obs["commit"]),
             "what": "the rules `fetch` applies to the pinned run, applied to the run and the jobs as the "
                     "default listing gave them when observed (a step with no conclusion is not a success)",
             "outcome": "refused" if bad else "accepted", "problems": len(bad)}]


def probes(root: Path = ROOT) -> list[dict]:
    obs = json.loads((root / obs_path(AUDITED_HEAD)).read_text())
    return _export_probes(root) + _pool_probes(root) + _fetch_probe(root, obs)


# --- the record ----------------------------------------------------------------------------------

def build(root: Path = ROOT) -> dict:
    if blob(AUDITED_HEAD, README, root) is None:
        raise SystemExit(f"w13 audit: {AUDITED_HEAD[:12]} is not in this clone")
    p = root / obs_path(AUDITED_HEAD)
    if not p.is_file():
        raise SystemExit(f"w13 audit: {obs_path(AUDITED_HEAD)} is absent; `observe` stores it")
    raw = p.read_bytes()
    obs = json.loads(raw)
    named = sorted(f.partition(":")[2] for f in subprocess.run(
        ["git", "grep", "-l", str(RUN_ID), AUDITED_HEAD, "--", LAYER, "docs"], cwd=root,
        capture_output=True, text=True, check=False).stdout.split())
    return {
        "schema": SCHEMA, "decision": DECISION, "lane": LANE, "status": "post_hoc",
        "audited_head": AUDITED_HEAD,
        "hosted_run_of_the_final_head": {
            **hosted_section(obs), "observation_sha256": sha256(raw),
            "files_of_the_audited_head_that_name_the_run": named},
        "closing_order_and_the_census": closure_section(root),
        "readme_first_screen": h5_section(root),
        "unaggregated_checks": {"aggregate_target": AGGREGATE, "targets": list(UNAGGREGATED),
                                "in_make_validate_or_a_tier": False},
        "probes": probes(root),
    }


def _yn(v) -> str:
    return "yes" if v else "no"


def _codes(xs) -> str:
    return ", ".join(f"`{x}`" for x in xs) or "none"


def _table_rows(rows: list[dict]) -> list[str]:
    L = [("| receipt | commit it names | the audited head | in its history | paths changed after | "
          "outside the layer | programs |"), "|---|---|---|---|---|---|---|"]
    for x in rows:
        ch = x["paths_changed_up_to_the_audited_head"]
        L.append(f"| `{x['receipt']}` | `{str(x['commit_the_receipt_names'])[:12]}` | "
                 f"{_yn(x['is_the_audited_head'])} | {_yn(x['in_the_history_of_the_audited_head'])} | "
                 f"{'not read' if ch is None else len(ch)} | "
                 f"{'not read' if ch is None else _codes(x['outside_the_layer'])} | "
                 f"{'not read' if ch is None else _codes(x['programs_among_them'])} |")
    return L


def render(rec: dict) -> str:
    h, c, r, u = (rec["hosted_run_of_the_final_head"], rec["closing_order_and_the_census"],
                  rec["readme_first_screen"], rec["unaggregated_checks"])
    L = [f"# The wave-13 integrated head: adversarial audit ({rec['decision']}, post hoc)", "",
         (f"Generated by `scripts/w13_adversarial_audit.py` from git, committed artifacts and `{h['observation']}`. "
         f"Audited head: `{rec['audited_head']}`. Nothing here is a registered reading."), "",
         "## 1. The hosted run of the final head", "",
         (f"Run {h['run_id']} of `{h['commit'][:12]}`, observed {h['observed_at_utc']} "
         f"(SHA-256 of the observation `{h['observation_sha256'][:16]}`). As the list of runs gives it: "
         f"{h['run_as_listed']['status']}, {h['run_as_listed']['conclusion']}, attempt "
         f"{h['run_as_listed']['run_attempt']}. Files of the audited head under `{LAYER}/` or `docs/` that "
         f"name the run: {_codes(h['files_of_the_audited_head_that_name_the_run'])}."), "",
         "| attempt | conclusion | started | job | job conclusion | job started | started in this attempt |",
         "|---|---|---|---|---|---|---|"]
    for a in h["attempts"]:
        for j in a["jobs"]:
            L.append(f"| {a['attempt']} | {a['conclusion']} | {a['run_started_at']} | `{j['name']}` | "
                     f"{j['conclusion']} | {j['started_at']} | {_yn(j['started_in_this_attempt'])} |")
    L += ["", (f"Earlier attempts that are not a success: "
              f"{', '.join(map(str, h['earlier_attempts_that_are_not_a_success'])) or 'none'}. "
              "Jobs of the last attempt that did not start in it (their result is the earlier attempt's): "
              f"{_codes(h['jobs_of_the_last_attempt_that_did_not_start_in_it'])}."), "",
          "| artifact name | id | created | during attempt | holds a receipt | tier | steps passed | digest is the zip |",
          "|---|---|---|---|---|---|---|---|"]
    for name, arts in h["artifacts_by_name"].items():
        for a in arts:
            L.append(f"| `{name}` | {a['id']} | {a['created_at']} | {a['created_during_attempt']} | "
                     f"{_yn(a['holds_a_receipt'])} | {a.get('tier', '')} | "
                     + (f"{a['steps_passed']} of {a['steps']}" if a["holds_a_receipt"] else "")
                     + f" | {_yn(a['digest_is_the_zip_downloaded'])} |")
    L += ["", (f"Names held by more than one unexpired artifact: {_codes(h['names_held_by_more_than_one_artifact'])}. "
              f"`{LAYER}/final_head_evidence.py` takes the first artifact the listing gives for a name."), ""]
    if h["steps_listed_unfinished_in_a_job_that_concluded"]:
        L += ["Steps the default listing gave without a finished conclusion:", "",
              "| job | job conclusion | step | status | conclusion |", "|---|---|---|---|---|"]
        L += [f"| `{s['job']}` | {s['job_conclusion']} | {s['step']} | {s['status']} | {s['conclusion']} |"
              for s in h["steps_listed_unfinished_in_a_job_that_concluded"]]
    else:
        L += ["No step of the default listing lacked a finished conclusion."]
    L += ["", "## 2. The closing order and the revenue-field census", "",
          (f"`{c['record']}` was last written before the audited head by "
          f"`{c['commit_that_last_wrote_the_record_before_the_audited_head'][:12]}`. Prose files (suffixes "
          f"{_codes(c['prose_suffixes'])}) added under `{LAYER}/` after it, up to the audited head: "
          f"{_codes(c['prose_files_added_under_the_layer_after_it'])}."), "",
          f"- not read by the census at the audited head: {_codes(c['not_read_at_the_audited_head'])}",
          f"- not read now: {_codes(c['not_read_now'])}",
          (f"- prefix read and not counted at the audited head: `{c['not_counted_prefix_at_the_audited_head']}`; "
           f"now: `{c['not_counted_prefix_now']}`"),
          f"- the census reads the layer now: {_yn(c['the_census_reads_the_layer_now'])}",
          f"- not held: {c['what_this_does_not_hold']}", "",
          "The tracked receipts of the audited head, and what changed after the commit each names:", ""]
    L += _table_rows(c["receipt_order"]["receipts"])
    L += ["", f"Not held: {c['receipt_order']['what_this_does_not_hold']}.", "",
          "## 3. The first screen of the README, the slice without the date-format class", "",
          f"Fields of `{r['source']}`:", ""]
    L += [f"- `{k}`: {v}" for k, v in r["fields"].items()]
    L += ["", (f"- at the audited head ({'present' if r['at_the_audited_head'] else 'absent'}; in the README now: "
              f"{_yn(r['in_the_readme_now'])}): \"{r['sentence_at_the_audited_head']}\""),
          (f"- held now by `{r['held_by']}` (in the README now: {_yn(r['held_sentence_in_the_readme_now'])}): "
          f"\"{r['sentence_held']}\""), "", f"Left as written: {r['left_as_written']}.", "",
          "## 4. Check targets in no aggregate", "",
          (f"`make {u['aggregate_target']}` runs: {_codes(u['targets'])}. In `make validate` or a tier: "
          f"{_yn(u['in_make_validate_or_a_tier'])}."), "",
          "## 5. Probes", "",
          ("A forgery is a file written by no run. `accepted` means the program named found nothing to refuse; "
          "it does not mean the program claims a run took place. A control must be refused. A reading is the "
          "program's answer on a stored file."), "",
          "| probe | kind | program | on | what | outcome |", "|---|---|---|---|---|---|"]
    L += [f"| `{p['id']}` | {p['kind']} | `{p['program']}` | `{p['on']}` | {p['what']} | {p['outcome']}"
          + (f" ({p['problems']} rule(s))" if "problems" in p else "") + " |" for p in rec["probes"]]
    return "\n".join(L) + "\n"


def probe_problems(recorded: list[dict], now: list[dict]) -> tuple[list[str], list[str]]:
    """(failures, notes). Tolerant on purpose: a later lane may close a probe."""
    bad, notes = [], []
    was = {p["id"]: p for p in recorded}
    for p in now:
        old = was.pop(p["id"], None)
        if old is None:
            bad.append(f"probe `{p['id']}` is not in the record")
        elif p["kind"] == "control" and p["outcome"] != "refused":
            bad.append(f"control `{p['id']}` is accepted")
        elif old["outcome"] == "refused" and p["outcome"] == "accepted" and p["kind"] != "reading":
            bad.append(f"probe `{p['id']}` was refused when the record was built and is accepted now")
        elif old["outcome"] != p["outcome"] or old.get("problems") != p.get("problems"):
            notes.append(f"probe `{p['id']}`: {old['outcome']} in the record, {p['outcome']} now; rebuild "
                         "the record to state it")
    bad += [f"probe `{i}` of the record is not run now" for i in was]
    return bad, notes


def _strip(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if k != "probes"}


def check(root: Path = ROOT) -> tuple[list[str], list[str]]:
    rp, dp = root / RECORD, root / DOC
    if not rp.is_file() or not dp.is_file():
        return [f"{RECORD} or {DOC} is absent"], []
    bad: list[str] = []
    rec = json.loads(rp.read_text())
    now = build(root)
    if _strip(rec) != _strip(now):
        keys = sorted(k for k in _strip(now) if rec.get(k) != now[k])
        bad.append(f"{RECORD} is not what the script builds now (sections: {', '.join(keys)})")
    if dp.read_text() != render(rec):
        bad.append(f"{DOC} is not the rendering of {RECORD}")
    pb, notes = probe_problems(rec.get("probes", []), now["probes"])
    bad += pb + attempts_problems(root) + aggregate_problems((root / "Makefile").read_text())
    if now["closing_order_and_the_census"]["the_census_reads_the_layer_now"]:
        bad.append(f"scripts/revenue_field_decision_deepening.py reads prose under {LAYER}/ again: its record "
                   "is stale at every head the closing order closes")
    if now["readme_first_screen"]["in_the_readme_now"]:
        bad.append(f"{README}: says `{STALE_SENTENCE}`; the field is `not_resolved`")
    obs = json.loads((root / obs_path(AUDITED_HEAD)).read_text())
    if obs.get("commit") != AUDITED_HEAD or obs.get("run_id") != RUN_ID or obs.get("schema") != OBS_SCHEMA:
        bad.append(f"{obs_path(AUDITED_HEAD)} is not an observation of run {RUN_ID} of the audited head")
    return bad, notes


def observe(root: Path = ROOT) -> int:
    dest = root / obs_path(AUDITED_HEAD)
    if dest.exists():
        print(f"w13 adversarial audit: {obs_path(AUDITED_HEAD)} exists; an observation is made once",
              file=sys.stderr)
        return 2
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("w13 adversarial audit: GITHUB_TOKEN is not set; nothing read, nothing written", file=sys.stderr)
        return 2

    def get(url: str) -> bytes:
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                                   "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=120) as f:
            return f.read()

    def api(path: str) -> dict:
        return json.loads(get("https://api.github.com" + path))

    class _Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):      # the token is not sent to the storage host
            return None

    def download(aid: int) -> bytes:
        url = f"https://api.github.com/repos/{REPOSITORY}/actions/artifacts/{aid}/zip"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.build_opener(_Stay).open(req, timeout=120) as f:
                return f.read()
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307) or not e.headers.get("Location"):
                raise
            with urllib.request.urlopen(e.headers["Location"], timeout=300) as f:
                return f.read()
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    obs = collect(api, download, now)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(obs, indent=1, ensure_ascii=False) + "\n")
    print(f"w13 adversarial audit: wrote {obs_path(AUDITED_HEAD)}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("observe")
    b = sub.add_parser("build")
    b.add_argument("--write", action="store_true")
    sub.add_parser("check")
    a = ap.parse_args(argv)
    if a.cmd == "observe":
        return observe()
    if a.cmd == "build":
        rec = build()
        if a.write:
            (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
            (ROOT / RECORD).write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
            (ROOT / DOC).write_text(render(rec))
            print(f"w13 adversarial audit: wrote {RECORD}, {DOC}")
        else:
            print(render(rec), end="")
        return 0
    bad, notes = check()
    for n in notes:
        print(f"w13 adversarial audit: note: {n}")
    for x in bad:
        print(f"w13 adversarial audit: {x}", file=sys.stderr)
    if bad:
        return 1
    print(f"w13 adversarial audit ({DECISION}): ok: the record is current, every attempt of a re-run final-head "
          "run is stored, the census does not read the layer, the README says the field, the aggregate names "
          "its targets, no refused probe is accepted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
