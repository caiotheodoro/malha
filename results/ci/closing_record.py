"""Render the closing record of an integrated head from the receipts and the observation.

    uv run python results/ci/closing_record.py --check           # the archived wave-5 record
    uv run python results/ci/closing_record.py --wave w4 --check # the archived wave-4 record
    uv run python results/ci/closing_record.py --wave <new>      # write the record of a wave whose ref is HEAD

An integration report is part of the tree the receipts are about, so it defers its
validation outcome to a file under results/ci/ (docs/W4_INTEGRATION_REPORT.md to
W4_CLOSING.md, docs/W5_INTEGRATION_REPORT.md to W5_CLOSING.md). This script writes that
file. Every count, hash, version and run id in a record is read from a JSON file in
this directory or recomputed from git; none is typed here. The script sits under
results/ci/ and not under scripts/ because a receipt is about the tracked tree without
results/ci/ (D080, D090): a file added anywhere else would make the receipts stale.

The wave-4 record was written by the wave-5 lane `ci-receipt-close` from the receipts of
the wave-4 head, which were then in this directory. The wave-5 integration moved those
three files, unchanged, to results/ci/w4/ when it wrote the receipts of its own head
here; `--wave w4` renders from there, against the contents of the wave-4 commit, and
gives the same bytes as before the move.

Both records are archived (results/ci/receipt_index.py, results/ci/README.md). Each is
rendered against the contents of a named commit, never against HEAD, so `--check` gives
the same answer at every later head: the wave-5 record from byte copies of its five
files in results/ci/w5/, against the commit its receipts were run on. A record says what
was true of that commit's contents; it says nothing about the tree it is read in. An
archived record is checked and never rewritten: without `--check` the script refuses.
A later wave adds its own entry to WAVES with ref "HEAD" and its own header text.

It imports scripts/ci_validate.py for the content hash and the receipt rules and changes
nothing in it. `--check` is not a gate of `make validate`; `make ci-receipt-check-all` is
the gate, and the record repeats its output.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
W4_HEAD = "ea90a7094d9b4981d3ffcbb61bf4dd628ba92110"
# the commit the wave-5 receipts were run on; the pushed wave-5 head differs from it
# under results/ci/ only (results/ci/receipt_index.py recomputes that)
W5_RECEIPT_COMMIT = "7f03ebcfab18b065f997f6f8ed59137708de341d"
# wave -> (directory of its receipts, ref whose contents they should be about, output)
WAVES = {"w4": (HERE / "w4", W4_HEAD, HERE / "W4_CLOSING.md"),
         "w5": (HERE / "w5", W5_RECEIPT_COMMIT, HERE / "W5_CLOSING.md"),
         # wave 6: the receipts are the top-level slot and the record is about HEAD until
         # a later wave archives them (results/ci/README.md, rules for a later wave)
         "w6": (HERE, "HEAD", HERE / "W6_CLOSING.md")}
# a record whose ref is a commit is history: --check only
ARCHIVED = frozenset(w for w, (_, ref, _) in WAVES.items() if ref != "HEAD")

W6_HEAD = "771203d0e14e71ac3329ca29db19bd8dd5f75b2d"

spec = importlib.util.spec_from_file_location("ci_validate", ROOT / "scripts/ci_validate.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)

LABEL = {ci.RECEIPT: "local", ci.ACTIONS_RECEIPTS["extended"]: "hosted `fresh-clone`",
         ci.ACTIONS_RECEIPTS["full"]: "hosted `fresh-clone-tex`"}


def w6_source_sentence(ref: str) -> str:
    """Whether the tree the record is rendered on has the source of the wave-6 integrated
    head, computed with the layers of scripts/release_ordering.py (D107), never typed."""
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import release_ordering as ro
    finally:
        sys.path.pop(0)
    if not ro.has_commit(W6_HEAD):
        return ("The wave-6 integrated head is not in this clone, so whether the tree this "
                "file was rendered on has its source could not be computed.")
    layers = "`release/`, the two preflight files, the cross-gzip receipt and its note, " \
             f"`{ci.CI_DIR}/`"
    if ro.source_digest(ref) == ro.source_digest(W6_HEAD):
        return ("The tree this file was rendered on has the source of that head: the two "
                f"differ only in the layers of D107 ({layers}; the digest of the tree without "
                f"them is `{ro.source_digest(ref)}` at both). The receipts are therefore about "
                "that head's source with the layers rebuilt from it, not about the bytes of "
                "the wave-6 head itself.")
    return ("The tree this file was rendered on does NOT have the source of that head: a path "
            f"outside the layers of D107 ({layers}) differs. The receipts below are about "
            "this tree and say nothing of the wave-6 integrated head.")


def tests_of(r: dict) -> dict | None:
    return next((s.get("tests") for s in r["steps"] if s["step"] == "test"), None)


def check_output(src: Path, ref: str) -> tuple[int, str]:
    """What `ci_validate.py check --require-all` says, without the dirty-tree clause:
    the record is rendered before it is committed, and the gate itself is run after."""
    head = ci.content_tree_sha256(ref)
    lines, rc = [], 0
    for p in ci.RECEIPTS:
        f = src / Path(p).name
        if not f.is_file():
            rc = 1
            lines.append(f"MISSING {p}")
            continue
        problems = ci.receipt_problems(json.loads(f.read_text()), head)
        rc = rc or bool(problems)
        lines.append(f"{'NOT CURRENT/GREEN' if problems else 'ok'} {p}"
                     + "".join(f"\n  - {x}" for x in problems))
    return int(rc), "\n".join(lines)


def render(wave: str = "w5") -> str:
    src, ref, _ = WAVES[wave]
    head_content = ci.content_tree_sha256(ref)
    receipts = {p: json.loads((src / Path(p).name).read_text())
                for p in ci.RECEIPTS if (src / Path(p).name).is_file()}
    obs = json.loads((src / Path(ci.OBSERVATION).name).read_text())
    rc, verdicts = check_output(src, ref)
    commits = sorted({r["commit"] for r in receipts.values()})
    L: list[str] = []
    w = L.append
    if wave == "w4":
        w("# Wave-4 closing record")
        w("")
        w("Generated by `results/ci/closing_record.py` from the JSON files in this directory; "
          "`--check` re-renders it. No figure below is typed.")
        w("")
        w("`docs/W4_INTEGRATION_REPORT.md` defers the outcome of its closing run to this file. "
          "The wave-4 integrated head did not contain it, and the receipts committed there were "
          "about another tree; the wave-4 verifier listed both as blocking. This record and the "
          "receipts beside it were written afterwards by the wave-5 lane `ci-receipt-close`, not "
          "by the integration. The commits that add them change `results/ci/` only.")
        w("")
    elif wave == "w6":
        w("# Wave-6 closing record")
        w("")
        w("Generated by `results/ci/closing_record.py --wave w6` from the JSON files in this "
          "directory; `--check --wave w6` re-renders it. No figure below is typed.")
        w("")
        w("`docs/W6_INTEGRATION_REPORT.md` and `docs/DECISIONS.md` D120 defer the outcome of the "
          "closing run of `hillclimb/w6-integrated-malha` to this file. The wave-6 integrated "
          f"head (`{W6_HEAD}`) did not contain it: the wave-6 verifier found the suite red "
          "there in one test (the cross-gzip receipt named another commit than the indexes) "
          "and the head not closed under D107, and listed both as blocking. This record was "
          "written afterwards by the wave-7 lane `release-order-w6-closure`, not by the "
          f"integration. {w6_source_sentence(ref)} The records of the wave-4 and wave-5 heads "
          f"are archived (`{ci.CI_DIR}/README.md`).")
        w("")
    else:
        w("# Wave-5 closing record")
        w("")
        w("Generated by `results/ci/closing_record.py` from the JSON files in this directory; "
          "`--check` re-renders it. No figure below is typed.")
        w("")
        w("`docs/W5_INTEGRATION_REPORT.md` and `docs/DECISIONS.md` D109 defer the outcome of the "
          "closing run of `hillclimb/w5-integrated-malha` to this file. It was written by the "
          "wave-5 integration, in the commit that adds the receipts; that commit changes "
          f"`{ci.CI_DIR}/` only. The record of the wave-4 head is `W4_CLOSING.md`, and the "
          f"receipts it was rendered from are in `{ci.CI_DIR}/w4/`.")
        w("")
    w("## Verdict")
    w("")
    w(f"- Receipts present: {len(receipts)} of {len(ci.RECEIPTS)}.")
    w(f"- Commit the receipts were run on: {', '.join(f'`{c}`' for c in commits)}.")
    w(f"- Content hash of the tracked tree without `{ci.CI_DIR}/` at the commit this file "
      f"was rendered on: `{head_content}`.")
    w(f"- Every receipt green and about that content: **{'yes' if rc == 0 else 'no'}**.")
    w("")
    w("```")
    w(verdicts)
    w("```")
    w("")
    w("The gate is `make ci-receipt-check-all`; it also requires a clean working tree, "
      "which a file cannot say about itself.")
    w("")
    w("## Receipts")
    w("")
    w("| receipt | job | tier | platform | steps passed | tests collected | passed | failed "
      "or errored | skipped | tree clean before / after | frozen base |")
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for p, r in receipts.items():
        t = tests_of(r) or {}
        ok = sum(s["status"] == "passed" for s in r["steps"])
        fb = r["frozen_base"]
        w(f"| `{Path(p).name}` | {LABEL[p]} | {r['tier']} | {r['platform']} | "
          f"{ok} of {len(r['steps'])} | {t.get('collected')} | {t.get('passed')} | "
          f"{len(t.get('failed', [])) + len(t.get('errors', []))} | {len(t.get('skipped', []))} | "
          f"{str(r['tree_clean_before']).lower()} / {str(r['tree_clean_after']).lower()} | "
          f"`{fb['ref']}` at `{str(fb['commit'])[:12]}` |")
    w("")
    for p, r in receipts.items():
        w(f"### `{Path(p).name}` ({LABEL[p]})")
        w("")
        w(f"Content hash in the receipt: `{r['content_tree_sha256']}`. Tools: "
          + "; ".join(f"{k}: {v if v else 'absent'}" for k, v in r["tools"].items()) + ".")
        w("")
        w("| step | status | exit | seconds |")
        w("|---|---|---|---|")
        for s in r["steps"]:
            w(f"| `{s['step']}` | {s['status']} | "
              f"{'' if s['exit_code'] is None else s['exit_code']} | {s['seconds']} |")
        w("")
    w("## Hosted run")
    w("")
    w(f"Read through the GitHub REST API at {obs['observed_at_utc']} "
      f"(`{Path(ci.OBSERVATION).name}`).")
    w("")
    for b in obs.get("branches", []):
        w(f"- Branch `{b['branch']}`, remote head `{b['remote_head']}`: `{b['verdict']}`.")
        for run in b["runs_at_remote_head"]:
            w(f"  - Run {run['id']} ({run['event']}): {run['status']}, {run['conclusion']}. "
              f"{run['html_url']}")
            for j in run["jobs"]:
                done = sum(st["conclusion"] == "success" for st in j["steps"])
                w(f"    - Job `{j['name']}` on `{j['runner_os_label']}`: {j['conclusion']}, "
                  f"{done} of {len(j['steps'])} workflow steps succeeded.")
    for s in obs.get("actions_receipts", []):
        w(f"- Stored byte for byte: `{s['path']}` from run {s['run_id']}, artifact "
          f"`{s['artifact']}`, file SHA-256 `{s['sha256']}`.")
    for p in obs.get("actions_receipts_missing", []):
        w(f"- No receipt stored for `{p}`.")
    w("")
    w("## What this record does and does not show")
    w("")
    if wave == "w4":
        w("- The local receipt, when present, is one invocation of `scripts/ci_validate.py run --tier full` in "
          "a clone of the wave-4 head on a shared machine, with the frozen base named in the "
          "table. It is not the integrator's run: the wave-4 verifier's report says that run was "
          "terminated before it wrote a receipt.")
        w("- The two hosted receipts and the observation were committed while the local run was "
          f"still in progress. That commit changes `{ci.CI_DIR}/` only, which the content hash "
          "and the run's own clean-tree test both leave out; the local receipt names the commit "
          "it started on.")
        w("- When the table above has no local row, the local run had not finished when this "
          "file was rendered, and the verdict says no for that reason.")
        w("- The hosted jobs compare frozen paths with the base named in their rows, which is "
          "the workflow's default and not the previous integrated head. The local row names the "
          "base it used.")
        w("- A step is what its command checks and no more. `tectonic` is absent from both "
          "hosted machines (see the tools lines); no tier runs `make hf-fresh`, which reports "
          "the release indexes stale at a closed head by design (D098), nor "
          "`make seed521-design-check` or the overlay checks.")
        w("- The receipts are about file contents, not about a commit id. They hold at the "
          "commit that adds this file and at no later commit that changes a file outside "
          f"`{ci.CI_DIR}/`; `make ci-receipt-check-all` says which is the case where you read this.")
        w("- The workflow runs again on the commit that adds this file. That run is not fetched "
          "here; it validates the same contents outside this directory.")
        w("- Wave-3 verifier residual 2 (`make ci-receipt-check` red at the integrated head) is "
          "closed by this commit if and only if the verdict above is yes.")
    elif wave == "w6":
        fresh = src / "fresh_clone_run.json"
        if fresh.is_file():
            fr = json.loads(fresh.read_text())
            w("- The local receipt is the file one fresh-clone run wrote (D108; "
              "`fresh_clone_run.json`, commit `" + str(fr.get("commit"))[:12] + "`): a clone "
              "of that commit with history in an empty directory, bootstrapped there, validated "
              "there once. It is fresh in its files, not in its machine.")
        else:
            w("- No `fresh_clone_run.json` is beside the receipts: a local receipt, when "
              "present, is not shown to come from a fresh clone.")
        w("- When the table above has no row for a receipt, that run had not finished or had "
          "not been fetched when this file was rendered, and the verdict says no for that reason.")
        w("- A row whose verdict line above says `stale` is a receipt of an earlier closing run "
          "that is still in the slot (its commit is in the list above and its bytes are "
          f"archived under `{ci.CI_DIR}/w5/`). It is not a failed run of this head and not a "
          "run of this head at all; the verdict says no while one is there.")
        w("- Each row names the frozen base its run compared with (D111: the previous "
          "integrated head from `results/provenance/frozen_bases.json` unless a base was "
          "passed).")
        w("- A step is what its command checks and no more; the tools lines say which engines "
          "each machine had. The step tables above are the list of what ran; a check that is "
          "not a step there was not run by these receipts.")
        w("- The receipts are about file contents, not about a commit id. They hold at the "
          "commit that adds this file and at no later commit that changes a file outside "
          f"`{ci.CI_DIR}/`; `make ci-receipt-check-all` says which is the case where you read this.")
        w("- The workflow runs again on the commit that adds this file. That run is not fetched "
          "here; it validates the same contents outside this directory.")
    else:
        fresh = src / "fresh_clone_run.json"
        if fresh.is_file():
            fr = json.loads(fresh.read_text())
            w("- The local receipt is the file one fresh-clone run wrote (D108; "
              "`fresh_clone_run.json`, commit `" + str(fr.get("commit"))[:12] + "`): a clone "
              "of that commit with history in an empty directory, bootstrapped there, validated "
              "there once. It is fresh in its files, not in its machine.")
        else:
            w("- The local receipt, when present, is one invocation of "
              "`scripts/ci_validate.py run` in the integration's working tree, not in a fresh "
              "clone: no `fresh_clone_run.json` is beside it.")
        w("- When the table above has no row for a receipt, that run had not finished or had "
          "not been fetched when this file was rendered, and the verdict says no for that reason.")
        w("- The hosted jobs compare frozen paths with the base named in their rows, which is "
          "the workflow's default and not the previous integrated head. The local row names the "
          "base it used.")
        w("- A step is what its command checks and no more; the tools lines say which engines "
          "each machine had. No tier runs `make hf-fresh`, `make release-order`, "
          "`make writers-check`, `make seed521-design-check`, `make seed521-overlay-check` or "
          "the overlay checks.")
        w("- The receipts are about file contents, not about a commit id. They hold at the "
          "commit that adds this file and at no later commit that changes a file outside "
          f"`{ci.CI_DIR}/`; `make ci-receipt-check-all` says which is the case where you read this.")
        w("- The workflow runs again on the commit that adds this file. That run is not fetched "
          "here; it validates the same contents outside this directory.")
        w("- Wave-4 verifier blocking finding 1 (`make ci-receipt-check` red at the integrated "
          "head, local receipt absent) is closed at this head if and only if the verdict above "
          "is yes and all three receipts are present.")
    return "\n".join(L) + "\n"


def main() -> int:
    args = sys.argv[1:]
    wave = args[args.index("--wave") + 1] if "--wave" in args else "w5"
    if wave not in WAVES:
        print(f"closing record: no wave {wave!r}; known: {', '.join(sorted(WAVES))}")
        return 2
    out = WAVES[wave][2]
    with contextlib.redirect_stdout(io.StringIO()):
        text = render(wave)
    if "--check" in args:
        if not out.is_file() or out.read_text() != text:
            print(f"closing record: STALE ({out.relative_to(ROOT)} is not what the receipts render)")
            return 1
        print(f"closing record: ok ({out.relative_to(ROOT)} equals the rendering of the receipts)")
        return 0
    if wave in ARCHIVED:
        print(f"closing record: {out.relative_to(ROOT)} is archived and is not rewritten; "
              f"use --check (results/ci/README.md)")
        return 2
    out.write_text(text)
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
