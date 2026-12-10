"""The order in which a release head is closed, and whether HEAD is closed (D107).

Six kinds of committed file are written about a commit and so cannot be part
of it: the release indexes, the paper preflight that quotes them, the
cross-gzip receipt measured from the index's commit, the offline proof
measured from that commit too (a layer since D156), the CI receipts, and the
closure record written by this script. D098 found that no two of the checks on
them could hold at one commit, because each compared HEAD with a commit id or
with a tree that included the files written after it.

This script fixes the layers and what each may name, so that every check is a
comparison of contents and all of them hold at one commit:

    source      every tracked path that is in no layer below and is not the
                exactly named release-derived evidence of PROOF_DOWNSTREAM
    index       release/                       names the source commit S
    preflight   the paper preflight report     quotes S for each index
    cross_gzip  the D089 receipt and its note  was measured from S
    offline_proof  the D114 receipt and its note  its package section was measured from S
    ci          results/ci/                    names the tree without results/ci/

A layer file names S, or a hash of the tree without its own layer and the ones
after it. It never names the commit that carries it. HEAD is `closed` when

  - both indexes name one commit S that HEAD descends from,
  - HEAD differs from S only in layer paths and the exactly named release-derived
    evidence paths (equal source digests),
  - the preflight quotes S, the cross-gzip receipt and the package section of
    the offline proof were measured from S with the builders HEAD has, and
  - the three CI receipts are green, about the contents of HEAD, and not stored or
    archived bytes moved across a wave boundary.

Every check reads contents, so the order is enforced by the checks: redoing a
layer changes what the later ones are about, and they stop holding until they
are redone. `stale` means a source path changed since S (start again at the
index); `open` names the first layer that does not hold and its command.
Release-derived evidence is reported separately: regenerating it after the proof
layer is not source movement, but because it is outside results/ci/ its bytes are
inside the content hash the CI receipts and the closure record cover. Lane-tier
probe products are not in that closed exception; they are source evidence and
must be current before S is chosen.

    uv run python scripts/release_ordering.py status      # verdict for HEAD; exit 0 only when closed
    uv run python scripts/release_ordering.py invariants  # what must hold on any branch (in the test suite)
    uv run python scripts/release_ordering.py close       # dry-run the publish; write the closure record
    uv run python scripts/release_ordering.py check       # closed, and the committed record is about HEAD
    uv run python scripts/release_ordering.py publish     # make hf-publish: refuses a head that is not closed

`close` rebuilds the folder from S, reads the public remotes without a token
and stops before any upload, with a scratch copy of the index so that no
committed file is rewritten. It uploads nothing, with or without credentials.
The record it writes (results/ci/RELEASE_CLOSURE.json) is in the last layer:
it names S and a hash of the validated contents, never its own commit,
and it lists the paths HEAD has that the published bundles lack or hold in an
earlier state. `check` re-derives the commit-determined part and compares.

Which command decides what (D113). `status` is the verdict for HEAD and the only
one: a release head is good when it says `closed`. `fresh` (`make hf-fresh`) asks
less, "do the committed indexes describe the source of HEAD", and is derived
from the same reading of the tree: it says STALE exactly when `status` says
`stale`, or when the preflight quotes another commit; it never says STALE
because of the cross-gzip receipt, the offline proof or the CI receipts,
which are committed after the index by construction. D095's first reading counted those paths, so
it said STALE at every closed head; that reading is still computed, printed
beside the answer and selectable with `fresh --strict`, and it is labelled as
what it is: true only before step 3, never a verdict. `fresh` exiting 0 says
nothing about the later layers; the line it prints from `status` does.

    uv run python scripts/release_ordering.py fresh       # make hf-fresh; exit 0 when the indexes describe HEAD's source

An upload can start from a closed head only: `publish --allow-stale` is accepted
with `--dry-run` and refused without it. Every one of `status`, `fresh` and
`publish` prints whether an upload receipt is committed and whether this
machine holds a Hugging Face credential (the sources, never the token).

Nothing here relaxes the publish gate of D079: `publish` calls it after its own
check. No Makefile target runs `scripts/build_hf_artifacts.py fresh` or
`publish`, and tests/test_release_ordering.py holds that. Since D129 the
builder's `publish` and `upload --execute` call `check` of this file before an
upload, so the closure check cannot be skipped by calling the builder by hand;
and the index layer refuses a committed plan whose reading of the remote was
not checked for completeness or did not pass that check.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hf_artifacts as hf
import ci_validate as ci
import hf_cross_gzip as cg

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-release-closure/1"
DECISION = "D107"
LAYER_DECISION = "D156"  # the offline proof becomes a layer
FRESH_DECISION = "D113"
FRESH_SCHEMA = "malha-index-freshness/2"
HF_INDEX = "release/hf-v2.2"
GH_INDEX = "release/v22-exploratory"
INDEXES = {HF_INDEX: "MANIFEST.json", GH_INDEX: "RELEASE.json"}
CLOSURE = f"{ci.CI_DIR}/RELEASE_CLOSURE.json"
CLOSURE_NOTE = f"{ci.CI_DIR}/RELEASE_CLOSURE.md"
SCRATCH = "dist/release-closure"
# What `make hf-offline-proof` writes. Typed here because scripts/hf_offline_proof.py imports
# this module; `invariants` fails when the two names are not that script's RECEIPT and NOTE.
OFFLINE_PROOF = "results/release/hf_offline_proof.json"
OFFLINE_PROOF_NOTE = "docs/HF_OFFLINE_PROOF.md"
# D269: the cascade receipt is downstream proof evidence of the same layer. Grouping it
# here keeps a regeneration of that proof from looking like unrelated source movement.
CASCADE_PROOF = "results/release/hf_builder_cascade.json"
CASCADE_PROOF_NOTE = "docs/HF_BUILDER_CASCADE.md"
# D280 integration wiring: these are downstream renderings/bindings of the proof and
# release evidence, regenerated by their own checks after the proof layer. They are not
# source inputs; treating their regeneration as source movement makes the D107 order
# circular. The publication package additionally separates fixed-point-safe integrity
# from explicit `check --current` freshness, and the owner rehearsal is byte-checked by
# the owner-dossier gate.
PROOF_DOWNSTREAM = (
    "results/release/publication_evidence_package.json",
    "docs/PUBLICATION_EVIDENCE_PACKAGE.md",
    "results/owner_decision_execution_dossier/DOSSIER.json",
    "results/owner_decision_execution_dossier/FIXEDPOINT_REHEARSAL.json",
    "results/owner_decision_execution_dossier/FIXEDPOINT_REHEARSAL.md",
    "results/owner_decision_execution_dossier/OPERATOR_EVIDENCE_PACKET.json",
    "results/owner_decision_execution_dossier/EXTERNAL_EVIDENCE_DEEPENING.json",
    "docs/OWNER_DECISION_EXECUTION_DOSSIER.md",
    "docs/OWNER_OPERATOR_EVIDENCE_PACKET.md",
    "docs/OWNER_EXTERNAL_EVIDENCE_DEEPENING.md",
    # D308: exact-final-head alignment is release-derived downstream evidence. It
    # explains the index/head relation after the proof layer; it is not a source
    # input, a closure layer, a validation receipt or owner authorization.
    "results/release/exact_finalhead_alignment.json",
    "docs/EXACT_FINALHEAD_ALIGNMENT.md",
    # D358: the wave-26 exact-final-head/arXiv residual binding is release-derived
    # downstream evidence. It explains the ancestor-source and preflight boundary
    # after the proof layer; it is not a source input, closure layer, validation
    # receipt or owner authorization.
    "results/release/w26_exactfinalhead_arxiv_residual.json",
    "docs/W26_EXACTFINALHEAD_ARXIV_RESIDUAL.md",
    # D362: the wave-27 exact-final-head/preflight ancestor-lag binding is
    # release-derived downstream evidence of the same kind. It is not a source
    # input, closure layer, validation receipt or owner authorization.
    "results/release/w27_exactfinalhead_preflight_ancestorlag.json",
    "docs/W27_EXACTFINALHEAD_PREFLIGHT_ANCESTORLAG.md",
    # D386: the wave-29 owner decision packets byte-pin the release index and
    # publication package they keep undecided. They are downstream evidence of
    # the proof layer, not source input, a closure layer, a validation receipt
    # or owner authorization.
    "results/v29_owner_decision_packets/DECISION_PACKETS.json",
    "results/v29_owner_decision_packets/README.md",
    "docs/W29_OWNER_DECISION_PACKETS.md",
    # D385: the D369 follower chain is downstream evidence of the proof layer.
    # Its byte-pinned followers cannot be source inputs: they can be current only
    # after the proof they pin exists. They remain inside the CI content hash.
    "results/d369_follower_fixedpoint/FIXEDPOINT.json",
    "results/v25_owner_fp_hf_endgame/ENDGAME_BINDER.json",
    "results/v25_owner_fp_hf_endgame/README.md",
    "docs/OWNER_FP_HF_ENDGAME.md",
    "results/v26_owner_fp_execution_barrier/EXECUTION_BARRIER_HARNESS.json",
    "results/v26_owner_fp_execution_barrier/README.md",
    "docs/OWNER_FP_EXECUTION_BARRIER_HARNESS.md",
    "results/v27_owner_fp_endgame_orchestration/ENDGAME_ORCHESTRATION.json",
    "results/v27_owner_fp_endgame_orchestration/OPERATOR_PACKET_CHECKS.sh",
    "results/v27_owner_fp_endgame_orchestration/README.md",
    "docs/OWNER_FP_ENDGAME_ORCHESTRATION.md",
    "results/v28_owner_fp_externaldecision_preconditions/EXTERNALDECISION_PRECONDITIONS.json",
    "results/v28_owner_fp_externaldecision_preconditions/OPERATOR_PRECONDITION_CHECKS.sh",
    "results/v28_owner_fp_externaldecision_preconditions/README.md",
    "docs/OWNER_FP_EXTERNALDECISION_PRECONDITIONS.md",
    # D387: the wave-19 audit and the wave-29 release-ordering endgame packet
    # byte-pin or read the release index, proof layer, open-layer model or closure
    # artifacts they audit. They are downstream evidence of those artifacts, not
    # source input, a closure layer, a validation receipt or owner authorization.
    "results/audit/w19_ready_verifier/AUDIT.json",
    "results/audit/w19_ready_verifier/AUDIT.md",
    "results/release_ordering_endgame/W29_WAVE16_RECEIPTS_PACKET.json",
    "results/release_ordering_endgame/W29_WAVE16_RECEIPTS_PACKET.md",
)
# These files are release-derived evidence, not a D107 layer and not source. They
# are regenerated after the proof layer and before the CI receipts; their own byte
# checks decide currency. Because they are outside results/ci/, the receipts and
# the closure record still cover their contents: moving them after the receipts
# reopens the ci layer even though it never makes the index stale.
DOWNSTREAM_EVIDENCE = "downstream_evidence"

# name, path prefixes, exact paths, the command that writes it, what its files may name
LAYERS = (
    ("index", (hf.INDEX_ONLY_PREFIX,), (), "make release-refresh",
     "the source commit"),
    ("preflight", (), tuple(hf.INDEX_DERIVED_FILES), "make paper-preflight",
     "the source commit, as each index quotes it"),
    ("cross_gzip", (), (cg.RECEIPT, cg.NOTE), "make hf-cross-gzip",
     "the source commit and the hashes of the builder scripts"),
    ("offline_proof", (), (OFFLINE_PROOF, OFFLINE_PROOF_NOTE, CASCADE_PROOF, CASCADE_PROOF_NOTE), "make hf-offline-proof",
     "the source commit and the hashes of the builder scripts"),
    ("ci", (ci.CI_DIR + "/",), (), "make ci-receipt CI_TIER=full && make ci-fetch",
     f"the hash of the tree without {ci.CI_DIR}/"),
)
LAYER_NAMES = tuple(n for n, *_ in LAYERS)
# D370: what each repair step does NOT do, machine-fixed so the diagnosis cannot quietly
# drop it. The verdict's precision is the point of the finding these answer: a STALE or
# OPEN head is repaired only by walking the order, and no evidence — green validation
# included — transfers a receipt slot, closes the ordering or makes a release claim.
STEP_EFFECTS = {
    "index": "rebuilds both committed indexes from HEAD and re-plans them against the remotes",
    "preflight": "re-renders the paper preflight so it quotes the source commit",
    "cross_gzip": "measures the cross-gzip receipt again from the source commit",
    "offline_proof": "measures the offline proof's package section again from the source commit",
    "ci": "runs the validation at this tree and writes the run's own receipts into the slot",
}
STEP_NON_EFFECTS = {
    "index": ("it does not repair a later layer, write or transfer a CI receipt, close the "
              "ordering, tag, upload or make a release or wave claim"),
    "preflight": ("it does not refresh the index, write or transfer a CI receipt, close the "
                  "ordering or make a release or wave claim"),
    "cross_gzip": ("it does not refresh the index or the preflight, write or transfer a CI "
                   "receipt, close the ordering or make a release or wave claim"),
    "offline_proof": ("it does not refresh an earlier layer, write or transfer a CI receipt, "
                      "close the ordering or make a release or wave claim"),
    "ci": ("green validation evidence — hosted or local, of this head or of any other — never "
           "transfers stored or archived bytes into the slot and never credits it; only the "
           "fresh open-wave run's own receipts, written at this tree, repair this layer, and "
           "repairing it does not by itself close the ordering or make a release or wave claim"),
}
DIAGNOSIS_SCHEMA = "malha-release-ordering-diagnosis/1"
# Written by a publish run from what the remotes say at that moment. They sit under
# release/, so the CI receipts cover them; a commit that changes only these after the
# receipts were written is the record of a publish, not a change of what was validated.
PUBLICATION = tuple(f"{HF_INDEX}/{n}" for n in
                    ("UPLOAD_PLAN.json", "UPLOAD_PLAN.md", "REMOTE_STATE.json", hf.RECEIPT))

# Prose that says the folder is on the hub. Without a committed upload receipt that
# says `uploaded`, such a sentence is a claim nothing backs.
CLAIM_SURFACES = ("README.md", "docs/HANDOFF.md", "docs/REPRODUCTION.md", "docs/DATASET-CARD.md",
                  "docs/ENV-CARD.md", "docs/RELEASE_ORDERING.md", f"{HF_INDEX}/README.md",
                  f"{GH_INDEX}/README.md", "CITATION.cff",
                  # D164: read first by a person or a crawler, and not read here before
                  "llms.txt", ".zenodo.json", "paper/blog.md")
CLAIM = re.compile(r"\b(?:uploaded|published|pushed|released|deposited)\s+(?:to|on|at)\s+"
                   r"(?:the\s+)?(?:hugging\s?face|hub\b|dataset repository)", re.IGNORECASE)
NOT_A_CLAIM = re.compile(r"\b(?:not|nothing|no|never|none|until|unless|before|once|when|if|"
                         r"would|will|to be|can be|cannot|needs?|without|after)\b", re.IGNORECASE)


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def dumps(obj) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()


def git(*args: str, repo: Path = ROOT, check: bool = True) -> str:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)
    if check and p.returncode != 0:
        raise SystemExit(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout.strip()


def layer_of(path: str) -> str | None:
    """The one layer a path belongs to, or None for a source path."""
    for name, prefixes, exact, _, _ in LAYERS:
        if path in exact or any(path.startswith(p) for p in prefixes):
            return name
    if path in PROOF_DOWNSTREAM:
        return DOWNSTREAM_EVIDENCE
    return None


def tree_digest(ref: str, drop, repo: Path = ROOT) -> str:
    """SHA-256 over `git ls-tree -r` of the ref (mode, blob id, path) without the paths
    `drop` selects. With drop = "under results/ci/" this is ci_validate's content hash."""
    out = subprocess.run(["git", "ls-tree", "-r", "-z", ref], cwd=repo, capture_output=True,
                         check=True).stdout
    keep = [e for e in out.split(b"\0")
            if e and not drop(e.split(b"\t", 1)[1].decode("utf-8", "surrogateescape"))]
    return hashlib.sha256(b"\0".join(keep)).hexdigest()


def source_digest(ref: str, repo: Path = ROOT) -> str:
    """The tree without every layer: equal at two commits iff they differ in layer paths only."""
    return tree_digest(ref, lambda p: layer_of(p) is not None, repo)


def content_digest(ref: str, repo: Path = ROOT) -> str:
    """What a CI receipt names (ci_validate.content_tree_sha256, for any clone)."""
    return tree_digest(ref, lambda p: p.startswith(ci.CI_DIR + "/"), repo)


def validated_digest(ref: str, repo: Path = ROOT) -> str:
    """The content hash without the files a publish run writes."""
    return tree_digest(ref, lambda p: p.startswith(ci.CI_DIR + "/") or p in PUBLICATION, repo)


def has_commit(commit: str, repo: Path = ROOT) -> bool:
    return subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=repo,
                          check=False, capture_output=True).returncode == 0


def is_ancestor(a: str, b: str, repo: Path = ROOT) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=repo, check=False,
                          capture_output=True).returncode == 0


def read_json(repo: Path, rel: str):
    p = repo / rel
    return json.loads(p.read_text()) if p.is_file() else None


# ------------------------------------------------------------------ layers

def index_layer(repo: Path) -> tuple[str | None, list[str]]:
    """The source commit both indexes name, and why the index layer does not hold."""
    bad, named = [], {}
    for rel, key in INDEXES.items():
        m = read_json(repo, f"{rel}/{key}")
        if m is None:
            bad.append(f"{rel}/{key} is absent")
            continue
        named[rel] = m["source"]["commit"]
    if bad:
        return None, bad
    if len(set(named.values())) != 1:
        return None, ["the indexes name different commits: "
                      + ", ".join(f"{k} {v[:12]}" for k, v in sorted(named.items()))]
    src = named[HF_INDEX]
    if not has_commit(src, repo):
        return src, [(f"the source commit {src[:12]} is not in this clone (a shallow clone "
                     "cannot tell)")]
    if not is_ancestor(src, "HEAD", repo):
        return src, [f"the source commit {src[:12]} is not an ancestor of HEAD"]
    plan = read_json(repo, f"{HF_INDEX}/UPLOAD_PLAN.json")
    if plan is None:
        bad.append(f"{HF_INDEX}/UPLOAD_PLAN.json is absent: the index was not planned against "
                   "the remotes")
    else:
        if plan.get("source_commit") != src:
            bad.append(f"the committed upload plan is for {str(plan.get('source_commit'))[:12]}, "
                       f"not for the index's commit {src[:12]}")
        if plan.get("manifest_sha256") != sha256((repo / HF_INDEX / "MANIFEST.json").read_bytes()):
            bad.append("the committed upload plan names another MANIFEST.json")
        if plan.get("blockers"):
            bad.append(f"the committed upload plan has {len(plan['blockers'])} blocker(s)")
        # D114: a plan written with --offline has no blocker because it read nothing, and
        # it leaves the REMOTE_STATE.json of an earlier observation beside it.
        if plan.get("remote_observed") is False:
            bad.append("the committed upload plan was written without reading the remote "
                       "(--offline); run `make hf-plan`")
        # D129: the plan must come from a builder that lists the remote twice, and the two
        # listings and the two readings of the head must have agreed.
        if plan.get("remote_observed"):
            lc = (plan.get("remote") or {}).get("listing_check")
            if not isinstance(lc, dict):
                bad.append("the committed upload plan does not say that the listing of the "
                           "remote was checked for completeness (written before D129); run "
                           "`make hf-plan`")
            elif not (lc.get("same_files") is True and lc.get("head_unchanged") is True):
                bad.append("the committed upload plan read a remote whose two listings or two "
                           "heads disagreed; run `make hf-plan`")
        seen = read_json(repo, f"{HF_INDEX}/REMOTE_STATE.json")
        planned = (plan.get("remote") or {}).get("sha")
        if seen is not None and planned is not None and seen.get("sha") != planned:
            bad.append(f"{HF_INDEX}/REMOTE_STATE.json is not the observation the committed "
                       "upload plan was made from")
    return src, bad


def preflight_layer(repo: Path, src: str) -> list[str]:
    pf = hf.preflight_agreement(dict(INDEXES), repo=repo)
    if not pf["checked"]:
        return [f"paper preflight not checked: {pf['why']}"]
    return list(pf["problems"])


def cross_gzip_layer(repo: Path, src: str) -> list[str]:
    r = read_json(repo, cg.RECEIPT)
    if r is None:
        return [f"{cg.RECEIPT} is absent"]
    bad = []
    if r.get("source", {}).get("commit") != src:
        bad.append(f"{cg.RECEIPT} was measured from {str(r.get('source', {}).get('commit'))[:12]}"
                   f", not from the index's commit {src[:12]}")
    cim = r.get("committed_index_when_measured") or {}
    if not (cim.get("same_commit") and cim.get("commit_invariant_equal")):
        bad.append(f"{cg.RECEIPT} was not measured against the committed index")
    if repo.resolve() == ROOT.resolve():  # the receipt's own check reads this clone's builders
        bad += cg.check(repo / cg.RECEIPT, repo / cg.NOTE)
    return bad


def offline_proof_layer(repo: Path, src: str) -> list[str]:
    """D156. The package section of the D114 receipt must be about the folder of the
    index's commit: measured from S, found identical to the committed index, and (in this
    clone) holding by the receipt's own check, which also requires the builders HEAD has.
    Nothing is built and no attack row is run here; `make hf-offline-proof-check` runs them."""
    r = read_json(repo, OFFLINE_PROOF)
    if r is None:
        return [f"{OFFLINE_PROOF} is absent"]
    bad = []
    pkg = r.get("package") or {}
    at = (pkg.get("source") or {}).get("commit")
    if at != src:
        bad.append(f"the package section of {OFFLINE_PROOF} was measured from {str(at)[:12]}"
                   f", not from the index's commit {src[:12]}")
    cmp_ = pkg.get("against_the_committed_index") or {}
    if not (cmp_.get("verdict") == "identical" and cmp_.get("commit_invariant_equal") is True):
        bad.append(f"{OFFLINE_PROOF}: the audited folder was not found identical to the "
                   "committed index")
    if r.get("uploaded") is not False:
        bad.append(f"{OFFLINE_PROOF} does not record that nothing was uploaded")
    if repo.resolve() == ROOT.resolve():  # the receipt's own check reads this clone's builders
        import hf_offline_proof as op  # here: that script imports this module
        bad += op.check(repo / OFFLINE_PROOF, repo / OFFLINE_PROOF_NOTE)
    return bad


def ci_layer(repo: Path, src: str) -> list[str]:
    """Each receipt must be green, about HEAD's contents and a fresh run of the open wave.
    A receipt run at a commit that HEAD differs from only in publish-run files is about the
    validated tree; that relaxation never applies to stored or archived bytes moved in the slot."""
    bad = []
    head_content = content_digest("HEAD", repo)
    blobs = ci.archive_blobs(repo)
    for rel in ci.RECEIPTS:
        r = read_json(repo, rel)
        if r is None:
            bad.append(f"{rel} is absent")
            continue
        provenance = ci.moved_receipt_report((repo / rel).read_bytes(), repo, blobs=blobs)
        bad += [f"{rel}: {p}" for p in provenance["problems"]]
        problems = ci.receipt_problems(r, head_content)
        stale = [p for p in problems if p.startswith("stale")]
        run_at = str(r.get("commit"))
        if stale and has_commit(run_at, repo) and r.get("content_tree_sha256") == \
                content_digest(run_at, repo) and \
                validated_digest(run_at, repo) == validated_digest("HEAD", repo):
            problems = [p for p in problems if p not in stale]
        bad += [f"{rel}: {p}" for p in problems]
    return bad


CHECKS = {"preflight": preflight_layer, "cross_gzip": cross_gzip_layer,
          "offline_proof": offline_proof_layer, "ci": ci_layer}


def dirty(repo: Path) -> list[str]:
    # not through git(): it strips the output, and the status of the first line can begin
    # with a space (" M path"), which shifted that line's path by one character (D133)
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=repo,
                         capture_output=True, text=True, check=True).stdout
    return [ln[3:].strip('"') for ln in out.splitlines()]


def status(repo: Path = ROOT, checks: dict | None = None) -> dict:
    """Where HEAD stands in the closing order. Reads git and committed files; builds nothing."""
    checks = checks or CHECKS
    src, index_bad = index_layer(repo)
    out = {"schema": "malha-release-ordering/1", "decision": DECISION, "source_commit": src,
           "indexes": sorted(INDEXES), "head": git("rev-parse", "HEAD", repo=repo),
           "content_tree_sha256": content_digest("HEAD", repo),
           "uncommitted_paths": dirty(repo)}
    comparable = src is not None and has_commit(src, repo) and is_ancestor(src, "HEAD", repo)
    layers = [{"layer": "index", "step": LAYERS[0][3], "holds": not index_bad,
               "problems": index_bad}]
    if not comparable:
        out.update({"layers": layers, "verdict": "broken", "next_step": LAYERS[0][3],
                    "source_paths_changed_since": None, "layer_paths_changed_since": None})
        out["diagnosis"] = diagnose(repo, out)
        return out
    changed = git("diff", "--name-only", src, "HEAD", repo=repo).splitlines()
    by = {n: sorted(p for p in changed if layer_of(p) == n) for n in LAYER_NAMES}
    downstream = sorted(p for p in changed if layer_of(p) == DOWNSTREAM_EVIDENCE)
    outside = sorted(p for p in changed if layer_of(p) is None)
    at_src, at_head = source_digest(src, repo), source_digest("HEAD", repo)
    assert (at_src == at_head) == (not outside)
    for name, _, _, step, _ in LAYERS[1:]:
        bad = checks[name](repo, src)
        layers.append({"layer": name, "step": step, "holds": not bad, "problems": bad})
    out.update({"source_digest": {"at_source_commit": at_src, "at_head": at_head},
                "source_paths_changed_since": outside, "layer_paths_changed_since": by,
                "downstream_evidence_paths_changed_since": downstream,
                "downstream_evidence_semantics": (
                    "release-derived evidence: not source movement and not a D107 layer; "
                    "regenerate it after the proof layer and before the CI receipts, whose "
                    "content hash covers it"),
                "layers": layers})
    first_open = next((r for r in layers if not r["holds"]), None)
    if outside:
        out.update({"verdict": "stale", "next_step": LAYERS[0][3]})
    elif first_open:
        out.update({"verdict": "open", "next_step": first_open["step"]})
    elif out["uncommitted_paths"]:
        out.update({"verdict": "open", "next_step": "commit or remove the uncommitted paths"})
    else:
        out.update({"verdict": "closed", "next_step": None})
    out["diagnosis"] = diagnose(repo, out)
    return out


# ------------------------------------------------------------------ diagnosis (D370)

def ci_slot_rows(repo: Path) -> list[dict]:
    """The slot machine's own row for each receipt, so the ordering verdict and
    `make ci-receipt-check` classify the same bytes the same way and cannot diverge."""
    rows = []
    blobs = ci.archive_blobs(repo)
    head_content = content_digest("HEAD", repo)
    for rel in ci.RECEIPTS:
        p = repo / rel
        if not p.is_file():
            rows.append({"path": rel, "status": "absent", "codes": ["absent"],
                         "action": "write the receipt of a fresh open-wave run at this tree"})
            continue
        data = p.read_bytes()
        try:
            r = json.loads(data)
        except ValueError:
            rows.append({"path": rel, "status": "unparseable", "codes": ["unparseable"],
                         "action": "the slot holds bytes that are not a receipt; only a fresh "
                                   "open-wave run's own receipt repairs it"})
            continue
        prov = ci.moved_receipt_report(data, repo, blobs=blobs)
        rows.append(ci.receipt_status_payload(rel, r, ci.receipt_problems(r, head_content), prov))
    return rows


def diagnose(repo: Path, s: dict) -> dict:
    """Why the verdict is what it is, in the closing order's own terms, and the ordered
    repair sequence from this state with what each step does not do. Machine-generated
    from the same reading of the tree as the verdict, so the two cannot disagree."""
    layers = s.get("layers") or []
    first_open = next((r for r in layers if not r["holds"]), None)
    verdict = s["verdict"]
    if verdict == "broken":
        basis, start = "index_broken", 0
    elif verdict == "stale":
        basis, start = "source_movement", 0
    elif verdict == "open" and first_open:
        basis, start = f"layer_open:{first_open['layer']}", LAYER_NAMES.index(first_open["layer"])
    elif verdict == "open":
        basis, start = "uncommitted_paths", len(LAYER_NAMES)
    else:
        basis, start = "all_layers_hold", len(LAYER_NAMES)
    sequence = []
    for i, (name, _, _, step, _) in enumerate(LAYERS):
        if i < start:
            continue
        sequence.append({"order": len(sequence) + 1, "layer": name, "command": step,
                         "effect": STEP_EFFECTS[name], "does_not": STEP_NON_EFFECTS[name]})
    if verdict == "stale":
        derivative = [r["layer"] for r in layers if not r["holds"]]
        derivative_note = ("every layer below was measured against the source commit the tree "
                           "has left; each is re-evaluated after the index is refreshed, and "
                           "repairing one before the refresh repairs nothing")
    elif first_open:
        derivative = [r["layer"] for r in layers
                      if not r["holds"] and r["layer"] != first_open["layer"]]
        derivative_note = ("the order is enforced by the checks: redoing the first open layer "
                           "changes what the later ones are about, so a later failure is not "
                           "actionable before it")
    else:
        derivative, derivative_note = [], None
    rows = ci_slot_rows(repo)
    wave_independent = [r for r in rows
                        if any(c in ("byte_identical_to_stored_receipt", "run_before_last_archive")
                               for c in r.get("codes", []))]
    return {
        "schema": DIAGNOSIS_SCHEMA, "decision": "D370", "verdict": verdict,
        "verdict_basis": basis,
        "repair_sequence": sequence,
        "repair_sequence_note": (
            "each layer's files count only once committed — the verdict is about HEAD — and "
            "closure is a state of the tree the checks read, never a sentence written into it"),
        "derivative_failures": derivative,
        "derivative_failures_note": derivative_note,
        "ci_slot": {
            "rows": rows,
            "status_counts": {st: sum(1 for r in rows if r.get("status") == st)
                              for st in sorted({str(r.get("status")) for r in rows})},
            "wave_independent_defects": [r["path"] for r in wave_independent],
            "wave_independent_note": (
                "these bytes can never become current: no index refresh, no green validation "
                "run and no edit credits them; they are replaced only by the receipts of a "
                "fresh open-wave run written at this tree") if wave_independent else None,
        },
    }


def diagnosis_shape_problems(diag: dict) -> list[str]:
    """What makes a diagnosis unusable whatever HEAD is. The negative controls: a repair
    sequence entry without its non-effect, out of the closing order, or a ci step that
    stops saying green validation never transfers the slot, is a defect of the machine."""
    bad = []
    if diag.get("schema") != DIAGNOSIS_SCHEMA:
        return [f"diagnosis schema is {diag.get('schema')!r}"]
    seq = diag.get("repair_sequence")
    if not isinstance(seq, list):
        return ["diagnosis carries no repair sequence"]
    order_idx = []
    for e in seq:
        if e.get("layer") not in LAYER_NAMES:
            bad.append(f"repair sequence names layer {e.get('layer')!r}, which is not a layer")
            continue
        order_idx.append(LAYER_NAMES.index(e["layer"]))
        if e.get("effect") != STEP_EFFECTS.get(e["layer"]):
            bad.append(f"repair sequence entry for {e['layer']} does not carry its fixed effect")
        if e.get("does_not") != STEP_NON_EFFECTS.get(e["layer"]):
            bad.append(f"repair sequence entry for {e['layer']} drops or rewrites what the "
                       "step does not do")
    if order_idx != sorted(order_idx):
        bad.append("the repair sequence is not in the closing order")
    if diag.get("verdict") in ("stale", "broken") and [e.get("layer") for e in seq][:1] != ["index"]:
        bad.append("a stale or broken head is repaired from the index; the sequence starts "
                   "somewhere else")
    for name in LAYER_NAMES:
        if name not in STEP_EFFECTS or name not in STEP_NON_EFFECTS:
            bad.append(f"layer {name} has no fixed effect or non-effect")
    if "never transfers stored or archived bytes" not in STEP_NON_EFFECTS["ci"]:
        bad.append("the ci step no longer says that green validation never transfers the slot")
    rows = (diag.get("ci_slot") or {}).get("rows")
    if not isinstance(rows, list) or len(rows) != len(ci.RECEIPTS):
        bad.append("the diagnosis does not classify every slot receipt")
    return bad


def render_status(s: dict) -> str:
    lines = [(f"release ordering ({DECISION}): {s['verdict'].upper()}; HEAD {s['head'][:12]}, "
             f"source commit {str(s['source_commit'])[:12]}")]
    if s.get("source_paths_changed_since"):
        o = s["source_paths_changed_since"]
        lines.append(f"  {len(o)} source path(s) changed since the source commit: "
                     f"{', '.join(o[:5])}{' ...' if len(o) > 5 else ''}")
    d = s.get("downstream_evidence_paths_changed_since") or []
    if d:
        lines.append(f"  {len(d)} release-derived evidence path(s) differ from the source commit "
                     f"(not source movement; covered by the CI content hash): "
                     f"{', '.join(d[:5])}{' ...' if len(d) > 5 else ''}")
    for r in s["layers"]:
        n = len((s.get("layer_paths_changed_since") or {}).get(r["layer"], []))
        lines.append(f"  {r['layer']:<13} {'holds' if r['holds'] else 'DOES NOT HOLD'}"
                     f" ({n} path(s) differ from the source commit)")
        lines += [f"    - {p}" for p in r["problems"]]
    if s["uncommitted_paths"]:
        lines.append(f"  {len(s['uncommitted_paths'])} uncommitted path(s): a verdict is about HEAD")
    diag = s.get("diagnosis") or {}
    if diag:
        lines.append(f"  diagnosis ({diag.get('decision')}): the verdict basis is "
                     f"`{diag['verdict_basis']}`")
        if diag.get("derivative_failures"):
            lines.append(f"    derivative, not separately actionable: "
                         f"{', '.join(diag['derivative_failures'])} — "
                         f"{diag['derivative_failures_note']}")
        slot = diag.get("ci_slot") or {}
        counts = slot.get("status_counts") or {}
        if counts:
            lines.append("    ci slot, by the slot machine's own rows: "
                         + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        if slot.get("wave_independent_defects"):
            lines.append(f"    can never become current: "
                         f"{', '.join(slot['wave_independent_defects'])} — "
                         f"{slot['wave_independent_note']}")
        for e in diag.get("repair_sequence") or []:
            lines.append(f"    repair {e['order']}. `{e['command']}` — {e['effect']}; "
                         f"{e['does_not']}")
        if diag.get("repair_sequence"):
            lines.append(f"    {diag['repair_sequence_note']}")
    if s["next_step"]:
        lines.append(f"  next: {s['next_step']}")
    return "\n".join(lines)


# ------------------------------------------ freshness under one authority

def publication(repo: Path = ROOT, env=None) -> dict:
    """What the committed files and this machine say about an upload. The token is never
    read: `credentials_present` reports where one would come from and nothing else."""
    receipt = read_json(repo, f"{HF_INDEX}/{hf.RECEIPT}")
    creds = hf.credentials_present(os.environ if env is None else env)
    return {"upload_receipt": f"{HF_INDEX}/{hf.RECEIPT}", "upload_receipt_present": receipt is not None,
            "recorded_as_uploaded": bool(receipt and receipt.get("uploaded") is True),
            "credentials_present": bool(creds["present"]),
            "credential_sources": list(creds["sources"])}


def render_publication(pub: dict) -> str:
    done = (f"{pub['upload_receipt']} records an upload" if pub["recorded_as_uploaded"] else
            f"nothing is recorded as uploaded ({pub['upload_receipt']} "
            + ("does not say `uploaded`)" if pub["upload_receipt_present"] else "is absent)"))
    cred = ("present (" + ", ".join(pub["credential_sources"]) + ")" if pub["credentials_present"]
            else "ABSENT; `make hf-publish` stops after the dry run with exit 3")
    return f"  Hugging Face: {done}; credential on this machine: {cred}"


def fresh(repo: Path = ROOT, checks: dict | None = None, env=None) -> dict:
    """Do the committed indexes describe the source of HEAD? (D095's question, D113's reading.)

    Derived from `status`, so the two cannot disagree: `stale` here is a source path that
    changed since the indexes' commit (the `stale` of `status`) or a preflight that quotes
    another commit. Paths of the layers committed after the index are listed and not
    counted. D095's first reading, which counts them, is reported beside the answer."""
    s = status(repo, checks)
    pub = publication(repo, env)
    out = {"schema": FRESH_SCHEMA, "decision": FRESH_DECISION, "head": s["head"],
           "source_commit": s["source_commit"], "indexes": sorted(INDEXES),
           "question": "do the committed indexes describe the source of HEAD",
           "authority": {"command": "make release-order", "verdict": s["verdict"],
                         "next_step": s["next_step"]},
           "publication": pub}
    if s["verdict"] == "broken":
        out.update({"answer": "broken", "reasons": list(s["layers"][0]["problems"]),
                    "source_paths_changed_since": None, "later_layer_paths_changed_since": None,
                    "strict_d095": None})
        return out
    by = s["layer_paths_changed_since"]
    preflight = next(r for r in s["layers"] if r["layer"] == "preflight")["problems"]
    source = s["source_paths_changed_since"]
    reasons = [(f"{len(source)} source path(s) changed since {s['source_commit'][:12]}: "
                f"{', '.join(source[:5])}{' ...' if len(source) > 5 else ''}")] if source else []
    reasons += [f"{p}; run `make paper-preflight` and commit" for p in preflight]
    counted = sorted(p for n in LAYER_NAMES for p in by[n] if not hf.index_derived(p))
    downstream = s.get("downstream_evidence_paths_changed_since") or []
    strict_counted = sorted(counted + downstream)
    strict = {rel: hf.freshness(repo / rel, repo=repo, key=key)["fresh"]
              for rel, key in INDEXES.items()}
    # the first reading counts source paths, later-layer paths and release-derived
    # evidence paths: everything outside the index and the preflight.
    assert all(v == (not source and not strict_counted) for v in strict.values()), \
        (strict, source, strict_counted)
    out.update({
        "answer": "stale" if reasons else "current", "reasons": reasons,
        "source_paths_changed_since": source,
        "later_layer_paths_changed_since": {n: by[n] for n in LAYER_NAMES
                                            if any(not hf.index_derived(p) for p in by[n])},
        "downstream_evidence_paths_changed_since": downstream,
        "strict_d095": {
            "reading": "HEAD is the indexes' commit plus release/ and the preflight, nothing else",
            "fresh": all(strict.values()) and not preflight,
            "later_layer_paths_it_counts": counted,
            "downstream_evidence_paths_it_counts": downstream,
            "is_a_verdict": False,
            "why": ("the cross-gzip receipt, the offline proof and the CI receipts are "
                    "committed after the index, "
                    "so this reading is false at every closed head")}})
    return out


def render_fresh(f: dict) -> str:
    src = str(f["source_commit"])[:12]
    head = (f"index freshness (D095 as read by {FRESH_DECISION}): {f['answer'].upper()}; "
            f"HEAD {f['head'][:12]}, source commit {src}")
    lines = [head]
    if f["answer"] == "current":
        lines.append(f"  {' and '.join(f['indexes'])} describe {src}, the preflight quotes it, and "
                     "no source path of HEAD differs from it")
    lines += [f"  - {r}" for r in f["reasons"]]
    if f["answer"] != "broken":
        later = f["later_layer_paths_changed_since"]
        if later:
            lines.append("  committed after the index and not counted here: "
                         + ", ".join(f"{n} {len(v)} path(s)" for n, v in later.items())
                         + "; whether they hold is the verdict's question")
        st = f["strict_d095"]
        n = len(st["later_layer_paths_it_counts"])
        nd = len(st.get("downstream_evidence_paths_it_counts") or [])
        counted = []
        if n:
            counted.append(f"{n} later-layer path(s)")
        if nd:
            counted.append(f"{nd} release-derived evidence path(s)")
        lines.append(f"  D095's first reading ({st['reading']}): {'yes' if st['fresh'] else 'no'}"
                     + (f"; it counts those {' and '.join(counted)}, is false at every closed "
                        "head, and is not a verdict" if counted else ""))
    a = f["authority"]
    lines.append(f"  verdict for HEAD (the authority, `{a['command']}`): {a['verdict'].upper()}"
                 + (f"; next: {a['next_step']}" if a["next_step"] else ""))
    lines.append(render_publication(f["publication"]))
    return "\n".join(lines)


# ------------------------------------------------------------- invariants

def claim_problems(repo: Path = ROOT) -> list[str]:
    """Sentences that say the folder is on the hub while no committed receipt says so."""
    receipt = read_json(repo, f"{HF_INDEX}/{hf.RECEIPT}")
    manifest = repo / HF_INDEX / "MANIFEST.json"
    # D114: a receipt backs the sentence only for the manifest it was written for. One
    # left from an earlier index says nothing about the folder the index now describes.
    current = bool(receipt) and manifest.is_file() and \
        receipt.get("manifest_sha256") == sha256(manifest.read_bytes())
    if receipt and receipt.get("uploaded") is True and current:
        return []
    stale = bool(receipt) and receipt.get("uploaded") is True and not current
    bad = []
    for rel in CLAIM_SURFACES:
        p = repo / rel
        if not p.is_file():
            continue
        # a sentence may run over a line break; a blank line, a list item or a table row ends it
        for block in re.split(r"\n\s*\n|\n(?=\s*[-*|])", p.read_text()):
            for sentence in re.split(r"(?<=[.;:])\s+", " ".join(block.split())):
                if CLAIM.search(sentence) and not NOT_A_CLAIM.search(sentence):
                    bad.append(f"{rel}: says the folder is published, and {HF_INDEX}/{hf.RECEIPT} "
                               + ("is for another MANIFEST.json than the committed one"
                                  if stale else "does not") + f": {sentence[:160]!r}")
    return bad


def invariants(repo: Path = ROOT) -> list[str]:
    """What holds on every branch, closed or not: the layers are what the other scripts
    treat as derived, the layer files name one commit, and no prose claims a publish."""
    bad = []
    probes = {hf.INDEX_ONLY_PREFIX + "x": "index", ci.CI_DIR + "/x": "ci", CLOSURE: "ci",
              CLOSURE_NOTE: "ci", cg.RECEIPT: "cross_gzip", cg.NOTE: "cross_gzip",
              OFFLINE_PROOF: "offline_proof", OFFLINE_PROOF_NOTE: "offline_proof",
              CASCADE_PROOF: "offline_proof", CASCADE_PROOF_NOTE: "offline_proof",
              **{p: "preflight" for p in hf.INDEX_DERIVED_FILES},
              **{p: "index" for p in PUBLICATION}, **{p: "ci" for p in ci.RECEIPTS},
              ci.OBSERVATION: "ci"}
    for path, want in probes.items():
        hits = [n for n, prefixes, exact, _, _ in LAYERS
                if path in exact or any(path.startswith(p) for p in prefixes)]
        if hits != [want]:
            bad.append(f"{path} is in layers {hits}, expected exactly [{want!r}]")
    for path in PROOF_DOWNSTREAM:
        if layer_of(path) != "downstream_evidence":
            bad.append(f"{path} is not the downstream-evidence exclusion")
    for p in (*hf.INDEX_DERIVED_FILES, hf.INDEX_ONLY_PREFIX + "x"):
        if not hf.index_derived(p):
            bad.append(f"build_hf_artifacts no longer treats {p} as index-derived")
    src, index_bad = index_layer(repo)
    shallow = src is not None and not has_commit(src, repo)
    bad += [] if shallow else index_bad
    r = read_json(repo, cg.RECEIPT)
    if src and r and r.get("source", {}).get("commit") != src:
        bad.append(f"{cg.RECEIPT} was measured from another commit than the indexes name")
    if repo.resolve() == ROOT.resolve():
        import hf_offline_proof as op  # here: that script imports this module
        if (op.RECEIPT, op.NOTE) != (OFFLINE_PROOF, OFFLINE_PROOF_NOTE):
            bad.append(f"the offline_proof layer is {OFFLINE_PROOF} and {OFFLINE_PROOF_NOTE}; "
                       f"scripts/hf_offline_proof.py writes {op.RECEIPT} and {op.NOTE}")
    rec = read_json(repo, CLOSURE)
    if rec is not None:
        bad += record_shape_problems(rec)
    # D370: the precision machine itself must be whole on every branch — a diagnosis that
    # drops a non-effect, leaves the closing order or stops classifying every slot receipt
    # is a defect here, not a verdict about HEAD.
    bad += [f"diagnosis: {p}" for p in diagnosis_shape_problems(diagnose(repo, status(repo)))]
    return bad + claim_problems(repo)


# ---------------------------------------------------------- closure record

def record_shape_problems(rec: dict) -> list[str]:
    """What makes a closure record unusable whatever HEAD is."""
    bad = []
    if rec.get("schema") != SCHEMA:
        return [f"{CLOSURE}: schema is {rec.get('schema')!r}"]
    if rec.get("verdict") != "closed":
        bad.append(f"{CLOSURE}: records verdict {rec.get('verdict')!r}; only a closed head is recorded")
    if "head" in rec or "commit" in rec:
        bad.append(f"{CLOSURE}: names a commit of its own; it can only name the source commit "
                   "and content hashes")
    dr = rec.get("publish_dry_run") or {}
    if dr.get("uploaded") is not False:
        bad.append(f"{CLOSURE}: the dry run does not record that nothing was uploaded")
    if dr.get("observed") and dr.get("source_commit") != rec.get("source_commit"):
        bad.append(f"{CLOSURE}: the dry run was for another commit than the record's")
    return bad


def determined(repo: Path, s: dict) -> dict:
    """The part of the record that is a function of HEAD's contents."""
    own = (CLOSURE, CLOSURE_NOTE, *PUBLICATION)  # the record itself; what a publish run rewrites
    files = {}
    for name, prefixes, exact, _, _ in LAYERS:
        listed = git("ls-files", "--", *prefixes, *exact, repo=repo).splitlines()
        files[name] = {p: sha256((repo / p).read_bytes()) for p in sorted(listed) if p not in own}
    after = {n: [p for p in v if p not in own]
             for n, v in s["layer_paths_changed_since"].items()}
    after[DOWNSTREAM_EVIDENCE] = [p for p in s.get("downstream_evidence_paths_changed_since", [])
                                  if p not in own]
    return {
        "schema": SCHEMA, "decision": DECISION, "verdict": s["verdict"],
        "source_commit": s["source_commit"], "source_digest": s["source_digest"]["at_head"],
        "validated_tree_sha256": validated_digest("HEAD", repo),
        "validated_tree_is": (f"the tree without {ci.CI_DIR}/ and without the files a publish "
                              "run writes; before a publish the CI receipts name a hash of the "
                              f"same contents plus those files"),
        "publish_run_files": list(PUBLICATION),
        "order": [{"layer": n, "written_by": step, "may_name": names}
                  for n, _, _, step, names in LAYERS],
        "layers_hold": {r["layer"]: r["holds"] for r in s["layers"]},
        "layer_files_sha256": files,
        "paths_that_differ_from_the_published_commit": after,
        "what_the_published_bundles_hold": (
            "the tree of source_commit: every path listed above is absent from the bundles or "
            "is there as it was at that commit"),
    }


def dry_run(repo: Path, src: str, offline: bool = False) -> dict:
    """Rebuild from S, compare with the index, read the remotes, plan; never upload.
    The plan goes to a scratch copy of the index, so no committed file is rewritten."""
    if offline:
        return {"observed": False, "uploaded": False,
                "why": "--offline: the publish was not dry-run for this record"}
    scratch = repo / SCRATCH
    if scratch.exists():
        shutil.rmtree(scratch)
    shutil.copytree(repo / HF_INDEX, scratch / "index")
    p = subprocess.run([sys.executable, "scripts/build_hf_artifacts.py", "publish", "--index",
                        str(scratch / "index"), "--dir", str(scratch / "folder"), "--allow-stale",
                        "--dry-run"], cwd=repo, capture_output=True, text=True, check=False)
    plan_file = scratch / "index" / "UPLOAD_PLAN.json"
    if p.returncode != 0:
        tail = (p.stdout + p.stderr).strip().splitlines()[-6:]
        raise SystemExit("the publish dry run did not pass; no record written:\n" + "\n".join(tail))
    plan = json.loads(plan_file.read_text())
    committed = read_json(repo, f"{HF_INDEX}/UPLOAD_PLAN.json") or {}
    same = ("source_commit", "target", "manifest_sha256", "sha256sums_sha256", "local", "steps",
            "effect", "remote_state", "blockers")
    moved = sorted(k for k in same if plan.get(k) != committed.get(k))
    remote, gh = plan.get("remote") or {}, plan.get("github") or {}
    return {
        "observed": True, "uploaded": False, "command": "build_hf_artifacts.py publish "
        "--allow-stale --dry-run, on a scratch copy of the index",
        "rebuilt_folder_equals_committed_index": True,
        "source_commit": plan["source_commit"], "manifest_sha256": plan["manifest_sha256"],
        "sha256sums_sha256": plan["sha256sums_sha256"], "local": plan["local"],
        "target": plan["target"], "remote_state": plan["remote_state"],
        "blockers": plan["blockers"], "effect": plan["effect"],
        "credentials_present": plan["credentials"]["present"],
        "cli_arguments_accepted": (plan.get("cli_check") or {}).get("all_accepted"),
        "remote": {k: remote.get(k) for k in ("repo_id", "sha", "last_modified", "n_files",
                                              "private", "tags", "observed_at")},
        "github": {k: gh.get(k) for k in ("url", "source_commit_reachable_from", "tags")},
        "fields_that_differ_from_the_committed_plan": moved,
        "note": ("the remotes were read without a token at observed_at; the CLI check shows the "
                 "pinned CLI parses each command and nothing about what the hub accepts"),
    }


def render_record(rec: dict) -> str:
    dr = rec["publish_dry_run"]
    lines = [
        "# Release closure record (generated)", "",
        (f"Written by `scripts/release_ordering.py close` ({rec['decision']}); checked by `make "
        "release-closure-check`. It is about the tree whose content hash is below, not about a "
        "commit id: it stays true on any commit with the same contents outside `results/ci/` and "
        "the files a publish run writes."), "",
        "| | |", "|---|---|",
        f"| verdict | `{rec['verdict']}` |",
        f"| source commit (what the indexes name and a publish uploads) | `{rec['source_commit']}` |",
        (f"| validated tree (without `results/ci/` and the publish-run files) | "
        f"`{rec['validated_tree_sha256']}` |"),
        f"| source digest (tree without every layer) | `{rec['source_digest']}` |", "",
        "## Order", "", "| layer | written by | may name | holds | files | differ from the source commit |",
        "|---|---|---|---|---|---|",
    ]
    for o in rec["order"]:
        n = o["layer"]
        lines.append(f"| {n} | `{o['written_by']}` | {o['may_name']} | "
                     f"{'yes' if rec['layers_hold'][n] else 'no'} | "
                     f"{len(rec['layer_files_sha256'][n])} | "
                     f"{len(rec['paths_that_differ_from_the_published_commit'][n])} |")
    downstream = rec["paths_that_differ_from_the_published_commit"].get(DOWNSTREAM_EVIDENCE, [])
    lines += ["", ("The published bundles are the tree of the source commit. The paths counted in "
              "the last column are not in them, or are in them as they were at that commit."),
              (f"Release-derived evidence is not a D107 layer and is not source movement; "
               f"{len(downstream)} such path(s) differ from the source commit here, and the "
               "validated-tree hash covers their contents."), "",
              "## Publish dry run", ""]
    if not dr["observed"]:
        lines += [f"Not observed: {dr['why']}.", ""]
    else:
        e = dr["effect"] or {}
        lines += [
            "| | |", "|---|---|",
            f"| remotes read at | {dr['remote']['observed_at']} |",
            f"| dataset repository | `{dr['target']['repo_id']}` at `{dr['remote']['sha']}` |",
            f"| remote state | `{dr['remote_state']}` |",
            f"| blockers | {len(dr['blockers'])} |",
            f"| files in the folder | {dr['local']['n_files']} ({dr['local']['bytes']} bytes) |",
            (f"| would add / overwrite / delete | {e.get('added')} / "
            f"{len(e.get('overwritten') or [])} / {e.get('deleted')} |"),
            (f"| source commit reachable on the public source repository from | "
            f"{', '.join(dr['github']['source_commit_reachable_from'] or []) or 'nothing'} |"),
            f"| credentials on this machine | {'present' if dr['credentials_present'] else 'absent'} |",
            f"| pinned CLI parsed every planned command | {dr['cli_arguments_accepted']} |",
            f"| uploaded | {dr['uploaded']} |",
            (f"| plan fields that differ from the committed plan | "
            f"{', '.join(dr['fields_that_differ_from_the_committed_plan']) or 'none'} |"), "",
            dr["note"][0].upper() + dr["note"][1:] + ".", ""]
    return "\n".join(lines)


def cmd_status(a) -> int:
    s = status()
    print(render_status(s))
    print(render_publication(publication()))
    if a.json:
        Path(a.json).write_bytes(dumps(s))
    return 0 if s["verdict"] == "closed" else 1


def cmd_fresh(a) -> int:
    f = fresh()
    print(render_fresh(f))
    if a.json:
        Path(a.json).write_bytes(dumps(f))
    if a.strict:
        ok = f["answer"] == "current" and f["strict_d095"]["fresh"]
        print(f"  --strict: exit follows D095's first reading ({'yes' if ok else 'no'}), "
              "which is not a verdict")
        return 0 if ok else 1
    return 0 if f["answer"] == "current" else 1


def cmd_invariants(a) -> int:
    bad = invariants()
    print("\n".join(bad) if bad else "release ordering invariants: ok")
    return 1 if bad else 0


def cmd_close(a) -> int:
    for rel in (CLOSURE, CLOSURE_NOTE):  # an earlier record is not part of what is closed
        if (ROOT / rel).is_file() and not git("ls-files", "--", rel):
            (ROOT / rel).unlink()
    s = status()
    own = (CLOSURE, CLOSURE_NOTE)  # rewriting the record leaves these two uncommitted
    left = [p for p in s["uncommitted_paths"] if p not in own]
    if left or s["source_paths_changed_since"] or not all(r["holds"] for r in s["layers"]):
        print(render_status(s))
        raise SystemExit("HEAD is not closed; no record written")
    s["verdict"] = "closed"
    rec = determined(ROOT, s)
    rec["publish_dry_run"] = dry_run(ROOT, s["source_commit"], offline=a.offline)
    if [p for p in dirty(ROOT) if p not in own]:
        raise SystemExit("the dry run changed a tracked or unignored path; no record written")
    (ROOT / CLOSURE).write_bytes(dumps(rec))
    (ROOT / CLOSURE_NOTE).write_text(render_record(rec))
    dr = rec["publish_dry_run"]
    print(f"closed: {CLOSURE} written for tree {rec['validated_tree_sha256'][:12]}, source commit "
          f"{rec['source_commit'][:12]}; publish dry run "
          + (f"remote state {dr['remote_state']}, {len(dr['blockers'])} blockers, nothing uploaded"
             if dr["observed"] else "not observed") + f". Commit {ci.CI_DIR}/.")
    return 0


def check(repo: Path = ROOT, checks: dict | None = None) -> list[str]:
    """Why HEAD is not a closed head with a record about it."""
    s = status(repo, checks)
    if s["verdict"] != "closed":
        return [render_status(s)]
    rec = read_json(repo, CLOSURE)
    if rec is None:
        return [f"{CLOSURE} is absent: HEAD is closed and has no record; run `make release-close`"]
    bad = record_shape_problems(rec)
    want = determined(repo, s)
    for k in sorted(want):
        if rec.get(k) != want[k]:
            bad.append(f"{CLOSURE}: `{k}` is not what HEAD gives (the record is about another tree)")
    note = repo / CLOSURE_NOTE
    if not bad and (not note.is_file() or note.read_text() != render_record(rec)):
        bad.append(f"{CLOSURE_NOTE} is not what the record renders to")
    return bad


def cmd_check(a) -> int:
    bad = check()
    if bad:
        print("\n".join(bad))
        return 1
    rec = read_json(ROOT, CLOSURE)
    print(f"release closure: ok; HEAD is closed over source commit {rec['source_commit'][:12]} "
          f"and {CLOSURE} is about its contents")
    return 0


def cmd_publish(a) -> int:
    """`make hf-publish`: a closed head publishes the commit its indexes name. An upload
    starts from a closed head only (D113): --allow-stale rehearses and cannot upload."""
    if a.allow_stale and not a.dry_run:
        raise SystemExit(
            "--allow-stale skips the closure check, so it is accepted with --dry-run only "
            f"({FRESH_DECISION}): an upload starts from a head `make release-closure-check` "
            "passes. Nothing was rebuilt, planned or uploaded.")
    print(render_publication(publication()))
    bad = [] if a.allow_stale else check()
    if bad:
        print("\n".join(bad))
        raise SystemExit(
            "HEAD is not a closed release head, so nothing was rebuilt, planned or uploaded. "
            "Follow docs/RELEASE_ORDERING.md from the step named above. To rehearse the "
            "publish of the commit the index names without closing HEAD, pass --allow-stale "
            "--dry-run; that cannot upload.")
    cmd = [sys.executable, "scripts/build_hf_artifacts.py", "publish", "--index", a.index,
           "--dir", a.dir, "--allow-stale"] + (["--dry-run"] if a.dry_run else [])
    return subprocess.run(cmd, cwd=ROOT, check=False).returncode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="where HEAD stands in the closing order")
    s.add_argument("--json", default=None, help="also write the answer here")
    f = sub.add_parser("fresh", help="do the committed indexes describe HEAD's source (make hf-fresh)")
    f.add_argument("--json", default=None, help="also write the answer here")
    f.add_argument("--strict", action="store_true",
                   help="exit by D095's first reading, which is false at every closed head")
    sub.add_parser("invariants", help="what must hold on any branch")
    c = sub.add_parser("close", help="dry-run the publish and write the closure record")
    c.add_argument("--offline", action="store_true", help="do not rebuild or read the remotes")
    sub.add_parser("check", help="HEAD is closed and the committed record is about it")
    p = sub.add_parser("publish", help="publish from a closed head (make hf-publish)")
    p.add_argument("--index", default=HF_INDEX)
    p.add_argument("--dir", default="dist/hf/malha-v2.2")
    p.add_argument("--dry-run", action="store_true", help="stop before the upload")
    p.add_argument("--allow-stale", action="store_true",
                   help="with --dry-run only: rehearse the publish of the commit the index "
                        "names without the closure check; cannot upload (D113)")
    a = ap.parse_args(argv)
    return {"status": cmd_status, "fresh": cmd_fresh, "invariants": cmd_invariants,
            "close": cmd_close,
            "check": cmd_check, "publish": cmd_publish}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
