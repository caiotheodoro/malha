"""Claim and readability audit of README.md, paper/blog.md, llms.txt and paper/malha.tex.

POST HOC (the decision entry is named in docs/CLAIM_READABILITY_AUDIT.md). It reads
committed files only: no world, no episode, no model call, no TeX run. It scores nothing
and changes no registered reading. What it holds the prose to:

  strong_floor_reading  where the legacy strong-floor means are quoted beside the best
                        agent's, the passage says which paired contrasts are resolved,
                        in the words this script derives from results/v2/analysis.json
  blog_amounts          every R$ amount of the blog's two legacy sections is a figure of
                        that file, and the figures the file fixes are all there
  retracted_in_place    a paragraph that says the pixel agent was ahead of the naive
                        ocr_rules floor on noisy scans says in the same paragraph that
                        the reading is of the legacy pool or did not replicate
  strength_words        "decisive(ly)" needs a contrast of the analysis file whose
                        interval excludes zero (declared below); in the paper source
                        only, an interval printed in the same paragraph whose two ends
                        have one sign is accepted instead (a paragraph, not the sentence:
                        the weaker of the two readings)
  caption_status        the caption of every float that carries a reading says what the
                        reading is (exploratory, post hoc, legacy, leak-exposed,
                        diagnostic); floats that carry none are exempt by name
  stale_drafts          the November drafts under docs/ open with a notice that they are
                        superseded, and the README says the sources are still there
  typed_figures_v21     every figure with a thousands separator typed in the v2.1 results
                        section is a rounded value of results/v2/analysis.json or of
                        results/v2/citation_stuffing.json, or a declared parameter
                        (membership only: it catches a mistyped digit, not a figure
                        attached to the wrong arm)
  figures               every included figure exists and names a generator; a file in
                        paper/figures that no float includes is declared; the v1 copies
                        are byte copies of what the old generators wrote

    uv run python scripts/claim_readability_audit.py            # write the two files
    uv run python scripts/claim_readability_audit.py --check    # write nothing

Exit 0: every rule holds and the committed files are current. 1: the committed files are
not what this script writes. 2: a rule fails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT_JSON = "results/audit/claim_readability/claim_readability.json"
OUT_MD = "docs/CLAIM_READABILITY_AUDIT.md"
ANALYSIS = "results/v2/analysis.json"
STUFFING = "results/v2/citation_stuffing.json"
TEX = "paper/malha.tex"
PROSE = ("README.md", "paper/blog.md", "llms.txt")
NOISES = (("clean", "clean"), ("mild_scan", "mild"), ("noisy_scan", "noisy"))
FLOOR, AGENT = "ocr_rules_book4", "agent_v2_vlm+glm-flash"
V1 = "agent_v1_postd042+glm-flash"

STATUS = re.compile(
    r"exploratory|post[- ]hoc|leak|diagnostic|legacy|did not replicate|no reading", re.IGNORECASE)
# floats that carry no reading of a contrast: what was built, counted or paid
NO_READING = {
    "fig:pipeline": "a drawing of the pipeline",
    "tab:v22design": "the design, from the registration and the pool manifests",
    "tab:v22inventory": "the scan inventory and the oracle gate of the pool",
    "tab:v22costs": "measured token cost",
    "tab:v22completeness": "which cells were run",
    "tab:v2costs": "measured token cost",
    "tab:provtags": "the tag audit",
    "tab:taxonomy": "the taxonomy",
}
# "decisive(ly)": an anchor inside the sentence, and the contrasts that must exclude zero
STRENGTH = {
    "beat that naive floor decisively on noisy scans": [f"ocr_minus_{AGENT}|noisy_scan"],
    "decisively lower-loss on clean and mild scans": [
        f"book4_minus_{AGENT}|clean", f"book4_minus_{AGENT}|mild_scan"],
    "This is decisive only for the noisy-scan endpoint": [f"ocr_minus_{AGENT}|noisy_scan"],
    "the deterministic floor is decisively lower-loss": [
        f"book4_minus_{AGENT}|clean", f"book4_minus_{AGENT}|mild_scan"],
    "also decisively worse than \\texttt{malha\\_rules}": [f"rules_minus_{V1}|clean"],
    "advantage is decisive only against naive OCR": [f"ocr_minus_{AGENT}|noisy_scan"],
    "is decisively worse than \\texttt{malha\\_rules} (R\\$15{,}719": [
        "rules_minus_qwen3-8b-v2-grpo|clean"],
}
RETRACTED = re.compile(r"na[iï]ve[^.]{0,60}ocr\\?_rules|ocr\\?_rules[^.]{0,40}na[iï]ve|na[iï]ve OCR", re.IGNORECASE)
AHEAD = re.compile(r"\bbeats?\b|\bbeat\b|ahead of|overtook|advantage|separated ahead", re.IGNORECASE)
QUALIFIED = re.compile(
    r"did not replicate|not replicate|withdrawn|retract|changed sign|legacy|lose their sign", re.IGNORECASE)
DRAFTS = ("docs/ARTICLE.md", "docs/article/malha-paper.md", "docs/article/malha.tex")
DRAFT_NOTICE = "SUPERSEDED DRAFT"
HYGIENE = "the sources of that draft are still under `docs/article/`, each marked superseded"
V21_SECTION = (r"\section{v2 results, D033 harness audit, and v2.1 separation}",
               r"\section{v2.2: an exploratory rerun on a regenerated pool}")
PARAMETERS = {"1,500": "false-positive rework cost of the sensitivity grid (R$1,500)",
              "10,000": "bootstrap resamples"}
NOT_INCLUDED = {
    "fig7_v22_regime_boundary.pdf": "paper/V22_HOOKS.md",
    "fig5_v21_noise_crossover.png": "PNG twin of the included PDF",
}
V1_COPIES = ("fig1_pipeline.pdf", "fig2_regime_map.pdf", "fig3_failure_geometry.pdf",
             "fig4_collapse.pdf")
GENERATOR_DIRS = ("scripts", "paper", "docs/article")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def flat(s: str) -> str:
    return " ".join(s.split())


def uncommented(tex: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*", "", ln) for ln in tex.splitlines())


def brl(x: float) -> str:
    return f"{abs(round(x)):,}"


def signed(x: float) -> str:
    return f"{'+' if round(x) >= 0 else '-'}{brl(x)}"


def md_contrast(c: dict) -> str:
    return f"{signed(c['point'])} [{signed(c['ci95'][0])}, {signed(c['ci95'][1])}]"


def tex_num(s: str) -> str:
    return s.replace(",", "{,}")


def join_words(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def legacy(root: Path) -> dict:
    a = json.loads((root / ANALYSIS).read_text())
    grid, con = a["grid"]["neutral_r250"], a["contrasts"]
    rows = []
    for key, word in NOISES:
        c = con[f"book4_minus_{AGENT}|{key}"]
        rows.append({
            "noise": word, "floor": brl(grid[f"{FLOOR}|{key}"]["mean_loss"]),
            "agent": brl(grid[f"{AGENT}|{key}"]["mean_loss"]),
            "floor_minus_agent": md_contrast(c), "n_worlds": c["n_worlds"],
            "resolved": bool(c["excludes_zero"]),
        })
    yes = [r["noise"] for r in rows if r["resolved"]]
    no = [r["noise"] for r in rows if not r["resolved"]]
    if yes and no:
        clause = f"resolved on {join_words(yes)} scans and not resolved on {join_words(no)} scans"
    elif yes:
        clause = f"resolved on {join_words(yes)} scans"
    else:
        clause = f"not resolved on {join_words(no)} scans"
    v1c = con[f"agentv1postd042_minus_{AGENT}|clean"]
    return {
        "source": ANALYSIS, "profile": "neutral_r250", "floor": FLOOR, "agent": AGENT,
        "rows": rows, "clause": clause,
        "v1_leakfree_mean": brl(grid[f"{V1}|clean"]["mean_loss"]),
        "v1_minus_v2": md_contrast(v1c), "v1_minus_v2_point": brl(v1c["point"]),
        "excludes_zero": {k: bool(con[k]["excludes_zero"])
                          for keys in STRENGTH.values() for k in keys},
    }


def section(text: str, begin: str, end: str) -> str | None:
    i = text.find(begin)
    if i < 0:
        return None
    j = text.find(end, i + len(begin))
    return text[i:j] if j >= 0 else text[i:]


def spans(root: Path, lg: dict) -> list[dict]:
    """Passages that quote the floor's three means beside the agent's."""
    readme, blog = (root / "README.md").read_text(), (root / "paper/blog.md").read_text()
    tex = uncommented((root / TEX).read_text())
    floor = [r["floor"] for r in lg["rows"]]
    md_rows = [f"{r['floor_minus_agent']} on {r['noise']}" for r in lg["rows"]]
    tex_triple = "/".join("R\\$" + tex_num(x) for x in floor)
    return [
        {"id": "readme_v21_block", "file": "README.md",
         "text": section(readme, "### v2.1, legacy pool only", "## What is measured"),
         "quotes": f"R${' / R$'.join(floor)}", "needs": [lg["clause"], *md_rows]},
        {"id": "blog_corrected_headline", "file": "paper/blog.md",
         "text": section(blog, "## Corrected headline", "## Leak correction"),
         "quotes": f"R${'/R$'.join(floor)}", "needs": [lg["clause"], *md_rows]},
        {"id": "abstract", "file": TEX,
         "text": section(tex, r"\begin{abstract}", r"\end{abstract}"),
         "quotes": tex_triple, "needs": [lg["clause"]]},
        {"id": "conclusion", "file": TEX,
         "text": section(tex, r"\section{Conclusion}", r"\phantomsection"),
         "quotes": "four visible-artifact auditor rules added to the OCR floor",
         "needs": [lg["clause"]]},
        {"id": "introduction", "file": TEX,
         "text": section(tex, r"\section{Introduction}", r"\section{Related work}"),
         "quotes": "floor remains ahead of", "needs": [lg["clause"]]},
    ]


def check_strong_floor(root: Path, lg: dict) -> list[str]:
    bad = []
    for s in spans(root, lg):
        if s["text"] is None:
            bad.append(f"{s['file']}: span {s['id']} not found")
            continue
        text = flat(s["text"])
        if flat(s["quotes"]) not in text:
            bad.append(f"{s['file']} ({s['id']}): does not quote `{s['quotes']}`")
        bad += [f"{s['file']} ({s['id']}): quotes the strong-floor means without `{n}`"
                for n in s["needs"] if n not in text]
    return bad


def check_blog_amounts(root: Path, lg: dict) -> list[str]:
    blog = (root / "paper/blog.md").read_text()
    text = section(blog, "## Corrected headline", "## Scan modality")
    if text is None:
        return ["paper/blog.md: the legacy sections were not found"]
    want = {r["floor"] for r in lg["rows"]} | {r["agent"] for r in lg["rows"]}
    want |= {lg["v1_leakfree_mean"], lg["v1_minus_v2_point"]}
    have = set(re.findall(r"R\$([0-9][0-9,]*[0-9])", text))
    bad = [f"paper/blog.md: R${x} is not a figure of {ANALYSIS}" for x in sorted(have - want)]
    bad += [f"paper/blog.md: R${x} of {ANALYSIS} is not quoted" for x in sorted(want - have)]
    if f"+R${lg['v1_minus_v2'][1:]}" not in flat(text):
        bad.append(f"paper/blog.md: the leak-free contrast is not `+R${lg['v1_minus_v2'][1:]}`")
    return bad


def paragraphs(text: str) -> list[tuple[int, str]]:
    out, line = [], 1
    for block in re.split(r"\n[ \t]*\n", text):
        if block.strip():
            out.append((line + (len(block) - len(block.lstrip("\n"))), flat(block)))
        line += block.count("\n") + 2
    return out


def read_all(root: Path) -> dict[str, str]:
    d = {f: (root / f).read_text() for f in PROSE}
    d[TEX] = uncommented((root / TEX).read_text())
    return d


def check_retracted(root: Path) -> tuple[list[str], list[dict]]:
    bad, seen = [], []
    for f, text in read_all(root).items():
        for line, p in paragraphs(text):
            hit = False
            for s in re.split(r"(?<=[.;])\s+", p):
                if RETRACTED.search(s) and AHEAD.search(s) and re.search(r"nois", s, re.IGNORECASE):
                    hit = True
            if hit:
                ok = bool(QUALIFIED.search(p))
                seen.append({"file": f, "line": line, "qualified": ok})
                if not ok:
                    bad.append(f"{f}:{line}: the pixel agent ahead of the naive OCR floor on noisy "
                               "scans, with no word in the paragraph that it is a legacy-pool "
                               "reading or did not replicate")
    return bad, seen


INTERVAL = re.compile(r"\[\s*([+\-−])?\s*[\d,.]+\s*,\s*([+\-−])?\s*[\d,.]+\s*\]")


def one_sign_interval(p: str) -> bool:
    q = p.replace("$-$", "-").replace("{,}", ",").replace("$", "")
    return any((a or "+") == (b or "+") or {a, b} <= {"-", "−"} for a, b in INTERVAL.findall(q))


def check_strength(root: Path, lg: dict) -> tuple[list[str], list[dict]]:
    bad, seen = [], []
    for f, text in read_all(root).items():
        for line, p in paragraphs(text):
            for m in re.finditer(r"[^.]*\bdecisive(?:ly)?\b[^.]*", p, re.IGNORECASE):
                s = m.group(0).strip()
                anchor = next((a for a in STRENGTH if a in p and
                               (a in s or s in a or a.split()[0] in s)), None)
                if anchor is not None and anchor in p[max(0, m.start() - 200):m.end() + 200]:
                    keys = STRENGTH[anchor]
                    ok = all(lg["excludes_zero"][k] for k in keys)
                    seen.append({"file": f, "line": line, "evidence": "contrast", "keys": keys,
                                 "ok": ok})
                    if not ok:
                        bad.append(f"{f}:{line}: `decisive` over a contrast of {ANALYSIS} whose "
                                   f"interval includes zero ({', '.join(keys)})")
                elif f == TEX and (one_sign_interval(p) or
                                   re.search(r"intervals? (separated|excluding zero)", p)):
                    seen.append({"file": f, "line": line, "evidence": "interval in the paragraph",
                                 "ok": True})
                else:
                    seen.append({"file": f, "line": line, "evidence": "none", "ok": False})
                    bad.append(f"{f}:{line}: `decisive` with no declared contrast and no interval "
                               f"of one sign in the paragraph: {s[:90]}")
    return bad, seen


FLOAT = re.compile(r"\\begin\{(figure|table|sidewaystable)\}(.*?)\\end\{\1\}", re.DOTALL)


def braced(text: str, start: int) -> str:
    depth, i = 1, start
    while depth and i < len(text):
        depth += {"{": 1, "}": -1}.get(text[i], 0) if text[i - 1] != "\\" else 0
        i += 1
    return text[start:i - 1]


def table_shape(path: Path) -> dict:
    if not path.is_file():
        return {"exists": False}
    body = path.read_text()
    rows = [ln for ln in body.splitlines() if ln.rstrip().endswith(r"\\")]
    cols = max((len(re.split(r"(?<!\\)&", ln)) for ln in rows), default=0)
    return {"exists": True, "rows": len(rows), "columns": cols,
            "generated_header": bool(re.match(r"\s*%.*(generated|do not hand-edit)", body, re.IGNORECASE))}


def floats(root: Path) -> list[dict]:
    tex = uncommented((root / TEX).read_text())
    out = []
    for m in FLOAT.finditer(tex):
        body = m.group(2)
        cap = body.find(r"\caption{")
        caption = flat(braced(body, cap + len(r"\caption{"))) if cap >= 0 else ""
        long = re.search(r"\\vtwotwolongtable\{(tables/\w+)\}", body)
        label = re.search(r"\\label\{([^}]*)\}", body)
        src = re.search(r"\{(tables/\w+|figures/\w+)(?:\.pdf)?\}", body)
        row = {"label": label.group(1) if label else None, "kind": m.group(1),
               "line": tex[:m.start()].count("\n") + 1,
               "source": (long or src).group(1) if (long or src) else None,
               "caption_words": len(caption.split()),
               "status_word": (STATUS.search(caption) or [None])[0],
               "scaled_to_width": r"\resizebox" in body or m.group(1) == "sidewaystable"}
        if row["source"] and row["source"].startswith("tables/"):
            row.update(table_shape(root / "paper" / (row["source"] + ".tex")))
        out.append(row)
    return out


def check_captions(fl: list[dict]) -> list[str]:
    bad = []
    for r in fl:
        if r["status_word"] is None and r["label"] not in NO_READING:
            bad.append(f"{TEX}:{r['line']}: the caption of {r['label']} does not say what its "
                       "reading is (exploratory, post hoc, legacy, leak-exposed, diagnostic)")
    bad += [f"NO_READING names {k}, which is not a float of the paper"
            for k in NO_READING if k not in {r["label"] for r in fl}]
    return bad


def check_drafts(root: Path) -> list[str]:
    bad = []
    for f in DRAFTS:
        p = root / f
        if p.is_file() and DRAFT_NOTICE not in "\n".join(p.read_text().splitlines()[:12]):
            bad.append(f"{f}: an old draft with no `{DRAFT_NOTICE}` notice in its first lines")
    old = [f for f in DRAFTS if (root / f).is_file()]
    if old and HYGIENE not in flat((root / "README.md").read_text()):
        bad.append(f"README.md: does not say `{HYGIENE}` while {len(old)} draft sources remain")
    return bad


def numbers_of(root: Path) -> set[str]:
    vals: set[str] = set()

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, (int, float)) and not isinstance(o, bool):
            vals.add(brl(o))

    for f in (ANALYSIS, STUFFING):
        walk(json.loads((root / f).read_text()))
    return vals


def check_typed(root: Path) -> tuple[list[str], dict]:
    tex = uncommented((root / TEX).read_text())
    sec = section(tex, *V21_SECTION)
    if sec is None:
        return [f"{TEX}: the v2.1 results section was not found"], {}
    typed = re.findall(r"(?<![\w.])(\d{1,3}(?:,\d{3})+)(?!\d)", sec.replace("{,}", ","))
    known = numbers_of(root)
    missing = sorted({t for t in typed if t not in known and t not in PARAMETERS})
    used = sorted({t for t in typed if t not in known and t in PARAMETERS})
    bad = [f"{TEX} (v2.1 results section): {t} is not a rounded value of {ANALYSIS} or {STUFFING}"
           for t in missing]
    return bad, {"typed": len(typed), "distinct": len(set(typed)),
                 "declared_parameters_used": used, "not_found": missing}


def check_figures(root: Path, fl: list[dict]) -> tuple[list[str], list[dict]]:
    bad, rows = [], []
    included = {r["source"].split("/")[1] + ".pdf" for r in fl
                if r["source"] and r["source"].startswith("figures/")}
    sources = {}
    for d in GENERATOR_DIRS:
        for p in sorted((root / d).glob("*.py")):
            sources[p.relative_to(root).as_posix()] = p.read_text()
    me = "scripts/claim_readability_audit.py"
    for p in sorted((root / "paper/figures").iterdir()):
        stem = p.stem
        gens = sorted(f for f, s in sources.items() if stem in s and f != me)
        row = {"file": p.name, "included": p.name in included, "generators": gens,
               "sha256": sha256(p)}
        if p.name in V1_COPIES:
            twin = root / "docs/article" / p.name
            row["byte_copy_of"] = twin.relative_to(root).as_posix()
            if not twin.is_file() or sha256(twin) != row["sha256"]:
                bad.append(f"paper/figures/{p.name} is not the file {row['byte_copy_of']}")
        if not row["included"]:
            row["declared"] = NOT_INCLUDED.get(p.name)
            if row["declared"] is None:
                bad.append(f"paper/figures/{p.name} is in no float and is not declared")
            elif row["declared"].endswith(".md") and \
                    p.name not in (root / row["declared"]).read_text():
                bad.append(f"{row['declared']} does not name {p.name}")
        if not gens:
            bad.append(f"paper/figures/{p.name}: no script under {', '.join(GENERATOR_DIRS)} names it")
        rows.append(row)
    bad += [f"{TEX} includes figures/{f}, which is not in paper/figures"
            for f in sorted(included - {r["file"] for r in rows})]
    return bad, rows


def build(root: Path = REPO) -> dict:
    lg = legacy(root)
    fl = floats(root)
    retracted, retracted_seen = check_retracted(root)
    strength, strength_seen = check_strength(root, lg)
    typed, typed_count = check_typed(root)
    figs, fig_rows = check_figures(root, fl)
    checks = [
        ("strong_floor_reading", check_strong_floor(root, lg)),
        ("blog_amounts", check_blog_amounts(root, lg)),
        ("retracted_in_place", retracted),
        ("strength_words", strength),
        ("caption_status", check_captions(fl)),
        ("stale_drafts", check_drafts(root)),
        ("typed_figures_v21", typed),
        ("figures", figs),
    ]
    read = sorted({*PROSE, TEX, ANALYSIS, STUFFING, "paper/V22_HOOKS.md",
                   *(f for f in DRAFTS if (root / f).is_file())})
    return {
        "schema": "malha.claim_readability/1",
        "status": "post hoc; reads committed files; no registered reading is changed",
        "inputs": {f: sha256(root / f) for f in read},
        "legacy_strong_floor": lg,
        "checks": [{"id": i, "ok": not bad, "findings": bad} for i, bad in checks],
        "retracted_reading_paragraphs": retracted_seen,
        "strength_word_uses": strength_seen,
        "typed_figures_v21": typed_count,
        "floats": fl,
        "floats_without_a_reading": NO_READING,
        "figures": fig_rows,
        "not_checked": [
            ("the v1 sections of the paper (capability, slice, taxonomy): their typed figures "
            "are read against no artifact by this script"),
            ("whether a typed figure is attached to the right arm: typed_figures_v21 is "
            "membership in the set of rounded values only"),
            "the PDFs: this script reads paper/malha.tex, not paper/malha.pdf",
            "the appendix and the v2.2 section's wording around its generated macros",
        ],
    }


def render(r: dict) -> str:
    lg = r["legacy_strong_floor"]
    out = [
        "# Claim and readability audit (generated)", "",
        ("Generated by `scripts/claim_readability_audit.py` (`make claim-readability`); do not "
        "edit by hand. Post hoc (`docs/DECISIONS.md` D177): it reads committed files, runs no "
        "episode and changes no registered reading. `make claim-readability-check` fails when "
        "a rule below fails or when this file is not what the script writes."), "",
        "## Rules", "", "| rule | holds | findings |", "|---|---|---|"]
    for c in r["checks"]:
        out.append(f"| `{c['id']}` | {'yes' if c['ok'] else '**no**'} | "
                   f"{'<br>'.join(c['findings']) or 'none'} |")
    out += ["", "What each rule reads is in the script's docstring.", "",
            "## The legacy strong floor against the best pixel agent", "",
            (f"From `{lg['source']}` (profile `{lg['profile']}`; `{lg['floor']}` against "
            f"`{lg['agent']}`, BRL per world, 95% paired bootstrap over worlds). The passages "
            f"that quote the means must carry the clause: *{lg['clause']}*."), "",
            "| scans | floor mean | agent mean | floor minus agent | worlds | resolved |",
            "|---|---|---|---|---|---|"]
    out += [f"| {x['noise']} | {x['floor']} | {x['agent']} | {x['floor_minus_agent']} | "
            f"{x['n_worlds']} | {'yes' if x['resolved'] else 'no'} |" for x in lg["rows"]]
    out += ["", "## Uses of \"decisive\"", "", "| where | evidence | holds |", "|---|---|---|"]
    out += [f"| `{u['file']}:{u['line']}` | "
            f"{', '.join('`' + k.replace('|', ' / ') + '`' for k in u['keys']) if 'keys' in u else u['evidence']} | "
            f"{'yes' if u['ok'] else '**no**'} |" for u in r["strength_word_uses"]]
    out += ["", "## Paragraphs that state the withdrawn pixel reading", "",
            "| where | says legacy pool or not replicated |", "|---|---|"]
    out += [f"| `{u['file']}:{u['line']}` | {'yes' if u['qualified'] else '**no**'} |"
            for u in r["retracted_reading_paragraphs"]]
    t = r["typed_figures_v21"]
    out += ["", "## Typed figures of the v2.1 results section", "",
            (f"{t.get('typed', 0)} figures with a thousands separator are typed there "
            f"({t.get('distinct', 0)} distinct). Not a rounded value of the two files: "
            f"{', '.join(t.get('not_found', [])) or 'none'}. Declared parameters met: "
            f"{', '.join(t.get('declared_parameters_used', [])) or 'none'}. This is membership "
            "only."), "",
            "## Floats of the paper", "",
            ("Rows and columns are counted in the generated file; a caption with no status word "
            "is allowed only for the floats listed after the table."), "",
            "| line | label | source | rows | columns | scaled or rotated | caption words | status word |",
            "|---|---|---|---|---|---|---|---|"]
    out += [f"| {f['line']} | `{f['label']}` | `{f['source']}` | {f.get('rows', '')} | "
            f"{f.get('columns', '')} | {'yes' if f['scaled_to_width'] else 'no'} | "
            f"{f['caption_words']} | {f['status_word'] or '(none)'} |" for f in r["floats"]]
    out += ["", "No reading, so no status word asked: " +
            "; ".join(f"`{k}` ({v})" for k, v in r["floats_without_a_reading"].items()) + ".", "",
            "## Figure files", "", "| file | included | generator | note |", "|---|---|---|---|"]
    out += [f"| `{f['file']}` | {'yes' if f['included'] else 'no'} | "
            f"{', '.join('`' + g + '`' for g in f['generators']) or '(none)'} | "
            f"{'byte copy of `' + f['byte_copy_of'] + '`' if 'byte_copy_of' in f else ''}"
            f"{'declared: ' + f['declared'] if f.get('declared') else ''} |" for f in r["figures"]]
    out += ["", "## Not checked here", ""] + [f"- {x}" for x in r["not_checked"]] + [""]
    return "\n".join(out)


def dumps(r: dict) -> str:
    return json.dumps(r, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    r = build()
    failed = [c for c in r["checks"] if not c["ok"]]
    for c in failed:
        for f in c["findings"]:
            print(f"FAIL {c['id']}: {f}")
    stale = []
    for rel, text in ((OUT_JSON, dumps(r)), (OUT_MD, render(r))):
        p = REPO / rel
        if args.check:
            if not p.is_file() or p.read_text() != text:
                stale.append(rel)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
    for rel in stale:
        print(f"STALE {rel}: not what this script writes (make claim-readability)")
    if failed:
        return 2
    if stale:
        return 1
    print(f"claim-readability: {len(r['checks'])} rules hold; "
          f"{'checked' if args.check else 'wrote'} {OUT_JSON}, {OUT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
