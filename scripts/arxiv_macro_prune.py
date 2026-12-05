"""Output-invariant pruning of unused generated macros for the arXiv package.

The paper's macro files are complete generated families.  Definitions the paper
never uses print nothing, but they needlessly ride into the source package.  The
packager may drop them only under a strict proof obligation: the files are
single-line ``\\newcommand`` definitions, use is computed from the uncommented
source plus the non-macro table files, transitive uses inside retained macro
bodies are retained, and the independent package verifier compiles the result
back to the committed PDF.  This module implements only the mechanical rewrite;
it never edits ``paper/``.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

MACRO_DEF = re.compile(r"^\\newcommand\{\\([A-Za-z]+)\}\{.*\}\s*$")
MARKER = "% arXiv package: unused generated macro definitions omitted; output-invariant by compile verification"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def macro_definitions(text: str, rel: str) -> dict[str, str]:
    """name -> defining line.  Strict: one complete one-line newcommand per line."""
    out: dict[str, str] = {}
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("%"):
            continue
        m = MACRO_DEF.match(line)
        if not m:
            raise ValueError(f"{rel}:{n}: not a comment or one-line generated \\newcommand")
        if m.group(1) in out:
            raise ValueError(f"{rel}:{n}: {m.group(1)} is defined twice in one file")
        out[m.group(1)] = line
    return out


def uses_of(name: str, text: str) -> bool:
    return re.search(r"\\" + re.escape(name) + r"(?![A-Za-z])", text) is not None


def uncommented(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in text.splitlines())


def used_macro_names(files: dict[str, str], main: str = "malha.tex") -> tuple[set[str], dict[str, dict[str, str]]]:
    """Direct plus transitive generated-macro uses.

    ``files`` is relative path -> decoded text.  Returns the closure and, per
    macro file, its definitions.  Raises on a shape this rewrite cannot prove
    inert rather than guessing.
    """
    macro_files = {rel: text for rel, text in files.items()
                   if rel.startswith("tables/") and rel.endswith("_macros.tex")}
    defs = {rel: macro_definitions(text, rel) for rel, text in macro_files.items()}
    owner: dict[str, str] = {}
    for rel, entries in defs.items():
        for name in entries:
            if name in owner:
                raise ValueError(f"{name} is defined in both {owner[name]} and {rel}")
            owner[name] = rel

    searchable_parts = []
    for rel, text in files.items():
        if rel == main or (rel.startswith("tables/") and rel.endswith(".tex")
                           and not rel.endswith("_macros.tex")):
            searchable_parts.append(uncommented(text))
    searchable = "\n".join(searchable_parts)
    used = {name for name in owner if uses_of(name, searchable)}

    # A generated macro body may itself use another generated macro.  Retain the
    # transitive closure, not merely the names literally present in malha.tex.
    changed = True
    while changed:
        changed = False
        for name in list(used):
            rel = owner[name]
            body = defs[rel][name]
            for other in owner:
                if other not in used and uses_of(other, body):
                    used.add(other)
                    changed = True
    return used, defs


def pruned_macro_text(text: str, rel: str, used: set[str]) -> tuple[str, dict]:
    defs = macro_definitions(text, rel)
    lines = text.splitlines()
    out: list[str] = []
    inserted = False
    kept: list[str] = []
    dropped: list[str] = []
    for line in lines:
        m = MACRO_DEF.match(line)
        if m:
            if not inserted:
                out.append(MARKER)
                inserted = True
            if m.group(1) in used:
                out.append(line)
                kept.append(m.group(1))
            else:
                dropped.append(m.group(1))
        else:
            out.append(line)
    if not inserted and defs:
        out.append(MARKER)
    pruned = "\n".join(out) + ("\n" if text.endswith("\n") else "")
    return pruned, {"defined": len(defs), "retained": len(kept), "pruned": len(dropped),
                    "retained_names": kept, "pruned_names": dropped}


def prune_staged_tree(stage: Path, main: str = "malha.tex") -> dict:
    """Prune the copied macro files under a temporary package staging tree."""
    files: dict[str, str] = {}
    for path in sorted(stage.rglob("*.tex")):
        rel = path.relative_to(stage).as_posix()
        files[rel] = path.read_text()
    used, _ = used_macro_names(files, main=main)
    report_files: dict[str, dict] = {}
    totals = {"defined": 0, "retained": 0, "pruned": 0}
    for rel in sorted(files):
        if not (rel.startswith("tables/") and rel.endswith("_macros.tex")):
            continue
        path = stage / rel
        before = path.read_bytes()
        body, stat = pruned_macro_text(before.decode(), rel, used)
        path.write_text(body)
        after = path.read_bytes()
        stat = {k: v for k, v in stat.items() if not k.endswith("_names")}
        stat.update({"sha256_before": sha256(before), "sha256_after": sha256(after),
                     "bytes_before": len(before), "bytes_after": len(after)})
        report_files[rel] = stat
        for k in totals:
            totals[k] += stat[k]
    return {"kind": "unused single-line generated \\newcommand definitions omitted",
            "marker": MARKER, "files": report_files, **totals}
