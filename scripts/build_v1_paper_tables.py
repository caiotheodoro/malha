"""Re-derive the five v1 paper tables from their committed inputs.

The five files were written before the generated-table discipline existed and
therefore had no generator header and no copy under ``results/``.  This script
does not edit them in place: it writes byte-for-byte copies under
``results/v1/tables/`` and a derivation manifest.  ``--check`` fails if either
those copies or the paper files differ from a fresh derivation.

Derivations, deliberately narrow:

* ``headline.tex`` — means from the two committed v1 rollouts; paired percentile
  bootstrap over worlds for the two agent rows (seed 11, 10,000 resamples, the
  v1/v2 convention); the post-hoc union row is reconstructed episode by episode
  from the hydrogen rollout, the engine row and the frozen false-positive price.
  Its legacy interval is reproduced with bootstrap seed 42.  A hydrogen episode
  is accepted only in the two outcome states the table caption states (zero loss
  or unaudited loss); anything else is fatal rather than silently interpreted.
* ``regime.tex`` — the committed trajectory re-scoring artifact
  ``loss_profile_sensitivity.json``.
* ``slice.tex`` — ``class_slice.json`` for the agent rows and the committed
  hydrogen rollout for the exact engine reference row.
* ``qwen_eval.tex`` — ``qwen_eval_base_rows.json`` plus the unaudited exposure of
  the same locked worlds.  The SFT column uses D018's recorded zero-findings
  outcome: with zero findings there is no false-positive cost and the loss is
  exactly the unaudited exposure.  The D018 entry text, not the whole decision
  log, is hashed so later entries do not stale this derivation.
* ``taxonomy.tex`` — frozen ``taxonomy.json`` ordered for presentation, with the
  pricing basis read from the frozen loss module's ``CLASS_PRICING``.

No episode is run or rescored.  No frozen file is written.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import random
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "results"
PAPER_TABLES = REPO / "paper" / "tables"
OUT = RESULTS / "v1" / "tables"
MANIFEST = RESULTS / "v1" / "table_derivation.json"
H2 = RESULTS / "rollout_c2_h2_k3_30.json"
DS = RESULTS / "rollout_c2_ds_k3_30_merged.json"
REGIMES = RESULTS / "loss_profile_sensitivity.json"
CLASS_SLICE = RESULTS / "class_slice.json"
QWEN_BASE = RESULTS / "qwen_eval_base_rows.json"
DECISIONS = REPO / "docs" / "DECISIONS.md"
LOSS_PY = REPO / "src" / "malha" / "eval" / "loss.py"
TAXONOMY = REPO / "taxonomy.json"
BOOTSTRAP_SEED = 11
UNION_BOOTSTRAP_SEED = 42
N_RESAMPLES = 10_000
TABLE_NAMES = ["headline.tex", "regime.tex", "slice.tex", "qwen_eval.tex", "taxonomy.tex"]

TAXONOMY_GROUPS = [
    ["layout_violation", "control_total_forgery", "unbalanced_entry", "coa_referencial_gap",
     "j100_vs_i155_break", "duplicate_posting", "unrecorded_nfe", "nfe_value_mismatch",
     "apuracao_vs_dre", "participant_master_break", "sequence_gap"],
    ["cutoff_violation", "pis_cofins_ineligible_credit", "transitoria_parking",
     "expense_personal_mixed"],
    ["scan_personal_expense", "scan_cutoff_delivery", "scan_value_alteration",
     "scan_ineligible_credit_desc"],
]
PRICING_TEXT = {
    "presentation": "presentation",
    "operation": "operation",
    "operation_plus_autuacao": r"operation + autua\c{c}\~ao",
    "substantive": "substantive",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text())


def loss_module():
    spec = importlib.util.spec_from_file_location("malha_v1_loss_frozen", LOSS_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def q2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def tex_commas(s: str) -> str:
    return s.replace(",", "{,}")


def money(x: Decimal) -> str:
    x = q2(x)
    if x < 0:
        return r"$-$" + tex_commas(f"{-x:,.2f}")
    return tex_commas(f"{x:,.2f}")


def signed_money(x: Decimal) -> str:
    x = q2(x)
    if x < 0:
        return r"$-$" + tex_commas(f"{-x:,.2f}")
    return "+" + tex_commas(f"{x:,.2f}")


def ci(lo: Decimal, hi: Decimal) -> str:
    return f"[{signed_money(lo)}, {signed_money(hi)}]"


def esc(s: str) -> str:
    return s.replace("_", r"\_")


def rows_by_arm(payload: dict) -> dict[str, dict[int, Decimal]]:
    out: dict[str, dict[int, Decimal]] = {}
    for row in payload["rows"]:
        seed = int(row["world_id"].rsplit("-", 1)[1])
        out.setdefault(row["arm"], {})[seed] = Decimal(row["expected_loss_brl"])
    return out


def mean(vals) -> Decimal:
    vals = list(vals)
    return sum(vals) / len(vals)


def paired_bootstrap(a: dict[int, Decimal], b: dict[int, Decimal], seed: int) -> tuple[Decimal, Decimal, Decimal]:
    """Percentile paired bootstrap over shared worlds, the v1/v2 convention."""
    shared = sorted(set(a) & set(b))
    if len(shared) < 5:
        raise ValueError("paired bootstrap needs at least five shared worlds")
    rng = random.Random(seed)
    diffs = []
    for _ in range(N_RESAMPLES):
        idx = [rng.choice(shared) for _ in shared]
        diffs.append(float(sum(a[i] - b[i] for i in idx) / len(idx)))
    diffs.sort()
    point = sum(a[i] - b[i] for i in shared) / len(shared)
    return point, Decimal(str(diffs[250])), Decimal(str(diffs[9750]))


def headline() -> str:
    h = load_json(H2)
    d = load_json(DS)
    hb = rows_by_arm(h)
    db = rows_by_arm(d)
    for arm in ("malha_rules", "file_as_is", "flag_everything"):
        if hb[arm] != db[arm]:
            raise ValueError(f"the two v1 rollouts differ on scripted arm {arm}")

    rows = []
    rules_mean = mean(hb["malha_rules"].values())
    for arm, label in (("flag_everything", r"\texttt{flag\_everything}"),
                       ("file_as_is", r"\texttt{file\_as\_is}")):
        m = mean(hb[arm].values())
        rows.append(f"{label} & {money(m)} & {signed_money(m - rules_mean)} \\\\")
    for arm, label, by in (("deepseek", r"\texttt{deepseek-v4-pro}", db),
                           ("gemini-hydrogen", r"\texttt{gemini-hydrogen}", hb)):
        point, lo, hi = paired_bootstrap(by[arm], by["malha_rules"], BOOTSTRAP_SEED)
        rows.append(f"{label} & {money(mean(by[arm].values()))} & "
                    f"{signed_money(point)} {ci(lo, hi)} \\\\")
    rows.append(r"\texttt{malha\_rules} & " + money(rules_mean) + r" & --- \\")

    loss = loss_module()
    by_world: dict[str, dict[str, dict]] = {}
    for row in h["rows"]:
        by_world.setdefault(row["world_id"], {})[row["arm"]] = row
    union: dict[int, Decimal] = {}
    rules: dict[int, Decimal] = {}
    for world_id, arms in by_world.items():
        seed = int(world_id.rsplit("-", 1)[1])
        mr = Decimal(arms["malha_rules"]["expected_loss_brl"])
        fp_cost = Decimal(arms["malha_rules"]["fp"]) * loss.REWORK_COST
        unaudited = Decimal(arms["file_as_is"]["expected_loss_brl"])
        episode_losses = []
        for raw in arms["gemini-hydrogen"]["episode_losses"]:
            ep = Decimal(raw)
            if ep == 0:
                episode_losses.append(fp_cost)
            elif ep == unaudited:
                episode_losses.append(mr)
            else:
                raise ValueError(f"{world_id}: hydrogen episode is neither clean nor empty; "
                                 "the union row cannot be reconstructed exactly")
        union[seed] = mean(episode_losses)
        rules[seed] = mr
    point, lo, hi = paired_bootstrap(union, rules, UNION_BOOTSTRAP_SEED)
    rows.append(r"\texttt{malha\_rules} $\cup$ \texttt{hydrogen}$^{\dagger}$ & "
                f"{money(mean(union.values()))} & {signed_money(point)} {ci(lo, hi)} \\\\")

    return "\n".join([
        r"\begin{tabular}{lrr}",
        r"\toprule",
        r"arm & mean loss (BRL/ep) & margin vs \texttt{malha\_rules} [95\% CI] \\",
        r"\midrule",
        *rows[:4],
        rows[4],
        r"\midrule",
        rows[5],
        r"\bottomrule",
        r"\end{tabular}",
    ]) + "\n"


def regime() -> str:
    data = load_json(REGIMES)
    lines = [
        r"\begin{tabular}{lll}",
        r"\toprule",
        r"P(autua\c{c}\~ao) & hydrogen vs rules [95\% CI] & deepseek vs rules [95\% CI] \\",
        r"\midrule",
    ]
    labels = {"conservative": "0.05 (conservative)", "neutral": "0.15 (neutral)",
              "aggressive": "0.40 (aggressive)"}
    for profile in ("conservative", "neutral", "aggressive"):
        cells = []
        for arm in ("gemini-hydrogen", "deepseek"):
            row = data[profile][arm]["malha_rules"]
            lo, hi = (Decimal(v) for v in row["ci95_brl"])
            cells.append(f"{signed_money(Decimal(row['mean_diff_brl']))} {ci(lo, hi)}")
        lines.append(f"{labels[profile]} & {cells[0]} & {cells[1]} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines) + "\n"


def slice_table() -> str:
    data = load_json(CLASS_SLICE)
    h = load_json(H2)
    lines = [
        r"\begin{tabular}{lrrrrr}",
        r"\toprule",
        r"arm & rec$_{\text{subs}}$ & rec$_{\text{eng}}$ & loss$_{\text{subs}}$ & loss$_{\text{eng}}$ & fp cost \\",
        r"\midrule",
    ]
    for key, label in (("gemini-hydrogen", r"\texttt{gemini-hydrogen}"),
                       ("deepseek", r"\texttt{deepseek-v4-pro}")):
        row = data[key]
        lines.append(
            f"{label} & {row['recall_substantive']:.3f} & {row['recall_engine_detectable']:.3f} & "
            f"{money(Decimal(row['mean_loss_from_substantive_brl']))} & "
            f"{money(Decimal(row['mean_loss_from_engine_detectable_brl']))} & "
            f"{money(Decimal(row['mean_fp_cost_brl']))} \\\\")
    loss = loss_module()
    engine = [r for r in h["rows"] if r["arm"] == "malha_rules"]
    caught = sum(bool(r["matched_defects"]) for r in engine)
    fp_cost = mean([Decimal(r["fp"]) * loss.REWORK_COST for r in engine])
    combined = mean([Decimal(r["expected_loss_brl"]) for r in engine]) - fp_cost
    lines.append(r"\texttt{malha\_rules}$^{\dagger}$ & 0.000$^{*}$ & "
                 f"{caught / len(engine):.3f} & \\multicolumn{{2}}{{c}}{{{money(combined)} (combined)}} & "
                 f"{money(fp_cost)} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines) + "\n"


def decision_entry(number: int) -> str:
    text = DECISIONS.read_text()
    m = re.search(rf"^## D{number:03d}\b.*?(?=^## D\d{{3}}\b|\Z)", text, re.MULTILINE | re.DOTALL)
    if not m:
        raise ValueError(f"D{number:03d} not found in docs/DECISIONS.md")
    return m.group(0)


def qwen_eval() -> str:
    base = load_json(QWEN_BASE)
    d18 = decision_entry(18)
    if "ZERO flag_finding calls on all 5" not in d18:
        raise ValueError("D018 no longer records the zero-findings outcome this table derives from")
    h = load_json(H2)
    unaudited = {int(r["world_id"].rsplit("-", 1)[1]): Decimal(r["expected_loss_brl"])
                 for r in h["rows"] if r["arm"] == "file_as_is"}
    rows = sorted(base, key=lambda r: r["seed"])
    if [r["seed"] for r in rows] != [201, 202, 203, 204, 205]:
        raise ValueError("qwen base rows are not locked seeds 201--205")
    lines = [
        r"\begin{tabular}{lcccc}",
        r"\toprule",
        r"seed & base findings (TP/FP) & base loss (BRL) & SFT-v2 findings & SFT-v2 loss (BRL) \\",
        r"\midrule",
    ]
    for row in rows:
        lines.append(f"{row['seed']} & {row['n_findings']} ({row['tp']}/{row['fp']}) & "
                     f"{money(Decimal(row['loss_brl']))} & 0 & {money(unaudited[row['seed']])} \\\\")
    lines.append(r"\midrule")
    lines.append(
        "mean & "
        f"{mean([Decimal(r['n_findings']) for r in rows]):.1f} "
        f"({mean([Decimal(r['tp']) for r in rows]):.1f}/{mean([Decimal(r['fp']) for r in rows]):.1f}) & "
        f"{money(mean([Decimal(r['loss_brl']) for r in rows]))} & 0.0 & "
        f"{money(mean([unaudited[r['seed']] for r in rows]))} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines) + "\n"


def taxonomy_table() -> str:
    tax = load_json(TAXONOMY)
    loss = loss_module()
    by_id = {c["id"]: c for c in tax["defect_classes"]}
    ordered = [x for group in TAXONOMY_GROUPS for x in group]
    if set(ordered) != set(by_id):
        raise ValueError("the presentation order and taxonomy.json no longer name the same classes")
    missing = [x for x in ordered if x not in loss.CLASS_PRICING]
    if missing:
        raise ValueError(f"CLASS_PRICING lacks {missing}")
    lines = [
        r"\begin{tabular}{llll}",
        r"\toprule",
        r"defect class & layer & detectable\_by & pricing basis \\",
        r"\midrule",
    ]
    for gi, group in enumerate(TAXONOMY_GROUPS):
        if gi:
            lines.append(r"\midrule")
        for class_id in group:
            c = by_id[class_id]
            basis = PRICING_TEXT[loss.CLASS_PRICING[class_id]]
            lines.append(f"\\texttt{{{esc(class_id)}}} & {esc(c['layer'])} & {esc(c['detectable_by'])} & {basis} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines) + "\n"


def build_tables() -> dict[str, str]:
    return {
        "headline.tex": headline(),
        "regime.tex": regime(),
        "slice.tex": slice_table(),
        "qwen_eval.tex": qwen_eval(),
        "taxonomy.tex": taxonomy_table(),
    }


def input_records() -> dict:
    d18 = decision_entry(18)
    files = {
        "results/rollout_c2_h2_k3_30.json": H2.read_bytes(),
        "results/rollout_c2_ds_k3_30_merged.json": DS.read_bytes(),
        "results/loss_profile_sensitivity.json": REGIMES.read_bytes(),
        "results/class_slice.json": CLASS_SLICE.read_bytes(),
        "results/qwen_eval_base_rows.json": QWEN_BASE.read_bytes(),
        "taxonomy.json": TAXONOMY.read_bytes(),
        "src/malha/eval/loss.py": LOSS_PY.read_bytes(),
    }
    out = {rel: {"sha256": sha256(data), "bytes": len(data)} for rel, data in files.items()}
    out["docs/DECISIONS.md#D018"] = {"sha256": sha256(d18.encode()), "bytes": len(d18.encode())}
    return out


def manifest(tables: dict[str, str]) -> dict:
    return {
        "schema": 1,
        "note": "Generated by scripts/build_v1_paper_tables.py. Re-derivation evidence for the "
                "five v1 paper tables; no episode is run or rescored.",
        "inputs": input_records(),
        "method": {
            "paired_bootstrap": {"seed": BOOTSTRAP_SEED, "resamples": N_RESAMPLES,
                                  "unit": "world", "interval": "95% percentile"},
            "posthoc_union_bootstrap_seed": UNION_BOOTSTRAP_SEED,
            "qwen_sft_rule": "D018 zero findings => zero false-positive cost and unaudited exposure",
        },
        "tables": {
            name: {"sha256": sha256(body.encode()), "bytes": len(body.encode()),
                   "paper_copy": f"paper/tables/{name}"}
            for name, body in sorted(tables.items())
        },
    }


def write_outputs() -> dict:
    tables = build_tables()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, body in tables.items():
        (OUT / name).write_text(body)
    MANIFEST.write_text(json.dumps(manifest(tables), indent=2, sort_keys=True) + "\n")
    return tables


def problems() -> list[str]:
    try:
        tables = build_tables()
    except (ValueError, KeyError, TypeError, IndexError, OSError) as e:
        # the CLI reports one concise failure
        return [f"derivation failed: {e}"]
    out = []
    if sorted(tables) != sorted(TABLE_NAMES):
        out.append("the generated table set changed")
    for name in TABLE_NAMES:
        body = tables.get(name, "")
        for path, label in ((OUT / name, f"results/v1/tables/{name}"),
                            (PAPER_TABLES / name, f"paper/tables/{name}")):
            if not path.exists():
                out.append(f"{label}: missing")
            elif path.read_text() != body:
                out.append(f"{label}: differs from a fresh derivation")
    want = json.dumps(manifest(tables), indent=2, sort_keys=True) + "\n"
    if not MANIFEST.exists():
        out.append("results/v1/table_derivation.json: missing")
    elif MANIFEST.read_text() != want:
        out.append("results/v1/table_derivation.json: stale")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="write nothing; fail on any difference")
    args = ap.parse_args(argv)
    if args.check:
        bad = problems()
        if bad:
            print("FAIL: v1 paper tables are not exactly re-derived")
            for p in bad:
                print("- " + p)
            return 1
        print("ok: five v1 paper tables are exactly re-derived from committed inputs")
        return 0
    tables = write_outputs()
    print(f"wrote {len(tables)} re-derived v1 tables under {OUT.relative_to(REPO)} "
          f"and {MANIFEST.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
