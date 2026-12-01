"""How blind is the blind sheet of the false-positive hand audit? Two instruments, no verdict.

    uv run python scripts/fp_blinding_audit.py                 # write the report
    uv run python scripts/fp_blinding_audit.py --check         # fail if stale
    uv run python scripts/fp_blinding_audit.py guess --auditor <id>   # a person, after attesting

Why this exists (docs/DECISIONS.md D092). The sheet of D064 omits arm, model and
mechanical category, and docs/FP_AUDIT.md says that blinding is partial because
the claim is shown verbatim. Nothing said how partial. This script measures it
in the two ways a blinding claim is usually tested, and neither needs a verdict:

  1. A program tries to guess, from the columns a reviewer sees and nothing
     else, (a) whether a finding was handed over by the deterministic pre-pass or
     originated with the model, and (b) which arm produced it. The guesser is a
     naive Bayes classifier scored leave-one-world-out, so a claim repeated in
     the same world is never both learned from and guessed. It is compared with
     always guessing the most common answer, and a permutation test says whether
     the columns carry any information at all. This is a statement about the
     sheet, not about any reviewer: a person need not notice what a program finds,
     and may notice what this one does not.

  2. `guess` asks a reviewer, after the last verdict and the attestation, which
     origin they believe each claim had. `score` in the report compares the
     guesses with the key (Bang's blinding index). Nobody has guessed; the
     report says `not_done`.

This script opens `sheets/key.csv`, which a reviewer must not. Its outputs
report accuracies only: no cue, no token, no per-item guess and no per-item
label is written, so reading the report does not teach a reviewer how to tell
the origins apart. `fp_review.py` still never opens the key. No verdict is read,
proposed or written here, and the guesses of `guess` go to
`results/v22/fp_audit/blinding/`, which the estimator does not read.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import importlib.util
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_blinding_audit.py"
SCHEMA = "malha-v22-fp-blinding-1"
DECISION = "D092"
FP = REPO / "results" / "v22" / "fp_audit"
OUT_DIR = "results/v22/fp_audit/blinding"
GUESS_DIR = FP / "blinding"
SHEET = FP / "sheets" / "sheet_primary.csv"
KEY = FP / "sheets" / "key.csv"

# Fixed by D092 before any verdict or guess exists.
N_PERMUTATIONS = 200
PERMUTATION_SEED = 20261201
MIN_DOC_FREQ = 2                      # a feature seen on fewer items is dropped
LENGTH_BINS = (1, 100, 300)           # characters of claim text: 0, 1-99, 100-299, 300+
INHERITED = "inherited_prepass"       # the mechanical category of D064 for a pre-pass finding
ORIGINS = ["rule_prepass", "model"]
GUESS_LETTERS = {"r": "rule_prepass", "m": "model", "d": "dont_know"}
GUESS_COLUMNS = ["audit_order", "fp_id", "origin_guess", "auditor", "date"]
FEATURE_SETS = [
    ("design", "pool and noise level, which the sheet must show to name the world"),
    ("design+class", "and the claimed class"),
    ("design+class+form", ("and the form of the claim: whether it has text, how long, how many "
                           "citations, which record types and file kinds are cited")),
    ("design+class+form+words", "and the words of the claim text"),
]
TARGETS = {
    "origin": ("whether the finding was handed over unchanged by the arm's deterministic "
               "pre-pass (mechanical category `inherited_prepass` of D064) or originated with "
               "the model"),
    "arm": "which agent arm produced the finding",
}


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------
# what a reviewer sees, as features
# ---------------------------------------------------------------------------
def features(row: dict) -> dict[str, set[str]]:
    """The four nested feature sets of one sheet row. Only blind columns are read; the seed
    and the world id are left out because the scoring holds out whole worlds."""
    detail = row["detail"]
    cits = [c.strip() for c in row["citations"].split(";") if c.strip()]
    design = {f"pool={row['pool']}", f"noise={row['noise']}"}
    klass = {f"class={row['claimed_class']}"}
    form = {f"len_bin={sum(len(detail) >= b for b in LENGTH_BINS)}",
            f"n_cit={min(len(cits), 6)}"}
    for c in cits:
        f, _, rest = c.partition("#")
        form.add(f"rec={rest.partition(':')[0]}")
        form.add("file=" + (f.split("/")[1] if f.startswith("docs/") else f))
    words = {"w=" + w for w in re.findall(r"[^\W\d_]{3,}", detail.casefold())}
    out, acc = {}, set()
    for (name, _), part in zip(FEATURE_SETS, (design, klass, form, words), strict=True):
        acc = acc | part
        out[name] = set(acc)
    return out


def load() -> list[dict]:
    key = {r["fp_id"]: r for r in csv.DictReader(KEY.open(newline=""))}
    rows = list(csv.DictReader(SHEET.open(newline="")))
    missing = [r["fp_id"] for r in rows if r["fp_id"] not in key]
    if missing:
        raise SystemExit(f"sheet items without a key row: {missing[:3]}")
    return [{"fp_id": r["fp_id"], "world": f"{r['pool']}/{r['seed']}",
             "design": f"{r['pool']}/{r['noise']}", "features": features(r),
             "origin": "rule_prepass" if key[r["fp_id"]]["category"] == INHERITED else "model",
             "arm": key[r["fp_id"]]["arm"]} for r in rows]


def matrix(items: list[dict], fset: str) -> np.ndarray:
    df = Counter(t for it in items for t in it["features"][fset])
    vocab = sorted(t for t, n in df.items() if n >= MIN_DOC_FREQ)
    col = {t: j for j, t in enumerate(vocab)}
    X = np.zeros((len(items), len(vocab)), dtype=np.float64)
    for i, it in enumerate(items):
        for t in it["features"][fset]:
            if t in col:
                X[i, col[t]] = 1.0
    return X


# ---------------------------------------------------------------------------
# the guesser: Bernoulli naive Bayes, leave-one-world-out
# ---------------------------------------------------------------------------
def lowo_predict(X: np.ndarray, y: np.ndarray, g: np.ndarray, n_class: int) -> tuple:
    """Predicted class per item when the item's whole world is held out, and the majority
    class of the same training fold. Ties go to the lower class index."""
    n = X.shape[0]
    n_group = int(g.max()) + 1
    Y = np.zeros((n, n_class))
    Y[np.arange(n), y] = 1.0
    G = np.zeros((n, n_group))
    G[np.arange(n), g] = 1.0
    nc_total = Y.sum(axis=0)                                  # C
    nc_group = G.T @ Y                                        # G x C
    f_total = Y.T @ X                                         # C x V
    f_group = np.zeros((n_group * n_class, X.shape[1]))
    np.add.at(f_group, g * n_class + y, X)                    # each item is in one (fold, class)
    f_group = f_group.reshape(n_group, n_class, -1)           # G x C x V
    nc = nc_total[None, :] - nc_group                         # training counts per fold
    f = f_total[None, :, :] - f_group
    p = (f + 1.0) / (nc[:, :, None] + 2.0)
    lp, lq = np.log(p), np.log1p(-p)
    prior = np.log((nc + 1.0) / (nc.sum(axis=1, keepdims=True) + n_class))
    w = lp - lq
    score = np.empty((n, n_class))
    for h in range(n_group):                                  # the items of fold h
        m = np.flatnonzero(g == h)
        score[m] = X[m] @ w[h].T
    score += lq.sum(axis=2)[g] + prior[g]
    pred = np.argmax(np.round(score, 9), axis=1)
    major = np.argmax(nc, axis=1)[g]
    return pred, major


def _acc(pred: np.ndarray, y: np.ndarray, n_class: int) -> tuple[float, float]:
    acc = float((pred == y).mean())
    rec = [float((pred[y == c] == c).mean()) for c in range(n_class) if (y == c).any()]
    return acc, float(np.mean(rec))


def evaluate(items: list[dict], target: str) -> dict:
    classes = sorted({it[target] for it in items})
    if target == "origin":
        classes = ORIGINS
    y = np.array([classes.index(it[target]) for it in items])
    worlds = sorted({it["world"] for it in items})
    g = np.array([worlds.index(it["world"]) for it in items])
    designs = sorted({it["design"] for it in items})
    d = np.array([designs.index(it["design"]) for it in items])
    C = len(classes)
    out = {"what": TARGETS[target], "classes": {c: int((y == i).sum())
                                                for i, c in enumerate(classes)},
           "n_items": len(items), "n_worlds_held_out_in_turn": len(worlds), "feature_sets": {}}
    rng = np.random.default_rng(PERMUTATION_SEED)
    perms_all = [rng.permutation(len(items)) for _ in range(N_PERMUTATIONS)]
    perms_in = []
    for _ in range(N_PERMUTATIONS):
        idx = np.arange(len(items))
        for k in range(len(designs)):
            m = np.flatnonzero(d == k)
            idx[m] = rng.permutation(m)
        perms_in.append(idx)
    for fset, meaning in FEATURE_SETS:
        X = matrix(items, fset)
        pred, major = lowo_predict(X, y, g, C)
        acc, bal = _acc(pred, y, C)
        macc, mbal = _acc(major, y, C)

        def p_value(perms, X=X, bal=bal):
            hits = 0
            for idx in perms:
                yp = y[idx]
                pp, _ = lowo_predict(X, yp, g, C)
                hits += _acc(pp, yp, C)[1] >= bal - 1e-12
            return round((hits + 1) / (len(perms) + 1), 4)

        out["feature_sets"][fset] = {
            "columns": meaning, "n_features": int(X.shape[1]),
            "accuracy": round(acc, 4), "balanced_accuracy": round(bal, 4),
            "always_the_most_common": {"accuracy": round(macc, 4),
                                       "balanced_accuracy": round(mbal, 4)},
            "p_labels_permuted_over_all_items": p_value(perms_all),
            "p_labels_permuted_within_pool_and_noise": (
                None if fset == "design" else p_value(perms_in)),
        }
    return out


# ---------------------------------------------------------------------------
# reviewers' guesses (none exist): Bang's blinding index per true origin
# ---------------------------------------------------------------------------
def read_guesses(root: Path = GUESS_DIR) -> dict[str, dict[str, str]]:
    out = {}
    for f in sorted(root.glob("*.origin_guess.csv")) if root.is_dir() else []:
        rows = list(csv.DictReader(f.open(newline="")))
        stem = f.name[: -len(".origin_guess.csv")]
        bad = [r for r in rows if r.get("origin_guess") not in GUESS_LETTERS.values()
               or r.get("auditor") != stem]
        if bad or (rows and list(rows[0]) != GUESS_COLUMNS):
            raise SystemExit(f"{f.name}: not a guess sheet written by `guess`")
        out[stem] = {r["fp_id"]: r["origin_guess"] for r in rows}
    return out


def score_guesses(items: list[dict], guesses: dict[str, dict[str, str]]) -> dict:
    if not guesses:
        return {"status": "not_done", "n_reviewers": 0,
                "note": ("no reviewer has recorded a guess; whether a person can tell the "
                         "origins apart on this sheet is not measured")}
    truth = {it["fp_id"]: it["origin"] for it in items}
    per = {}
    for who, gs in guesses.items():
        unknown = sorted(set(gs) - set(truth))
        if unknown:
            raise SystemExit(f"{who}: guess for an item outside the sample: {unknown[:3]}")
        by = {}
        for o in ORIGINS:
            got = [gs[i] for i in gs if truth[i] == o]
            right = sum(x == o for x in got)
            dk = sum(x == "dont_know" for x in got)
            wrong = len(got) - right - dk
            by[o] = {"n": len(got), "right": right, "wrong": wrong, "dont_know": dk,
                     "bang_index": round((right - wrong) / len(got), 4) if got else None}
        per[who] = {"n_guessed": len(gs), "by_true_origin": by}
    return {"status": "recorded", "n_reviewers": len(per), "reviewers": per,
            "reading": ("Bang's index per true origin is (right - wrong) / n with don't-know "
                        "in n; 0 is what guessing at random gives, 1 is every item identified")}


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------
def build() -> dict[str, str]:
    items = load()
    rep = {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc", "decision": DECISION,
        "evidential_status": ("a measurement of the review instrument. It holds no verdict, "
                              "says nothing about whether any claim is right, and is not a "
                              "result about any arm's accuracy"),
        "what": ("how well the origin and the arm of a sampled false positive can be guessed "
                 "from the columns of the blind sheet alone"),
        "inputs": {str(p.relative_to(REPO)): sha256_file(p) for p in (SHEET, KEY)},
        "not_written": ["a cue or token", "a per-item guess", "a per-item label"],
        "method": {
            "guesser": "Bernoulli naive Bayes, add-one smoothing, binary features",
            "scoring": ("leave-one-world-out: every item of a world (pool, seed) is guessed by "
                        "a model fitted without that world, at any noise level"),
            "baseline": "the most common class of the same training fold",
            "permutation": (f"{N_PERMUTATIONS} label permutations, seed {PERMUTATION_SEED}; "
                            "statistic: balanced accuracy; p = (b + 1) / (B + 1)"),
            "min_items_per_feature": MIN_DOC_FREQ, "length_bins_chars": list(LENGTH_BINS),
        },
        "program_guess": {t: evaluate(items, t) for t in TARGETS},
        "reviewer_guess": score_guesses(items, read_guesses()),
        "limits": [
            ("A program's guess is not a person's. A reviewer may see less than a classifier "
            "or more (layout of a number, a turn of phrase the tokenizer drops)."),
            ("The guesser is one simple model fixed in advance. A stronger one could do better; "
            "the accuracies are a floor on what the sheet gives away, not a ceiling."),
            ("Guessable is not biased. Whether knowing the origin moves a verdict is not "
            "measured here and cannot be without verdicts."),
            ("The items are the stratified D064 sample, unweighted: the question is about the "
            "rows a reviewer reads, not about the population of false positives."),
        ],
    }
    return {f"{OUT_DIR}/BLINDING_AUDIT.json": _dump(rep),
            f"{OUT_DIR}/BLINDING_AUDIT.md": report_md(rep)}


def report_md(rep: dict) -> str:
    L = ["# False-positive hand audit: how blind is the blind sheet", "",
         (f"Written by `{SCRIPT}`; do not edit. Decision entry: {rep['decision']}. A program "
          "tried to guess, from the columns a reviewer sees, where each sampled false positive "
          "came from. It judged no claim. Only accuracies are printed: no cue is named, so "
          "this page does not teach anyone to tell the origins apart."), "",
         (f"Method: {rep['method']['guesser']}; {rep['method']['scoring']}. Baseline: "
         f"{rep['method']['baseline']}. {rep['method']['permutation']}."), ""]
    for t in TARGETS:
        r = rep["program_guess"][t]
        L += [f"## Guessing the {t}", "", f"Target: {r['what']}.", "",
              "Items per class: " + ", ".join(f"{n}" for _c, n in sorted(r["classes"].items()))
              + f" ({r['n_items']} items, {r['n_worlds_held_out_in_turn']} worlds held out in "
              "turn; class names are in the JSON).", "",
              ("| columns the guesser may use | features | accuracy | balanced accuracy | "
               "most common class: accuracy | balanced | p, labels permuted | p, permuted "
               "within pool and noise |"),
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for name, _meaning in FEATURE_SETS:
            f = r["feature_sets"][name]
            pin = f["p_labels_permuted_within_pool_and_noise"]
            L.append(f"| `{name}` | {f['n_features']} | {f['accuracy']:.3f} | "
                     f"{f['balanced_accuracy']:.3f} | "
                     f"{f['always_the_most_common']['accuracy']:.3f} | "
                     f"{f['always_the_most_common']['balanced_accuracy']:.3f} | "
                     f"{f['p_labels_permuted_over_all_items']:.4f} | "
                     + ("n/a" if pin is None else f"{pin:.4f}") + " |")
        L.append("")
    L += [("Each row adds columns to the one above. Balanced accuracy is the mean of the "
          "per-class hit rates, so always answering the most common class scores 1 over the "
          "number of classes. The last column asks whether the columns say more than pool and "
          "noise level already do."), "",
          "## Reviewers' own guesses", ""]
    g = rep["reviewer_guess"]
    if g["status"] == "not_done":
        L += [(f"Not done: {g['note']}. After attesting, a reviewer records them with "
              f"`{SCRIPT} guess --auditor <id>`."), ""]
    else:
        L += [g["reading"] + ".", "",
              "| reviewer | true origin | n | right | wrong | don't know | Bang index |",
              "|---|---|---:|---:|---:|---:|---:|"]
        for who, r in sorted(g["reviewers"].items()):
            for o, b in sorted(r["by_true_origin"].items()):
                bi = "n/a" if b["bang_index"] is None else f"{b['bang_index']:.3f}"
                L.append(f"| `{who}` | `{o}` | {b['n']} | {b['right']} | {b['wrong']} | "
                         f"{b['dont_know']} | {bi} |")
        L.append("")
    L += ["## Limits", ""] + [f"- {x}" for x in rep["limits"]] + [""]
    return "\n".join(L)


# ---------------------------------------------------------------------------
# guess: a person, after the last verdict
# ---------------------------------------------------------------------------
def guess(io_, auditor: str, verdicts: Path, out: Path = GUESS_DIR,
          today=lambda: dt.date.today().isoformat(), recon: Path = FP / "reconciliation") -> Path:
    """Ask the reviewer, item by item, which origin they believe the claim had. Refused until
    the reviewer's attestation is signed, so a guess cannot precede a verdict. Reads the
    reviewer's own sheet for the list of judged items; never reads the key."""
    C = _load("check_v22_fp_verdicts")
    if C.looks_like_a_model(auditor):
        raise SystemExit(f"{auditor!r} names a model or a program; the guess is a person's")
    sheet, att = verdicts / f"{auditor}.csv", verdicts / f"{auditor}.attest.json"
    if not sheet.is_file() or not att.is_file():
        raise SystemExit(f"{auditor}: no filed sheet with an attestation under {verdicts}")
    if not json.loads(att.read_text()).get("signed_on"):
        raise SystemExit(f"{auditor}: the attestation is not signed; guesses come after the "
                         "last verdict (fp_review.py attest)")
    # D099: a lock freezes the guesses with the verdicts; after it the two raters may talk
    locks = [p.name for p in sorted(recon.glob("*.lock.json"))
             if auditor in (json.loads(p.read_text()).get(k) for k in ("a", "b"))
             ] if recon.is_dir() else []
    if locks:
        raise SystemExit(f"{auditor}: {locks[0]} exists; a guess is recorded before the "
                         "reconciliation lock, not after two raters may have talked")
    view = _load("fp_blind_view").blind_detail         # the claim as the reviewer was shown it
    rows = [r for r in csv.DictReader(sheet.open(newline="")) if r["verdict"].strip()]
    path = out / f"{auditor}.origin_guess.csv"
    done = {}
    if path.is_file():
        done = {r["fp_id"]: r for r in csv.DictReader(path.open(newline=""))}
    io_.say("For each claim you judged: do you believe it was produced by a deterministic "
            "rule pre-pass [r], by a language-model agent [m], or can you not tell [d]? "
            "This is recorded to measure how blind the sheet was. It changes no verdict. "
            "q stops; a later run resumes.")
    try:
        for r in rows:
            if r["fp_id"] in done:
                continue
            io_.say(f"\n--- item {r['audit_order']} `{r['fp_id']}`: {r['claimed_class']}\n"
                    f"citations: {r['citations']}\n{view(r['detail']) or '(no claim text)'}")
            while True:
                x = io_.ask("r / m / d / q > ").strip().casefold()
                if x == "q":
                    raise KeyboardInterrupt
                if x in GUESS_LETTERS:
                    break
            done[r["fp_id"]] = {"audit_order": r["audit_order"], "fp_id": r["fp_id"],
                                "origin_guess": GUESS_LETTERS[x], "auditor": auditor,
                                "date": today()}
    except KeyboardInterrupt:
        io_.say("stopped; run again to resume")
    if done:
        out.mkdir(parents=True, exist_ok=True)
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=GUESS_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(done.values(), key=lambda r: int(r["audit_order"])))
        path.write_text(buf.getvalue())
        io_.say(f"wrote {path} ({len(done)} of {len(rows)} judged items)")
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", choices=["build", "guess"], default="build")
    ap.add_argument("--check", action="store_true", help="fail if the committed report is stale")
    ap.add_argument("--auditor")
    ap.add_argument("--verdicts", default=str(FP / "verdicts"))
    a = ap.parse_args(argv)
    if a.cmd == "guess":
        if not a.auditor:
            ap.error("guess needs --auditor <id>")
        R = _load("fp_review")
        R._need_tty("guess")
        guess(R.Terminal(), a.auditor, Path(a.verdicts))
        return 0
    files = build()
    stale = [p for p, t in files.items() if not (REPO / p).is_file() or (REPO / p).read_text() != t]
    if a.check:
        for p in stale:
            print(f"stale: {p}")
        print("fp blinding audit: " + ("FAIL" if stale else "ok"))
        return 1 if stale else 0
    for p, t in files.items():
        (REPO / p).parent.mkdir(parents=True, exist_ok=True)
        (REPO / p).write_text(t)
    print(f"wrote {len(files)} files ({len(stale)} changed) under {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
