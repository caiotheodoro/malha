"""POST HOC gate: the training paragraph's episode count, read from the rows that produce it.

    uv run python scripts/training_claim_gate.py            # write the artifact
    uv run python scripts/training_claim_gate.py --check    # write nothing; exit 1 if anything is stale

Why this exists (docs/DECISIONS.md D155). The README's "Training evidence" paragraph and
the last paragraph of the paper's abstract say in how many locked episodes the corrected
GRPO policy emits no finding of its own, that its priced loss equals SFT's, and that it
fails the registered shape gate. The count was typed by hand and no test read it
(D149 said so; wave-9 verifier, non-blocking item 7). Two things were missing:

  * a committed artifact for the count. `results/v2/qwen8b_postfix_analysis.json` has the
    origin decomposition of the base and SFT arms only; the GRPO rows were appended to
    `results/v2/episodes_8b.jsonl` afterwards and no committed file counted them;
  * a reader of the prose.

This script supplies both and nothing else.

Artifact (`results/v2_training_claim/training_claim.json`). Built from the committed rows
of `results/v2/episodes_8b.jsonl` with the origin rule the committed decomposition states:
a finding with a ledger receipt or an adjudicated warning is the model's, anything else is
the deterministic pre-pass's. The priced loss is the `neutral_loss` each row carries; no
row is rescored. The shape threshold is read out of PRE-REGISTRATION-V2.md. Before any
figure is used the build is made to answer to two committed files it did not write:
the base and SFT arms must reproduce `qwen8b_postfix_analysis.json`, and the mean losses
and the SFT-minus-GRPO contrast must be those of `results/v2/analysis.json`.

Gate (`--check`), three parts:

  1. the committed artifact is byte for byte the one this build writes;
  2. prose against artifact, both ways. Each registered span must carry the sentence the
     artifact spells (artifact -> prose), every number typed inside a span must be one
     the artifact holds (prose -> artifact), and a restatement of the count anywhere
     else in the swept prose is refused until it is registered here. The sentence is
     spelled only while the facts behind its words hold: "zero", "exactly matches SFT"
     and "fails the shape gate" are conditions on the artifact, not constants;
  3. stale paper. The gate reads `paper/malha.tex`; a reader sees `paper/malha.pdf`.
     The source must be the one `paper/arxiv/MANIFEST.json` was built from and the PDF
     the one that manifest records, and where `pdftotext` is installed the PDF's own
     text must carry the count as often as the source spans do and with no other value.

What it is NOT. No registered reading, no new measurement: no episode is run, no world is
read, no loss is recomputed, and no sentence of the README or of the paper is changed.
`docs/DECISIONS.md` is not swept (it is an append-only log of dated statements), and
neither are `results/` and `release/`.

No result figure is typed here. Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import statistics
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/training_claim_gate.py"
SCHEMA = "malha-v2-training-claim-1"
DECISION = "D155"
OUT = "results/v2_training_claim/training_claim.json"

ROWS = "results/v2/episodes_8b.jsonl"
POSTFIX = "results/v2/qwen8b_postfix_analysis.json"
ANALYSIS = "results/v2/analysis.json"
PREREG = "PRE-REGISTRATION-V2.md"
INPUTS = (ROWS, POSTFIX, ANALYSIS, PREREG)

GRPO, SFT, BASE = "qwen3-8b-v2-grpo", "qwen3-8b-v2-sft", "qwen3-8b-base"
ARMS = (BASE, SFT, GRPO)
ORIGIN_RULE = ("a finding with receipt_ids, or whose detail begins 'adjudicated ', is "
               "model-origin; every other finding is the deterministic pre-pass's")
# the sentence of the registration that fixes the shape target; the number is read, not typed
SHAPE_TARGET = re.compile(r"\*\*Shape targets:\*\*\s+median\s+≤\s*(\d+)\s+tool calls per episode")

MANIFEST = "paper/arxiv/MANIFEST.json"
TEX, PDF = "paper/malha.tex", "paper/malha.pdf"


class Stale(Exception):
    pass


# ------------------------------------------------------------------ artifact

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def model_origin(finding: dict) -> bool:
    return bool(finding.get("receipt_ids")) or finding.get("detail", "").startswith("adjudicated ")


def arm_summary(rows: list[dict]) -> dict:
    seeds = sorted(r["seed"] for r in rows)
    if len(set(seeds)) != len(seeds):
        raise Stale("an arm has two rows for one seed; an episode is not a world here")
    losses = [Decimal(r["neutral_loss"]) for r in rows]
    own = [sum(model_origin(f) for f in r["findings"]) for r in rows]
    return {
        "episodes": len(rows),
        "seed_first": seeds[0],
        "seed_last": seeds[-1],
        "seeds_contiguous": seeds == list(range(seeds[0], seeds[-1] + 1)),
        "noise": sorted({r["noise"] for r in rows}),
        "model_origin_findings": sum(own),
        "episodes_with_zero_model_origin_findings": sum(n == 0 for n in own),
        "rejected_flags": sum(r["n_rejected"] for r in rows),
        "wellformed_calls": sum(r["wellformed"] for r in rows),
        "episodes_with_at_most_one_wellformed_call": sum(r["wellformed"] <= 1 for r in rows),
        "median_tool_calls": statistics.median(r["n_tool_calls"] for r in rows),
        "mean_neutral_loss": str(sum(losses) / len(losses)),
    }


def cross_checks(root: Path, arms: dict, by_arm: dict) -> list[dict]:
    """The build answers to two committed files it did not write, or it stops."""
    out = []
    post = json.loads((root / POSTFIX).read_text())["arms"]
    for arm in sorted(post):
        mine, theirs = arms[arm], post[arm]
        pairs = {"n": mine["episodes"],
                 "zero_model_origin_rows": mine["episodes_with_zero_model_origin_findings"],
                 "model_origin_findings": mine["model_origin_findings"],
                 "rejected": mine["rejected_flags"],
                 "wellformed": mine["wellformed_calls"]}
        differ = sorted(k for k, v in pairs.items() if theirs[k] != v)
        if differ:
            raise Stale(f"{arm}: this build does not reproduce {POSTFIX} on {differ}")
        out.append({"file": POSTFIX, "arm": arm, "fields_equal": sorted(pairs)})
    if GRPO in post:
        raise Stale(f"{POSTFIX} now has the GRPO arm; read the count from it instead")
    analysis = json.loads((root / ANALYSIS).read_text())
    for arm in ARMS:
        cell = analysis["grid"]["neutral_r250"][f"{arm}|clean"]
        if (cell["n_worlds"] != arms[arm]["episodes"]
                or abs(Decimal(repr(cell["mean_loss"])) - Decimal(arms[arm]["mean_neutral_loss"])) > Decimal("0.005")):
            raise Stale(f"{arm}: the stored neutral_loss of the rows is not the mean of {ANALYSIS}")
        out.append({"file": ANALYSIS, "key": f"grid/neutral_r250/{arm}|clean",
                    "fields_equal": ["mean_loss", "n_worlds"]})
    h4 = analysis["h4"]["sft_minus_grpo"]
    equal = sum(by_arm[GRPO][s]["neutral_loss"] == by_arm[SFT][s]["neutral_loss"] for s in by_arm[GRPO])
    all_equal = equal == len(by_arm[GRPO])
    if all_equal != (h4["point"] == 0 and h4["ci95"] == [0, 0]) or h4["n_worlds"] != len(by_arm[GRPO]):
        raise Stale(f"the per-world loss comparison disagrees with {ANALYSIS} h4/sft_minus_grpo")
    out.append({"file": ANALYSIS, "key": "h4/sft_minus_grpo", "fields_equal": ["n_worlds", "point and interval are zero"]})
    return out


def build(root: Path = REPO) -> dict:
    rows = [json.loads(line) for line in (root / ROWS).read_text().splitlines() if line.strip()]
    if {r["arm"] for r in rows} != set(ARMS):
        raise Stale(f"{ROWS} no longer holds exactly the arms {ARMS}")
    by_arm = {a: {r["seed"]: r for r in rows if r["arm"] == a} for a in ARMS}
    arms = {a: arm_summary([r for r in rows if r["arm"] == a]) for a in ARMS}
    checks = cross_checks(root, arms, by_arm)
    if set(by_arm[GRPO]) != set(by_arm[SFT]):
        raise Stale("the GRPO and SFT arms are not on the same worlds")
    m = SHAPE_TARGET.search((root / PREREG).read_text())
    if not m:
        raise Stale(f"the shape-target sentence was not found in {PREREG}")
    threshold = int(m.group(1))
    g = arms[GRPO]
    return {
        "schema": SCHEMA,
        "script": SCRIPT,
        "decision": DECISION,
        "status": "POST HOC. A count of committed rows for a sentence that was typed by hand. "
                  "No episode was run or rescored; no registered reading is made or changed.",
        "inputs": {p: sha256(root / p) for p in INPUTS},
        "origin_rule": ORIGIN_RULE,
        "priced_loss": "the neutral_loss field each row carries (not recomputed here)",
        "arms": arms,
        "grpo_vs_sft": {
            "worlds": len(by_arm[GRPO]),
            "worlds_with_equal_neutral_loss": sum(
                by_arm[GRPO][s]["neutral_loss"] == by_arm[SFT][s]["neutral_loss"] for s in by_arm[GRPO]),
        },
        "shape_gate": {
            "source": PREREG,
            "median_tool_calls_at_most": threshold,
            "grpo_median_tool_calls": g["median_tool_calls"],
            "verdict": "pass" if g["median_tool_calls"] <= threshold else "fail",
        },
        "cross_checks": checks,
        "spans": [{"id": s.id, "file": s.file} for s in SPANS],
    }


def render(artifact: dict) -> str:
    return json.dumps(artifact, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


# ------------------------------------------------------------------ what the prose may say

UNITS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
         "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
         "nineteen")
TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")


def word(n: int) -> str:
    if n < 20:
        return UNITS[n]
    if n < 100:
        return TENS[n // 10 - 2] + ("" if n % 10 == 0 else "-" + UNITS[n % 10])
    raise Stale(f"{n} is not spelled out by this gate")


def num(x) -> str:
    return str(int(x)) if float(x) == int(x) else str(x)


class Claim:
    """The figures of the artifact, and the conditions under which the prose's words hold."""

    def __init__(self, a: dict):
        g, s = a["arms"][GRPO], a["arms"][SFT]
        self.zero = g["episodes_with_zero_model_origin_findings"]
        self.n = g["episodes"]
        self.count = f"{self.zero}/{self.n}"
        self.first, self.last = g["seed_first"], g["seed_last"]
        self.median = num(g["median_tool_calls"])
        self.threshold = num(a["shape_gate"]["median_tool_calls_at_most"])
        self.collapsed = g["episodes_with_at_most_one_wellformed_call"]
        self.sft_n = s["episodes"]
        self.unsupported = []
        for words, holds in (
            ("zero model-origin findings (GRPO)", g["model_origin_findings"] == 0 and self.zero == self.n),
            ("zero rejected flags (GRPO)", g["rejected_flags"] == 0),
            ("exactly matches SFT priced loss",
             a["grpo_vs_sft"]["worlds_with_equal_neutral_loss"] == a["grpo_vs_sft"]["worlds"] == self.n),
            ("fails the shape gate", a["shape_gate"]["verdict"] == "fail"),
            ("seeds are one contiguous range", g["seeds_contiguous"]),
            ("zero model-origin findings on all worlds (SFT)",
             s["model_origin_findings"] == 0 and s["episodes_with_zero_model_origin_findings"] == s["episodes"]),
        ):
            if not holds:
                self.unsupported.append(words)


class Span:
    """A stretch of prose between two anchors, the sentence it must carry, its label tokens."""

    def __init__(self, id: str, file: str, begin: str, end: str, sentence, labels=()):
        self.id, self.file, self.begin, self.end = id, file, begin, end
        self.sentence, self.labels = sentence, labels


def flat(text: str) -> str:
    return " ".join(text.split())


LABELS = (r"qwen3-8b[-\w]*", r"\b8B\b", r"\bv\d\b", r"\\S\\ref\{[^}]*\}", r"\bD\d{3}\b", r"\bH\d\b")

SPANS = (
    Span("readme_training_evidence", "README.md",
         "## Training evidence", "## Repository notes",
         lambda c: f"the locked-test policy emits zero model-origin findings in {c.count} episodes, "
                   "exactly matches SFT priced loss, and fails the pre-registered shape gate"),
    Span("abstract_trainability", TEX,
         "Separately (8B trainability)", "Worlds, code, trajectories",
         lambda c: f"its locked-test policy emits zero model-origin findings in {c.count} episodes, "
                   "exactly matches SFT priced loss, and fails the pre-registered horizon-shape gate"),
    Span("paper_trainability_summary", TEX,
         "Within those limits, corrected ledger-shaped GRPO", "Because the measurement is one",
         lambda c: "the locked-test policy emits zero ledger-receipted model-origin findings in "
                   f"{c.count} episodes, exactly matches SFT priced loss, and fails the pre-registered "
                   rf"shape gate ({c.median} median tool calls versus the required $\leq {c.threshold}$)"),
    Span("paper_limitations_h4", TEX,
         "Its negative result is nevertheless behaviorally", "Finally, there is no human accountant",
         lambda c: f"zero model-origin findings in {c.count} locked episodes, exact SFT-equivalent "
                   "priced loss, and failure of the shape gate"),
    Span("paper_appendix_sft", TEX,
         "confirmatory for 8B trainability in general:", "model-origin findings in",
         lambda c: f"across all {word(c.sft_n)} test worlds it emits \\emph{{zero}}"),
    Span("paper_appendix_grpo_count", TEX,
         "The locked-test result is nevertheless negative.", "on every world",
         lambda c: f"Across seeds {c.first}--{c.last}, \\texttt{{qwen3-8b-v2-grpo}} emits \\emph{{zero}} "
                   f"ledger-receipted model-origin findings in {c.count} episodes and zero rejected "
                   "flags; its priced loss is byte-for-byte identical to SFT"),
    Span("paper_appendix_grpo_shape", TEX,
         "pre-registered shape gate before any positive interpretation", "but the dominant failure",
         lambda c: f"median episode length is {c.median} tool calls against the required "
                   rf"$\leq {c.threshold}$. {word(c.collapsed).capitalize()} episodes collapse to one "
                   "or zero well-formed calls"),
    Span("blog_8b_training", "paper/blog.md",
         "## 8B training", "## ",
         lambda c: f"the locked-test policy emits zero model-origin findings in {c.count} episodes, "
                   "exactly matches SFT priced loss, and fails the pre-registered shape gate"),
    Span("training_diagnostic", "docs/TRAINING_DIAGNOSTIC.md",
         "Accordingly, the paper may report", "A future confirmatory version",
         lambda c: f"the evaluated policy emits zero model-origin findings in {c.count} locked "
                   "episodes, exactly matches SFT priced loss, and fails the shape gate"),
    Span("v2_status_behavior", "docs/V2_STATUS.md",
         "- Behavior: zero ledger-receipted", "well-formed call",
         lambda c: f"zero ledger-receipted model-origin findings in {c.count} GRPO episodes, zero "
                   f"rejected flags, median {c.median} tool calls (shape gate requires <={c.threshold}), "
                   f"{c.collapsed} rows with <=1 well-formed call"),
)

# where a restatement of the count would be read by somebody; DECISIONS.md is a dated log
SWEEP = ("README.md", "CITATION.cff", ".zenodo.json", "paper/*.tex", "paper/*.md", "docs/*.md")
NOT_SWEPT = ("docs/DECISIONS.md",)
RESTATEMENT = re.compile(r"model-origin findings in (\d+/\d+)")
NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def locate(text: str, span: Span) -> tuple[int, int] | None:
    i = text.find(span.begin)
    if i < 0:
        return None
    j = text.find(span.end, i + len(span.begin))
    return (i, j + len(span.end)) if j >= 0 else None


def read_prose(root: Path = REPO) -> dict[str, str]:
    files = {s.file for s in SPANS}
    for pattern in SWEEP:
        files |= {p.relative_to(root).as_posix() for p in root.glob(pattern)}
    return {f: flat((root / f).read_text()) for f in sorted(files - set(NOT_SWEPT)) if (root / f).is_file()}


def prose_findings(artifact: dict, prose: dict[str, str]) -> list[str]:
    """Empty when every span says what the artifact says and nothing else restates it."""
    claim = Claim(artifact)
    bad = [f"the artifact no longer supports the words '{w}'; the sentence cannot be spelled"
           for w in claim.unsupported]
    covered: dict[str, list[tuple[int, int]]] = {}
    for span in SPANS:
        text = prose.get(span.file)
        at = locate(text, span) if text is not None else None
        if at is None:
            bad.append(f"{span.id}: the span is not in {span.file} (anchors moved or text removed)")
            continue
        covered.setdefault(span.file, []).append(at)
        body = text[at[0]:at[1]]
        if not claim.unsupported:
            sentence = flat(span.sentence(claim))
            if sentence not in body:
                bad.append(f"{span.id}: {span.file} does not carry the artifact's sentence: {sentence!r}")
            allowed = set(NUMBER.findall(sentence))
            rest = body
            for label in (*LABELS, *span.labels):
                rest = re.sub(label, " ", rest)
            for typed in NUMBER.findall(rest):
                if typed not in allowed:
                    bad.append(f"{span.id}: {span.file} types {typed!r}, which the artifact does not hold")
    for file, text in prose.items():
        for m in RESTATEMENT.finditer(text):
            if not any(a <= m.start() < b for a, b in covered.get(file, [])):
                bad.append(f"{file}: restates the count ({m.group(1)}) outside a registered span: "
                           f"...{text[max(0, m.start() - 60):m.end() + 20]}...")
    return bad


# ------------------------------------------------------------------ stale paper

PDF_COUNT = re.compile(r"model-?\s?origin findings in (\d+/\d+)")


def pdf_text(pdf: Path) -> str | None:
    if shutil.which("pdftotext") is None:
        return None
    r = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise Stale(f"pdftotext failed on {pdf}")
    return flat(r.stdout)


def paper_findings(artifact: dict, root: Path = REPO, text: str | None | bool = False) -> tuple[list[str], str]:
    """The PDF a reader opens is the one compiled from the source the gate read."""
    bad = []
    manifest = json.loads((root / MANIFEST).read_text())
    if manifest["package"]["files"]["malha.tex"]["sha256"] != sha256(root / TEX):
        bad.append(f"{TEX} is not the source {MANIFEST} was built from: the committed PDF may be stale")
    if manifest["verification"]["committed_pdf_sha256"] != sha256(root / PDF):
        bad.append(f"{PDF} is not the PDF {MANIFEST} records")
    if text is False:
        text = pdf_text(root / PDF)
    if text is None:
        return bad, "pdftotext not installed: the PDF text was not read; the two hashes above were"
    claim = Claim(artifact)
    tex = flat((root / TEX).read_text())
    in_source = len(RESTATEMENT.findall(tex))
    in_pdf = PDF_COUNT.findall(text)
    if len(in_pdf) != in_source:
        bad.append(f"{PDF} states the count {len(in_pdf)} times, {TEX} {in_source} times")
    for other in sorted(set(in_pdf) - {claim.count}):
        bad.append(f"{PDF} prints {other}, the artifact holds {claim.count}")
    return bad, f"pdftotext read {PDF}: the count is printed {len(in_pdf)} times"


# ------------------------------------------------------------------ command line

def check(root: Path = REPO) -> list[str]:
    artifact = build(root)
    bad = []
    out = root / OUT
    if not out.is_file() or out.read_text() != render(artifact):
        bad.append(f"{OUT} is not the file this build writes (run make training-claim)")
    bad += prose_findings(artifact, read_prose(root))
    paper_bad, note = paper_findings(artifact, root)
    print(f"training-claim-check: {note}")
    return bad + paper_bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if anything is stale")
    args = ap.parse_args()
    try:
        if args.check:
            bad = check()
            for line in bad:
                print(f"FAIL {line}")
            a = json.loads((REPO / OUT).read_text()) if (REPO / OUT).is_file() else None
            if not bad:
                print(f"training-claim-check: ok, {len(SPANS)} spans carry the count of {OUT} "
                      f"({Claim(a).count})")
            return 1 if bad else 0
        artifact = build()
        (REPO / OUT).parent.mkdir(parents=True, exist_ok=True)
        (REPO / OUT).write_text(render(artifact))
        print(f"wrote {OUT}: {Claim(artifact).count} GRPO episodes without a model-origin finding")
        return 0
    except Stale as e:
        print(f"FAIL {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
