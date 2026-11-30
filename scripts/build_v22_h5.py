"""H5 taken apart by defect class, from the committed episode rows and the repo scorer.

    uv run python scripts/build_v22_h5.py            # artifact + tables
    uv run python scripts/build_v22_h5.py inventory  # texture inventory, from the pool worlds

Why this exists (docs/DECISIONS.md D058). PRE-REGISTRATION-V3.md fixes three
reporting rules for the subtle slice that the first complete build did not meet:

  * s.8   per-class recall and loss, in full;
  * s.9.1 `scan_cutoff_delivery` on this slice is a date-format change, not a
          semantic one: its own row, never inside a "semantic" aggregate, which
          covers `scan_personal_expense`, `scan_ineligible_credit_desc` and
          `expense_personal_mixed` only;
  * s.9.3 false positives on benign texture, as a separate count per arm.

This script produces those three. It also produces contrasts that are NOT
registered and are labelled `post_hoc` wherever they appear: the registered
contrast recomputed on class slices (date-format class only, every class but
that one, the three semantic classes, the remaining classes), the split of the
worlds by whether they hold a date-format defect, and the price grid and
strict-citation reading of the contrast without the date-format class. By s.9.4
every per-class contrast on this slice is descriptive.

One scoring path: every count and loss comes from `build_v2_tables._score_row`
(the function behind the registered contrasts), every interval from
`build_v22_tables.paired_stats`. The per-class contributions are asserted to sum
to the registered H5 point estimate, and the registered point, interval and
world count are asserted equal to results/v22/registered_analysis.json.

Benign texture is identified from the worlds, which are not committed. As with
the scan inventory (D057), `inventory` lists the texture items of every subtle
world into results/v22/merged/SUBTLE_TEXTURE_INVENTORY.json; the build uses the
worlds when they are on disk and requires them to equal the committed list, uses
the list otherwise, and stops if neither exists.

No number is typed here.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/build_v22_h5.py"
SCHEMA = "malha-v22-h5-decomposition-1"
V22 = REPO / "results" / "v22"
OUT = V22 / "h5_decomposition.json"
TEXTURE = V22 / "merged" / "SUBTLE_TEXTURE_INVENTORY.json"
SUBTLE_WORLDS = V22 / "pool" / "subtle" / "clean"
PT = REPO / "paper" / "tables"
ZERO = Decimal(0)

# PRE-REGISTRATION-V3.md s.9.1 / docs/V22_GENERATOR.md s.5
SURFACE = "scan_cutoff_delivery"
SEMANTIC = ["scan_personal_expense", "scan_ineligible_credit_desc", "expense_personal_mixed"]
LEXICAL = [SURFACE, *SEMANTIC]
KIND_LABEL = {"surface_form": "date format (surface form)", "semantic": "semantic",
              "other": "not reworded"}
# texture kind -> the lexical class whose defect has the same shape (V22_GENERATOR s.5)
TEXTURE_KINDS = {"decoy_receipt": "scan_personal_expense",
                 "paraphrased_purchase_danfe": "scan_ineligible_credit_desc",
                 "benign_narration_suffix": "expense_personal_mixed",
                 "benign_canhoto_stamp": "scan_cutoff_delivery"}
NAMED_IN_9_3 = ["decoy_receipt", "paraphrased_purchase_danfe", "benign_narration_suffix"]


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


R = _load("build_v22_registered")
T = R.T
B = T.B


def rel(p: Path) -> str:
    """Repo-relative name of a path, for provenance fields and messages."""
    p = Path(p).resolve()
    return p.relative_to(REPO).as_posix() if p.is_relative_to(REPO) else p.as_posix()


def kind_of(cls: str) -> str:
    return "surface_form" if cls == SURFACE else "semantic" if cls in SEMANTIC else "other"


# ---------------------------------------------------------------------------
# benign texture inventory (from the worlds; committed so a clone can rebuild)
# ---------------------------------------------------------------------------
def texture_of_world(wdir: Path) -> dict[str, list[str]]:
    """Benign texture items of one subtle world, by bank lookup on its artifacts.

    An item carries a benign surface form from src/malha/forge/lexicon.py and is
    not the anchor of an injected defect of the class with the same shape."""
    from malha.forge import lexicon as lx

    defects = json.loads((wdir / "defects.json").read_text())
    hit_scans = {(d["defect_class"], d["params"].get("scan_id")) for d in defects}
    hit_lctos = {d["params"].get("num_lcto") for d in defects
                 if d["defect_class"] == "expense_personal_mixed"}
    receipts = [p for bank in lx.BENIGN_RECEIPTS.values() for sc in bank
                for p in [*sc["lines"], sc["guest"]]]
    paraphrases = [p for v in lx.BENIGN_PRODUCT_PARAPHRASE.values() for p in v]
    out: dict[str, list[str]] = {k: [] for k in TEXTURE_KINDS}
    for f in sorted((wdir / "truth" / "ocr_perfect").glob("*.json")):
        doc = json.loads(f.read_text())
        sid, text, typ = doc["doc_id"], doc["full_text"], doc["doc_type"]
        if typ == "receipt" and lx._contains_any(text, receipts) \
                and ("scan_personal_expense", sid) not in hit_scans:
            out["decoy_receipt"].append(sid)
        elif typ == "danfe" and lx._contains_any(text, paraphrases) \
                and ("scan_ineligible_credit_desc", sid) not in hit_scans:
            out["paraphrased_purchase_danfe"].append(sid)
        elif typ == "canhoto" and lx.SUBTLE_STAMP.search(text) \
                and ("scan_cutoff_delivery", sid) not in hit_scans:
            out["benign_canhoto_stamp"].append(sid)
    for ln in (wdir / "postings.jsonl").read_text().splitlines():
        if ln.strip():
            lc = json.loads(ln)
            if lc["num_lcto"] not in hit_lctos and any(
                    line.get("hist", "").endswith(s) for line in lc["lines"]
                    for s in lx.BENIGN_HIST_SUFFIX):
                out["benign_narration_suffix"].append(lc["num_lcto"])
    return {k: sorted(v) for k, v in out.items()}


def texture_on_disk(root: Path = SUBTLE_WORLDS) -> dict[str, dict] | None:
    seeds = sorted(int(p.name[4:]) for p in root.glob("seed*"))
    if not seeds:
        return None
    return {str(s): texture_of_world(root / f"seed{s}") for s in seeds}


def load_texture(path: Path = TEXTURE, root: Path = SUBTLE_WORLDS) -> tuple[dict, str]:
    """Worlds on disk are authoritative and must equal the committed list."""
    listed = json.loads(path.read_text())["seeds"] if path.exists() else None
    disk = texture_on_disk(root)
    if disk is not None:
        if listed is not None and listed != disk:
            raise SystemExit(f"{rel(path)} differs from the subtle worlds on disk; regenerate the "
                             f"pool or rerun `{SCRIPT} inventory`")
        return disk, "pool_worlds"
    if listed is None:
        raise SystemExit(f"no worlds under {rel(root)} and no {rel(path)}: regenerate the subtle pool "
                         "(docs/V22_GENERATOR.md s.6); the s.9.3 count cannot be made")
    return listed, "committed_inventory"


def write_inventory(path: Path = TEXTURE, root: Path = SUBTLE_WORLDS) -> int:
    disk = texture_on_disk(root)
    if disk is None:
        raise SystemExit(f"no worlds under {root}")
    path.write_text(json.dumps({
        "schema": "malha-v22-subtle-texture-inventory-1", "generated_by": f"{SCRIPT} inventory",
        "what": ("benign texture items per subtle world (scan ids; num_lcto for narrations), "
                 "listed from truth/ocr_perfect and postings.jsonl of the clean worlds by "
                 "lookup in src/malha/forge/lexicon.py, minus the anchors of injected defects "
                 "of the class with the same shape; texture does not depend on scan noise"),
        "kinds": TEXTURE_KINDS, "seeds": disk}, indent=1, sort_keys=True) + "\n")
    print(f"wrote {rel(path)}: {len(disk)} worlds, "
          + ", ".join(f"{k} {sum(len(w[k]) for w in disk.values())}" for k in TEXTURE_KINDS))
    return 0


# ---------------------------------------------------------------------------
# scoring helpers — all through build_v2_tables._score_row
# ---------------------------------------------------------------------------
def false_positives(row: dict, mode: str = "permissive") -> list[dict]:
    """The findings of one episode that the scorer counts as false positives.

    A finding is a false positive when it matches no defect in class and anchor,
    independently of the other findings, so scoring it alone is the scorer's own
    verdict on it. The total is asserted against the whole-episode count."""
    kw = T.SCORER_MODES[mode]
    out = [f for f in row["findings"]
           if B._score_row({**row, "findings": [f]}, T.PRIMARY_PROFILE, ZERO, **kw)[1]["fp"]]
    assert len(out) == B._score_row(row, T.PRIMARY_PROFILE, ZERO, **kw)[1]["fp"], row["seed"]
    return out


def cited_texture(finding: dict, tex: dict[str, list[str]]) -> set[str]:
    """Texture kinds one finding cites: a scan file, or a ledger entry by number."""
    kinds = set()
    for c in finding.get("citations", []):
        f, key = str(c.get("file") or ""), str(c.get("key") or "")
        if f.startswith("docs/scans/"):
            sid = Path(f).stem
            kinds |= {k for k in TEXTURE_KINDS if k != "benign_narration_suffix"
                      and sid in tex[k]}
        elif re.search(r"ecd|posting", f) and key in tex["benign_narration_suffix"]:
            kinds.add("benign_narration_suffix")
    return kinds


def texture_fp(rows: list[dict], tex: dict) -> dict:
    """s.9.3 count for one arm in one cell.

    `matched_class`: a false positive of a reworded class citing a texture item
    of the same shape (a decoy taken for the defect it imitates). `any_class`:
    any false positive citing a texture item."""
    n = {"worlds": len(rows), "fp_total": 0,
         "fp_on_texture_matched_class": 0, "fp_on_texture_any_class": 0,
         "matched_class_by_kind": {k: 0 for k in TEXTURE_KINDS},
         "any_class_by_kind": {k: 0 for k in TEXTURE_KINDS}, "fp_by_claimed_class": {}}
    by_cls: Counter = Counter()
    for r in rows:
        t = tex[str(r["seed"])]
        for f in false_positives(r):
            n["fp_total"] += 1
            by_cls[f["defect_class"]] += 1
            kinds = cited_texture(f, t)
            if kinds:
                n["fp_on_texture_any_class"] += 1
                for k in kinds:
                    n["any_class_by_kind"][k] += 1
            same = [k for k in kinds if TEXTURE_KINDS[k] == f["defect_class"]]
            if same:
                n["fp_on_texture_matched_class"] += 1
                for k in same:
                    n["matched_class_by_kind"][k] += 1
    n["fp_by_claimed_class"] = dict(sorted(by_cls.items()))
    n["named_in_9_3_matched_class"] = sum(n["matched_class_by_kind"][k] for k in NAMED_IN_9_3)
    return n


def class_tally(rows: list[dict], cls: str) -> dict:
    """Counts and loss of one arm restricted to one class, summed over worlds."""
    tp = fn = fp = 0
    miss = exposure = ZERO
    worlds = 0
    for r in rows:
        m, s = B._score_row(r, T.PRIMARY_PROFILE, ZERO, class_filter={cls})
        e, _ = B._score_row({**r, "findings": []}, T.PRIMARY_PROFILE, ZERO, class_filter={cls})
        tp, fn, fp = tp + s["tp"], fn + s["fn"], fp + s["fp"]
        miss, exposure = miss + m, exposure + e
        worlds += bool(s["tp"] + s["fn"])
    return {"defects": tp + fn, "worlds_with_class": worlds, "tp": tp, "fn": fn, "fp": fp,
            "miss_loss_total": miss, "exposure_total": exposure}


def sliced_contrast(rows: list[dict], a: str, b: str, noise: str, classes: set[str] | None,
                    seeds: set[int] | None = None, mode: str = "permissive",
                    profile: str = T.PRIMARY_PROFILE, rework: Decimal = T.PRIMARY_REWORK) -> dict:
    """Delta = EL(a) - EL(b) with defects and findings restricted to `classes`
    (None = all) and worlds to `seeds`: same world means and paired statistics as
    the registered contrasts."""
    sel = [r for r in rows if r["noise"] == noise and r["arm"] in (a, b)
           and (seeds is None or r["seed"] in seeds)]
    wm = B.world_means(sel, profile, rework, class_filter=classes, **T.SCORER_MODES[mode])
    am, bm = wm[f"{a}|{noise}"], wm[f"{b}|{noise}"]
    strata = {s: v for (nz, s), v in T.world_strata(sel).items() if nz == noise}
    st = T.paired_stats(am, bm, strata)
    assert st is not None, (a, b, classes)
    n = st["n_worlds"]
    return {"point": st["point"], "ci95": st["ci95"], "ci95_bca": st["ci95_bca"],
            "n_worlds": n, "n_b_cheaper": st["n_positive"], "n_a_cheaper": st["n_negative"],
            "n_tied": n - st["n_nonzero"], "sign_test_p": st["sign_test_p"],
            "perm_p": st["perm_p"], "excludes_zero": st["excludes_zero"],
            "mean_a": float(sum(am.values()) / len(am)), "mean_b": float(sum(bm.values()) / len(bm)),
            "decision": R.decide("H5", st)}


# ---------------------------------------------------------------------------
def analyse(episodes: Path, registered: Path, texture: Path = TEXTURE,
            worlds_root: Path = SUBTLE_WORLDS) -> dict:
    by_pool = R.load_pool_rows(episodes)
    reg = json.loads(registered.read_text())
    h5 = reg["hypotheses"]["H5"]
    p = h5["primary"]
    a, b, pool, noise = p["a"], p["b"], p["pool"], p["noise"]
    rows = by_pool[pool]
    cell = {arm: sorted((r for r in rows if r["arm"] == arm and r["noise"] == noise),
                        key=lambda r: r["seed"]) for arm in (a, b)}
    n_w = len(cell[a])
    assert n_w == len(cell[b]) == p["n_worlds"], "k=1, complete cell expected"
    assert [r["seed"] for r in cell[a]] == [r["seed"] for r in cell[b]]
    rework = T.PRIMARY_REWORK

    # ---- per class (registration s.8, s.9.1)
    classes = sorted({d["defect_class"] for r in cell[a] for d in r["defects"]}
                     | {f["defect_class"] for arm in (a, b) for r in cell[arm]
                        for f in false_positives(r)})
    per_class = {}
    for cls in classes:
        ta, tb = class_tally(cell[a], cls), class_tally(cell[b], cls)
        assert ta["defects"] == tb["defects"] and ta["exposure_total"] == tb["exposure_total"]
        recovered = (ta["miss_loss_total"] - tb["miss_loss_total"]) / n_w
        fp_cost = rework * (ta["fp"] - tb["fp"]) / n_w
        per_class[cls] = {
            "kind": kind_of(cls), "defects": ta["defects"],
            "worlds_with_class": ta["worlds_with_class"],
            "exposure_per_world": float(ta["exposure_total"] / n_w),
            "tp_a": ta["tp"], "fp_a": ta["fp"], "tp_b": tb["tp"], "fp_b": tb["fp"],
            "recall_a": ta["tp"] / ta["defects"] if ta["defects"] else None,
            "recall_b": tb["tp"] / tb["defects"] if tb["defects"] else None,
            "miss_loss_per_world_a": float(ta["miss_loss_total"] / n_w),
            "miss_loss_per_world_b": float(tb["miss_loss_total"] / n_w),
            "exposure_recovered_by_b_over_a_per_world": float(recovered),
            "fp_cost_a_minus_b_per_world": float(fp_cost),
            "contribution_to_delta_per_world": float(recovered + fp_cost)}
    total = sum(v["contribution_to_delta_per_world"] for v in per_class.values())
    assert abs(total - p["point"]) < 1e-6, (total, p["point"])   # classes add up to H5

    def group(names: list[str]) -> dict:
        sel = [per_class[c] for c in names if c in per_class]
        keys = ("defects", "tp_a", "fp_a", "tp_b", "fp_b", "exposure_per_world",
                "exposure_recovered_by_b_over_a_per_world", "fp_cost_a_minus_b_per_world",
                "contribution_to_delta_per_world")
        g = {k: sum(v[k] for v in sel) for k in keys}
        g["classes"] = [c for c in names if c in per_class]
        g["share_of_delta"] = g["contribution_to_delta_per_world"] / p["point"]
        return g

    others = [c for c in classes if c not in LEXICAL]
    groups = {"surface_form": group([SURFACE]), "semantic": group(SEMANTIC),
              "other": group(others), "all": group(classes)}

    # ---- contrasts on class slices and world splits (post hoc)
    allc = {d["defect_class"] for r in cell[a] for d in r["defects"]} | set(classes)
    with_surface = {r["seed"] for r in cell[a]
                    if any(d["defect_class"] == SURFACE for d in r["defects"])}
    without_surface = {r["seed"] for r in cell[a]} - with_surface
    not_surface = allc - {SURFACE}
    def con(cls=None, seeds=None, **kw):
        return sliced_contrast(rows, a, b, noise, cls, seeds, **kw)

    registered_again = con()
    assert abs(registered_again["point"] - p["point"]) < 1e-6
    assert registered_again["ci95"] == p["ci95"] and registered_again["n_worlds"] == p["n_worlds"]
    contrasts = {
        "registered_all_classes": {**registered_again, "status": "registered (H5)",
                                   "classes": "all"},
        "surface_form_class_only": {**con({SURFACE}), "status": "post_hoc",
                                    "classes": [SURFACE]},
        "without_surface_form_class": {**con(not_surface), "status": "post_hoc",
                                       "classes": f"all but {SURFACE}"},
        "semantic_classes_only": {**con(set(SEMANTIC)), "status": "post_hoc",
                                  "classes": SEMANTIC},
        "other_classes_only": {**con(set(others)), "status": "post_hoc", "classes": others},
        "worlds_with_surface_form_defect": {**con(None, with_surface), "status": "post_hoc",
                                            "classes": "all", "seeds": sorted(with_surface)},
        "worlds_without_surface_form_defect": {**con(None, without_surface),
                                               "status": "post_hoc", "classes": "all",
                                               "seeds": sorted(without_surface)},
    }
    grid = {f"{prof}_r{rw}": {
        "with": {k: h5["grid"][f"{prof}_r{rw}"][k] for k in ("point", "ci95", "decision")},
        "without": {k: v for k, v in con(not_surface, profile=prof, rework=rw).items()
                    if k in ("point", "ci95", "decision", "n_b_cheaper", "n_a_cheaper", "n_tied")}}
        for prof in T.PROFILES for rw in T.REWORKS}
    s3 = con(not_surface, mode=reg["robustness_scorer_mode"])
    sensitivity = {
        "post_hoc": True,
        "what": (f"the registered H5 contrast with and without `{SURFACE}`: its defects and "
                 "any finding of that class are removed from both arms, every other defect "
                 "and finding is scored as registered"),
        "primary": {"with": {k: registered_again[k] for k in ("point", "ci95", "decision")},
                    "without": {k: contrasts["without_surface_form_class"][k]
                                for k in ("point", "ci95", "decision")}},
        "strict_cap3": {"with": {k: h5["by_scorer_mode"]["strict_cap3"][k]
                                 for k in ("point", "ci95")},
                        "without": {k: s3[k] for k in ("point", "ci95", "decision")}},
        "price_grid": grid,
        "decision_changes": contrasts["without_surface_form_class"]["decision"]
        != registered_again["decision"],
        "without_decisions": dict(Counter(g["without"]["decision"] for g in grid.values()))}

    # ---- the same classes on the companion cell (original wording)
    comp = h5["companion"]["contrast"]
    crow = by_pool[comp["pool"]]
    companion = {"pool": comp["pool"], "noise": comp["noise"], "per_class": {}}
    for cls in LEXICAL:
        ta = class_tally([r for r in crow if r["arm"] == a and r["noise"] == comp["noise"]], cls)
        tb = class_tally([r for r in crow if r["arm"] == b and r["noise"] == comp["noise"]], cls)
        companion["per_class"][cls] = {"kind": kind_of(cls), "defects": ta["defects"],
                                       "tp_a": ta["tp"], "tp_b": tb["tp"]}

    # ---- false positives on benign texture (registration s.9.3), every arm of the slice
    tex, tex_source = load_texture(texture, worlds_root)
    cells: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        cells[(r["arm"], r["noise"])].append(r)
    tex_fp = {f"{arm}|{nz}": texture_fp(rs, tex) for (arm, nz), rs in sorted(cells.items())}
    n_items = {k: sum(len(w[k]) for w in tex.values()) for k in TEXTURE_KINDS}

    sem, sur = groups["semantic"], groups["surface_form"]
    return {
        "schema": SCHEMA, "generated_by": SCRIPT,
        "inputs": {"episodes": {"path": rel(episodes), "sha256": T.sha256_file(episodes)},
                   "registered_analysis": {"path": rel(registered),
                                           "sha256": T.sha256_file(registered)},
                   "texture_inventory": {"path": rel(texture)}},
        "_texture_source": tex_source,   # dropped before writing: differs between VM and clone
        "cell": {"hypothesis": "H5", "a": a, "b": b, "pool": pool, "noise": noise,
                 "n_worlds": n_w, "profile": T.PRIMARY_PROFILE, "fp_rework_brl": str(rework),
                 "scorer_mode": "permissive",
                 "bootstrap": {"seed": B.BOOTSTRAP_SEED, "n_resamples": B.N_RESAMPLES}},
        "convention": "Delta = EL(a) - EL(b), BRL per world; positive means b (the agent) is cheaper",
        "status": {
            "registered_reading": ("H5 itself: registered_all_classes below is copied from "
                                   "registered_analysis.json and is not changed by this file"),
            "registered_reporting_rules": {
                "per_class": "PRE-REGISTRATION-V3.md s.8 (secondary, reported in full)",
                "surface_form_row_and_semantic_aggregate": "s.9.1",
                "texture_false_positives": "s.9.3",
                "per_class_contrasts_are_descriptive": "s.9.4"},
            "post_hoc": ["contrasts on class slices", "split of the worlds by date-format defect",
                         "sensitivity_without_surface_form_class",
                         "the definition of a false positive on texture by cited item",
                         "companion_cell_per_class"],
            "decision_entry": "docs/DECISIONS.md D058"},
        "class_kinds": {"surface_form": [SURFACE], "semantic": SEMANTIC, "other": others},
        "per_class": per_class, "groups": groups,
        "semantic_recall": {"a": [sem["tp_a"], sem["defects"]], "b": [sem["tp_b"], sem["defects"]]},
        "surface_form_recall": {"a": [sur["tp_a"], sur["defects"]],
                                "b": [sur["tp_b"], sur["defects"]]},
        "contrasts": contrasts,
        "sensitivity_without_surface_form_class": sensitivity,
        "companion_cell_per_class": companion,
        "texture": {"kinds": TEXTURE_KINDS, "named_in_9_3": NAMED_IN_9_3,
                    "items_in_slice": n_items,
                    "definition": {
                        "matched_class": ("a false positive whose claimed class is the reworded "
                                          "class a texture item imitates and which cites that item"),
                        "any_class": "any false positive that cites a texture item",
                        "cited": ("a citation of docs/scans/<scan id>.png, or of an ECD or "
                                  "postings record whose key is the entry number")},
                    "by_arm_noise": tex_fp},
    }


# ---------------------------------------------------------------------------
# tables
# ---------------------------------------------------------------------------
def tab(cols, head, body, note=""):
    return T.tabular(cols, head, body, rel(OUT), note).replace(T.SCRIPT, SCRIPT, 1)


def m(x: float, sign: bool = False) -> str:
    return "$" + (f"{x:+,.0f}" if sign else f"{x:,.0f}").replace(",", "{,}") + "$"


def ci(c: dict) -> str:
    return f"{m(c['point'], True)} [{m(c['ci95'][0], True)}, {m(c['ci95'][1], True)}]"


def classes_table(h: dict) -> str:
    pc, g = h["per_class"], h["groups"]

    def row(label, v, kind=""):
        return [label, kind, str(v["defects"]), m(v["exposure_per_world"]),
                f"{v['tp_a']}/{v['defects']}", str(v["fp_a"]),
                f"{v['tp_b']}/{v['defects']}", str(v["fp_b"]),
                m(v["exposure_recovered_by_b_over_a_per_world"], True),
                m(v["fp_cost_a_minus_b_per_world"], True),
                m(v["contribution_to_delta_per_world"], True)]

    body = [row(T.tt(SURFACE), pc[SURFACE], KIND_LABEL["surface_form"])]
    body += [row(T.tt(c), pc[c], KIND_LABEL["semantic"]) for c in SEMANTIC]
    body.append(row("\\emph{semantic classes, total}", g["semantic"], "s.9.1 aggregate"))
    others = [c for c in pc if c not in LEXICAL]
    moved = [c for c in others if pc[c]["tp_a"] != pc[c]["tp_b"] or pc[c]["fp_a"] != pc[c]["fp_b"]]
    body += [row(T.tt(c), pc[c], KIND_LABEL["other"]) for c in moved]
    same = [c for c in others if c not in moved]
    if same:
        v = {k: sum(pc[c][k] for c in same) for k in g["all"] if k not in ("classes", "share_of_delta")}
        body.append(row(f"\\emph{{{len(same)} other classes, same counts in both arms}}", v,
                        KIND_LABEL["other"]))
    body.append(row("\\textbf{all classes (registered H5)}", g["all"]))
    head = ["class", "kind", "defects", "exposure", "floor TP", "floor FP", "agent TP",
            "agent FP", "recovered by agent", "FP cost", "$\\Delta$ share"]
    return tab("llrrrrrrrrr", head, body,
               "per-class rows: PRE-REGISTRATION-V3 s.8, s.9.1; BRL per world over all worlds "
               "of the slice; descriptive, s.9.4")


def contrasts_table(h: dict) -> str:
    c, s = h["contrasts"], h["sensitivity_without_surface_form_class"]
    lab = [("registered_all_classes", "all classes (registered H5)", "registered"),
           ("surface_form_class_only", f"{T.tt(SURFACE)} only", "post hoc"),
           ("without_surface_form_class", f"all classes but {T.tt(SURFACE)}", "post hoc"),
           ("semantic_classes_only", "the three semantic classes only", "post hoc"),
           ("other_classes_only", "classes that were not reworded", "post hoc"),
           ("worlds_with_surface_form_defect", f"worlds with a {T.tt(SURFACE)} defect, all classes",
            "post hoc"),
           ("worlds_without_surface_form_defect", "worlds without one, all classes", "post hoc")]
    body = [[name, ci(c[k]), str(c[k]["n_worlds"]),
             f"{c[k]['n_b_cheaper']} / {c[k]['n_a_cheaper']} / {c[k]['n_tied']}", st]
            for k, name, st in lab]
    for key, g in s["price_grid"].items():
        prof, rw = key.split("_r")
        if key == f"{T.PRIMARY_PROFILE}_r{T.PRIMARY_REWORK}":
            continue
        w = g["without"]
        price = f"{int(rw):,}".replace(",", "{,}")
        body.append([f"all but {T.tt(SURFACE)}; {T.tt(prof)}, FP R\\${price}",
                     ci(w), str(c["without_surface_form_class"]["n_worlds"]),
                     f"{w['n_b_cheaper']} / {w['n_a_cheaper']} / {w['n_tied']}", "post hoc"])
    return tab("lrrrl", ["slice of the H5 contrast", "$\\Delta$EL [95\\% CI], BRL", "worlds",
                         "agent / floor cheaper / tied", "status"], body,
               "Delta = EL(floor) - EL(agent); every row but the first is post hoc")


def texture_table(h: dict) -> str:
    t = h["texture"]
    body = []
    for key, v in t["by_arm_noise"].items():
        arm, nz = key.split("|")
        k = v["matched_class_by_kind"]
        body.append([T.tt(arm), T.esc(nz), str(v["worlds"]), str(v["fp_total"]),
                     str(k["decoy_receipt"]), str(k["paraphrased_purchase_danfe"]),
                     str(k["benign_narration_suffix"]), str(k["benign_canhoto_stamp"]),
                     str(v["fp_on_texture_matched_class"]), str(v["fp_on_texture_any_class"])])
    head = ["arm", "noise", "worlds", "FP, all", "decoy receipt", "paraphrased DANFE",
            "benign narration", "benign stamp", "on texture, same class", "citing texture, any class"]
    return tab("llrrrrrrrr", head, body,
               "false positives on benign texture, PRE-REGISTRATION-V3 s.9.3; counts over the cell")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="build", choices=["build", "inventory"])
    ap.add_argument("--episodes", default=(V22 / "episodes_v22.jsonl").as_posix())
    ap.add_argument("--registered", default=(V22 / "registered_analysis.json").as_posix())
    ap.add_argument("--out", default=OUT.as_posix())
    a = ap.parse_args(argv)
    if a.cmd == "inventory":
        return write_inventory()
    h = analyse(Path(a.episodes), Path(a.registered))
    source = h.pop("_texture_source")
    Path(a.out).write_text(json.dumps(h, indent=1, sort_keys=True, default=str) + "\n")
    h = json.loads(Path(a.out).read_text())
    for name, text in (("v22_h5_classes.tex", classes_table(h)),
                       ("v22_h5_contrasts.tex", contrasts_table(h)),
                       ("v22_h5_texture_fp.tex", texture_table(h))):
        (PT / name).write_text(text)
        (V22 / "tables" / name).write_text(text)
    c = h["contrasts"]
    for k in ("registered_all_classes", "without_surface_form_class",
              "worlds_with_surface_form_defect", "worlds_without_surface_form_defect"):
        print(f"{k}: {c[k]['point']:+.0f} [{c[k]['ci95'][0]:+.0f}, {c[k]['ci95'][1]:+.0f}] "
              f"n={c[k]['n_worlds']} {c[k]['decision']}")
    print("semantic recall (floor, agent):", h["semantic_recall"]["a"], h["semantic_recall"]["b"],
          "| texture source:", source)
    return 0


if __name__ == "__main__":
    sys.exit(main())
