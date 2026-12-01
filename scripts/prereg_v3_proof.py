"""What can be proved about the `prereg-v3` registration without its tag and without a remote.

`results/v22/prereg_v3_provenance.json` records a local annotated tag that was
never pushed. This script recomputes everything in that record that the tree
can answer, with the standard library only: no git binary, no network, so it
also runs on an extracted archive.

  verify   recompute and print; `--write` writes the proof, the paper macros and
           the generated block of the runbook; `--check` fails when a committed
           generated file is stale, when the record does not match the tree,
           when a supplied object bundle does not hash to the recorded
           identifiers, when a tag named `prereg-v3` exists and is not the
           recorded object, or when prose asserts a date the evidence does not
           carry.
  attest-message
           print the message for a present-day attestation tag (runbook, step B);
           every identifier in it is read from the record.
  export   OWNER SIDE. Read the recorded tag, commit and tree objects from the
           repository that still holds them and write them as a bundle
           (`results/provenance/prereg_v3_objects.json`). Creates no tag, moves
           no ref, sets no date.

Three evidence levels are reachable from the tree and none of them is a date:

  record_mismatch            a recorded hash does not match the tree (fails)
  content_hash_only          the recorded hashes match; the recorded commit and
                             tag identifiers are bare numbers
  recorded_objects_verified  the owner supplied the raw git objects; they hash
                             to the recorded identifiers and their tree holds
                             the registration, the contrasts and the designs
                             that are in this tree

The dates inside git objects are written by whoever makes the object, so even
the last level leaves the tagging time as the authors' statement.

    uv run python scripts/prereg_v3_proof.py verify
    uv run python scripts/prereg_v3_proof.py verify --write
    uv run python scripts/prereg_v3_proof.py verify --check
    python3 scripts/prereg_v3_proof.py export --repo <owner repository> --ack-identity
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAG = "prereg-v3"
RECORD = "results/v22/prereg_v3_provenance.json"
PROOF = "results/provenance/prereg_v3_proof.json"
OBJECTS = "results/provenance/prereg_v3_objects.json"
MACROS = "paper/tables/prereg_v3_proof_macros.tex"
RUNBOOK = "docs/PREREG_V3_TAG_RUNBOOK.md"
PAPER = "paper/malha.tex"
DESIGN_DIR = "results/v22/design"
POOL_DIR = "results/v22/pool"
REGEN_REPORT = "results/v22/generation_reports/determinism_regen.json"
GEN_STATE = "results/v22/generation_reports/git_state_at_generation.txt"
SCHEMA = "malha-prereg-v3-proof/1"
BUNDLE_SCHEMA = "malha-prereg-objects/1"
ATTEST_PREFIX = "prereg-v3-attest-"
BEGIN, END = "<!-- BEGIN GENERATED: prereg_v3_proof -->", "<!-- END GENERATED: prereg_v3_proof -->"
# Prose that may speak about the v3 registration. Frozen files, earlier entries of
# docs/DECISIONS.md, dated reports and files written by other generators are not read.
CLAIM_FILES = [PAPER, ".zenodo.json", "CITATION.cff", "llms.txt", "README.md", "docs/PROVENANCE.md",
               "paper/blog.md", "docs/DATASET-CARD.md", "docs/ENV-CARD.md", "docs/REPRODUCTION.md",
               "release/hf-v2.2/README.md", "release/v22-exploratory/README.md"]
# The runbook is instructions (it has to name the forbidden sentences), so it is not scanned.
UTC = dt.timezone.utc  # noqa: UP017 - datetime.UTC needs 3.11; the runbook runs export with python3
LEVELS = ("record_mismatch", "content_hash_only", "objects_mismatch", "recorded_objects_verified")
HARD_FAIL = {"record_mismatch", "objects_mismatch"}


# ------------------------------------------------------------- git objects, by hand
def object_sha(kind: str, body: bytes) -> str:
    """The identifier git gives an object: SHA-1 over `<kind> <length>\\0<body>`."""
    return hashlib.sha1(f"{kind} {len(body)}".encode() + b"\0" + body).hexdigest()


def blob_sha(data: bytes) -> str:
    return object_sha("blob", data)


def parse_tree(body: bytes) -> dict[str, tuple[str, str]]:
    """name -> (mode, sha) of one raw tree object."""
    out: dict[str, tuple[str, str]] = {}
    i = 0
    while i < len(body):
        sp = body.index(b" ", i)
        nul = body.index(b"\0", sp)
        out[body[sp + 1:nul].decode("utf-8", "surrogateescape")] = (
            body[i:sp].decode(), body[nul + 1:nul + 21].hex())
        i = nul + 21
    return out


def parse_headers(body: bytes) -> dict[str, list[str]]:
    """Header lines of a raw commit or tag object (everything before the blank line)."""
    head = body.split(b"\n\n", 1)[0].decode("utf-8", "replace")
    out: dict[str, list[str]] = {}
    key = None
    for line in head.split("\n"):
        if line.startswith(" ") and key:      # continuation (signatures)
            continue
        key, _, val = line.partition(" ")
        out.setdefault(key, []).append(val)
    return out


def ident_utc(line: str) -> str | None:
    """`Name <mail> 1700000000 -0300` -> the instant in UTC, as the record writes it."""
    m = re.search(r"> (\d+) [+-]\d{4}$", line)
    if not m:
        return None
    return dt.datetime.fromtimestamp(int(m.group(1)), UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def design_digests(data: bytes) -> tuple[str | None, str]:
    """(digest written in the design file, digest recomputed over the rest of it)."""
    body = json.loads(data)
    embedded = body.pop("design_sha256", None)
    return embedded, sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode())


def _read(root: Path, rel: str) -> bytes | None:
    f = root / rel
    return f.read_bytes() if f.is_file() else None


def _row(cid: str, what: str, recorded, recomputed, **more) -> dict:
    return {"id": cid, "what": what, "recorded": recorded, "recomputed": recomputed,
            "ok": recorded is not None and recorded == recomputed, **more}


# ---------------------------------------------------------------- 1. content hashes
def content_checks(root: Path, rec: dict) -> list[dict]:
    reg, con = rec["registration_file"], rec["contrasts_file"]
    reg_b, con_b = _read(root, reg), _read(root, con)
    rows = [
        _row("registration_sha256", f"SHA-256 of {reg}", rec.get("registration_sha256"),
             sha256(reg_b) if reg_b is not None else None, path=reg),
        _row("registration_blob", f"git blob identifier of {reg}", rec.get("registration_blob_sha"),
             blob_sha(reg_b) if reg_b is not None else None, path=reg),
        _row("contrasts_blob", f"git blob identifier of {con}", rec.get("contrasts_blob_sha"),
             blob_sha(con_b) if con_b is not None else None, path=con),
    ]
    for name, want in sorted(rec.get("design_sha256", {}).items()):
        rel = f"{DESIGN_DIR}/{name}"
        data = _read(root, rel)
        embedded, recomputed = design_digests(data) if data is not None else (None, None)
        rows.append(_row(f"design_embedded:{name}", f"digest written inside {rel}", want, embedded, path=rel))
        rows.append(_row(f"design_recomputed:{name}", f"canonical digest recomputed over {rel}", want,
                         recomputed, path=rel))
    return rows


# ------------------------------------------------- 2. what the content hashes bind to
def chain_checks(root: Path, rec: dict) -> list[dict]:
    """Links from the record to the measured pools. Content bindings, not dates."""
    rows = []
    by_slice = {}
    for name, want in sorted(rec.get("design_sha256", {}).items()):
        data = _read(root, f"{DESIGN_DIR}/{name}")
        if data is not None:
            by_slice[json.loads(data).get("slice")] = (name, want, json.loads(data))
    pool = root / POOL_DIR
    for sl in sorted(p.name for p in pool.iterdir() if p.is_dir()) if pool.is_dir() else []:
        man = json.loads((pool / sl / "POOL_MANIFEST.json").read_text())
        name, want, design = by_slice.get(sl, (None, None, {}))
        rel = f"{POOL_DIR}/{sl}/POOL_MANIFEST.json"
        rows.append(_row(f"pool_design:{sl}", f"design digest named by {rel} is the recorded digest of "
                         f"{name}", want, man.get("design_sha256"), path=rel))
        seeds = sorted({w["seed"] for w in design.get("worlds", []) if isinstance(w, dict) and "seed" in w})
        got = sorted({int(k.rsplit("seed", 1)[1]) for k in man.get("world_hashes", {})})
        rows.append(_row(f"pool_seeds:{sl}", f"seeds with a world hash in {rel} are the seeds of the design",
                         _span(seeds), _span(got), path=rel, n_world_hashes=len(man.get("world_hashes", {}))))
    rep = _read(root, REGEN_REPORT)
    if rep is not None:
        r = json.loads(rep)
        n = sum(v.get("worlds_compared", 0) for v in r.values() if isinstance(v, dict))
        bad = sum(len(v.get("world_hash_mismatches", [])) for v in r.values() if isinstance(v, dict))
        rows.append({"id": "regeneration_report", "what": f"{REGEN_REPORT}: committed report of an independent "
                     "regeneration of the pool worlds against the manifests; read here, not rerun "
                     "(`make repro-pool` reruns a sample)", "recorded": None, "recomputed": None,
                     "ok": bool(r.get("pass")) and bad == 0, "worlds_compared": n, "world_hash_mismatches": bad,
                     "path": REGEN_REPORT, "kind": "committed_report"})
    gs = _read(root, GEN_STATE)
    if gs is not None:
        rows.append({"id": "generation_state_names_commit", "what": f"{GEN_STATE} (a text file the authors "
                     "wrote when the pool was generated) names the recorded commit", "recorded":
                     rec.get("commit_sha"), "recomputed": rec.get("commit_sha") if rec.get("commit_sha", "?")
                     in gs.decode("utf-8", "replace") else None, "ok": rec.get("commit_sha", "?")
                     in gs.decode("utf-8", "replace"), "path": GEN_STATE, "kind": "authors_text"})
    return rows


def _span(xs: list[int]) -> str | None:
    if not xs:
        return None
    return f"{xs[0]}-{xs[-1]} ({len(xs)}, {'contiguous' if xs == list(range(xs[0], xs[-1] + 1)) else 'gaps'})"


# ------------------------------------------- 3. the recorded git objects, if supplied
def load_bundle(data: bytes) -> dict[str, tuple[str, bytes]]:
    b = json.loads(data)
    if b.get("schema") != BUNDLE_SCHEMA:
        raise ValueError(f"unknown bundle schema {b.get('schema')!r}")
    return {sha: (o["type"], base64.b64decode(o["b64"])) for sha, o in b["objects"].items()}


def object_checks(root: Path, rec: dict, bundle: bytes | None) -> dict:
    """Does the supplied bundle show that the recorded identifiers name this content?"""
    if bundle is None:
        return {"supplied": False, "file": OBJECTS, "verified": False, "checks": [],
                "note": "No object bundle is in the tree. The recorded tag, commit, tree and parent "
                        "identifiers cannot be recomputed from anything here."}
    rows: list[dict] = []
    try:
        objs = load_bundle(bundle)
    except Exception as e:  # noqa: BLE001 - a malformed bundle is a failed proof, not a crash
        return {"supplied": True, "file": OBJECTS, "verified": False,
                "checks": [{"id": "bundle_readable", "what": f"bundle parses ({type(e).__name__})",
                            "recorded": None, "recomputed": None, "ok": False}]}
    bad_ids = sorted(s for s, (k, body) in objs.items() if object_sha(k, body) != s)
    rows.append({"id": "objects_self_hash", "what": "every object in the bundle hashes to the identifier "
                 "it is filed under", "recorded": len(objs), "recomputed": len(objs) - len(bad_ids),
                 "ok": not bad_ids})

    def get(sha: str | None, kind: str) -> bytes | None:
        o = objs.get(sha or "")
        return o[1] if o and o[0] == kind and sha not in bad_ids else None

    tag_b = get(rec.get("tag_object_sha"), "tag")
    rows.append(_row("tag_object", "the recorded tag object is in the bundle and hashes to its identifier",
                     rec.get("tag_object_sha"), rec.get("tag_object_sha") if tag_b is not None else None))
    th = parse_headers(tag_b) if tag_b is not None else {}
    rows.append(_row("tag_points_at_commit", "the tag object names the recorded commit", rec.get("commit_sha"),
                     (th.get("object") or [None])[0]))
    rows.append(_row("tag_name", "the tag object carries the tag name", rec.get("tag"),
                     (th.get("tag") or [None])[0]))
    rows.append(_row("tagger_date", "tagger time written in the tag object (set by the tagger's clock; "
                     "not an independent time)", rec.get("tagger_date"),
                     ident_utc((th.get("tagger") or [""])[0])))
    com_b = get(rec.get("commit_sha"), "commit")
    rows.append(_row("commit_object", "the recorded commit object is in the bundle and hashes to its identifier",
                     rec.get("commit_sha"), rec.get("commit_sha") if com_b is not None else None))
    ch = parse_headers(com_b) if com_b is not None else {}
    rows.append(_row("commit_tree", "the commit names the recorded tree", rec.get("tree_sha"),
                     (ch.get("tree") or [None])[0]))
    rows.append(_row("commit_parent", "the commit names the recorded parent", rec.get("parent_sha"),
                     (ch.get("parent") or [None])[0]))
    rows.append(_row("commit_date", "committer time written in the commit object (set by the committer's "
                     "clock; not an independent time)", rec.get("commit_date"),
                     ident_utc((ch.get("committer") or [""])[0])))

    def walk(path: str) -> tuple[str | None, dict[str, tuple[str, str]] | None]:
        """(identifier at path, entries of its parent tree) following only verified trees."""
        sha, entries = rec.get("tree_sha"), None
        for part in path.split("/"):
            body = get(sha, "tree")
            if body is None:
                return None, None
            entries = parse_tree(body)
            sha = entries.get(part, (None, None))[1]
            if sha is None:
                return None, entries
        return sha, entries

    paths = [rec["registration_file"], rec["contrasts_file"]] + [
        f"{DESIGN_DIR}/{n}" for n in sorted(rec.get("design_sha256", {}))]
    for p in paths:
        data = _read(root, p)
        rows.append(_row(f"tree_holds:{p}", f"the recorded tree holds {p} with the bytes that are in this tree",
                         blob_sha(data) if data is not None else None, walk(p)[0], path=p))
    # the record says no pool directory existed at tagging; the tree can only speak for what was committed
    parent_seen = get(walk("results/v22")[0], "tree") is not None
    names = sorted(parse_tree(get(walk("results/v22")[0], "tree"))) if parent_seen else []
    measured = [n for n in names if n == "pool" or n.startswith("episodes_")]
    rows.append({"id": "tree_has_no_pool", "what": "the recorded tree has no results/v22/pool and no "
                 "results/v22/episodes_* entry (committed content only; a working directory is not in a tree)",
                 "recorded": [], "recomputed": measured if parent_seen else None,
                 "ok": parent_seen and not measured})
    return {"supplied": True, "file": OBJECTS, "bundle_sha256": sha256(bundle), "n_objects": len(objs),
            "verified": all(r["ok"] for r in rows), "checks": rows,
            "note": "A verified bundle shows that the recorded identifiers are hashes over this "
                    "registration text, these contrasts and these designs, over the recorded parent and "
                    "over the times the authors' machine wrote. It does not show when that was."}


# ------------------------------------------------------------------- the proof file
CLAIMS = {
    "content_hash_only": {
        "shown": [("the registration text, the registered contrasts and the designs in the tree are the ones "
                  "the record describes"),
                  "the pool manifests name the recorded design digests"],
        "not_shown": ["that the recorded commit or tag identifier names this content",
                      "when the registration was written, tagged or committed",
                      "that it preceded the generation of any world or the run of any arm"],
    },
    "recorded_objects_verified": {
        "shown": [("the registration text, the registered contrasts and the designs in the tree are the ones "
                  "the record describes"),
                  "the pool manifests name the recorded design digests",
                  ("the recorded tag and commit identifiers are hashes over that content, the recorded parent "
                  "and the recorded times"),
                  "the committed content of the recorded tree has no pool directory and no episode file"],
        "not_shown": [("when the registration was written, tagged or committed (object times are the "
                      "authors' clock)"),
                      "that it preceded the generation of any world or the run of any arm",
                      "what was in the authors' working directory outside the commit"],
    },
}
CLAIMS["record_mismatch"] = {"shown": [], "not_shown": ["anything: a recorded hash does not match the tree"]}
CLAIMS["objects_mismatch"] = {"shown": [], "not_shown": [("anything from the bundle: it does not hash to the "
                                                         "recorded identifiers or does not hold this content")]}


def build_proof(root: Path = ROOT) -> dict:
    rec_bytes = (root / RECORD).read_bytes()
    rec = json.loads(rec_bytes)
    content = content_checks(root, rec)
    chain = chain_checks(root, rec)
    objects = object_checks(root, rec, _read(root, OBJECTS))
    if not all(r["ok"] for r in content):
        level = "record_mismatch"
    elif not objects["supplied"]:
        level = "content_hash_only"
    else:
        level = "recorded_objects_verified" if objects["verified"] else "objects_mismatch"
    return {
        "schema": SCHEMA,
        "what": "What the tree alone shows about the prereg-v3 registration. Generated by "
                "scripts/prereg_v3_proof.py verify --write from the files named below; not edited by hand. "
                "Recomputed with the standard library only: no git binary, no network, no remote.",
        "tag": rec.get("tag"),
        "record": {"file": RECORD, "sha256": sha256(rec_bytes), "recorded_tag_object_sha": rec.get("tag_object_sha"),
                   "recorded_commit_sha": rec.get("commit_sha"), "recorded_tree_sha": rec.get("tree_sha"),
                   "recorded_parent_sha": rec.get("parent_sha"), "recorded_commit_date": rec.get("commit_date"),
                   "recorded_tagger_date": rec.get("tagger_date"), "recorded_pushed": rec.get("pushed")},
        "evidence_level": level,
        "evidence_levels": list(LEVELS),
        "content": {"n_ok": sum(r["ok"] for r in content), "n": len(content), "checks": content},
        "chain": {"n_ok": sum(r["ok"] for r in chain), "n": len(chain), "checks": chain,
                  "note": "The generator is deterministic, so these links bind the measured pools to the "
                          "registered designs by content. They do not order anything in time."},
        "objects": objects,
        "shown": CLAIMS[level]["shown"],
        "not_shown": CLAIMS[level]["not_shown"],
        "date_statement": "No evidence level this script can reach turns the tagging time into something a "
                          "reader can check. An unattributed sentence that the v3 registration was frozen "
                          "before the pools existed is refused by `verify --check` at every level.",
    }


def evidence_sentence(p: dict, tex: bool = False) -> str:
    f = (lambda s: f"\\path{{{s}}}") if tex else (lambda s: s)
    c, ch, o = p["content"], p["chain"], p["objects"]
    s = (f"The committed proof ({f(PROOF)}, written by {f('scripts/prereg_v3_proof.py')}) recomputes from the "
         f"tree, without git and without a remote, {c['n_ok']} of {c['n']} content hashes of the record and "
         f"{ch['n_ok']} of {ch['n']} links between the record and the pool artifacts. ")
    if p["evidence_level"] == "recorded_objects_verified":
        s += (f"The raw tag, commit and tree objects are in the tree ({f(OBJECTS)}, {o['n_objects']} objects) "
              "and hash to the recorded identifiers, so those identifiers are shown to name this "
              "registration text, these contrasts and these designs; the times inside the objects were "
              "written by the authors' machine and are not an independent date.")
    elif p["evidence_level"] == "content_hash_only":
        s += ("The recorded tag and commit objects are not in the tree, so the recorded identifiers are not "
              "shown to name this content, and nothing here dates it.")
    else:
        s += "THE PROOF FAILS: a recorded value does not match the tree."
    return s


def macros(p: dict) -> str:
    def cmd(name: str, body: str) -> str:
        return f"\\newcommand{{\\{name}}}{{{body}}}\n"
    c, ch = p["content"], p["chain"]
    out = (f"% auto-generated by scripts/prereg_v3_proof.py verify --write from {PROOF} "
           f"(record sha256 {p['record']['sha256'][:16]}) -- do not hand-edit\n")
    out += cmd("prvThreeLevel", p["evidence_level"].replace("_", " "))
    out += cmd("prvThreeContentOk", str(c["n_ok"])) + cmd("prvThreeContentN", str(c["n"]))
    out += cmd("prvThreeChainOk", str(ch["n_ok"])) + cmd("prvThreeChainN", str(ch["n"]))
    out += cmd("prvThreeObjects", "supplied and verified" if p["objects"]["verified"] else
               ("supplied, NOT verified" if p["objects"]["supplied"] else "not supplied"))
    out += cmd("prvThreeEvidence", evidence_sentence(p, tex=True))
    return out


def runbook_block(p: dict) -> str:
    c, ch, o, r = p["content"], p["chain"], p["objects"], p["record"]
    lines = [BEGIN, "", f"Evidence level: **`{p['evidence_level']}`** (levels: "
             + ", ".join(f"`{x}`" for x in p["evidence_levels"]) + ").", "",
             (f"Record `{r['file']}` (SHA-256 `{r['sha256'][:16]}…`): tag object `{r['recorded_tag_object_sha']}`, "
             f"commit `{r['recorded_commit_sha']}`, tree `{r['recorded_tree_sha']}`, recorded tagger time "
             f"{r['recorded_tagger_date']}, `pushed: {str(r['recorded_pushed']).lower()}`."), "",
             "| Check | Result |", "|---|---|"]
    for row in c["checks"] + ch["checks"] + o["checks"]:
        lines.append(f"| {row['what']} | {'ok' if row['ok'] else 'FAIL'} |")
    lines += ["", (f"Content hashes: {c['n_ok']} of {c['n']}. Links to the pools: {ch['n_ok']} of {ch['n']}. "
              f"Object bundle: {'verified, ' + str(o['n_objects']) + ' objects' if o['verified'] else ('SUPPLIED, NOT VERIFIED' if o['supplied'] else 'not supplied')}."),
              "", "Shown:", ""] + [f"- {s}" for s in p["shown"]] + ["", "Not shown:", ""] + [
        f"- {s}" for s in p["not_shown"]] + ["", END]
    return "\n".join(lines)


def generated(root: Path = ROOT) -> dict[str, str]:
    p = build_proof(root)
    return {PROOF: json.dumps(p, indent=1) + "\n", MACROS: macros(p)}


# ------------------------------------------------------------------ wording gate
V3 = (r"prereg-v3|PRE-REGISTRATION-V3|v2\.2 registration|v3 registration|third registration|"
      r"registration frozen|registration (?:was )?(?:made|tagged|written)")
TEMPORAL = (r"(?:frozen|registered|tagged|fixed|made|written|committed|sealed)\s+(?:\S+\s+){0,3}?before\b|"
            r"\bpredat(?:es|ed|ing)\b|\bprior to (?:the|any) (?:pool|world|run|measurement)|"
            r"before (?:the|any) (?:regenerated )?(?:pool|pools|world|worlds|run|runs|episode|arm)\b")
ATTRIB = (r"authors[’']? (?:account|statement|record)|authors state|authors say|by the authors|"
          r"is the authors|cannot be (?:checked|verified)|can ?not (?:be )?check|not (?:checkable|verifiable)|"
          r"not by date|its date cannot|refus(?:es|ed|al)|unattributed|rests on|does not (?:show|date|order)|"
          r"not shown|says nothing about")
NEG = r"\b(?:not|no|nor|never|neither|without|cannot|weaker than|un(?:signed|pushed))\b"
STRONG = [
    (r"\bimmutabl", "calls the v3 registration immutable"),
    (r"time-?stamped|\btimestamp(?:s|ing)?\b", "speaks of a timestamp for the v3 registration"),
    (r"publicly (?:pre-?)?regist", "calls the v3 registration public"),
    (r"\b(?:gpg-|ssh-)?signed\b", "calls the v3 tag signed"),
    (r"tag (?:proves|shows|establishes|demonstrates|certifies)", "says the tag proves something"),
    (r"verifiabl[ye] (?:frozen|registered|pre-?registered)|independently (?:dated|verif)", ("says the v3 freeze "
     "is independently verifiable")),
]


def _prose(rel: str, text: str) -> str:
    if rel.endswith(".tex"):
        text = "\n".join(re.sub(r"(?<!\\)%.*", "", ln) for ln in text.splitlines())
    if rel.endswith(".md"):                      # fenced code is commands, not claims
        text = re.sub(r"(?s)```.*?```", " ", text)
        text = re.sub(r"(?m)^\s*(?:[-*]|\d+\.)\s+", ". ", text)  # a list item is its own sentence
    return " ".join(text.split())


def sentences_of(text: str) -> list[str]:
    """Split after sentence punctuation (and any closing brace or quote) and at table bars.
    Abbreviations split too; that only narrows what one sentence is taken to say."""
    return [s for s in re.split(r"(?<=[.!?;])[})'\"`*]*\s+|\s\|\s", text) if s]


def wording_problems(root: Path = ROOT, files: list[str] | None = None) -> list[str]:
    """Sentences that give the v3 registration a date or a strength the proof does not carry."""
    out = []
    for rel in files or CLAIM_FILES:
        f = root / rel
        if not f.is_file():
            continue
        prev = ""
        for s in sentences_of(_prose(rel, f.read_text())):
            named, before, prev = re.search(V3, s, re.IGNORECASE), prev, s
            if not named:
                # D088: the registration named in one sentence and dated in the next. The pair is
                # read as one statement, and an attribution in either half clears it.
                pair = f"{before} {s}"
                if (re.search(V3, before, re.IGNORECASE) and re.search(TEMPORAL, s, re.IGNORECASE)
                        and not re.search(ATTRIB, pair, re.IGNORECASE)):
                    out.append(f"{rel}: dates the v3 registration in the sentence after the one that names "
                               f"it, without saying whose statement that is: '{pair[:200]}'")
                continue
            if re.search(TEMPORAL, s, re.IGNORECASE) and not re.search(ATTRIB, s, re.IGNORECASE):
                out.append(f"{rel}: dates the v3 registration without saying whose statement that is: "
                           f"'{s[:140]}'")
            for pat, why in STRONG:
                if re.search(pat, s, re.IGNORECASE) and not re.search(NEG, s, re.IGNORECASE):
                    out.append(f"{rel}: {why}: '{s[:140]}'")
    return out


# --------------------------------------------------------- live observation of tags
def _git(root: Path, *args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    except OSError:
        return 127, ""
    return r.returncode, r.stdout.strip()


def tag_identity(root: Path = ROOT) -> dict:
    """If a tag named prereg-v3 is in this clone, is it the recorded object? Clone-dependent; not written."""
    rec = json.loads((root / RECORD).read_text())
    rc, obj = _git(root, "rev-parse", "--verify", "--quiet", f"refs/tags/{TAG}")
    out: dict = {"git_available": rc != 127, "tag_in_clone": rc == 0 and bool(obj)}
    if out["tag_in_clone"]:
        _, commit = _git(root, "rev-parse", f"{TAG}^{{commit}}")
        out.update({"tag_object_sha": obj, "commit_sha": commit,
                    "is_recorded_object": obj == rec.get("tag_object_sha") and commit == rec.get("commit_sha")})
    _, names = _git(root, "tag", "-l", f"{ATTEST_PREFIX}*")
    att = []
    for name in names.split():
        _, kind = _git(root, "cat-file", "-t", f"refs/tags/{name}")
        _, body = _git(root, "cat-file", "-p", f"refs/tags/{name}")
        vrc, _ = _git(root, "verify-tag", name)
        att.append({"tag": name, "annotated": kind == "tag",
                    "names_registration_sha256": rec.get("registration_sha256", "?") in body,
                    "names_recorded_tag_object": rec.get("tag_object_sha", "?") in body,
                    "signature_verifies_with_local_keys": vrc == 0})
    out["attestation_tags"] = att
    return out


# ----------------------------------------------------------------------- commands
def problems(root: Path = ROOT, live: bool = True) -> list[str]:
    out = []
    p = build_proof(root)
    if p["evidence_level"] in HARD_FAIL:
        bad = [r["id"] for r in p["content"]["checks"] + p["objects"]["checks"] if not r["ok"]]
        out.append(f"{RECORD}: evidence level {p['evidence_level']} ({', '.join(bad)})")
    for r in p["chain"]["checks"]:
        if not r["ok"]:
            out.append(f"{r.get('path', POOL_DIR)}: {r['id']} does not hold")
    for rel, body in generated(root).items():
        f = root / rel
        if not f.is_file():
            out.append(f"{rel}: missing (run verify --write)")
        elif f.read_text() != body:
            out.append(f"{rel}: stale (run verify --write)")
    rb = root / RUNBOOK
    if not rb.is_file() or runbook_block(p) not in rb.read_text():
        out.append(f"{RUNBOOK}: generated block is missing or stale (run verify --write)")
    paper = root / PAPER
    if paper.is_file():
        tex = _prose(PAPER, paper.read_text())
        for needle in ("\\input{tables/prereg_v3_proof_macros}", "\\prvThreeEvidence"):
            if needle not in tex:
                out.append(f"{PAPER}: does not use {needle}")
        defined = set(re.findall(r"\\newcommand\{(\\prvThree[A-Za-z]+)\}", macros(p)))
        for name in sorted(set(re.findall(r"\\prvThree[A-Za-z]+", tex)) - defined):
            out.append(f"{PAPER}: uses {name}, which the generator does not define")
    out += wording_problems(root)
    if live:
        t = tag_identity(root)
        if t.get("tag_in_clone") and not t.get("is_recorded_object"):
            out.append(f"a tag named {TAG} is in this clone and is NOT the recorded object "
                       f"({t.get('tag_object_sha')} against {p['record']['recorded_tag_object_sha']}): a tag "
                       f"made later under the registered name; delete it and see {RUNBOOK}")
    return out


def cmd_verify(a) -> int:
    root = ROOT
    p = build_proof(root)
    print(f"{TAG}: evidence level {p['evidence_level']}")
    for sec in ("content", "chain"):
        print(f"  {sec}: {p[sec]['n_ok']} of {p[sec]['n']}")
        for r in p[sec]["checks"]:
            if not r["ok"]:
                print(f"    FAIL {r['id']}: recorded {r['recorded']} recomputed {r['recomputed']}")
    o = p["objects"]
    print("  objects:", "not supplied" if not o["supplied"] else
          f"{sum(r['ok'] for r in o['checks'])} of {len(o['checks'])}")
    for r in o["checks"]:
        if not r["ok"]:
            print(f"    FAIL {r['id']}: recorded {r['recorded']} recomputed {r['recomputed']}")
    t = tag_identity(root)
    if not t["git_available"]:
        print("  live: git not available; tags not observed")
    elif t["tag_in_clone"]:
        print(f"  live: a tag {TAG} is in this clone and is "
              f"{'the recorded object' if t['is_recorded_object'] else 'NOT the recorded object'}")
    else:
        print(f"  live: no tag {TAG} in this clone")
    for x in t["attestation_tags"]:
        print(f"  live: attestation tag {x['tag']}: annotated={x['annotated']} names the registration "
              f"hash={x['names_registration_sha256']} names the recorded tag object="
              f"{x['names_recorded_tag_object']} signature verifies here={x['signature_verifies_with_local_keys']}")
    if a.write:
        for rel, body in generated(root).items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(body)
            print("wrote", rel)
        rb = root / RUNBOOK
        doc = rb.read_text()
        i, j = doc.index(BEGIN), doc.index(END) + len(END)
        rb.write_text(doc[:i] + runbook_block(p) + doc[j:])
        print("wrote the generated block of", RUNBOOK)
    rc = 1 if p["evidence_level"] in HARD_FAIL else 0
    if a.check:
        bad = problems(root)
        for b in bad:
            print("FAIL", b)
        rc = 1 if bad else rc
    print("prereg-v3 proof:", "FAIL" if rc else "ok")
    return rc


def export_bundle(repo: Path, rec: dict) -> tuple[dict, list[str]]:
    """Read the recorded objects from `repo`. Read-only: rev-parse and cat-file."""
    def raw(kind: str, sha: str) -> bytes:
        r = subprocess.run(["git", "-C", str(repo), "cat-file", kind, sha], capture_output=True, check=False)
        if r.returncode:
            raise SystemExit(f"object {sha} ({kind}) is not in {repo}")
        return r.stdout

    objs: dict[str, tuple[str, bytes]] = {}
    tag_sha = rec["tag_object_sha"]
    objs[tag_sha] = ("tag", raw("tag", tag_sha))
    com = rec["commit_sha"]
    objs[com] = ("commit", raw("commit", com))
    tree = parse_headers(objs[com][1])["tree"][0]
    paths = [rec["registration_file"], rec["contrasts_file"], f"{POOL_DIR}/x"] + [
        f"{DESIGN_DIR}/{n}" for n in sorted(rec.get("design_sha256", {}))]
    for p in paths:
        sha = tree
        for part in p.split("/"):
            if sha not in objs:
                objs[sha] = ("tree", raw("tree", sha))
            mode, sha = parse_tree(objs[sha][1]).get(part, (None, None))
            if sha is None or mode != "40000":
                break
    idents = sorted({ln for k, (kind, body) in objs.items() if kind in ("tag", "commit")
                     for key in ("author", "committer", "tagger") for ln in parse_headers(body).get(key, [])})
    bundle = {"schema": BUNDLE_SCHEMA, "tag": rec["tag"],
              "what": "Raw git objects of the recorded prereg-v3 tag, exported by scripts/prereg_v3_proof.py "
                      "export from the repository that holds them. Each is filed under its identifier; the "
                      "verifier recomputes every identifier. Tree objects list file names of the tagged "
                      "commit; the tag and commit objects carry the author's name and address.",
              "objects": {s: {"type": k, "b64": base64.b64encode(b).decode()} for s, (k, b) in sorted(objs.items())}}
    return bundle, idents


def cmd_export(a) -> int:
    rec = json.loads((ROOT / RECORD).read_text())
    repo = Path(a.repo).resolve()
    rc, obj = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{TAG}")
    if rc or obj != rec["tag_object_sha"]:
        print(f"refusing: refs/tags/{TAG} in {repo} is {obj or 'absent'}, the record says {rec['tag_object_sha']}. "
              f"Do not recreate the tag; see {RUNBOOK}, case C.")
        return 1
    bundle, idents = export_bundle(repo, rec)
    data = (json.dumps(bundle, indent=1) + "\n").encode()
    res = object_checks(ROOT, rec, data)
    for r in res["checks"]:
        print(("ok  " if r["ok"] else "FAIL"), r["id"])
    if not res["verified"]:
        print("refusing: the objects do not verify against the record and this tree; nothing written")
        return 1
    names = sorted({n for k, o in load_bundle(data).items() if o[0] == "tree" for n in parse_tree(o[1])})
    print(f"\nThe bundle would disclose {len(names)} file and directory names of the tagged commit and "
          f"these identity lines (they are inside base64, where the privacy gate does not read):")
    for ln in idents:
        print("   ", ln)
    if a.list_names:
        for n in names:
            print("   ", n)
    if not a.ack_identity:
        print("\nnothing written. Re-run with --ack-identity once you accept publishing the lines above "
              "(--list-names prints the file names).")
        return 2
    out = Path(a.out) if a.out else ROOT / OBJECTS
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"\nwrote {out} ({len(bundle['objects'])} objects). Next: verify --write, rebuild the PDFs, commit.")
    return 0


def attest_message(root: Path = ROOT) -> str:
    """Message for a present-day attestation tag. Every identifier comes from the record and the proof."""
    p = build_proof(root)
    r = p["record"]
    rec = json.loads((root / RECORD).read_text())
    return "\n".join([
        "malha prereg-v3: attestation made on the date of this tag, not on the date of the registration",
        "",
        f"registration file: {rec['registration_file']}",
        f"registration sha256: {rec['registration_sha256']}",
        f"registration git blob: {rec['registration_blob_sha']}",
        f"contrasts git blob: {rec['contrasts_blob_sha']}",
        *[f"design sha256 {n}: {d}" for n, d in sorted(rec.get("design_sha256", {}).items())],
        f"recorded tag object: {r['recorded_tag_object_sha']}",
        f"recorded commit: {r['recorded_commit_sha']}",
        f"recorded tagger time (authors' clock): {r['recorded_tagger_date']}",
        f"evidence level when this tag was made: {p['evidence_level']}",
        "",
        "This tag is not the registration tag. It says that on its own date the signer held the content",
        "above. It does not say when the registration was written.", ""])


def cmd_attest(_a) -> int:
    p = build_proof(ROOT)
    if p["evidence_level"] in HARD_FAIL:
        print("refusing: the proof fails; there is nothing to attest")
        return 1
    sys.stdout.write(attest_message(ROOT))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify")
    v.add_argument("--write", action="store_true")
    v.add_argument("--check", action="store_true")
    v.set_defaults(fn=cmd_verify)
    e = sub.add_parser("export")
    e.add_argument("--repo", required=True, help="the repository that still holds the recorded tag")
    e.add_argument("--out")
    e.add_argument("--ack-identity", action="store_true")
    e.add_argument("--list-names", action="store_true")
    e.set_defaults(fn=cmd_export)
    sub.add_parser("attest-message").set_defaults(fn=cmd_attest)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
