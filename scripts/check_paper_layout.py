"""Layout checks for paper/malha.tex. No number in the paper is read or written here.

Static checks (no TeX needed):
  * every \\label is cited by \\ref or \\pageref, except labels of unnumbered headings;
  * every table and figure float has a caption and a label;
  * a column specification passed to a v2.2 table hook has as many columns as the
    tabular in the generated file it replaces, so the hook can change how a table
    wraps but cannot drop, add or reorder a column.

Log checks (--log path/to/malha.log, after a full compile):
  * no undefined or multiply-defined reference, no overfull box;
  * every generated table reports a MALHA-TABLE line, and none is scaled below
    --min-scale of its type size.

    uv run python scripts/check_paper_layout.py [--log /tmp/build/malha.log]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAPER = REPO / "paper"
UNNUMBERED = {"sec:availability"}
FLOATS = ("table", "figure", "sidewaystable")
HOOK = re.compile(
    r"\\vtwotwo(?:wide)?table\[([^\]]+)\]\{(tables/[A-Za-z0-9_]+)\}"
    r"|\\vtwotwolongtable\{(tables/[A-Za-z0-9_]+)\}\{((?:[^{}]|\{[^{}]*\})+)\}"
)
MEASURE = re.compile(r"MALHA-TABLE (\S+) natural=([\d.]+)pt avail=([\d.]+)pt")


def uncommented(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in text.splitlines())


def columns(spec: str) -> int:
    """Number of columns in a tabular preamble built from l, r, c, p{}, L{}, R{}."""
    spec = re.sub(r"[@!><]\{(?:[^{}]|\{[^{}]*\})*\}", "", spec)
    spec = re.sub(r"\{[^{}]*\}", "", spec)
    return len(re.findall(r"[lrcpLR]", spec))


def file_spec(table: Path) -> str:
    m = re.search(r"\\begin\{tabular\}\{(.*)\}\s*$", table.read_text(), re.MULTILINE)
    if not m:
        raise SystemExit(f"{table}: no tabular preamble found")
    return m.group(1)


def static_problems(tex: str) -> list[str]:
    out: list[str] = []
    # "#" is a macro parameter inside a hook definition, not a label
    labels = [x for x in re.findall(r"\\label\{([^}]+)\}", tex) if "#" not in x]
    cited: set[str] = set()
    for group in re.findall(r"\\(?:page)?ref\{([^}]+)\}", tex):
        cited.update(x.strip() for x in group.split(","))
    # the long-table hook takes its label as an argument
    labels += re.findall(r"\\vtwotwolongtable\{[^}]*\}\{(?:[^{}]|\{[^{}]*\})+\}%?\s*\{[^}]*\}\{([^}]+)\}", tex)
    dup = sorted({x for x in labels if labels.count(x) > 1})
    out += [f"label defined twice: {x}" for x in dup]
    out += [f"label never referenced: {x}" for x in labels
            if x not in cited and x not in UNNUMBERED]
    out += [f"reference to a missing label: {x}" for x in sorted(cited - set(labels))]
    for env in FLOATS:
        for body in re.findall(rf"\\begin\{{{env}\}}(.*?)\\end\{{{env}\}}", tex, re.DOTALL):
            if "\\caption" not in body or "\\label" not in body:
                out.append(f"{env} without caption or label: {body.strip()[:60]!r}")
    for m in HOOK.finditer(tex):
        spec, name = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        path = PAPER / f"{name}.tex"
        if not path.exists():
            out.append(f"{name}: hook has a column spec but the file is missing")
            continue
        want, got = columns(file_spec(path)), columns(spec)
        if want != got:
            out.append(f"{name}: hook spec has {got} columns, generated file has {want}")
    return out


def log_problems(log: str, tex: str, min_scale: float) -> tuple[list[str], list[str]]:
    out: list[str] = []
    report: list[str] = []
    for ln in log.splitlines():
        if ln.startswith("Overfull"):
            out.append(ln)
        if "LaTeX Warning" in ln and ("undefined" in ln or "multiply" in ln):
            out.append(ln)
    measured = {}
    for name, natural, avail in MEASURE.findall(log.replace("\n", "")):
        nat, av = float(natural), float(avail)
        measured[name] = 1.0 if nat <= av else av / nat
    hooked = set(re.findall(r"\\vtwotwo(?:wide|long)?table(?:\[[^\]]*\])?\{(tables/[A-Za-z0-9_]+)\}", tex))
    out += [f"{n}: no MALHA-TABLE line in the log" for n in sorted(hooked - set(measured))]
    for name, scale in sorted(measured.items(), key=lambda kv: kv[1]):
        report.append(f"{name:36s} scale {scale:.2f}")
        if scale < min_scale:
            out.append(f"{name}: scaled to {scale:.2f} of its type size (< {min_scale})")
    return out, report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--log", type=Path, help="malha.log from a complete compile")
    ap.add_argument("--min-scale", type=float, default=0.8)
    args = ap.parse_args()
    tex = uncommented((PAPER / "malha.tex").read_text())
    problems = static_problems(tex)
    if args.log:
        more, report = log_problems(args.log.read_text(errors="replace"), tex, args.min_scale)
        problems += more
        print("\n".join(report))
    for p in problems:
        print("FAIL", p)
    print(f"{len(problems)} layout problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
