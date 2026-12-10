"""POST HOC error modes of the completed frontier rows (docs/DECISIONS.md D091).

This is not the frontier lane's registered analysis and it is not a hand audit.
It reuses the repository scorer's class+anchor match rule on the post hoc rows
summarized by `FRONTIER_POSTHOC.json` and writes a machine-checkable breakdown:
recall by injected defect class, false positives by claimed class, loss
composition, and examples of the dominant false-positive classes. No model is
called and no world is needed.

Writes  results/v22/missing_cells/FRONTIER_ERROR_MODES.json
        docs/V22_MISSING_CELLS_FRONTIER_ERROR_MODES.md
`--check` exits 1 when either is stale.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

from malha.eval.loss import REWORK_COST
from malha.eval.scorer import _anchor_match

POSTHOC = REPO / "results/v22/missing_cells/FRONTIER_POSTHOC.json"
OUT = REPO / "results/v22/missing_cells/FRONTIER_ERROR_MODES.json"
DOC = REPO / "docs/V22_MISSING_CELLS_FRONTIER_ERROR_MODES.md"
ARMS = (
    "agent_v2_ledger+deepseek",
    "agent_v2_sql+deepseek",
    "ocr_rules_book4",
    "malha_rules",
    "agent_v2_fixed+glm-flash",
)
SCAN_CLASSES = {
    "scan_personal_expense",
    "scan_cutoff_delivery",
    "scan_value_alteration",
    "scan_ineligible_credit_desc",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def input_paths() -> list[Path]:
    paths = [
        REPO
        / "results/v22/missing_cells/measured/frontier_shards/v22/noisy_scan/agent_v2_ledger+deepseek/shard-00-of-02.jsonl",
        REPO
        / "results/v22/missing_cells/measured/frontier_shards/v22/noisy_scan/agent_v2_sql+deepseek/shard-00-of-02.jsonl",
        REPO / "results/v22/floor_shards/inworld/v22/noisy_scan/shard-00-of-01.jsonl",
    ]
    paths += sorted(
        (REPO / "results/v22/glm_agent_shards/v22/noisy_scan/agent_v2_fixed+glm-flash").glob(
            "shard-*.jsonl"
        )
    )
    return paths


def rows_from(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def match_row(row: dict) -> tuple[set[int], list[int]]:
    """The scorer's non-strict match rule, without pricing.

    Returns the matched defect indexes and the indexes of findings that match no
    defect. This is the same true-positive/false-positive partition as
    `malha.eval.scorer.score`; the function is repeated here in small form so the
    per-finding indexes are available for examples.
    """
    matched: set[int] = set()
    used_findings: set[int] = set()
    for i, defect in enumerate(row["defects"]):
        for j, finding in enumerate(row["findings"]):
            if j in used_findings or finding.get("defect_class") != defect["defect_class"]:
                continue
            hit = any(
                _anchor_match(citation, anchor, False)
                for citation in finding.get("citations", [])
                for anchor in defect.get("anchors", [])
            )
            if hit:
                matched.add(i)
                used_findings.add(j)
                break
    false_positive_indexes = []
    for j, finding in enumerate(row["findings"]):
        hits_any = False
        for defect in row["defects"]:
            if finding.get("defect_class") != defect["defect_class"]:
                continue
            hits_any = any(
                _anchor_match(citation, anchor, False)
                for citation in finding.get("citations", [])
                for anchor in defect.get("anchors", [])
            )
            if hits_any:
                break
        if not hits_any:
            false_positive_indexes.append(j)
    return matched, false_positive_indexes


def selected_rows() -> tuple[list[dict], list[str]]:
    posthoc = json.loads(POSTHOC.read_text(encoding="utf-8"))
    seeds = set(posthoc["seeds"])
    rows, problems = [], []
    for path in input_paths():
        for row in rows_from(path):
            if (
                row.get("arm") not in ARMS
                or row.get("seed") not in seeds
                or row.get("episode", 0) != 0
            ):
                continue
            if "error" in row or "neutral_loss" not in row:
                continue
            rows.append(row)
    for row in rows:
        matched, fp_indexes = match_row(row)
        calculated = (len(matched), len(fp_indexes), len(row["defects"]) - len(matched))
        stored = (row["tp"], row["fp"], row["fn"])
        if calculated != stored:
            problems.append(
                f"{row['arm']} seed {row['seed']}: scorer partition {calculated} != row {stored}"
            )
    return rows, problems


def citation_text(finding: dict) -> str:
    parts = []
    for citation in finding.get("citations", [])[:3]:
        key = citation.get("key")
        parts.append(f"{citation.get('file')}:{citation.get('record')}:{key}")
    return "; ".join(parts)


def build() -> dict:
    posthoc = json.loads(POSTHOC.read_text(encoding="utf-8"))
    rows, problems = selected_rows()
    by_arm: dict[str, dict] = {}
    for arm in ARMS:
        arm_rows = [r for r in rows if r["arm"] == arm]
        class_totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        false_positive_classes: Counter[str] = Counter()
        missed_classes: Counter[str] = Counter()
        examples: dict[str, list[dict]] = defaultdict(list)
        tp = fp = fn = 0
        total_loss = Decimal(0)
        for row in arm_rows:
            matched, fp_indexes = match_row(row)
            tp += row["tp"]
            fp += row["fp"]
            fn += row["fn"]
            total_loss += Decimal(str(row["neutral_loss"]))
            for i, defect in enumerate(row["defects"]):
                cls = defect["defect_class"]
                class_totals[cls][1] += 1
                if i in matched:
                    class_totals[cls][0] += 1
                else:
                    missed_classes[cls] += 1
            for index in fp_indexes:
                finding = row["findings"][index]
                cls = finding.get("defect_class")
                false_positive_classes[cls] += 1
                if len(examples[cls]) < 2:
                    examples[cls].append(
                        {
                            "seed": row["seed"],
                            "world_id": row.get("world_id"),
                            "detail": (finding.get("detail") or "")[:360],
                            "citations": citation_text(finding),
                        }
                    )
        n = len(arm_rows)
        fp_loss = Decimal(REWORK_COST) * fp
        by_arm[arm] = {
            "episodes": n,
            "worlds": len({r["seed"] for r in arm_rows}),
            "complete_under_frontier_spec": posthoc["completeness"].get(arm, {}).get("complete"),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "total_neutral_loss_brl": float(total_loss),
            "mean_neutral_loss_brl": float(total_loss / n) if n else None,
            "fp_rework_loss_brl": float(fp_loss),
            "fp_loss_share": float(fp_loss / total_loss) if total_loss and n else None,
            "recall_by_defect_class": {
                cls: {
                    "hit": hit,
                    "total": total,
                    "recall": round(hit / total, 4) if total else None,
                }
                for cls, (hit, total) in sorted(class_totals.items())
            },
            "missed_by_defect_class": dict(sorted(missed_classes.items())),
            "false_positive_by_claimed_class": dict(false_positive_classes.most_common()),
            "false_positive_examples": {
                cls: items for cls, items in sorted(examples.items()) if false_positive_classes[cls]
            },
        }
    return {
        "schema": "malha-v22-frontier-error-modes-1",
        "generated_by": "scripts/build_v22_frontier_error_modes.py",
        "what": "POST HOC mechanical class/anchor error-mode breakdown of frontier rows; not a hand audit, not a registered reading",
        "posthoc_input": {
            "path": str(POSTHOC.relative_to(REPO)),
            "sha256": sha(POSTHOC),
        },
        "inputs": [
            {"path": str(path.relative_to(REPO)), "sha256": sha(path)} for path in input_paths()
        ],
        "seeds": posthoc["seeds"],
        "scorer_control": {
            "match_rule": "malha.eval.scorer non-strict class+anchor matching",
            "rows_selected": len(rows),
            "stored_tp_fp_fn_mismatches": problems,
        },
        "rework_cost_brl_per_false_positive": float(REWORK_COST),
        "arms": by_arm,
    }


def fmt_money(value) -> str:
    return "-" if value is None else f"{value:,.2f}"


def hit_total(cell: dict | None) -> str:
    if cell is None:
        return "-"
    return f"{cell['hit']} / {cell['total']}"


def render(d: dict) -> str:
    arms = list(d["arms"])
    classes = sorted({cls for arm in d["arms"].values() for cls in arm["recall_by_defect_class"]})
    fp_classes = sorted(
        {cls for arm in d["arms"].values() for cls in arm["false_positive_by_claimed_class"]}
    )
    out = [
        "# Frontier post hoc error modes (generated)",
        "",
        "Generated by `scripts/build_v22_frontier_error_modes.py`; machine-readable form: `results/v22/missing_cells/FRONTIER_ERROR_MODES.json`. Do not hand-edit.",
        "",
        "**Post hoc and exploratory.** This is a mechanical class+anchor breakdown of the rows already summarized in `docs/V22_MISSING_CELLS_FRONTIER.md`. It is not a hand audit, not a registered reading, not a paper table, and not evidence about the incomplete SQL+deepseek cell beyond its seven successful worlds. The scorer control row count and mismatches are in the JSON.",
        "",
        "## Loss composition",
        "",
        "| arm | episodes | TP / FP / FN | mean neutral loss, BRL | FP rework loss, BRL | FP share of loss |",
        "|---|---|---|---|---|---|",
    ]
    for arm in arms:
        a = d["arms"][arm]
        share = "-" if a["fp_loss_share"] is None else f"{a['fp_loss_share']:.4f}"
        out.append(
            f"| `{arm}` | {a['episodes']} | {a['tp']} / {a['fp']} / {a['fn']} | "
            f"{fmt_money(a['mean_neutral_loss_brl'])} | {fmt_money(a['fp_rework_loss_brl'])} | {share} |"
        )
    out += [
        "",
        "## Recall by injected defect class (hit / injected instances)",
        "",
        "| defect class | " + " | ".join(f"`{arm}`" for arm in arms) + " |",
        "|---|" + "---|" * len(arms),
    ]
    for cls in classes:
        out.append(
            f"| `{cls}` | "
            + " | ".join(
                hit_total(d["arms"][arm]["recall_by_defect_class"].get(cls)) for arm in arms
            )
            + " |"
        )
    out += [
        "",
        "## False positives by claimed class",
        "",
        "| claimed class | " + " | ".join(f"`{arm}`" for arm in arms) + " |",
        "|---|" + "---|" * len(arms),
    ]
    for cls in fp_classes:
        out.append(
            f"| `{cls}` | "
            + " | ".join(
                str(d["arms"][arm]["false_positive_by_claimed_class"].get(cls, 0)) for arm in arms
            )
            + " |"
        )
    out += [
        "",
        "## Mechanical highest-count observations",
        "",
    ]
    for arm in arms:
        a = d["arms"][arm]
        if a["false_positive_by_claimed_class"]:
            cls, count = next(iter(a["false_positive_by_claimed_class"].items()))
            out.append(f"- `{arm}` largest false-positive class: `{cls}` ({count}).")
        scan_recalls = [
            (cell["hit"] / cell["total"], cls, cell)
            for cls, cell in a["recall_by_defect_class"].items()
            if cls in SCAN_CLASSES and cell["total"] >= 3
        ]
        if scan_recalls:
            _, cls, cell = min(scan_recalls)
            out.append(
                f"- `{arm}` lowest-recall scan class with at least three instances: `{cls}` ({cell['hit']} / {cell['total']})."
            )
    out += [
        "",
        "## Examples of dominant false-positive classes",
        "",
        "These examples are mechanical excerpts, not audit verdicts. A false positive can still be a true fact about synthetic texture; only the human audit path can decide that.",
        "",
    ]
    for arm in arms:
        a = d["arms"][arm]
        for cls, _ in list(a["false_positive_by_claimed_class"].items())[:2]:
            examples = a["false_positive_examples"].get(cls, [])
            if not examples:
                continue
            example = examples[0]
            detail = example["detail"] or "(no detail text in row)"
            out.append(
                f"- `{arm}`, `{cls}`, seed {example['seed']}: {detail} Citations: `{example['citations']}`."
            )
    out += [
        "",
        "## Limits",
        "",
        "- Non-strict class+anchor matching is used because that is the primary v2.2 scorer mode; no strict sensitivity is recomputed here.",
        "- SQL+deepseek is incomplete under the frontier SPEC, so its rows are descriptive only.",
        "- Loss composition separates only fixed false-positive rework cost from the residual; the residual is not allocated across defect classes here.",
        "- A mechanical false positive is not yet known to be a false accusation in audit terms; the blind human-audit machinery remains the deciding path.",
        "",
    ]
    return "\n".join(out)


def write() -> None:
    d = build()
    OUT.write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    DOC.write_text(render(d), encoding="utf-8")


def check() -> bool:
    d = build()
    return (
        OUT.is_file()
        and DOC.is_file()
        and OUT.read_text(encoding="utf-8") == json.dumps(d, indent=1, sort_keys=True) + "\n"
        and DOC.read_text(encoding="utf-8") == render(d)
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        return 0 if check() else 1
    write()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
