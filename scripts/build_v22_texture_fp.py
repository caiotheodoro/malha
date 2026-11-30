"""Sensitivity of the benign-texture false-positive count (PRE-REGISTRATION-V3 s.9.3).

    uv run python scripts/build_v22_texture_fp.py

docs/DECISIONS.md D059-texture-fp. Section 9.3 registers the count; the rule
that ties a false positive to a texture item was written after the rows existed
(D058). This script asks how much of the reported count is that rule. It reads
only committed files: the episode rows, the texture inventory, the scan
inventory and results/v22/h5_decomposition.json. It runs no model, generates no
world and changes none of those files. Everything it writes is post hoc.

What it varies, one at a time, around the D058 reading:

  * the citation rule (which citation of a finding counts as "citing" an item);
  * the claimed-class scope (same class, sibling class, any reworded class, any);
  * the scorer mode that decides what a false positive is;
  * whether a false positive that also cites the anchor of an injected defect
    is kept.

And what it adds as reference points:

  * the rate at which a scan cited by a finding is a texture scan, against the
    share of texture among the scans of the world (most scans of a subtle world
    are texture, so "cites a texture item" is expected by chance);
  * a placebo: each world's findings scored against another world's inventory;
  * per-kind false-alarm rate per texture item beside recall on the defects of
    the class the kind imitates;
  * the count by world, leave-one-world-out, and a world bootstrap.

The D058 reading is recomputed through `build_v22_h5.texture_fp` and asserted
equal to the committed h5_decomposition.json for every arm and noise level.

No number is typed here.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import random
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/build_v22_texture_fp.py"
SCHEMA = "malha-v22-texture-fp-sensitivity-1"
V22 = REPO / "results" / "v22"
OUT = V22 / "texture_fp_sensitivity.json"
MD = V22 / "TEXTURE_FP_SENSITIVITY.md"
TABLE = V22 / "tables" / "v22_texture_fp_sensitivity.tex"
SCANS = V22 / "merged" / "SCAN_INVENTORY.json"
H5 = V22 / "h5_decomposition.json"
POOL = "v22_subtle"
MC_DRAWS = 10_000


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


H = _load("build_v22_h5")
R, T, B = H.R, H.T, H.B
KINDS = H.TEXTURE_KINDS
SCAN_KINDS = [k for k in KINDS if k != "benign_narration_suffix"]
NARR = "benign_narration_suffix"

# Post hoc: the class that states the same error on the other side of the books.
# A paraphrased purchase taken for an ineligible credit can be filed under the
# scan class or under the EFD class; D058's "same class" counts only the first.
SIBLING = {"paraphrased_purchase_danfe": ["pis_cofins_ineligible_credit"],
           "decoy_receipt": ["expense_personal_mixed"],
           "benign_narration_suffix": ["scan_personal_expense"],
           "benign_canhoto_stamp": ["cutoff_violation"]}

RULES = {
    "d058": "D058: a docs/scans/<id>.png citation, or an ECD/postings citation keyed by entry number",
    "scan_file_only": "only docs/scans/<id>.png citations (no ledger narrations)",
    "first_citation": "D058 rule on the first citation of the finding only",
    "first_three_citations": "D058 rule on the first three citations only",
    "linked_document": ("D058 rule, plus any citation whose key or file names the document of a "
                        "texture scan (the EFD or XML record of a paraphrased DANFE or stamped canhoto)"),
}
SCOPES = {
    "same_class": "claimed class is the reworded class the item imitates (D058 'same class')",
    "same_or_sibling_class": "same class, or the class stating the same error on the other book",
    "any_reworded_class": "claimed class is any of the four reworded classes",
    "any_class": "any claimed class (D058 'any class')",
}
PRIMARY = ("d058", "same_class", "permissive")


# ---------------------------------------------------------------------------
# which texture items a finding cites, under each rule
# ---------------------------------------------------------------------------
def _d058_items(cits: list[dict], tex: dict[str, list[str]]) -> set[tuple[str, str]]:
    """(kind, item id) pairs; the same test as build_v22_h5.cited_texture, keeping the id."""
    out = set()
    for c in cits:
        f, key = str(c.get("file") or ""), str(c.get("key") or "")
        if f.startswith("docs/scans/"):
            sid = Path(f).stem
            out |= {(k, sid) for k in SCAN_KINDS if sid in tex[k]}
        elif re.search(r"ecd|posting", f) and key in tex[NARR]:
            out.add((NARR, key))
    return out


def _linked_items(cits: list[dict], tex: dict[str, list[str]]) -> set[tuple[str, str]]:
    """Texture scans named without citing the scan file: by id in the key or in a
    non-scan file name, or by NF-e number in an EFD / XML record."""
    out = set()
    for c in cits:
        f, key = str(c.get("file") or ""), str(c.get("key") or "")
        if f.startswith("docs/scans/"):
            continue
        names = {key, Path(f).stem}
        if key.isdigit() and not re.search(r"ecd|posting", f):
            names |= {f"NFE-{key}", f"NFE-{key}-CANH"}
        out |= {(k, n) for k in SCAN_KINDS for n in names if n in tex[k]}
    return out


def cited_items(finding: dict, tex: dict[str, list[str]], rule: str = "d058") -> set[tuple[str, str]]:
    cits = finding.get("citations", [])
    if rule == "d058":
        return _d058_items(cits, tex)
    if rule == "scan_file_only":
        return {i for i in _d058_items(cits, tex) if i[0] != NARR}
    if rule == "first_citation":
        return _d058_items(cits[:1], tex)
    if rule == "first_three_citations":
        return _d058_items(cits[:3], tex)
    if rule == "linked_document":
        return _d058_items(cits, tex) | _linked_items(cits, tex)
    raise KeyError(rule)


def in_scope(kind: str, claimed: str, scope: str) -> bool:
    if scope == "same_class":
        return KINDS[kind] == claimed
    if scope == "same_or_sibling_class":
        return KINDS[kind] == claimed or claimed in SIBLING[kind]
    if scope == "any_reworded_class":
        return claimed in H.LEXICAL
    if scope == "any_class":
        return True
    raise KeyError(scope)


def cites_defect_anchor(finding: dict, row: dict) -> bool:
    """The finding cites a file and key that anchor an injected defect of any class."""
    anchors = {(str(a.get("file")), str(a.get("key"))) for d in row["defects"] for a in d["anchors"]}
    return any((str(c.get("file")), str(c.get("key"))) in anchors
               for c in finding.get("citations", []))


def texture_hits(rows: list[dict], tex: dict, rule: str, scope: str, mode: str = "permissive",
                 drop_defect_anchor: bool = False, fps: dict | None = None) -> dict:
    """False positives on texture for one arm in one cell under one reading.

    `findings`: false positives citing at least one in-scope texture item.
    `items`: distinct (world, item) pairs so cited. A finding citing two items
    is one finding and two items."""
    by_kind_f = {k: 0 for k in KINDS}
    by_kind_i = {k: set() for k in KINDS}
    per_world, n_fp, n_hit = {}, 0, 0
    for r in rows:
        t = tex[str(r["seed"])]
        w = 0
        for f in (fps[r["seed"]] if fps is not None else H.false_positives(r, mode)):
            if drop_defect_anchor and cites_defect_anchor(f, r):
                continue
            n_fp += 1
            hit = {(k, i) for k, i in cited_items(f, t, rule) if in_scope(k, f["defect_class"], scope)}
            if hit:
                w += 1
                for k in {k for k, _ in hit}:
                    by_kind_f[k] += 1
                for k, i in hit:
                    by_kind_i[k].add((r["seed"], i))
        per_world[str(r["seed"])] = w
        n_hit += w
    return {"false_positives_considered": n_fp, "findings": n_hit,
            "findings_by_kind": by_kind_f,
            "items": sum(len(v) for v in by_kind_i.values()),
            "items_by_kind": {k: len(v) for k, v in by_kind_i.items()},
            "worlds_with_one": sum(v > 0 for v in per_world.values()), "per_world": per_world}


# ---------------------------------------------------------------------------
# small statistics
# ---------------------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.959963984540054) -> list[float] | None:
    if not n:
        return None
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, c - h), min(1.0, c + h)]


def rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": k / n if n else None, "wilson95": wilson(k, n)}


def world_bootstrap(per_world: dict[str, int]) -> dict:
    """Percentile interval of the total over worlds, resampling worlds."""
    vals = [per_world[s] for s in sorted(per_world)]
    rng = random.Random(B.BOOTSTRAP_SEED)
    tot = sorted(sum(rng.choice(vals) for _ in vals) for _ in range(MC_DRAWS))
    return {"total": sum(vals), "ci95_percentile": [tot[int(0.025 * MC_DRAWS)],
                                                    tot[int(0.975 * MC_DRAWS) - 1]],
            "n_resamples": MC_DRAWS, "seed": B.BOOTSTRAP_SEED,
            "leave_one_world_out_range": [sum(vals) - max(vals), sum(vals) - min(vals)],
            "max_in_one_world": max(vals)}


# ---------------------------------------------------------------------------
# reference points
# ---------------------------------------------------------------------------
def scan_base_rate(rows: list[dict], tex: dict, scans: dict, which: str) -> dict:
    """Of the scans cited by findings, how many are texture, against chance.

    Chance: each cited scan replaced by a scan drawn uniformly from the scans of
    its world. `which`: 'fp' false positives, 'not_fp' the other findings."""
    cited = []                                   # (seed, is_texture) per distinct (finding, scan)
    for r in rows:
        s = str(r["seed"])
        tset = {i for k in SCAN_KINDS for i in tex[s][k]}
        fp_ids = {id(f) for f in H.false_positives(r)}
        for f in r["findings"]:
            if (id(f) in fp_ids) != (which == "fp"):
                continue
            for sid in sorted({Path(str(c.get("file"))).stem for c in f.get("citations", [])
                               if str(c.get("file") or "").startswith("docs/scans/")}):
                if sid in scans[s]:
                    cited.append((s, sid in tset))
    share = {s: len({i for k in SCAN_KINDS for i in tex[s][k]}) / len(scans[s]) for s in scans}
    obs = sum(t for _, t in cited)
    exp = sum(share[s] for s, _ in cited)
    rng = random.Random(B.BOOTSTRAP_SEED)
    draws = [sum(rng.random() < share[s] for s, _ in cited) for _ in range(MC_DRAWS)]
    le, ge = sum(d <= obs for d in draws), sum(d >= obs for d in draws)
    return {"cited_scans": len(cited), "of_which_texture": obs, "expected_by_chance": exp,
            "rate": obs / len(cited) if cited else None,
            "chance_rate": exp / len(cited) if cited else None,
            "p_two_sided_monte_carlo": min(1.0, 2 * (min(le, ge) + 1) / (MC_DRAWS + 1)) if cited else None,
            "n_draws": MC_DRAWS, "seed": B.BOOTSTRAP_SEED}


def placebo(rows: list[dict], tex: dict, rule: str, scope: str, fps: dict) -> dict:
    """Each world's false positives scored against the inventory of the world k places on."""
    seeds = sorted(tex, key=int)
    counts = []
    for k in range(1, len(seeds)):
        shifted = {s: tex[seeds[(i + k) % len(seeds)]] for i, s in enumerate(seeds)}
        counts.append(texture_hits(rows, shifted, rule, scope, fps=fps)["findings"])
    true = texture_hits(rows, tex, rule, scope, fps=fps)["findings"]
    return {"true_inventory": true, "shifts": len(counts), "placebo_mean": statistics.fmean(counts),
            "placebo_median": statistics.median(counts), "placebo_min": min(counts),
            "placebo_max": max(counts), "shifts_at_or_above_true": sum(c >= true for c in counts)}


def citation_audit(rows: list[dict], tex: dict, scans: dict) -> dict:
    """What the agent's false positives cite; a finding lands in the first row that fits."""
    n: Counter = Counter()
    for r in rows:
        s = str(r["seed"])
        for f in H.false_positives(r):
            cits = f.get("citations", [])
            scan_ids = {Path(str(c.get("file"))).stem for c in cits
                        if str(c.get("file") or "").startswith("docs/scans/")}
            if cited_items(f, tex[s], "d058"):
                n["cites_texture_item_d058"] += 1
            elif cited_items(f, tex[s], "linked_document"):
                n["names_texture_document_without_its_scan"] += 1
            elif scan_ids & set(scans[s]):
                n["cites_only_non_texture_scans"] += 1
            elif scan_ids:
                n["cites_a_scan_not_in_the_world"] += 1
            elif cits:
                n["cites_no_scan"] += 1
            else:
                n["no_citation"] += 1
    return dict(sorted(n.items()))


# ---------------------------------------------------------------------------
def analyse(episodes: Path = V22 / "episodes_v22.jsonl", h5_path: Path = H5,
            texture: Path = H.TEXTURE, scans_path: Path = SCANS) -> dict:
    rows = R.load_pool_rows(episodes)[POOL]
    tex = json.loads(texture.read_text())["seeds"]
    inv = json.loads(scans_path.read_text())["cells"]
    scan_cells = [v for k, v in sorted(inv.items()) if k.startswith(f"{POOL}|")]
    assert scan_cells and all(c == scan_cells[0] for c in scan_cells), "scan ids vary with noise"
    scans = scan_cells[0]
    h5 = json.loads(h5_path.read_text())
    cell = h5["cell"]
    a, b, noise = cell["a"], cell["b"], cell["noise"]

    cells: dict[str, list[dict]] = {}
    for r in rows:
        cells.setdefault(f"{r['arm']}|{r['noise']}", []).append(r)
    cells = {k: sorted(v, key=lambda r: r["seed"]) for k, v in sorted(cells.items())}

    # ---- the definition, checked against what the rows and inventories say
    checks = validate_definition(rows, tex, scans)

    # ---- D058 reproduced for every arm, and the widest reading beside it
    by_arm = {}
    for key, rs in cells.items():
        old = H.texture_fp(rs, tex)
        assert old == h5["texture"]["by_arm_noise"][key], f"{key}: differs from {H.rel(h5_path)}"
        same = texture_hits(rs, tex, "d058", "same_class")
        anyc = texture_hits(rs, tex, "d058", "any_class")
        assert same["findings"] == old["fp_on_texture_matched_class"], key
        assert anyc["findings"] == old["fp_on_texture_any_class"], key
        assert same["findings_by_kind"] == old["matched_class_by_kind"], key
        wide = texture_hits(rs, tex, "linked_document", "any_class")
        by_arm[key] = {"worlds": len(rs), "fp_total": old["fp_total"],
                       "d058_same_class": same["findings"], "d058_any_class": anyc["findings"],
                       "linked_document_same_or_sibling_class": texture_hits(
                           rs, tex, "linked_document", "same_or_sibling_class")["findings"],
                       "linked_document_any_class": wide["findings"]}

    # ---- the agent arm of the H5 cell
    ag = cells[f"{b}|{noise}"]
    n_w = len(ag)
    items = {k: sum(len(tex[str(r["seed"])][k]) for r in ag) for k in KINDS}
    assert items == h5["texture"]["items_in_slice"]
    fps = {m: {r["seed"]: H.false_positives(r, m) for r in ag} for m in T.SCORER_MODES}

    grid = {}
    for mode in T.SCORER_MODES:
        for rule in RULES:
            for scope in SCOPES:
                g = texture_hits(ag, tex, rule, scope, mode, fps=fps[mode])
                g.pop("per_world")
                grid[f"{rule}|{scope}|{mode}"] = g
    prim = texture_hits(ag, tex, *PRIMARY[:2], fps=fps["permissive"])
    anyc = texture_hits(ag, tex, "d058", "any_class", fps=fps["permissive"])
    sib = texture_hits(ag, tex, "linked_document", "same_or_sibling_class", fps=fps["permissive"])
    vals = [g["findings"] for k, g in grid.items() if k.split("|")[1] == "same_class"]
    vals_sib = [g["findings"] for k, g in grid.items() if k.split("|")[1] == "same_or_sibling_class"]

    no_anchor = {f"{rule}|{scope}": {k: v for k, v in texture_hits(
        ag, tex, rule, scope, drop_defect_anchor=True, fps=fps["permissive"]).items()
        if k != "per_world"} for rule in ("d058", "linked_document") for scope in SCOPES}
    n_anchor = sum(cites_defect_anchor(f, r) for r in ag for f in fps["permissive"][r["seed"]])

    # ---- per kind: false alarms per texture item beside recall on the imitated class
    discrimination = {}
    for kind, cls in KINDS.items():
        t = H.class_tally(ag, cls)
        fl = H.class_tally(cells[f"{a}|{noise}"], cls)
        discrimination[kind] = {
            "imitates": cls, "named_in_9_3": kind in H.NAMED_IN_9_3,
            "false_alarm_same_class": rate(prim["items_by_kind"][kind], items[kind]),
            "false_alarm_same_or_sibling_class_linked": rate(sib["items_by_kind"][kind], items[kind]),
            "agent_recall_on_class": rate(t["tp"], t["defects"]),
            "floor_recall_on_class": rate(fl["tp"], fl["defects"]),
            "agent_false_positives_claiming_class": t["fp"]}

    fp_total = by_arm[f"{b}|{noise}"]["fp_total"]
    priced = {str(rw): {
        "rework_brl": float(rw),
        "same_class_per_world": float(rw * prim["findings"] / n_w),
        "same_or_sibling_linked_per_world": float(rw * sib["findings"] / n_w),
        "all_false_positives_per_world": float(rw * fp_total / n_w)} for rw in T.REWORKS}

    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "decision": "docs/DECISIONS.md D059-texture-fp",
        "inputs": {"episodes": H.rel(episodes), "texture_inventory": H.rel(texture),
                   "scan_inventory": H.rel(scans_path), "h5_decomposition": H.rel(h5_path)},
        "convention": ("counts over the cell; nothing here is registered beyond the existence of "
                       "the s.9.3 count; the primary reading is D058's and is reproduced exactly"),
        "cell": {"pool": POOL, "noise": noise, "agent": b, "floor": a, "n_worlds": n_w},
        "rules": RULES, "scopes": SCOPES, "sibling_classes_post_hoc": SIBLING,
        "scorer_modes": list(T.SCORER_MODES),
        "definition_checks": checks,
        "items_in_slice": items,
        "texture_share_of_scans": {
            "texture_scans": sum(items[k] for k in SCAN_KINDS),
            "scans": sum(len(scans[str(r["seed"])]) for r in ag),
            "share": sum(items[k] for k in SCAN_KINDS) / sum(len(scans[str(r["seed"])]) for r in ag)},
        "by_arm_noise": by_arm,
        "agent": {
            "fp_total_by_scorer_mode": {m: sum(len(v) for v in fps[m].values()) for m in fps},
            "primary": {"rule": PRIMARY[0], "scope": PRIMARY[1], "scorer_mode": PRIMARY[2],
                        **{k: v for k, v in prim.items() if k != "per_world"},
                        "per_world": {s: v for s, v in prim["per_world"].items() if v},
                        "world_bootstrap": world_bootstrap(prim["per_world"]),
                        "share_of_false_positives": rate(prim["findings"], fp_total)},
            "any_class": {**{k: v for k, v in anyc.items() if k != "per_world"},
                          "world_bootstrap": world_bootstrap(anyc["per_world"]),
                          "share_of_false_positives": rate(anyc["findings"], fp_total)},
            "widest_same_error": {"rule": "linked_document", "scope": "same_or_sibling_class",
                                  **{k: v for k, v in sib.items() if k != "per_world"},
                                  "per_world": {s: v for s, v in sib["per_world"].items() if v},
                                  "world_bootstrap": world_bootstrap(sib["per_world"]),
                                  "share_of_false_positives": rate(sib["findings"], fp_total)},
            "grid": grid,
            "range_same_class": [min(vals), max(vals)],
            "range_same_or_sibling_class": [min(vals_sib), max(vals_sib)],
            "false_positives_citing_a_defect_anchor": n_anchor,
            "without_false_positives_citing_a_defect_anchor": no_anchor,
            "citation_audit": citation_audit(ag, tex, scans),
            "discrimination_by_kind": discrimination,
            "scan_citation_base_rate": {"false_positives": scan_base_rate(ag, tex, scans, "fp"),
                                        "other_findings": scan_base_rate(ag, tex, scans, "not_fp")},
            "placebo_shifted_inventory": {
                f"{rule}|{scope}": placebo(ag, tex, rule, scope, fps["permissive"])
                for rule, scope in (("d058", "same_class"), ("d058", "any_class"),
                                    ("linked_document", "same_or_sibling_class"),
                                    ("linked_document", "any_class"))},
            "priced": priced,
        },
        "limits": [
            ("one model, one run per world, clean scans only: the agent arms were not run on this "
            "slice under scan noise"),
            "findings rejected by the ledger gate are not in the rows and are not counted",
            "no false positive was read by hand; a citation is taken as what the finding is about",
            ("the number of ledger entries per world is not in the committed files, so narrations "
            "have no chance reference"),
            ("the sibling-class map, the linked-document rule and every slice here were chosen "
            "after the rows were seen"),
        ],
    }


def validate_definition(rows: list[dict], tex: dict, scans: dict) -> dict:
    """Properties the D058 definition assumes, checked on the committed files. Stops on a breach."""
    seeds = sorted({str(r["seed"]) for r in rows}, key=int)
    assert seeds == sorted(tex, key=int) == sorted(scans, key=int), "worlds differ between inputs"
    defects = {}
    for r in rows:
        prev = defects.setdefault(str(r["seed"]), r["defects"])
        assert prev == r["defects"], f"seed {r['seed']}: arms disagree on the injected defects"
    overlap = same_shape = other_anchor = 0
    for s in seeds:
        t = tex[s]
        assert set(t) == set(KINDS), s
        flat = [i for k in SCAN_KINDS for i in t[k]]
        overlap += len(flat) - len(set(flat))
        assert set(flat) <= set(scans[s]), f"seed {s}: texture scan not in the scan inventory"
        assert all(len(v) == len(set(v)) for v in t.values()), s
        for d in defects[s]:
            p, cls = d["params"], d["defect_class"]
            for k in SCAN_KINDS:
                hit = p.get("scan_id") in t[k]
                same_shape += hit and KINDS[k] == cls
                other_anchor += hit and KINDS[k] != cls
            if p.get("num_lcto") in t[NARR]:
                same_shape += cls == KINDS[NARR]
                other_anchor += cls != KINDS[NARR]
    assert overlap == 0, "a scan is listed under two texture kinds"
    assert same_shape == 0, "a texture item anchors an injected defect of the class it imitates"
    return {"worlds": len(seeds), "texture_scans_all_in_scan_inventory": True,
            "scans_listed_under_two_kinds": overlap,
            "texture_items_anchoring_a_defect_of_the_imitated_class": same_shape,
            "texture_items_anchoring_a_defect_of_another_class": other_anchor,
            "arms_agree_on_injected_defects": True}


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def rt(v: dict) -> str:
    w = v["wilson95"]
    return f"{v['k']}/{v['n']} ({pct(v['rate'])}; {pct(w[0])}–{pct(w[1])})" if w else f"{v['k']}/{v['n']}"


def markdown(h: dict) -> str:
    ag, c = h["agent"], h["cell"]
    p, w, anyc = ag["primary"], ag["widest_same_error"], ag["any_class"]
    L = [f"<!-- auto-generated by {SCRIPT} from {H.rel(OUT)} — do not hand-edit -->",
         "# Benign-texture false positives: how much is the definition (post hoc)", "",
         (f"Cell: `{c['pool']}`, `{c['noise']}`, {c['n_worlds']} worlds, one run per world. "
         f"Agent `{c['agent']}`, floor `{c['floor']}`. Every row is post hoc "
         f"({h['decision']}); the registration (s.9.3) names the count, not the rule."), "",
         "## The reported reading, reproduced", "",
         (f"Of the agent's {p['false_positives_considered']} false positives, {p['findings']} "
         f"claim the reworded class a texture item imitates and cite that item "
         f"({rt(p['share_of_false_positives'])}; Wilson 95%). They sit in {p['worlds_with_one']} of "
         f"{c['n_worlds']} worlds, at most {p['world_bootstrap']['max_in_one_world']} in one; world "
         f"bootstrap of the total {p['world_bootstrap']['ci95_percentile']}, leave-one-world-out "
         f"{p['world_bootstrap']['leave_one_world_out_range']}. {anyc['findings']} cite a texture "
         f"item under any class."), "",
         "## Citation rule × class scope × scorer mode", "",
         "False positives of the agent tied to a texture item (findings / distinct items).", "",
         "| citation rule | scorer mode | " + " | ".join(SCOPES) + " |",
         "|---|---|" + "---:|" * len(SCOPES)]
    for rule in RULES:
        for mode in h["scorer_modes"]:
            L.append(f"| `{rule}` | `{mode}` | " + " | ".join(
                f"{ag['grid'][f'{rule}|{s}|{mode}']['findings']} / "
                f"{ag['grid'][f'{rule}|{s}|{mode}']['items']}" for s in SCOPES) + " |")
    L += ["", "False positives by scorer mode: " + ", ".join(
        f"`{m}` {n}" for m, n in ag["fp_total_by_scorer_mode"].items()) + ".",
        (f"Same-class count across the whole grid: {ag['range_same_class'][0]} to "
        f"{ag['range_same_class'][1]}. Same-or-sibling class: "
        f"{ag['range_same_or_sibling_class'][0]} to {ag['range_same_or_sibling_class'][1]}."), "",
        "Rules: " + " ".join(f"`{k}` — {v}." for k, v in h["rules"].items()), "",
        "Scopes: " + " ".join(f"`{k}` — {v}." for k, v in h["scopes"].items()), "",
        (f"Widest reading of \"took benign texture for the defect it imitates\" (`linked_document`, "
        f"`same_or_sibling_class`): {w['findings']} findings on {w['items']} items "
        f"({rt(w['share_of_false_positives'])} of false positives), in {w['worlds_with_one']} "
        f"worlds; world bootstrap {w['world_bootstrap']['ci95_percentile']}."), "",
        f"{ag['false_positives_citing_a_defect_anchor']} of the false positives also cite the "
        "anchor of an injected defect (a real defect under the wrong class or anchor set). "
        "Dropping them: " + ", ".join(
            f"`{k}` {v['findings']}" for k, v in
            ag["without_false_positives_citing_a_defect_anchor"].items()) + ".", "",
        "## Is \"cites a texture item\" more than chance?", "",
        (f"{h['texture_share_of_scans']['texture_scans']} of the "
        f"{h['texture_share_of_scans']['scans']} scans in the slice are texture "
        f"({pct(h['texture_share_of_scans']['share'])}), so a finding that cites any scan often "
        "cites a texture scan."), "",
        "| findings | scans cited | texture | rate | chance rate | Monte Carlo p (two-sided) |",
        "|---|---:|---:|---:|---:|---:|"]
    for k, v in ag["scan_citation_base_rate"].items():
        L.append(f"| {k.replace('_', ' ')} | {v['cited_scans']} | {v['of_which_texture']} | "
                 f"{pct(v['rate'])} | {pct(v['chance_rate'])} | {v['p_two_sided_monte_carlo']:.3f} |")
    L += ["", ("The second row is not a test: a finding that is not a false positive cites the "
          "anchor of an injected defect, and a scan that anchors a defect of the imitated class "
          "is not texture by definition. For false positives the rate equals the chance rate, so "
          "the any-class count says little beyond \"the finding cites a scan\"; the same-class "
          "count is the one the placebo below separates from coincidence.")]
    L += ["", ("Placebo: each world's false positives scored against another world's inventory "
          "(every cyclic shift of the seed order)."), "",
          "| reading | true inventory | placebo mean | placebo min–max | shifts ≥ true |",
          "|---|---:|---:|---:|---:|"]
    for k, v in ag["placebo_shifted_inventory"].items():
        L.append(f"| `{k}` | {v['true_inventory']} | {v['placebo_mean']:.2f} | "
                 f"{v['placebo_min']}–{v['placebo_max']} | {v['shifts_at_or_above_true']}/{v['shifts']} |")
    L += ["", "## False alarms per texture item, beside recall on the imitated class", "",
          ("| texture kind | imitates | in s.9.3 | flagged, same class | flagged, same or sibling "
          "(linked) | agent recall on the class | floor recall | agent FP claiming the class |"),
          "|---|---|---|---:|---:|---:|---:|---:|"]
    for k, v in ag["discrimination_by_kind"].items():
        L.append(f"| {k.replace('_', ' ')} | `{v['imitates']}` | {'yes' if v['named_in_9_3'] else 'no'} | "
                 f"{rt(v['false_alarm_same_class'])} | {rt(v['false_alarm_same_or_sibling_class_linked'])} | "
                 f"{rt(v['agent_recall_on_class'])} | {rt(v['floor_recall_on_class'])} | "
                 f"{v['agent_false_positives_claiming_class']} |")
    L += ["", "## What the agent's false positives cite", "",
          "| first row that fits | false positives |", "|---|---:|"]
    L += [f"| {k.replace('_', ' ')} | {v} |" for k, v in ag["citation_audit"].items()]
    L += ["", "## Priced", "",
          ("| rework per false positive, BRL | same class, per world | same or sibling (linked), "
          "per world | all false positives, per world |"), "|---:|---:|---:|---:|"]
    L += [f"| {v['rework_brl']:.0f} | {v['same_class_per_world']:.2f} | "
          f"{v['same_or_sibling_linked_per_world']:.2f} | {v['all_false_positives_per_world']:.2f} |"
          for v in sorted(ag["priced"].values(), key=lambda v: v["rework_brl"])]
    nz = {k: v for k, v in h["by_arm_noise"].items() if v["linked_document_any_class"]}
    L += ["", "## Other arms", "",
          (f"{len(h['by_arm_noise'])} arm × noise cells on the slice; D058 counts reproduce "
          f"`{h['inputs']['h5_decomposition']}` in all of them. Cells with any false positive tied "
          "to texture under the widest rule (`linked_document`, any class):"), "",
          ("| arm | noise | FP, all | D058 same class | D058 any class | linked, same or sibling | "
          "linked, any class |"), "|---|---|---:|---:|---:|---:|---:|"]
    for k, v in nz.items():
        arm, noise = k.split("|")
        L.append(f"| `{arm}` | {noise} | {v['fp_total']} | {v['d058_same_class']} | "
                 f"{v['d058_any_class']} | {v['linked_document_same_or_sibling_class']} | "
                 f"{v['linked_document_any_class']} |")
    d = h["definition_checks"]
    L += ["", "## Definition checks (the build stops if one fails)", "",
          f"- {d['worlds']} worlds; rows, texture inventory and scan inventory list the same worlds.",
          ("- Every texture scan is in the scan inventory of its world; "
          f"{d['scans_listed_under_two_kinds']} scans are listed under two kinds."),
          (f"- {d['texture_items_anchoring_a_defect_of_the_imitated_class']} texture items anchor an "
          "injected defect of the class they imitate; "
          f"{d['texture_items_anchoring_a_defect_of_another_class']} anchor one of another class."),
          "- All arms carry the same injected defects for a world.",
          "", "## Limits", ""] + [f"- {x}." for x in h["limits"]] + [""]
    return "\n".join(L)


def table(h: dict) -> str:
    ag = h["agent"]
    body = [[T.tt(rule), T.tt(mode)] + [
        f"{ag['grid'][f'{rule}|{s}|{mode}']['findings']} / {ag['grid'][f'{rule}|{s}|{mode}']['items']}"
        for s in SCOPES] for rule in RULES for mode in h["scorer_modes"]]
    head = ["citation rule", "scorer mode", "same class", "same or sibling class",
            "any reworded class", "any class"]
    return T.tabular("llrrrr", head, body, H.rel(OUT),
                     "agent false positives tied to benign texture, findings / distinct items; "
                     "post hoc sensitivity of the s.9.3 count, D059-texture-fp"
                     ).replace(T.SCRIPT, SCRIPT, 1)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--episodes", default=(V22 / "episodes_v22.jsonl").as_posix())
    ap.add_argument("--out", default=OUT.as_posix())
    a = ap.parse_args(argv)
    h = analyse(Path(a.episodes))
    Path(a.out).write_text(json.dumps(h, indent=1, sort_keys=True) + "\n")
    h = json.loads(Path(a.out).read_text())
    MD.write_text(markdown(h))
    TABLE.write_text(table(h))
    p, w = h["agent"]["primary"], h["agent"]["widest_same_error"]
    print(f"same class (D058): {p['findings']} of {p['false_positives_considered']}; grid "
          f"{h['agent']['range_same_class']}; widest same-error reading: {w['findings']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
