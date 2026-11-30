"""Diagnose why the legacy v2 oracle gate fails on seed 521 when the pool is
regenerated with the current generator (D059, open item).

It patches nothing: the oracle, the engine and the generator are imported as
they are, each from the source tree it belongs to. Two modes.

  probe   run inside ONE source tree (the one on sys.path). For each seed:
          build the world with `defect_classes=None` exactly as
          `run_v2_ablation.py generate` does, record every draw of the
          injection RNG, emit the `clean` world to a scratch directory, run
          the oracle gate on it and print one JSON line.
  build   export `src/` of each historical ref with `git archive`, run `probe`
          in a subprocess against each export and against the working tree,
          compare the defects with the ones the committed legacy rows carry,
          and write results/repro/legacy_v2_seed521_diagnosis.json.

  uv run python scripts/diagnose_legacy_seed521.py build
  uv run python scripts/diagnose_legacy_seed521.py build --check   # no write; fail on drift

Scope. Worlds are generated `clean` only. The gate reads ecd.txt,
efd_contrib.txt, postings.jsonl and the perfect OCR cache, none of which depend
on the scan noise, so one regime is enough to explain a book-side miss; the
three failing rows of results/repro/legacy_v2_gate_rerun.json are the same
world under three noise labels. Nothing is written under results/v2/.

The "aggregate roll-up" figures are a diagnostic recomputation made here, from
the rendered ecd.txt. They are not an oracle verdict and no arm is scored by
them.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import random
import subprocess
import sys
import tarfile
import tempfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "repro" / "legacy_v2_seed521_diagnosis.json"
LEGACY_ROWS = ROOT / "results" / "v2" / "episodes_scripted.jsonl"
LEGACY_GATE = ROOT / "results" / "v2" / "oracle_gate.json"
RERUN_GATE = ROOT / "results" / "repro" / "legacy_v2_gate_rerun.json"
FOCUS_SEED = 521
LEGACY_SEEDS = list(range(501, 531))
J100_CLASS = "j100_vs_i155_break"
# Historical source trees the legacy pool could have been generated with.
# Tags first; the last one is the gen 2.1 snapshot branch head, by commit id.
HISTORICAL_REFS = ["prereg-v2", "v2.1-corrected-artifacts",
                   "72bc7df6eb3b4360137f7c09dbaba0faa4900ad8"]
WORKTREE = "worktree"


# --------------------------------------------------------------------------
# probe: runs against whatever `malha` is importable
# --------------------------------------------------------------------------
class TracingRandom:
    """Proxy around a random.Random that logs each public draw the injectors
    make. It is a proxy and not a subclass on purpose: a Random subclass that
    overrides random() makes CPython switch choice/randint to a different
    integer algorithm, which would change the very stream being observed."""

    METHODS = ("choice", "randint", "sample", "shuffle", "random", "uniform",
               "randrange", "choices", "getrandbits")

    def __init__(self, rng: random.Random, divert_draw: int | None = None):
        self._rng = rng
        self.trace: list[dict] = []
        # counterfactual only: answer ONE draw from a side stream, so that it
        # does not advance the shared injection stream
        self._divert_draw = divert_draw
        self._side = random.Random("seed521-counterfactual-side-stream")

    @staticmethod
    def _arg(method: str, a: tuple):
        if method in ("choice", "shuffle", "choices"):
            return len(a[0])
        if method == "sample":
            return [len(a[0]), a[1] if len(a) > 1 else None]
        return [x for x in a if isinstance(x, int)]

    def __getattr__(self, name: str):
        attr = getattr(self._rng, name)
        if name not in self.METHODS:
            return attr

        def logged(*a, **kw):
            if "k" in kw and name == "sample":
                a = (*a, kw.pop("k"))
            i = len(self.trace)
            self.trace.append({"draw": i, "method": name, "arg": self._arg(name, a)})
            if i == self._divert_draw:
                self.trace[-1]["diverted_to_side_stream"] = True
                return getattr(self._side, name)(*a, **kw)
            return attr(*a, **kw)
        return logged


def _dec(s: str) -> Decimal:
    return Decimal((s or "0").replace(",", "."))


def _ecd_view(ecd_text: str) -> dict:
    """Analytic accounts, December I155 closings and J100 rows, read from the
    rendered file with the same field positions the engine invariant uses."""
    from malha.records import parse_file
    recs = parse_file(ecd_text)
    analytic = sorted({r.fields[4] for r in recs
                       if r.reg == "I050" and len(r.fields) > 4 and r.fields[2] == "A"})
    dec_close: dict[str, Decimal] = {}
    in_dec = False
    for r in recs:
        if r.reg == "I150":
            in_dec = len(r.fields) > 1 and r.fields[1][2:4] == "12"
        if r.reg == "I155" and in_dec:
            v = _dec(r.fields[6])
            dec_close[r.fields[0]] = v if (r.fields[7] if len(r.fields) > 7 else "D") == "D" else -v
    j100 = []
    for r in recs:
        if r.reg != "J100":
            continue
        v = _dec(r.fields[4]) if len(r.fields) > 4 else Decimal(0)
        ind = r.fields[5] if len(r.fields) > 5 else "D"
        j100.append({"cod_agl": r.fields[0], "nivel": r.fields[1],
                     "signed": v if ind == "D" else -v})
    return {"analytic": analytic, "dec_close": dec_close, "j100": j100}


def _rollup_mismatches(view: dict) -> list[dict]:
    """J100 rows that are NOT analytic accounts and whose value differs from
    the signed sum of the December I155 closings of the analytic accounts
    below them. Diagnostic only."""
    out = []
    analytic = set(view["analytic"])
    for row in view["j100"]:
        cod = row["cod_agl"]
        if cod in analytic:
            continue
        below = [a for a in view["analytic"] if a.startswith(cod + ".")]
        total = sum((view["dec_close"].get(a, Decimal(0)) for a in below), Decimal(0))
        if total != row["signed"]:
            out.append({"cod_agl": cod, "j100_signed": str(row["signed"]),
                        "i155_rollup_signed": str(total),
                        "abs_gap": str(abs(total - row["signed"]))})
    return out


def probe_seed(seed: int, divert_draw: int | None = None) -> dict:
    import malha.forge.generator as gen
    from malha.forge import GEN_VERSION
    from malha.oracle.oracle import agreement, recompute

    captured: dict = {}
    real_inject = gen.inject

    def traced_inject(world, classes, rng, rederive_fn=None):
        t = TracingRandom(rng, divert_draw)
        captured["rng"] = t
        return real_inject(world, classes, t, rederive_fn=rederive_fn)

    gen.inject = traced_inject
    try:
        world = gen.build_world(seed, defect_classes=None)
    finally:
        gen.inject = real_inject
    defects = json.loads(json.dumps(world["defects"], default=str))

    with tempfile.TemporaryDirectory(prefix="malha-seed521-") as td:
        d = Path(td) / "w"
        gen.emit(world, d, scan_noise="clean")
        ecd = (d / "ecd.txt").read_text()
        efd = (d / "efd_contrib.txt").read_text()
        postings = (d / "postings.jsonl").read_text()
        emitted_defects = json.loads((d / "defects.json").read_text())
        ocr_dir = d / "truth" / "ocr_perfect"
        if not ocr_dir.is_dir():
            ocr_dir = d / "docs" / "ocr"
        ocr = ({p.stem: json.loads(p.read_text()).get("full_text", "")
                for p in sorted(ocr_dir.glob("*.json"))} if ocr_dir.is_dir() else {})
        findings = recompute(ecd, efd, postings)
        g = agreement(emitted_defects, findings, efd, postings, ocr)

    view = _ecd_view(ecd)
    analytic = set(view["analytic"])
    j100_findings = sorted(f.get("key") for f in findings
                           if f.get("rule_id") == "INV-J100-I155")
    j100 = []
    for dft, per in zip(emitted_defects, g["per_defect"]):
        if dft["defect_class"] != J100_CLASS:
            continue
        cod = dft["params"]["cod_agl"]
        j100.append({"cod_agl": cod, "vl_doc": dft["params"]["vl_doc"],
                     "row_is_analytic_account": cod in analytic,
                     "recovered_by_oracle": bool(per["found"])})
    return {
        "seed": seed, "gen_version": GEN_VERSION,
        "defect_classes": [d["defect_class"] for d in defects],
        "defects": defects,
        "injection_rng_draws": captured["rng"].trace,
        "gate": {"total": g["total"], "found": g["found"],
                 "agreement_is_one": g["agreement"] == 1.0,
                 "missed_classes": [p["defect_class"] for p in g["per_defect"]
                                    if not p["found"]]},
        "j100_defects": j100,
        "engine_inv_j100_i155_keys": j100_findings,
        "aggregate_rollup_mismatches": _rollup_mismatches(view),
        "module_src": str(Path(gen.__file__).resolve().parents[2]),
        "n_j100_rows": len(view["j100"]),
        # the injector draws uniformly among the non-zero J100 rows
        "n_nonzero_j100_rows": sum(1 for r in view["j100"] if r["signed"] != 0),
        "n_nonzero_j100_rows_not_analytic": sum(
            1 for r in view["j100"] if r["signed"] != 0 and r["cod_agl"] not in analytic),
        "n_j100_rows_on_analytic_accounts": sum(1 for r in view["j100"]
                                                if r["cod_agl"] in analytic),
        "book_sha256": {name: hashlib.sha256(txt.encode()).hexdigest()
                        for name, txt in (("ecd.txt", ecd), ("efd_contrib.txt", efd),
                                          ("postings.jsonl", postings))},
    }


def cmd_probe(seeds: list[int], divert_draw: int | None = None) -> int:
    for seed in seeds:
        print(json.dumps(probe_seed(seed, divert_draw), sort_keys=True))
    return 0


# --------------------------------------------------------------------------
# build: compare source trees
# --------------------------------------------------------------------------
def _git(*a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, check=False)


def _resolve(ref: str) -> str | None:
    r = _git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return r.stdout.decode().strip() if r.returncode == 0 else None


def _export_src(commit: str, dest: Path) -> None:
    r = _git("archive", commit, "src")
    if r.returncode != 0:
        raise RuntimeError(f"git archive {commit} failed: {r.stderr.decode()[:200]}")
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tf:
        tf.extractall(dest, filter="data")


def _run_probe(src: Path, seeds: list[int], divert_draw: int | None = None) -> dict[int, dict]:
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONHASHSEED": "0"}
    extra = [] if divert_draw is None else ["--divert-draw", str(divert_draw)]
    r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "probe",
                        "--seeds", ",".join(map(str, seeds)), *extra],
                       capture_output=True, text=True, env=env, check=False, cwd=src)
    if r.returncode != 0:
        raise RuntimeError(f"probe failed under {src}: {r.stderr[-800:]}")
    rows = {row["seed"]: row for row in map(json.loads, r.stdout.splitlines())}
    for row in rows.values():
        # the probe must have imported the tree it was asked to judge
        if Path(row.pop("module_src")) != src.resolve():
            raise RuntimeError(f"probe imported malha from outside {src}")
    return rows


def _tree_id(commit: str, path: str) -> str | None:
    r = _git("rev-parse", "--verify", "--quiet", f"{commit}:{path}")
    return r.stdout.decode().strip() if r.returncode == 0 else None


def committed_legacy_defects() -> dict[int, list]:
    """Defects carried by the committed legacy scripted rows, per seed. Every
    row of a seed must carry the same list, in every noise regime."""
    per: dict[int, list] = {}
    for line in LEGACY_ROWS.read_text().splitlines():
        row = json.loads(line)
        ds = row.get("defects")
        if ds is None:
            continue
        seed = row["seed"]
        if seed in per and per[seed] != ds:
            raise RuntimeError(f"committed legacy rows disagree on the defects of seed {seed}")
        per[seed] = ds
    return per


def _first_divergence(a: list[dict], b: list[dict]) -> dict:
    for i, (x, y) in enumerate(zip(a, b)):
        if (x["method"], x["arg"]) != (y["method"], y["arg"]):
            return {"draw": i, "legacy": {k: x[k] for k in ("method", "arg")},
                    "current": {k: y[k] for k in ("method", "arg")}}
    if len(a) != len(b):
        return {"draw": min(len(a), len(b)), "legacy": None, "current": None,
                "note": "one trace is a prefix of the other"}
    return {}


def _summ(rows: dict[int, dict], committed: dict[int, list]) -> dict:
    j_seeds = [s for s in sorted(rows) if rows[s]["j100_defects"]]
    agg = [s for s in j_seeds
           if any(not j["row_is_analytic_account"] for j in rows[s]["j100_defects"])]
    return {
        "gen_versions": sorted({rows[s]["gen_version"] for s in rows}),
        "seeds": len(rows),
        "gate_failing_seeds": [s for s in sorted(rows) if not rows[s]["gate"]["agreement_is_one"]],
        "seeds_with_j100_defect": j_seeds,
        "j100_defect_on_non_analytic_row": agg,
        "j100_defect_not_recovered": [s for s in j_seeds
                                      if any(not j["recovered_by_oracle"]
                                             for j in rows[s]["j100_defects"])],
        "seeds_whose_defects_equal_committed_legacy_rows":
            sum(1 for s in rows if rows[s]["defects"] == committed.get(s)),
        "seeds_whose_defect_classes_equal_committed_legacy_rows":
            sum(1 for s in rows
                if rows[s]["defect_classes"] == [d["defect_class"] for d in committed.get(s, [])]),
        "seeds_whose_defect_class_multisets_equal_committed_legacy_rows":
            sum(1 for s in rows
                if sorted(rows[s]["defect_classes"])
                == sorted(d["defect_class"] for d in committed.get(s, []))),
        "nonzero_j100_rows_not_analytic_over_nonzero_j100_rows": [
            sum(rows[s]["n_nonzero_j100_rows_not_analytic"] for s in rows),
            sum(rows[s]["n_nonzero_j100_rows"] for s in rows)],
        "seeds_whose_defects_differ_from_committed_legacy_rows":
            [s for s in sorted(rows) if rows[s]["defects"] != committed.get(s)],
        "per_seed": {str(s): {
            "defect_classes": rows[s]["defect_classes"],
            "j100_defects": rows[s]["j100_defects"],
            "gate": rows[s]["gate"],
            "aggregate_rollup_mismatches": rows[s]["aggregate_rollup_mismatches"],
            "defects_equal_committed_legacy_rows": rows[s]["defects"] == committed.get(s),
            "book_sha256": rows[s]["book_sha256"],
        } for s in sorted(rows)},
    }


def build() -> dict:
    committed = committed_legacy_defects()
    trees: dict[str, dict] = {}
    skipped: list[dict] = []
    probes: dict[str, dict[int, dict]] = {}
    with tempfile.TemporaryDirectory(prefix="malha-seed521-src-") as td:
        for ref in HISTORICAL_REFS:
            commit = _resolve(ref)
            if commit is None:
                skipped.append({"ref": ref, "reason": "not present in this clone"})
                continue
            dest = Path(td) / commit[:12]
            _export_src(commit, dest)
            probes[ref] = _run_probe(dest / "src", LEGACY_SEEDS)
            trees[ref] = {"commit": commit,
                          "forge_tree": _tree_id(commit, "src/malha/forge"),
                          "engine_tree": _tree_id(commit, "src/malha/engine"),
                          "oracle_tree": _tree_id(commit, "src/malha/oracle")}
        probes[WORKTREE] = _run_probe(ROOT / "src", LEGACY_SEEDS)
    head = _resolve("HEAD")
    trees[WORKTREE] = {"commit": None, "note": "src/ of the working tree (frozen; "
                       "equal to HEAD's src/ unless the tree is dirty)",
                       "forge_tree": _tree_id(head, "src/malha/forge") if head else None,
                       "engine_tree": _tree_id(head, "src/malha/engine") if head else None,
                       "oracle_tree": _tree_id(head, "src/malha/oracle") if head else None}

    cur = probes[WORKTREE][FOCUS_SEED]
    focus = {"seed": FOCUS_SEED,
             "committed_legacy_rows": {
                 "defects": committed.get(FOCUS_SEED),
                 "j100_cod_agl": [d["params"]["cod_agl"] for d in committed.get(FOCUS_SEED, [])
                                  if d["defect_class"] == J100_CLASS]},
             "by_tree": {}}
    for name, rows in probes.items():
        row = rows[FOCUS_SEED]
        entry = {k: row[k] for k in (
            "gen_version", "defect_classes", "defects", "injection_rng_draws", "gate",
            "j100_defects", "engine_inv_j100_i155_keys", "aggregate_rollup_mismatches",
            "n_j100_rows", "n_j100_rows_on_analytic_accounts", "n_nonzero_j100_rows",
            "n_nonzero_j100_rows_not_analytic", "book_sha256")}
        entry["defects_equal_committed_legacy_rows"] = row["defects"] == committed.get(FOCUS_SEED)
        if name != WORKTREE:
            entry["first_rng_divergence_from_worktree"] = _first_divergence(
                row["injection_rng_draws"], cur["injection_rng_draws"])
        focus["by_tree"][name] = entry

    # Counterfactual, current tree only: the one draw the legacy trees do not
    # make is answered from a side stream, so the shared stream is consumed as
    # the legacy trees consume it. Nothing in src/ is changed and the world it
    # yields was never measured by anyone.
    counterfactual: dict = {"run": False, "reason": "no historical tree in this clone"}
    legacy_names = [n for n in probes if n != WORKTREE]
    if legacy_names:
        div = focus["by_tree"][legacy_names[0]]["first_rng_divergence_from_worktree"]
        cf = _run_probe(ROOT / "src", [FOCUS_SEED], divert_draw=div["draw"])[FOCUS_SEED]
        counterfactual = {
            "run": True, "tree": WORKTREE, "diverted_draw": div["draw"],
            "divergence_taken_from": legacy_names[0],
            "injection_rng_draws": cf["injection_rng_draws"],
            "j100_defects": cf["j100_defects"], "gate": cf["gate"],
            "j100_cod_agl_equals_committed_legacy_rows":
                [j["cod_agl"] for j in cf["j100_defects"]]
                == focus["committed_legacy_rows"]["j100_cod_agl"],
            "note": "observer-side intervention; not a registered or measured world",
        }
    focus["counterfactual_without_the_extra_draw"] = counterfactual

    return {
        "what": "Root-cause diagnosis of the legacy v2 oracle-gate failure on seed 521 "
                "(D059). Generated by scripts/diagnose_legacy_seed521.py build; "
                "clean worlds only; nothing under results/v2 is written.",
        "inputs": {
            "committed_legacy_rows": str(LEGACY_ROWS.relative_to(ROOT)),
            "committed_legacy_gate": json.loads(LEGACY_GATE.read_text()),
            "regenerated_gate_rerun_failures": json.loads(RERUN_GATE.read_text())["failures"],
        },
        "source_trees": trees,
        "skipped_refs": skipped,
        "focus": focus,
        "legacy_pool_501_530": {name: _summ(rows, committed) for name, rows in probes.items()},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("probe")
    p.add_argument("--seeds", default=str(FOCUS_SEED))
    p.add_argument("--divert-draw", type=int, default=None)
    b = sub.add_parser("build")
    b.add_argument("--out", default=str(OUT))
    b.add_argument("--check", action="store_true",
                   help="write nothing; exit 1 if the committed artifact differs")
    a = ap.parse_args(argv)
    if a.cmd == "probe":
        return cmd_probe([int(s) for s in a.seeds.split(",") if s], a.divert_draw)
    text = json.dumps(build(), indent=1, sort_keys=True) + "\n"
    out = Path(a.out)
    if a.check:
        if not out.exists() or out.read_text() != text:
            print(f"DRIFT: {out} differs from a fresh build", file=sys.stderr)
            return 1
        print(f"ok: {out} equals a fresh build")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
