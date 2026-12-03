"""Do the viewer configs of the Hugging Face card load? (post hoc; uploads nothing)

The card of `release/hf-v2.2/` names two configs and prints a `load_dataset`
line. The index, the offline proof and the cross-gzip receipt hold the bytes of
the two JSONL files; none of them reads a row. This script does, three ways:

  static   standard library only. Every row of each config file is parsed, and
           the JSON type at each path is counted. A path that is a string in
           one row and an object in another is a `conflict`: a reader that
           infers one Arrow type per column cannot hold both.
  measure  for each `--datasets VERSION`, an isolated environment
           (`uv run --no-project --with datasets==VERSION`) loads each config
           the way the card says, from a scratch directory that holds only the
           card's front matter and the config files under their repository
           paths, with the hub switched off and every token variable removed.
           It records whether the config loaded, the first lines of the error
           if not, the feature type of each conflict path, and whether every
           row came back equal to the row of the file.
           The same versions also load three derived copies of each file
           that has a type conflict or rows with differing keys (`convert`):
           the conflict column as JSON text, every row given every key, and
           both. They are controls: which change makes which version load.
           No derived copy is written to the tree or put in the folder.
  check    writes nothing, installs nothing, contacts nothing. The static
           reading and the derived copies are made again from the tree and
           compared with the receipt; the verdicts and the controls are
           derived again from the recorded runs; the note is rendered again;
           the script's own hash is compared.
  gate     reads the committed card as well. Exit 0 only if no measured
           version failed, or the controls hold and the card of the committed
           index carries, word for word, the block the builder writes from
           this receipt (the lowest `datasets` version that loads). Exit 1
           otherwise, and it says which of the two is missing: the builder's
           block, or the index step that puts it on the card. It is not part
           of `make validate`, because the index is rebuilt after every
           source change (the D107 order) and the gate is 1 in between; it is
           a prerequisite of `make hf-upload-gate` and of an `hf-publish`
           that is not a dry run.

    uv run python scripts/hf_viewer_loadability.py static
    uv run python scripts/hf_viewer_loadability.py measure --datasets 5.2.0 --datasets 4.0.0
    uv run python scripts/hf_viewer_loadability.py check
    uv run python scripts/hf_viewer_loadability.py gate

What the receipt is tied to: the sha256 of each config file, the card's front
matter and this script. Not the index's source commit and not the body of the
card: `make release-refresh` rewrites both at every closing walk, and the two
files and the front matter do not move with it. So the receipt and the note do
not say whether the committed card carries the block; only `gate` does, live.

What it is not. It is not an observation of the hub: the dataset viewer runs a
`datasets` version this repository cannot read, on a copy nobody has uploaded.
A local load of the same files with the same front matter is the nearest thing
that needs no credential. `measure` downloads wheels from the package index on
first use; that is the only network it needs, and the loads themselves run with
`uv --offline`.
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
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atomic_write import commit as write_files

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-hf-viewer-loadability/2"  # /2: controls, derived copies, what the card must say
INDEX = "release/hf-v2.2"
RECEIPT = "results/release/hf_viewer_loadability.json"
NOTE = "docs/HF_VIEWER_LOADABILITY.md"
LOOSE_PREFIX = "v2.2/"  # `v2.2/<path>` of the folder is `<path>` of the commit
PYTHON = "3.12"
PYPI = "https://pypi.org/pypi/datasets/json"
TOKEN_VARS = ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HUGGINGFACE_HUB_TOKEN", "HF_TOKEN_PATH")
# the card states its need if it names a lower bound for the package in words a reader can act on
CARD_LIMIT = re.compile(r"datasets\s*(>=|==|~=)\s*\d|datasets\s+\d+(\.\d+)*\s+or\s+(later|newer)", re.IGNORECASE)
NAMES = ("null", "bool", "int", "float", "str", "list", "struct")
PUBLISHED = "as_published"
# derived copies loaded as controls: (name, conflict columns as JSON text, every row every key)
VARIANTS = (("one_type", True, False), ("all_keys", False, True), ("one_type_all_keys", True, True))
PLAN_VARIANT = "one_type_all_keys"  # the conversion that changes both things a reader stops on


class Refused(Exception):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def vkey(v: str) -> tuple:
    return tuple(int(x) if x.isdigit() else x for x in re.split(r"[.+-]", v))


# --------------------------------------------------------------------------- static

def jtype(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "str"
    return "list" if isinstance(v, list) else "struct"


def _walk(v, path: str, seen: dict) -> None:
    t = jtype(v)
    c = seen.setdefault(path, {})
    c[t] = c.get(t, 0) + 1
    if t == "list":
        for x in v:
            _walk(x, path + "[]", seen)
    elif t == "struct":
        for k, x in v.items():
            _walk(x, f"{path}/{k}", seen)


def read_rows(data: bytes) -> list:
    rows = []
    for n, line in enumerate(data.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            raise Refused(f"line {n} is not JSON: {e.msg}") from None
        if not isinstance(row, dict):
            raise Refused(f"line {n} is not a JSON object")
        rows.append(row)
    return rows


def static_reading(rows: list) -> dict:
    """Types per path over all rows. Pure.

    conflict        more than one of {str, bool, number, list, struct} at one path.
                    int and float together are one type (a float column holds both).
    int_and_float   listed, not a conflict.
    always_null     no row gives the path a value; the inferred column type is null.
    """
    seen: dict = {}
    keysets = set()
    for r in rows:
        keysets.add(frozenset(r))
        for k, v in r.items():
            _walk(v, "/" + k, seen)
    conflicts, mixed, nulls = [], [], []
    for path in sorted(seen):
        c = seen[path]
        kinds = {("number" if t in ("int", "float") else t) for t in c if t != "null"}
        if len(kinds) > 1:
            conflicts.append({"path": path, "types": {t: c[t] for t in NAMES if t in c}})
        if "int" in c and "float" in c:
            mixed.append(path)
        if set(c) == {"null"}:
            nulls.append(path)
    return {"rows": len(rows),
            "top_level_columns": len({k for ks in keysets for k in ks}),
            "distinct_top_level_key_sets": len(keysets),
            "paths": len(seen),
            "conflicts": conflicts,
            "int_and_float": mixed,
            "always_null": nulls}


# --------------------------------------------------------------------------- card

def front_matter(card: str) -> str:
    m = re.match(r"---\n(.*?\n)---\n", card, re.DOTALL)
    if not m:
        raise Refused("the card has no YAML front matter")
    return m.group(1)


def card_configs(fm: str) -> list:
    """The `configs:` block of the builder's front matter, read without a YAML library.
    It reads the shape the builder writes and refuses any other."""
    m = re.search(r"^configs:\n((?:[- ] .*\n|  .*\n)+)", fm, re.MULTILINE)
    if not m:
        raise Refused("the front matter has no configs block")
    out = []
    for block in re.split(r"^- ", m.group(1), flags=re.MULTILINE)[1:]:
        name = re.search(r"^config_name: (\S+)$", block, re.MULTILINE)
        paths = re.findall(r"^\s+path: (\S+)$", block, re.MULTILINE)
        splits = re.findall(r"^\s*- split: (\S+)$", block, re.MULTILINE)
        if not name or len(paths) != 1 or splits != ["train"]:
            raise Refused("a config of the card is not one train split with one path")
        out.append({"name": name.group(1), "path": paths[0],
                    "default": bool(re.search(r"^\s+default: true$", block, re.MULTILINE))})
    return out


def read_index(root: Path, index: str) -> dict:
    d = root / index
    manifest = json.loads((d / "MANIFEST.json").read_text())
    card = (d / "README.md").read_text()
    fm = front_matter(card)
    return {"manifest": manifest, "card": card, "front_matter": fm}


def inputs(root: Path, index: str) -> tuple[dict, dict]:
    """(section of the receipt about the inputs, {config name: bytes}). Refuses a tree whose
    config files are not the ones the index names."""
    idx = read_index(root, index)
    yaml_cfg = card_configs(idx["front_matter"])
    cfgs, blobs = [], {}
    for c in idx["manifest"]["configs"]:
        if not c["path"].startswith(LOOSE_PREFIX):
            raise Refused(f"config path {c['path']} is not under {LOOSE_PREFIX}")
        src = c["path"][len(LOOSE_PREFIX):]
        data = (root / src).read_bytes()
        if sha256(data) != c["sha256"]:
            raise Refused(f"{src} is not the file the index names for config {c['name']}; "
                          "make release-refresh, then measure again")
        blobs[c["name"]] = data
        cfgs.append({"name": c["name"], "path": c["path"], "tree_path": src,
                     "sha256": c["sha256"], "bytes": len(data), "rows_in_index": c["rows"]})
    by_name = {c["name"]: c for c in yaml_cfg}
    agree = (sorted(by_name) == sorted(c["name"] for c in cfgs)
             and all(by_name[c["name"]]["path"] == c["path"] for c in cfgs))
    return ({"index": index,
             "configs": cfgs,
             "card_front_matter_sha256": sha256(idx["front_matter"].encode()),
             "card_configs": yaml_cfg,
             "card_and_index_name_the_same_configs": agree,
             "card_default_config": next((c["name"] for c in yaml_cfg if c["default"]), None)},
            blobs)


def static_section(inp: dict, blobs: dict) -> list:
    out = []
    for c in inp["configs"]:
        s = static_reading(read_rows(blobs[c["name"]]))
        s = {"name": c["name"], **s, "rows_equal_index": s["rows"] == c["rows_in_index"]}
        out.append(s)
    return out


# --------------------------------------------------------------------------- derived copies

def json_text(v) -> str:
    return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def conflict_columns(static_entry: dict) -> list:
    """Top-level columns that hold a path with a type conflict."""
    return sorted({c["path"].split("/")[1].split("[")[0] for c in static_entry["conflicts"]})


def all_keys(rows: list) -> list:
    """Every top-level key, in the order first seen."""
    seen: dict = {}
    for r in rows:
        for k in r:
            seen.setdefault(k)
    return list(seen)


def convert(rows: list, columns: list, one_type: bool, every_key: bool) -> list:
    """A derived copy of the rows. Pure; the rows given are not changed.

    one_type    each column in `columns` holds the JSON text of its value (a string in
                every row); a null stays null.
    every_key   every row carries every top-level key, null where the row had none."""
    keys = all_keys(rows)
    out = []
    for r in rows:
        n = {k: r.get(k) for k in keys} if every_key else dict(r)
        if one_type:
            for c in columns:
                if n.get(c) is not None:
                    n[c] = json_text(n[c])
        out.append(n)
    return out


def invert(rows: list, columns: list, one_type: bool) -> list:
    out = []
    for r in rows:
        n = dict(r)
        if one_type:
            for c in columns:
                if n.get(c) is not None:
                    n[c] = json.loads(n[c])
        out.append(n)
    return out


def encode(rows: list) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8")


def _no_null_keys(rows: list) -> list:
    return [{k: v for k, v in r.items() if v is not None} for r in rows]


def affected(static_entry: dict) -> bool:
    return bool(static_entry["conflicts"]) or static_entry["distinct_top_level_key_sets"] > 1


def conversion_section(inp: dict, static: list, blobs: dict) -> tuple[list, dict]:
    """(what the receipt says about the derived copies, {(config, variant): bytes}).

    A config is listed if its file has a type conflict or rows with differing keys.
    `inverse_equals_the_file`: the copy, with the JSON text parsed back, is the rows of
    the file; for a copy with every key, after top-level keys whose value is null are
    dropped on both sides (the copy cannot tell a key the row lacked from a null)."""
    out, files = [], {}
    by = {s["name"]: s for s in static}
    for c in inp["configs"]:
        st = by[c["name"]]
        if not affected(st):
            continue
        rows = read_rows(blobs[c["name"]])
        cols, keys = conflict_columns(st), all_keys(rows)
        variants = []
        for name, one_type, every_key in VARIANTS:
            conv = convert(rows, cols, one_type, every_key)
            data = encode(conv)
            back = invert(read_rows(data), cols, one_type)
            s2 = static_reading(conv)
            variants.append({"variant": name, "conflict_columns_as_json_text": one_type,
                             "every_row_every_key": every_key,
                             "rows": len(conv), "bytes": len(data), "sha256": sha256(data),
                             "type_conflicts": len(s2["conflicts"]),
                             "distinct_top_level_key_sets": s2["distinct_top_level_key_sets"],
                             "inverse_equals_the_file":
                                 (_no_null_keys(back) == _no_null_keys(rows)) if every_key
                                 else back == rows})
            files[(c["name"], name)] = data
        out.append({"name": c["name"], "columns_as_json_text": cols,
                    "top_level_keys": len(keys),
                    "rows_lacking_a_key": sum(len(r) < len(keys) for r in rows),
                    "rows_with_a_null_top_level_value": sum(None in r.values() for r in rows),
                    "variants": variants})
    return out, files


# --------------------------------------------------------------------------- measure

PROBE = r'''
import datetime, json, re, sys
spec = json.load(open(sys.argv[1]))
import datasets, pyarrow
out = {"datasets": datasets.__version__, "pyarrow": pyarrow.__version__,
       "python": ".".join(map(str, sys.version_info[:3])), "configs": []}
def norm(v):
    if isinstance(v, dict):
        return {k: norm(x) for k, x in v.items() if x is not None}
    if isinstance(v, list):
        return [norm(x) for x in v]
    return v
def clean(s):
    s = str(s)
    for d in spec["dirs"]:
        s = s.replace(d, "<dir>")
    s = " ".join(s.split())[:300]
    return re.sub(r"in row \d+", "in row <n>", s)  # the row named varies from run to run
def diffs(a, b, p=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k in a and k in b:
                yield from diffs(a[k], b[k], p + "/" + k)
            else:
                yield p + "/" + k, "key_missing", a.get(k), b.get(k)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for x, y in zip(a, b):
            yield from diffs(x, y, p + "[]")
    elif type(a) is not type(b) or a != b:
        if isinstance(a, str) and isinstance(b, datetime.datetime):
            same = b.replace(tzinfo=None).isoformat() in (a.rstrip("Z"), a + "T00:00:00")
            yield p, "string_became_datetime" if same else "other", a, b
        elif isinstance(a, float) and isinstance(b, float):
            yield p, "float_changed", a, b
        else:
            yield p, "other", a, b
def load(d, c):
    row = {"name": c["name"]}
    try:
        ds = datasets.load_dataset(d, c["name"], split="train")
    except Exception as e:
        chain, x = [], e
        while x is not None and len(chain) < 4:
            chain.append({"type": type(x).__name__, "message": clean(x)})
            x = x.__cause__ or x.__context__
        row.update(loaded=False, error=chain)
    else:
        raw = [json.loads(l) for l in open(c["file"], encoding="utf-8") if l.strip()]
        equal, found = 0, {}
        for a, b in zip(raw, ds):
            n = 0
            for path, kind, x, y in diffs(norm(a), norm(b)):
                n += 1
                d2 = found.setdefault((path, kind), {"path": path, "kind": kind, "rows": set(),
                                                     "in_file": repr(x)[:60], "loaded": repr(y)[:60],
                                                     "max_relative_change": 0.0})
                d2["rows"].add(id(a))
                if kind == "float_changed" and x:
                    d2["max_relative_change"] = max(d2["max_relative_change"], abs(y - x) / abs(x))
            equal += n == 0
        if len(raw) != ds.num_rows:
            equal = 0
        differences = []
        for key in sorted(found):
            d2 = found[key]
            d2["rows"] = len(d2["rows"])
            if d2["kind"] != "float_changed":
                del d2["max_relative_change"]
            differences.append(d2)
        feats = {}
        for p in c["conflict_columns"]:
            feats[p] = repr(ds.features[p]) if p in ds.features else None
        row.update(loaded=True, rows=ds.num_rows, columns=len(ds.features),
                   rows_equal_to_file=equal, differences=differences,
                   conflict_column_features=feats)
    return row
try:
    out["config_names"] = sorted(datasets.get_dataset_config_names(spec["dir"]))
except Exception as e:
    out["config_names_error"] = type(e).__name__ + ": " + clean(e)
for c in spec["configs"]:
    out["configs"].append(load(spec["dir"], c))
out["controls"] = []
for v in spec["controls"]:
    for c in v["configs"]:
        out["controls"].append({"variant": v["variant"], **load(v["dir"], c)})
json.dump(out, open(sys.argv[2], "w"), sort_keys=True)
'''


def _probe_env(home: Path) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in TOKEN_VARS and not k.startswith(("HF_", "HUGGING"))}
    env.update(HF_HOME=str(home), HF_HUB_OFFLINE="1", HF_DATASETS_OFFLINE="1",
               HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_PROGRESS_BARS="1")
    return env


def lay_out(scratch: Path, inp: dict, blobs: dict, static: list, front: str, derived: dict) -> dict:
    """The scratch directories and the probe's spec: `repo` is the card's front matter and
    the config files under their repository paths; `control-<variant>` is the same with
    the derived copy in place of each file that has one, and only those configs are
    loaded from it."""
    by = {s["name"]: s for s in static}

    def tree(d: Path, files: dict) -> list:
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        (d / "README.md").write_text(f"---\n{front}---\n")
        out = []
        for c in inp["configs"]:
            f = d / c["path"]
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(files[c["name"]])
            out.append({"name": c["name"], "file": str(f),
                        "conflict_columns": conflict_columns(by[c["name"]])})
        return out

    repo = scratch / "repo"
    spec = {"dir": str(repo), "configs": tree(repo, blobs), "controls": []}
    for variant, _, _ in VARIANTS:
        names = [n for (n, v) in derived if v == variant]
        if not names:
            continue
        d = scratch / f"control-{variant}"
        cfgs = tree(d, {**blobs, **{n: derived[(n, variant)] for n in names}})
        spec["controls"].append({"variant": variant, "dir": str(d),
                                 "configs": [c for c in cfgs if c["name"] in names]})
    spec["dirs"] = [x["dir"] for x in spec["controls"]] + [spec["dir"]]
    return spec


def run_probe(version: str, spec: dict, scratch: Path) -> dict:
    (scratch / "spec.json").write_text(json.dumps(spec))
    (scratch / "probe.py").write_text(PROBE)
    out = scratch / f"out-{version}.json"
    base = ["uv", "run", "-q", "--no-project", "--python", PYTHON, "--with", f"datasets=={version}"]
    # one cache per version: a later version must not read the Arrow file an earlier one wrote
    env = _probe_env(scratch / f"hf_home-{version}")
    prep = subprocess.run([*base, "python", "-c", "import datasets"], env=env, cwd=scratch,
                          capture_output=True, text=True, check=False)
    if prep.returncode != 0:
        return {"datasets_requested": version, "ran": False,
                "reason": "the environment could not be made: " + prep.stderr.strip().splitlines()[-1][:200]}
    run = subprocess.run([base[0], base[1], "--offline", *base[2:], "python", "probe.py",
                          "spec.json", out.name], env=env, cwd=scratch, capture_output=True, text=True, check=False)
    if run.returncode != 0 or not out.exists():
        return {"datasets_requested": version, "ran": False,
                "reason": "the probe stopped: " + (run.stderr.strip().splitlines() or ["?"])[-1][:200]}
    return {"datasets_requested": version, "ran": True, **json.loads(out.read_text())}


def pypi_versions() -> list | None:
    try:
        with urllib.request.urlopen(PYPI, timeout=30) as r:  # public; no credential
            rel = json.load(r)["releases"]
    except (OSError, ValueError, KeyError):
        return None
    return sorted((v for v, files in rel.items() if files and re.fullmatch(r"\d+(\.\d+)*", v)), key=vkey)


# --------------------------------------------------------------------------- verdict

def control_rows(per: dict, static: list, ran: list, releases: list | None,
                 conversion: list, need: dict | None) -> list:
    """The versioned controls: what has to be true of the recorded runs for a card that
    names `need["datasets_min"]` to be a measured statement and not a guess. Pure."""
    out = []

    def row(name, holds, what, detail):
        out.append({"name": name, "holds": bool(holds), "what": what, "detail": detail})

    versions = sorted((r["datasets"] for r in ran), key=vkey)
    low = need and need.get("datasets_min")
    if low:
        below = [v for v in versions if vkey(v) < vkey(low)]
        at_or_above = [v for v in versions if vkey(v) >= vkey(low)]
        fails = {v: any(not c["loaded"] for r in ran if r["datasets"] == v for c in r["configs"])
                 for v in versions}
        row("below_the_minimum_fails", below and all(fails[v] for v in below),
            "at least one measured version is below the stated minimum, and each of them fails a "
            "config as published (the statement is not empty)",
            {"versions_below": below, "of_which_fail": [v for v in below if fails[v]]})
        rows = {s["name"]: s["rows"] for s in static}
        kept = all(c["loaded"] and c["rows"] == rows[c["name"]]
                   for r in ran if r["datasets"] in at_or_above for c in r["configs"])
        row("at_and_above_the_minimum_loads",
            kept and len(at_or_above) > 1 and at_or_above[0] == low,
            "the stated minimum was itself measured, at least one later version was, and each of "
            "them loads every config with the row count of the file",
            {"versions_at_or_above": at_or_above})
        between = sorted({v for p in per.values() for v in (p["releases_between_unmeasured"] or [])},
                         key=vkey)
        listed = releases is not None and all(
            p["releases_between_unmeasured"] is not None for p in per.values() if p["versions_failing"])
        row("boundary_is_adjacent", listed and not between,
            "the package index listed no release between the highest failing version and the "
            "stated minimum, so no unmeasured release could move the minimum",
            {"releases_listed": releases is not None, "releases_between_unmeasured": between})
    clean = [s["name"] for s in static if not affected(s)]
    row("an_unaffected_config_never_fails",
        all(c["loaded"] for r in ran for c in r["configs"] if c["name"] in clean),
        "a config whose file has no type conflict and one key set loads under every measured "
        "version (the failures are about the file, not about the environment)",
        {"configs": clean})
    conv = {c["name"]: c for c in conversion}
    row("conversion_is_invertible",
        all(v["inverse_equals_the_file"] for c in conversion for v in c["variants"]),
        "each derived copy, read back, is the rows of the file (see `inverse_equals_the_file`)",
        {"configs": sorted(conv)})
    plan = [x for r in ran for x in r.get("controls", []) if x["variant"] == PLAN_VARIANT]
    want = len(ran) * len(conv)
    row("conversion_loads_under_every_version",
        bool(conv) and len(plan) == want
        and all(x["loaded"] and x["rows"] == rows_of(static, x["name"]) for x in plan),
        f"the derived copy `{PLAN_VARIANT}` of each affected config loads under every measured "
        "version, with the row count of the file (the conversion plan works where the file fails)",
        {"loads_recorded": len(plan), "loads_expected": want,
         "versions_failing": sorted({r["datasets"] for r in ran for x in r.get("controls", [])
                                     if x["variant"] == PLAN_VARIANT and not x["loaded"]}, key=vkey)})
    return out


def rows_of(static: list, name: str) -> int:
    return next(s["rows"] for s in static if s["name"] == name)


def causes(ran: list, conversion: list) -> dict:
    """Per affected config and per version that fails it as published: which derived
    copies load. Says which of the two properties of the file that version stops on."""
    out = {}
    for c in conversion:
        per = {}
        for r in ran:
            pub = next(x for x in r["configs"] if x["name"] == c["name"])
            if pub["loaded"]:
                continue
            got = {x["variant"]: x["loaded"] for x in r.get("controls", []) if x["name"] == c["name"]}
            if not got:
                per[r["datasets"]] = "not_measured"
            elif got.get("one_type") and got.get("all_keys"):
                per[r["datasets"]] = "either_change_alone"
            elif got.get("one_type"):
                per[r["datasets"]] = "type_conflict"
            elif got.get("all_keys"):
                per[r["datasets"]] = "differing_keys"
            elif got.get(PLAN_VARIANT):
                per[r["datasets"]] = "both"
            else:
                per[r["datasets"]] = "not_explained"
        out[c["name"]] = per
    return out


def card_facts(inp: dict, static: list, per: dict, ran: list, need: dict | None,
               conversion: list, why: dict, controls: list) -> dict:
    """What the builder copies onto the card (scripts/build_hf_artifacts.py). Every value
    is derived from the recorded sections; the builder types none of them."""
    versions = sorted((r["datasets"] for r in ran), key=vkey)
    failing = [n for n in per if per[n]["versions_failing"]]
    changed = {}
    for r in ran:
        for c in r["configs"]:
            for d in c.get("differences", []):
                changed.setdefault(c["name"], set()).add((d["path"], d["kind"]))
    return {"statement_needed": bool(failing),
            "datasets_min": (need or {}).get("datasets_min"),
            "controls_hold": all(c["holds"] for c in controls),
            "datasets_measured": versions,
            "default_config": inp["card_default_config"],
            "configs_failing": [{"name": n, "versions_failing": per[n]["versions_failing"],
                                 "versions_loading": per[n]["versions_loading"],
                                 "stops_on": why.get(n, {})} for n in failing],
            "configs_loading_under_every_version":
                [n for n in per if per[n]["versions_loading"] and not per[n]["versions_failing"]],
            "type_conflicts": [{"config": s["name"], "path": c["path"],
                                "types": sorted(t for t in c["types"] if t != "null")}
                               for s in static for c in s["conflicts"]],
            "configs_whose_rows_differ_in_keys":
                [s["name"] for s in static if s["distinct_top_level_key_sets"] > 1],
            "loaded_differently": [{"config": n, "path": p, "kind": k}
                                   for n in sorted(changed) for p, k in sorted(changed[n])],
            "conversion_loads_under": sorted(
                {r["datasets"] for r in ran
                 if conversion and all(x["loaded"] for x in r.get("controls", [])
                                       if x["variant"] == PLAN_VARIANT)
                 and any(x["variant"] == PLAN_VARIANT for x in r.get("controls", []))}, key=vkey)}


def derive(inp: dict, static: list, runs: list, releases: list | None,
           conversion: list | None = None) -> dict:
    """Every verdict from the recorded sections. Pure."""
    conversion = conversion or []
    names = [c["name"] for c in inp["configs"]]
    ran = [r for r in runs if r.get("ran")]

    def loads(r, name=None):
        return all(c["loaded"] for c in r["configs"] if name in (None, c["name"]))

    per = {}
    for n in names:
        ok = sorted((r["datasets"] for r in ran if loads(r, n)), key=vkey)
        bad = sorted((r["datasets"] for r in ran if not loads(r, n)), key=vkey)
        st = next(s for s in static if s["name"] == n)
        named = []
        for r in ran:
            for c in r["configs"]:
                if c["name"] == n and not c["loaded"]:
                    text = " ".join(e["message"] for e in c["error"])
                    named.append(any(x["path"] in text for x in st["conflicts"]))
        lo, hi = (ok[0] if ok else None), (bad[-1] if bad else None)
        between = None
        if releases is not None and lo and hi and vkey(hi) < vkey(lo):
            between = [v for v in releases if vkey(hi) < vkey(v) < vkey(lo)]
        got = [c for r in ran for c in r["configs"] if c["name"] == n and c["loaded"]]
        kinds = sorted({d["kind"] for c in got for d in c["differences"]})
        changed = sorted({d["path"] for c in got for d in c["differences"]
                          if d["kind"] != "string_became_datetime"})
        per[n] = {"static_conflicts": len(st["conflicts"]),
                  "versions_loading": ok, "versions_failing": bad,
                  "highest_failing": hi, "lowest_loading": lo,
                  "monotone": not (ok and bad) or vkey(bad[-1]) < vkey(ok[0]),
                  "releases_between_unmeasured": between,
                  "failures": len(named),
                  "failures_naming_a_static_conflict": sum(named),
                  "a_file_without_conflict_never_failed": bool(st["conflicts"]) or not bad,
                  "row_count_kept_where_loaded": all(c["rows"] == st["rows"] for c in got),
                  "kinds_of_difference_where_loaded": kinds,
                  "paths_whose_value_changed_where_loaded": changed}
    all_load = bool(ran) and all(loads(r) for r in ran)
    failing = [n for n in names if per[n]["versions_failing"]]
    need = None
    if failing:
        if all(per[n]["monotone"] and per[n]["lowest_loading"] for n in failing):
            need = {"datasets_min": max((per[n]["lowest_loading"] for n in failing), key=vkey)}
        else:
            need = {"datasets_min": None}
    if not ran:
        statement = "not_measured"
    elif all_load:
        statement = "none_needed"
    else:
        statement = "required" if need["datasets_min"] else "no_version_to_state"
    controls = control_rows(per, static, ran, releases, conversion, need) if ran else []
    why = causes(ran, conversion)
    return {"static_holds": all(s["rows_equal_index"] for s in static)
            and inp["card_and_index_name_the_same_configs"],
            "runs": len(runs), "runs_completed": len(ran),
            "every_measured_version_loads_every_config": all_load,
            "per_config": per,
            "what_a_failing_version_stops_on": why,
            "controls": controls,
            "controls_hold": bool(controls) and all(c["holds"] for c in controls),
            "card_statement": statement,
            "card": card_facts(inp, static, per, ran, need, conversion, why, controls)}


# --------------------------------------------------------------------------- render

def render(r: dict) -> str:
    inp, v = r["inputs"], r["verdict"]
    L = ["# Do the viewer configs of the Hugging Face card load?", "",
         ("Generated by `scripts/hf_viewer_loadability.py` from "
         f"`{RECEIPT}`; do not edit by hand. Post hoc. Nothing was uploaded, no token was read, "
         "and no hub was contacted: the loads ran on this machine with the hub switched off."), "",
         ("The other records about the folder hold bytes. This one reads the rows of the two files "
         "the card offers to `datasets.load_dataset` and to the dataset viewer."), "",
         "## Inputs", "",
         "| config | file in the folder | sha256 | rows in the index | default on the card |",
         "|---|---|---|---|---|"]
    for c in inp["configs"]:
        L.append(f"| `{c['name']}` | `{c['path']}` | `{c['sha256']}` | {c['rows_in_index']} | "
                 f"{'yes' if inp['card_default_config'] == c['name'] else 'no'} |")
    L += ["", (f"Front matter of the card: sha256 `{inp['card_front_matter_sha256']}`. "
          "The card and the index name the same configs and paths: "
          f"{'yes' if inp['card_and_index_name_the_same_configs'] else '**no**'}."), "",
          "## Static reading (standard library)", "",
          ("| config | rows | equal to the index | top-level columns | distinct key sets | paths | "
          "type conflicts | always null |"), "|---|---|---|---|---|---|---|---|"]
    for s in r["static"]:
        L.append(f"| `{s['name']}` | {s['rows']} | {'yes' if s['rows_equal_index'] else '**no**'} | "
                 f"{s['top_level_columns']} | {s['distinct_top_level_key_sets']} | {s['paths']} | "
                 f"{len(s['conflicts'])} | {len(s['always_null'])} |")
    L.append("")
    for s in r["static"]:
        for c in s["conflicts"]:
            parts = ", ".join(f"{t} in {c['types'][t]} rows" for t in NAMES if t in c["types"])
            L.append(f"- `{s['name']}`, path `{c['path']}`: {parts}. One Arrow column type "
                     "cannot hold both.")
        if s["always_null"]:
            L.append(f"- `{s['name']}`, no row gives a value to: "
                     + ", ".join(f"`{p}`" for p in s["always_null"])
                     + ". The column loads with type null.")
        if s["int_and_float"]:
            L.append(f"- `{s['name']}`, integers and floats at one path (one float column; "
                     "not a conflict): " + ", ".join(f"`{p}`" for p in s["int_and_float"]) + ".")
    L += ["", ("Every row of both files parses with `json.loads`; a reader that goes line by line "
          "is not affected by anything below."), ""]
    if r["conversion"]:
        L += ["## Derived copies (controls; not written to the tree, not in the folder)", "",
              ("Made in memory by `convert` of the script for each file with a type conflict or "
               "rows that differ in keys, and loaded below beside the file. `one_type`: each "
               "conflict column holds the JSON text of its value. `all_keys`: every row carries "
               "every top-level key, null where it had none. `one_type_all_keys`: both."), "",
              ("| config | copy | rows | sha256 | type conflicts | distinct key sets | read back, "
               "it is the file |"), "|---|---|---|---|---|---|---|"]
        for c in r["conversion"]:
            for x in c["variants"]:
                L.append(f"| `{c['name']}` | `{x['variant']}` | {x['rows']} | `{x['sha256']}` | "
                         f"{x['type_conflicts']} | {x['distinct_top_level_key_sets']} | "
                         f"{'yes' if x['inverse_equals_the_file'] else '**no**'} |")
        L.append("")
        for c in r["conversion"]:
            L.append(f"- `{c['name']}`: columns written as JSON text: "
                     + (", ".join(f"`{k}`" for k in c["columns_as_json_text"]) or "none")
                     + f"; {c['top_level_keys']} top-level keys, {c['rows_lacking_a_key']} rows lack "
                     f"at least one, {c['rows_with_a_null_top_level_value']} rows hold a null at "
                     "the top level.")
        L += ["", ("\"Read back, it is the file\": the JSON text parsed again gives the rows of the "
                   "file; for a copy with every key, after top-level keys whose value is null are "
                   "dropped on both sides, since such a copy cannot tell a key the row lacked from "
                   "a null it held."), ""]
    L += ["## Measured loads", ""]
    if not r["runs"]:
        L += ["None recorded.", ""]
    else:
        L += [("Each row is one isolated environment (`uv run --no-project --with "
              "datasets==VERSION`), loading from a scratch directory with the card's front matter "
              "and the two files under their repository paths, the way the card's line does."), "",
              ("| `datasets` | `pyarrow` | python | config | loaded | rows equal to the file | "
              "what it said |"), "|---|---|---|---|---|---|---|"]
        for run in r["runs"]:
            if not run.get("ran"):
                L.append(f"| {run['datasets_requested']} | | | | not run | | {run['reason']} |")
                continue
            for c in run["configs"]:
                if c["loaded"]:
                    feats = "; ".join(f"`{k}`: `{f}`" for k, f in sorted(c["conflict_column_features"].items()))
                    L.append(f"| {run['datasets']} | {run['pyarrow']} | {run['python']} | "
                             f"`{c['name']}` | yes | {c['rows_equal_to_file']} of {c['rows']} | "
                             f"{feats or ''} |")
                else:
                    e = next((x for x in c["error"] if "Column(" in x["message"]),
                             c["error"][min(1, len(c["error"]) - 1)])
                    L.append(f"| {run['datasets']} | {run['pyarrow']} | {run['python']} | "
                             f"`{c['name']}` | **no** | | `{e['type']}`: {e['message']} |")
        L.append("")
        L.append("A row counts as equal when the loaded row and the row of the file are the same, "
                 "value and Python type, after keys whose value is null are dropped on both sides "
                 "(a struct column gives every row every key). The row number an error names "
                 "varies from run to run and is written `<n>`.")
        L.append("")
        seen = {}
        for run in r["runs"]:
            for c in run.get("configs", []):
                for d in c.get("differences", []):
                    k = (c["name"], d["path"], d["kind"], d["rows"], d["in_file"], d["loaded"],
                         d.get("max_relative_change"))
                    seen.setdefault(k, []).append(run["datasets"])
        if seen:
            L += ["Where a row is not equal:", "",
                  ("| config | path | kind | rows | in the file | loaded | largest relative "
                   "change | `datasets` |"), "|---|---|---|---|---|---|---|---|"]
            for (name, path, kind, rows, a, b, rel), vs in sorted(seen.items(),
                                                                  key=lambda x: x[0][:3]):
                L.append(f"| `{name}` | `{path}` | `{kind}` | {rows} | `{a}` | `{b}` | "
                         f"{'' if rel is None else format(rel, '.3g')} | {', '.join(vs)} |")
            L += ["", ("`string_became_datetime`: the reader parsed a date or timestamp string; "
                       "the moment is the same, the type and the trailing `Z` are not. "
                       "`float_changed`: a number came back as another float. The examples are "
                       "the first seen."), ""]
        ctl = [(run, x) for run in r["runs"] for x in run.get("controls", [])]
        if ctl:
            L += ["### The derived copies, same environments", "",
                  "| `datasets` | config | copy | loaded | rows equal to the copy | what it said |",
                  "|---|---|---|---|---|---|"]
            for run, x in ctl:
                if x["loaded"]:
                    feats = "; ".join(f"`{k}`: `{f}`" for k, f in sorted(x["conflict_column_features"].items()))
                    L.append(f"| {run['datasets']} | `{x['name']}` | `{x['variant']}` | yes | "
                             f"{x['rows_equal_to_file']} of {x['rows']} | {feats} |")
                else:
                    e = next((y for y in x["error"] if "Column(" in y["message"]),
                             x["error"][min(1, len(x["error"]) - 1)])
                    L.append(f"| {run['datasets']} | `{x['name']}` | `{x['variant']}` | **no** | | "
                             f"`{e['type']}`: {e['message']} |")
            L.append("")
    L += ["## Reading", ""]
    order = [(c["name"], v["per_config"][c["name"]]) for c in inp["configs"]]
    for n, p in order:
        if not (p["versions_loading"] or p["versions_failing"]):
            L.append(f"- `{n}`: not measured.")
            continue
        if not p["versions_failing"]:
            L.append(f"- `{n}`: loaded under every measured version "
                     f"({', '.join(p['versions_loading'])}).")
            continue
        s = (f"- `{n}`: **did not load** under {', '.join(p['versions_failing'])}; loaded under "
             f"{', '.join(p['versions_loading']) or 'none'}.")
        if p["lowest_loading"] and p["monotone"]:
            b = p["releases_between_unmeasured"]
            s += (f" Highest measured version that fails: {p['highest_failing']}; lowest that "
                  f"loads: {p['lowest_loading']}.")
            if b is None:
                s += " The releases between them were not listed."
            elif b:
                s += f" Releases between them, not measured: {', '.join(b)}."
            else:
                s += (" The package index listed no release between them when this was "
                      "measured, so this is the boundary.")
        s += (f" Of {p['failures']} failures, {p['failures_naming_a_static_conflict']} name a "
              "path the static reading lists as a conflict; the table has what the others said.")
        L.append(s)
    for n, p in order:
        if p["versions_loading"]:
            L.append(f"- `{n}`, where it loaded: the row count is the file's: "
                     f"{'yes' if p['row_count_kept_where_loaded'] else '**no**'}; kinds of "
                     f"difference: {', '.join(p['kinds_of_difference_where_loaded']) or 'none'}; "
                     "paths whose value changed: "
                     + (", ".join(f"`{x}`" for x in p["paths_whose_value_changed_where_loaded"])
                        or "none") + ".")
    WHY = {"type_conflict": "the type conflict (it loads once the column is one type)",
           "differing_keys": "the rows that differ in keys (it loads once every row has every key)",
           "either_change_alone": "either property (each change alone makes it load)",
           "both": "both properties (it loads only with both changes)",
           "not_explained": "something neither change removes",
           "not_measured": "not measured"}
    for n, per in v["what_a_failing_version_stops_on"].items():
        groups = {}
        for ver, w in per.items():
            groups.setdefault(w, []).append(ver)
        for w in sorted(groups):
            L.append(f"- `{n}`, {', '.join(sorted(groups[w], key=vkey))}: stops on {WHY[w]}.")
    L += ["", "## Controls", ""]
    if not v["controls"]:
        L += ["None: no load was measured.", ""]
    else:
        L += ["| control | holds | what it says | recorded |", "|---|---|---|---|"]
        for c in v["controls"]:
            L.append(f"| `{c['name']}` | {'yes' if c['holds'] else '**no**'} | {c['what']} | "
                     f"`{json.dumps(c['detail'], sort_keys=True)}` |")
        L += ["", f"Every control holds: {'yes' if v['controls_hold'] else '**no**'}.", ""]
    card = v["card"]
    L += ["## What the card has to say", "",
          f"Card statement: `{v['card_statement']}`.", ""]
    if v["card_statement"] == "required":
        L += [(f"The lowest measured version that loads every config is {card['datasets_min']}. "
               "`scripts/build_hf_artifacts.py` reads the `card` section of the receipt from the "
               "commit it builds, copies it into `MANIFEST.json` as `viewer_loadability` with the "
               "receipt's sha256, and writes a block under the card's `load_dataset` line that "
               f"names `datasets>={card['datasets_min']}`, the versions that failed, and a way to "
               "read the rows with any version. It refuses a receipt whose config digests are "
               "not the ones it built."), "",
              ("Whether the card of the committed index carries that block is not written here, "
               "and cannot be: the index is rebuilt after this file at every closing walk. `make "
               "hf-viewer-loadability-gate` reads the committed card and answers: exit 0 when the "
               "card holds the block word for word and the controls hold; exit 1 with `INDEX "
               "PENDING` while the committed index was built before the block existed, until "
               "`make release-refresh` (step `index` of the D107 order). `make hf-upload-gate` "
               "and an `hf-publish` that is not a dry run start with that gate."), "",
              ("The derived copy is a control, not a published file. Putting a copy with one "
               "column type and every key in the folder would let every measured version load "
               "the default config; it would also be a second file beside the sealed one, and "
               "that is the owner's decision. The script that makes the copy and the digests "
               "above are what such a file would be checked against."), ""]
    elif v["card_statement"] == "no_version_to_state":
        L += [("A config failed and no single lowest version can be named from the runs (a "
               "failing version above a loading one, or no version that loads). The gate "
               "exits 1."), ""]
    L += ["## Not shown", "",
          ("- **The dataset viewer.** Its `datasets` version is the hub's and is not readable "
          "from here, and it reads an uploaded copy. Nothing has been uploaded. Whether the "
          "viewer renders the default config is known only after `make hf-publish`, by eye on "
          "the dataset page; no credential-free command of this repository can say."),
          ("- **The remote path.** The loads read a local directory, not "
          "`load_dataset(\"<repository>\", revision=...)`. Resolution of the tag, the download "
          "and the hub's own validation of the card need the uploaded revision."),
          ("- **Other versions.** Only the versions in the table ran; `pyarrow` and python are "
          "the ones the table names, one each per `datasets` version. A later release can "
          "change what loads; the card names a lowest version, not a highest."),
          ("- **The second snippet of the card.** The block also prints a way to read the rows "
          "with any version: `hf_hub_download`, then `json.loads` per line. The download needs "
          "the uploaded revision and was not run; the line-by-line read is how the static "
          "reading above was made."),
          ("- **Other readers.** pandas, polars, DuckDB and the hub's Parquet conversion were "
          "not run."),
          ("- **The files outside the two configs.** The card offers no other file to "
          "`load_dataset`; none was read here."), "",
          "## Run it again", "",
          "```bash",
          "make hf-viewer-loadability-check    # no install, no network: static reading, derived copies, verdicts, controls, this page",
          "make hf-viewer-loadability-gate     # reads the committed card too; exit 1 until it carries the builder's block",
          "make hf-viewer-loadability HF_DATASETS_VERSIONS=\""
          + " ".join(run["datasets_requested"] for run in r["runs"]) + "\"   # the loads; installs wheels",
          "```", ""]
    return "\n".join(L)


# --------------------------------------------------------------------------- commands

def build(root: Path, index: str, runs: list, releases: list | None) -> dict:
    inp, blobs = inputs(root, index)
    static = static_section(inp, blobs)
    conversion, _ = conversion_section(inp, static, blobs)
    return {"schema": SCHEMA,
            "script_sha256": sha256(Path(__file__).read_bytes()),
            "inputs": inp, "static": static, "conversion": conversion,
            "probe": {"python": PYTHON, "hub": "offline", "token_variables_passed": [],
                      "cache": "one per `datasets` version",
                      "source": "a scratch directory: the card's front matter and the config "
                                "files under their repository paths; for a control, the same "
                                "with the derived copy in place of the file"},
            "datasets_releases_listed": releases,
            "runs": runs,
            "verdict": derive(inp, static, runs, releases, conversion)}


def dump(r: dict) -> str:
    return json.dumps(r, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def cmd_static(a) -> int:
    inp, blobs = inputs(ROOT, a.index)
    for s in static_section(inp, blobs):
        print(f"{s['name']}: {s['rows']} rows, {s['paths']} paths, "
              f"{len(s['conflicts'])} type conflict(s), {len(s['always_null'])} always null")
        for c in s["conflicts"]:
            print(f"  conflict {c['path']}: {c['types']}")
    return 0


def cmd_measure(a) -> int:
    inp, blobs = inputs(ROOT, a.index)
    static = static_section(inp, blobs)
    front = read_index(ROOT, a.index)["front_matter"]
    versions = sorted(set(a.datasets), key=vkey)
    if not versions:
        raise Refused("measure needs at least one --datasets VERSION")
    _, derived = conversion_section(inp, static, blobs)
    scratch = Path(tempfile.mkdtemp(prefix="hf-viewer-", dir=a.scratch))
    try:
        spec = lay_out(scratch, inp, blobs, static, front, derived)
        runs = []
        for v in versions:
            print(f"datasets=={v} ...", flush=True)
            runs.append(run_probe(v, spec, scratch))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    r = build(ROOT, a.index, runs, pypi_versions() if not a.no_release_list else None)
    write_files({ROOT / RECEIPT: dump(r), ROOT / NOTE: render(r)})
    v = r["verdict"]
    print(f"wrote {RECEIPT} and {NOTE}; card statement: {v['card_statement']}; "
          f"datasets_min: {v['card']['datasets_min']}; controls hold: {v['controls_hold']}")
    return 0


def problems(root: Path, receipt: dict, note: str, script_sha: str | None = None) -> list:
    """Why the committed receipt is not what this tree gives. Empty: it is."""
    out = []
    if receipt.get("schema") != SCHEMA:
        return [f"schema is {receipt.get('schema')!r}"]
    if script_sha is not None and receipt.get("script_sha256") != script_sha:
        out.append("the script changed since the receipt was written: measure again")
    try:
        inp, blobs = inputs(root, receipt["inputs"]["index"])
    except Refused as e:
        return out + [str(e)]
    if inp != receipt["inputs"]:
        moved = sorted(k for k in set(inp) | set(receipt["inputs"])
                       if inp.get(k) != receipt["inputs"].get(k))
        out.append("the inputs moved since the receipt was written (" + ", ".join(moved)
                   + "): measure again")
    static = static_section(inp, blobs)
    if static != receipt.get("static"):
        out.append("the static reading of the tree is not the receipt's")
    if conversion_section(inp, static, blobs)[0] != receipt.get("conversion"):
        out.append("the derived copies of the tree's files are not the receipt's")
    if receipt.get("probe", {}).get("token_variables_passed") != []:
        out.append("the receipt says a token variable was passed to a load")
    want = derive(receipt["inputs"], receipt["static"], receipt["runs"],
                  receipt.get("datasets_releases_listed"), receipt.get("conversion"))
    if want != receipt.get("verdict"):
        out.append("the verdict is not what the recorded sections give")
    if render(receipt) != note:
        out.append(f"{NOTE} is not the rendering of the receipt")
    return out


def cmd_check(a) -> int:
    receipt = json.loads((ROOT / RECEIPT).read_text())
    bad = problems(ROOT, receipt, (ROOT / NOTE).read_text(), sha256(Path(__file__).read_bytes()))
    for b in bad:
        print("FAIL:", b)
    if bad:
        return 1
    v = receipt["verdict"]
    print(f"hf-viewer-loadability-check: ok ({v['runs_completed']} of {v['runs']} runs completed; "
          f"card statement: {v['card_statement']}; controls hold: {'yes' if v['controls_hold'] else 'no'})")
    return 0


def card_state(root: Path, receipt_bytes: bytes) -> dict:
    """Is what the receipt requires on the card of the committed index? Read live: the
    index is rebuilt after the receipt, so no committed file can hold this answer.

    `block` is what the builder of this tree writes from this receipt. The card carries
    it only if it holds the block word for word and the index's manifest holds the entry
    the block was rendered from."""
    import build_hf_artifacts as bh

    receipt = json.loads(receipt_bytes)
    v = receipt["verdict"]
    index = root / receipt["inputs"]["index"]
    manifest = json.loads((index / "MANIFEST.json").read_text())
    card = (index / "README.md").read_text()
    try:
        entry = bh.viewer_loadability(receipt_bytes, manifest["configs"])
    except SystemExit as e:
        return {"state": "builder_refuses", "why": str(e)}
    block = bh.render_loadability({**manifest, "viewer_loadability": entry}) if entry else ""
    low = v["card"]["datasets_min"]
    out = {"datasets_min": low,
           "builder_writes_a_block": bool(block),
           "block_names_the_minimum": bool(low) and f"datasets>={low}" in block
           and bool(CARD_LIMIT.search(block)),
           "card_prints_a_load_dataset_line": "load_dataset(" in card,
           "card_names_a_version": bool(CARD_LIMIT.search(card)),
           "index_holds_the_entry": bool(entry) and manifest.get("viewer_loadability") == entry,
           "card_holds_the_block": bool(block) and block in card}
    if v["card_statement"] == "not_measured":
        out["state"] = "not_measured"
    elif v["card_statement"] == "none_needed":
        out["state"] = "none_needed"
    elif not (v["controls_hold"] and v["static_holds"] and low):
        out["state"] = "not_supported"
    elif not out["block_names_the_minimum"]:
        out["state"] = "builder_does_not_state"
    elif out["index_holds_the_entry"] and out["card_holds_the_block"]:
        out["state"] = "stated_on_card"
    else:
        out["state"] = "index_pending"
    return out


def cmd_gate(a) -> int:
    rc = cmd_check(a)
    if rc:
        return 2
    data = (ROOT / RECEIPT).read_bytes()
    v = json.loads(data)["verdict"]
    st = card_state(ROOT, data)
    if st["state"] in ("none_needed", "stated_on_card"):
        print(f"hf-viewer-loadability-gate: ok ({st['state']}"
              + (f": datasets>={st['datasets_min']}" if st["state"] == "stated_on_card" else "") + ")")
        return 0
    for n, p in v["per_config"].items():
        if p["versions_failing"]:
            print(f"config `{n}` does not load with datasets {', '.join(p['versions_failing'])} "
                  f"(lowest measured version that loads: {p['lowest_loading']}); see {NOTE}")
    if st["state"] == "index_pending":
        print(f"INDEX PENDING: the builder of this tree writes `datasets>={st['datasets_min']}` on "
              f"the card from {RECEIPT}; the committed card under {json.loads(data)['inputs']['index']}/ "
              "was built before that and does not carry it. Next: `make release-refresh` "
              "(step `index` of the closing order), then this gate again. Nothing may be uploaded "
              "from the committed index as it is.")
    elif st["state"] == "not_supported":
        for c in v["controls"]:
            if not c["holds"]:
                print(f"CONTROL DOES NOT HOLD: {c['name']}: {c['what']} {json.dumps(c['detail'])}")
        print("NOT STATED ON THE CARD: the recorded runs do not support a minimum version; "
              "measure again (make hf-viewer-loadability)")
    elif st["state"] == "not_measured":
        print("no load was measured")
    else:
        print(f"NOT STATED ON THE CARD: {st['state']}" + (f": {st['why']}" if st.get("why") else ""))
    return 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("static", cmd_static), ("measure", cmd_measure), ("check", cmd_check),
                     ("gate", cmd_gate)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        if name in ("static", "measure"):
            p.add_argument("--index", default=INDEX)
        if name == "measure":
            p.add_argument("--datasets", action="append", default=[], metavar="VERSION")
            p.add_argument("--scratch", default=None, help="parent of the scratch directory")
            p.add_argument("--no-release-list", action="store_true",
                           help="do not ask the package index which releases exist")
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except Refused as e:
        print("REFUSED:", e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
