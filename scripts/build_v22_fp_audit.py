"""False positives of the agent arms: population, statistics, hand-audit sheets.

    uv run python scripts/build_v22_fp_audit.py           # write every artifact
    uv run python scripts/build_v22_fp_audit.py --check   # fail if a committed file is stale

Why this exists (docs/DECISIONS.md D059). D056, D057 and D058 each end on the same
open item: the false positives of the agent arms were never audited by hand, so
some of them may be reasonable flags on synthetic texture rather than false
accusations. This script does not audit them. It makes the audit reproducible
and bounds what it could change:

  * the population: every finding the repo scorer counts as a false positive in
    an API-agent episode of the committed v2.2 rows, with a stable id;
  * a mechanical description of each one, computed from the rows alone (was it
    handed to the agent by its deterministic pre-pass; does it cite the anchor
    of an injected defect of another class; does it cite a benign texture item;
    does the world hold an uncaught defect of the claimed class; does the same
    claim recur in the other agent cells run on that world);
  * a seeded, stratified sample of them as blind sheets for a human auditor,
    a key that unblinds them, and a second-rater subsample;
  * the registered contrasts recomputed with a share q of the agent-originated
    false positives forgiven, q from 0 to 1. q = 1 is the most a hand audit
    could move a contrast in the agent's favour; it is a bound, not a result,
    and every such row is labelled `post_hoc`;
  * the estimator that reads completed sheets from
    results/v22/fp_audit/verdicts/ (stratum-weighted shares, agreement between
    auditors). With no sheet there, the artifact says `not_done` and the tables
    print "not audited".

One scoring path: false positives come from `build_v22_h5.false_positives`
(the repo scorer, one finding at a time, asserted against the episode count);
losses from `build_v22_registered.cell_means`; intervals from
`build_v22_tables.paired_stats`. The q = 0 row is asserted equal to
results/v22/registered_analysis.json.

No number is typed here; the sampling constants below are design choices.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import io
import json
import math
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/build_v22_fp_audit.py"
SCHEMA = "malha-v22-fp-audit-1"
V22 = REPO / "results" / "v22"
OUT_DIR = "results/v22/fp_audit"
VERDICTS = REPO / OUT_DIR / "verdicts"
EPISODES = [V22 / "episodes_v22.jsonl", V22 / "episodes_frontier.jsonl"]

# --- sampling design (fixed before any verdict exists; D059) -----------------
SAMPLING_SEED = "malha-v22-fp-audit-1"
CENSUS_UP_TO = 10          # a stratum this small is audited in full
SAMPLE_FRACTION = Decimal("0.30")
MIN_PER_STRATUM = 10
RELIABILITY_DIVISOR = 3    # one in three sampled items per stratum goes to a second rater
FORGIVEN_SHARES = [Decimal(0), Decimal("0.25"), Decimal("0.5"), Decimal("0.75"), Decimal(1)]

# mechanical categories, in priority order (a false positive gets the first that holds)
CATEGORIES = [
    ("inherited_prepass", ("handed over by the deterministic pre-pass (same class and citations "
                          "as a finding of the pre-pass arm on that world)")),
    ("other_class_at_defect_anchor", "cites the anchor of an injected defect of another class"),
    ("on_benign_texture", "cites a benign texture item of the subtle slice"),
    ("class_present_uncited", ("the world holds an injected defect of the claimed class; "
                              "no citation reaches its anchor")),
    ("no_injected_counterpart", "nothing injected in the claimed class or at the cited place"),
]
CAT_SHORT = {"inherited_prepass": "pre-pass", "other_class_at_defect_anchor": "other class",
             "on_benign_texture": "texture", "class_present_uncited": "class, no anchor",
             "no_injected_counterpart": "no counterpart"}

# verdict codes an auditor may enter; `not_false_accusation` marks the ones that,
# if upheld, would mean the rework price was charged for a defensible finding
VERDICTS_CODEBOOK = {
    "false_claim": ("the stated facts are not in the world's artifacts", False),
    "true_fact_not_a_defect": ("the facts are right; they are not a compliance problem", False),
    "true_fact_defensible_flag": (("the facts are right and a competent reviewer would raise "
                                  "them, though nothing was injected there"), True),
    "real_defect_mislabelled": (("describes a real irregularity under the wrong class or with "
                                "citations that miss it"), True),
    "undecidable": ("cannot be settled from the world's artifacts", False),
}
SHEET_COLUMNS = ["audit_order", "fp_id", "pool", "seed", "world_id", "noise", "claimed_class",
                 "citations", "detail", "verdict", "evidence_checked", "auditor", "date",
                 "notes"]
KEY_COLUMNS = ["fp_id", "cell", "arm", "category", "stratum", "stratum_size", "stratum_sampled",
               "reliability_subsample", "recurs_in_other_agent_cells", "other_agent_cells",
               "injected_classes_in_world"]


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
R = H.R
T = R.T
B = T.B
REWORK = T.PRIMARY_REWORK


def _h(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()


def cell_of(r: dict) -> str:
    return f"{r['pool']}|{r['noise']}|{r['arm']}"


def _cite_keys(f: dict) -> set[tuple[str, str]]:
    return {(str(c.get("file")), str(c.get("key"))) for c in f.get("citations", [])}


def _sig(f: dict) -> tuple[str, str]:
    return f["defect_class"], json.dumps(f.get("citations", []), sort_keys=True)


def _hits_other_class(f: dict, row: dict) -> bool:
    """Would the scorer match this finding to a defect if its class were that defect's?"""
    others = {d["defect_class"] for d in row["defects"]} - {f["defect_class"]}
    return any(B._score_row({**row, "findings": [{**f, "defect_class": c}]},
                            T.PRIMARY_PROFILE, Decimal(0))[1]["tp"] for c in sorted(others))


# ---------------------------------------------------------------------------
# population
# ---------------------------------------------------------------------------
def load_rows(paths=EPISODES) -> list[dict]:
    rows = []
    for p in paths:
        for prow in R.load_pool_rows(Path(p)).values():
            rows += prow
    return rows


def population(rows: list[dict], texture: dict | None) -> list[dict]:
    """Every false positive of every API-agent episode, described from the rows."""
    by_key = {(r["pool"], r["noise"], r["arm"], r["seed"], r.get("episode", 0)): r for r in rows}
    agents = sorted((r for r in rows if r.get("arm_kind") == "api"),
                    key=lambda r: (cell_of(r), r["seed"], r.get("episode", 0)))
    raw = []
    for r in agents:
        pre = by_key.get((r["pool"], r["noise"], r.get("prepass"), r["seed"], 0))
        pre_sigs = {_sig(f) for f in pre["findings"]} if pre else set()
        fps = H.false_positives(r)
        ids = {id(f) for f in fps}
        tex = (texture or {}).get(str(r["seed"])) if r["pool"] == "v22_subtle" else None
        injected = sorted({d["defect_class"] for d in r["defects"]})
        for i, f in enumerate(r["findings"]):
            if id(f) not in ids:
                continue
            kinds = sorted(H.cited_texture(f, tex)) if tex else []
            if _sig(f) in pre_sigs:
                cat = "inherited_prepass"
            elif _hits_other_class(f, r):
                cat = "other_class_at_defect_anchor"
            elif kinds:
                cat = "on_benign_texture"
            elif f["defect_class"] in injected:
                cat = "class_present_uncited"
            else:
                cat = "no_injected_counterpart"
            raw.append({
                "fp_id": _h(r["pool"], r["noise"], r["arm"], r["seed"], r.get("episode", 0), i,
                            *_sig(f))[:12],
                "cell": cell_of(r), "pool": r["pool"], "noise": r["noise"], "arm": r["arm"],
                "seed": r["seed"], "episode": r.get("episode", 0), "world_id": r["world_id"],
                "finding_index": i, "claimed_class": f["defect_class"],
                "citations": f.get("citations", []), "detail": f.get("detail", ""),
                "category": cat, "texture_kinds": kinds, "prepass_arm": r.get("prepass"),
                "prepass_row_found": pre is not None, "injected_classes_in_world": injected})
    assert len({x["fp_id"] for x in raw}) == len(raw), "fp_id collision"
    # recurrence: the same claim (class + a shared cited file/key) as a false positive of
    # another agent cell run on the same world
    by_world: dict[tuple, list[dict]] = defaultdict(list)
    cells_on_world: dict[tuple, set[str]] = defaultdict(set)
    for x in raw:
        by_world[(x["pool"], x["seed"])].append(x)
    for r in agents:
        cells_on_world[(r["pool"], r["seed"])].add(cell_of(r))
    for x in raw:
        keys = {(str(c.get("file")), str(c.get("key"))) for c in x["citations"]}
        hit = {y["cell"] for y in by_world[(x["pool"], x["seed"])]
               if y["cell"] != x["cell"] and y["claimed_class"] == x["claimed_class"]
               and keys & {(str(c.get("file")), str(c.get("key"))) for c in y["citations"]}}
        x["other_agent_cells"] = len(cells_on_world[(x["pool"], x["seed"])]) - 1
        x["recurs_in_other_agent_cells"] = len(hit)
    return raw


# ---------------------------------------------------------------------------
# sampling
# ---------------------------------------------------------------------------
def stratum_n(size: int) -> int:
    if size <= CENSUS_UP_TO:
        return size
    return min(size, max(MIN_PER_STRATUM, math.ceil(SAMPLE_FRACTION * size)))


def draw_sample(pop: list[dict]) -> dict[str, dict]:
    """fp_id -> sampling record. Order of `pop` does not matter: ranks are hashes."""
    strata: dict[str, list[dict]] = defaultdict(list)
    for x in pop:
        strata[f"{x['cell']}|{x['category']}"].append(x)
    out = {}
    for name in sorted(strata):
        items = sorted(strata[name], key=lambda x: _h(SAMPLING_SEED, "draw", x["fp_id"]))
        n = stratum_n(len(items))
        n_rel = math.ceil(n / RELIABILITY_DIVISOR)
        for rank, x in enumerate(items[:n]):
            out[x["fp_id"]] = {"stratum": name, "stratum_size": len(items),
                               "stratum_sampled": n, "reliability_subsample": rank < n_rel}
    order = sorted(out, key=lambda i: _h(SAMPLING_SEED, "order", i))
    for k, i in enumerate(order, 1):
        out[i]["audit_order"] = k
    return out


def _cite_text(cits: list[dict]) -> str:
    return "; ".join(f"{c.get('file')}#{c.get('record')}:{c.get('key')}" for c in cits)


def _csv(columns: list[str], rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def sheets(pop: list[dict], sample: dict[str, dict]) -> dict[str, str]:
    by_id = {x["fp_id"]: x for x in pop}
    order = sorted(sample, key=lambda i: sample[i]["audit_order"])

    def blind(i):
        x = by_id[i]
        return {"audit_order": sample[i]["audit_order"], "fp_id": i, "pool": x["pool"],
                "seed": x["seed"], "world_id": x["world_id"], "noise": x["noise"],
                "claimed_class": x["claimed_class"], "citations": _cite_text(x["citations"]),
                "detail": x["detail"], "verdict": "", "evidence_checked": "", "auditor": "",
                "date": "", "notes": ""}

    def key(i):
        x = by_id[i]
        return {**{k: x[k] for k in ("fp_id", "cell", "arm", "category",
                                     "recurs_in_other_agent_cells", "other_agent_cells")},
                **{k: sample[i][k] for k in ("stratum", "stratum_size", "stratum_sampled",
                                             "reliability_subsample")},
                "injected_classes_in_world": " ".join(x["injected_classes_in_world"])}

    return {"sheets/sheet_primary.csv": _csv(SHEET_COLUMNS, [blind(i) for i in order]),
            "sheets/sheet_reliability.csv": _csv(
                SHEET_COLUMNS, [blind(i) for i in order if sample[i]["reliability_subsample"]]),
            "sheets/key.csv": _csv(KEY_COLUMNS, [key(i) for i in sorted(sample)])}


# ---------------------------------------------------------------------------
# completed sheets
# ---------------------------------------------------------------------------
def read_verdicts(root: Path, sample: dict[str, dict]) -> dict[str, dict[str, str]]:
    """auditor -> fp_id -> verdict, from every CSV under `root`. Blank verdicts are skipped;
    an unknown id, an unknown code, a missing auditor or a repeated id stops the build."""
    out: dict[str, dict[str, str]] = defaultdict(dict)
    for f in sorted(root.glob("*.csv")) if root.is_dir() else []:
        for n, row in enumerate(csv.DictReader(f.read_text().splitlines()), 2):
            v = (row.get("verdict") or "").strip()
            if not v:
                continue
            i, who = (row.get("fp_id") or "").strip(), (row.get("auditor") or "").strip()
            where = f"{f.name} line {n}"
            if i not in sample:
                raise SystemExit(f"{where}: fp_id {i!r} is not in the drawn sample")
            if v not in VERDICTS_CODEBOOK:
                raise SystemExit(f"{where}: verdict {v!r} is not in the codebook")
            if not who:
                raise SystemExit(f"{where}: a verdict needs an auditor")
            if i in out[who]:
                raise SystemExit(f"{where}: {who} judged {i} twice")
            out[who][i] = v
    return dict(out)


def cohen_kappa(a: dict[str, str], b: dict[str, str]) -> dict:
    shared = sorted(set(a) & set(b))
    n = len(shared)
    if not n:
        return {"n_shared": 0, "agreement": None, "kappa": None}
    po = sum(a[i] == b[i] for i in shared) / n
    ca, cb = Counter(a[i] for i in shared), Counter(b[i] for i in shared)
    pe = sum(ca[k] * cb[k] for k in VERDICTS_CODEBOOK) / n ** 2
    return {"n_shared": n, "agreement": po, "kappa": None if pe == 1 else (po - pe) / (1 - pe)}


def estimate(verdicts: dict[str, str], sample: dict[str, dict], cells: list[str]) -> dict:
    """Stratum-weighted estimate, per cell, of how many false positives fall under each
    verdict. A stratum with no verdict contributes nothing and is listed as uncovered."""
    strata: dict[str, dict] = {}
    for i, s in sample.items():
        st = strata.setdefault(s["stratum"], {"N": s["stratum_size"], "judged": Counter()})
        if i in verdicts:
            st["judged"][verdicts[i]] += 1
    out = {}
    for cell in cells:
        mine = {k: v for k, v in strata.items() if k.rsplit("|", 1)[0] == cell}
        n_total = sum(v["N"] for v in mine.values())
        covered = {k: v for k, v in mine.items() if sum(v["judged"].values())}
        n_judged = sum(sum(v["judged"].values()) for v in mine.values())
        e = {"fp_total": n_total, "n_judged": n_judged,
             "fp_in_covered_strata": sum(v["N"] for v in covered.values()),
             "uncovered_strata": sorted(set(mine) - set(covered)), "by_verdict": {}}
        for code in VERDICTS_CODEBOOK:
            est = var = 0.0
            for v in covered.values():
                n = sum(v["judged"].values())
                p = v["judged"][code] / n
                est += v["N"] * p
                if n > 1:
                    var += v["N"] ** 2 * (1 - n / v["N"]) * p * (1 - p) / (n - 1)
            e["by_verdict"][code] = {"n_judged": sum(v["judged"][code] for v in covered.values()),
                                     "estimated_count": est, "se": math.sqrt(var)}
        keep = [c for c, (_, ok) in VERDICTS_CODEBOOK.items() if ok]
        e["estimated_not_false_accusation"] = sum(e["by_verdict"][c]["estimated_count"]
                                                  for c in keep)
        e["estimated_share_not_false_accusation"] = (
            e["estimated_not_false_accusation"] / e["fp_in_covered_strata"]
            if e["fp_in_covered_strata"] else None)
        out[cell] = e
    return out


def hand_audit(root: Path, sample: dict[str, dict], cells: list[str]) -> dict:
    v = read_verdicts(root, sample)
    if not v:
        return {"status": "not_done", "n_verdicts": 0, "auditors": [],
                "note": ("no completed sheet under results/v22/fp_audit/verdicts/: no false "
                         "positive of an agent arm has been judged by a person")}
    names = sorted(v)
    judged = set().union(*(set(x) for x in v.values()))
    return {"status": "complete" if judged == set(sample) else "partial",
            "n_verdicts": sum(len(x) for x in v.values()), "n_items_judged": len(judged),
            "n_items_sampled": len(sample), "auditors": names,
            "by_auditor": {a: {"n": len(v[a]), "counts": dict(sorted(Counter(v[a].values()).items())),
                               "cells": estimate(v[a], sample, cells)} for a in names},
            "agreement": {f"{a}|{b}": cohen_kappa(v[a], v[b])
                          for k, a in enumerate(names) for b in names[k + 1:]}}


# ---------------------------------------------------------------------------
# statistics
# ---------------------------------------------------------------------------
def cell_stats(rows: list[dict], pop: list[dict], sample: dict[str, dict]) -> dict:
    out = {}
    agents = [r for r in rows if r.get("arm_kind") == "api"]
    for cell in sorted({cell_of(r) for r in agents}):
        rs = [r for r in agents if cell_of(r) == cell]
        mine = [x for x in pop if x["cell"] == cell]
        per_world: Counter = Counter()
        for x in mine:
            per_world[x["seed"]] += 1
        seeds = sorted({r["seed"] for r in rs})
        assert len(seeds) == len(rs), f"{cell}: more than one episode per world"
        sc = [B._score_row(r, T.PRIMARY_PROFILE, REWORK)[1] for r in rs]
        loss = sum(B._score_row(r, T.PRIMARY_PROFILE, REWORK)[0] for r in rs)
        fp = sum(s["fp"] for s in sc)
        assert fp == len(mine), cell
        n_find = sum(len(r["findings"]) for r in rs)
        ci = T.bootstrap_mean({s: Decimal(per_world[s]) for s in seeds})
        own = [x for x in mine if x["category"] != "inherited_prepass"]
        out[cell] = {
            "pool": rs[0]["pool"], "noise": rs[0]["noise"], "arm": rs[0]["arm"],
            "prepass_arm": rs[0].get("prepass"), "n_worlds": len(rs), "n_findings": n_find,
            "tp": sum(s["tp"] for s in sc), "fn": sum(s["fn"] for s in sc),
            "redundant": sum(s["redundant"] for s in sc), "fp": fp,
            "fp_share_of_findings": fp / n_find if n_find else None,
            "fp_per_world": fp / len(rs), "fp_per_world_ci95": ci["ci95"] if ci else None,
            "worlds_with_fp": len(per_world), "max_fp_in_a_world": max(per_world.values(), default=0),
            "fp_rework_brl_per_world": float(REWORK * fp / len(rs)),
            "mean_loss_brl_per_world": float(loss / len(rs)),
            "fp_rework_share_of_loss": float(REWORK * fp / loss) if loss else None,
            "by_category": {c: sum(x["category"] == c for x in mine) for c, _ in CATEGORIES},
            "agent_originated": len(own),
            "by_claimed_class": dict(sorted(Counter(x["claimed_class"] for x in mine).items(),
                                            key=lambda kv: (-kv[1], kv[0]))),
            "agent_originated_by_claimed_class": dict(sorted(
                Counter(x["claimed_class"] for x in own).items(), key=lambda kv: (-kv[1], kv[0]))),
            "recurrence": {
                "agent_originated_with_another_agent_cell_on_the_world":
                    sum(1 for x in own if x["other_agent_cells"]),
                "of_which_recur_in_at_least_one": sum(1 for x in own
                                                      if x["recurs_in_other_agent_cells"])},
            "n_sampled": sum(1 for x in mine if x["fp_id"] in sample),
            "n_reliability": sum(1 for x in mine if sample.get(x["fp_id"], {})
                                 .get("reliability_subsample")),
        }
    return out


def forgiven_contrasts(rows: list[dict], pop: list[dict], reg: dict) -> dict:
    """Registered contrasts with a share q of agent-originated false positives unpriced.

    The episode loss is exposure of missed defects plus the rework price per false
    positive, so forgiving a false positive lowers the loss of its arm by exactly that
    price and recovers no exposure. Post hoc; q = 1 is an upper bound on what an audit
    could move, reached only if every agent-originated false positive were upheld."""
    by_pool: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_pool[r["pool"]].append(r)
    scan = set(T.SCAN_CLASSES)
    own: dict[tuple, Counter] = defaultdict(Counter)   # (cell, slice) -> seed -> count
    for x in pop:
        if x["category"] == "inherited_prepass":
            continue
        own[(x["cell"], "all")][x["seed"]] += 1
        if x["claimed_class"] in scan:
            own[(x["cell"], "scan_classes")][x["seed"]] += 1
    out = {}
    for h, e in reg["hypotheses"].items():
        c = e["primary"]
        pool, noise, sl = c["pool"], c["noise"], c["slice"]
        agent_sides = [s for s in ("a", "b") if (f"{pool}|{noise}|{c[s]}", "all") in own
                       or any(r["arm"] == c[s] and r.get("arm_kind") == "api"
                              for r in by_pool[pool])]
        if not agent_sides:
            continue
        means = {s: R.cell_means(by_pool[pool], c[s], noise, c["mode"], sl) for s in ("a", "b")}
        strata = {s: v for (nz, s), v in T.world_strata(by_pool[pool]).items() if nz == noise}
        steps = []
        for q in FORGIVEN_SHARES:
            adj = {}
            for s in ("a", "b"):
                cnt = own[(f"{pool}|{noise}|{c[s]}", sl)] if s in agent_sides else Counter()
                adj[s] = {seed: v - REWORK * q * cnt[seed] for seed, v in means[s].items()}
            st = T.paired_stats(adj["a"], adj["b"], strata)
            steps.append({"q": float(q), "point": st["point"], "ci95": st["ci95"],
                          "ci95_bca": st["ci95_bca"], "n_worlds": st["n_worlds"],
                          "n_positive": st["n_positive"], "n_negative": st["n_negative"],
                          "decision": R.decide(h, st)})
        z = steps[0]
        assert abs(z["point"] - c["point"]) < 1e-9 and z["ci95"] == c["ci95"], h
        assert z["decision"] == e["decision_primary"], h
        p0, p1 = steps[0]["point"], steps[-1]["point"]
        be = -p0 / (p1 - p0) if p1 != p0 and p0 * p1 < 0 else None
        shared = sorted(set(means["a"]) & set(means["b"]))
        out[h] = {
            "status": "post_hoc", "label": e["label"], "a": c["a"], "b": c["b"], "pool": pool,
            "noise": noise, "slice": sl, "mode": c["mode"], "agent_sides": agent_sides,
            "agent_originated_fp": {
                s: sum(own[(f"{pool}|{noise}|{c[s]}", sl)][w] for w in shared)
                for s in agent_sides},
            "registered_decision": e["decision_primary"], "steps": steps,
            "decision_changes_at_q": next((s["q"] for s in steps
                                           if s["decision"] != z["decision"]), None),
            "point_sign_changes_at_q": be,
        }
    return out


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
def _ci(point: float, ci: list[float]) -> str:
    return f"{point:+,.0f} [{ci[0]:+,.0f}, {ci[1]:+,.0f}]"


def audited_text(art: dict, cell: str) -> str:
    ha = art["hand_audit"]
    if ha["status"] == "not_done":
        return "not audited"
    return " / ".join(str(ha["by_auditor"][a]["cells"][cell]["n_judged"]) for a in ha["auditors"])


def tex_cells(art: dict) -> str:
    head = ["pool", "noise", "arm", "worlds", "TP", "FP", "FP per world [95\\% CI]",
            *[CAT_SHORT[c] for c, _ in CATEGORIES], "sampled", "judged"]
    body = []
    for cell, s in art["cells"].items():
        ci = s["fp_per_world_ci95"]
        body.append([T.tt(s["pool"]), T.tt(s["noise"]), T.tt(s["arm"]), str(s["n_worlds"]),
                     str(s["tp"]), str(s["fp"]),
                     f"{s['fp_per_world']:.2f}" + (f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else ""),
                     *[str(s["by_category"][c]) for c, _ in CATEGORIES],
                     str(s["n_sampled"]), audited_text(art, cell)])
    return _tabular("lll" + "r" * (len(head) - 3), head, body)


def tex_bound(art: dict) -> str:
    qs = [s["q"] for s in next(iter(art["forgiven_contrasts"].values()))["steps"]]
    head = ["contrast (post hoc)", "agent FP", *[f"$q={q:g}$" for q in qs], "reading changes at"]
    body = []
    for h, c in art["forgiven_contrasts"].items():
        at = c["decision_changes_at_q"]
        body.append([f"{h}: {T.tt(c['a'])} $-$ {T.tt(c['b'])}",
                     " + ".join(str(v) for v in c["agent_originated_fp"].values()),
                     *[_ci(s["point"], s["ci95"]) for s in c["steps"]],
                     "never" if at is None else f"$q={at:g}$"])
    return _tabular("lr" + "r" * len(qs) + "l", head, body)


def _tabular(cols: str, head: list[str], body: list[list[str]]) -> str:
    lines = [f"% auto-generated by {SCRIPT} from {OUT_DIR}/fp_audit.json — do not hand-edit",
             f"\\begin{{tabular}}{{{cols}}}", "\\toprule", " & ".join(head) + " \\\\", "\\midrule"]
    lines += [" & ".join(r) + " \\\\" for r in body]
    return "\n".join([*lines, "\\bottomrule", "\\end{tabular}", ""])


def report_md(art: dict) -> str:
    ha = art["hand_audit"]
    L = ["# Agent false positives on the v2.2 rows: population, sample, bound", "",
         f"Generated by `{SCRIPT}` from `{OUT_DIR}/fp_audit.json`. Do not edit; rerun the script.",
         ("Exploratory and post hoc (docs/DECISIONS.md D059). Method and codebook: "
         "`docs/FP_AUDIT.md`."), "",
         "## Status of the hand audit", ""]
    if ha["status"] == "not_done":
        L += ["**Not done.** " + ha["note"][0].upper() + ha["note"][1:] + ". Everything below is "
              "computed from the committed episode rows by program; none of it says whether a "
              "false positive is a reasonable flag.", ""]
    else:
        L += [(f"Status `{ha['status']}`: {ha['n_items_judged']} of {ha['n_items_sampled']} sampled "
              f"items judged, auditors: {', '.join(ha['auditors'])}."), ""]
        for a in ha["auditors"]:
            L += [f"### Auditor `{a}`", "",
                  "| cell | judged | FP in covered strata | est. not a false accusation | share |",
                  "|---|---:|---:|---:|---:|"]
            for cell, e in ha["by_auditor"][a]["cells"].items():
                sh = e["estimated_share_not_false_accusation"]
                L.append(f"| `{cell}` | {e['n_judged']} | {e['fp_in_covered_strata']} of "
                         f"{e['fp_total']} | {e['estimated_not_false_accusation']:.1f} | "
                         + ("n/a" if sh is None else f"{sh:.2f}") + " |")
            L.append("")
        for pair, k in ha["agreement"].items():
            L.append(f"Agreement `{pair}`: {k['n_shared']} shared items"
                     + ("" if k["kappa"] is None else
                        f", raw {k['agreement']:.2f}, Cohen's kappa {k['kappa']:.2f}") + ".")
        L.append("")
    p = art["population"]
    L += ["## Population", "",
          (f"{p['n_false_positives']} false positives in {p['n_agent_episodes']} API-agent episodes "
          f"({p['n_agent_cells']} cells), as the primary scorer counts them. "
          f"{p['n_agent_originated']} were not handed over by the pre-pass."), "",
          ("| cell | worlds | findings | TP | FP | FP per world [95% CI] | worlds with FP | "
          "rework share of loss |"), "|---|---:|---:|---:|---:|---|---:|---:|"]
    for cell, s in art["cells"].items():
        ci = s["fp_per_world_ci95"]
        L.append(f"| `{cell}` | {s['n_worlds']} | {s['n_findings']} | {s['tp']} | {s['fp']} | "
                 f"{s['fp_per_world']:.2f}" + (f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else "")
                 + f" | {s['worlds_with_fp']} | "
                 + ("n/a" if s["fp_rework_share_of_loss"] is None
                    else f"{s['fp_rework_share_of_loss']:.3f}") + " |")
    L += ["", "## Mechanical category (first that holds)", ""]
    L += [f"- `{c}`: {d}." for c, d in CATEGORIES]
    L += ["", "| cell | " + " | ".join(f"`{c}`" for c, _ in CATEGORIES) + " |",
          "|---|" + "---:|" * len(CATEGORIES)]
    for cell, s in art["cells"].items():
        L.append(f"| `{cell}` | " + " | ".join(str(s["by_category"][c]) for c, _ in CATEGORIES)
                 + " |")
    L += ["", "## Claimed class of the agent-originated false positives", "",
          "| class | " + " | ".join(f"`{c}`" for c in art["cells"]) + " | all |",
          "|---|" + "---:|" * (len(art["cells"]) + 1)]
    for cls, n in art["population"]["agent_originated_by_claimed_class"].items():
        L.append(f"| `{cls}` | " + " | ".join(
            str(s["agent_originated_by_claimed_class"].get(cls, 0)) for s in art["cells"].values())
            + f" | {n} |")
    L += ["", "## Recurrence across agent cells on the same world", "",
          ("An agent-originated false positive recurs when another agent cell run on the same "
          "world has a false positive of the same class sharing a cited file and key. "
          "Recurrence is not correctness: the cells share a model and a pre-pass."), "",
          "| cell | agent-originated, world has another agent cell | recur in at least one |",
          "|---|---:|---:|"]
    for cell, s in art["cells"].items():
        r = s["recurrence"]
        L.append(f"| `{cell}` | {r['agent_originated_with_another_agent_cell_on_the_world']} | "
                 f"{r['of_which_recur_in_at_least_one']} |")
    sm = art["sampling"]
    L += ["", "## Sample", "",
          (f"{sm['n_sampled']} of {p['n_false_positives']} false positives in {sm['n_strata']} "
          f"strata (cell x category); {sm['n_reliability']} of them form the second-rater "
          f"subsample. Strata of at most {sm['census_up_to']} are taken whole; larger ones at "
          f"{sm['sample_fraction']} with a minimum of {sm['min_per_stratum']}. Ranks are SHA-256 "
          f"of `{sm['seed']}` and the item id."), "",
          "| stratum | size | sampled | second rater |", "|---|---:|---:|---:|"]
    for name, s in sm["strata"].items():
        L.append(f"| `{name}` | {s['size']} | {s['sampled']} | {s['reliability']} |")
    L += ["", "## What an audit could move (post hoc bound)", "",
          ("Registered contrasts, delta = EL(a) - EL(b), with a share q of the agent-originated "
          "false positives unpriced. q = 0 is the registered number. q = 1 assumes every one of "
          "them is upheld by an auditor; it is a bound, not a measurement."), "",
          "| contrast | agent FP | " + " | ".join(
              f"q={s['q']:g}" for s in next(iter(art["forgiven_contrasts"].values()))["steps"])
          + " | reading changes at | point changes sign at |",
          "|---|---:|" + "---|" * (len(FORGIVEN_SHARES) + 2)]
    for h, c in art["forgiven_contrasts"].items():
        at, be = c["decision_changes_at_q"], c["point_sign_changes_at_q"]
        L.append(f"| {h}: `{c['a']}` - `{c['b']}` ({c['pool']}, {c['noise']}, {c['slice']}) | "
                 + " + ".join(str(v) for v in c["agent_originated_fp"].values()) + " | "
                 + " | ".join(f"{_ci(s['point'], s['ci95'])} `{s['decision']}`" for s in c["steps"])
                 + f" | {'never' if at is None else f'q={at:g}'} | "
                 + ("never" if be is None else f"q={be:.2f}") + " |")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------
def build(rows: list[dict] | None = None, verdict_dir: Path = VERDICTS) -> dict[str, str]:
    """Every generated file, as repo-relative path -> text."""
    rows = load_rows() if rows is None else rows
    texture, tex_src = H.load_texture()
    pop = population(rows, texture)
    sample = draw_sample(pop)
    reg = json.loads((V22 / "registered_analysis.json").read_text())
    cells = cell_stats(rows, pop, sample)
    own = [x for x in pop if x["category"] != "inherited_prepass"]
    strata: dict[str, dict] = {}
    for x in pop:
        s = strata.setdefault(f"{x['cell']}|{x['category']}",
                              {"size": 0, "sampled": 0, "reliability": 0})
        s["size"] += 1
        if x["fp_id"] in sample:
            s["sampled"] += 1
            s["reliability"] += bool(sample[x["fp_id"]]["reliability_subsample"])
    art = {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": "exploratory",
        "what": ("false positives of the API-agent arms in the committed v2.2 episode rows: "
                 "population, mechanical description, audit sample, and the registered "
                 "contrasts with a share of them unpriced"),
        "inputs": {**{H.rel(p): T.sha256_file(p) for p in EPISODES},
                   "results/v22/registered_analysis.json":
                       T.sha256_file(V22 / "registered_analysis.json"),
                   "texture": tex_src},
        "scorer_mode": "permissive", "rework_brl": float(REWORK),
        "categories": dict(CATEGORIES),
        "verdict_codebook": {k: {"meaning": m, "not_false_accusation": ok}
                             for k, (m, ok) in VERDICTS_CODEBOOK.items()},
        "population": {
            "n_agent_episodes": sum(c["n_worlds"] for c in cells.values()),
            "n_agent_cells": len(cells), "n_false_positives": len(pop),
            "n_agent_originated": len(own),
            "by_category": {c: sum(x["category"] == c for x in pop) for c, _ in CATEGORIES},
            "agent_originated_by_claimed_class": dict(sorted(
                Counter(x["claimed_class"] for x in own).items(), key=lambda kv: (-kv[1], kv[0]))),
        },
        "cells": cells,
        "sampling": {"seed": SAMPLING_SEED, "census_up_to": CENSUS_UP_TO,
                     "sample_fraction": str(SAMPLE_FRACTION), "min_per_stratum": MIN_PER_STRATUM,
                     "reliability_divisor": RELIABILITY_DIVISOR, "n_strata": len(strata),
                     "n_sampled": len(sample),
                     "n_reliability": sum(s["reliability_subsample"] for s in sample.values()),
                     "strata": dict(sorted(strata.items()))},
        "forgiven_contrasts": forgiven_contrasts(rows, pop, reg),
        "hand_audit": hand_audit(verdict_dir, sample, list(cells)),
    }
    files = {f"{OUT_DIR}/fp_audit.json": json.dumps(art, indent=1, sort_keys=True) + "\n",
             f"{OUT_DIR}/fp_population.jsonl": "".join(
                 json.dumps({**x, "sampled": x["fp_id"] in sample}, sort_keys=True,
                            ensure_ascii=False) + "\n" for x in pop),
             f"{OUT_DIR}/REPORT.md": report_md(art)}
    files.update({f"{OUT_DIR}/{k}": v for k, v in sheets(pop, sample).items()})
    for name, text in (("v22_fp_audit_cells.tex", tex_cells(art)),
                       ("v22_fp_audit_bound.tex", tex_bound(art))):
        files[f"results/v22/tables/{name}"] = text
        files[f"paper/tables/{name}"] = text
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail if a committed file differs")
    a = ap.parse_args(argv)
    files = build()
    stale = [p for p, text in files.items()
             if not (REPO / p).is_file() or (REPO / p).read_text() != text]
    if a.check:
        for p in stale:
            print(f"stale: {p}")
        return 1 if stale else 0
    for p, text in files.items():
        (REPO / p).parent.mkdir(parents=True, exist_ok=True)
        (REPO / p).write_text(text)
    art = json.loads(files[f"{OUT_DIR}/fp_audit.json"])
    print(f"wrote {len(files)} files ({len(stale)} changed): "
          f"{art['population']['n_false_positives']} false positives, "
          f"{art['sampling']['n_sampled']} sampled, hand audit {art['hand_audit']['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
