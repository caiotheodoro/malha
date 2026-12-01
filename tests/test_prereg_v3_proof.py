"""The prereg-v3 proof (D083): content hashes without git, the object path, the false-tag
refusal and the wording gate."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load():
    key = "prereg_v3_proof"
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{key}.py")
    m = importlib.util.module_from_spec(s)
    sys.modules[key] = m
    s.loader.exec_module(m)
    return m


P = _load()
HAVE_GIT = shutil.which("git") is not None and (REPO / ".git").exists()


def _tree_files() -> list[str]:
    rec = json.loads((REPO / P.RECORD).read_text())
    out = [P.RECORD, rec["registration_file"], rec["contrasts_file"], P.REGEN_REPORT, P.GEN_STATE,
           P.PROOF, P.MACROS, P.RUNBOOK, *P.CLAIM_FILES]
    out += [f"{P.DESIGN_DIR}/{n}" for n in rec["design_sha256"]]
    out += [f"{P.POOL_DIR}/{d.name}/POOL_MANIFEST.json" for d in (REPO / P.POOL_DIR).iterdir() if d.is_dir()]
    return out


def _copy(tmp: Path, objects: bool = True) -> Path:
    """The files the proof reads, without git. `objects=False` leaves the committed bundle out:
    the tree as it stood before D093, and the right start for a made repository with its own record."""
    for rel in _tree_files() + ([P.OBJECTS] if objects else []):
        if (REPO / rel).is_file():
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / rel, tmp / rel)
    return tmp


# ----------------------------------------------------------------- the committed tree
def test_committed_tree_passes_with_the_recorded_objects_and_still_no_date():
    assert P.problems(REPO, live=False) == []
    p = json.loads((REPO / P.PROOF).read_text())
    # D093 committed the recorded objects. The level follows from them, and the proof must
    # still say that no date is shown.
    assert (REPO / P.OBJECTS).exists() and p["objects"]["supplied"] and p["objects"]["verified"]
    assert p["evidence_level"] == "recorded_objects_verified"
    assert [r["id"] for r in p["objects"]["checks"] if not r["ok"]] == []
    assert any("when the registration was written" in s for s in p["not_shown"])
    assert any("preceded the generation" in s for s in p["not_shown"])
    assert "not an independent date" in P.evidence_sentence(p)
    assert p["content"]["n_ok"] == p["content"]["n"] > 0
    assert p["chain"]["n_ok"] == p["chain"]["n"] > 0


def test_without_the_bundle_the_tree_is_content_hash_only(tmp_path):
    """The reversal clause of D093: delete the bundle and the level is the earlier one, not a failure."""
    root = _copy(tmp_path, objects=False)
    p = P.build_proof(root)
    assert p["evidence_level"] == "content_hash_only" and not p["objects"]["supplied"]
    assert any("identifier names this content" in s for s in p["not_shown"])


def test_committed_bundle_holds_objects_only_and_discloses_nothing_the_tree_does_not():
    objs = P.load_bundle((REPO / P.OBJECTS).read_bytes())
    rec = json.loads((REPO / P.RECORD).read_text())
    kinds = sorted(k for k, _ in objs.values())
    assert kinds.count("tag") == 1 and kinds.count("commit") == 1 and "blob" not in kinds
    assert all(P.object_sha(k, body) == sha for sha, (k, body) in objs.items())
    assert rec["tag_object_sha"] in objs and rec["commit_sha"] in objs and rec["tree_sha"] in objs
    # file and directory names in the bundle are all path components of this tree
    if HAVE_GIT:
        tracked = subprocess.run(["git", "-C", str(REPO), "ls-files"], capture_output=True, text=True,
                                 check=True).stdout.splitlines()
    else:
        tracked = [str(f.relative_to(REPO)) for f in REPO.rglob("*") if ".git" not in f.parts]
    comps = {part for f in tracked for part in f.split("/")}
    names = {n for k, body in objs.values() if k == "tree" for n in P.parse_tree(body)}
    assert names and names - comps == set()
    # one identity, and it is the hosting service's no-reply address, not a mailbox
    idents = {ln.rsplit(" ", 2)[0] for k, body in objs.values() if k in ("tag", "commit")
              for key in ("author", "committer", "tagger") for ln in P.parse_headers(body).get(key, [])}
    assert len(idents) == 1 and next(iter(idents)).endswith("@users.noreply.github.com>")
    # no signature in either object: the tag was not signed, then or since
    assert not [1 for k, body in objs.values() if k in ("tag", "commit") and b"-----BEGIN" in body]


def test_scripts_run_on_the_python_the_runbook_names():
    """The runbook calls `python3 scripts/prereg_v3_proof.py export`; `datetime.UTC` needs 3.11 and the
    export crashed on an older python3 before it could verify anything (found in D093)."""
    for name in ("prereg_v3_proof.py", "prereg_v3_remote_anchor.py"):
        assert "dt.UTC" not in (REPO / "scripts" / name).read_text()
    assert P.ident_utc("T <t" + "@example.invalid> 0 +0000") == "1970-01-01T00:00:00Z"


def test_proof_is_the_same_bytes_without_git(tmp_path):
    """An extracted archive (no .git, no remote) reproduces the committed proof file."""
    root = _copy(tmp_path)
    assert not (root / ".git").exists()
    assert P.generated(root)[P.PROOF] == (REPO / P.PROOF).read_text()
    assert P.generated(root)[P.MACROS] == (REPO / P.MACROS).read_text()
    assert P.problems(root, live=False) == []


def test_proof_file_carries_no_clock_commit_or_machine_path():
    text = (REPO / P.PROOF).read_text()
    for needle in ("observed_at", "generated_at", "/home/", "/tmp/", "HEAD"):
        assert needle not in text


@pytest.mark.skipif(not HAVE_GIT, reason="needs the git binary and a clone")
def test_hand_computed_blob_identifiers_are_gits():
    rec = json.loads((REPO / P.RECORD).read_text())
    for rel in (rec["registration_file"], rec["contrasts_file"]):
        git = subprocess.run(["git", "-C", str(REPO), "hash-object", rel], capture_output=True, text=True,
                             check=True).stdout.strip()
        assert P.blob_sha((REPO / rel).read_bytes()) == git


@pytest.mark.skipif(not HAVE_GIT, reason="needs the git binary and a clone")
@pytest.mark.parametrize("tag,reg", [("prereg-v1", "PRE-REGISTRATION.md"), ("prereg-v2", "PRE-REGISTRATION-V2.md")])
def test_object_code_on_real_tags_of_this_clone(tag, reg):
    """The commit and tree parsers, run on the real objects of the tags this clone holds."""
    def git(*a, raw=False):
        r = subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, check=False)
        return r.stdout if raw else r.stdout.decode().strip()

    commit = git("rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}")
    if not commit:
        pytest.skip(f"{tag} is not in this clone")
    body = git("cat-file", "commit", commit, raw=True)
    assert P.object_sha("commit", body) == commit
    tree = P.parse_headers(body)["tree"][0]
    tbody = git("cat-file", "tree", tree, raw=True)
    assert P.object_sha("tree", tbody) == tree
    assert P.parse_tree(tbody)[reg][1] == P.blob_sha((REPO / reg).read_bytes())
    unix = int(git("log", "-1", "--format=%ct", commit))
    import datetime as dt
    assert P.ident_utc(P.parse_headers(body)["committer"][0]) == dt.datetime.fromtimestamp(
        unix, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_ident_utc_converts_the_offset():
    assert P.ident_utc("A B <a@b> 0 +0000") == "1970-01-01T00:00:00Z"
    assert P.ident_utc("A B <a@b> 3600 -0300") == "1970-01-01T01:00:00Z"
    assert P.ident_utc("no date here") is None


# ------------------------------------------------------------------------ tampering
def test_edited_registration_is_a_record_mismatch(tmp_path):
    root = _copy(tmp_path)
    reg = root / "PRE-REGISTRATION-V3.md"
    reg.write_text(reg.read_text() + "\nH9: added later.\n")
    p = P.build_proof(root)
    assert p["evidence_level"] == "record_mismatch"
    bad = {r["id"] for r in p["content"]["checks"] if not r["ok"]}
    assert bad == {"registration_sha256", "registration_blob"}
    assert any("record_mismatch" in x for x in P.problems(root, live=False))


def test_edited_design_or_contrasts_is_a_record_mismatch(tmp_path):
    root = _copy(tmp_path)
    d = root / P.DESIGN_DIR / "subtle_701_730.json"
    body = json.loads(d.read_text())
    body["worlds"] = body["worlds"][:-1]
    d.write_text(json.dumps(body))
    bad = {r["id"] for r in P.build_proof(root)["content"]["checks"] if not r["ok"]}
    assert bad == {"design_recomputed:subtle_701_730.json"}   # the embedded digest was left in place
    root2 = _copy(tmp_path / "b")
    (root2 / "results/v22/prereg_v3_contrasts.json").write_text("{}\n")
    assert P.build_proof(root2)["evidence_level"] == "record_mismatch"


def test_pool_under_another_design_breaks_the_chain(tmp_path):
    root = _copy(tmp_path)
    f = root / P.POOL_DIR / "confirmatory" / "POOL_MANIFEST.json"
    man = json.loads(f.read_text())
    man["design_sha256"] = "0" * 64
    f.write_text(json.dumps(man))
    p = P.build_proof(root)
    assert p["evidence_level"] == "recorded_objects_verified"  # the record and its objects still match
    assert any("pool_design:confirmatory" in x for x in P.problems(root, live=False))


def test_stale_generated_files_fail(tmp_path):
    root = _copy(tmp_path)
    (root / P.MACROS).write_text((root / P.MACROS).read_text().replace("recorded objects verified", "tag verified"))
    assert any(P.MACROS in x and "stale" in x for x in P.problems(root, live=False))
    root2 = _copy(tmp_path / "b")
    rb = root2 / P.RUNBOOK
    rb.write_text(rb.read_text().replace("**`recorded_objects_verified`**", "**`content_hash_only`**"))
    assert any(P.RUNBOOK in x for x in P.problems(root2, live=False))


# ------------------------------------------------ the object path, on a made repository
ENV = {**os.environ, "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t" + "@example.invalid",
       "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t" + "@example.invalid",
       "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}


def _git(root: Path, *a: str, env=None) -> str:
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, check=True,
                          env=env or ENV).stdout.strip()


def _dev_repo(tmp: Path, with_pool: bool = False) -> tuple[Path, Path]:
    """(dev, public): `dev` holds an annotated prereg-v3 tag and, one commit later, the record;
    `public` is the same files with no git history, as a reader of an archive has them."""
    dev = tmp / "dev"
    for rel in ["PRE-REGISTRATION-V3.md", "results/v22/prereg_v3_contrasts.json",
                *[f"{P.DESIGN_DIR}/{n}" for n in json.loads((REPO / P.RECORD).read_text())["design_sha256"]]]:
        (dev / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, dev / rel)
    (dev / "notes.txt").write_text("a file the proof does not need\n")
    if with_pool:
        (dev / P.POOL_DIR / "confirmatory").mkdir(parents=True)
        (dev / P.POOL_DIR / "confirmatory" / "POOL_MANIFEST.json").write_text("{}\n")
    _git(dev.parent, "init", "-q", "-b", "master", str(dev))
    _git(dev, "add", "-A")
    _git(dev, "commit", "-q", "-m", "base")
    (dev / "notes.txt").write_text("second\n")
    _git(dev, "commit", "-q", "-am", "registration")
    _git(dev, "tag", "-a", P.TAG, "-m", "registration v3")
    rec = json.loads((REPO / P.RECORD).read_text())
    rec.update({
        "tag_object_sha": _git(dev, "rev-parse", f"refs/tags/{P.TAG}"),
        "commit_sha": _git(dev, "rev-parse", f"{P.TAG}^{{commit}}"),
        "tree_sha": _git(dev, "rev-parse", f"{P.TAG}^{{tree}}"),
        "parent_sha": _git(dev, "rev-parse", f"{P.TAG}^{{commit}}~1"),
        "commit_date": _git(dev, "-c", "log.date=unix", "log", "-1", "--format=%ct", P.TAG),
        "tagger_date": _git(dev, "for-each-ref", "--format=%(taggerdate:unix)", f"refs/tags/{P.TAG}"),
    })
    import datetime as dt
    for k in ("commit_date", "tagger_date"):
        rec[k] = dt.datetime.fromtimestamp(int(rec[k]), dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    public = _copy(tmp / "public", objects=False)
    (public / P.RECORD).write_text(json.dumps(rec, indent=1) + "\n")
    return dev, public


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="needs the git binary")


@needs_git
def test_owner_bundle_raises_the_level_and_only_that(tmp_path):
    dev, public = _dev_repo(tmp_path)
    rec = json.loads((public / P.RECORD).read_text())
    assert P.build_proof(public)["evidence_level"] == "content_hash_only"
    bundle, idents = P.export_bundle(dev, rec)
    assert idents and all("example.invalid" in i for i in idents)
    kinds = sorted(o["type"] for o in bundle["objects"].values())
    assert kinds.count("tag") == 1 and kinds.count("commit") == 1 and "blob" not in kinds   # no file content
    (public / P.OBJECTS).parent.mkdir(parents=True, exist_ok=True)
    (public / P.OBJECTS).write_text(json.dumps(bundle, indent=1) + "\n")
    p = P.build_proof(public)
    assert [r["id"] for r in p["objects"]["checks"] if not r["ok"]] == []
    assert p["evidence_level"] == "recorded_objects_verified"
    # the stronger level still does not license a date
    assert any("when the registration was written" in s for s in p["not_shown"])
    assert "not an independent date" in P.evidence_sentence(p)
    assert "not_shown" in p and "date_statement" in p
    # and the public tree has no git at all: the proof did not need it
    assert not (public / ".git").exists()


@needs_git
def test_bundle_that_does_not_match_fails(tmp_path):
    dev, public = _dev_repo(tmp_path)
    rec = json.loads((public / P.RECORD).read_text())
    bundle, _ = P.export_bundle(dev, rec)
    out = public / P.OBJECTS
    out.parent.mkdir(parents=True, exist_ok=True)

    # 1. the registration in the tree is not the one in the recorded tree
    out.write_text(json.dumps(bundle))
    reg = public / "PRE-REGISTRATION-V3.md"
    original = reg.read_bytes()
    reg.write_bytes(original + b"\nedited\n")
    p = P.build_proof(public)
    assert p["evidence_level"] == "record_mismatch"
    assert not next(r for r in p["objects"]["checks"] if r["id"] == "tree_holds:PRE-REGISTRATION-V3.md")["ok"]
    reg.write_bytes(original)

    # 2. an object whose bytes were altered no longer hashes to its identifier
    import base64
    forged = json.loads(json.dumps(bundle))
    o = forged["objects"][rec["commit_sha"]]
    body = base64.b64decode(o["b64"]).replace(b"registration", b"registratioN")
    o["b64"] = base64.b64encode(body).decode()
    out.write_text(json.dumps(forged))
    p = P.build_proof(public)
    assert p["evidence_level"] == "objects_mismatch"
    assert any("objects_mismatch" in x for x in P.problems(public, live=False))

    # 3. the record names another tag object (a tag made later has another identifier)
    out.write_text(json.dumps(bundle))
    rec2 = dict(rec, tag_object_sha="1" * 40)
    (public / P.RECORD).write_text(json.dumps(rec2))
    assert P.build_proof(public)["evidence_level"] == "objects_mismatch"

    # 4. garbage is a failed proof, not a crash
    (public / P.RECORD).write_text(json.dumps(rec))
    out.write_text("{\"schema\": \"something else\"}")
    assert P.build_proof(public)["evidence_level"] == "objects_mismatch"


@needs_git
def test_recorded_tree_with_a_pool_fails_the_no_pool_check(tmp_path):
    dev, public = _dev_repo(tmp_path, with_pool=True)
    rec = json.loads((public / P.RECORD).read_text())
    bundle, _ = P.export_bundle(dev, rec)
    (public / P.OBJECTS).parent.mkdir(parents=True, exist_ok=True)
    (public / P.OBJECTS).write_text(json.dumps(bundle))
    p = P.build_proof(public)
    row = next(r for r in p["objects"]["checks"] if r["id"] == "tree_has_no_pool")
    assert row["ok"] is False and row["recomputed"] == ["pool"]
    assert p["evidence_level"] == "objects_mismatch"


@needs_git
def test_a_tag_made_later_under_the_registered_name_is_refused(tmp_path):
    """The case the runbook forbids: recreate `prereg-v3` with a date written by hand."""
    dev, public = _dev_repo(tmp_path)
    rec = json.loads((public / P.RECORD).read_text())
    # the reader's clone: same files, its own history, record committed
    _git(public.parent, "init", "-q", "-b", "main", str(public))
    _git(public, "add", "-A")
    _git(public, "commit", "-q", "-m", "snapshot")
    assert P.tag_identity(public)["tag_in_clone"] is False
    assert not [x for x in P.problems(public) if "NOT the recorded object" in x]
    backdated = {**ENV, "GIT_COMMITTER_DATE": rec["tagger_date"]}
    _git(public, "tag", "-a", P.TAG, "-m", "registration v3", env=backdated)
    t = P.tag_identity(public)
    assert t["tag_in_clone"] and t["is_recorded_object"] is False
    assert [x for x in P.problems(public) if "NOT the recorded object" in x]
    # the owner-side exporter refuses the same repository
    r = subprocess.run([sys.executable, str(REPO / "scripts/prereg_v3_proof.py"), "export", "--repo", str(public)],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 1 and "refusing" in r.stdout
    # the original object, fetched from where it lives, is accepted
    _git(public, "tag", "-d", P.TAG)
    _git(public, "fetch", "-q", str(dev), f"refs/tags/{P.TAG}:refs/tags/{P.TAG}")
    assert P.tag_identity(public)["is_recorded_object"] is True


@needs_git
def test_attestation_tag_is_listed_with_what_it_names(tmp_path):
    _dev, public = _dev_repo(tmp_path)
    _git(public.parent, "init", "-q", "-b", "main", str(public))
    _git(public, "add", "-A")
    _git(public, "commit", "-q", "-m", "snapshot")
    msg = P.attest_message(public)
    rec = json.loads((public / P.RECORD).read_text())
    assert msg.splitlines()[0].endswith("not on the date of the registration")
    assert rec["registration_sha256"] in msg and rec["tag_object_sha"] in msg
    _git(public, "tag", "-a", f"{P.ATTEST_PREFIX}20990101", "-m", msg)
    _git(public, "tag", "-a", f"{P.ATTEST_PREFIX}empty", "-m", "nothing")
    att = {x["tag"]: x for x in P.tag_identity(public)["attestation_tags"]}
    good, empty = att[f"{P.ATTEST_PREFIX}20990101"], att[f"{P.ATTEST_PREFIX}empty"]
    assert good["annotated"] and good["names_registration_sha256"] and good["names_recorded_tag_object"]
    assert good["signature_verifies_with_local_keys"] is False        # unsigned here
    assert not empty["names_registration_sha256"]
    # an attestation tag is not the registration tag and does not change the level
    assert P.build_proof(public)["evidence_level"] == "content_hash_only"


# --------------------------------------------------------------------- wording gate
BAD = [
    "The v2.2 registration (`prereg-v3`) was frozen before the regenerated pools existed.",
    "v2.2 regenerates the worlds under a registration frozen before the pool existed.",
    "PRE-REGISTRATION-V3.md was tagged two hours before any world was generated.",
    "The prereg-v3 tag predates every measurement.",
    "prereg-v3 is an immutable public registration.",
    "The hypotheses were timestamped under prereg-v3.",
    "The signed tag prereg-v3 fixes the hypotheses.",
    "The prereg-v3 tag proves the hypotheses were fixed first.",
    "The v3 registration is independently verifiable.",
]
GOOD = [
    "By the authors' account the v2.2 registration (`prereg-v3`) was frozen before the regenerated pools existed.",
    "The worlds are regenerated under a registration that the authors state was frozen before the pool existed.",
    "Whether prereg-v3 was made before the pools cannot be checked from a clone.",
    "Like prereg-v2, prereg-v3 is not an immutable public timestamp.",
    "The tag prereg-v3 is not signed and was never pushed.",
    "v2.2 ran 60 regenerated worlds under prereg-v3 with a fixed scan inventory.",
    "The floors' keyword lists were frozen before the subtle wording was written.",   # not about the registration
]


@pytest.mark.parametrize("sentence", BAD)
def test_wording_gate_refuses(tmp_path, sentence):
    (tmp_path / "README.md").write_text(f"Intro sentence. {sentence} Another sentence.\n")
    assert len(P.wording_problems(tmp_path, ["README.md"])) >= 1


# D093: the registration named in one sentence and dated in the next
BAD_PAIRS = [
    "The study ran under prereg-v3. It was frozen before the pools existed.",
    "PRE-REGISTRATION-V3.md fixes five hypotheses. The file was committed two days before any world was generated.",
    "The third registration covers seeds 601 to 660. It predates every run.",
]
GOOD_PAIRS = [
    "The study ran under prereg-v3. By the authors' account it was frozen before the pools existed.",
    "By the authors' statement this is prereg-v3. It was frozen before the pools existed.",
    "The study ran under prereg-v3. The floors were scored on 60 worlds.",
    "The floors were frozen before the wording bank existed. The study ran under prereg-v3.",   # order matters
]


@pytest.mark.parametrize("pair", BAD_PAIRS)
def test_wording_gate_refuses_a_date_in_the_next_sentence(tmp_path, pair):
    (tmp_path / "README.md").write_text(f"Intro sentence. {pair} Another sentence.\n")
    got = P.wording_problems(tmp_path, ["README.md"])
    assert len(got) == 1 and "in the sentence after" in got[0]


@pytest.mark.parametrize("pair", GOOD_PAIRS)
def test_wording_gate_accepts_an_attributed_or_unrelated_pair(tmp_path, pair):
    (tmp_path / "README.md").write_text(f"Intro sentence. {pair} Another sentence.\n")
    assert P.wording_problems(tmp_path, ["README.md"]) == []


@pytest.mark.parametrize("sentence", GOOD)
def test_wording_gate_accepts(tmp_path, sentence):
    (tmp_path / "README.md").write_text(f"Intro sentence. {sentence} Another sentence.\n")
    assert P.wording_problems(tmp_path, ["README.md"]) == []


def test_wording_gate_reads_tex_and_skips_comments_and_code(tmp_path):
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper/malha.tex").write_text(
        "% The registration (\\texttt{prereg-v3}) was frozen before the pools existed.\n"
        "Text. The registration (\\texttt{prereg-v3}) was frozen\nbefore the pools existed. More.\n")
    assert len(P.wording_problems(tmp_path, ["paper/malha.tex"])) == 1
    (tmp_path / "README.md").write_text("Run:\n\n```bash\n# prereg-v3 was tagged before the pool\n```\n")
    assert P.wording_problems(tmp_path, ["README.md"]) == []


def test_reintroducing_the_removed_sentence_in_the_paper_fails(tmp_path):
    root = _copy(tmp_path)
    tex = root / P.PAPER
    s = tex.read_text()
    assert "By the authors' account the v2.2 registration" in s
    tex.write_text(s.replace("By the authors' account the v2.2 registration\n(\\texttt{prereg-v3}) was frozen",
                             "The v2.2 registration\n(\\texttt{prereg-v3}) was frozen"))
    assert any("dates the v3 registration" in x for x in P.problems(root, live=False))


def test_paper_must_use_the_generated_sentence(tmp_path):
    root = _copy(tmp_path)
    tex = root / P.PAPER
    tex.write_text(tex.read_text().replace("\\prvThreeEvidence{}", "The freeze is verified."))
    assert any("\\prvThreeEvidence" in x for x in P.problems(root, live=False))
    tex.write_text((REPO / P.PAPER).read_text() + "\n\\prvThreeNope\n")
    assert any("\\prvThreeNope" in x for x in P.problems(root, live=False))


# ------------------------------------------------------------------------- wiring
def test_gate_is_part_of_make_validate_and_frozen_files_are_not_scanned_or_written():
    mk = (REPO / "Makefile").read_text()
    gate = mk.split("\nprovenance-gate:")[1].split("\n\n")[0]
    assert "scripts/prereg_v3_proof.py verify --check" in gate
    assert "scripts/prereg_v3_remote_anchor.py check" in gate
    assert "provenance-gate" in mk.split("\nvalidate:")[1].splitlines()[0]
    frozen = ("PRE-REGISTRATION", "CONTRACTS.md", "AGENTS.md", "taxonomy.json", "src/", "docs/DECISIONS.md")
    assert not [f for f in P.CLAIM_FILES if f.startswith(frozen)]
    written = {P.PROOF, P.MACROS, P.RUNBOOK, P.OBJECTS}
    assert not [f for f in written if f.startswith(frozen) or f == P.RECORD]


def test_decision_entry_and_runbook_say_nothing_was_tagged():
    dec = (REPO / "docs/DECISIONS.md").read_text()
    heads = [ln for ln in dec.splitlines() if ln.startswith("## D") and "`preregv3-provenance`" in ln]
    assert len(heads) == 2 and all("POST HOC" in h for h in heads)
    assert "wave-3" in heads[0] and "wave-4" in heads[1]
    for h in heads:
        entry = dec.split(h)[1].split("\n## D")[0]
        assert "No tag was created, signed, moved," in entry and "Reversal clause" in entry
    w4 = dec.split(heads[1])[1].split("\n## D")[0]
    assert P.OBJECTS in w4 and "upper bound" in w4 and "no date was set by hand" in w4
    rb = (REPO / P.RUNBOOK).read_text()
    assert "Nothing else in this file has been\nexecuted" in rb and "No tag was created, signed, moved or pushed" in rb
    for forbidden in ("Do not create a tag named `prereg-v3`", "Do not set a date by hand", "Do not sign the old tag"):
        assert forbidden in rb
