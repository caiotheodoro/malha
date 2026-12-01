"""Preflight of paper/malha.tex and paper/malha.pdf before a submission is prepared.

Nothing here reads, writes or compares a result of the paper, and nothing is
submitted or uploaded. The script reports what a final read would otherwise
check by eye, from the files themselves:

  metadata    title, authors, ORCIDs, date and licences agree between the source,
              the PDF Info dictionary, CITATION.cff and .zenodo.json; the
              reference lists agree; the decision range printed in the paper
              ends at the last entry of docs/DECISIONS.md; the paper's abstract
              is measured against the length arXiv accepts in its abstract
              field, and so is the shorter abstract in CITATION.cff;
  macros      every generated macro the source uses is defined once, in a
              generated file; every generated table the source reads that has a
              counterpart under results/ is byte-identical to it; nothing in
              paper/tables or paper/figures is hand-written and unread;
  navigation  every table and figure after \\appendix is listed in the appendix
              guide with its page; (built) every float's caption is on the page
              the references print, numbering has no gap, every section has a
              PDF bookmark;
  package     the arXiv manifest matches the tracked sources and names the
              committed PDF; the committed release indexes are compared with
              the paper they were built from;
  layout      (built) the log has no error, warning, overfull box or undefined
              reference; every font is embedded (Type 3 fonts are listed); all pages
              have one size; the ink of every page stays inside a margin.

    uv run python scripts/paper_preflight.py            # build, check, write the report
    uv run python scripts/paper_preflight.py --check    # build, check, fail if the report differs
    uv run python scripts/paper_preflight.py --static   # no TeX: the static checks only
    uv run python scripts/paper_preflight.py --write-zenodo   # .zenodo.json references from refs.bib

The report is paper/arxiv/PREFLIGHT.json; docs/PAPER_PREFLIGHT.md is written from it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAPER = REPO / "paper"
TEX = PAPER / "malha.tex"
PDF = PAPER / "malha.pdf"
MANIFEST = PAPER / "arxiv" / "MANIFEST.json"
REPORT = PAPER / "arxiv" / "PREFLIGHT.json"
DOC = REPO / "docs" / "PAPER_PREFLIGHT.md"
MACRO_FILES = ("tables/v22_prose_macros.tex", "tables/v22_posthoc_macros.tex",
               "tables/provenance_macros.tex")
MACRO_USE = re.compile(r"\\((?:vtt|vph|prov)[A-Za-z]+)")
ARXIV_ABSTRACT_LIMIT = 1920   # characters, arXiv's metadata abstract field
MIN_MARGIN_PT = 54            # 0.75in at the sides and top; the source sets 1in margins
MIN_FOOT_PT = 36              # 0.5in at the foot, where the page number sits
RENDER_DPI = 36
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(cmd: list[str], cwd: Path = REPO) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=False, cwd=cwd, capture_output=True, text=True,
                          errors="replace")


def uncommented(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in text.splitlines())


def detex(s: str) -> str:
    """Plain text of a short TeX string (titles, names): no markup, single spaces."""
    s = s.replace(r"\\", " ").replace("~", " ")
    s = re.sub(r"\\(?:small|qquad|quad|normalsize|footnotesize)\b", " ", s)
    return " ".join(s.split())


def braced(text: str, start: int) -> str:
    """Contents of the brace group that opens at text[start]."""
    assert text[start] == "{"
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{" and text[i - 1] != "\\":
            depth += 1
        elif text[i] == "}" and text[i - 1] != "\\":
            depth -= 1
            if depth == 0:
                return text[start + 1:i]
    raise ValueError("unbalanced braces")


def arg_of(text: str, command: str) -> str:
    i = text.index(command + "{")
    return braced(text, i + len(command))


class Checks:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, group: str, name: str, ok: bool | None, detail) -> None:
        """ok True/False is a pass/fail; None records an observation that gates nothing."""
        status = "note" if ok is None else ("pass" if ok else "FAIL")
        self.rows.append({"group": group, "check": name, "status": status, "detail": detail})

    def failed(self) -> list[dict]:
        return [r for r in self.rows if r["status"] == "FAIL"]


# --------------------------------------------------------------------------- metadata

def simple_yaml(path: Path) -> dict:
    """The fields of CITATION.cff this script reads. CFF is YAML; the file uses only
    top-level scalars, a list of author maps, a list of keywords and one folded
    (>-) abstract, so a full YAML parser is not needed (none is in the lock)."""
    out: dict = {}
    key = None
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            key, _, val = line.partition(":")
            val = val.strip()
            if val == ">-":
                out[key] = ""
            elif val:
                out[key] = val.strip('"')
            else:
                out[key] = []
            continue
        body = line.strip()
        if isinstance(out[key], str):           # folded block
            out[key] = (out[key] + " " + body).strip()
        elif body.startswith("- ") and ":" not in body:
            out[key].append(body[2:].strip().strip('"'))
        else:
            if body.startswith("- "):
                out[key].append({})
                body = body[2:]
            k, _, v = body.partition(":")
            out[key][-1][k.strip()] = v.strip().strip('"')
    return out


def tex_metadata(tex: str) -> dict:
    title = detex(arg_of(tex, r"\title"))
    author = arg_of(tex, r"\author")
    names = [detex(n) for n in author.split(r"\\")[0].split(r"\qquad")]
    date = detex(arg_of(tex, r"\date"))
    hyper = arg_of(tex, r"\hypersetup")
    return {
        "title": title,
        "authors": names,
        "orcids": sorted(set(re.findall(r"orcid\.org/([0-9X\-]{19})", author))),
        "date_line": date,
        "pdftitle": detex(arg_of(hyper, "pdftitle=")),
        "pdfauthor": [n.strip() for n in arg_of(hyper, "pdfauthor=").split(",")],
    }


def last_date(line: str) -> str | None:
    """ISO date of the last 'D Month YYYY' in the \\date line."""
    hits = re.findall(r"(\d{{1,2}}) ({}) (\d{{4}})".format("|".join(MONTHS)), line)
    if not hits:
        return None
    d, m, y = hits[-1]
    return f"{y}-{MONTHS.index(m) + 1:02d}-{int(d):02d}"


def bib_keys(tex: str) -> tuple[set[str], set[str]]:
    cited: set[str] = set()
    for group in re.findall(r"\\cite[tp]?\*?(?:\[[^\]]*\])*\{([^}]*)\}", tex):
        cited |= {k.strip() for k in group.split(",")}
    entries = set(re.findall(r"^@\w+\{([^,\s]+),", (PAPER / "refs.bib").read_text(), re.MULTILINE))
    return cited, entries


TEX_TEXT = (("{$\\tau$}", "tau"), ("n$^{\\circ}$", "n\u00ba"), ("\\c{c}", "\u00e7"),
            ("\\~a", "\u00e3"), ("\\~o", "\u00f5"), ("\\'u", "\u00fa"), ("\\'e", "\u00e9"),
            ("\\^e", "\u00ea"), ("\\'a", "\u00e1"), ("\\'i", "\u00ed"), ("\\'o", "\u00f3"))


def bib_text(s: str) -> str:
    for a, b in TEX_TEXT:
        s = s.replace(a, b)
    if "\\" in s or "$" in s:
        raise SystemExit(f"refs.bib: TeX this script cannot turn into text: {s!r}")
    return " ".join(s.replace("{", "").replace("}", "").split())


def bib_entries() -> list[dict]:
    """Entries of refs.bib in file order, fields as written."""
    text = (PAPER / "refs.bib").read_text()
    out = []
    for m in re.finditer(r"^@\w+\{([^,\s]+),", text, re.MULTILINE):
        body = braced(text, text.index("{", m.start()))
        fields = {"key": m.group(1)}
        for f in re.finditer(r"^\s*(\w+)=\{", body, re.MULTILINE):
            fields[f.group(1)] = braced(body, f.end() - 1)
        out.append(fields)
    return out


def zenodo_references() -> tuple[list[str], list[str]]:
    """The reference strings and arXiv identifiers .zenodo.json should carry, from refs.bib:
    'First author [et al.]. Title. Venue, Year.' in the order of the file."""
    refs, arxiv = [], []
    for e in bib_entries():
        authors = [a.strip() for a in e["author"].split(" and ")]
        who = bib_text(authors[0]) + (" et al" if len(authors) > 1 else "")
        venue = e.get("booktitle") or e.get("journal")
        where = f"{bib_text(venue)}, {e['year']}" if venue else e["year"]
        refs.append(f"{who}. {bib_text(e['title'])}. {where}.")
        hit = re.fullmatch(r"arXiv:(\d{4}\.\d{4,5})", e.get("journal", ""))
        if hit:
            arxiv.append(hit.group(1))
    return refs, arxiv


def write_zenodo() -> None:
    """Rewrite the two fields of .zenodo.json that restate refs.bib; nothing else."""
    path = REPO / ".zenodo.json"
    zen = json.loads(path.read_text())
    refs, arxiv = zenodo_references()
    zen["references"] = refs
    keep = [r for r in zen["related_identifiers"] if not r["identifier"].startswith("arXiv:")]
    zen["related_identifiers"] = keep + [
        {"relation": "cites", "identifier": f"arXiv:{a}",
         "resource_type": "publication-preprint", "scheme": "arxiv"} for a in arxiv]
    path.write_text(json.dumps(zen, indent=2, ensure_ascii=False) + "\n")


def check_metadata(c: Checks, tex: str) -> dict:
    g = "metadata"
    m = tex_metadata(tex)
    cff = simple_yaml(REPO / "CITATION.cff")
    zen = json.loads((REPO / ".zenodo.json").read_text())

    c.add(g, "title: source, hyperref, CITATION.cff, .zenodo.json",
          m["title"] == m["pdftitle"] == " ".join(cff["title"].split()) == zen["title"],
          m["title"])
    cff_names = [f"{a['given-names']} {a['family-names']}" for a in cff["authors"]]
    zen_names = [" ".join(reversed([p.strip() for p in a["name"].split(",")]))
                 for a in zen["creators"]]
    c.add(g, "authors and their order: source, hyperref, CITATION.cff, .zenodo.json",
          m["authors"] == m["pdfauthor"] == cff_names == zen_names, m["authors"])
    cff_orcid = sorted(a["orcid"].rsplit("/", 1)[-1] for a in cff["authors"])
    zen_orcid = sorted(a["orcid"] for a in zen["creators"])
    c.add(g, "ORCIDs: source, CITATION.cff, .zenodo.json",
          m["orcids"] == cff_orcid == zen_orcid and len(m["orcids"]) == len(m["authors"]),
          m["orcids"])
    iso = last_date(m["date_line"])
    c.add(g, "date: last date of the \\date line, CITATION.cff date-released, "
             ".zenodo.json publication_date",
          iso == str(cff["date-released"]) == zen["publication_date"],
          {"source": m["date_line"], "iso": iso})
    avail = tex[tex.index(r"\section*{Disclosures and availability}"):tex.index(r"\bibliographystyle")]
    licence = (REPO / "LICENSE").read_text()[:400]
    c.add(g, "licences: paper CC BY 4.0 (.zenodo.json), code Apache-2.0 (CITATION.cff, LICENSE)",
          "The paper is CC BY 4.0; the code is Apache-2.0" in " ".join(avail.split())
          and zen["license"] == "cc-by-4.0" and cff["license"] == "Apache-2.0"
          and "Apache License" in licence and "Version 2.0" in licence,
          {"zenodo": zen["license"], "citation_cff": cff["license"]})
    c.add(g, "keywords: CITATION.cff and .zenodo.json", cff["keywords"] == zen["keywords"],
          cff["keywords"])
    cited, entries = bib_keys(tex)
    c.add(g, "citations: every \\cite key is in refs.bib and every entry is cited",
          cited == entries, {"cited": len(cited), "entries": len(entries),
                             "uncited": sorted(entries - cited), "missing": sorted(cited - entries)})
    refs, arxiv = zenodo_references()
    c.add(g, ".zenodo.json references are the entries of refs.bib (author, title, venue, "
             "year), in order; regenerate with --write-zenodo",
          zen["references"] == refs,
          {"entries": len(refs),
           "differ": [k for k, (a, b) in enumerate(zip(zen["references"], refs)) if a != b]
           if len(zen["references"]) == len(refs) else "length"})
    zen_arxiv = [r["identifier"].split(":", 1)[1] for r in zen.get("related_identifiers", [])
                 if r["identifier"].startswith("arXiv:")]
    c.add(g, ".zenodo.json related_identifiers cite the arXiv identifiers of refs.bib",
          zen_arxiv == arxiv, {"refs_bib": len(arxiv), "zenodo": len(zen_arxiv),
                               "only_bib": sorted(set(arxiv) - set(zen_arxiv)),
                               "only_zenodo": sorted(set(zen_arxiv) - set(arxiv))})

    decisions = [int(n) for n in re.findall(r"^#+\s*D(\d{3})\b",
                                             (REPO / "docs" / "DECISIONS.md").read_text(),
                                             re.MULTILINE)]
    macro = re.search(r"\\newcommand\{\\provDecisionLast\}\{D(\d+)\}",
                      (PAPER / "tables/provenance_macros.tex").read_text())
    c.add(g, "decision range: the last decision printed in the paper is the last entry "
             "of docs/DECISIONS.md",
          bool(macro) and bool(decisions) and int(macro.group(1)) == max(decisions),
          {"paper": f"D{macro.group(1)}" if macro else None,
           "decisions_md": f"D{max(decisions):03d}" if decisions else None})

    abstract = " ".join(cff["abstract"].split())
    c.add(g, f"arXiv abstract field: CITATION.cff abstract fits {ARXIV_ABSTRACT_LIMIT} characters",
          len(abstract) <= ARXIV_ABSTRACT_LIMIT, {"characters": len(abstract)})
    return {"tex": m, "citation_abstract_chars": len(abstract),
            "citation_abstract_sha256": sha256(abstract.encode())}


# --------------------------------------------------------------------------- macros, tables

def check_macros(c: Checks, tex: str) -> None:
    g = "macros"
    defined: dict[str, str] = {}
    twice: list[str] = []
    for rel in MACRO_FILES:
        text = (PAPER / rel).read_text()
        if not text.startswith("% auto-generated by "):
            c.add(g, f"{rel} carries its generator header", False, text[:60])
        for name in re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}", text, re.MULTILINE):
            if name in defined:
                twice.append(name)
            defined[name] = rel
    used = set(MACRO_USE.findall(tex))
    hand = set(re.findall(r"\\(?:newcommand|renewcommand|def)\s*\{?\\((?:vtt|vph|prov)[A-Za-z]+)", tex))
    c.add(g, "every generated macro the source uses is defined in a generated file",
          not (used - set(defined)), {"used": len(used), "undefined": sorted(used - set(defined))})
    c.add(g, "no generated macro is defined twice or redefined in the source",
          not twice and not hand, {"twice": twice, "in_source": sorted(hand)})
    unused = sorted(set(defined) - used)
    c.add(g, "generated macros defined and not used by the source (they print nothing)", None,
          {"defined": len(defined), "unused": len(unused), "names": unused})

    read = set(re.findall(r"\{(tables/[A-Za-z0-9_]+)\}", tex)) - {"tables/v22_x"}
    read_figs = set(re.findall(r"\{(figures/[A-Za-z0-9_]+)(?:\.pdf)?\}", tex)) - {"figures/fig6_x"}
    missing = sorted(r for r in read if not (PAPER / f"{r}.tex").exists())
    missing += sorted(r for r in read_figs if not (PAPER / f"{r}.pdf").exists())
    c.add(g, "every table and figure file the source names exists (no PENDING box)",
          not missing, {"tables": len(read), "figures": len(read_figs), "missing": missing})

    tracked = run(["git", "ls-files", "results"]).stdout.split()
    by_name: dict[str, list[str]] = {}
    for p in tracked:
        if "/tables/" in p and p.endswith(".tex"):
            by_name.setdefault(Path(p).name, []).append(p)
    same, differ, alone = [], [], []
    for r in sorted(read):
        name = Path(r).name + ".tex"
        twins = by_name.get(name, [])
        if not twins:
            alone.append(name)
        elif all((REPO / t).read_bytes() == (PAPER / "tables" / name).read_bytes() for t in twins):
            same.append(name)
        else:
            differ.append(name)
    c.add(g, "tables the source reads are byte-identical to their copy under results/",
          not differ, {"identical": len(same), "differ": differ,
                       "no_copy_under_results": alone})
    headers = {n: (PAPER / "tables" / n).read_text().startswith("% auto-generated by ")
               for n in alone}
    c.add(g, "tables read by the source with no copy under results/ and no generator header "
             "(v1 tables; their numbers are not re-derived by this script)", None,
          sorted(n for n, has in headers.items() if not has))

    on_disk_t = {f"tables/{p.stem}" for p in (PAPER / "tables").glob("*.tex")}
    on_disk_f = {f"figures/{p.stem}" for p in (PAPER / "figures").glob("*.pdf")}
    c.add(g, "files under paper/tables and paper/figures the source does not read "
             "(not in the arXiv package)", None,
          sorted((on_disk_t - read) | (on_disk_f - read_figs)))


# --------------------------------------------------------------------------- navigation (static)

FLOAT_LABEL = re.compile(r"\{((?:tab|fig):[A-Za-z0-9_:\-]+)\}")


def appendix_floats(tex: str) -> list[str]:
    """Labels of the tables and figures defined after the appendix guide, in order."""
    body = tex[tex.index(r"\section{Registrations and deviations}"):]
    out: list[str] = []
    for m in re.finditer(r"\\label\{((?:tab|fig):[^}]+)\}", body):
        out.append(m.group(1))
    for m in re.finditer(r"\\vtwotwolongtable\{", body):
        # {file}{spec}{caption}{label}{pending}
        i, args = m.end() - 1, []
        for _ in range(4):
            a = braced(body, i)
            args.append(a)
            i += len(a) + 2
            while body[i] in " %\n":
                i += 1
        out.append(args[3])
    return list(dict.fromkeys(out))


def guide_block(tex: str) -> str:
    return tex[tex.index(r"\section*{Appendix guide}"):
               tex.index(r"\section{Registrations and deviations}")]


def check_guide_static(c: Checks, tex: str) -> None:
    g = "navigation"
    guide = guide_block(tex)
    floats = appendix_floats(tex)
    refs = set(re.findall(r"\\ref\{([^}]+)\}", guide))
    pagerefs = set(re.findall(r"\\pageref\{([^}]+)\}", guide))
    missing = [f for f in floats if f not in refs or f not in pagerefs]
    c.add(g, "appendix guide lists every table and figure of the appendices, with a page",
          not missing, {"appendix_floats": len(floats), "not_listed": missing})
    main = tex[:tex.index(r"\appendix")]
    strays = sorted(f for f in refs & set(FLOAT_LABEL.findall(guide))
                    if f not in floats)
    c.add(g, "appendix guide lists no float that is outside the appendices", not strays, strays)
    sections = set(re.findall(r"\\section\{[^}]*\}\s*\\label\{(app:[^}]+)\}", tex))
    c.add(g, "appendix guide names every appendix section", sections <= refs,
          {"sections": sorted(sections), "missing": sorted(sections - refs)})
    c.add(g, "the reading guide in the introduction points to the appendix guide by page",
          r"\pageref{app:guide}" in main, None)
    unread = [f for f in floats
              if not re.search(rf"\\ref\{{{re.escape(f)}\}}", tex.replace(guide, ""))]
    c.add(g, "every appendix table and figure is referred to from the text outside the guide",
          not unread, unread)


# --------------------------------------------------------------------------- package (static)

def check_package_static(c: Checks) -> dict:
    g = "package"
    r = run([sys.executable, "scripts/verify_arxiv_package.py", "--static"])
    c.add(g, "arXiv manifest matches the tracked sources (verify_arxiv_package.py --static)",
          r.returncode == 0, (r.stdout.strip().splitlines() or [""])[-1])
    man = json.loads(MANIFEST.read_text())
    pdf_sha = sha256(PDF.read_bytes())
    c.add(g, "arXiv manifest names the committed paper/malha.pdf",
          man["verification"]["committed_pdf_sha256"] == pdf_sha, pdf_sha)
    c.add(g, "arXiv manifest hashes the present paper/malha.tex",
          man["package"]["files"]["malha.tex"]["sha256"] == sha256(TEX.read_bytes()),
          man["package"]["files"]["malha.tex"]["sha256"])
    draft = PAPER / "malha_v22_draft.pdf"
    c.add(g, "paper/malha_v22_draft.pdf is byte-identical to paper/malha.pdf "
             "(the wrapper compiles the same source)", None,
          draft.exists() and draft.read_bytes() == PDF.read_bytes())

    stale = {}
    for name, path in (("release/v22-exploratory", "RELEASE.json"), ("release/hf-v2.2", "MANIFEST.json")):
        idx = REPO / name / path
        if not idx.exists():
            continue
        commit = json.loads(idx.read_text())["source"]["commit"]
        have = run(["git", "cat-file", "-e", f"{commit}^{{commit}}"]).returncode == 0
        if not have:
            stale[name] = {"source_commit": commit, "paper_changed_since": None,
                           "why": "commit not in this clone"}
            continue
        changed = set(run(["git", "diff", "--name-only", commit, "--", "paper"]).stdout.split())
        changed.discard(str(REPORT.relative_to(REPO)))   # this script's own output
        stale[name] = {"source_commit": commit, "paper_changed_since": sorted(changed)}
    c.add(g, "release indexes: files under paper/ that differ from the commit each index "
             "was built from (an index describes its own commit; a non-empty list means the "
             "paper bundle it hashes is not this paper)", None, stale)
    return {"arxiv_tarball_sha256": man["package"]["tarball_sha256"],
            "arxiv_files": len(man["package"]["files"]),
            "committed_pdf_sha256": pdf_sha,
            "malha_tex_sha256": sha256(TEX.read_bytes())}


# --------------------------------------------------------------------------- built checks

LOG_FAIL = (
    ("LaTeX error", re.compile(r"^! ", re.MULTILINE)),
    ("undefined reference or citation", re.compile(r"(Reference|Citation) `[^']*'.*undefined")),
    ("multiply-defined label", re.compile(r"multiply[- ]defined")),
    ("rerun request", re.compile(r"Rerun to get|Label\(s\) may have changed")),
    ("overfull box", re.compile(r"^Overfull \\[hv]box", re.MULTILINE)),
    ("missing file", re.compile(r"File `[^']*' not found")),
    ("LaTeX or package warning", re.compile(r"^(?:LaTeX|Package|Class) .*Warning", re.MULTILINE)),
    ("pdfTeX warning", re.compile(r"pdfTeX warning")),
    ("missing character", re.compile(r"^Missing character", re.MULTILINE)),
)


def build(tmp: Path) -> Path:
    d = tmp / "build"
    d.mkdir()
    for rel in ("malha.tex", "refs.bib"):
        shutil.copy(PAPER / rel, d / rel)
    for sub in ("tables", "figures"):
        shutil.copytree(PAPER / sub, d / sub)
    tex = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "malha.tex"]
    for cmd in (tex, ["bibtex", "malha"], tex, tex, tex):
        r = run(cmd, d)
        if r.returncode != 0:
            raise SystemExit(f"{' '.join(cmd)} failed:\n{r.stdout[-2000:]}")
    return d


def pdf_pages_text(pdf: Path) -> list[str]:
    r = run(["pdftotext", str(pdf), "-"], pdf.parent)
    if r.returncode != 0:
        raise SystemExit(f"pdftotext failed on {pdf}")
    pages = r.stdout.split("\f")
    return pages[:-1] if pages and not pages[-1].strip() else pages


def pdf_info(pdf: Path) -> dict:
    out = run(["pdfinfo", str(pdf)], pdf.parent).stdout
    return {k.strip(): v.strip() for k, v in
            (line.split(":", 1) for line in out.splitlines() if ":" in line)}


def aux_labels(aux: str) -> dict[str, dict]:
    out = {}
    for m in re.finditer(r"\\newlabel\{([^}]+)\}\{\{([^}]*)\}\{(\d+)\}", aux):
        tail = aux[m.end():aux.index("\n", m.end())]
        anchors = re.findall(r"\{((?:table|figure|section|subsection|appendix|equation)"
                             r"\*?(?:\.caption)?\.[A-Za-z0-9.]+)\}", tail)
        out[m.group(1)] = {"number": m.group(2), "page": int(m.group(3)),
                           "anchor": anchors[-1] if anchors else ""}
    return out


def ink_margins(pdf: Path, tmp: Path) -> list[dict]:
    """Smallest distance in points from the ink of each page to each page edge."""
    import numpy as np
    from PIL import Image
    out_dir = tmp / "ppm"
    out_dir.mkdir()
    r = run(["pdftoppm", "-r", str(RENDER_DPI), "-gray", str(pdf), str(out_dir / "p")], tmp)
    if r.returncode != 0:
        raise SystemExit("pdftoppm failed")
    rows = []
    for i, f in enumerate(sorted(out_dir.glob("p-*.pgm")), 1):
        a = np.asarray(Image.open(f))
        ink = a < 200
        ys, xs = np.where(ink)
        k = 72 / RENDER_DPI
        h, w = a.shape
        rows.append({"page": i,
                     "left": round(float(xs.min() * k)), "right": round(float((w - 1 - xs.max()) * k)),
                     "top": round(float(ys.min() * k)), "bottom": round(float((h - 1 - ys.max()) * k))})
    return rows


def check_built(c: Checks, tex: str, tmp: Path) -> dict:
    d = build(tmp)
    log = (d / "malha.log").read_text(errors="replace")
    g = "layout"
    for what, pat in LOG_FAIL:
        hits = pat.findall(log)
        c.add(g, f"log: no {what}", not hits, len(hits))
    c.add(g, "log: underfull boxes (loose lines; the source is \\sloppy)", None,
          {"hbox": len(re.findall(r"^Underfull \\hbox", log, re.MULTILINE)),
           "vbox": len(re.findall(r"^Underfull \\vbox", log, re.MULTILINE))})
    r = run([sys.executable, "scripts/check_paper_layout.py", "--log", str(d / "malha.log")])
    c.add(g, "scripts/check_paper_layout.py on the build log", r.returncode == 0,
          (r.stdout.strip().splitlines() or [""])[-1])

    built_pages = pdf_pages_text(d / "malha.pdf")
    pages = pdf_pages_text(PDF)
    c.add("package", "the committed PDF has the text and page count of a build of this source",
          built_pages == pages, {"pages_built": len(built_pages), "pages_committed": len(pages)})
    man = json.loads(MANIFEST.read_text())
    c.add("package", "page count equals the arXiv manifest's",
          len(pages) == man["verification"]["pages_pdflatex"], len(pages))
    text = "\f".join(pages)
    for token in ("PENDING", "??", "\ufffd", "TODO", "FIXME"):
        c.add(g, f"PDF text: no {token!r}", token not in text, text.count(token))

    info = pdf_info(PDF)
    meta = tex_metadata(tex)
    c.add("metadata", "PDF Info: Title and Author equal the source",
          info.get("Title") == meta["title"] and info.get("Author") == ", ".join(meta["authors"]),
          {"Title": info.get("Title"), "Author": info.get("Author")})
    sizes = set(re.findall(r"Page\s+\d+ size:\s+(.*)",
                           run(["pdfinfo", "-f", "1", "-l", str(len(pages)), str(PDF)]).stdout))
    c.add(g, "all pages have one size", len(sizes) == 1, sorted(sizes))

    fonts = run(["pdffonts", str(PDF)]).stdout.splitlines()[2:]
    not_emb = [ln.split()[0] for ln in fonts if not re.search(r"\byes\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+$", ln)]
    type3 = [ln.split()[0] for ln in fonts if "Type 3" in ln]
    c.add(g, "fonts: all embedded", not not_emb, {"fonts": len(fonts), "not_embedded": not_emb})
    c.add(g, "fonts: Type 3 (bitmap or procedure fonts; here from figure files, embedded)",
          None, type3)

    margins = ink_margins(PDF, tmp)
    tight = [m for m in margins if min(m["left"], m["right"], m["top"]) < MIN_MARGIN_PT
             or m["bottom"] < MIN_FOOT_PT]
    c.add(g, f"ink of every page stays {MIN_MARGIN_PT}pt inside the sides and top and "
             f"{MIN_FOOT_PT}pt above the foot "
             f"(rendered at {RENDER_DPI} dpi)", not tight,
          {"pages": len(margins), "tight": tight,
           "smallest": {k: min(m[k] for m in margins) for k in ("left", "right", "top", "bottom")}})

    hyphen = re.compile(r"(?<![\w.,/+\-\u2013\u2212])-\d")
    per_page = {str(i): n for i, p in enumerate(pages, 1) if (n := len(hyphen.findall(p)))}
    c.add(g, "typography: negative numbers set with a hyphen instead of a minus sign, by page "
             "(all inside generated tables; the prose macros use a minus)", None,
          {"hyphen": sum(per_page.values()), "minus": text.count("\u2212"), "by_page": per_page})

    abstract = " ".join(text[text.index("Abstract") + len("Abstract"):
                             text.index("Introduction")].split())
    c.add("metadata", f"arXiv abstract field: the paper's own abstract, measured against "
                      f"{ARXIV_ABSTRACT_LIMIT} characters (it does not fit; the field needs "
                      f"the shorter abstract)", None,
          {"characters_about": len(abstract), "fits": len(abstract) <= ARXIV_ABSTRACT_LIMIT})

    # navigation, from the .aux and the PDF text
    g = "navigation"
    labels = aux_labels((d / "malha.aux").read_text(errors="replace"))
    floats = {k: v for k, v in labels.items() if k.startswith(("tab:", "fig:"))}
    wrong = []
    for key, v in sorted(floats.items()):
        kind = "Table" if key.startswith("tab:") else "Figure"
        page = pages[v["page"] - 1] if 0 < v["page"] <= len(pages) else ""
        if not re.search(r"{}\s+{}:".format(kind, re.escape(v["number"])), page):
            wrong.append({"label": key, "number": v["number"], "page": v["page"]})
    c.add(g, "every table and figure caption is on the page its \\pageref prints",
          not wrong, {"floats": len(floats), "wrong": wrong})
    for kind, prefix in (("tables", "tab:"), ("figures", "fig:")):
        nums = sorted(int(v["number"]) for k, v in floats.items() if k.startswith(prefix))
        c.add(g, f"{kind} are numbered 1..n with no gap and no repeat",
              nums == list(range(1, len(nums) + 1)), {"n": len(nums)})
    guide_page = labels.get("app:guide", {}).get("page")
    c.add(g, "the appendix guide is on the page the introduction names",
          bool(guide_page) and "Appendix guide" in pages[guide_page - 1], guide_page)
    out = (d / "malha.out").read_text(errors="replace")
    marks = re.findall(r"\\BOOKMARK \[(\d)\]\[-\]\{([^}]*)\}", out)
    n_sections = len(re.findall(r"\\section\*?\{", tex[tex.index(r"\begin{document}"):]))
    level1 = [m for m in marks if m[0] == "1"]
    # the bibliography heading is a \section* written by natbib, not by the source
    c.add(g, "every section heading, the reference list included, has a PDF bookmark",
          len(level1) == n_sections + 1,
          {"bookmarks_level_1": len(level1), "section_headings_in_source": n_sections,
           "plus_reference_list": 1})
    c.add(g, "PDF bookmarks: subsections", None, len([m for m in marks if m[0] == "2"]))
    links = len(re.findall(r"/Subtype\s*/Link", PDF.read_bytes().decode("latin-1")))
    c.add(g, "PDF link annotations (uncompressed objects only; pdfTeX would warn of a "
             "missing destination, and the log has no warning)", None, links)

    n_fig = len([k for k in floats if k.startswith("fig:")])
    n_tab = len([k for k in floats if k.startswith("tab:")])
    return {"pages": len(pages), "figures": n_fig, "tables": n_tab,
            "arxiv_comments_field": f"{len(pages)} pages, {n_fig} figures, {n_tab} tables",
            "page_size": sorted(sizes),
            "engines": {"pdflatex": run(["pdflatex", "--version"]).stdout.splitlines()[0],
                        "pdftotext": (run(["pdftotext", "-v"]).stderr.splitlines() or [""])[0]}}


# --------------------------------------------------------------------------- report

def static(c: Checks) -> dict:
    tex = uncommented(TEX.read_text())
    facts = {"metadata": check_metadata(c, tex)}
    check_macros(c, tex)
    check_guide_static(c, tex)
    facts["package"] = check_package_static(c)
    return facts


def render_doc(report: dict) -> str:
    rows = report["checks"]
    n = {s: sum(r["status"] == s for r in rows) for s in ("pass", "FAIL", "note")}
    out = [
        "# Paper preflight",
        "",
        "Generated by `scripts/paper_preflight.py` from `paper/arxiv/PREFLIGHT.json`; do not edit.",
        "Nothing was submitted, uploaded or deposited. No result of the paper is read or",
        "compared here: these are checks of the document and its package.",
        "",
        f"- Source `paper/malha.tex`: sha256 `{report['facts']['package']['malha_tex_sha256']}`",
        f"- Committed `paper/malha.pdf`: sha256 `{report['facts']['package']['committed_pdf_sha256']}`",
        (f"- arXiv source package (`paper/arxiv/MANIFEST.json`): "
        f"{report['facts']['package']['arxiv_files']} files, tarball sha256 "
        f"`{report['facts']['package']['arxiv_tarball_sha256']}`"),
    ]
    b = report["facts"].get("built")
    if b:
        out += [f"- Built: {b['arxiv_comments_field']}; page size {', '.join(b['page_size'])}",
                f"- Engines: {b['engines']['pdflatex']}; {b['engines']['pdftotext']}"]
    out += ["", (f"Checks: {n['pass']} pass, {n['FAIL']} fail, {n['note']} observations "
                "(an observation gates nothing)."), ""]
    group = None
    for r in rows:
        if r["group"] != group:
            group = r["group"]
            out += [f"## {group}", "", "| status | check | detail |", "|---|---|---|"]
        detail = json.dumps(r["detail"], ensure_ascii=False, sort_keys=True)
        if len(detail) > 300:
            detail = detail[:297] + "..."
        detail = detail.replace("|", "\\|")
        out.append(f"| {r['status']} | {r['check'].replace('|', chr(92) + '|')} | `{detail}` |")
        if rows.index(r) + 1 == len(rows) or rows[rows.index(r) + 1]["group"] != group:
            out.append("")
    out += [
        "## What this does not check",
        "",
        "- Compilation on arXiv's own TeX Live; only the local pdfLaTeX (and tectonic, in",
        "  `make arxiv-check`) were run.",
        "- Whether any number is right. `make repro-v22` rebuilds the generated tables and",
        "  macros from the committed results; this script only checks that the paper reads",
        "  those files.",
        "- The v1 tables with no generator header (listed above) against their artifacts.",
        "- Reading order, wording, and whether a figure is legible: the pages were also read",
        "  by eye for this report, which a program cannot attest.",
        "- The arXiv category, the choice of abstract for the abstract field, and the",
        "  licence selected on the submission form: these are the authors' to make.",
        "",
    ]
    return "\n".join(out)


def tally(rows: list[dict]) -> str:
    """Counts by status. An observation is not a check that holds; it gates nothing."""
    n = {st: sum(r["status"] == st for r in rows) for st in ("pass", "FAIL", "note")}
    return f"{n['pass']} pass, {n['FAIL']} fail, {n['note']} observations that gate nothing"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="fail if the committed report differs")
    ap.add_argument("--static", action="store_true", help="no TeX: static checks only, writes nothing")
    ap.add_argument("--write-zenodo", action="store_true",
                    help="rewrite the references and arXiv identifiers of .zenodo.json from refs.bib")
    a = ap.parse_args(argv)
    if a.write_zenodo:
        write_zenodo()
        print("wrote the references and arXiv identifiers of .zenodo.json from paper/refs.bib")
        return 0
    c = Checks()
    facts = static(c)
    if not a.static:
        tex = uncommented(TEX.read_text())
        with tempfile.TemporaryDirectory(prefix="malha-preflight-") as tmp:
            facts["built"] = check_built(c, tex, Path(tmp))
    order = {g: i for i, g in enumerate(("metadata", "macros", "navigation", "package", "layout"))}
    rows = sorted(c.rows, key=lambda r: order[r["group"]])
    for r in rows:
        if r["status"] != "pass" or a.static:
            print(f"{r['status']:4}  [{r['group']}] {r['check']}: "
                  f"{json.dumps(r['detail'], ensure_ascii=False)[:400]}")
    failed = c.failed()
    if a.static:
        print(f"static checks: {tally(rows)}")
        return 1 if failed else 0
    report = {
        "schema": 1,
        "note": "Generated by scripts/paper_preflight.py. Checks of the document and its "
                "package, compiled locally; no result is read and nothing was submitted.",
        "facts": facts,
        "checks": rows,
    }
    text = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    n_fail = len(failed)
    if a.check:
        same = REPORT.exists() and REPORT.read_text() == text and DOC.read_text() == render_doc(report)
        print(("ok" if same and not n_fail else "FAIL") +
              f": {tally(rows)}; report "
              f"{'equals' if same else 'differs from'} {REPORT.relative_to(REPO)}")
        return 0 if same and not n_fail else 1
    REPORT.write_text(text)
    DOC.write_text(render_doc(report))
    print(f"wrote {REPORT.relative_to(REPO)} and {DOC.relative_to(REPO)}: "
          f"{tally(rows)}")
    return 1 if n_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
