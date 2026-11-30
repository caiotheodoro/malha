"""Release hygiene gates and tag provenance audit (D059).

Four checks, each a program with an exit code; none reads or prints a secret.

  keys     key-shaped strings (provider API keys, tokens, private-key blocks,
           credential-like assignments) in tracked and untracked-unignored files
  privacy  e-mail addresses, machine home paths, provider workspace ids and
           file kinds that must never be tracked (.env, weights, key files)
  tags     which registration tags this clone can actually verify, and what is
           checkable by content hash when a tag is absent
  frozen   frozen files unchanged against a base ref

    uv run python scripts/release_gate.py keys
    uv run python scripts/release_gate.py privacy
    uv run python scripts/release_gate.py tags [--remote origin] [--write] [--check]
    uv run python scripts/release_gate.py frozen --base <ref>
    uv run python scripts/release_gate.py all

A finding is reported as path:line, rule name, length and a short SHA-256 of
the matched text, never the text. An accepted finding is an entry in
``scripts/release_gate_allowlist.json`` keyed by that digest, with a reason.

``tags --write`` records the observation in ``results/provenance/tag_audit.json``
and regenerates the marked block of ``docs/PROVENANCE.md``. A tag that is
absent is recorded as absent: nothing here creates, moves or pushes a tag.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = "scripts/release_gate_allowlist.json"
AUDIT = "results/provenance/tag_audit.json"
PROVENANCE_DOC = "docs/PROVENANCE.md"
BEGIN, END = "<!-- BEGIN GENERATED: tag_audit -->", "<!-- END GENERATED: tag_audit -->"

# Frozen by the contract (AGENTS.md rule 2). Sealed result inputs are listed
# separately because they are frozen by the registrations, not by CONTRACTS.
FROZEN_PATHS = ["src", "taxonomy.json", "CONTRACTS.md", "AGENTS.md",
                "PRE-REGISTRATION.md", "PRE-REGISTRATION-V2.md", "PRE-REGISTRATION-V3.md"]
SEALED_PATHS = ["results/v22/prereg_v3_provenance.json", "results/v22/prereg_v3_contrasts.json",
                "results/v22/design", "results/v22/episodes_v22.jsonl",
                "results/v22/episodes_frontier.jsonl", "results/v2/episodes_v21.jsonl",
                "results/v2/episodes_api.jsonl"]

# ---------------------------------------------------------------- key shapes
# Patterns are written so that this file does not match itself.
_B = rb"(?<![A-Za-z0-9_\-])"
KEY_RULES: list[tuple[str, re.Pattern[bytes]]] = [
    ("openai_style_sk", re.compile(_B + rb"sk-(?:proj-|ant-|or-v1-|svcacct-)?[A-Za-z0-9_\-]{20,}")),
    ("aws_access_key_id", re.compile(_B + rb"(?:AKIA|ASIA)[0-9A-Z]{16}(?![0-9A-Z])")),
    ("github_token", re.compile(_B + rb"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("github_fine_grained", re.compile(_B + rb"github_pat_[A-Za-z0-9_]{22,}")),
    ("huggingface_token", re.compile(_B + rb"hf_[A-Za-z0-9]{30,}")),
    ("google_api_key", re.compile(_B + rb"AIza[0-9A-Za-z_\-]{35}")),
    ("slack_token", re.compile(_B + rb"xox[abeprs]-[A-Za-z0-9\-]{10,}")),
    ("groq_key", re.compile(_B + rb"gsk_[A-Za-z0-9]{40,}")),
    ("replicate_token", re.compile(_B + rb"r8_[A-Za-z0-9]{30,}")),
    ("modal_token", re.compile(_B + rb"a[ks]-[A-Za-z0-9]{20,}(?![A-Za-z0-9\-])")),
    ("kaggle_token", re.compile(_B + rb"KGAT_[A-Za-z0-9]{20,}")),
    ("vercel_token", re.compile(_B + rb"vc[a-z]_[A-Za-z0-9]{24,}")),
    ("zhipu_style_key", re.compile(_B + rb"[0-9a-f]{32}\.[A-Za-z0-9]{16}(?![A-Za-z0-9])")),
    ("jwt", re.compile(_B + rb"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{6,}")),
    ("private_key_block", re.compile(rb"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
    ("bearer_literal", re.compile(rb"(?i)\bbearer\s+[A-Za-z0-9_\-\.=+/]{24,}")),
    ("url_userinfo", re.compile(rb"[a-z][a-z0-9+.\-]*://[^\s/:@'\"]+:[^\s/@'\"{}$<>]{6,}@")),
]
# name = "value" where the name says credential and the value looks random.
_ASSIGN = re.compile(
    rb"(?i)\b([A-Za-z0-9_\-]*(?:api[_\-]?key|secret|token|passw(?:or)?d|credential|auth)[A-Za-z0-9_\-]*)"
    rb"[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9_\-/+=.]{24,})")
_PLACEHOLDER = re.compile(rb"(?i)redacted|example|placeholder|changeme|your[_\-]|xxxx|dummy|<|\$\{")
MIN_ENTROPY = 3.5  # bits per character of the candidate value


def entropy(b: bytes) -> float:
    n = len(b)
    return -sum(c / n * math.log2(c / n) for c in Counter(b).values()) if n else 0.0


def _random_looking(v: bytes) -> bool:
    if _PLACEHOLDER.search(v):
        return False
    classes = sum(bool(re.search(p, v)) for p in (rb"[a-z]", rb"[A-Z]", rb"[0-9]"))
    if classes < 2 or not re.search(rb"[0-9]", v):
        return False
    if re.fullmatch(rb"[0-9a-f]{40}|[0-9a-f]{64}", v):  # a git or sha256 digest
        return False
    if b"/" in v and re.search(rb"\.[a-z]{2,5}$", v):  # a path
        return False
    return entropy(v) >= MIN_ENTROPY


def digest(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def is_text(b: bytes) -> bool:
    return b"\0" not in b[:8192]


def scan_keys(path: str, data: bytes) -> list[dict]:
    """Key-shaped findings in one file. Prefixed shapes are searched in every
    file, binary included; the credential-assignment rule only in text."""
    out: list[dict] = []
    seen: set[tuple[int, int]] = set()

    def add(rule: str, m_start: int, m_end: int, text: bytes) -> None:
        if (m_start, m_end) in seen:
            return
        seen.add((m_start, m_end))
        out.append({"path": path, "line": data.count(b"\n", 0, m_start) + 1, "rule": rule,
                    "length": len(text), "sha256_12": digest(text)[:12]})

    for rule, pat in KEY_RULES:
        for m in pat.finditer(data):
            add(rule, m.start(), m.end(), m.group(0))
    if is_text(data):
        for m in _ASSIGN.finditer(data):
            if _random_looking(m.group(2)):
                add("credential_assignment", m.start(2), m.end(2), m.group(2))
    return out


# ------------------------------------------------------------------- privacy
EMAIL = re.compile(rb"(?<![A-Za-z0-9._%+\-/])[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b")
HOME_PATH = re.compile(rb"(?:/Users/|/home/|[A-Za-z]:\\\\?Users\\\\?)[A-Za-z0-9._\-]+")
WRK = re.compile(rb"wrk_(?!REDACTED\b|X\b)[A-Za-z0-9]+")
_HOME_OK = re.compile(rb"^/home/(?:user|runner|app|<[a-z]+>)$|^/Users/(?:<[a-z]+>|you|me|user)$")
FORBIDDEN_TRACKED = [
    ("dotenv", re.compile(r"(^|/)\.env(\.(?!template$)[^/]*)?$")),
    ("private_dir", re.compile(r"^docs/private/")),
    ("key_file", re.compile(r"(\.pem|\.p12|\.pfx|\.key|\.keystore)$|(^|/)id_(rsa|ed25519|ecdsa|dsa)(\.pub)?$")),
    ("credentials_file", re.compile(r"(^|/)(\.netrc|\.npmrc|\.pypirc|kaggle\.json|credentials(\.json)?|token\.json)$")),
    ("model_weights", re.compile(r"\.(safetensors|gguf|ckpt|pt|pth)$")),
    ("trajectory_store", re.compile(r"^results/(v22/(traj|frontier_traj)|v2/(traj|pool|train_pool))/.")),
]


def scan_privacy(path: str, data: bytes) -> list[dict]:
    out: list[dict] = []
    for rule, pat in FORBIDDEN_TRACKED:
        if pat.search(path):
            out.append({"path": path, "line": 0, "rule": f"forbidden_path:{rule}",
                        "length": len(path), "sha256_12": digest(path.encode())[:12]})
    if not is_text(data):
        return out
    for rule, pat in (("email", EMAIL), ("home_path", HOME_PATH), ("workspace_id", WRK)):
        for m in pat.finditer(data):
            text = m.group(0)
            if rule == "home_path" and _HOME_OK.match(text):
                continue
            if rule == "email" and text.startswith(b"git@"):  # an SSH remote, not a mailbox
                continue
            out.append({"path": path, "line": data.count(b"\n", 0, m.start()) + 1, "rule": rule,
                        "length": len(text), "sha256_12": digest(text)[:12]})
    return out


# ------------------------------------------------------------------ file sets
def git(*args: str, check: bool = True, root: Path = ROOT) -> str:
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if check and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.strip() if r.returncode == 0 else ""


def worktree_files(root: Path = ROOT, untracked: bool = True) -> Iterator[tuple[str, bytes]]:
    """Tracked files as they are on disk, plus untracked files git would add."""
    args = ["ls-files", "-z", "--cached"]
    if untracked:
        args += ["--others", "--exclude-standard"]
    raw = subprocess.run(["git", *args], cwd=root, capture_output=True, check=True).stdout
    for p in sorted({x for x in raw.decode().split("\0") if x}):
        f = root / p
        if f.is_file() and not f.is_symlink():
            yield p, f.read_bytes()


def load_allowlist(root: Path = ROOT) -> dict[tuple[str, str, str], str]:
    f = root / ALLOWLIST
    if not f.exists():
        return {}
    return {(e["path"], e["rule"], e["sha256_12"]): e["reason"]
            for e in json.loads(f.read_text())["allow"]}


def run_scan(files: Iterable[tuple[str, bytes]], scanner, allow: dict) -> tuple[list[dict], list[dict], int]:
    bad, accepted, n = [], [], 0
    for path, data in files:
        n += 1
        if path == ALLOWLIST:
            continue
        for f in scanner(path, data):
            key = (f["path"], f["rule"], f["sha256_12"])
            wild = ("*", f["rule"], f["sha256_12"])
            (accepted if key in allow or wild in allow else bad).append(f)
    return bad, accepted, n


def report(name: str, bad: list[dict], accepted: list[dict], n: int) -> int:
    for f in bad:
        print(f"FOUND {f['path']}:{f['line']} rule={f['rule']} len={f['length']} sha256_12={f['sha256_12']}")
    print(f"{name} gate: {'FAIL' if bad else 'ok'} "
          f"({n} files, {len(bad)} findings, {len(accepted)} allowlisted)")
    return 1 if bad else 0


def cmd_keys(_a=None) -> int:
    return report("key-shape", *run_scan(worktree_files(), scan_keys, load_allowlist()))


def cmd_privacy(_a=None) -> int:
    return report("privacy", *run_scan(worktree_files(), scan_privacy, load_allowlist()))


# ----------------------------------------------------------------- tag audit
TAGS = [
    {"tag": "prereg-v1", "registration_file": "PRE-REGISTRATION.md"},
    {"tag": "prereg-v2", "registration_file": "PRE-REGISTRATION-V2.md"},
    {"tag": "prereg-v3", "registration_file": "PRE-REGISTRATION-V3.md",
     "recorded_provenance": "results/v22/prereg_v3_provenance.json"},
    {"tag": "v2.1-corrected-artifacts", "registration_file": None},
]


def _remote_slug(url: str) -> str:
    """host/owner/repo with credentials, proxies and .git removed."""
    u = re.sub(r"^[a-z+]+://", "", url)
    u = u.split("@", 1)[-1]
    m = re.search(r"((?:github|gitlab|bitbucket)\.[a-z]+)[:/](.+?)(?:\.git)?/?$", u)
    return f"{m.group(1)}/{m.group(2)}" if m else "unrecognised-remote"


def _design_sha(root: Path, name: str) -> tuple[str | None, str | None]:
    """(embedded, recomputed) canonical digest of a committed design file."""
    f = root / "results/v22/design" / name
    if not f.exists():
        return None, None
    body = json.loads(f.read_text())
    embedded = body.pop("design_sha256", None)
    canon = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    return embedded, digest(canon)


def audit_tags(root: Path = ROOT, remote: str | None = None) -> dict:
    head = git("rev-parse", "HEAD", root=root)
    remote_tags: dict[str, str] | None = None
    remote_slug = None
    if remote:
        url = git("remote", "get-url", remote, check=False, root=root)
        out = git("ls-remote", "--tags", remote, check=False, root=root) if url else ""
        if url:
            remote_slug = _remote_slug(url)
            remote_tags = {}
            for line in out.splitlines():
                sha, ref = line.split("\t")
                name = ref.removeprefix("refs/tags/")
                if name.endswith("^{}"):
                    remote_tags[name[:-3]] = sha  # peeled commit wins
                else:
                    remote_tags.setdefault(name, sha)
    rows = []
    for spec in TAGS:
        tag, reg = spec["tag"], spec["registration_file"]
        row: dict = {"tag": tag, "registration_file": reg}
        obj = git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}", check=False, root=root)
        row["present_in_this_clone"] = bool(obj)
        if remote_tags is not None:
            row["present_on_remote"] = tag in remote_tags
        head_blob = git("rev-parse", "--verify", "--quiet", f"HEAD:{reg}", check=False, root=root) if reg else ""
        if reg:
            row["registration_blob_at_head"] = head_blob or None
        if obj:
            kind = git("cat-file", "-t", obj, root=root)
            commit = git("rev-parse", f"{tag}^{{commit}}", root=root)
            row.update({
                "tag_kind": "annotated" if kind == "tag" else "lightweight",
                "commit_sha": commit,
                "commit_date": git("log", "-1", "--format=%cI", commit, root=root),
                "ancestor_of_head": subprocess.run(
                    ["git", "merge-base", "--is-ancestor", commit, head], cwd=root, check=False).returncode == 0,
                "shares_history_with_head": bool(git("merge-base", commit, head, check=False, root=root)),
            })
            if remote_tags is not None and tag in remote_tags:
                row["remote_matches_local"] = remote_tags[tag] in (obj, commit)
            if reg:
                tag_blob = git("rev-parse", "--verify", "--quiet", f"{tag}:{reg}", check=False, root=root)
                row["registration_blob_at_tag"] = tag_blob or None
                row["frozen_text_identical_to_tag"] = bool(tag_blob) and tag_blob == head_blob
        rec_path = spec.get("recorded_provenance")
        if rec_path and (root / rec_path).exists():
            rec = json.loads((root / rec_path).read_text())
            reg_bytes = (root / reg).read_bytes()
            designs = {}
            for name, want in sorted(rec.get("design_sha256", {}).items()):
                embedded, recomputed = _design_sha(root, name)
                designs[name] = bool(embedded) and embedded == want == recomputed
            contrasts = rec.get("contrasts_file")
            row["recorded_provenance"] = {
                "file": rec_path,
                "recorded_commit_sha": rec.get("commit_sha"),
                "recorded_tag_object_sha": rec.get("tag_object_sha"),
                "recorded_tagger_date": rec.get("tagger_date"),
                "recorded_pushed": rec.get("pushed"),
                "recorded_commit_object_in_this_clone": subprocess.run(
                    ["git", "cat-file", "-e", f"{rec.get('commit_sha')}^{{commit}}"],
                    cwd=root, capture_output=True, check=False).returncode == 0,
                "registration_blob_matches_record": head_blob == rec.get("registration_blob_sha"),
                "registration_sha256_matches_record": digest(reg_bytes) == rec.get("registration_sha256"),
                "contrasts_blob_matches_record": bool(contrasts) and git(
                    "rev-parse", "--verify", "--quiet", f"HEAD:{contrasts}", check=False, root=root
                ) == rec.get("contrasts_blob_sha"),
                "design_digests_match_record": designs,
            }
        row["status"] = _status(row)
        rows.append(row)
    return {
        "what": "Observation of which registration tags a clone can verify. Generated by "
                "scripts/release_gate.py tags --write; not edited by hand.",
        "observed_at_head": head,
        "observed_at_head_note": "the commit checked out when the audit ran; the commit that "
                                 "carries this file is a descendant (a commit cannot contain its own hash)",
        "head_commit_count": int(git("rev-list", "--count", "HEAD", root=root)),
        "shallow_clone": git("rev-parse", "--is-shallow-repository", root=root) == "true",
        "remote": remote_slug,
        "tags": rows,
    }


def _status(row: dict) -> str:
    rec = row.get("recorded_provenance")
    if row["present_in_this_clone"]:
        if row.get("registration_file") and not row.get("frozen_text_identical_to_tag"):
            return "tag_present_text_differs"
        if row["ancestor_of_head"]:
            return "tag_present_in_history"
        return ("tag_present_not_ancestor" if row["shares_history_with_head"]
                else "tag_present_outside_history")
    if rec:
        ok = (rec["registration_blob_matches_record"] and rec["registration_sha256_matches_record"]
              and rec["contrasts_blob_matches_record"]
              and all(rec["design_digests_match_record"].values()))
        return "tag_absent_content_hash_only" if ok else "tag_absent_record_mismatch"
    return "tag_absent"


STATUS_TEXT = {
    "tag_present_in_history": "tag present; its commit is an ancestor of this revision",
    "tag_present_outside_history": "tag present, but its commit shares no ancestry with this "
                                   "revision: it dates a different history, not this one",
    "tag_present_not_ancestor": "tag present on a side branch: its commit is related to this revision "
                                "but is not one of its ancestors",
    "tag_present_text_differs": "tag present, and the registration text at the tag DIFFERS from this revision",
    "tag_absent_content_hash_only": "tag ABSENT; only the content hashes recorded in the tree can be "
                                    "checked, and they match",
    "tag_absent_record_mismatch": "tag ABSENT and the recorded content hashes DO NOT match the tree",
    "tag_absent": "tag ABSENT; nothing to check",
}
HARD_FAIL = {"tag_present_text_differs", "tag_absent_record_mismatch"}


def render_block(a: dict) -> str:
    def yn(v) -> str:
        return {True: "yes", False: "no", None: "not checked"}[v]

    lines = [BEGIN, "",
             f"Observed at `{a['observed_at_head'][:12]}` ({a['head_commit_count']} commits reachable, "
             f"{'shallow' if a['shallow_clone'] else 'full'} clone)"
             + (f", remote `{a['remote']}`." if a["remote"] else ", remote not queried."), "",
             ("| Tag | In this clone | On the remote | Kind | Tagged commit | Ancestor of this revision "
              "| Frozen text identical at tag |"),
             "|---|---|---|---|---|---|---|"]
    for r in a["tags"]:
        lines.append("| `{}` | {} | {} | {} | {} | {} | {} |".format(
            r["tag"], yn(r["present_in_this_clone"]), yn(r.get("present_on_remote")),
            r.get("tag_kind", "—"),
            f"`{r['commit_sha'][:12]}` ({r['commit_date']})" if r.get("commit_sha") else "—",
            yn(r["ancestor_of_head"]) if "ancestor_of_head" in r else "—",
            yn(r["frozen_text_identical_to_tag"]) if "frozen_text_identical_to_tag" in r else "—"))
    lines.append("")
    for r in a["tags"]:
        lines.append(f"- `{r['tag']}`: {STATUS_TEXT[r['status']]}.")
        rec = r.get("recorded_provenance")
        if rec:
            d = rec["design_digests_match_record"]
            lines.append(
                f"  Recorded in `{rec['file']}`: commit `{rec['recorded_commit_sha'][:12]}`, tagged "
                f"{rec['recorded_tagger_date']}, `pushed: {str(rec['recorded_pushed']).lower()}`. "
                f"That commit object is {'present' if rec['recorded_commit_object_in_this_clone'] else 'not present'} "
                f"in this clone. Registration blob matches the record: "
                f"{yn(rec['registration_blob_matches_record'])}; registration SHA-256: "
                f"{yn(rec['registration_sha256_matches_record'])}; contrasts blob: "
                f"{yn(rec['contrasts_blob_matches_record'])}; design digests: "
                f"{sum(d.values())} of {len(d)}.")
    lines += ["", END]
    return "\n".join(lines)


def _doc_with_block(doc: str, block: str) -> str:
    i, j = doc.index(BEGIN), doc.index(END) + len(END)
    return doc[:i] + block + doc[j:]


def cmd_tags(a) -> int:
    audit = audit_tags(remote=a.remote)
    for r in audit["tags"]:
        print(f"{r['tag']}: {r['status']}")
    rc = 1 if any(r["status"] in HARD_FAIL for r in audit["tags"]) else 0
    f, doc = ROOT / AUDIT, ROOT / PROVENANCE_DOC
    if a.write:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(audit, indent=1) + "\n")
        doc.write_text(_doc_with_block(doc.read_text(), render_block(audit)))
        print(f"wrote {AUDIT} and the generated block of {PROVENANCE_DOC}")
    elif a.check:
        if not f.exists():
            print(f"tag audit: FAIL ({AUDIT} missing)")
            return 1
        committed = json.loads(f.read_text())
        if render_block(committed) not in doc.read_text():
            print(f"tag audit: FAIL ({PROVENANCE_DOC} block is not generated from {AUDIT})")
            rc = 1
        now = {r["tag"]: r["status"] for r in audit["tags"]}
        then = {r["tag"]: r["status"] for r in committed["tags"]}
        for t, status in now.items():
            if status != then.get(t):
                # A clone fetched without tags sees fewer of them; that is the
                # reader's situation, not a defect of the tree.
                print(f"NOTE {t}: recorded '{then.get(t)}', this clone shows '{status}'")
                if a.strict:
                    rc = 1
    print("tag audit:", "FAIL" if rc else "ok")
    return rc


# -------------------------------------------------------------------- frozen
def cmd_frozen(a, root: Path | None = None) -> int:
    base, root = a.base, root or ROOT
    if not git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}", check=False, root=root):
        print(f"frozen gate: SKIPPED (base ref '{base}' is not in this clone)")
        return 1 if a.require_base else 0
    paths = FROZEN_PATHS + (SEALED_PATHS if a.sealed else [])
    committed = git("diff", "--name-only", base, "HEAD", "--", *paths, root=root).splitlines()
    dirty = git("status", "--porcelain", "--", *paths, root=root).splitlines()
    for p in committed:
        print(f"CHANGED since {base}: {p}")
    for p in dirty:
        print(f"UNCOMMITTED: {p}")
    bad = bool(committed or dirty)
    print(f"frozen gate: {'FAIL' if bad else 'ok'} (base {base}, {len(paths)} paths"
          f"{', sealed inputs included' if a.sealed else ''})")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keys")
    sub.add_parser("privacy")
    t = sub.add_parser("tags")
    t.add_argument("--remote")
    t.add_argument("--write", action="store_true")
    t.add_argument("--check", action="store_true")
    t.add_argument("--strict", action="store_true",
                   help="with --check: fail when this clone's tags differ from the record")
    f = sub.add_parser("frozen")
    f.add_argument("--base", required=True)
    f.add_argument("--sealed", action="store_true", help="also require sealed result inputs unchanged")
    f.add_argument("--require-base", action="store_true")
    sub.add_parser("all")
    a = ap.parse_args(argv)
    if a.cmd == "all":
        ns = argparse.Namespace(remote=None, write=False, check=True, strict=False)
        return max(cmd_keys(), cmd_privacy(), cmd_tags(ns))
    return {"keys": cmd_keys, "privacy": cmd_privacy, "tags": cmd_tags, "frozen": cmd_frozen}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
