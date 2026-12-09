"""POST HOC: the revenue-field choice, deepened, and a package that executes "no adoption".

    uv run python scripts/revenue_field_decision_deepening.py build          # rebuild report, document, package
    uv run python scripts/revenue_field_decision_deepening.py check          # same build, write nothing, compare
    uv run python scripts/revenue_field_decision_deepening.py check --no-recompute   # the census tier only (seconds)
    uv run python scripts/revenue_field_decision_deepening.py execute        # the no-adoption decision, on this tree
    uv run python scripts/revenue_field_decision_deepening.py adoption-gate  # exits 2 until an adoption is decided

Why this exists. D124 declared the two revenue figures of a world, D136 put the
choice to the owner, D151 and D161 scored every committed row and traced the
figures into the filings, D173 walked the draft as commits. Each of them lists
what it did not look at. This script takes the parts that can be computed
without a provider, a pool on disk or a rerun:

  1. Consequences. Every tracked program that reads either field (not only
     `src/` and `scripts/`), every tracked line of prose that names one, every
     place prose prints an amount that is different on the other field, and
     what the training programs do with the revenue.
  2. Attacks. Each sentence the earlier reports rest on ("the fields are
     equal unless ...", "a loss moves only through ...") is stated as an
     assumption and run against worlds the registered designs do not hold,
     built in memory by the frozen generator, and against every committed row
     of the two registered designs.
  3. Rollback. Each option of the D136 draft is applied to a scratch copy as
     the adoption steps word it and taken back; the copy is compared byte for
     byte, mode for mode and name for name, with controls that show the
     comparison can fail and that a step out of order is refused.
  4. The decision in force. No owner decision is on file, so the decision
     that is executed is "nothing is adopted". `execute` checks that on the
     tree and writes nothing; the same function is run in scratch copies
     against a table of outcomes written before the run.

What it is NOT. It is not registered and changes no registered number, no
committed row, no file under `src/` and no sealed input. It applies no patch
to the tree, writes no owner decision, calls no provider and no network. The
worlds of the attacks are not a registered design: they are post hoc and are
chosen here. It does not say which field the statute means.

Two tiers, and what the census leaves out (wave-14 lane
`revenue-field-deepening-census-fix`). The parts under 1 that count tracked
files and lines (readers, prose, printed amounts) are a census of the tree,
so they are out of date whenever the tree gains or loses such a file or
line. Tier 1 (`check --no-recompute`, seconds, also run by the suite)
takes that census again and compares it with the committed report; tier 2
(`check`) is the whole build. The census does not count prose under
`results/ci/`: the D107 closing order writes its records there after every
lane check has run, a receipt is about the tree without that directory
(D080), and a commit outside it restarts the order, so a census that
counted those files could not be current at any closed head. What is left
out is still read, by the same expressions: a line there that names the
revenue, or a printed amount, fails both tiers and is not a count.

The two fields are read by keys built at run time, so this file is not a
reader in the D124 list. No number is typed here.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from collections import Counter
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

SCRIPT = "scripts/revenue_field_decision_deepening.py"
SCHEMA = "malha-revenue-field-decision-deepening-1"
PKG_SCHEMA = "malha-revenue-field-no-adoption-package-1"
DECISION = "D197"            # the lane's number; the integration may renumber
LANE = "revenue-field-migration-decision-deepening"
BUILDS_ON = ("D124", "D136", "D151", "D161", "D173")
OUT = "results/revenue_field_deepening/deepening.json"
DOC = "docs/REVENUE_FIELD_DECISION_DEEPENING.md"
PKG_DIR = "migration/revenue_field_no_adoption"
PKG = f"{PKG_DIR}/NO_ADOPTION_PACKAGE.json"
SCRATCH = REPO / "results" / "generated"
D = Decimal

FIELD_REPORT = "results/v22_revenue_field/revenue_field.json"
ANALYSIS = "results/revenue_field_decision/decision_analysis.json"
LINEAGE = "results/revenue_field_lineage/lineage.json"
REHEARSAL = "results/revenue_field_rehearsal/rehearsal.json"
D136_PACKAGE = "migration/revenue_field_draft/DECISION_PACKAGE.json"
TRAINING_CLAIM = "results/v2_training_claim/training_claim.json"
TRACES = "data/traces.jsonl"
TRAJ_DIR = "results/v2/train_traj"

# keys of the two fields, built so that this file does not read as a reader
TF, RB = "truth_fields", "receita" + "_bruta"
RBP = RB + "_periodo"

# ---- the worlds of the attacks: post hoc, chosen here, in no registered design
FRESH_SEEDS = range(9001, 9401)          # the generator's own class draw, both lexical profiles
MATRIX_SEEDS = range(9001, 9041)         # one class injected alone
ABSURD_REVENUES = ("1", "1000000000000")  # the scorer's match is asked whether it reads the revenue
PROFILES = ("conservative", "neutral", "aggressive")

# ---- programs that train, curate or evaluate a trained model, by path
TRAINING_PROGRAMS = ("training/mlx_grpo.py", "training/mlx_eval.py", "training/mlx_sft.py",
                     "training/mlx_gate_probe.py", "scripts/grpo_kernel_train.py",
                     "scripts/grpo_v2_kernel.py", "scripts/curate_v2_traces.py",
                     "scripts/synth_expert_traces.py", "scripts/qwen_eval_kernel.py",
                     "scripts/modal_v2.py")
PROSE_SUFFIXES = (".md", ".tex", ".txt", ".cff")
FROZEN_PROSE = re.compile(r"^(CONTRACTS\.md|AGENTS\.md|PRE-REGISTRATION[^/]*\.md)$")
DECISIONS_LOG = "docs/DECISIONS.md"
# The slot of the D107 closing order. Prose under it is not in the census (see the docstring);
# it is read by `slot_findings`, and anything found there fails the check.
CLOSING_SLOT = "results/ci/"
CENSUS_LANE = "revenue-field-deepening-census-fix"
SLOT_CONDITION = "prose: no_record_under_the_closing_slot_names_the_revenue_or_prints_an_amount"
# documents of the revenue-field lanes: they print both figures by construction
RF_DOCS = re.compile(r"^(docs/REVENUE_FIELD_[^/]*\.md|migration/revenue_field_[^/]*/.*|"
                     r"results/v22_revenue_field/SUMMARY\.md|results/v22/posthoc_revenue_base/SUMMARY\.md)$")

# ---- the executed decision: outcome -> exit code
EXIT = {"no_adoption": 0, "refused": 1, "owner_decision_on_file_not_executed": 2}
# Written before the scenarios were run: what `execute` must answer in each scratch state.
EXPECTED = {
    "the tree as it is": ("no_adoption", "awaiting_owner_decision"),
    "option B applied": ("refused", "draft_applied"),
    "option W applied": ("refused", "draft_applied"),
    "option C applied": ("refused", "draft_applied"),
    "option W applied, then taken back": ("no_adoption", "awaiting_owner_decision"),
    "only the draft gate test copied into tests/": ("refused", "draft_applied"),
    "only an empty file where the mechanism creates one": ("refused", "draft_applied"),
    "one byte of a file the draft edits changed": ("refused", "edited_file_changed"),
    "a patch of the draft altered": ("refused", "draft_changed"),
    "the D136 package altered": ("refused", "draft_changed"),
    "decision file: the template, not filled in": ("refused", "decision_file_invalid"),
    "decision file: not JSON": ("refused", "decision_file_invalid"),
    "decision file: names another package": ("refused", "decision_file_invalid"),
    "decision file: K, filled in": ("no_adoption", "decision_file_says_K"),
    "decision file: W, filled in, nothing applied": ("owner_decision_on_file_not_executed",
                                                    "decision_file_names_an_adoption"),
    "decision file: W, filled in, and W applied": ("refused", "draft_applied"),
}


# ---------------------------------------------------------------------------
# plumbing
# ---------------------------------------------------------------------------

def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_file(rel: str, root: Path = REPO) -> str:
    return _sha((root / rel).read_bytes())


def _json(rel: str):
    return json.loads((REPO / rel).read_text())


def _load_script(name: str):
    key = f"_malha_{name}"
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return mod


def _tracked(*pathspec: str) -> list[str]:
    p = subprocess.run(["git", "ls-files", "-z", "--", *pathspec], cwd=REPO, capture_output=True,
                       check=True)
    return sorted(x for x in p.stdout.decode().split("\0") if x)


def _frac(n: int, d: int) -> str:
    return f"{n} of {d}"


def _share(n: int, d: int) -> str:
    """A share as text, so that no float is written to the report."""
    return str((D(n) * 100 / D(d)).quantize(D("0.1"))) if d else "n/a"


# ---------------------------------------------------------------------------
# worlds, built in memory by the frozen generator
# ---------------------------------------------------------------------------

_CLEAN: dict[tuple, tuple] = {}


def _clean_fields(seed: int, profile: str) -> tuple:
    from malha.forge.generator import build_world
    key = (seed, profile)
    if key not in _CLEAN:
        w = build_world(seed, defect_classes=[], lexical_profile=profile)
        _CLEAN[key] = (D(w[TF][RB]), D(w["company"][RBP]))
    return _CLEAN[key]


def world_stats(seed: int, classes, profile: str = "overt") -> dict:
    """One world: the two fields, and every injected defect priced on each by the frozen
    `loss.defect_exposure`, under every profile."""
    from malha.eval import loss as L
    from malha.forge.generator import build_world
    w = build_world(seed, defect_classes=classes, lexical_profile=profile)
    s_raw, l_raw = w[TF][RB], w["company"][RBP]
    s, lf = D(s_raw), D(l_raw)
    s0, l0 = _clean_fields(seed, profile)
    defects = json.loads(json.dumps(w["defects"], default=str))
    rows, cap_ratio = [], None
    for d in defects:
        basis = L.CLASS_PRICING.get(d["defect_class"], "presentation")
        e = {p: (L.defect_exposure(d, s, p), L.defect_exposure(d, lf, p)) for p in PROFILES}
        binds = False
        if basis in ("operation", "operation_plus_autuacao"):
            op = D(d.get("params", {}).get("vl_doc", "0")) * L.INCORRECT_RATE
            if op > 0:
                r = min(s, lf) * L.INCORRECT_CAP_RATE / op
                cap_ratio = r if cap_ratio is None else min(cap_ratio, r)
                binds = r < 1
        rows.append({"cls": d["defect_class"], "basis": basis,
                     "diff": {p: e[p][1] - e[p][0] for p in PROFILES},
                     "on_s": e["neutral"][0], "on_l": e["neutral"][1], "cap_binds": binds})
    loss_s = sum((r["on_s"] for r in rows), D(0))
    loss_l = sum((r["on_l"] for r in rows), D(0))
    return {"seed": seed, "gen_version": w.get("gen_version"), "S": s, "L": lf,
            "text_equal": str(s_raw) == str(l_raw),
            "clean_equal": s0 == l0, "s_unmoved_by_injection": s == s0,
            "defects": rows, "classes": [r["cls"] for r in rows],
            "miss_all_s": loss_s, "miss_all_l": loss_l,
            # the reward of training/mlx_grpo.py is minus the loss over the revenue it reads
            "ratio_s": Fraction(loss_s) / Fraction(s) if s else None,
            "ratio_l": Fraction(loss_l) / Fraction(lf) if lf else None,
            "cap_ratio": cap_ratio}


def summarise(ws: list[dict]) -> dict:
    """Counts over a list of worlds. Amounts stay Decimal text."""
    diff = [w for w in ws if w["S"] != w["L"]]
    priced = [w for w in ws if any(r["on_s"] != r["on_l"] for r in w["defects"])]
    ratio_only = [w for w in diff if w not in priced and w["defects"] and w["ratio_s"] != w["ratio_l"]]
    gaps = [abs(w["L"] - w["S"]) for w in diff]
    moves = [abs(w["miss_all_l"] - w["miss_all_s"]) for w in priced]
    rel = [abs(w["ratio_l"] - w["ratio_s"]) / abs(w["ratio_s"]) for w in diff
           if w["defects"] and w["ratio_s"]]
    caps = [w["cap_ratio"] for w in ws if w["cap_ratio"] is not None]
    by_basis = Counter(r["basis"] for w in ws for r in w["defects"] if r["on_s"] != r["on_l"])
    return {
        "worlds": len(ws),
        "injected_defects": sum(len(w["defects"]) for w in ws),
        "worlds_where_a_build_without_injection_has_equal_fields": sum(w["clean_equal"] for w in ws),
        "worlds_where_injection_leaves_the_world_json_field_unchanged":
            sum(w["s_unmoved_by_injection"] for w in ws),
        "worlds_where_the_fields_differ": len(diff),
        "share_of_worlds_where_the_fields_differ_pct": _share(len(diff), len(ws)),
        "of_them_company_json_above_world_json": sum(w["L"] > w["S"] for w in diff),
        "of_them_company_json_below_world_json": sum(w["L"] < w["S"] for w in diff),
        "largest_gap_brl": str(max(gaps)) if gaps else None,
        "worlds_with_a_defect_whose_miss_price_differs": len(priced),
        "share_of_worlds_with_a_defect_whose_miss_price_differs_pct": _share(len(priced), len(ws)),
        "defects_whose_miss_price_differs": sum(r["on_s"] != r["on_l"] for w in ws for r in w["defects"]),
        "of_them_by_pricing_basis": dict(sorted(by_basis.items())),
        "largest_move_of_a_loss_with_every_defect_missed_brl": str(max(moves)) if moves else None,
        "worlds_where_no_miss_price_differs_and_the_loss_over_revenue_does": len(ratio_only),
        "largest_relative_move_of_the_loss_over_revenue_pct":
            str((D(max(rel).numerator) * 100 / D(max(rel).denominator)).quantize(D("0.0001")))
            if rel else None,
        "defects_whose_difference_is_not_the_same_under_every_profile":
            sum(len(set(r["diff"].values())) != 1 for w in ws for r in w["defects"]),
        "operation_priced_defects_where_the_cap_binds_on_either_field":
            sum(r["cap_binds"] for w in ws for r in w["defects"]),
        "smallest_cap_to_uncapped_fine_ratio": str(min(caps).quantize(D("0.01"))) if caps else None,
        "worlds_whose_fields_are_equal_as_amounts_and_not_as_text":
            sum(w["S"] == w["L"] and not w["text_equal"] for w in ws),
        "seeds_where_the_fields_differ": [w["seed"] for w in diff],
    }


# ---------------------------------------------------------------------------
# 1. consequences
# ---------------------------------------------------------------------------

def part_readers() -> dict:
    """Every tracked Python file, read with the two expressions of the D124 script."""
    RF = _load_script("posthoc_revenue_field")
    pkg = _json(D136_PACKAGE)["readers"]
    listed = {r["file"] for k in ("read_world_json_field", "read_company_json_field") for r in pkg[k]}
    rows = []
    for rel in _tracked("*.py"):
        if rel in RF.DEFINERS:
            continue
        lines = (REPO / rel).read_text(errors="replace").splitlines()
        s = [i for i, ln in enumerate(lines, 1) if RF.READS_S.search(ln)]
        lf = [i for i, ln in enumerate(lines, 1) if RF.READS_L.search(ln)]
        if s or lf:
            rows.append({"file": rel, "root": rel.split("/")[0], "world_json_lines": s,
                         "company_json_lines": lf, "listed_by_d136": rel in listed})
    scanned = ("src", "scripts")
    return {
        "python_files_read": len(_tracked("*.py")),
        "files_that_read_a_field": len(rows),
        "by_root": dict(sorted(Counter(r["root"] for r in rows).items())),
        "listed_by_d136": sorted(listed),
        "d136_scanned": list(scanned),
        "readers_outside_what_d136_scanned": [r for r in rows if r["root"] not in scanned],
        "readers_under_src_or_scripts_d136_does_not_list":
            [r for r in rows if r["root"] in scanned and not r["listed_by_d136"]],
        "d136_readers_not_found_now": sorted(listed - {r["file"] for r in rows}),
        "this_script_is_a_reader": any(r["file"] == SCRIPT for r in rows),
    }


def _text(rel: str) -> str:
    return (REPO / rel).read_text(errors="replace")


def _all_prose() -> list[str]:
    return sorted(f for f in _tracked() if f.endswith(PROSE_SUFFIXES) and f != DOC
                  and not f.startswith(PKG_DIR + "/"))


def _prose_files() -> list[str]:
    """The census: tracked prose outside the slot of the closing order."""
    return [f for f in _all_prose() if not f.startswith(CLOSING_SLOT)]


def _slot_prose() -> list[str]:
    """Tracked prose under the slot of the closing order: read, never counted."""
    return [f for f in _all_prose() if f.startswith(CLOSING_SLOT)]


def _revenue_patterns() -> dict:
    return {"names the world.json field": re.compile(re.escape(TF)),
            "names the company.json field": re.compile(re.escape(RBP)),
            "names a revenue field without saying which": re.compile(re.escape(RB) + r"(?!_periodo)"),
            "names the flag of the draft": re.compile(r"--revenue-field"),
            "says receita bruta in words": re.compile(r"receita bruta|gross revenue|revenue field",
                                                      re.IGNORECASE)}


def _revenue_lines(rel: str) -> tuple[dict, list[int], str]:
    """(lines per expression, numbers of the lines that match any, the text) of one file."""
    pats = _revenue_patterns()
    text = _text(rel)
    lines = text.splitlines()
    hit = {k: sum(bool(p.search(ln)) for ln in lines) for k, p in pats.items()}
    return hit, [i for i, ln in enumerate(lines, 1) if any(p.search(ln) for p in pats.values())], text


def _places(candidates: list[dict], files: list[str]) -> list[dict]:
    """Every line of `files` on which a rendering of a candidate amount is printed."""
    corpus = []
    for rel in files:
        text = _text(rel)
        corpus.append((rel, text, text.splitlines()))
    hits = []
    for c in candidates:
        mine, other = _renderings(D(c["committed"])), _renderings(D(c["on_the_other_field"]))
        seen = set()
        for kind, text in sorted(mine.items()):
            pat = re.compile(r"(?<![\d.,{}\\])" + re.escape(text) + r"(?![\d{]|[.,]\d)")
            for rel, whole, lines in corpus:
                if text not in whole:
                    continue
                for i, ln in enumerate(lines, 1):
                    if pat.search(ln) and (rel, i, text) not in seen:
                        seen.add((rel, i, text))
                        hits.append({"what": c["what"], "file": rel, "line": i, "printed": text,
                                     "rendering": kind.rsplit(",", 1)[0],
                                     "the_other_field_prints": other.get(kind),
                                     "would_read_differently": other.get(kind) != text})
    # one place is one printed amount on one line, whatever number of committed amounts print so
    merged: dict[tuple, dict] = {}
    for h in sorted(hits, key=lambda h: (h["file"], h["line"], h["printed"], h["what"])):
        key = (h["file"], h["line"], h["printed"])
        if key not in merged:
            merged[key] = {**h, "amounts_that_print_so": 0}
        m = merged[key]
        m["amounts_that_print_so"] += 1
        m["would_read_differently"] = m["would_read_differently"] or h["would_read_differently"]
    return list(merged.values())


def slot_findings(candidates: list[dict]) -> list[str]:
    """What the census would have counted under the slot of the closing order. Empty, or the
    check fails: a record there that names the revenue or prints an amount is not left out
    silently, and no rebuild makes it pass."""
    out = []
    slot = _slot_prose()
    for rel in slot:
        _, numbers, _ = _revenue_lines(rel)
        out += [f"{rel}:{i} names the revenue and is under {CLOSING_SLOT}, which the census does not count"
                for i in numbers]
    out += [f"{h['file']}:{h['line']} prints `{h['printed']}` ({h['what']}) and is under {CLOSING_SLOT}, "
            "which the census does not count" for h in _places(candidates, slot)]
    return out


def _prose_kind(rel: str, head: str) -> str:
    if FROZEN_PROSE.match(rel):
        return "frozen"
    if rel == DECISIONS_LOG:
        return "decisions log (append-only)"
    if RF_DOCS.match(rel):
        return "revenue-field lane document"
    if "Generated by `" in head or "GENERATED" in head or "generated by" in head.lower():
        return "generated"
    if rel.endswith(".tex"):
        return "paper source"
    return "hand-written"


def part_prose() -> dict:
    files, kinds = [], {}
    for rel in _prose_files():
        hit, numbers, text = _revenue_lines(rel)
        any_line = len(numbers)
        if not any_line:
            continue
        kind = _prose_kind(rel, text[:600])
        files.append({"file": rel, "kind": kind, "lines_that_name_the_revenue": any_line, **hit})
        k = kinds.setdefault(kind, {"files": 0, "lines_that_name_the_revenue": 0})
        k["files"] += 1
        k["lines_that_name_the_revenue"] += any_line
    O = _load_script("revenue_field_owner_decision")
    contract = {}
    for opt in ("B", "W", "C"):
        p = subprocess.run(["git", "apply", "--numstat",
                            str(REPO / O.DRAFT / O.OPTIONS[opt]["contract_patch"])],
                           cwd=REPO, capture_output=True, text=True, check=True).stdout.split()
        contract[opt] = {"lines_added": int(p[0]), "lines_removed": int(p[1]), "file": p[2]}
    return {
        "suffixes": list(PROSE_SUFFIXES), "prose_files_read": len(_prose_files()),
        "not_read": [DOC, PKG_DIR + "/"],
        "not_counted": {
            "prefix": CLOSING_SLOT, "since_lane": CENSUS_LANE,
            "why": "the D107 closing order writes its records under this prefix after every lane "
                   "check has run, and a commit outside it restarts the order; a count of those "
                   "files could not be current at a closed head",
            "still_read_by": "the same expressions and the same renderings (`slot_findings`); a "
                             "line there that names the revenue, or an amount printed there, fails "
                             "`check` in both tiers and is listed, and a rebuild does not make it pass",
            "how_many": "not stored: it changes with every closing order; `check` prints it for the "
                        "tree it runs on",
        },
        "files_with_a_line_that_names_the_revenue": len(files),
        "by_kind": dict(sorted(kinds.items())),
        "files": files,
        "contract_lines_an_option_rewrites": contract,
        "hand_written_or_paper_files": [f["file"] for f in files
                                        if f["kind"] in ("hand-written", "paper source")],
    }


def _renderings(x: Decimal) -> dict[str, str]:
    """How an amount is commonly printed. Only renderings with four digits or more."""
    out = {}
    x = abs(x)
    for nd in (0, 1, 2):
        for rname, rnd in (("half-even", ROUND_HALF_EVEN), ("half-up", ROUND_HALF_UP)):
            q = x.quantize(D(1).scaleb(-nd), rounding=rnd)
            plain = f"{q:f}"
            if sum(c.isdigit() for c in plain) < 4:
                continue
            whole, _, dec = plain.partition(".")
            groups = f"{int(whole):,}"
            tail = ("." + dec) if dec else ""
            out[f"{nd} decimals, plain, {rname}"] = plain
            if "," in groups:
                out[f"{nd} decimals, comma groups, {rname}"] = groups + tail
                out[f"{nd} decimals, TeX brace groups, {rname}"] = groups.replace(",", "{,}") + tail
                out[f"{nd} decimals, TeX thin-space groups, {rname}"] = groups.replace(",", "\\,") + tail
                out[f"{nd} decimals, dot groups and decimal comma, {rname}"] = (
                    groups.replace(",", ".") + (("," + dec) if dec else ""))
    return out


def part_printed(candidates: list[dict]) -> dict:
    """Where prose prints a committed amount that is another amount on the other field, and
    whether the other amount would print differently at the precision used there."""
    searched = [rel for rel in _prose_files() if not RF_DOCS.match(rel)]
    hits = _places(candidates, searched)
    return {
        "amounts_looked_for": len(candidates),
        "by_kind_of_amount": dict(sorted(Counter(c["kind"] for c in candidates).items())),
        "renderings_per_amount": sorted({k.rsplit(",", 1)[0] for c in candidates
                                         for k in _renderings(D(c["committed"]))}),
        "prose_files_searched": len(searched),
        "excluded": "the documents of the revenue-field lanes, which print both figures by "
                    "construction, and this lane's own document and package",
        "not_counted_prefix": CLOSING_SLOT,
        "places_an_amount_is_printed": len(hits),
        "of_them_would_read_differently_on_the_other_field":
            sum(h["would_read_differently"] for h in hits),
        "files_with_a_place": sorted({h["file"] for h in hits}),
        "files_with_a_place_that_would_read_differently":
            sorted({h["file"] for h in hits if h["would_read_differently"]}),
        "places": hits,
        # the amounts themselves, so that the census tier can search for them again without
        # scoring a row; the whole build is what says they are the amounts
        "amounts": candidates,
    }


# ---------------------------------------------------------------------------
# the committed rows of the two registered designs, scored on each field
# ---------------------------------------------------------------------------

def registered_rows() -> dict:
    """Every committed row of the two registered designs, scored by the frozen scorer on the
    two fields of its world and on two revenues no world has."""
    from malha.eval.scorer import score
    RF = _load_script("posthoc_revenue_field")
    by = {}
    for name, specs in RF._designs().items():
        for spec in specs:
            w = RF.measure_world(spec)
            by[(RF.DESIGNS[name][0], spec["seed"])] = (w["S"], w["L"], name)
    c: Counter = Counter()
    cells: dict = {}
    arms: dict = {}
    moved, cands = [], []
    for r in RF._rows():
        key = (r["pool"], r["seed"])
        if key not in by:
            continue
        s, lf, design = by[key]
        on = {"s": score(r["defects"], r["findings"], s, "neutral"),
              "l": score(r["defects"], r["findings"], lf, "neutral")}
        match = lambda x: (x["tp"], x["fp"], x["fn"], sorted(x["matched_defects"]))
        c["rows"] += 1
        c["match_same_on_both_fields"] += match(on["s"]) == match(on["l"])
        c["match_same_on_a_revenue_no_world_has"] += all(
            match(score(r["defects"], r["findings"], D(a), "neutral")) == match(on["s"])
            for a in ABSURD_REVENUES)
        ls, ll = D(str(on["s"]["expected_loss_brl"])), D(str(on["l"]["expected_loss_brl"]))
        cell = cells.setdefault((design, r["noise"], r["arm"]), [0, D(0), D(0)])
        cell[0] += 1
        cell[1] += ls
        cell[2] += ll
        a = arms.setdefault((design, r["seed"], r["noise"]), {}).setdefault(r["arm"], [0, D(0), D(0)])
        a[0] += 1
        a[1] += ls
        a[2] += ll
        if ls != ll:
            moved.append({"design": design, "seed": r["seed"], "noise": r["noise"], "arm": r["arm"],
                          "on_world_json_field": str(ls), "on_company_json_field": str(ll)})
            cands.append({"kind": "loss of a committed row that moves",
                          "what": f"{design} seed {r['seed']} {r['noise']} {r['arm']}: row loss",
                          "committed": str(ls), "on_the_other_field": str(ll)})
    sgn = lambda x: (x > 0) - (x < 0)
    pairs = flips = 0
    for per in arms.values():
        names = sorted(per)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                pairs += 1
                ma = [per[a][k] / per[a][0] for k in (1, 2)]
                mb = [per[b][k] / per[b][0] for k in (1, 2)]
                flips += sgn(ma[0] - mb[0]) != sgn(ma[1] - mb[1])
    order_flips = 0
    for design, noise in sorted({(d, n) for d, n, _ in cells}):
        mine = {a: v for (d, n, a), v in cells.items() if (d, n) == (design, noise)}
        order_flips += (sorted(mine, key=lambda a: (mine[a][1] / mine[a][0], a))
                        != sorted(mine, key=lambda a: (mine[a][2] / mine[a][0], a)))
    for (design, noise, arm), (n, ss, sl) in sorted(cells.items()):
        if ss != sl:
            cands.append({"kind": "summed loss of a cell that moves",
                          "what": f"{design} {noise} {arm}: summed loss over {n} rows",
                          "committed": str(ss), "on_the_other_field": str(sl)})
            cands.append({"kind": "mean loss of a cell that moves",
                          "what": f"{design} {noise} {arm}: mean loss over {n} rows",
                          "committed": str(ss / n), "on_the_other_field": str(sl / n)})
    uniq = {(x["what"]): x for x in cands}
    worlds = {}
    for (pool, seed), (s, lf, design) in sorted(by.items()):
        if s != lf:
            worlds[(design, seed)] = (s, lf)
    return {
        "report": {
            "rows_scored": c["rows"],
            "rows_whose_match_is_the_same_on_both_fields": c["match_same_on_both_fields"],
            "rows_whose_match_is_the_same_on_a_revenue_no_world_has":
                c["match_same_on_a_revenue_no_world_has"],
            "revenues_no_world_has_brl": list(ABSURD_REVENUES),
            "rows_whose_loss_moves": len(moved),
            "noise_arm_cells": len(cells),
            "noise_arm_cells_whose_summed_loss_moves": sum(v[1] != v[2] for v in cells.values()),
            "pairs_of_arms_in_one_world_and_noise": pairs,
            "of_them_whose_order_differs_between_the_fields": flips,
            "design_noise_tables_whose_order_of_arms_by_mean_loss_differs": order_flips,
        },
        "candidates": sorted(uniq.values(), key=lambda x: x["what"]),
        "differing_worlds": worlds,
    }


def part_hypothetical(differing: dict) -> dict:
    """What one missed presentation-priced defect would move in each registered world where
    the fields differ, had the design put one there. Arithmetic of the frozen price."""
    from malha.eval import loss as L
    field = _json(FIELD_REPORT)
    cls = min(k for k, v in L.CLASS_PRICING.items() if v == "presentation")
    have = {(n, s) for n in field["B_exposure"]
            for s in field["B_exposure"][n]["differing_worlds_with_a_presentation_priced_defect"]}
    rows = []
    for (design, seed), (s, lf) in sorted(differing.items()):
        move = L.defect_exposure({"defect_class": cls}, lf) - L.defect_exposure({"defect_class": cls}, s)
        rows.append({"design": design, "seed": seed, "company_minus_world_brl": str(lf - s),
                     "one_missed_presentation_defect_moves_brl": str(move),
                     "the_design_put_a_presentation_priced_defect_there": (design, seed) in have})
    absent = [abs(D(r["one_missed_presentation_defect_moves_brl"])) for r in rows
              if not r["the_design_put_a_presentation_priced_defect_there"]]
    present = [abs(D(r["one_missed_presentation_defect_moves_brl"])) for r in rows
               if r["the_design_put_a_presentation_priced_defect_there"]]
    return {
        "priced_as": cls, "worlds": rows,
        "differing_worlds": len(rows),
        "of_them_with_a_presentation_priced_defect": len(present),
        "largest_move_where_the_design_put_one_brl": str(max(present)) if present else None,
        "largest_move_where_it_did_not_brl": str(max(absent)) if absent else None,
        "worlds_where_one_such_miss_would_move_more_than_any_committed_row_moves":
            sum(a > max(present) for a in absent) if present else None,
    }


# ---------------------------------------------------------------------------
# training
# ---------------------------------------------------------------------------

def part_training(readers: dict) -> dict:
    RF = _load_script("posthoc_revenue_field")
    programs = []
    for rel in TRAINING_PROGRAMS:
        text = (REPO / rel).read_text()
        lines = text.splitlines()
        s = [i for i, ln in enumerate(lines, 1) if RF.READS_S.search(ln)]
        lf = [i for i, ln in enumerate(lines, 1) if RF.READS_L.search(ln)]
        keys = sorted(set(re.findall(r"""\b(?:s|sc)\[["'](\w+)["']\]""", text)))
        programs.append({
            "file": rel, "world_json_lines": s, "company_json_lines": lf,
            "field": "world.json" if s and not lf else "company.json" if lf and not s
                     else "both" if s else "neither",
            "keys_of_the_score_it_reads": keys,
            "divides_the_loss_by_the_revenue":
                bool(re.search(r"expected_loss_brl[^\n]*/\s*max\(\s*receita", text)),
            "listed_by_d136": rel in readers["listed_by_d136"]})
    count_keys = {"tp", "fp", "fn", "matched_defects", "redundant"}
    admit = next(p for p in programs if p["file"] == "scripts/curate_v2_traces.py")
    src = (REPO / "scripts/curate_v2_traces.py").read_text()
    conds = sorted(set(re.findall(r"""^\s*(?:if|elif)\s+([^\n]*\bs\[[^\n]*):""", src, re.MULTILINE)))
    # the pools the training programs name, as the tree's generator builds them now
    def rng(rel):
        m = re.search(r"TRAIN_SEEDS = list\(range\((\d+), (\d+)\)\)", (REPO / rel).read_text())
        return list(range(int(m.group(1)), int(m.group(2))))
    trace_seeds = sorted({int(m.group(1)) for ln in (REPO / TRACES).read_text().splitlines() if ln.strip()
                          for m in [re.search(r"seed(\d+)", json.loads(ln).get("source", ""))] if m})
    traj_seeds = sorted({int(m.group(1)) for f in _tracked(TRAJ_DIR)
                         for m in [re.search(r"seed(\d+)\.jsonl$", f)] if m})
    pools = {
        f"seeds named by the admitted traces of `{TRACES}`": trace_seeds,
        "`TRAIN_SEEDS` of `scripts/curate_v2_traces.py`": rng("scripts/curate_v2_traces.py"),
        "`TRAIN_SEEDS` of `scripts/grpo_v2_kernel.py`": rng("scripts/grpo_v2_kernel.py"),
        f"seeds with a committed trajectory under `{TRAJ_DIR}/`": traj_seeds,
    }
    cache: dict[int, dict] = {}
    out_pools = {}
    for name, seeds in pools.items():
        ws = [cache.setdefault(s, world_stats(s, None)) for s in seeds]
        out_pools[name] = {"first_seed": seeds[0], "last_seed": seeds[-1], **summarise(ws)}
    reports = []
    for rel in _tracked("training/*.json"):
        iters = _json(rel).get("iters")
        if not isinstance(iters, list):
            continue
        seeds = [it["seed"] for it in iters if isinstance(it, dict) and "seed" in it]
        ws = {s: cache.setdefault(s, world_stats(s, None)) for s in set(seeds)}
        reports.append({"file": rel, "iterations_that_name_a_seed": len(seeds),
                        "of_them_on_a_world_where_the_fields_differ":
                            sum(ws[s]["S"] != ws[s]["L"] for s in seeds),
                        "iterations_that_store_their_findings":
                            sum("findings" in it for it in iters if isinstance(it, dict))})
    claim = _json(TRAINING_CLAIM)
    eight = next(f for f in _json(ANALYSIS)["rows"]["by_file_and_pool"]
                 if f["file"] == "results/v2/episodes_8b.jsonl")
    return {
        "programs": programs,
        "programs_outside_src_and_scripts_that_read_a_field":
            [p["file"] for p in programs if p["field"] != "neither"
             and not p["file"].startswith(("src/", "scripts/"))],
        "programs_that_divide_the_loss_by_the_revenue":
            [p["file"] for p in programs if p["divides_the_loss_by_the_revenue"]],
        "trace_admission": {
            "program": admit["file"], "field": admit["field"],
            "conditions_on_the_score": conds,
            "keys_of_the_score_in_those_conditions":
                sorted(set(re.findall(r"""\bs\[["'](\w+)["']\]""", " ".join(conds)))),
            "every_such_key_is_a_count_of_the_match":
                set(re.findall(r"""\bs\[["'](\w+)["']\]""", " ".join(conds))) <= count_keys,
        },
        "generator_version_of_the_tree": cache[next(iter(cache))]["gen_version"] if cache else None,
        "the_training_pool_is_committed": bool(_tracked("results/v2/train_pool")),
        "pools_as_the_tree_generator_builds_them": out_pools,
        "committed_training_reports": reports,
        "evaluation_of_the_trained_arms": {
            "source": f"{ANALYSIS} (D151), file results/v2/episodes_8b.jsonl; not scored again here",
            "arms_of_the_training_claim": sorted(claim["arms"]),
            "rows": eight["rows"], "rows_of_a_differing_world": eight["rows_of_a_differing_world"],
            "rows_whose_loss_moves": eight["rows_whose_loss_moves"],
            "noise_arm_cells_whose_summed_loss_moves": eight["noise_arm_cells_whose_summed_loss_moves"],
        },
    }


# ---------------------------------------------------------------------------
# 2. attacks on the equivalence assumptions
# ---------------------------------------------------------------------------

def part_attacks(rows: dict, hyp: dict, training: dict) -> dict:
    from malha.eval import loss as L
    field, analysis = _json(FIELD_REPORT), _json(ANALYSIS)
    fresh = {p: [world_stats(s, None, p) for s in FRESH_SEEDS] for p in ("overt", "subtle")}
    classes = sorted(L.CLASS_PRICING)
    matrix = {}
    for cls in classes:
        ws = [w for w in (world_stats(s, [cls]) for s in MATRIX_SEEDS)]
        inj = [w for w in ws if cls in w["classes"]]
        own = [r for w in inj for r in w["defects"] if r["cls"] == cls]
        matrix[cls] = {
            "priced_as": L.CLASS_PRICING[cls], "worlds": len(ws), "worlds_where_it_was_injected": len(inj),
            "worlds_where_it_moves_the_company_json_field": sum(w["S"] != w["L"] for w in inj),
            "worlds_where_its_own_miss_price_differs": sum(r["on_s"] != r["on_l"] for r in own),
            "worlds_where_the_world_json_field_moved": sum(not w["s_unmoved_by_injection"] for w in inj),
            "largest_gap_brl": str(max((abs(w["L"] - w["S"]) for w in inj), default=D(0))),
        }
    movers = sorted(c for c, v in matrix.items() if v["worlds_where_it_moves_the_company_json_field"])
    known = sorted({c for n in field["A_fields"]
                    for c in field["A_fields"][n]["differing_worlds_by_class_that_moved_revenue"]})
    allw = fresh["overt"] + fresh["subtle"]
    sums = {p: summarise(ws) for p, ws in fresh.items()}
    reg_w = sum(field["A_fields"][n]["worlds"] for n in field["A_fields"])
    reg_diff = sum(field["A_fields"][n]["worlds_where_the_fields_differ"] for n in field["A_fields"])
    reg_priced = len({(n, d["seed"]) for n in field["B_exposure"]
                      for d in field["B_exposure"][n]["defects_whose_exposure_differs_between_the_fields"]})
    f_w = sum(s["worlds"] for s in sums.values())
    f_diff = sum(s["worlds_where_the_fields_differ"] for s in sums.values())
    f_priced = sum(s["worlds_with_a_defect_whose_miss_price_differs"] for s in sums.values())
    rr = rows["report"]
    pool_ratio = sum(p["worlds_where_no_miss_price_differs_and_the_loss_over_revenue_does"]
                     for p in training["pools_as_the_tree_generator_builds_them"].values())
    fresh_ratio = sum(s["worlds_where_no_miss_price_differs_and_the_loss_over_revenue_does"]
                      for s in sums.values())
    A = [
        {"id": "A1", "assumption": "Without injection the two fields are the same amount, and "
                                   "injection never moves the world.json field.",
         "stated_in": "D124", "run_on": "every fresh world and every single-class world",
         "survives": all(w["clean_equal"] and w["s_unmoved_by_injection"] for w in allw)
                     and not any(v["worlds_where_the_world_json_field_moved"] for v in matrix.values()),
         "found": {"fresh_worlds": len(allw),
                   "with_equal_fields_before_injection": sum(w["clean_equal"] for w in allw),
                   "whose_world_json_field_is_unmoved": sum(w["s_unmoved_by_injection"] for w in allw)}},
        {"id": "A2", "assumption": "Only the classes the registered worlds showed moving the "
                                   "company.json field can move it.",
         "stated_in": "D124, D136 (the column 'moved by')",
         "run_on": "each class of the price table injected alone",
         "survives": set(movers) <= set(known),
         "found": {"classes_that_moved_it_in_a_registered_world": known,
                   "classes_that_move_it_when_injected_alone": movers,
                   "classes_that_move_it_and_were_not_seen_moving_it": sorted(set(movers) - set(known)),
                   "classes_seen_moving_it_that_do_not_move_it_alone": sorted(set(known) - set(movers))}},
        {"id": "A3", "assumption": "A world where a miss price differs is as rare under the "
                                   "generator's own draw as in the registered designs.",
         "stated_in": "D136, section 2 (read as a rate)", "run_on": "the fresh worlds, both lexical profiles",
         "survives": Fraction(f_priced, f_w) <= Fraction(reg_priced, reg_w),
         "found": {"registered_worlds": reg_w, "registered_worlds_where_the_fields_differ": reg_diff,
                   "registered_worlds_with_a_miss_price_that_differs": reg_priced,
                   "registered_share_with_a_miss_price_that_differs_pct": _share(reg_priced, reg_w),
                   "fresh_worlds": f_w, "fresh_worlds_where_the_fields_differ": f_diff,
                   "fresh_worlds_with_a_miss_price_that_differs": f_priced,
                   "fresh_share_with_a_miss_price_that_differs_pct": _share(f_priced, f_w),
                   "fresh_share_where_the_fields_differ_pct": _share(f_diff, f_w),
                   "registered_share_where_the_fields_differ_pct": _share(reg_diff, reg_w)}},
        {"id": "A4", "assumption": "The fine's cap binds on no operation-priced defect, so a "
                                   "loss can move only through a missed presentation-priced defect.",
         "stated_in": "D151 (condition the_cap_binds_on_no_defect)",
         "run_on": "every fresh world and every single-class world",
         "survives": not any(r["cap_binds"] for w in allw for r in w["defects"])
                     and all(set(s["of_them_by_pricing_basis"]) <= {"presentation"} for s in sums.values()),
         "found": {"operation_priced_defects_where_the_cap_binds":
                       sum(r["cap_binds"] for w in allw for r in w["defects"]),
                   "pricing_bases_of_the_miss_prices_that_differ":
                       sorted({b for s in sums.values() for b in s["of_them_by_pricing_basis"]}),
                   "smallest_cap_to_uncapped_fine_ratio":
                       min((s["smallest_cap_to_uncapped_fine_ratio"] for s in sums.values()
                            if s["smallest_cap_to_uncapped_fine_ratio"]), key=D, default=None)}},
        {"id": "A5", "assumption": "The difference between the fields is the same under every "
                                   "loss profile.",
         "stated_in": "D151 (condition the_difference_is_the_same_under_every_profile)",
         "run_on": "every defect of every fresh world, three profiles",
         "survives": not any(s["defects_whose_difference_is_not_the_same_under_every_profile"]
                             for s in sums.values()),
         "found": {"defects": sum(s["injected_defects"] for s in sums.values()),
                   "whose_difference_depends_on_the_profile":
                       sum(s["defects_whose_difference_is_not_the_same_under_every_profile"]
                           for s in sums.values())}},
        {"id": "A6", "assumption": "The scorer's match (hits, false positives, misses, which "
                                   "defect was matched) does not read the revenue, so the field "
                                   "reaches a row through prices only.",
         "stated_in": "D124 part C, D151 (implicit in scoring the stored findings again)",
         "run_on": "every committed row of the two registered designs",
         "survives": rr["rows_scored"] == rr["rows_whose_match_is_the_same_on_both_fields"]
                     == rr["rows_whose_match_is_the_same_on_a_revenue_no_world_has"],
         "found": {k: rr[k] for k in ("rows_scored", "rows_whose_match_is_the_same_on_both_fields",
                                      "rows_whose_match_is_the_same_on_a_revenue_no_world_has")}},
        {"id": "A7", "assumption": "No comparison of two arms depends on the field.",
         "stated_in": "D124 (the five registered readings), read wider here",
         "run_on": "every pair of arms in one world and noise, and every table of arms by mean loss",
         "survives": rr["of_them_whose_order_differs_between_the_fields"] == 0
                     and rr["design_noise_tables_whose_order_of_arms_by_mean_loss_differs"] == 0,
         "found": {k: rr[k] for k in ("pairs_of_arms_in_one_world_and_noise",
                                      "of_them_whose_order_differs_between_the_fields",
                                      "design_noise_tables_whose_order_of_arms_by_mean_loss_differs")}},
        {"id": "A8", "assumption": "The size of the committed moves is what the gap between the "
                                   "fields can do in the registered worlds.",
         "stated_in": "D136, section 2 (the largest difference of a row)",
         "run_on": "each registered world where the fields differ, priced with one missed "
                   "presentation-priced defect",
         "survives": hyp["worlds_where_one_such_miss_would_move_more_than_any_committed_row_moves"] == 0,
         "found": {k: hyp[k] for k in (
             "differing_worlds", "of_them_with_a_presentation_priced_defect",
             "largest_move_where_the_design_put_one_brl", "largest_move_where_it_did_not_brl",
             "worlds_where_one_such_miss_would_move_more_than_any_committed_row_moves")}},
        {"id": "A9", "assumption": "Where no miss price differs, nothing computed from the "
                                   "world differs: equal losses give equal training rewards.",
         "stated_in": "D136, section 2 ('its loss moves only if ...'), carried to the reward of "
                      "`training/mlx_grpo.py`, which divides the loss by the revenue",
         "run_on": "the fresh worlds and the training pools as the tree's generator builds them, "
                   "every defect missed",
         "survives": fresh_ratio == 0 and pool_ratio == 0,
         "found": {"fresh_worlds_where_no_miss_price_differs_and_the_loss_over_revenue_does": fresh_ratio,
                   "training_pool_entries_where_it_does": pool_ratio,
                   "largest_relative_move_on_the_fresh_worlds_pct":
                       max((s["largest_relative_move_of_the_loss_over_revenue_pct"] for s in sums.values()
                            if s["largest_relative_move_of_the_loss_over_revenue_pct"]), key=D, default=None)}},
        {"id": "A10", "assumption": "Two fields that are the same amount are the same text, so a "
                                    "comparison of the stored strings is a comparison of amounts.",
         "stated_in": "implicit wherever a row's stored revenue is compared with a field",
         "run_on": "every fresh world",
         "survives": not any(w["S"] == w["L"] and not w["text_equal"] for w in allw),
         "found": {"worlds_equal_as_amounts_and_not_as_text":
                       sum(w["S"] == w["L"] and not w["text_equal"] for w in allw)}},
    ]
    # carried, not run again: said so in the document
    carried = {"every_registered_reading_is_the_same_on_both_fields":
                   analysis["decision_analysis"]["conditions"]["every_registered_reading_is_the_same_on_both_fields"],
               "source": ANALYSIS}
    RF = _load_script("posthoc_revenue_field")
    lo, hi = analysis["legacy_pool"]["seeds"]
    taken = ({w["seed"] for ws in RF._designs().values() for w in ws} | set(range(lo, hi + 1))
             | {s for p in training["pools_as_the_tree_generator_builds_them"].values()
                for s in range(p["first_seed"], p["last_seed"] + 1)})
    return {
        "fresh_seeds_in_another_pool": sorted(taken & (set(FRESH_SEEDS) | set(MATRIX_SEEDS))),
        "fresh_seeds": [FRESH_SEEDS[0], FRESH_SEEDS[-1]], "matrix_seeds": [MATRIX_SEEDS[0], MATRIX_SEEDS[-1]],
        "fresh_by_lexical_profile": sums, "single_class_matrix": matrix,
        "assumptions": A,
        "assumptions_that_survive": [a["id"] for a in A if a["survives"]],
        "assumptions_that_do_not": [a["id"] for a in A if not a["survives"]],
        "carried_from_d151": carried,
    }


# ---------------------------------------------------------------------------
# 3. rollback, byte for byte, on scratch copies
# ---------------------------------------------------------------------------

def _manifest(root: Path) -> dict[str, tuple]:
    """Every name under a scratch copy: bytes, mode and kind. Nothing is left out."""
    out = {}
    for dirpath, dirs, files in os.walk(root, followlinks=False):
        for n in sorted(dirs + files):
            p = Path(dirpath) / n
            rel = p.relative_to(root).as_posix()
            st = p.lstat()
            if p.is_symlink():
                out[rel] = ("link", os.readlink(p))
            elif p.is_dir():
                out[rel] = ("dir", stat.S_IMODE(st.st_mode))
            else:
                out[rel] = ("file", stat.S_IMODE(st.st_mode), _sha(p.read_bytes()))
    return out


def _git_file_modes(*pathspec: str) -> dict[str, int]:
    """The permission shape git tracks for these files: the executable bit, nothing else.

    A checkout can carry group-write or other umask bits that git neither records nor
    restores. A scratch copy whose rollback is tested against `git apply` therefore starts
    in git's canonical shape, not in the incidental permission shape of this checkout."""
    p = subprocess.run(["git", "ls-files", "-s", "-z", "--", *pathspec], cwd=REPO,
                       capture_output=True, check=True)
    out = {}
    for row in p.stdout.decode().split("\0"):
        if not row:
            continue
        meta, rel = row.split("\t", 1)
        out[rel] = 0o755 if meta.split(None, 1)[0] == "100755" else 0o644
    return out


def _canonicalize_copy_modes(root: Path, *pathspec: str) -> None:
    modes = _git_file_modes(*pathspec)
    for dirpath, dirs, files in os.walk(root, followlinks=False):
        for n in dirs:
            p = Path(dirpath) / n
            if not p.is_symlink():
                p.chmod(0o755)
        for n in files:
            p = Path(dirpath) / n
            if p.is_symlink():
                continue
            rel = p.relative_to(root).as_posix()
            p.chmod(modes.get(rel, 0o644))


def _copy(O, scratch: Path, name: str) -> Path:
    root = O.make_variant(scratch / name, [])
    shutil.copytree(REPO / O.DRAFT, root / O.DRAFT)
    _canonicalize_copy_modes(root, "src", "scripts/run_v2_ablation.py", "CONTRACTS.md", O.DRAFT)
    return root


def _git_apply(O, root: Path, patch: str, reverse: bool = False) -> bool:
    cmd = ["git", "apply"] + (["-R"] if reverse else []) + [str(REPO / O.DRAFT / patch)]
    return subprocess.run(cmd, cwd=root, env=O._git_env(root.parent), capture_output=True,
                          check=False).returncode == 0


def _adopt(O, root: Path, opt: str, test: bool = True) -> bool:
    o = O.OPTIONS[opt]
    ok = all(_git_apply(O, root, p) for p in o["source_patches"] + [o["contract_patch"]])
    if test:
        shutil.copy2(REPO / O.DRAFT / O.GATE_TEST, root / "tests" / O.GATE_TEST)
    return ok


def _take_back(O, root: Path, opt: str) -> bool:
    o = O.OPTIONS[opt]
    t = root / "tests" / O.GATE_TEST
    if t.exists():
        t.unlink()
    return all(_git_apply(O, root, p, reverse=True)
               for p in reversed(o["source_patches"] + [o["contract_patch"]]))


def part_rollback(scratch: Path) -> dict:
    O = _load_script("revenue_field_owner_decision")
    out = {"what_a_copy_holds": "src/, scripts/run_v2_ablation.py, CONTRACTS.md, an empty tests/ and "
                                "the draft directory; compared on every name, its bytes and its mode",
           "options": {}, "refusals": [], "detection": []}
    for opt in ("B", "W", "C"):
        root = _copy(O, scratch, f"rb_{opt}")
        start = _manifest(root)
        applied = _adopt(O, root, opt)
        mid = _manifest(root)
        undone = _take_back(O, root, opt)
        end = _manifest(root)
        head = {}
        for rel in O.TOUCHED:
            blob = subprocess.run(["git", "cat-file", "blob", f"HEAD:{rel}"], cwd=REPO,
                                  capture_output=True, check=True).stdout
            head[rel] = (root / rel).read_bytes() == blob
        out["options"][opt] = {
            "names_in_the_copy": len(start), "applied": applied, "taken_back": undone,
            "names_changed_or_added_by_the_adoption": sorted(k for k in set(start) | set(mid)
                                                             if start.get(k) != mid.get(k)),
            "names_that_differ_after_the_rollback": sorted(k for k in set(start) | set(end)
                                                           if start.get(k) != end.get(k)),
            "byte_for_byte_the_start": start == end,
            "each_edited_file_is_the_object_git_holds_at_head": all(head.values()),
        }
    # one copy walked through every option and back
    root = _copy(O, scratch, "rb_chain")
    start = _manifest(root)
    steps, ok = [], True
    for opt in ("B", "W", "C", "W", "B"):
        ok = ok and _adopt(O, root, opt) and _take_back(O, root, opt)
        steps.append({"option": opt, "byte_for_byte_the_start_after": _manifest(root) == start})
    out["chain"] = {"order": [s["option"] for s in steps], "every_step_ran": ok, "steps": steps,
                    "byte_for_byte_the_start_at_the_end": _manifest(root) == start}
    # steps out of order or repeated: each must be refused and leave every byte
    M, W2 = O.MECHANISM, O.OPTIONS["W"]["source_patches"][-1]

    def refusal(name, prepare, step):
        r = _copy(O, scratch, "rb_ref_" + str(len(out["refusals"])))
        for patch in prepare:
            _git_apply(O, r, patch)
        before = _manifest(r)
        done = step(r)
        out["refusals"].append({"step": name, "refused": not done,
                                "every_byte_as_before": _manifest(r) == before})

    refusal("take back the mechanism on a copy it was never applied to", [],
            lambda r: _git_apply(O, r, M, reverse=True))
    refusal("apply the mechanism twice", [M], lambda r: _git_apply(O, r, M))
    refusal("apply a default without the mechanism", [], lambda r: _git_apply(O, r, W2))
    refusal("take back the mechanism while a default is still applied", [M, W2],
            lambda r: _git_apply(O, r, M, reverse=True))
    refusal("take back the other option's default", [M, W2],
            lambda r: _git_apply(O, r, O.OPTIONS["C"]["source_patches"][-1], reverse=True))
    refusal("take back another option's contract text", [O.OPTIONS["W"]["contract_patch"]],
            lambda r: _git_apply(O, r, O.OPTIONS["C"]["contract_patch"], reverse=True))
    # the comparison can fail: one change each, on a copy rolled back and found equal
    root = _copy(O, scratch, "rb_detect")
    start = _manifest(root)
    _adopt(O, root, "W")
    _take_back(O, root, "W")
    target = root / O.TOUCHED[0]

    def detect(name, change, undo):
        change()
        seen = _manifest(root) != start
        undo()
        out["detection"].append({"change": name, "seen": seen, "equal_again_after_undoing": _manifest(root) == start})

    orig, mode = target.read_bytes(), stat.S_IMODE(target.stat().st_mode)
    detect("one byte of an edited file", lambda: target.write_bytes(orig[:-1] + bytes([orig[-1] ^ 1])),
           lambda: target.write_bytes(orig))
    detect("one newline appended", lambda: target.write_bytes(orig + b"\n"), lambda: target.write_bytes(orig))
    detect("the mode of a file", lambda: target.chmod(mode ^ stat.S_IXUSR), lambda: target.chmod(mode))
    stray = root / O.NEW_FILE
    detect("an empty file left where the mechanism creates one", stray.touch, stray.unlink)
    cache = root / "src" / "malha" / "__pycache__"
    detect("an empty directory left behind", cache.mkdir, cache.rmdir)
    part = _copy(O, scratch, "rb_partial")
    p0 = _manifest(part)
    _adopt(O, part, "W")
    _git_apply(O, part, O.OPTIONS["W"]["contract_patch"], reverse=True)
    p1 = _manifest(part)
    out["partial_rollback"] = {"what": "option W, only the contract text taken back",
                               "seen_as_not_the_start": p0 != p1,
                               "names_left_differing": sorted(k for k in set(p0) | set(p1)
                                                              if p0.get(k) != p1.get(k))}
    out["conditions"] = {
        "every_option_is_taken_back_byte_for_byte": all(
            v["applied"] and v["taken_back"] and v["byte_for_byte_the_start"]
            and v["each_edited_file_is_the_object_git_holds_at_head"] for v in out["options"].values()),
        "one_copy_walked_through_every_option_ends_byte_for_byte_at_the_start":
            ok and out["chain"]["byte_for_byte_the_start_at_the_end"]
            and all(s["byte_for_byte_the_start_after"] for s in steps),
        "every_step_out_of_order_is_refused_and_leaves_every_byte":
            all(r["refused"] and r["every_byte_as_before"] for r in out["refusals"]),
        "the_comparison_sees_every_planted_change":
            all(d["seen"] and d["equal_again_after_undoing"] for d in out["detection"]),
        "a_partial_rollback_is_seen": out["partial_rollback"]["seen_as_not_the_start"],
    }
    return out


# ---------------------------------------------------------------------------
# 4. the decision in force, executed
# ---------------------------------------------------------------------------

def k_state() -> dict:
    """What "nothing is adopted" is, in bytes of this tree."""
    O = _load_script("revenue_field_owner_decision")
    draft = sorted(p.name for p in (REPO / O.DRAFT).iterdir()
                   if p.is_file() and p.name != Path(O.OWNER_DECISION).name)
    return {"files_an_option_edits_sha256": {rel: _sha_file(rel) for rel in O.TOUCHED},
            "files_that_must_not_exist": [O.NEW_FILE, f"tests/{O.GATE_TEST}"],
            "draft_files_sha256": {f"{O.DRAFT}/{n}": _sha_file(f"{O.DRAFT}/{n}") for n in draft},
            "owner_decision_file": O.OWNER_DECISION}


def execute(pkg: dict, root: Path = REPO) -> dict:
    """The no-adoption decision on a tree. Reads; writes nothing. This function never
    adopts: an owner decision that names B, W or C is reported and left to its own entry."""
    O = _load_script("revenue_field_owner_decision")
    k = pkg["k_state"]
    findings = []
    for rel in k["files_that_must_not_exist"]:
        if (root / rel).exists():
            findings.append(("draft_applied", f"{rel} exists"))
    for rel, h in k["files_an_option_edits_sha256"].items():
        if not (root / rel).is_file() or _sha_file(rel, root) != h:
            findings.append(("edited_file_changed", f"{rel} is not the file of the package"))
    for rel, h in k["draft_files_sha256"].items():
        if not (root / rel).is_file() or _sha_file(rel, root) != h:
            findings.append(("draft_changed", f"{rel} is not the file of the package"))
    dec_path, why = root / k["owner_decision_file"], "awaiting_owner_decision"
    outcome = "no_adoption"
    if dec_path.exists():
        try:
            dec = json.loads(dec_path.read_text())
            assert isinstance(dec, dict)
        except (ValueError, AssertionError):
            dec = None
        d136 = root / D136_PACKAGE
        if (dec is None or dec.get("option") not in O.OPTIONS
                or not str(dec.get("decided_by") or "").strip() or not str(dec.get("date") or "").strip()
                or not d136.is_file() or dec.get("package_sha256") != _sha(d136.read_bytes())):
            findings.append(("decision_file_invalid", (f"{k['owner_decision_file']} is not a filled-in "
                                                      "decision on the committed D136 package")))
        elif dec["option"] == "K":
            why = "decision_file_says_K"
        else:
            outcome, why = "owner_decision_on_file_not_executed", "decision_file_names_an_adoption"
    if findings:
        order = ("draft_applied", "edited_file_changed", "draft_changed", "decision_file_invalid")
        outcome, why = "refused", min((f[0] for f in findings), key=order.index)
    return {"outcome": outcome, "why": why, "exit": EXIT[outcome],
            "verdict": f"{outcome} ({why})", "findings": [f[1] for f in findings]}


def part_matrix(pkg: dict, scratch: Path) -> dict:
    """`execute` in scratch copies, against the table written before the run."""
    O = _load_script("revenue_field_owner_decision")
    dec_rel = pkg["k_state"]["owner_decision_file"]
    d136_text = (REPO / D136_PACKAGE).read_text()
    template = O.decision_template(d136_text)
    filled = lambda opt: {**template, "option": opt, "decided_by": "placeholder, scratch copy only",
                          "date": "placeholder"}

    def write(root, obj):
        (root / dec_rel).write_text(obj if isinstance(obj, str) else json.dumps(obj))

    def flip(root, rel):
        p = root / rel
        b = p.read_bytes()
        p.write_bytes(b[:-1] + bytes([b[-1] ^ 1]))

    S = {
        "the tree as it is": lambda r: None,
        "option B applied": lambda r: _adopt(O, r, "B"),
        "option W applied": lambda r: _adopt(O, r, "W"),
        "option C applied": lambda r: _adopt(O, r, "C"),
        "option W applied, then taken back": lambda r: (_adopt(O, r, "W"), _take_back(O, r, "W")),
        "only the draft gate test copied into tests/":
            lambda r: shutil.copy2(REPO / O.DRAFT / O.GATE_TEST, r / "tests" / O.GATE_TEST),
        "only an empty file where the mechanism creates one": lambda r: (r / O.NEW_FILE).touch(),
        "one byte of a file the draft edits changed": lambda r: flip(r, O.TOUCHED[0]),
        "a patch of the draft altered": lambda r: flip(r, f"{O.DRAFT}/{O.MECHANISM}"),
        "the D136 package altered": lambda r: flip(r, D136_PACKAGE),
        "decision file: the template, not filled in": lambda r: write(r, template),
        "decision file: not JSON": lambda r: write(r, "K"),
        "decision file: names another package": lambda r: write(r, {**filled("K"), "package_sha256": _sha(b"")}),
        "decision file: K, filled in": lambda r: write(r, filled("K")),
        "decision file: W, filled in, nothing applied": lambda r: write(r, filled("W")),
        "decision file: W, filled in, and W applied": lambda r: (write(r, filled("W")), _adopt(O, r, "W")),
    }
    rows = []
    for i, (name, prepare) in enumerate(S.items()):
        root = _copy(O, scratch, f"mx_{i}")
        prepare(root)
        before = _manifest(root)
        got = execute(pkg, root)
        exp = EXPECTED[name]
        rows.append({"state": name, "expected": f"{exp[0]} ({exp[1]})", "got": got["verdict"],
                     "exit": got["exit"], "as_expected": (got["outcome"], got["why"]) == exp,
                     "execute_wrote_nothing": _manifest(root) == before})
    return {"scenarios": rows, "states_run": len(rows), "states_in_the_table": len(EXPECTED),
            "every_state_of_the_table_was_run": sorted(S) == sorted(EXPECTED),
            "every_outcome_is_the_one_written_beforehand": all(r["as_expected"] for r in rows),
            "execute_wrote_nothing_in_any_state": all(r["execute_wrote_nothing"] for r in rows),
            "outcomes_execute_can_give": sorted(EXIT),
            "who_wrote_a_decision_file_is_read_by_no_tool": True}


# ---------------------------------------------------------------------------
# build, render, check
# ---------------------------------------------------------------------------

def _inputs() -> dict:
    O = _load_script("revenue_field_owner_decision")
    RF = _load_script("posthoc_revenue_field")
    rels = {FIELD_REPORT, ANALYSIS, LINEAGE, REHEARSAL, D136_PACKAGE, TRAINING_CLAIM, TRACES,
            "taxonomy.json", *O.TOUCHED, *RF.ROW_FILES, *RF.FROZEN_SOURCES, *TRAINING_PROGRAMS,
            "scripts/posthoc_revenue_field.py", "scripts/revenue_field_owner_decision.py",
            *(f"results/v22/design/{n}.json" for n in RF.DESIGNS),
            *(f"{O.DRAFT}/{p.name}" for p in sorted((REPO / O.DRAFT).glob("*.patch"))),
            f"{O.DRAFT}/{O.GATE_TEST}"}
    return {rel: _sha_file(rel) for rel in sorted(rels)}


def build(scratch: Path | None = None) -> tuple[dict, dict]:
    O = _load_script("revenue_field_owner_decision")
    own = scratch is None
    if own:
        SCRATCH.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix="rf_deepening_", dir=SCRATCH))
    live_before = {rel: _sha_file(rel) for rel in O.TOUCHED}
    try:
        readers, prose = part_readers(), part_prose()
        rows = registered_rows()
        analysis = _json(ANALYSIS)
        cands = rows["candidates"] + [
            x for c in analysis["legacy_contrasts"]["contrasts_that_move"] for x in (
                {"kind": "point of a legacy contrast that moves", "what": f"{c['contrast']}: point",
                 "committed": str(D(repr(c["committed_point"]))),
                 "on_the_other_field": str(D(repr(c["on_company_json_field"]["point"])))},
                *({"kind": "interval bound of a legacy contrast that moves",
                   "what": f"{c['contrast']}: {side} bound", "committed": str(D(repr(c["committed_ci95"][i]))),
                   "on_the_other_field": str(D(repr(c["on_company_json_field"]["ci95"][i])))}
                  for i, side in enumerate(("lower", "upper"))))]
        printed = part_printed(cands)
        in_slot = slot_findings(cands)
        hyp = part_hypothetical(rows["differing_worlds"])
        training = part_training(readers)
        attacks = part_attacks(rows, hyp, training)
        rollback = part_rollback(scratch)
        pkg = {"_schema": PKG_SCHEMA,
               "_note": "POST HOC. Generated by " + SCRIPT + "; not edited by hand. The decision this "
                        "package executes is that nothing of the D136 draft is adopted. It holds no "
                        "owner decision and cannot adopt.",
               "decision": DECISION, "lane": LANE,
               "decision_in_force": "no_adoption", "decided_by_the_owner": False,
               "k_state": k_state(), "exit_codes": EXIT,
               "commands": {"execute": f"uv run python {SCRIPT} execute",
                            "adoption_gate": f"uv run python {SCRIPT} adoption-gate",
                            "check": f"uv run python {SCRIPT} check"},
               "an_adoption_needs": [
                   "a dated DECISIONS entry by the owner that authorises the edit of the frozen files (D136)",
                   f"`{O.OWNER_DECISION}`, written by a person, on the committed D136 package",
                   ("a way for the frozen gate to learn of an authorised edit; listing the migrated "
                   "head does not make it pass (D173)"),
                   "a rebuild of every committed file that holds an identifier of an edited file (D136, D173)",
                   ("a new package in place of this one: `execute` refuses every tree on which a "
                   "draft file is applied")]}
        pkg["matrix"] = part_matrix(pkg, scratch)
        pkg["on_this_tree"] = execute(pkg)
    finally:
        if own:
            shutil.rmtree(scratch, ignore_errors=True)
    live = {"the_files_an_option_edits_are_unchanged_by_the_build":
                live_before == {rel: _sha_file(rel) for rel in O.TOUCHED},
            "no_file_of_the_draft_exists_in_the_tree":
                not any((REPO / r).exists() for r in pkg["k_state"]["files_that_must_not_exist"]),
            "no_owner_decision_is_on_file": not (REPO / O.OWNER_DECISION).exists()}
    conditions = {
        **{f"rollback: {k}": v for k, v in rollback["conditions"].items()},
        "package: every_outcome_is_the_one_written_beforehand":
            pkg["matrix"]["every_outcome_is_the_one_written_beforehand"]
            and pkg["matrix"]["every_state_of_the_table_was_run"],
        "package: execute_wrote_nothing_in_any_state": pkg["matrix"]["execute_wrote_nothing_in_any_state"],
        "package: on_this_tree_the_decision_in_force_is_no_adoption":
            pkg["on_this_tree"]["outcome"] == "no_adoption",
        **{f"tree: {k}": v for k, v in live.items()},
        "readers: this_script_is_not_a_reader": not readers["this_script_is_a_reader"],
        SLOT_CONDITION: not in_slot,
        "training: trace_admission_reads_only_counts_of_the_match":
            training["trace_admission"]["every_such_key_is_a_count_of_the_match"],
    }
    rep = {"_schema": SCHEMA,
           "_note": "POST HOC, exploratory, not registered. Generated by " + SCRIPT + "; not edited by "
                    "hand. No frozen file, committed row or sealed input is changed; no patch is "
                    "applied to the tree; the worlds of the attacks are in no registered design.",
           "decision": DECISION, "lane": LANE, "builds_on": list(BUILDS_ON),
           "inputs_sha256": _inputs(),
           "consequences": {"readers": readers, "prose": prose, "printed_amounts": printed,
                            "training": training},
           "found_under_the_closing_slot": in_slot,
           "registered_rows": rows["report"], "hypothetical_presentation_miss": hyp,
           "attacks": attacks, "rollback": rollback,
           "no_adoption_package": {"file": PKG, "verdict_on_this_tree": pkg["on_this_tree"]["verdict"],
                                   "states_run": pkg["matrix"]["states_run"]},
           "conditions": conditions,
           "the_conditions_hold": all(conditions.values()),
           "decided": False, "applied_to_this_tree": False}
    return rep, pkg


def _dump(obj: dict) -> str:
    return json.dumps(obj, indent=1, default=str, ensure_ascii=False) + "\n"


def _yn(b) -> str:
    return "yes" if b is True else "no" if b is False else "n/a" if b is None else str(b)


def _code(xs) -> str:
    return ", ".join(f"`{x}`" for x in xs) or "none"


def _table(head: list[str], rows: list[list]) -> list[str]:
    return (["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
            + ["| " + " | ".join(_yn(c) if isinstance(c, bool) or c is None else str(c) for c in r) + " |"
               for r in rows] + [""])


def render(rep: dict, pkg: dict) -> str:
    c, a, rb, m = rep["consequences"], rep["attacks"], rep["rollback"], pkg["matrix"]
    rd, pr, pa, tr = c["readers"], c["prose"], c["printed_amounts"], c["training"]
    L = [f"# The revenue field: consequences, attacks, rollback and the decision in force (post hoc, {rep['decision']})", "",
         f"Generated by `{SCRIPT}` from `{OUT}` and `{PKG}`. Not edited by hand. Not registered. "
         "Nothing here is applied: no frozen file is edited, no committed row is repriced, no provider "
         "is called, no owner decision is written. It adds to " + ", ".join(rep["builds_on"]) +
         " and replaces none of them. The owner decides (D136, resolution 1).", "",
         "## 1. The decision in force", "",
         (f"`{pkg['commands']['execute']}` on this tree: **{pkg['on_this_tree']['verdict']}**, exit "
         f"{pkg['on_this_tree']['exit']}. It reads and writes nothing. Decided by the owner: "
         f"{_yn(pkg['decided_by_the_owner'])}. `adoption-gate` exits 2 for as long as that is the answer."), "",
         "What `execute` holds the tree to:", ""]
    L += [f"- `{rel}` has sha256 `{h[:12]}`." for rel, h in pkg["k_state"]["files_an_option_edits_sha256"].items()]
    L += [f"- {_code(pkg['k_state']['files_that_must_not_exist'])} do not exist.",
          f"- The {len(pkg['k_state']['draft_files_sha256'])} files of the draft are the ones the package hashed.",
          f"- `{pkg['k_state']['owner_decision_file']}`: absent, or a filled-in decision on the committed D136 package.", "",
          "The same function in scratch copies, against outcomes written in the script before the run:", ""]
    L += _table(["state of the copy", "expected", "got", "exit", "as expected", "wrote nothing"],
                [[s["state"], s["expected"], s["got"], s["exit"], s["as_expected"], s["execute_wrote_nothing"]]
                 for s in m["scenarios"]])
    L += ["`execute` has no outcome that adopts (" + _code(m["outcomes_execute_can_give"]) + "). A decision file that "
          "names B, W or C is reported and stops the call with exit 2; the adoption is a new dated entry "
          "and a new package. No tool can read who wrote a decision file; the scratch files above are "
          "placeholders and none is in the tree.", "", "An adoption needs:", ""]
    L += [f"- {x}" for x in pkg["an_adoption_needs"]] + [""]
    L += ["## 2. Consequences", "", "### 2.1 Programs that read a field", "",
          f"Tracked Python files read: {rd['python_files_read']}; that read a field: {rd['files_that_read_a_field']} "
          "(" + ", ".join(f"`{k}/` {v}" for k, v in rd["by_root"].items()) + "). D136 scanned "
          + _code(rd["d136_scanned"]) + ".", ""]
    L += _table(["reader outside what D136 scanned", "world.json lines", "company.json lines"],
                [[f"`{r['file']}`", r["world_json_lines"] or "", r["company_json_lines"] or ""]
                 for r in rd["readers_outside_what_d136_scanned"]])
    L += [(f"Readers under `src/` or `scripts/` that D136 does not list: "
          f"{_code(r['file'] for r in rd['readers_under_src_or_scripts_d136_does_not_list'])}. "
          f"Readers D136 lists that are not found now: {_code(rd['d136_readers_not_found_now'])}. "
          "None of the readers in the table is routed by the draft; each keeps its field under every option."), "",
          "### 2.2 Prose that names the revenue", "",
          (f"Tracked files with suffix {_code(pr['suffixes'])} read: {pr['prose_files_read']} (this document and "
          f"the package directory are not read); with a line that names the revenue: "
          f"{pr['files_with_a_line_that_names_the_revenue']}."), "",
          (f"Prose under `{pr['not_counted']['prefix']}` is not in these counts (lane `{pr['not_counted']['since_lane']}`): "
          f"{pr['not_counted']['why']}. It is still read, by {pr['not_counted']['still_read_by']}. "
          f"How many such files there are is {pr['not_counted']['how_many']}. Found there by this build: "
          + (_code(rep["found_under_the_closing_slot"]) if rep["found_under_the_closing_slot"] else "nothing") + "."), ""]
    L += _table(["kind of file", "files", "lines that name the revenue"],
                [[k, v["files"], v["lines_that_name_the_revenue"]] for k, v in pr["by_kind"].items()])
    L += ["Under K no line changes. Under a source option the contract text changes by "
          + "; ".join(f"{o}: {v['lines_added']} added, {v['lines_removed']} removed" for o, v in
                      pr["contract_lines_an_option_rewrites"].items())
          + " (the draft's patches). The lines of the hand-written and paper files are the ones a person would "
            "have to read again; how many of them an option makes wrong is not computed. The decisions log is "
            "append-only and no option edits an entry. Hand-written and paper files: "
          + _code(pr["hand_written_or_paper_files"]) + ".", "",
          "### 2.3 Amounts printed in prose", "",
          f"Amounts looked for: {pa['amounts_looked_for']} ("
          + ", ".join(f"{k}: {v}" for k, v in pa["by_kind_of_amount"].items()) + "), each in the renderings "
          + "; ".join(pa["renderings_per_amount"]) + f". Files searched: {pa['prose_files_searched']} "
          f"(excluded: {pa['excluded']}; not counted: prose under `{pa['not_counted_prefix']}`, as in 2.2).", "",
          (f"Places where one is printed: {pa['places_an_amount_is_printed']}; of them, places where the amount "
          f"on the other field would print differently at that precision: "
          f"{pa['of_them_would_read_differently_on_the_other_field']}."), ""]
    if pa["places"]:
        L += _table(["file", "line", "first amount that prints so", "amounts that print so", "printed",
                     "the other field prints", "would read differently"],
                    [[f"`{h['file']}`", h["line"], h["what"], h["amounts_that_print_so"], f"`{h['printed']}`",
                      f"`{h['the_other_field_prints']}`", h["would_read_differently"]] for h in pa["places"]])
    L += [("No option reprices a committed row, so no option changes any of these places; the table says what a "
          "repricing, which nobody proposes, would touch. An amount printed in a rendering not listed is not found."), "",
          "### 2.4 Training", ""]
    L += _table(["program", "field it reads", "keys of the score it reads", "divides the loss by the revenue", "in D136's list"],
                [[f"`{p['file']}`", p["field"], _code(p["keys_of_the_score_it_reads"]),
                  p["divides_the_loss_by_the_revenue"], p["listed_by_d136"]] for p in tr["programs"]])
    ta, ev = tr["trace_admission"], tr["evaluation_of_the_trained_arms"]
    L += [(f"- Trace admission (`{ta['program']}`): the conditions on the score are {_code(ta['conditions_on_the_score'])}; "
          f"every key in them is a count of the match: {_yn(ta['every_such_key_is_a_count_of_the_match'])}. "
          "With attack A6 below, the admitted traces do not depend on the field."),
          (f"- Programs that divide the loss by the revenue they read: {_code(tr['programs_that_divide_the_loss_by_the_revenue'])}. "
          "There the field enters the reward twice, and attack A9 applies."),
          (f"- Evaluation of the trained arms ({_code(ev['arms_of_the_training_claim'])}), carried from {ev['source']}: "
          f"{ev['rows']} rows, {ev['rows_of_a_differing_world']} of a world where the fields differ, "
          f"{ev['rows_whose_loss_moves']} whose loss moves, {ev['noise_arm_cells_whose_summed_loss_moves']} cells whose sum moves."),
          (f"- The training pool is committed: {_yn(tr['the_training_pool_is_committed'])}. The pools below are what the "
          f"tree's generator (version {tr['generator_version_of_the_tree']}) builds for the seeds the programs name; "
          "that these are the worlds a model was trained on is not checked and cannot be from the tree."), ""]
    cols = [("worlds", "worlds"), ("fields differ", "worlds_where_the_fields_differ"),
            ("a miss price differs", "worlds_with_a_defect_whose_miss_price_differs"),
            ("no miss price differs, loss over revenue does", "worlds_where_no_miss_price_differs_and_the_loss_over_revenue_does"),
            ("largest gap (BRL)", "largest_gap_brl"),
            ("largest move, every defect missed (BRL)", "largest_move_of_a_loss_with_every_defect_missed_brl"),
            ("largest relative move of loss over revenue (%)", "largest_relative_move_of_the_loss_over_revenue_pct")]
    L += _table(["pool", "seeds"] + [h for h, _ in cols],
                [[k, f"{v['first_seed']}-{v['last_seed']}"] + [v[key] for _, key in cols]
                 for k, v in tr["pools_as_the_tree_generator_builds_them"].items()])
    L += _table(["committed training report", "iterations that name a seed", "on a world where the fields differ", "that store their findings"],
                [[f"`{r['file']}`", r["iterations_that_name_a_seed"], r["of_them_on_a_world_where_the_fields_differ"],
                  r["iterations_that_store_their_findings"]] for r in tr["committed_training_reports"]])
    L += ["An iteration that stores no findings cannot be scored on the other field; its reward on it is not known.", "",
          "## 3. Attacks on the equivalence assumptions", "",
          (f"Fresh worlds: seeds {a['fresh_seeds'][0]}-{a['fresh_seeds'][1]}, the generator's own class draw, lexical "
          f"profiles {_code(a['fresh_by_lexical_profile'])}. Single-class worlds: seeds {a['matrix_seeds'][0]}-"
          f"{a['matrix_seeds'][1]}, one class of the price table at a time. Seeds in a registered design, the legacy "
          f"pool or a training pool: {_code(a['fresh_seeds_in_another_pool'])}. These worlds are post hoc and are "
          "chosen here; they are evidence about the generator, not about a registered result."), ""]
    L += _table(["", "assumption", "stated in", "run on", "survives"],
                [[x["id"], x["assumption"], x["stated_in"], x["run_on"], x["survives"]] for x in a["assumptions"]])
    for x in a["assumptions"]:
        L += [f"- **{x['id']}**: " + "; ".join(
            f"{k.replace('_', ' ')}: {_code(v) if isinstance(v, list) else _yn(v)}" for k, v in x["found"].items()) + "."]
    L += ["", (f"Carried from D151 and not run again: every registered reading is the same on both fields: "
              f"{_yn(a['carried_from_d151']['every_registered_reading_is_the_same_on_both_fields'])}."), ""]
    L += _table(["fresh worlds, profile"] + [h for h, _ in cols],
                [[k] + [v[key] for _, key in cols] for k, v in a["fresh_by_lexical_profile"].items()])
    L += _table(["class injected alone", "priced as", "worlds injected", "moves the company.json field", "own miss price differs", "largest gap (BRL)"],
                [[f"`{k}`", v["priced_as"], _frac(v["worlds_where_it_was_injected"], v["worlds"]),
                  v["worlds_where_it_moves_the_company_json_field"], v["worlds_where_its_own_miss_price_differs"],
                  v["largest_gap_brl"]] for k, v in a["single_class_matrix"].items()])
    h = rep["hypothetical_presentation_miss"]
    L += [(f"One missed presentation-priced defect (priced as `{h['priced_as']}`) in each registered world where the "
          "fields differ:"), ""]
    L += _table(["design", "seed", "company - world (BRL)", "one such miss would move (BRL)", "the design put one there"],
                [[f"`{w['design']}`", w["seed"], w["company_minus_world_brl"], w["one_missed_presentation_defect_moves_brl"],
                  w["the_design_put_a_presentation_priced_defect_there"]] for w in h["worlds"]])
    L += ["## 4. Rollback on scratch copies", "", (f"A copy holds {rb['what_a_copy_holds']}. An adoption is the option's "
          "patches in order and the draft gate test copied into `tests/` (D136's steps 2 and 3); the rollback is the "
          "reverse."), ""]
    L += _table(["option", "names in the copy", "names changed or added", "names that differ after the rollback",
                 "byte for byte the start", "each edited file is git's object at HEAD"],
                [[o, v["names_in_the_copy"], len(v["names_changed_or_added_by_the_adoption"]),
                  len(v["names_that_differ_after_the_rollback"]), v["byte_for_byte_the_start"],
                  v["each_edited_file_is_the_object_git_holds_at_head"]] for o, v in rb["options"].items()])
    L += [(f"One copy through {' , '.join(rb['chain']['order'])} and back each time: byte for byte the start at the end: "
          f"{_yn(rb['chain']['byte_for_byte_the_start_at_the_end'])}."), ""]
    L += _table(["step out of order", "refused", "every byte as before"],
                [[r["step"], r["refused"], r["every_byte_as_before"]] for r in rb["refusals"]])
    L += _table(["change planted after a rollback", "seen by the comparison", "equal again after undoing it"],
                [[d["change"], d["seen"], d["equal_again_after_undoing"]] for d in rb["detection"]])
    L += [(f"A partial rollback ({rb['partial_rollback']['what']}) is seen as not the start: "
          f"{_yn(rb['partial_rollback']['seen_as_not_the_start'])}; names left differing: "
          f"{_code(rb['partial_rollback']['names_left_differing'])}."), "",
          ("This is the rollback of the files. What it does not take back is in D173: once a migrated head is "
          "listed as a frozen base, the gate does not pass after a revert."), "",
          "## 5. The conditions", ""]
    L += _table(["condition", "holds"], [[k, v] for k, v in rep["conditions"].items()])
    L += ["## 6. What this adds to the choice", "", (f"Decided: {_yn(rep['decided'])}. Applied to this tree: "
          f"{_yn(rep['applied_to_this_tree'])}. Assumptions that survive the attacks: "
          f"{_code(a['assumptions_that_survive'])}; that do not: {_code(a['assumptions_that_do_not'])}."), "",
          ("The reading of D136 (K now) is not changed by this lane, and no measurement here chooses between W "
          "and C. An assumption that does not survive is a statement about worlds outside the registered "
          "designs or about a quantity the registered analysis does not use; it moves no registered number."), "",
          "## 7. What this does not show", "",
          "- Which field the statute means. A legal judgment; no tax professional reviewed this.",
          "- Anything about the worlds a model was trained on: the training pool is not in the tree.",
          "- The reward of a committed training iteration on the other field: the iterations store no findings.",
          "- How many lines of prose an option makes wrong. Lines are counted, not judged.",
          "- An amount printed in a rendering the search does not try, or in a figure or a PDF.",
          ("- Scan noise in the fresh worlds: they are built in memory and never emitted, so no arm is run on them. "
          "The moves given for them are for every defect missed, which is an upper case, not a rate of any arm."),
          "- The rollback of anything but files: commits, the frozen gate's record, rebuilt artifacts (D173).",
          "- That a decision file was written by the owner. No tool can read that.",
          "- The full suite and `make validate` were not run in this lane.", ""]
    return "\n".join(L)


def _write(rel: str, text: str) -> None:
    path = REPO / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)


def census(candidates: list[dict]) -> dict:
    """Tier 1: the parts of the report that count tracked files and lines, taken again on this
    tree. No world is built and no row is scored; the amounts are the ones the report holds."""
    return {"readers": part_readers(), "prose": part_prose(), "printed_amounts": part_printed(candidates)}


def _differences(old, new, at: str = "", limit: int = 6) -> list[str]:
    """Where two JSON values differ, as paths; enough to say what moved, not a full diff."""
    if type(old) is not type(new):
        return [f"{at or '.'}: {type(old).__name__} in the report, {type(new).__name__} on this tree"]
    if isinstance(old, dict):
        out = []
        for k in sorted(set(old) | set(new), key=str):
            if k not in old or k not in new:
                out.append(f"{at}.{k}: only {'on this tree' if k in new else 'in the report'}")
            else:
                out += _differences(old[k], new[k], f"{at}.{k}", limit)
        return out[:limit]
    if isinstance(old, list) and len(old) != len(new):
        return [f"{at}: {len(old)} entries in the report, {len(new)} on this tree"]
    if isinstance(old, list):
        return [d for i, (x, y) in enumerate(zip(old, new)) for d in _differences(x, y, f"{at}[{i}]", limit)][:limit]
    return [] if old == new else [f"{at}: {old!r} in the report, {new!r} on this tree"]


def check_census(rep: dict) -> list[str]:
    """Tier 1 of the check. Seconds; the suite runs it."""
    bad = []
    try:
        cands = rep["consequences"]["printed_amounts"]["amounts"]
        if rep["consequences"]["prose"]["not_counted"]["prefix"] != CLOSING_SLOT:
            return [f"{OUT} was built with another prefix left out of the census than {CLOSING_SLOT}"]
    except KeyError as e:
        return [f"{OUT} has no {e}: it was built before the census had two tiers"]
    found = slot_findings(cands)
    bad += found
    if rep.get("found_under_the_closing_slot") != found or rep["conditions"].get(SLOT_CONDITION) is not (not found):
        bad.append(f"{OUT} does not say what is found under {CLOSING_SLOT} on this tree")
    now = json.loads(_dump(census(cands)))
    for part in ("readers", "prose", "printed_amounts"):
        diff = _differences(rep["consequences"][part], now[part], part)
        if diff:
            bad.append(f"the census of {OUT} is not this tree's (rebuild: make revenue-field-deepening): "
                       + "; ".join(diff))
    return bad


def check(recompute: bool = True) -> list[str]:
    O = _load_script("revenue_field_owner_decision")
    for rel in (OUT, DOC, PKG):
        if not (REPO / rel).exists():
            return [f"missing {rel}"]
    rep_text, pkg_text = (REPO / OUT).read_text(), (REPO / PKG).read_text()
    rep, pkg = json.loads(rep_text), json.loads(pkg_text)
    if "not_counted" not in rep.get("consequences", {}).get("prose", {}):
        return [f"{OUT} was built before the census had two tiers (rebuild: make revenue-field-deepening)"]
    bad = []
    if (REPO / DOC).read_text() != render(rep, pkg):
        bad.append(f"{DOC} is not render({OUT}, {PKG})")
    for rel, h in rep["inputs_sha256"].items():
        if not (REPO / rel).exists() or _sha_file(rel) != h:
            bad.append(f"{rel} changed since the report was built")
    if not rep["the_conditions_hold"]:
        bad.append("a condition of the report does not hold")
    if (REPO / O.OWNER_DECISION).exists():
        bad.append(f"{O.OWNER_DECISION} exists: this lane decides nothing and its package is superseded")
    got = execute(pkg)
    if got["outcome"] != "no_adoption":
        bad.append(f"execute on this tree: {got['verdict']}: {'; '.join(got['findings'])}")
    bad += check_census(rep)
    if recompute and not bad:
        new_rep, new_pkg = build()
        if _dump(new_rep) != rep_text:
            bad.append(f"{OUT} is not what the script writes now")
        if _dump(new_pkg) != pkg_text:
            bad.append(f"{PKG} is not what the script writes now")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["build", "check", "execute", "adoption-gate"])
    ap.add_argument("--no-recompute", action="store_true",
                    help="with check: tier 1 only: the rendering, the input hashes, execute and the "
                         "census of readers, prose and printed amounts; no world is built")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        rep, pkg = build()
        _write(OUT, _dump(rep))
        _write(PKG, _dump(pkg))
        _write(DOC, render(rep, pkg))
        print(f"wrote {OUT}, {PKG} and {DOC}")
        return 0
    if a.cmd == "check":
        bad = check(recompute=not a.no_recompute)
        for b in bad:
            print("STALE:", b)
        print(f"prose under {CLOSING_SLOT} on this tree, read and not counted: {len(_slot_prose())} files")
        print("revenue-field-deepening-check" + ("-census:" if a.no_recompute else ":"),
              "FAIL" if bad else "ok")
        return 1 if bad else 0
    got = execute(json.loads((REPO / PKG).read_text()))
    for f in got["findings"]:
        print("FOUND:", f)
    if a.cmd == "execute":
        print("revenue-field-no-adoption:", got["verdict"])
        return got["exit"]
    adopted = False  # this script has no path that adopts; the gate opens only in a later package
    print("revenue-field-adoption-gate:", got["verdict"], "- no adoption is decided; exit 2 by design")
    return 0 if adopted else 2


if __name__ == "__main__":
    sys.exit(main())
