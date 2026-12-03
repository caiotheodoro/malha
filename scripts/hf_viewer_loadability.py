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
  check    writes nothing, installs nothing, contacts nothing. The static
           reading is made again from the tree and compared with the receipt;
           the verdicts are derived again from the recorded runs; the note is
           rendered again; the script's own hash is compared.
  gate     exit 0 only if every measured version loaded every config, or the
           committed card says which `datasets` version it needs. Otherwise
           exit 1 and the caveat the card does not carry. It is not part of
           `make validate`: whether the card changes is the owner's decision,
           and a card change restarts the D107 order.

    uv run python scripts/hf_viewer_loadability.py static
    uv run python scripts/hf_viewer_loadability.py measure --datasets 5.2.0 --datasets 4.0.0
    uv run python scripts/hf_viewer_loadability.py check
    uv run python scripts/hf_viewer_loadability.py gate

What the receipt is tied to: the sha256 of each config file, the card's front
matter and this script. Not the index's source commit: `make release-refresh`
rewrites the commit on the card at every closing walk, and the two files and
the front matter do not move with it.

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
SCHEMA = "malha-hf-viewer-loadability/1"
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
             "card_default_config": next((c["name"] for c in yaml_cfg if c["default"]), None),
             "card_prints_a_load_dataset_line": "load_dataset(" in idx["card"],
             "card_states_a_datasets_version": bool(CARD_LIMIT.search(idx["card"]))},
            blobs)


def static_section(inp: dict, blobs: dict) -> list:
    out = []
    for c in inp["configs"]:
        s = static_reading(read_rows(blobs[c["name"]]))
        s = {"name": c["name"], **s, "rows_equal_index": s["rows"] == c["rows_in_index"]}
        out.append(s)
    return out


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
    s = " ".join(str(s).replace(spec["dir"], "<dir>").split())[:300]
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
try:
    out["config_names"] = sorted(datasets.get_dataset_config_names(spec["dir"]))
except Exception as e:
    out["config_names_error"] = type(e).__name__ + ": " + clean(e)
for c in spec["configs"]:
    row = {"name": c["name"]}
    try:
        ds = datasets.load_dataset(spec["dir"], c["name"], split="train")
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
                d = found.setdefault((path, kind), {"path": path, "kind": kind, "rows": set(),
                                                    "in_file": repr(x)[:60], "loaded": repr(y)[:60],
                                                    "max_relative_change": 0.0})
                d["rows"].add(id(a))
                if kind == "float_changed" and x:
                    d["max_relative_change"] = max(d["max_relative_change"], abs(y - x) / abs(x))
            equal += n == 0
        if len(raw) != ds.num_rows:
            equal = 0
        differences = []
        for key in sorted(found):
            d = found[key]
            d["rows"] = len(d["rows"])
            if d["kind"] != "float_changed":
                del d["max_relative_change"]
            differences.append(d)
        feats = {}
        for p in c["conflict_columns"]:
            feats[p] = repr(ds.features[p]) if p in ds.features else None
        row.update(loaded=True, rows=ds.num_rows, columns=len(ds.features),
                   rows_equal_to_file=equal, differences=differences,
                   conflict_column_features=feats)
    out["configs"].append(row)
json.dump(out, open(sys.argv[2], "w"), sort_keys=True)
'''


def _probe_env(home: Path) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in TOKEN_VARS and not k.startswith(("HF_", "HUGGING"))}
    env.update(HF_HOME=str(home), HF_HUB_OFFLINE="1", HF_DATASETS_OFFLINE="1",
               HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_PROGRESS_BARS="1")
    return env


def run_probe(version: str, inp: dict, blobs: dict, static: list, front: str, scratch: Path) -> dict:
    repo = scratch / "repo"
    if repo.exists():
        shutil.rmtree(repo)
    spec = {"dir": str(repo), "configs": []}
    repo.mkdir(parents=True)
    (repo / "README.md").write_text(f"---\n{front}---\n")
    by = {s["name"]: s for s in static}
    for c in inp["configs"]:
        f = repo / c["path"]
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(blobs[c["name"]])
        cols = sorted({x["path"].split("/")[1].split("[")[0] for x in by[c["name"]]["conflicts"]})
        spec["configs"].append({"name": c["name"], "file": str(f), "conflict_columns": cols})
    (scratch / "spec.json").write_text(json.dumps(spec))
    (scratch / "probe.py").write_text(PROBE)
    out = scratch / f"out-{version}.json"
    base = ["uv", "run", "-q", "--no-project", "--python", PYTHON, "--with", f"datasets=={version}"]
    env = _probe_env(scratch / "hf_home")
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

def derive(inp: dict, static: list, runs: list, releases: list | None) -> dict:
    """Every verdict from the recorded sections. Pure."""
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
    states = inp["card_states_a_datasets_version"]
    if not ran:
        caveat = "not_measured"
    elif all_load:
        caveat = "none_found"
    else:
        caveat = "stated_on_card" if states else "open"
    return {"static_holds": all(s["rows_equal_index"] for s in static)
            and inp["card_and_index_name_the_same_configs"],
            "runs": len(runs), "runs_completed": len(ran),
            "every_measured_version_loads_every_config": all_load,
            "per_config": per,
            "card_states_a_datasets_version": states,
            "card_caveat": caveat}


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
          "is not affected by anything below."), "",
          "## Measured loads", ""]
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
    L += ["",
          (f"The card prints a `load_dataset` line: "
          f"{'yes' if inp['card_prints_a_load_dataset_line'] else 'no'}. "
          f"The card says which `datasets` version that line needs: "
          f"{'yes' if inp['card_states_a_datasets_version'] else '**no**'}."), "",
          f"Card caveat: `{v['card_caveat']}`.", ""]
    if v["card_caveat"] == "open":
        L += [("`open` means: a reader who follows the card with one of the failing versions gets "
              "an error on the default config, and the card does not warn of it. `make "
              "hf-viewer-loadability-gate` exits 1 while this stands. The card is written by "
              "`scripts/build_hf_artifacts.py`; a sentence added there changes a builder script, "
              "so the index, the cross-gzip receipt and the offline proof are measured again "
              "(the D107 order from step `index`). The two files are sealed results and are not "
              "what would change."), ""]
    L += ["## Not shown", "",
          ("- **The dataset viewer.** Its `datasets` version is the hub's and is not readable "
          "from here, and it reads an uploaded copy. Nothing has been uploaded. Whether the "
          "viewer renders the default config is known only after `make hf-publish`, by eye on "
          "the dataset page; no credential-free command of this repository can say."),
          ("- **The remote path.** The loads read a local directory, not "
          "`load_dataset(\"<repository>\", revision=...)`. Resolution of the tag, the download "
          "and the hub's own validation of the card need the uploaded revision."),
          ("- **Other versions.** Only the versions in the table ran; `pyarrow` and python are "
          "the ones the table names, one each per `datasets` version."),
          ("- **Other readers.** pandas, polars, DuckDB and the hub's Parquet conversion were "
          "not run."),
          ("- **The files outside the two configs.** The card offers no other file to "
          "`load_dataset`; none was read here."), "",
          "## Run it again", "",
          "```bash",
          "make hf-viewer-loadability-check    # no install, no network: static reading, verdicts, this page",
          "make hf-viewer-loadability-gate     # exit 1 while the caveat is open",
          "make hf-viewer-loadability HF_DATASETS_VERSIONS=\""
          + " ".join(run["datasets_requested"] for run in r["runs"]) + "\"   # the loads; installs wheels",
          "```", ""]
    return "\n".join(L)


# --------------------------------------------------------------------------- commands

def build(root: Path, index: str, runs: list, releases: list | None) -> dict:
    inp, blobs = inputs(root, index)
    static = static_section(inp, blobs)
    return {"schema": SCHEMA,
            "script_sha256": sha256(Path(__file__).read_bytes()),
            "inputs": inp, "static": static,
            "probe": {"python": PYTHON, "hub": "offline", "token_variables_passed": [],
                      "source": "a scratch directory: the card's front matter and the config "
                                "files under their repository paths"},
            "datasets_releases_listed": releases,
            "runs": runs,
            "verdict": derive(inp, static, runs, releases)}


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
    scratch = Path(tempfile.mkdtemp(prefix="hf-viewer-", dir=a.scratch))
    try:
        runs = []
        for v in versions:
            print(f"datasets=={v} ...", flush=True)
            runs.append(run_probe(v, inp, blobs, static, front, scratch))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    r = build(ROOT, a.index, runs, pypi_versions() if not a.no_release_list else None)
    write_files({ROOT / RECEIPT: dump(r), ROOT / NOTE: render(r)})
    print(f"wrote {RECEIPT} and {NOTE}; card caveat: {r['verdict']['card_caveat']}")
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
    if static_section(inp, blobs) != receipt.get("static"):
        out.append("the static reading of the tree is not the receipt's")
    if receipt.get("probe", {}).get("token_variables_passed") != []:
        out.append("the receipt says a token variable was passed to a load")
    want = derive(receipt["inputs"], receipt["static"], receipt["runs"],
                  receipt.get("datasets_releases_listed"))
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
          f"card caveat: {v['card_caveat']})")
    return 0


def cmd_gate(a) -> int:
    rc = cmd_check(a)
    if rc:
        return 2
    v = json.loads((ROOT / RECEIPT).read_text())["verdict"]
    if v["card_caveat"] in ("none_found", "stated_on_card") and v["static_holds"]:
        print("hf-viewer-loadability-gate: ok")
        return 0
    for n, p in v["per_config"].items():
        if p["versions_failing"]:
            print(f"NOT STATED ON THE CARD: config `{n}` does not load with datasets "
                  f"{', '.join(p['versions_failing'])} (lowest measured version that loads: "
                  f"{p['lowest_loading']}); see {NOTE}")
    if v["card_caveat"] == "not_measured":
        print("no load was measured")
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
