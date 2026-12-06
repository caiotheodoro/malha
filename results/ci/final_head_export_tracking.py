"""Tracking of exact-final-head local-row exports and their transport evidence (D233).

    uv run python results/ci/final_head_export_tracking.py write
    uv run python results/ci/final_head_export_tracking.py check [--require-local]

The wave-16 verifier found that the exact-final-head local rows were still only in the
clone that ran them. This program does not recreate those rows: a row cannot be evidence
of a run merely because a later file says so. It tracks what can be recomputed now:

- the append-only tracked export store (`final_head_export.py`), with local and hosted
  rows counted separately and red rows counted rather than hidden;
- the content-addressed transport observations (`final_head_transport.py`), including
  rows with transport or verification problems;
- whether the exact local-row evidence needed for the verifier finding is present.

A hosted row is real hosted evidence, but it is not a local row. A tracking record that
says `open` is a correct negative result, not a failed rendering: `check` fails when the
committed record is stale or internally inconsistent. `--require-local` is the stricter
evidence gate and exits 2 while no consistent tracked bundle holds a local row.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name: str):
    key = f"_malha_final_head_export_tracking_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


fx = _load("final_head_export")
tr = _load("final_head_transport")

SCHEMA = "malha-final-head-export-tracking/1"
OUT_DIR = HERE / "final_head_export_tracking"
OK, RED, REFUSED = 0, 1, 2

# The exact head this lane is responsible for. Typing the pin here is like typing a
# final-head pin in final_head_evidence.py: every evidence fact below is recomputed,
# and the pin itself names no result. No local row is typed or reconstructed.
TRACKED_FINAL_HEADS = {
    "w16": {"branch": "hillclimb/w16-integrated-malha",
            "final_head": "b881778410975b6e172cf2c6d17b8ab668ac1cb4",
            "finding": "wave-16 verifier nonblocking finding 4"},
}

STATUS = {
    "tracked_local_rows_present": "a consistent tracked bundle holds at least one local row",
    "tracked_export_present_without_local_row": "a consistent tracked bundle exists, but every row in it is hosted or otherwise non-local",
    "inconsistent_tracked_export_present": "a tracked bundle names the head but is not consistent; its problems are kept",
    "transport_refs_present_without_tracked_local_row": "transport observations name the head, but no consistent tracked bundle holds a local row",
    "no_export_or_transport_evidence": "no tracked bundle or pinned transport ref names the head",
}


def dumps(x: dict) -> str:
    return json.dumps(x, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def bundle_fact(rel: str, repo: Path = ROOT) -> dict:
    data = (repo / rel).read_bytes()
    res = fx.verify(data, repo)
    rows = []
    bundle = None
    try:
        bundle = json.loads(data)
        rows = fx.parse_rows(bundle["rows_file"]["text"])
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    local = [r for r in rows if r.get("source") == "local"]
    hosted = [r for r in rows if r.get("source") == "hosted"]
    full = [r for r in rows if r.get("full")]
    block = bundle.get("junit") if isinstance(bundle, dict) else None
    return {"path": rel, "sha256": fx.sha256(data), "verification_state": res["state"],
            "verdict": res["verdict"], "rows": len(rows), "full_rows": len(full),
            "local_rows": len(local), "full_local_rows": sum(bool(r.get("full")) for r in local),
            "hosted_rows": len(hosted), "red_rows": sum(r.get("verdict") == "red" for r in rows),
            "junit_cases_exported": bool(isinstance(block, dict) and block.get("cases")),
            "problems": res["problems"]}


def tracked_bundles(commit: str, repo: Path = ROOT) -> list[dict]:
    prefix = f"{fx.ci.CI_DIR}/{fx.STORE}/{commit}/"
    return [bundle_fact(p, repo) for p in fx.stored_files(repo) if p.startswith(prefix)]


def transport_rows(commit: str, repo: Path = ROOT) -> tuple[list[dict], dict | None]:
    rows, latest = [], None
    observations = []
    for path in tr.pinned_files(repo):
        try:
            obs = json.loads(path.read_text())
        except ValueError:
            continue
        if not isinstance(obs, dict) or obs.get("schema") != tr.SCHEMA:
            continue
        observations.append((path, obs))
    observations.sort(key=tr.observation_key)
    for path, obs in observations:
        for row in obs.get("refs", []):
            if not isinstance(row, dict):
                continue
            if commit not in (row.get("commit_in_name"), row.get("bundle_commit")):
                continue
            rows.append({"observation": path.name, "observed_utc": obs.get("observed_utc"),
                         "ref": row.get("ref"), "object": row.get("object"),
                         "verification_state": row.get("verification_state"),
                         "verdict": row.get("verdict"),
                         "archived_in_tree": row.get("archived_in_tree"),
                         "problems": row.get("problems") or []})
    if observations:
        path, obs = observations[-1]
        latest = {"observation": path.name, "observed_utc": obs.get("observed_utc"),
                  "refs_for_final_head": sum(
                      isinstance(r, dict) and commit in (r.get("commit_in_name"), r.get("bundle_commit"))
                      for r in obs.get("refs", []))}
    return rows, latest


def classify(bundles: list[dict], refs: list[dict]) -> str:
    consistent = [b for b in bundles if b["verification_state"] == "consistent"]
    if any(b["local_rows"] for b in consistent):
        return "tracked_local_rows_present"
    if consistent:
        return "tracked_export_present_without_local_row"
    if bundles:
        return "inconsistent_tracked_export_present"
    if refs:
        return "transport_refs_present_without_tracked_local_row"
    return "no_export_or_transport_evidence"


def wave_fact(wave: str, pin: dict, repo: Path = ROOT) -> dict:
    commit = pin["final_head"]
    bundles = tracked_bundles(commit, repo)
    refs, latest = transport_rows(commit, repo)
    status = classify(bundles, refs)
    consistent = [b for b in bundles if b["verification_state"] == "consistent"]
    local_rows = sum(b["local_rows"] for b in consistent)
    red_rows = sum(b["red_rows"] for b in bundles) + sum(r["verdict"] == "red" for r in refs)
    problem_rows = sum(bool(b["problems"]) for b in bundles) + sum(bool(r["problems"]) for r in refs)
    return {"wave": wave, "branch": pin["branch"], "finding": pin["finding"],
            "final_head": commit,
            "final_head_in_clone": fx.in_clone(commit, repo),
            "tracked_store": {"bundles": bundles,
                              "consistent_bundles": len(consistent),
                              "local_rows_in_consistent_bundles": local_rows,
                              "hosted_rows_in_consistent_bundles": sum(b["hosted_rows"] for b in consistent)},
            "transport": {"pinned_rows_for_final_head": refs, "latest_observation": latest},
            "status": status, "status_meaning": STATUS[status],
            "verifier_finding_state": "closed" if local_rows else "open",
            "open_reason": None if local_rows else
                "no consistent tracked bundle holds a local row of the exact final head; "
                "the original clone-local row is not reconstructed",
            "red_rows_kept": red_rows, "rows_with_problems_kept": problem_rows,
            "boundary": "absence of an exported local row is not evidence that no local run occurred"}


def build(repo: Path = ROOT) -> dict:
    waves = [wave_fact(w, pin, repo) for w, pin in sorted(TRACKED_FINAL_HEADS.items())]
    return {"schema": SCHEMA,
            "what": "the current tracking view of exact-final-head local-row exports: derived "
                    "from the append-only tracked bundle store and content-addressed transport pins",
            "waves": waves,
            "summary": {"waves": len(waves),
                        "closed": sum(w["verifier_finding_state"] == "closed" for w in waves),
                        "open": sum(w["verifier_finding_state"] == "open" for w in waves),
                        "red_rows_kept": sum(w["red_rows_kept"] for w in waves),
                        "rows_with_problems_kept": sum(w["rows_with_problems_kept"] for w in waves)},
            "limits": [("A local row is a statement by whoever ran the suite; tracking it does not "
                        "show that the run took place."),
                       "A hosted row can be read again from the run it names, but it is not a local row.",
                       ("This record is a current view. The durable evidence is the append-only bundle "
                        "store and the content-addressed transport observations it names.")]}


def render(rec: dict) -> str:
    L = ["# Exact-final-head local-row export tracking", "",
         ("Generated by `results/ci/final_head_export_tracking.py write`; `check` re-renders it. "
          "No count below is typed."), "",
         "| wave | final head | status | verifier finding | local rows in consistent tracked bundles | hosted rows in consistent tracked bundles | pinned transport rows | red rows kept | problem rows kept |",
         "|---|---|---|---|---|---|---|---|---|"]
    for w in rec["waves"]:
        L.append(f"| `{w['wave']}` | `{w['final_head'][:12]}` | `{w['status']}` | "
                 f"**{w['verifier_finding_state']}** | "
                 f"{w['tracked_store']['local_rows_in_consistent_bundles']} | "
                 f"{w['tracked_store']['hosted_rows_in_consistent_bundles']} | "
                 f"{len(w['transport']['pinned_rows_for_final_head'])} | "
                 f"{w['red_rows_kept']} | {w['rows_with_problems_kept']} |")
    L += ["", "## Reading", ""]
    for w in rec["waves"]:
        L.append(f"- `{w['wave']}`: {w['status_meaning']}. {w['boundary']}.")
        if w["open_reason"]:
            L.append(f"  Open because {w['open_reason']}.")
    L += ["", ("A hosted row is not a local row. Red rows and rows with problems are counted "
                "here because they are kept in the underlying evidence, not because tracking "
                "makes them green."), ""]
    return "\n".join(L)


def paths(wave: str) -> tuple[Path, Path]:
    return OUT_DIR / f"{wave.upper()}_EXPORT_TRACKING.json", OUT_DIR / f"{wave.upper()}_EXPORT_TRACKING.md"


def write(repo: Path = ROOT, out=print) -> int:
    rec = build(repo)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for w in rec["waves"]:
        pj, pm = paths(w["wave"])
        one = {**rec, "waves": [w], "summary": {"waves": 1,
               "closed": int(w["verifier_finding_state"] == "closed"),
               "open": int(w["verifier_finding_state"] == "open"),
               "red_rows_kept": w["red_rows_kept"],
               "rows_with_problems_kept": w["rows_with_problems_kept"]}}
        pj.write_text(dumps(one))
        pm.write_text(render({**rec, "waves": [w]}))
        out(f"final head export tracking: wrote {pj.relative_to(repo).as_posix()} and "
            f"{pm.relative_to(repo).as_posix()} ({w['wave']}: {w['verifier_finding_state']})")
    return OK


def evidence_layer_problems(repo: Path = ROOT) -> list[str]:
    """Problems of the immutable evidence layers this tracking view reads."""
    bad = []
    for label, fn in (("tracked export store", fx.check), ("transport pins", tr.check)):
        lines: list[str] = []
        rc = fn(repo, out=lines.append)
        if rc != OK:
            first = next((x for x in lines if "PROBLEM" in x), lines[0] if lines else "no output")
            bad.append(f"the {label} check fails: {first}")
    return bad


def check(repo: Path = ROOT, require_local: bool = False, out=print) -> int:
    rec = build(repo)
    bad = evidence_layer_problems(repo)
    for w in rec["waves"]:
        pj, pm = paths(w["wave"])
        one = {**rec, "waves": [w], "summary": {"waves": 1,
               "closed": int(w["verifier_finding_state"] == "closed"),
               "open": int(w["verifier_finding_state"] == "open"),
               "red_rows_kept": w["red_rows_kept"],
               "rows_with_problems_kept": w["rows_with_problems_kept"]}}
        if not pj.is_file() or pj.read_text() != dumps(one):
            bad.append(f"{pj.relative_to(repo).as_posix()} is not the current tracking record")
        if not pm.is_file() or pm.read_text() != render({**rec, "waves": [w]}):
            bad.append(f"{pm.relative_to(repo).as_posix()} is not the current rendering")
        if not w["final_head_in_clone"]:
            bad.append(f"{w['wave']}: final head {w['final_head'][:12]} is not in this clone")
        state = w["verifier_finding_state"]
        out(f"final head export tracking {w['wave']}: {state.upper()} ({w['status_meaning']}; "
            f"{w['tracked_store']['local_rows_in_consistent_bundles']} local row(s) in consistent "
            "tracked bundles; red and problem rows are kept)")
        if require_local and state != "closed":
            bad.append(f"{w['wave']}: no consistent tracked bundle holds a local row of the exact final head")
    for p in bad:
        out(f"final head export tracking: PROBLEM ({p})")
    if not bad:
        out("final head export tracking: the committed tracking record is current; open evidence "
            "states are shown, not hidden")
    return REFUSED if bad else OK


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "check"
    if cmd == "write":
        return write()
    if cmd == "check":
        return check(require_local="--require-local" in args)
    print(__doc__.split("\n\n")[0])
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
