"""Do the committed Hugging Face release files agree with each other, what does each
planned command need, and may this machine start the upload? (D140)

Four things are committed about the v2.2 folder, by four commands, at four moments:
the index (`release/hf-v2.2`, `release/v22-exploratory`), the upload plan with the
observation of the remote beside it, the cross-gzip receipt and the offline-proof
receipt. Each has a check of its own. None of those checks reads another file of the
four, so a head can pass all of them while the files describe different releases.
This script reads them together. It builds nothing, contacts nothing and has no
upload code: it does not start the pinned CLI and does not call the builder's
`upload` or `publish`.

    uv run python scripts/hf_readiness.py check     # the rows; exit 0, 1 stale, 2 fails
    uv run python scripts/hf_readiness.py commands  # each planned command and what it needs
    uv run python scripts/hf_readiness.py attacks   # stale-release mutations; every one must be seen
    uv run python scripts/hf_readiness.py gate      # go / no-go for this machine; exit 0, 2 or 3

A row is `holds`, `lagging`, `stale`, `fails` or `not_checked`.

  - `fails`: two committed files cannot both be true (the plan quotes a manifest
    that is not the committed one, a receipt measured at the index's commit gives
    another digest, a planned command writes outside the plan's target, ...).
  - `stale`: a file is about another commit or another builder than the tree has;
    the row names the command that writes it again.
  - `lagging`: only the package section of the offline-proof receipt can have it.
    Until D155 that receipt was a source path under D107, so it was part of the
    commit the index names and could not have been measured from it: every
    closed head carried this row. Since D155 the receipt and its note are a
    layer of the closing order (step 3b, `make hf-offline-proof`, after the
    cross-gzip receipt), `make release-order` does not call a head closed while
    the section is about another commit than the index's, and the row is
    `lagging` only between `make release-refresh` and that step. It reads
    `lagging` when its commit is an ancestor of the index's and the two builder
    scripts are the same blobs at both; what it measured (two builds agree, the
    audit passes) is then about the same builder and an earlier tree. The row
    says how far it lags (D146): `minimal` when no source path differs between
    the two commits (the receipt and its note are no longer source), otherwise
    how many source paths moved and whether the audited folder had the contents
    the index names. The verdict of this script still accepts the row; the
    closing order is what refuses it.
  - `not_checked`: git could not answer (a clone without the commit).

`gate` adds what only a machine can say: `make release-closure-check` passes, the
folder built from the index's commit passes the independent audit and equals the
index, and a Hugging Face credential already exists. It never asks for one, never
logs in and reads no token value. Exit 0: ready, a credential is present. Exit 3:
ready, none present (the exit code `make hf-publish` gives for the same reason).
Exit 2: not ready; a credential does not change that.

`attacks` lists attacks and controls (D146). An attack starts from the committed
files and must be refused by its row. A control starts from a state it sets up
itself, in which its row has another status than the one the control ends in
(`stale` for the first control, which the verdict refuses; `lagging` for the
second, which it accepts), removes the cause, and must be accepted; its row
therefore moves whatever the committed files say. An attack on what git says about the proof's
commit first puts the proof at another commit than the index's, so it is seen
both when the committed receipt lags and when it was measured from the index's
commit.

Limits. The command check is a grammar written here from the plan the builder
writes today: it shows the commands stay inside the plan's target, not that the hub
accepts them. The credential scope of a command is what the command does to which
repository; whether a given token has that scope is known to the hub only. The
attack list is the one written here.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hf_artifacts as hf

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-hf-readiness/1"
DECISION = "D140"
ATTACKS_DECISION = "D146"
HF_INDEX = "release/hf-v2.2"
GH_INDEX = "release/v22-exploratory"
CROSS_GZIP = "results/release/hf_cross_gzip.json"
OFFLINE_PROOF = "results/release/hf_offline_proof.json"
OFFLINE_PROOF_NOTE = "docs/HF_OFFLINE_PROOF.md"
# what `make hf-offline-proof` writes: the `offline_proof` layer of D107 since D155, so
# these are not source paths and a lag is counted without them
PROOF_OUTPUT = (OFFLINE_PROOF, OFFLINE_PROOF_NOTE)
BUILT_DIR = "dist/hf/malha-v2.2"  # HF_OUT of the Makefile
BUILD_BUILDERS = ("scripts/build_release.py", "scripts/build_hf_artifacts.py")
JSON_FILES = (f"{HF_INDEX}/MANIFEST.json", f"{HF_INDEX}/VERSIONS.json", f"{HF_INDEX}/UPLOAD_PLAN.json",
              f"{HF_INDEX}/REMOTE_STATE.json", f"{HF_INDEX}/BUILDINFO.json", f"{HF_INDEX}/{hf.RECEIPT}",
              f"{GH_INDEX}/RELEASE.json", f"{GH_INDEX}/BUILDINFO.json", CROSS_GZIP, OFFLINE_PROOF)
RAW_FILES = (f"{HF_INDEX}/SHA256SUMS", f"{HF_INDEX}/README.md", f"{HF_INDEX}/UPLOAD_PLAN.md")
STATUSES = ("holds", "lagging", "stale", "fails", "not_checked")
EXIT = {"consistent": 0, "stale": 1, "fails": 2}
GATE_EXIT = {"ready": 0, "not_ready": 2, "ready_no_credential": 3}
TOKEN_SHAPE = re.compile(r"\bhf_[A-Za-z0-9]{16,}\b")
PINNED = re.compile(r"^huggingface_hub==\d+(\.\d+)+$")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ reading
def load(root: Path = ROOT) -> dict:
    """The committed files this script reads, as bytes; an absent file is None."""
    out = {}
    for rel in JSON_FILES + RAW_FILES:
        p = root / rel
        out[rel] = p.read_bytes() if p.is_file() else None
    seen = set(BUILD_BUILDERS)
    for rel in (CROSS_GZIP, OFFLINE_PROOF):
        try:
            seen |= set(json.loads(out[rel] or b"{}").get("builders_sha256") or {})
        except ValueError:
            pass
    for rel in sorted(seen):
        p = root / rel
        out[rel] = p.read_bytes() if p.is_file() else None
    return out


def js(files: dict, rel: str):
    try:
        return json.loads(files[rel]) if files.get(rel) is not None else None
    except ValueError:
        return None


def _git(repo: Path, *args: str) -> str | None:
    r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def git_facts(repo: Path, proof_commit: str | None, source_commit: str | None) -> dict:
    """What git says about the offline proof's commit P and the index's commit S."""
    if not (proof_commit and source_commit):
        return {"known": False}
    if any(_git(repo, "cat-file", "-e", f"{c}^{{commit}}") is None for c in (proof_commit, source_commit)):
        return {"known": False}
    anc = subprocess.run(["git", "merge-base", "--is-ancestor", proof_commit, source_commit],
                         cwd=repo, capture_output=True, check=False).returncode == 0
    moved = [b for b in BUILD_BUILDERS
             if _git(repo, "rev-parse", f"{proof_commit}:{b}") != _git(repo, "rev-parse", f"{source_commit}:{b}")]
    return {"known": True, "proof_commit_is_ancestor_of_source": anc,
            "builders_that_differ_between_them": moved,
            "commits_between": _git(repo, "rev-list", "--count", f"{proof_commit}..{source_commit}"),
            "source_paths_that_differ_between_them": source_paths_moved(repo, proof_commit, source_commit)}


def source_paths_moved(repo: Path, a: str, b: str) -> list[str] | None:
    """The source paths (D107: the paths in no layer) whose blob differs between two commits;
    None when git cannot say."""
    import release_ordering as ro
    out = _git(repo, "-c", "core.quotepath=off", "diff", "--name-only", "--no-renames", a, b)
    if out is None:
        return None
    return sorted(p for p in out.splitlines() if p and ro.layer_of(p) is None)


def lag(files: dict, facts: dict | None) -> dict:
    """How far the package section is behind the index, for a `lagging` row. `minimal`: no
    source path differs between the two commits (what the measurement writes is a layer
    since D155 and is taken out either way). `folder_contents_equal`: the folder
    that was audited and the folder the index names have one commit-invariant digest."""
    pk = (js(files, OFFLINE_PROOF) or {}).get("package") or {}
    man = js(files, f"{HF_INDEX}/MANIFEST.json") or {}
    moved = (facts or {}).get("source_paths_that_differ_between_them")
    other = None if moved is None else sorted(set(moved) - set(PROOF_OUTPUT))
    a, b = pk.get("commit_invariant_sha256"), man.get("commit_invariant_sha256")
    return {"commits": (facts or {}).get("commits_between"),
            "kind": "not_measured" if other is None else "minimal" if not other else "source_moved",
            "n_source_paths_moved": None if moved is None else len(moved),
            "n_other_than_the_proofs_own_output": None if other is None else len(other),
            "first_other_paths": None if other is None else other[:5],
            "folder_contents_equal": None if not (a and b) else a == b}


def _lag_text(g: dict) -> str:
    if g["kind"] == "not_measured":
        how = "which source paths moved between them was not read"
    elif g["kind"] == "minimal":
        how = ("lag minimal: no source path differs between the two commits (what `make hf-offline-proof` "
               "writes, " + ", ".join(PROOF_OUTPUT) + ", is a layer of the closing order and not source)")
    else:
        how = (f"lag not minimal: {g['n_other_than_the_proofs_own_output']} source paths other than the receipt "
               f"and its note differ between them (first: {', '.join(g['first_other_paths'])})")
    same = {True: "the audited folder and the index's have one commit-invariant digest",
            False: "the audited folder is not the folder the index names (another commit-invariant digest)",
            None: "the two commit-invariant digests could not be compared"}[g["folder_contents_equal"]]
    return f"{how}; {same}"


# ------------------------------------------------------------------ rows
def _row(rows: list, rid: str, about: str, what: str, status: str, detail: str = "", renew: str | None = None):
    assert status in STATUSES
    rows.append({"id": rid, "about": about, "what": what, "status": status, "detail": detail,
                 "renew": renew if status in ("stale", "not_checked") else None})


def _first(pairs) -> str:
    """The first of (ok, text) that is not ok, or ''."""
    return next((t for ok, t in pairs if not ok), "")


def index_rows(files: dict, rows: list) -> str | None:
    m, v, p = (js(files, f"{HF_INDEX}/{n}") for n in ("MANIFEST.json", "VERSIONS.json", "UPLOAD_PLAN.json"))
    rel, state = js(files, f"{GH_INDEX}/RELEASE.json"), js(files, f"{HF_INDEX}/REMOTE_STATE.json")
    sums, receipt = files.get(f"{HF_INDEX}/SHA256SUMS"), js(files, f"{HF_INDEX}/{hf.RECEIPT}")
    if not all(isinstance(x, dict) for x in (m, v, p, rel)) or sums is None:
        _row(rows, "index_readable", "index", "both indexes and the plan are present and are JSON", "fails",
             "a file of the index is absent or unreadable")
        return None
    src = (m.get("source") or {}).get("commit")
    cur = [x for x in v.get("versions") or [] if x.get("state") == "current"]
    named = {"MANIFEST.json": src, "VERSIONS.json": cur[0].get("source_commit") if len(cur) == 1 else None,
             "UPLOAD_PLAN.json": p.get("source_commit"),
             f"{GH_INDEX}/RELEASE.json": (rel.get("source") or {}).get("commit")}
    one = len(set(named.values())) == 1 and bool(src)
    _row(rows, "index_commits", "index", "the manifest, the version table, the plan and the GitHub release index "
         "name one source commit", "holds" if one else "fails",
         "" if one else "; ".join(f"{k}: {str(c)[:12]}" for k, c in named.items()))
    man = files[f"{HF_INDEX}/MANIFEST.json"]
    bad = _first([(p.get("manifest_sha256") == sha256(man), "the plan quotes another MANIFEST.json"),
                  (p.get("sha256sums_sha256") == sha256(sums), "the plan quotes another SHA256SUMS")])
    _row(rows, "plan_digests", "plan", "the plan quotes the committed MANIFEST.json and SHA256SUMS",
         "fails" if bad else "holds", bad)
    lines = {}
    for ln in sums.decode().splitlines():
        digest, _, name = ln.partition("  ")
        lines[name] = digest
    n_local = (p.get("local") or {}).get("n_files")
    bad = _first(
        [(lines.get(n) == sha256(files[f"{HF_INDEX}/{n}"] or b""), f"SHA256SUMS has another digest for {n}")
         for n in hf.ROOT_FILES if n != "SHA256SUMS"]
        + [(len(lines) + 1 == n_local == (m.get("totals") or {}).get("n_files"),
            "SHA256SUMS, the plan and the manifest count different numbers of files")])
    _row(rows, "sums_cover_index", "index", "SHA256SUMS carries the committed root files and the file count "
         "the plan and the manifest give", "fails" if bad else "holds", bad)
    md = files.get(f"{HF_INDEX}/UPLOAD_PLAN.md")
    try:
        same = md is not None and md.decode() == hf.render_plan(p)
    except (KeyError, TypeError, AttributeError):
        same = False
    _row(rows, "plan_rendering", "plan", "UPLOAD_PLAN.md is what UPLOAD_PLAN.json renders to",
         "holds" if same else "fails", "" if same else "the page a person reads is not the plan the gate reads")
    r = p.get("remote") or {}
    if p.get("remote_observed"):
        bad = _first([(isinstance(state, dict), "REMOTE_STATE.json is absent"),
                      ((state or {}).get("sha") == r.get("sha"), "the listing and the plan name different remote heads"),
                      ((state or {}).get("observed_at") == r.get("observed_at"), "the listing and the plan are of different moments"),
                      (len((state or {}).get("paths") or []) == (state or {}).get("n_files") == r.get("n_files"),
                       "the listing does not hold the number of paths the plan counted")])
        _row(rows, "remote_state_is_the_plans", "plan", "REMOTE_STATE.json is the observation the plan was made from",
             "fails" if bad else "holds", bad)
    else:
        _row(rows, "remote_state_is_the_plans", "plan", "REMOTE_STATE.json is the observation the plan was made from",
             "stale", "the plan read no remote (--offline)", "make hf-plan")
    done = p.get("uploaded") or p.get("mode") != "dry-run"
    backed = isinstance(receipt, dict) and receipt.get("uploaded") is True \
        and receipt.get("manifest_sha256") == sha256(man)
    bad = _first([(not done or backed, "the plan says an upload happened and no receipt for the committed manifest says so"),
                  (receipt is None or backed, f"{hf.RECEIPT} is not about the committed MANIFEST.json")])
    _row(rows, "upload_claim_is_backed", "plan", "the plan is a dry run, or an upload receipt for this manifest is committed",
         "fails" if bad else "holds", bad)
    return src if one else None


def cross_gzip_rows(files: dict, src: str | None, rows: list) -> None:
    cg, m = js(files, CROSS_GZIP), js(files, f"{HF_INDEX}/MANIFEST.json")
    renew = "make hf-cross-gzip"
    if not isinstance(cg, dict):
        _row(rows, "cross_gzip_commit", "cross_gzip", "the cross-gzip receipt was measured from the index's commit",
             "stale", "no receipt", renew)
        return
    s = cg.get("summary") or {}
    builds = cg.get("builds") or []
    own = [b for b in builds if b.get("verify_problems") or not b.get("tar_sha256_equal_to_reference")
           or not b.get("commit_invariant_equal_to_reference") or b.get("release_json_fields_differing") and
           not set(b["release_json_fields_differing"]) <= set(cg.get("release_gzip_fields_allowed") or [])]
    bad = _first([(bool(builds) and s.get("n_builds") == len(builds), "the summary counts other builds than the receipt lists"),
                  (not own and s.get("n_rows_not_holding") == 0 and s.get("statement_holds_on_every_build") is True,
                   "a build of the receipt does not hold: " + ", ".join(str(b.get("name")) for b in own))])
    _row(rows, "cross_gzip_holds", "cross_gzip", "every build of the receipt holds, by the fields of each build",
         "fails" if bad else "holds", bad)
    cur = {k: sha256(files[k]) if files.get(k) is not None else None for k in cg.get("builders_sha256") or {}}
    moved = sorted(k for k, h in (cg.get("builders_sha256") or {}).items() if cur[k] != h)
    _row(rows, "cross_gzip_builders", "cross_gzip", "the receipt names the builder scripts of this tree",
         "stale" if moved or not cur else "holds", ", ".join(moved), renew)
    at = (cg.get("source") or {}).get("commit")
    if src is None or at != src:
        _row(rows, "cross_gzip_commit", "cross_gzip", "the cross-gzip receipt was measured from the index's commit",
             "stale", f"receipt {str(at)[:12]}, index {str(src)[:12]}", renew)
        return
    _row(rows, "cross_gzip_commit", "cross_gzip", "the cross-gzip receipt was measured from the index's commit", "holds")
    cd, rel = cg.get("commit_determined") or {}, m.get("release") or {}
    prefix = rel.get("path") or ""
    tars = {prefix + b["archive"]: b.get("tar_sha256") for b in rel.get("bundles") or []}
    got = cd.get("tar_sha256") or {}
    bad = _first([(cd.get("commit_invariant_sha256") == m.get("commit_invariant_sha256"),
                   "the commit-invariant digest of the receipt is not the manifest's"),
                  ((cg.get("source") or {}).get("tree") == (m.get("source") or {}).get("tree"),
                   "the receipt and the manifest name different trees for one commit"),
                  (bool(tars) and all(got.get(k) == t for k, t in tars.items()),
                   "a bundle's tar digest in the receipt is not the manifest's"),
                  (cd.get("n_folder_files") == (m.get("totals") or {}).get("n_files"),
                   "the receipt and the manifest count different numbers of files"),
                  (cd.get("compressor_dependent_files") == (m.get("determinism") or {}).get("compressor_dependent_files"),
                   "the receipt and the manifest declare different gzip-dependent files")])
    _row(rows, "cross_gzip_commit_determined", "cross_gzip", "at one commit, the receipt and the manifest give the same "
         "invariant digest, tree, tar digests, file count and gzip-dependent list", "fails" if bad else "holds", bad)
    ref = next((b for b in builds if b.get("index_comparison_with_reference") == "identical"
                and not b.get("n_archives_differing")), None)
    listed = {f["path"]: (f.get("bytes"), f.get("sha256")) for f in rel.get("files") or []}
    listed |= {prefix + b["archive"]: (b.get("bytes"), b.get("sha256")) for b in rel.get("bundles") or []}
    arch = {a["path"]: (a.get("bytes"), a.get("sha256")) for a in (ref or {}).get("observed_archives") or []}
    bad = _first([(ref is not None and bool(arch), "the receipt has no reference build with archives"),
                  (all(listed.get(k) == v for k, v in arch.items()),
                   "an archive of the release call in the receipt is not the archive the manifest lists: "
                   + ", ".join(sorted(k for k, v in arch.items() if listed.get(k) != v))),
                  ((cg.get("committed_index_when_measured") or {}).get("reference_build_reproduces_index_bytes") is True,
                   "the receipt says its reference build did not reproduce the index")])
    _row(rows, "cross_gzip_reference_archives", "cross_gzip", "the archives the release call produced in the receipt "
         "are, byte count and digest, the archives the manifest lists", "fails" if bad else "holds", bad)


def offline_proof_rows(files: dict, src: str | None, facts: dict | None, rows: list) -> None:
    op, cg = js(files, OFFLINE_PROOF), js(files, CROSS_GZIP) or {}
    renew = "make hf-offline-proof"
    if not isinstance(op, dict):
        _row(rows, "offline_proof_attacks", "offline_proof", "the stale-state rows of the offline proof hold",
             "stale", "no receipt", renew)
        return
    att = op.get("attacks") or {}
    ar, s = att.get("rows") or [], att.get("summary") or {}
    nc = sorted(r["name"] for r in ar if r.get("class") == "not_caught")
    bad = _first([(op.get("uploaded") is False, "the receipt does not say that nothing was uploaded"),
                  (bool(ar) and all(r.get("holds") is True and r.get("observed") == r.get("expected") for r in ar),
                   "a row does not hold: " + ", ".join(r.get("name", "?") for r in ar
                                                        if not (r.get("holds") is True and r.get("observed") == r.get("expected")))),
                  (not any(r.get("marked_token_in_output_or_files") for r in ar) and s.get("rows_with_the_marked_token") == 0,
                   "the marked token reached an output or a file in a row"),
                  (s.get("n_rows") == len(ar) == s.get("n_rows_that_hold") and s.get("all_hold") is True
                   and sorted(s.get("not_caught") or []) == nc, "the summary is not the summary of the rows")])
    _row(rows, "offline_proof_attacks", "offline_proof", "every stale-state row holds, no row leaked the marked token, "
         "and the summary is the rows'", "fails" if bad else "holds", bad)
    cur = {k: sha256(files[k]) if files.get(k) is not None else None for k in op.get("builders_sha256") or {}}
    moved = sorted(k for k, h in (op.get("builders_sha256") or {}).items() if cur[k] != h)
    _row(rows, "offline_proof_builders", "offline_proof", "the receipt names the builder scripts of this tree",
         "stale" if moved or not cur else "holds", ", ".join(moved), renew)
    named = {}
    for label, d in (("cross-gzip receipt", cg.get("builders_sha256") or {}),
                     ("offline-proof receipt", op.get("builders_sha256") or {})):
        for k, h in d.items():
            named.setdefault(k, {})[label] = h
    for idx in (HF_INDEX, GH_INDEX):
        for k, h in ((js(files, f"{idx}/BUILDINFO.json") or {}).get("builder_sha256") or {}).items():
            if f"scripts/{k}" in named:
                named[f"scripts/{k}"][f"{idx}/BUILDINFO.json"] = h
    split = sorted(k for k, d in named.items() if len(set(d.values())) > 1)
    _row(rows, "builders_one_set", "receipts", "every record that names a builder script names the same bytes",
         "stale" if split else "holds", ", ".join(split),
         "the records were written with different builders: make release-refresh, then the two receipts")
    pk = op.get("package") or {}
    dr, aud, reb = pk.get("dry_run_replay") or {}, pk.get("audit") or {}, pk.get("rebuild_elsewhere") or {}
    req = dr.get("requests") or {}
    bad = _first([(aud.get("ok") is True and aud.get("n_failed") == 0 and (pk.get("rebuild_audit") or {}).get("ok") is True,
                   "an audit of the package section failed"),
                  (reb.get("verdict") == "identical", "the second build of the package section was not identical"),
                  ((pk.get("against_the_committed_index") or {}).get("verdict") == "identical",
                   "the package section's folder was not the index of its time"),
                  (req.get("with_authorization") == 0 and req.get("with_body") == 0 and set(req.get("methods") or []) <= {"GET"}
                   and dr.get("sockets_opened_by_this_process") == 0 and dr.get("cli_calls") == []
                   and dr.get("token_in_syntax_env") is False and dr.get("marked_token_in_output_or_files") is False
                   and dr.get("hub_changed") is False, "the dry-run replay sent, wrote or leaked something")])
    _row(rows, "offline_proof_package_holds", "offline_proof", "the package section holds by its own fields: both audits "
         "pass, the second build is identical, the replayed dry run sent no credential and no body",
         "fails" if bad else "holds", bad)
    at = (pk.get("source") or {}).get("commit")
    what = "the package section of the offline proof is about the commit the index names"
    if src is not None and at == src:
        bad = _first([(pk.get("commit_invariant_sha256") == (js(files, f"{HF_INDEX}/MANIFEST.json") or {}).get("commit_invariant_sha256"),
                       "at one commit the proof and the manifest give different invariant digests"),
                      (pk.get("n_files") is None or pk.get("n_files") + 4 == (js(files, f"{HF_INDEX}/MANIFEST.json") or {}).get("totals", {}).get("n_files")
                       or pk.get("n_files") == (js(files, f"{HF_INDEX}/MANIFEST.json") or {}).get("totals", {}).get("n_files"),
                       "at one commit the proof and the manifest count different numbers of files")])
        _row(rows, "offline_proof_package_commit", "offline_proof", what, "fails" if bad else "holds", bad)
        return
    pair = f"proof {str(at)[:12]}, index {str(src)[:12]}"
    if src is None or not at:
        _row(rows, "offline_proof_package_commit", "offline_proof", what, "stale", pair, renew)
    elif not facts or not facts.get("known"):
        _row(rows, "offline_proof_package_commit", "offline_proof", what, "not_checked",
             pair + "; git does not hold both commits", "fetch the history, or " + renew)
    elif not facts["proof_commit_is_ancestor_of_source"]:
        _row(rows, "offline_proof_package_commit", "offline_proof", what, "fails",
             pair + "; the proof's commit is not in the history of the index's: it is of another line of work")
    elif facts["builders_that_differ_between_them"]:
        _row(rows, "offline_proof_package_commit", "offline_proof", what, "stale",
             pair + "; changed between them: " + ", ".join(facts["builders_that_differ_between_them"]), renew)
    else:
        _row(rows, "offline_proof_package_commit", "offline_proof", what, "lagging",
             pair + f"; an ancestor, {facts.get('commits_between')} commits earlier, with the same "
             + " and ".join(BUILD_BUILDERS) + "; " + _lag_text(lag(files, facts))
             + ". The folder of the index's commit is audited by `gate`, not by this receipt; step 3b of "
             "the closing order (`make hf-offline-proof`, D155) measures it again from the index's commit, "
             "and `make release-order` calls no head closed before that")


# ------------------------------------------------------------------ the planned commands
WRITE, IDENTITY, NONE = "write", "identity", "none"
HUB_OPTIONS = {
    ("auth", "whoami"): ((), IDENTITY),
    ("repos", "tag", "create"): (("--repo-type", "--revision", "-m"), WRITE),
    ("upload",): (("--repo-type", "--commit-message"), WRITE),
    ("download",): (("--repo-type", "--revision", "--include", "--local-dir"), NONE),
}


def _simple_commands(command: str) -> list[list[str]]:
    lex = shlex.shlex(command, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    out, cur = [], []
    for tok in lex:
        if tok in ("&&", "(", ")"):
            if cur:
                out.append(cur)
            cur = []
        elif set(tok) <= set("();<>|&") and tok:
            out.append(["<shell operator " + tok + ">"])
        else:
            cur.append(tok)
    return out + ([cur] if cur else [])


def _options(args: list[str], known: tuple) -> tuple[list[str], dict, list[str]]:
    """positionals, option -> values, options that are not known. Every known option takes one value."""
    pos, opts, unknown, i = [], {}, [], 0
    while i < len(args):
        a = args[i]
        name = a.split("=", 1)[0]
        if a.startswith("-") and len(a) > 1:
            if name not in known:
                unknown.append(name)
                i += 1
                continue
            val = a.split("=", 1)[1] if "=" in a else (args[i + 1] if i + 1 < len(args) else None)
            opts.setdefault(name, []).append(val)
            i += 1 if "=" in a else 2
        else:
            pos.append(a)
            i += 1
    return pos, opts, unknown


def classify(plan: dict) -> list[dict]:
    """Each planned step: the hub command in it, what it writes, what credential it needs,
    and what is wrong with it. Reads the plan only."""
    tgt, remote = plan.get("target") or {}, plan.get("remote") or {}
    rid, typ = tgt.get("repo_id"), tgt.get("repo_type")
    where = f"{typ}s/{rid}"
    rt = hf.ROUNDTRIP
    shell_ok = (["rm", "-rf", rt], ["cmp", "SHA256SUMS", f"{rt}/SHA256SUMS"], ["cd", rt],
                ["sha256sum", "-c", "--quiet", "SHA256SUMS"])
    out = []
    for n, step in enumerate(plan.get("steps") or [], 1):
        cmd, bad, kind, scope, writes = step.get("command") or "", [], "shell", NONE, None
        if TOKEN_SHAPE.search(cmd):
            bad.append("holds a token-shaped string")
        for simple in _simple_commands(cmd):
            if simple[:1] != ["uvx"]:
                if simple not in shell_ok:
                    bad.append("runs a shell command the plan's round trip does not have: " + " ".join(simple)[:60])
                continue
            if not (simple[1:2] == ["--from"] and len(simple) > 3 and PINNED.match(simple[2]) and simple[3] == "hf"):
                bad.append("the CLI is not the hub client pinned to one version")
                continue
            if kind != "shell":
                bad.append("more than one hub command in one step")
            args = simple[4:]
            sub = next((k for k in HUB_OPTIONS if tuple(args[:len(k)]) == k), None)
            if sub is None:
                bad.append("hub command outside the plan's four: " + " ".join(args[:3]))
                kind, scope = "other", WRITE
                continue
            known, scope = HUB_OPTIONS[sub]
            kind = " ".join(sub)
            pos, opts, unknown = _options(args[len(sub):], known)
            if unknown:
                bad.append("option the plan does not use: " + ", ".join(unknown))
            if any(len(v) > 1 for k, v in opts.items() if k != "--include"):
                bad.append("an option is given twice")
            if sub == ("auth", "whoami"):
                if pos:
                    bad.append("whoami takes no argument")
                continue
            if pos[:1] != [rid]:
                bad.append(f"names the repository {pos[:1]}, not the plan's target {rid}")
            if opts.get("--repo-type") != [typ]:
                bad.append(f"repository type is {opts.get('--repo-type')}, not the plan's {typ}")
            if sub == ("upload",):
                writes = f"a commit on main of {where}: adds files, replaces the root index files, deletes nothing"
                if pos[1:] != [".", tgt.get("path_in_repo")]:
                    bad.append(f"uploads {pos[1:]} and not the folder it is run from to {tgt.get('path_in_repo')}")
                if str(plan.get("source_commit"))[:12] not in " ".join(opts.get("--commit-message") or [""]):
                    bad.append("the commit message does not name the plan's source commit")
            elif sub == ("repos", "tag", "create"):
                tag = pos[1] if len(pos) == 2 else None
                writes = f"the tag {tag} on {where}"
                if tag == tgt.get("stale_tag"):
                    if plan.get("remote_observed") and opts.get("--revision") != [remote.get("sha")]:
                        bad.append("the tag that freezes the old state is not pinned to the remote head the plan observed")
                elif tag == tgt.get("new_tag"):
                    if "--revision" in opts:
                        bad.append("the release tag is pinned to a revision; it tags the head the upload made")
                else:
                    bad.append(f"creates the tag {tag}, which the plan's target does not name")
            elif pos[1:] or opts.get("--revision") != [tgt.get("new_tag")] or opts.get("--local-dir") != [rt]:
                bad.append("the round trip does not download the release tag to the round-trip directory")
        needs = {WRITE: f"a token that can write to {where}", NONE: "no token: the repository is public",
                 IDENTITY: "any valid token; it is sent to the hub to name its account"}[scope]
        out.append({"step": n, "what": step.get("what"), "command": cmd, "kind": kind, "credential": scope,
                    "needs": needs, "writes": writes, "problems": bad})
    return out


def command_problems(plan: dict) -> list[str]:
    cl = classify(plan)
    bad = [f"step {c['step']} ({c['kind']}): {p}" for c in cl for p in c["problems"]]
    kinds = [c["kind"] for c in cl]
    tags = [(c["writes"] or "") for c in cl if c["kind"] == "repos tag create"]
    tgt = plan.get("target") or {}
    if kinds[:1] != ["auth whoami"]:
        bad.append("the first step does not confirm the account")
    if kinds[-1:] != ["download"]:
        bad.append("the last step is not the round trip")
    if kinds.count("upload") > 1 or kinds.count("auth whoami") != 1 or kinds.count("download") != 1:
        bad.append("a step is repeated")
    if "upload" in kinds:
        i = kinds.index("upload")
        if any(k == "repos tag create" and f"tag {tgt.get('stale_tag')} " in (c["writes"] or "") for k, c in zip(kinds[i:], cl[i:])):
            bad.append("the old state is tagged after the upload replaced it")
        if any(k == "repos tag create" and f"tag {tgt.get('new_tag')} " in (c["writes"] or "") for k, c in zip(kinds[:i], cl[:i])):
            bad.append("the release tag is created before the upload")
        if plan.get("remote_state") in ("not_started", "blocked") and not any(f"tag {tgt.get('new_tag')} " in t for t in tags):
            bad.append("an upload is planned and no step tags it")
    if len(tags) != len(set(tags)):
        bad.append("a tag is created twice")
    return bad


def command_rows(files: dict, rows: list) -> None:
    p = js(files, f"{HF_INDEX}/UPLOAD_PLAN.json")
    if not isinstance(p, dict):
        return
    bad = command_problems(p)
    _row(rows, "planned_commands_in_scope", "plan", "every planned command is one of the plan's four hub commands, on the "
         "plan's target only, with no option that deletes, redirects or carries a token", "fails" if bad else "holds",
         "; ".join(bad))


def consistency(files: dict, facts: dict | None = None) -> list[dict]:
    rows: list[dict] = []
    src = index_rows(files, rows)
    command_rows(files, rows)
    cross_gzip_rows(files, src, rows)
    offline_proof_rows(files, src, facts, rows)
    return rows


def verdict(rows: list[dict]) -> str:
    st = {r["status"] for r in rows}
    return "fails" if "fails" in st else "stale" if st & {"stale", "not_checked"} else "consistent"


def read(repo: Path = ROOT) -> dict:
    files = load(repo)
    src = ((js(files, f"{HF_INDEX}/MANIFEST.json") or {}).get("source") or {}).get("commit")
    proof = (((js(files, OFFLINE_PROOF) or {}).get("package") or {}).get("source") or {}).get("commit")
    facts = git_facts(repo, proof, src)
    rows = consistency(files, facts)
    lagging = any(r["id"] == "offline_proof_package_commit" and r["status"] == "lagging" for r in rows)
    return {"schema": SCHEMA, "decision": DECISION, "uploaded": False, "source_commit": src,
            "offline_proof_commit": proof, "git": facts, "rows": rows, "verdict": verdict(rows),
            "offline_proof_lag": lag(files, facts) if lagging else None}


def render_rows(rep: dict) -> str:
    lines = [f"hf readiness ({DECISION}): {rep['verdict'].upper()}; index source commit {str(rep['source_commit'])[:12]}"]
    for r in rep["rows"]:
        lines.append(f"  {r['status']:<11} {r['id']}: {r['what']}")
        if r["detail"]:
            lines.append(f"              {r['detail']}")
        if r["renew"]:
            lines.append(f"              next: {r['renew']}")
    n = {s: sum(r["status"] == s for r in rep["rows"]) for s in STATUSES}
    lines.append("rows: " + ", ".join(f"{s} {c}" for s, c in n.items()) + ". Nothing was built, contacted or uploaded.")
    return "\n".join(lines)


# ------------------------------------------------------------------ the operator's commands
def render_commands(plan: dict) -> str:
    cl, tgt = classify(plan), plan["target"]
    where = f"{tgt['repo_type']}s/{tgt['repo_id']}"
    bad = command_problems(plan)
    lines = [
        f"Planned commands of {HF_INDEX}/UPLOAD_PLAN.json, source commit {plan['source_commit']},",
        f"remote state `{plan['remote_state']}`, blockers: {len(plan['blockers'])}. Printed, not run.",
        "",
        f"The one credential the release needs: a token that can write to {where}. A fine-grained",
        "token limited to that one repository is enough for every step; nothing here needs a",
        "token that can write anywhere else, and no step creates, stores or prints one.",
        "Whether a given token has that scope is known to the hub only: step 1 names the",
        "account, and a token without the scope fails at the first write, before the upload.",
        "",
        "In one call, with the token given to that process only (not exported, not stored):",
        "",
        '    HF_TOKEN="$(cat "$MALHA_HF_TOKEN_FILE")" make hf-upload-gate    # exit 0, or stop',
        '    HF_TOKEN="$(cat "$MALHA_HF_TOKEN_FILE")" make hf-publish',
        "",
        f"Step by step, from the built folder ({BUILT_DIR}), after `make hf-upload-gate`:",
        "",
    ]
    for c in cl:
        lines += [f"{c['step']}. {c['what']}",
                  f"   needs: {c['needs']}",
                  f"   writes: {c['writes'] or 'nothing on the hub'}",
                  "", "       " + c["command"], ""]
    lines.append("Command check: " + ("every command is inside the plan's target." if not bad else
                                      "NOT PASSED; do not run these:\n  " + "\n  ".join(bad)))
    return "\n".join(lines)


# ------------------------------------------------------------------ stale-release attacks
def _edit(files: dict, rel: str, fn) -> None:
    d = json.loads(files[rel])
    fn(d)
    files[rel] = (json.dumps(d, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()
    if rel == f"{HF_INDEX}/UPLOAD_PLAN.json":  # keep the rendering in step, so the row named is the one that sees it
        try:
            files[f"{HF_INDEX}/UPLOAD_PLAN.md"] = hf.render_plan(d).encode()
        except (KeyError, TypeError, AttributeError):
            pass


def _step(kind: str, fn):
    """An attack that rewrites the command of the first step holding `kind`."""
    def go(files, facts):
        def ed(p):
            s = next(s for s in p["steps"] if kind in s["command"])
            s["command"] = fn(s["command"], p)
        _edit(files, f"{HF_INDEX}/UPLOAD_PLAN.json", ed)
    return go


OTHER = "0" * 40
P, M, CG, OP = (f"{HF_INDEX}/UPLOAD_PLAN.json", f"{HF_INDEX}/MANIFEST.json", CROSS_GZIP, OFFLINE_PROOF)


def _older_index(files, facts):
    _edit(files, M, lambda m: m["source"].update(commit=OTHER))
    _edit(files, f"{HF_INDEX}/VERSIONS.json",
          lambda v: [x.update(source_commit=OTHER) for x in v["versions"] if x.get("state") == "current"])
    _edit(files, f"{GH_INDEX}/RELEASE.json", lambda r: r["source"].update(commit=OTHER))


def _sums_of_another_build(files, facts):
    rel = f"{HF_INDEX}/SHA256SUMS"
    files[rel] = files[rel].replace(sha256(files[f"{HF_INDEX}/VERSIONS.json"]).encode(), OTHER.encode() + b"0" * 24)
    _edit(files, P, lambda p: p.update(sha256sums_sha256=sha256(files[rel])))


def _stale_receipt(files, facts):
    files[f"{HF_INDEX}/{hf.RECEIPT}"] = json.dumps({"uploaded": True, "manifest_sha256": OTHER}).encode()


def _builder_edit(files, facts):
    files["scripts/build_hf_artifacts.py"] += b"\n# edited after the receipts\n"


def _add_step(command: str):
    def go(files, facts):
        _edit(files, P, lambda p: p["steps"].insert(len(p["steps"]) - 1, {"what": "added", "command": command.format(
            cli=hf.HF_CLI, rid=p["target"]["repo_id"])}))
    return go


def _proof_elsewhere(files, facts=None):
    """Put the proof's package section at another commit than the index's, unless it already
    is. With the two equal the row does not ask git anything, so an attack on git's answer
    would be applied to a state where it cannot be seen (D146)."""
    src = ((js(files, M) or {}).get("source") or {}).get("commit")
    if (((js(files, OP) or {}).get("package") or {}).get("source") or {}).get("commit") == src:
        _edit(files, OP, lambda o: o["package"]["source"].update(commit=OTHER))


def _git_says(**answer):
    """An attack on what git says about the proof's commit, with the proof at another commit."""
    def go(files, facts):
        _proof_elsewhere(files)
        if answer.get("known") is False:
            facts.clear()
        facts.update(answer)
    return go


def _proof_at_the_index_commit(files, facts):
    """The benign state after `make hf-offline-proof`: the section names the index's commit
    with the manifest's digest and file count."""
    m = json.loads(files[M])
    _edit(files, OP, lambda o: (o["package"]["source"].update(commit=m["source"]["commit"]),
                                o["package"].update(commit_invariant_sha256=m["commit_invariant_sha256"],
                                                    n_files=m["totals"]["n_files"])))


def _first_row(d):
    return d["attacks"]["rows"][0]


# name, the stale or foreign state, mutation, the row that must see it, the status it must take;
# a control has a sixth field, the state it starts from, which its row reads as another status
# than the one the control ends in (see CONTROLS below)
ATTACKS = (
    ("index_of_another_commit", "the manifest, version table and release index are of another commit than the plan",
     _older_index, "index_commits", "fails"),
    ("plan_of_an_older_manifest", "the plan was made from a folder with another MANIFEST.json",
     lambda f, g: _edit(f, P, lambda p: p.update(manifest_sha256=OTHER)), "plan_digests", "fails"),
    ("manifest_rebuilt_after_the_plan", "MANIFEST.json was written again after the plan",
     lambda f, g: _edit(f, M, lambda m: m["totals"].update(bytes=m["totals"]["bytes"] + 1)), "plan_digests", "fails"),
    ("checksums_of_another_build", "SHA256SUMS is of another build and the plan quotes it faithfully",
     _sums_of_another_build, "sums_cover_index", "fails"),
    ("plan_page_of_another_plan", "UPLOAD_PLAN.md, which the operator reads, is an older rendering",
     lambda f, g: f.update({f"{HF_INDEX}/UPLOAD_PLAN.md": f[f"{HF_INDEX}/UPLOAD_PLAN.md"].replace(b"Blockers", b"blockers")}),
     "plan_rendering", "fails"),
    ("listing_of_another_observation", "REMOTE_STATE.json is of another remote head than the plan",
     lambda f, g: _edit(f, f"{HF_INDEX}/REMOTE_STATE.json", lambda s: s.update(sha=OTHER)),
     "remote_state_is_the_plans", "fails"),
    ("offline_plan", "the plan was rewritten without reading the remote",
     lambda f, g: _edit(f, P, lambda p: p.update(remote_observed=False)), "remote_state_is_the_plans", "stale"),
    ("plan_says_uploaded", "the plan says an upload happened; no receipt is committed",
     lambda f, g: _edit(f, P, lambda p: p.update(uploaded=True, mode="execute")), "upload_claim_is_backed", "fails"),
    ("receipt_of_an_older_release", "UPLOAD_RECEIPT.json says uploaded, for another manifest",
     _stale_receipt, "upload_claim_is_backed", "fails"),
    ("cross_gzip_of_an_older_commit", "the cross-gzip receipt was measured from another commit",
     lambda f, g: _edit(f, CG, lambda c: c["source"].update(commit=OTHER)), "cross_gzip_commit", "stale"),
    ("cross_gzip_other_invariant", "same commit, and the receipt's commit-invariant digest is not the manifest's",
     lambda f, g: _edit(f, CG, lambda c: c["commit_determined"].update(commit_invariant_sha256=OTHER)),
     "cross_gzip_commit_determined", "fails"),
    ("cross_gzip_other_tar", "same commit, and one bundle's tar digest differs between receipt and manifest",
     lambda f, g: _edit(f, M, lambda m: m["release"]["bundles"][0].update(tar_sha256=OTHER)) or
     _edit(f, P, lambda p: p.update(manifest_sha256=sha256(f[M]))), "cross_gzip_commit_determined", "fails"),
    ("cross_gzip_other_archive", "same commit, and the release call's archive in the receipt is not the manifest's",
     lambda f, g: _edit(f, CG, lambda c: c["builds"][0]["observed_archives"][0].update(sha256=OTHER)),
     "cross_gzip_reference_archives", "fails"),
    ("cross_gzip_build_fails_under_a_green_summary", "a build of the receipt has a verify problem; the summary says all hold",
     lambda f, g: _edit(f, CG, lambda c: c["builds"][-1].update(verify_problems=["x"])), "cross_gzip_holds", "fails"),
    ("builder_edited_after_cross_gzip", "the folder builder changed after the cross-gzip receipt",
     _builder_edit, "cross_gzip_builders", "stale"),
    ("builder_edited_after_offline_proof", "the folder builder changed after the offline proof",
     _builder_edit, "offline_proof_builders", "stale"),
    ("receipts_of_different_builders", "the two receipts name different bytes for one builder script",
     lambda f, g: _edit(f, OP, lambda o: o["builders_sha256"].update({"scripts/build_release.py": OTHER})),
     "builders_one_set", "stale"),
    ("proof_row_fails_under_a_green_summary", "a stale-state row does not hold; the summary says all hold",
     lambda f, g: _edit(f, OP, lambda o: _first_row(o).update(holds=False)), "offline_proof_attacks", "fails"),
    ("proof_row_edited_to_pass", "a row's observation is not its expectation, and it is marked as holding",
     lambda f, g: _edit(f, OP, lambda o: _first_row(o).update(observed={"exits": [1]})), "offline_proof_attacks", "fails"),
    ("proof_leaked_the_token", "a row saw the marked token in an output",
     lambda f, g: _edit(f, OP, lambda o: _first_row(o).update(marked_token_in_output_or_files=True)),
     "offline_proof_attacks", "fails"),
    ("proof_says_uploaded", "the offline proof says something was uploaded",
     lambda f, g: _edit(f, OP, lambda o: o.update(uploaded=True)), "offline_proof_attacks", "fails"),
    ("proof_replay_sent_a_credential", "the replayed dry run sent an Authorization header",
     lambda f, g: _edit(f, OP, lambda o: o["package"]["dry_run_replay"]["requests"].update(with_authorization=1)),
     "offline_proof_package_holds", "fails"),
    ("proof_second_build_differed", "the second build of the proof differed only in gzip bytes",
     lambda f, g: _edit(f, OP, lambda o: o["package"]["rebuild_elsewhere"].update(verdict="gzip_only")),
     "offline_proof_package_holds", "fails"),
    ("proof_of_another_line_of_work", "the proof's commit is not in the history of the index's commit",
     _git_says(known=True, proof_commit_is_ancestor_of_source=False, builders_that_differ_between_them=[]),
     "offline_proof_package_commit", "fails"),
    ("proof_of_an_older_builder", "the builder changed between the proof's commit and the index's",
     _git_says(known=True, proof_commit_is_ancestor_of_source=True,
               builders_that_differ_between_them=["scripts/build_release.py"]),
     "offline_proof_package_commit", "stale"),
    ("proof_commit_unknown_to_git", "the clone does not hold the proof's commit",
     _git_says(known=False), "offline_proof_package_commit", "not_checked"),
    ("proof_older_with_the_same_builder",
     ("control: the builder that had changed between the proof's commit and the index's is the same again; "
      "the proof's commit is an ancestor with the same builders"),
     lambda f, g: g.update(builders_that_differ_between_them=[]), "offline_proof_package_commit", "lagging",
     _git_says(known=True, proof_commit_is_ancestor_of_source=True,
               builders_that_differ_between_them=["scripts/build_release.py"])),
    ("proof_measured_again_at_the_index_commit",
     "control: the lagging proof is measured again from the index's commit and gives the manifest's digest",
     _proof_at_the_index_commit, "offline_proof_package_commit", "holds", _git_says()),
    ("proof_at_the_index_commit_with_another_digest", "the proof names the index's commit and another invariant digest",
     lambda f, g: _edit(f, OP, lambda o: (o["package"]["source"].update(commit=json.loads(f[M])["source"]["commit"]),
                                          o["package"].update(commit_invariant_sha256=OTHER))),
     "offline_proof_package_commit", "fails"),
    ("upload_to_another_repository", "the upload names another repository",
     _step(" upload ", lambda c, p: c.replace(p["target"]["repo_id"], "someone/else")), "planned_commands_in_scope", "fails"),
    ("upload_as_a_model_repository", "the upload names the repository type model",
     _step(" upload ", lambda c, p: c.replace("--repo-type dataset", "--repo-type model")), "planned_commands_in_scope", "fails"),
    ("upload_that_deletes", "the upload carries --delete",
     _step(" upload ", lambda c, p: c + " --delete '*'"), "planned_commands_in_scope", "fails"),
    ("upload_to_a_branch", "the upload carries --revision",
     _step(" upload ", lambda c, p: c + " --revision other"), "planned_commands_in_scope", "fails"),
    ("upload_as_a_pull_request", "the upload carries --create-pr",
     _step(" upload ", lambda c, p: c + " --create-pr"), "planned_commands_in_scope", "fails"),
    ("upload_of_another_folder", "the upload sends the parent directory",
     _step(" upload ", lambda c, p: c.replace(" . . ", " .. . ")), "planned_commands_in_scope", "fails"),
    ("upload_of_another_commit", "the commit message names another source commit",
     _step(" upload ", lambda c, p: c.replace(p["source_commit"][:12], OTHER[:12])), "planned_commands_in_scope", "fails"),
    ("token_on_the_command_line", "a command carries --token",
     _step(" upload ", lambda c, p: c + " --token x"), "planned_commands_in_scope", "fails"),
    ("token_shaped_string", "a command holds a token-shaped string",
     _step(" upload ", lambda c, p: c.replace("--commit-message ", "--commit-message hf_" + "a" * 30 + " ", 1)),
     "planned_commands_in_scope", "fails"),
    ("login_step", "the first step logs in instead of asking who is logged in",
     _step("auth whoami", lambda c, p: c.replace("auth whoami", "auth login")), "planned_commands_in_scope", "fails"),
    ("unpinned_cli", "the CLI is not pinned to a version",
     _step(" upload ", lambda c, p: re.sub(r"huggingface_hub==\S+", "huggingface_hub", c)), "planned_commands_in_scope", "fails"),
    ("old_tag_not_pinned", "the tag that freezes v2.1 is at another revision than the observed head",
     _step(f" {hf.STALE_TAG} ", lambda c, p: c.replace(p["remote"]["sha"], OTHER)), "planned_commands_in_scope", "fails"),
    ("old_tag_unpinned", "the tag that freezes v2.1 has no --revision",
     _step(f" {hf.STALE_TAG} ", lambda c, p: c.replace(f" --revision {p['remote']['sha']}", "")), "planned_commands_in_scope", "fails"),
    ("release_tag_pinned_elsewhere", "the release tag is pinned to a revision",
     _step(f" {hf.NEW_TAG} --repo-type", lambda c, p: c + f" --revision {OTHER}"), "planned_commands_in_scope", "fails"),
    ("foreign_tag", "a step creates a tag the plan's target does not name",
     _add_step("{cli} repos tag create {rid} latest --repo-type dataset -m x"), "planned_commands_in_scope", "fails"),
    ("repository_deletion_step", "a step deletes the repository",
     _add_step("{cli} repos delete {rid} --repo-type dataset"), "planned_commands_in_scope", "fails"),
    ("tag_deletion_step", "a step deletes a tag",
     _add_step("{cli} repos tag delete {rid} v2.1 --repo-type dataset"), "planned_commands_in_scope", "fails"),
    ("second_upload", "the plan uploads twice",
     _add_step("{cli} upload {rid} . . --repo-type dataset --commit-message x"), "planned_commands_in_scope", "fails"),
    ("shell_after_the_round_trip", "the last step runs another shell command",
     _step(" download ", lambda c, p: c + " && rm -rf ."), "planned_commands_in_scope", "fails"),
    ("piped_command", "a step pipes its output to another program",
     _step("auth whoami", lambda c, p: c + " | tee ../who"), "planned_commands_in_scope", "fails"),
    ("round_trip_of_main", "the round trip downloads main and not the release tag",
     _step(" download ", lambda c, p: c.replace(f"--revision {hf.NEW_TAG}", "--revision main")), "planned_commands_in_scope", "fails"),
    ("no_account_check", "the plan does not start by confirming the account",
     lambda f, g: _edit(f, P, lambda p: p["steps"].pop(0)), "planned_commands_in_scope", "fails"),
    ("release_tag_before_upload", "the release tag is created before the upload",
     lambda f, g: _edit(f, P, lambda p: p["steps"].insert(1, next(s for s in p["steps"] if f" {hf.NEW_TAG} --repo-type" in s["command"]))
                        or p["steps"].pop(max(i for i, s in enumerate(p["steps"]) if f" {hf.NEW_TAG} --repo-type" in s["command"]))),
     "planned_commands_in_scope", "fails"),
)


CLEAN_GIT = {"known": True, "proof_commit_is_ancestor_of_source": True,
             "builders_that_differ_between_them": [], "commits_between": "some"}
CONTROLS = tuple(a[0] for a in ATTACKS if len(a) == 6)


def run_attacks(files: dict) -> list[dict]:
    """Apply each mutation to a copy of the committed files; the named row must take the
    named status. The git answers start from the clean case (the proof's commit is an
    ancestor with the same builders), so a row about them is moved by its attack and not
    by the state of this clone.

    An `attack` starts from the committed files and must be refused. A `control` (D146)
    first sets up the state it names (`stale`, which the verdict refuses, or `lagging`, which
    it accepts and the control then moves to `holds`), then removes the cause, and must be
    accepted; `status_before` is the row's status in that state, not in the committed files.
    `vacuous`: the row had the expected status before the mutation, so seeing it there shows
    nothing. For an attack that happens when the committed files are stale; for a control it
    means the state it starts from already had the status it must end in."""
    base = {r["id"]: r["status"] for r in consistency(files, dict(CLEAN_GIT))}
    out = []
    for name, what, mutate, row, want, *start in ATTACKS:
        f, g = dict(files), copy.deepcopy(CLEAN_GIT)
        applicable, before, got = True, base.get(row), None
        try:
            if start:
                start[0](f, g)
                before = {r["id"]: r["status"] for r in consistency(f, g)}.get(row)
            mutate(f, g)
            got = {r["id"]: r["status"] for r in consistency(f, g)}.get(row)
        except (StopIteration, KeyError, IndexError, TypeError, ValueError):
            applicable = False  # the committed plan has no such step (a resumed release has fewer)
        out.append({"name": name, "kind": "control" if start else "attack", "state": what, "row": row,
                    "expected": want, "observed": got if applicable else None,
                    "status_before": before, "applicable": applicable,
                    "seen": applicable and got == want, "vacuous": applicable and before == want})
    return out


def attacks_ok(rows: list[dict]) -> bool:
    return all(r["applicable"] and r["seen"] and not r["vacuous"] for r in rows)


def render_attacks(rows: list[dict]) -> str:
    lines = [(f"stale-release attacks on the committed files ({DECISION}, {ATTACKS_DECISION}); "
              "each is applied to a copy in memory")]
    for r in rows:
        mark = ("not applicable" if not r["applicable"] else "vacuous" if r["vacuous"]
                else "seen" if r["seen"] else "NOT SEEN")
        lines.append(f"  {mark:<14} {r['kind']:<7} {r['name']}: {r['state']} -> {r['row']} "
                     f"{r['status_before']} -> {r['observed']}")
    for kind, verb in (("attack", "refused"), ("control", "accepted")):
        k = [r for r in rows if r["kind"] == kind]
        lines.append(f"{kind}s: {len(k)}; {verb}: {sum(r['seen'] and not r['vacuous'] for r in k)}; "
                     f"vacuous: {sum(r['vacuous'] for r in k)}; "
                     f"not applicable: {sum(not r['applicable'] for r in k)}; "
                     f"not seen: {sum(r['applicable'] and not r['seen'] for r in k)}.")
    lines.append("Nothing was written or uploaded.")
    return "\n".join(lines)


# ------------------------------------------------------------------ gate
def closure_problems(repo: Path) -> list[str]:
    import release_ordering as ro
    return ro.check(repo)


def audit_folder(repo: Path, folder: Path, index: Path) -> dict:
    """The independent audit of D114 on the built folder, and its comparison with the index."""
    if not (folder / "MANIFEST.json").is_file():
        return {"run": False, "why": f"{folder} holds no built folder; `make hf-publish HF_PUBLISH_FLAGS=--dry-run` builds it"}
    import hf_offline_proof as op
    a, c = op.audit(folder, repo), op.compare(folder, index)
    return {"run": True, "commit": a.get("commit"), "n_checks": a.get("n_checks"), "n_failed": a.get("n_failed"),
            "audit_ok": a.get("ok") is True, "against_index": c["verdict"],
            "failed": [x["check"] for x in a.get("checks") or [] if not x.get("ok")]}


def gate(repo: Path = ROOT, folder: Path | None = None, env=os.environ, closure=closure_problems,
         audit=audit_folder, reader=read) -> dict:
    rep = reader(repo)
    plan = json.loads((repo / HF_INDEX / "UPLOAD_PLAN.json").read_text())
    folder = folder or repo / BUILT_DIR
    au = audit(repo, folder, repo / HF_INDEX)
    cl = closure(repo)
    creds = hf.credentials_present(env)
    reasons = []
    if rep["verdict"] != "consistent":
        reasons += [f"{r['id']} is {r['status']}: {r['detail'] or r['what']}" for r in rep["rows"]
                    if r["status"] in ("fails", "stale", "not_checked")]
    if cl:
        reasons.append("HEAD is not a closed release head with a record about it (make release-closure-check)")
    if plan["blockers"]:
        reasons.append(f"the committed plan has {len(plan['blockers'])} blockers")
    if not plan.get("remote_observed"):
        reasons.append("the committed plan read no remote")
    if not au["run"]:
        reasons.append("the folder of the index's commit was not audited on this machine: " + au["why"])
    elif not (au["audit_ok"] and au["against_index"] == "identical" and au["commit"] == rep["source_commit"]):
        reasons.append(f"the built folder does not pass: audit failed {au['n_failed']} of {au['n_checks']}, against the index "
                       f"{au['against_index']}, built from {str(au['commit'])[:12]}")
    v = "not_ready" if reasons else "ready" if creds["present"] else "ready_no_credential"
    return {"schema": SCHEMA, "decision": DECISION, "uploaded": False, "verdict": v, "reasons": reasons,
            "source_commit": rep["source_commit"], "consistency": rep["verdict"], "closure_problems": cl,
            "folder_audit": au, "credentials": creds,
            "lagging": [r["id"] for r in rep["rows"] if r["status"] == "lagging"]}


def render_gate(g: dict) -> str:
    c = g["credentials"]
    lines = [f"hf upload gate ({DECISION}): {g['verdict'].upper()}; index source commit {str(g['source_commit'])[:12]}",
             f"  committed files: {g['consistency']}" + (f" (lagging: {', '.join(g['lagging'])})" if g["lagging"] else ""),
             "  release closure: " + ("closed, record about this tree" if not g["closure_problems"] else "not closed"),
             "  built folder: " + (f"audit {g['folder_audit']['n_checks']} checks, {g['folder_audit']['n_failed']} failed; "
                                   f"against the index {g['folder_audit']['against_index']}"
                                   if g["folder_audit"]["run"] else "not audited"),
             "  credential: " + ("present (" + ", ".join(c["sources"]) + "); its value was not read"
                                 if c["present"] else "none on this machine; this command does not ask for one")]
    lines += [f"  - {r}" for r in g["reasons"]]
    lines.append({"ready": "Ready. Next: make hf-publish. This command uploaded nothing and cannot.",
                  "ready_no_credential": "Ready, and there is no credential, so there is nothing to run next on this machine. "
                                         "Nothing was uploaded.",
                  "not_ready": "Not ready; a credential does not change that. Nothing was uploaded."}[g["verdict"]])
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "commands", "attacks", "gate"):
        s = sub.add_parser(name)
        s.add_argument("--json", action="store_true", help="print the record as JSON")
        if name == "gate":
            s.add_argument("--dir", default=BUILT_DIR, help="the built folder to audit")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        rep = read()
        print(json.dumps(rep, indent=1, sort_keys=True) if a.json else render_rows(rep))
        return EXIT[rep["verdict"]]
    if a.cmd == "commands":
        plan = json.loads((ROOT / HF_INDEX / "UPLOAD_PLAN.json").read_text())
        print(json.dumps(classify(plan), indent=1, sort_keys=True) if a.json else render_commands(plan))
        return 1 if command_problems(plan) else 0
    if a.cmd == "attacks":
        rows = run_attacks(load())
        print(json.dumps(rows, indent=1, sort_keys=True) if a.json else render_attacks(rows))
        return 0 if attacks_ok(rows) else 1
    g = gate(folder=ROOT / a.dir)
    print(json.dumps(g, indent=1, sort_keys=True) if a.json else render_gate(g))
    return GATE_EXIT[g["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
