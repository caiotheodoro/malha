"""POST HOC: the strong floor with a format-tolerant delivery-stamp date rule.

    uv run python scripts/posthoc_date_floor.py run --pool-root <dir>   # needs the worlds
    uv run python scripts/posthoc_date_floor.py build                   # from committed rows

Why this exists (docs/DECISIONS.md D059). D058 found that the whole registered H5
margin is `scan_cutoff_delivery` on the reworded slice, where the delivery stamp
is printed `05 JAN 2026` and the frozen floor's pattern (`0[1-9]/01/YYYY`,
src/malha/eval/arms.py) reads only the slashed form. D058 could only show the
contrast *without* that class and named the missing measurement: a floor with a
second date pattern, not written because it would have been a change under
`src/`. This script is that floor, written outside `src/`.

What it is NOT. It is not a registered arm and not a registered reading. The
rule was written after the registered result, the by-class review and the
generator's stamp format were all known; a rule written with that knowledge
will read that format. It answers one counterfactual question only: what the
H5 cell reads when the floor's date *parser* is widened and nothing else moves.
Every row, artifact field and sentence it produces says "post hoc".

The counterfactual arm `ocr_rules_book4_datetol` is, per world:

    findings of the frozen `ocr_rules_book4`  (run through the frozen code)
  + `scan_cutoff_delivery` findings of `date_tolerant_cutoff` below.

The added rule keeps the frozen predicate (delivery slip only; stamp in January,
day 01-09; year = document year + 1; document dated December in the filed C100)
and replaces only how a date is recognised: numeric dates with `/`, `-`, `.` or
spaces, and day + Portuguese month name or abbreviation + year. The month table
is the calendar, typed here; nothing is imported from the generator's lexicon.
`ocr_rules_book4_datetol_anyday` drops the day 01-09 window (sensitivity).

`run` requires the pool worlds on disk, requires each world's hash to equal the
committed POOL_MANIFEST.json, and requires the frozen floor run on that world to
reproduce the committed episode row's findings exactly before it writes a
counterfactual row. `build` scores the committed counterfactual rows against the
committed agent rows through `build_v2_tables._score_row` and
`build_v22_tables.paired_stats` (the registered scoring path), so a clone
without worlds can rebuild every number.

No number is typed here.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import unicodedata
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_date_floor.py"
SCHEMA = "malha-v22-posthoc-date-floor-1"
V22 = REPO / "results" / "v22"
OUT_DIR = V22 / "posthoc_date_floor"
ROWS = OUT_DIR / "episodes_date_floor.jsonl"
OUT = OUT_DIR / "date_floor_counterfactual.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
EPISODES = V22 / "episodes_v22.jsonl"
REGISTERED = V22 / "registered_analysis.json"
ZERO = Decimal(0)

FROZEN = "ocr_rules_book4"
ARM = "ocr_rules_book4_datetol"
ARM_ANYDAY = "ocr_rules_book4_datetol_anyday"
VARIANTS = {ARM: {"day_window": (1, 9)}, ARM_ANYDAY: {"day_window": (1, 31)}}
CLASS = "scan_cutoff_delivery"
NOISE = "clean"
# pool label -> (slice directory under the pool root, committed manifest)
POOLS = {"v22_subtle": "subtle", "v22": "confirmatory"}


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# the rule
# ---------------------------------------------------------------------------
_MONTH_NAMES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO",
                "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"]
MONTHS = {**{n: i + 1 for i, n in enumerate(_MONTH_NAMES)},
          **{n[:3]: i + 1 for i, n in enumerate(_MONTH_NAMES)}}
_SEP = r"(?:\s*[/.\-]\s*|\s+(?:DE\s+)?)"
_NUMERIC = re.compile(r"(?<!\d)(\d{1,2})" + _SEP + r"(\d{1,2})" + _SEP + r"(\d{4})(?!\d)")
_TEXTUAL = re.compile(
    r"(?<!\d)(\d{1,2})" + _SEP + "(" + "|".join(sorted(MONTHS, key=len, reverse=True))
    + r")\b\.?" + _SEP + r"(\d{4})(?!\d)")


def _fold(text: str) -> str:
    """Upper case, accents removed (MARÇO -> MARCO)."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.upper())
                   if not unicodedata.combining(c))


def parse_dates(text: str) -> list[tuple[int, int, int]]:
    """Every (day, month, year) written in `text`, in the formats listed above."""
    t = _fold(text)
    out = []
    for m in _NUMERIC.finditer(t):
        out.append((m.start(), int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in _TEXTUAL.finditer(t):
        out.append((m.start(), int(m.group(1)), MONTHS[m.group(2)], int(m.group(3))))
    return [(d, mo, y) for _pos, d, mo, y in sorted(out) if 1 <= d <= 31 and 1 <= mo <= 12]


def is_january_cutoff(text: str, dt_doc: str | None, day_window=(1, 9)) -> bool:
    """The frozen predicate over the tolerant parser. `dt_doc` is C100 DT_DOC, DDMMYYYY."""
    if not dt_doc or len(dt_doc) != 8 or dt_doc[2:4] != "12":
        return False
    lo, hi = day_window
    return any(mo == 1 and lo <= d <= hi and y == int(dt_doc[4:8]) + 1
               for d, mo, y in parse_dates(text))


def _c100_dates(efd_text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for rec in efd_text.splitlines():
        if rec.startswith("|C100|"):
            parts = rec.split("|")
            if len(parts) > 10:
                out.setdefault(parts[8], parts[10])
    return out


def date_tolerant_cutoff(world_dir: Path, day_window=(1, 9)) -> list[dict]:
    """`scan_cutoff_delivery` findings from the agent-visible OCR cache (docs/ocr)
    and the filed EFD. Reads neither truth/ nor defects.json."""
    d = Path(world_dir)
    ocr = d / "docs" / "ocr"
    if not ocr.is_dir():
        return []
    dates = _c100_dates((d / "efd_contrib.txt").read_text())
    out = []
    for jp in sorted(ocr.glob("*.json")):
        doc = json.loads(jp.read_text())
        sid = doc["doc_id"]
        if not sid.endswith("-CANH"):
            continue
        num_doc = sid.removesuffix("-CANH").split("-")[-1]
        if is_january_cutoff(doc.get("full_text", ""), dates.get(num_doc), day_window):
            out.append({"defect_class": CLASS, "claim": None, "confidence": None,
                        "citations": [{"file": "efd_contrib.txt", "record": "C100",
                                       "key": num_doc}],
                        "detail": f"posthoc date_tolerant: january stamp in {sid}"})
    return out


def merge(frozen_findings: list[dict], extra: list[dict]) -> list[dict]:
    """Frozen findings first, then the added ones the frozen floor did not already
    raise (same de-duplication key as the frozen ocr_rules: class + cited key)."""
    out = list(frozen_findings)
    for f in extra:
        keys = {c["key"] for c in f["citations"]}
        if not any(g["defect_class"] == f["defect_class"]
                   and any(c.get("key") in keys for c in g.get("citations", []))
                   for g in out):
            out.append(f)
    return out


# ---------------------------------------------------------------------------
# run: worlds -> counterfactual rows
# ---------------------------------------------------------------------------
def _norm_finding(f: dict) -> dict:
    return json.loads(json.dumps(f, sort_keys=True, default=str))


def run(pool_root: Path, rows_out: Path = ROWS, episodes: Path = EPISODES) -> int:
    from malha.eval.arms import run_arm
    from malha.eval.scorer import score
    from malha.forge.generator import world_hash

    R = _load("build_v22_registered")
    committed = R.load_pool_rows(episodes)
    out_rows = []
    for pool, slice_name in POOLS.items():
        manifest = json.loads((V22 / "pool" / slice_name / "POOL_MANIFEST.json").read_text())
        frozen = {r["seed"]: r for r in committed[pool]
                  if r["arm"] == FROZEN and r["noise"] == NOISE}
        for seed in sorted(frozen):
            d = pool_root / slice_name / NOISE / f"seed{seed}"
            if not (d / "world.json").exists():
                raise SystemExit(f"world missing: {d} (regenerate with "
                                 "scripts/generate_v22_pool.py generate)")
            want = manifest["world_hashes"][f"{NOISE}/seed{seed}"]
            got = world_hash(d)
            if got != want:
                raise SystemExit(f"{d}: world hash {got} != committed manifest {want}")
            base = frozen[seed]
            res = run_arm(FROZEN, d)
            again = [_norm_finding(f.model_dump()) for f in res.findings]
            if again != [_norm_finding(f) for f in base["findings"]]:
                raise SystemExit(f"{pool} seed {seed}: frozen floor on the regenerated world "
                                 "does not reproduce the committed row")
            for arm, spec in VARIANTS.items():
                extra = date_tolerant_cutoff(d, spec["day_window"])
                findings = merge(again, extra)
                s = score(base["defects"], findings, Decimal(base["receita_bruta"]), "neutral")
                out_rows.append({
                    **base, "arm": arm, "variant": arm, "arm_kind": "scripted_post_hoc",
                    "status": "post_hoc", "derived_from_arm": FROZEN,
                    "generated_by": SCRIPT, "world_hash": got,
                    "n_added_findings": len(findings) - len(again),
                    "findings": findings, "neutral_loss": s["expected_loss_brl"],
                    "tp": s["tp"], "fp": s["fp"], "fn": s["fn"]})
    rows_out.parent.mkdir(parents=True, exist_ok=True)
    rows_out.write_text("".join(json.dumps(r, sort_keys=True, default=str) + "\n"
                                for r in out_rows))
    print(f"{len(out_rows)} post hoc rows -> {rows_out}")
    return 0


# ---------------------------------------------------------------------------
# build: committed rows -> artifact
# ---------------------------------------------------------------------------
def _slim(c: dict) -> dict:
    return {k: c[k] for k in ("point", "ci95", "ci95_bca", "n_worlds", "n_b_cheaper",
                              "n_a_cheaper", "n_tied", "sign_test_p", "perm_p",
                              "mean_a", "mean_b", "decision")}


def analyse(episodes: Path = EPISODES, registered: Path = REGISTERED,
            rows_path: Path = ROWS) -> dict:
    H = _load("build_v22_h5")
    R, T = H.R, H.T
    by_pool = R.load_pool_rows(episodes)
    cf: dict[str, list[dict]] = {}
    for ln in rows_path.read_text().splitlines():
        r = json.loads(ln)
        assert r["status"] == "post_hoc" and r["arm"] in VARIANTS and r["noise"] == NOISE
        cf.setdefault(r["pool"], []).append(r)
    reg = json.loads(registered.read_text())
    h5 = reg["hypotheses"]["H5"]
    p = h5["primary"]
    agent, pool, noise = p["b"], p["pool"], p["noise"]
    assert p["a"] == FROZEN and noise == NOISE and pool == "v22_subtle"
    rows = by_pool[pool] + cf[pool]

    def cell(rs, arm):
        return sorted((r for r in rs if r["arm"] == arm and r["noise"] == noise),
                      key=lambda r: r["seed"])

    frozen_rows = cell(rows, FROZEN)
    seeds = [r["seed"] for r in frozen_rows]
    assert len(seeds) == p["n_worlds"]
    for arm in VARIANTS:                      # the counterfactual only ever adds findings
        for fr, cr in zip(frozen_rows, cell(rows, arm), strict=True):
            assert fr["seed"] == cr["seed"] and fr["defects"] == cr["defects"]
            n = len(fr["findings"])
            assert cr["findings"][:n] == fr["findings"]
            assert all(f["defect_class"] == CLASS for f in cr["findings"][n:])

    allc = {d["defect_class"] for r in frozen_rows for d in r["defects"]} \
        | {f["defect_class"] for arm in (FROZEN, ARM, agent) for r in cell(rows, arm)
           for f in r["findings"]}
    not_surface = allc - {CLASS}

    def con(a, b, cls=None, **kw):
        return _slim(H.sliced_contrast(rows, a, b, noise, cls, **kw))

    registered_again = con(FROZEN, agent)
    assert abs(registered_again["point"] - p["point"]) < 1e-6
    assert registered_again["ci95"] == p["ci95"]

    def tally(arm, cls):
        t = H.class_tally(cell(rows, arm), cls)
        return {"defects": t["defects"], "tp": t["tp"], "fn": t["fn"], "fp": t["fp"],
                "miss_loss_per_world": float(t["miss_loss_total"] / len(seeds))}

    def variant_block(arm):
        main = con(arm, agent)
        grid = {f"{prof}_r{rw}": {
            "frozen_floor": {k: h5["grid"][f"{prof}_r{rw}"][k]
                             for k in ("point", "ci95", "decision")},
            "date_tolerant_floor": {k: v for k, v in
                                    con(arm, agent, profile=prof, rework=rw).items()
                                    if k in ("point", "ci95", "decision", "n_b_cheaper",
                                             "n_a_cheaper", "n_tied")}}
            for prof in T.PROFILES for rw in T.REWORKS}
        strict = con(arm, agent, mode=reg["robustness_scorer_mode"])
        return {
            "status": "post_hoc",
            "day_window": list(VARIANTS[arm]["day_window"]),
            "n_added_findings": sum(r["n_added_findings"] for r in cell(rows, arm)),
            "date_class": {"frozen_floor": tally(FROZEN, CLASS),
                           "date_tolerant_floor": tally(arm, CLASS),
                           "agent": tally(agent, CLASS)},
            "contrasts_vs_agent": {
                "all_classes": {**main, "classes": "all"},
                "date_class_only": {**con(arm, agent, {CLASS}), "classes": [CLASS]},
                "without_date_class": {**con(arm, agent, not_surface),
                                       "classes": f"all but {CLASS}"},
                "semantic_classes_only": {**con(arm, agent, set(H.SEMANTIC)),
                                          "classes": H.SEMANTIC}},
            "frozen_floor_minus_date_tolerant_floor": con(FROZEN, arm),
            "strict_cap3_vs_agent": strict,
            "price_grid_vs_agent": grid,
            "grid_decisions": {
                "frozen_floor": _count(g["frozen_floor"]["decision"] for g in grid.values()),
                "date_tolerant_floor": _count(g["date_tolerant_floor"]["decision"]
                                              for g in grid.values())},
            "reading_changes_vs_registered": main["decision"] != registered_again["decision"],
        }

    variants = {arm: variant_block(arm) for arm in VARIANTS}

    # the proxy D058 could offer, next to the measurement
    hd = json.loads((V22 / "h5_decomposition.json").read_text())
    proxy = hd["contrasts"]["without_surface_form_class"]
    measured = variants[ARM]["contrasts_vs_agent"]["all_classes"]

    # no regression where the stamp is already slashed: original-wording pool
    comp = h5["companion"]["contrast"]
    crow = by_pool[comp["pool"]] + cf[comp["pool"]]
    c_frozen = sorted((r for r in crow if r["arm"] == FROZEN and r["noise"] == comp["noise"]),
                      key=lambda r: r["seed"])
    companion = {"pool": comp["pool"], "noise": comp["noise"], "n_worlds": len(c_frozen)}
    for arm in VARIANTS:
        c_cf = sorted((r for r in crow if r["arm"] == arm), key=lambda r: r["seed"])
        assert [r["seed"] for r in c_cf] == [r["seed"] for r in c_frozen]
        companion[arm] = {
            "worlds_with_identical_findings": sum(a["findings"] == b["findings"]
                                                  for a, b in zip(c_frozen, c_cf, strict=True)),
            "n_added_findings": sum(r["n_added_findings"] for r in c_cf)}

    # benign stamps in the new format (texture the generator plants on clean slips)
    tex, _src = H.load_texture()
    texture = {arm: H.texture_fp(cell(rows, arm), tex)
               for arm in (FROZEN, *VARIANTS, agent)}
    texture = {arm: {k: t[k] for k in ("worlds", "fp_total", "fp_on_texture_any_class",
                                       "fp_on_texture_matched_class")}
               | {"fp_on_benign_canhoto_stamp": t["any_class_by_kind"]["benign_canhoto_stamp"]}
               for arm, t in texture.items()}

    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "decision_entry": "docs/DECISIONS.md D059",
        "not_a_registered_reading": (
            "H5 as registered is the frozen floor against the agent and is unchanged "
            "(registered_analysis.json). The arm here was written after that result, the "
            "by-class review (D058) and the generator's stamp format were known."),
        "inputs": {
            "episodes": {"path": H.rel(episodes), "sha256": T.sha256_file(episodes)},
            "registered_analysis": {"path": H.rel(registered),
                                    "sha256": T.sha256_file(registered)},
            "post_hoc_rows": {"path": H.rel(rows_path), "sha256": T.sha256_file(rows_path)},
            "h5_decomposition": {"path": H.rel(V22 / "h5_decomposition.json"),
                                 "sha256": T.sha256_file(V22 / "h5_decomposition.json")}},
        "cell": {"pool": pool, "noise": noise, "n_worlds": len(seeds), "agent": agent,
                 "frozen_floor": FROZEN, "primary_counterfactual_arm": ARM,
                 "sensitivity_arm": ARM_ANYDAY, "profile": T.PRIMARY_PROFILE,
                 "fp_rework_brl": str(T.PRIMARY_REWORK), "scorer_mode": "permissive",
                 "bootstrap": {"seed": T.B.BOOTSTRAP_SEED, "n_resamples": T.B.N_RESAMPLES}},
        "convention": ("Delta = EL(a) - EL(b), BRL per world; in *_vs_agent blocks a is the "
                       "floor and b the agent, so positive means the agent is cheaper"),
        "rule": {
            "added_class": CLASS,
            "predicate": ("delivery slip; a date in January, day inside day_window, year = "
                          "document year + 1; document dated December in the filed C100"),
            "formats": ["DD/MM/YYYY", "DD-MM-YYYY", "DD.MM.YYYY", "DD MM YYYY",
                        "DD <month name or 3-letter abbreviation> YYYY",
                        "DD de <month> de YYYY"],
            "reads": ["docs/ocr/*.json", "efd_contrib.txt"],
            "frozen_rule_untouched": "src/malha/eval/arms.py::scripted_ocr_rules"},
        "registered_h5_frozen_floor_vs_agent": {**registered_again, "status": "registered (H5)"},
        "variants": variants,
        "d058_proxy_vs_measurement": {
            "what": ("D058 offered the registered contrast without the date-format class as the "
                     "nearest available reading of a format-tolerant floor; this is that proxy "
                     "next to the measured counterfactual"),
            "proxy_without_date_class": {k: proxy[k] for k in ("point", "ci95", "decision")},
            "measured_date_tolerant_floor": {k: measured[k] for k in ("point", "ci95",
                                                                     "decision")},
            "point_difference": measured["point"] - proxy["point"]},
        "original_wording_pool_no_regression": companion,
        "texture_false_positives": texture,
        "limits": [
            "post hoc: the rule was written knowing the stamp format of the slice",
            "clean scans only: the agent was not run on this slice under scan noise",
            "one agent arm, one episode per world, 30 worlds, 15 date-format defects",
            "widens the date parser only; no rule was added for the semantic classes"],
    }


def _count(it) -> dict:
    out: dict[str, int] = {}
    for x in it:
        out[x] = out.get(x, 0) + 1
    return dict(sorted(out.items()))


def _f(x: float) -> str:
    return f"{x:+,.0f}"


def _ci(c: dict) -> str:
    return f"{_f(c['point'])} [{_f(c['ci95'][0])}, {_f(c['ci95'][1])}]"


def summary_md(h: dict) -> str:
    reg = h["registered_h5_frozen_floor_vs_agent"]
    v, s = h["variants"][ARM], h["variants"][ARM_ANYDAY]
    dc = v["date_class"]
    cv = v["contrasts_vs_agent"]
    comp = h["original_wording_pool_no_regression"]
    px = h["d058_proxy_vs_measurement"]
    tx = h["texture_false_positives"]
    n = h["cell"]["n_worlds"]
    lines = [
        "# POST HOC — the strong floor with a format-tolerant date rule (D059)",
        "",
        (f"Generated by `{SCRIPT} build` from `{h['inputs']['post_hoc_rows']['path']}` and "
        f"`{h['inputs']['episodes']['path']}`. Not a registered reading: {h['not_a_registered_reading']}"),
        "",
        (f"Cell: `{h['cell']['pool']}`, {h['cell']['noise']} scans, {n} worlds, agent "
        f"`{h['cell']['agent']}`. Delta = EL(floor) - EL(agent), BRL per world, 95% bootstrap "
        "interval; positive means the agent is cheaper."),
        "",
        "| floor | status | date-format defects found | Delta vs agent | reading | agent / floor / tied worlds |",
        "|---|---|---|---|---|---|",
        (f"| `{FROZEN}` (frozen) | registered (H5) | {dc['frozen_floor']['tp']}/{dc['frozen_floor']['defects']} "
        f"| {_ci(reg)} | {reg['decision']} | {reg['n_b_cheaper']} / {reg['n_a_cheaper']} / {reg['n_tied']} |"),
        (f"| `{ARM}` | post hoc | {dc['date_tolerant_floor']['tp']}/{dc['date_tolerant_floor']['defects']} "
        f"| {_ci(cv['all_classes'])} | {cv['all_classes']['decision']} | {cv['all_classes']['n_b_cheaper']} / "
        f"{cv['all_classes']['n_a_cheaper']} / {cv['all_classes']['n_tied']} |"),
        (f"| `{ARM_ANYDAY}` | post hoc, sensitivity | {s['date_class']['date_tolerant_floor']['tp']}/"
        f"{s['date_class']['date_tolerant_floor']['defects']} | {_ci(s['contrasts_vs_agent']['all_classes'])} "
        f"| {s['contrasts_vs_agent']['all_classes']['decision']} | "
        f"{s['contrasts_vs_agent']['all_classes']['n_b_cheaper']} / "
        f"{s['contrasts_vs_agent']['all_classes']['n_a_cheaper']} / "
        f"{s['contrasts_vs_agent']['all_classes']['n_tied']} |"),
        "",
        f"- Agent on the date-format class: {dc['agent']['tp']}/{dc['agent']['defects']}.",
        (f"- Findings the tolerant rule adds on this slice: {v['n_added_findings']}; false positives of "
        f"the class: {dc['date_tolerant_floor']['fp']}; false positives citing a benign new-format stamp: "
        f"{tx[ARM]['fp_on_benign_canhoto_stamp']}."),
        (f"- Frozen floor minus tolerant floor (what the parser alone is worth): "
        f"{_ci(v['frozen_floor_minus_date_tolerant_floor'])}."),
        (f"- Tolerant floor vs agent on the semantic classes only: {_ci(cv['semantic_classes_only'])} "
        f"({cv['semantic_classes_only']['decision']}); without the date class: "
        f"{_ci(cv['without_date_class'])} ({cv['without_date_class']['decision']})."),
        (f"- Strict citation reading (`strict_cap3`): {_ci(v['strict_cap3_vs_agent'])} "
        f"({v['strict_cap3_vs_agent']['decision']})."),
        (f"- Price grid, decisions over the six registered cells: frozen floor "
        f"{v['grid_decisions']['frozen_floor']}; tolerant floor {v['grid_decisions']['date_tolerant_floor']}."),
        (f"- D058's proxy (registered contrast without the date class) {_ci(px['proxy_without_date_class'])}; "
        f"measured counterfactual {_ci(px['measured_date_tolerant_floor'])}; difference of the points "
        f"{_f(px['point_difference'])}."),
        (f"- Original-wording pool (`{comp['pool']}`, {comp['noise']}, {comp['n_worlds']} worlds): worlds where "
        f"the tolerant floor's findings equal the frozen floor's: {comp[ARM]['worlds_with_identical_findings']} "
        f"(`{ARM}`), {comp[ARM_ANYDAY]['worlds_with_identical_findings']} (`{ARM_ANYDAY}`)."),
        "",
        "Limits:",
        *[f"- {x}" for x in h["limits"]],
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["run", "build"])
    ap.add_argument("--pool-root", default=(V22 / "pool").as_posix(),
                    help="directory holding <slice>/clean/seed<N> worlds")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        return run(Path(a.pool_root))
    h = analyse()
    OUT.write_text(json.dumps(h, indent=1, sort_keys=True, default=str) + "\n")
    h = json.loads(OUT.read_text())
    SUMMARY.write_text(summary_md(h))
    print(SUMMARY.read_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
