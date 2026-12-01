"""What the blind view (D102) removes and what it leaves, measured with the guesser of D092.

    uv run python scripts/fp_blind_view_audit.py            # write the report
    uv run python scripts/fp_blind_view_audit.py --check    # fail if stale

`scripts/fp_blind_view.py` takes the pipeline's wrapper off the claim text a
reviewer reads. This script says what that changes, with the instrument D092
fixed and nothing new: the same guesser, column sets, scoring, baseline,
statistic, permutation count and seed, imported from
`scripts/fp_blinding_audit.py`. The D092 report is not rewritten; its numbers
are read from the committed JSON and printed beside the new ones (D092's
reversal clause asks for the old report to be kept beside a new one).

Three things are reported.

  1. Wrapper words: how many rows, evidence sheets and checklist items carry
     one as issued, and how many as shown in the view.
  2. The program's guess of origin and arm from the view's columns.
  3. The same guess of origin inside the claimed classes that both origins
     use in the sample. Across classes the claimed class alone says much of
     the origin, and the class cannot be hidden: it is the claim. A comparison
     of verdicts by origin is only possible inside a shared class, so that is
     where what the wording gives away matters.

And one thing is prepared: once reviewers have judged and guessed, the report
counts their verdicts by whether they identified the origin. Nobody has, and
the report says `not_done`.

This script opens `sheets/key.csv`. Like the D092 report it prints accuracies
and counts only: no cue, no class name, no item, no per-item label.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_blind_view_audit.py"
SCHEMA = "malha-v22-fp-blind-view-audit-1"
DECISION = "D102"
FP = REPO / "results" / "v22" / "fp_audit"
OUT_DIR = "results/v22/fp_audit/blind_view"
D092_REPORT = FP / "blinding" / "BLINDING_AUDIT.json"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


B = _load("fp_blinding_audit")      # guesser, column sets, scoring: fixed by D092
V = _load("fp_blind_view")          # the view: fixed by D102


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def load(view: bool) -> list[dict]:
    """The items of `fp_blinding_audit.load`, with the features of the row as issued or as
    shown in the view. Extra field `klass` (never written out)."""
    key = {r["fp_id"]: r for r in csv.DictReader(B.KEY.open(newline=""))}
    rows = V.read_issued(B.SHEET)
    if view:
        rows = [V.blind_row(r) for r in rows]
    return [{"fp_id": r["fp_id"], "world": f"{r['pool']}/{r['seed']}",
             "design": f"{r['pool']}/{r['noise']}", "features": B.features(r),
             "arm": key[r["fp_id"]]["arm"], "klass": r["claimed_class"],
             "origin": ("rule_prepass" if key[r["fp_id"]]["category"] == B.INHERITED
                        else "model")} for r in rows]


def shared_class_items(items: list[dict]) -> tuple[list[dict], int]:
    by = {}
    for it in items:
        by.setdefault(it["klass"], set()).add(it["origin"])
    shared = {k for k, o in by.items() if len(o) == len(B.ORIGINS)}
    return [it for it in items if it["klass"] in shared], len(shared)


def wrapper_counts() -> dict:
    out = {}
    for name, src in V.SOURCES.items():
        rows = V.read_issued(src)
        out[name] = {"n_rows": len(rows),
                     "as_issued": sum(V.scan(r["detail"]) for r in rows),
                     "in_the_view": sum(V.scan(V.blind_detail(r["detail"])) for r in rows)}
    for which, d in V.EVIDENCE_SHEETS.items():
        files = sorted(d.glob("*.md"))
        out[f"evidence sheets ({which})"] = {
            "n_rows": len(files), "as_issued": sum(V.scan(p.read_text()) for p in files),
            "in_the_view": sum(V.scan(t) for t in V.shown_sheets(which).values())}
    n = sum(V.scan(x) for x in V.CHECKLISTS.read_text().splitlines())
    out["checklist items"] = {"n_rows": len(V.CHECKLISTS.read_text().splitlines()),
                              "as_issued": n, "in_the_view": n}
    return out


def _brief(ev: dict) -> dict:
    return {"classes": ev["classes"], "n_items": ev["n_items"],
            "n_worlds_held_out_in_turn": ev["n_worlds_held_out_in_turn"],
            "feature_sets": ev["feature_sets"]}


# ---------------------------------------------------------------------------
# prepared, not done: verdicts by whether the reviewer identified the origin
# ---------------------------------------------------------------------------
def verdicts_by_guess(items: list[dict], verdicts: Path, guesses: dict[str, dict]) -> dict:
    """Counts only. For each reviewer who judged and guessed: items by true origin and by
    whether the origin was identified, with how many got a code that counts as defensible."""
    C = _load("check_v22_fp_verdicts")
    A = _load("build_v22_fp_audit")
    defensible = {c for c, (_m, ok) in A.VERDICTS_CODEBOOK.items() if ok}
    filed = {f["auditor"]: f["verdicts"] for f in C.check_dir(verdicts)["files"]} \
        if verdicts.is_dir() else {}
    both = sorted(set(filed) & set(guesses))
    if not both:
        return {"status": "not_done", "n_reviewers": 0,
                "note": ("no reviewer has both judged and guessed; whether a verdict goes with "
                         "having identified the origin is not measured")}
    truth = {it["fp_id"]: it["origin"] for it in items}
    per = {}
    for who in both:
        t = Counter()
        for i, g in guesses[who].items():
            if i in filed[who] and i in truth:
                t[(truth[i], "identified" if g == truth[i] else "not_identified",
                   filed[who][i] in defensible)] += 1
        per[who] = [{"true_origin": o, "origin": k, "n": t[(o, k, True)] + t[(o, k, False)],
                     "n_defensible": t[(o, k, True)]}
                    for o in B.ORIGINS for k in ("identified", "not_identified")]
    return {"status": "recorded", "n_reviewers": len(per), "reviewers": per,
            "reading": ("`not_identified` is a wrong guess or `cannot tell`. A difference "
                        "between the two rows of one origin is what an expectation about the "
                        "origin could have moved; it is a count, not a test, and the items of "
                        "the two rows are not the same items")}


def build(verdicts: Path = FP / "verdicts", guess_dir: Path = B.GUESS_DIR) -> dict[str, str]:
    issued, shown = load(False), load(True)
    d092 = json.loads(D092_REPORT.read_text())
    sub_i, n_shared = shared_class_items(issued)
    sub_v, _ = shared_class_items(shown)
    rep = {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc", "decision": DECISION,
        "view": V.VIEW,
        "evidential_status": ("a measurement of the review instrument. It holds no verdict, "
                              "says nothing about whether any claim is right, and is not a "
                              "result about any arm's accuracy"),
        "what": ("what the blind view removes from the sheet a reviewer reads and what a "
                 "program can still guess from it"),
        "inputs": {str(p.relative_to(REPO)): B.sha256_file(p) for p in (
            B.SHEET, B.KEY, D092_REPORT, REPO / OUT_DIR / "sheet_primary.csv")},
        "method": {**d092["method"], "fixed_by": "D092; imported from scripts/fp_blinding_audit.py",
                   "shared_classes": ("claimed classes that both origins use among the sampled "
                                      "items; class names are not written")},
        "not_written": ["a cue or token", "a class name", "a per-item guess", "a per-item label",
                        "which rows the view changed"],
        "wrapper_words": wrapper_counts(),
        "as_issued_d092": {t: _brief(d092["program_guess"][t]) for t in B.TARGETS},
        "in_the_view": {t: _brief(B.evaluate(shown, t)) for t in B.TARGETS},
        "origin_within_shared_classes": {
            "n_shared_classes": n_shared,
            "as_issued": _brief(B.evaluate(sub_i, "origin")) if n_shared else None,
            "in_the_view": _brief(B.evaluate(sub_v, "origin")) if n_shared else None},
        "verdicts_by_whether_the_origin_was_identified": verdicts_by_guess(
            issued, verdicts, B.read_guesses(guess_dir)),
        "limits": [
            ("The view removes a label, not a difference. What a claim says, how long it is and "
             "what it cites are the claim; a reviewer has to read them, and where they differ "
             "by origin the origin can still be guessed."),
            ("The guesser is the simple one D092 fixed. Its accuracy is a floor on what the "
             "sheet gives away. It does not read the wrapper as a person does: a rule-set name "
             "in front of a claim tells a reader the origin outright, and to the guesser it is "
             "a few more words. Equal accuracies before and after do not mean the wrapper was "
             "harmless to a reader."),
            ("Inside the shared classes there are few items of one origin, so those accuracies "
             "move a lot with one item."),
            ("Guessable is not biased. Whether knowing the origin moves a verdict needs "
             "verdicts and the reviewers' own guesses; the table for it is prepared and empty."),
        ],
    }
    return {f"{OUT_DIR}/BLIND_VIEW_AUDIT.json": _dump(rep),
            f"{OUT_DIR}/BLIND_VIEW_AUDIT.md": report_md(rep)}


def _rows(a: dict, b: dict) -> list[str]:
    L = [("| columns the guesser may use | balanced accuracy, as issued | in the view | most "
          "common class | p within pool and noise, as issued | in the view |"),
         "|---|---:|---:|---:|---:|---:|"]
    for name, _m in B.FEATURE_SETS:
        x, y = a["feature_sets"][name], b["feature_sets"][name]
        px, py = (f["p_labels_permuted_within_pool_and_noise"] for f in (x, y))
        L.append(f"| `{name}` | {x['balanced_accuracy']:.3f} | {y['balanced_accuracy']:.3f} | "
                 f"{y['always_the_most_common']['balanced_accuracy']:.3f} | "
                 + ("n/a" if px is None else f"{px:.4f}") + " | "
                 + ("n/a" if py is None else f"{py:.4f}") + " |")
    return L + [""]


def report_md(rep: dict) -> str:
    L = ["# False-positive hand audit: what the blind view removes and what it leaves", "",
         (f"Written by `{SCRIPT}`; do not edit. Decision entry: {rep['decision']}. The view "
          f"(`{rep['view']}`, `scripts/fp_blind_view.py`) takes the pipeline's wrapper off the "
          "claim text a reviewer reads. A program counted the wrapper words and repeated the "
          "guess of D092 on the view. It judged no claim. Only counts and accuracies are "
          "printed: no cue, class or item is named."), "",
         (f"Method, unchanged from D092: {rep['method']['guesser']}; {rep['method']['scoring']}. "
          f"{rep['method']['permutation']}. The `as issued` columns are read from "
          "`results/v22/fp_audit/blinding/BLINDING_AUDIT.json`, not recomputed here."), "",
         "## Wrapper words", "",
         "| where | n | carrying a wrapper word, as issued | in the view |", "|---|---:|---:|---:|"]
    L += [f"| {k} | {v['n_rows']} | {v['as_issued']} | {v['in_the_view']} |"
          for k, v in sorted(rep["wrapper_words"].items())]
    L += ["", ("A wrapper word is a rule identifier, a rule-set name, or the mark of a "
               "confirmed warning with its number. It says where a finding came from and "
               "states no fact about the world."), ""]
    for t in B.TARGETS:
        a, b = rep["as_issued_d092"][t], rep["in_the_view"][t]
        L += [f"## Guessing the {t}", "",
              "Items per class: " + ", ".join(str(n) for _c, n in sorted(b["classes"].items()))
              + f" ({b['n_items']} items).", ""] + _rows(a, b)
    w = rep["origin_within_shared_classes"]
    low = [f"{t}, `{n}`" for t in B.TARGETS for n, _m in B.FEATURE_SETS
           if rep["in_the_view"][t]["feature_sets"][n]["balanced_accuracy"]
           < rep["as_issued_d092"][t]["feature_sets"][n]["balanced_accuracy"]]
    L += [("The view lowers the program's balanced accuracy in "
           + (("these rows only: " + "; ".join(low)) if low else "no row")
           + ". Where a row is unchanged, the columns that remain give the guesser as much as "
           "the wrapper did."), ""]
    L += ["## Guessing the origin inside the classes both origins use", "",
          f"Claimed classes with sampled items of both origins: {w['n_shared_classes']}."]
    if w["n_shared_classes"]:
        b = w["in_the_view"]
        L += ["Items per origin there: "
              + ", ".join(str(n) for _c, n in sorted(b["classes"].items()))
              + f" ({b['n_items']} items, {b['n_worlds_held_out_in_turn']} worlds held out in "
              "turn).", ""] + _rows(w["as_issued"], b)
    else:
        L.append("")
    L += [("Across all classes the claimed class is part of the claim and cannot be withheld, "
           "so the `design+class` row is the same in any view. Inside a shared class the class "
           "says nothing, and the rows below it show what form and wording give away."), "",
          "## Verdicts by whether the reviewer identified the origin", ""]
    g = rep["verdicts_by_whether_the_origin_was_identified"]
    if g["status"] == "not_done":
        L += [f"Not done: {g['note']}.", ""]
    else:
        L += [g["reading"] + ".", "",
              "| reviewer | true origin | origin | n | defensible |", "|---|---|---|---:|---:|"]
        for who, rows in sorted(g["reviewers"].items()):
            L += [f"| `{who}` | `{r['true_origin']}` | {r['origin'].replace('_', ' ')} | "
                  f"{r['n']} | {r['n_defensible']} |" for r in rows]
        L.append("")
    L += ["## Limits", ""] + [f"- {x}" for x in rep["limits"]] + [""]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="fail if the committed report is stale")
    a = ap.parse_args(argv)
    files = build()
    stale = [p for p, t in files.items() if not (REPO / p).is_file() or (REPO / p).read_text() != t]
    if a.check:
        for p in stale:
            print(f"stale: {p}")
        print("fp blind view audit: " + ("FAIL" if stale else "ok"))
        return 1 if stale else 0
    for p, t in files.items():
        (REPO / p).parent.mkdir(parents=True, exist_ok=True)
        (REPO / p).write_text(t)
    print(f"wrote {len(files)} files ({len(stale)} changed) under {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
