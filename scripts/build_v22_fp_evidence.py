"""Evidence sheets for the false-positive hand audit: what each sampled claim cites.

    uv run python scripts/build_v22_fp_evidence.py --pool <scratch>            # write
    uv run python scripts/build_v22_fp_evidence.py --pool <scratch> --check    # full: regenerate and compare
    uv run python scripts/build_v22_fp_evidence.py --check                     # offline: internal consistency
    uv run python scripts/build_v22_fp_evidence.py --pool <scratch> --packet <dir>   # + local HTML packet with scans

Why this exists (docs/DECISIONS.md D071). The blind sheets of D064 show a claim
and a list of citations; the cited records live in worlds that are not
committed, so an auditor had to regenerate a world and find each record by
hand before reading a single claim. This script does the finding, and only the
finding. For every sampled false positive it

  * regenerates the world of the row (pool, seed, noise) in a scratch directory
    and refuses to continue unless its `world_hash` equals the committed
    POOL_MANIFEST.json (the world the episode ran on, byte for byte);
  * resolves each citation to the records it names (file, line numbers, text),
    with the SPED parent and child lines, the participant and the account names;
  * lists records linked by document number that the claim did not cite;
  * extracts the checkable tokens of the claim text (amounts, dates, CNPJs,
    document ids, quoted strings, accounts, CFOPs) and says where each is found:
    in a cited record, in a linked record, elsewhere in the world, or nowhere.

It writes no verdict and no verdict column. A token found by string match is a
lead for the auditor, not a finding about the claim; a token not found may be a
format difference. No model is called. The evidence is blind in the same sense
as the D064 sheet: this script never opens `sheets/key.csv`,
`fp_population.jsonl`, a world's `defects.json` or anything under `truth/`
(`World._read` enforces the allow-list), and it reads the claim only from
`sheets/sheet_primary.csv`.

The D064 artifacts (population, sample, sheets, key, estimator, tables) are not
touched; `tests/test_v22_fp_evidence.py` asserts the sample ids and order here
equal the committed sheet.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import importlib.util
import json
import os
import re
import shutil
import sys
import unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal, InvalidOperation
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/build_v22_fp_evidence.py"
SCHEMA = "malha-v22-fp-evidence-1"
FP_DIR = "results/v22/fp_audit"
OUT_DIR = f"{FP_DIR}/evidence"
SHEET = REPO / FP_DIR / "sheets" / "sheet_primary.csv"
RELIABILITY = REPO / FP_DIR / "sheets" / "sheet_reliability.csv"
COMMITTED_POOL = REPO / "results" / "v22" / "pool"
POOL_SLICE = {"v22": "confirmatory", "v22_subtle": "subtle"}

# what a world may be read for; everything else (defects.json, truth/, world.json) is refused
WORLD_READABLE = re.compile(
    r"^(efd_contrib\.txt|ecd\.txt|postings\.jsonl|docs/nfe/[^/]+\.xml|docs/ocr/[^/]+\.json|"
    r"docs/scans/[^/]+\.png)$")
MAX_LINES = 40          # lines shown per cited or linked record block
MAX_LINKED = 8          # linked documents shown per item
PARENT_OF = {"C170": "C100", "A170": "A100", "I250": "I200"}
CHILD_OF = {v: k for k, v in PARENT_OF.items()}
DOC_ID = re.compile(r"\b(NFE|TRAVEL|SERVICE)-(\d{6})(-CANH)?\b")

WHERE = ["cited", "linked", "elsewhere_in_world", "not_in_world"]
WHERE_TEXT = {
    "cited": "in a cited record",
    "linked": "in a linked record (same document, not cited)",
    "elsewhere_in_world": "elsewhere in the world's files, not in a cited or linked record",
    "not_in_world": "not found in the world's files by string match",
}


class ForbiddenRead(RuntimeError):
    pass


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


def fold(s: str) -> str:
    """Case- and accent-insensitive, whitespace-collapsed form for string search."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().casefold()


# ---------------------------------------------------------------------------
# the sample, read from the blind sheet only
# ---------------------------------------------------------------------------
def read_sheet(path: Path = SHEET) -> list[dict]:
    rows = list(csv.DictReader(path.read_text().splitlines(keepends=True)))
    for r in rows:
        r["audit_order"], r["seed"] = int(r["audit_order"]), int(r["seed"])
    return rows


def parse_citations(text: str) -> list[dict]:
    """`file#RECORD:key; ...` as written by build_v22_fp_audit._cite_text."""
    out = []
    for part in [p.strip() for p in text.split(";") if p.strip()]:
        f, _, rest = part.partition("#")
        rec, _, key = rest.partition(":")
        out.append({"as_cited": part, "file": f, "record": rec, "key": key})
    return out


def worlds_needed(rows: list[dict]) -> list[tuple[str, str, int]]:
    return sorted({(r["pool"], r["noise"], r["seed"]) for r in rows})


# ---------------------------------------------------------------------------
# worlds: regenerate into scratch, verify against the committed manifest
# ---------------------------------------------------------------------------
def world_dir(pool: Path, pool_name: str, noise: str, seed: int) -> Path:
    return pool / POOL_SLICE[pool_name] / noise / f"seed{seed}"


def _emit(job: tuple) -> tuple[str, str]:
    sys.path.insert(0, str(REPO / "src"))
    gp = _load("generate_v22_pool")
    name, seed, classes, profile, noise, out = job
    _s, _n, _status, h = gp._emit_one((seed, classes, profile, noise, out))
    return f"{name}/{noise}/seed{seed}", h


def ensure_worlds(pool: Path, needed: list[tuple[str, str, int]], workers: int = 4) -> dict:
    """Generate the missing worlds and return {pool/noise/seedN: world_hash}, every one
    equal to the committed manifest. A world that does not match stops the build."""
    pool = pool.resolve()
    if pool == COMMITTED_POOL or COMMITTED_POOL in pool.parents:
        raise SystemExit("refusing to generate into results/v22/pool: use a scratch --pool")
    sys.path.insert(0, str(REPO / "src"))
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    gp = _load("generate_v22_pool")
    from malha.ocr.tesseract import binary_version
    tess = binary_version()
    if any(n != "clean" for _, n, _ in needed) and (tess is None or not tess.startswith("5.")):
        raise SystemExit(f"noisy worlds need Tesseract 5.x with por; found {tess!r}. "
                         "Run `make tesseract5` and export MALHA_TESSERACT_CMD.")
    expected, jobs = {}, []
    for name in sorted({p for p, _, _ in needed}):
        sl = POOL_SLICE[name]
        design = gp.load_design(sl)
        manifest = json.loads((COMMITTED_POOL / sl / "POOL_MANIFEST.json").read_text())
        if manifest["design_sha256"] != design["design_sha256"]:
            raise SystemExit(f"{sl}: committed manifest and committed design disagree")
        by_seed = {r["seed"]: r for r in design["worlds"]}
        for p, noise, seed in needed:
            if p != name:
                continue
            r = by_seed[seed]
            expected[f"{name}/{noise}/seed{seed}"] = manifest["world_hashes"][f"{noise}/seed{seed}"]
            jobs.append((name, seed, r["defect_classes"], r["lexical_profile"], noise,
                         str(world_dir(pool, name, noise, seed))))
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            got = dict(ex.map(_emit, jobs))
    else:
        got = dict(_emit(j) for j in jobs)
    bad = sorted(k for k in expected if got.get(k) != expected[k])
    if bad:
        raise SystemExit("world_hash differs from the committed manifest (delete the scratch "
                         f"world and rerun): {', '.join(bad[:5])}")
    return {"world_hashes": dict(sorted(got.items())), "tesseract_version": tess}


# ---------------------------------------------------------------------------
# one world, read through an allow-list
# ---------------------------------------------------------------------------
class World:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.reads: set[str] = set()
        self.efd = self._lines("efd_contrib.txt")
        self.ecd = self._lines("ecd.txt")
        self.postings = [json.loads(x) for x in self._read("postings.jsonl").splitlines() if x]
        self.scans = sorted(p.name for p in (self.root / "docs" / "scans").glob("*.png"))
        self.xmls = sorted(p.name for p in (self.root / "docs" / "nfe").glob("*.xml"))
        self.participants = {}
        for src, lines in (("efd_contrib.txt", self.efd), ("ecd.txt", self.ecd)):
            for n, f in lines:
                if f[1] == "0150":
                    self.participants.setdefault(f[2], (src, n, "|".join(f)))
        self.accounts = {f[6]: (n, "|".join(f)) for n, f in self.ecd
                         if f[1] == "I050" and len(f) > 8}
        self._amounts: dict[str, set[Decimal]] | None = None
        self._blob: str | None = None

    def _read(self, rel: str, binary: bool = False):
        if not WORLD_READABLE.match(rel):
            raise ForbiddenRead(f"{rel}: not a file the evidence builder may open")
        self.reads.add(rel)
        p = self.root / rel
        return p.read_bytes() if binary else p.read_text()

    def _lines(self, rel: str) -> list[tuple[int, list[str]]]:
        return [(n, line.split("|")) for n, line in enumerate(self._read(rel).splitlines(), 1)
                if line.startswith("|")]

    # -- SPED blocks -------------------------------------------------------
    def block(self, rel: str, record: str, key: str) -> list[tuple[int, str]]:
        """The lines of `record` holding a field equal to `key`; for a parent record
        (C100, A100, I200) its child lines too; for a child record the parent's block."""
        lines = self.efd if rel == "efd_contrib.txt" else self.ecd
        parent = PARENT_OF.get(record, record)
        child = CHILD_OF.get(parent)
        out, taking = [], False
        for n, f in lines:
            rec = f[1]
            if rec == parent:
                taking = key in f[2:]
                if taking:
                    out.append((n, "|".join(f)))
            elif taking and child and rec == child:
                out.append((n, "|".join(f)))
            else:
                taking = False
        return out

    def posting_rows(self, pred) -> list[tuple[int, str]]:
        out = []
        for n, p in enumerate(self.postings, 1):
            if pred(p):
                head = {k: v for k, v in p.items() if k != "lines"}
                out.append((n, json.dumps(head, ensure_ascii=False)))
                out += [(n, "    " + json.dumps(ln, ensure_ascii=False)) for ln in p["lines"]]
        return out

    def ocr(self, stem: str) -> dict | None:
        rel = f"docs/ocr/{stem}.json"
        if not (self.root / rel).is_file():
            return None
        return json.loads(self._read(rel))

    def ocr_lines(self, stem: str) -> list[str] | None:
        """The OCR words of a scan put back into reading lines by their boxes (words whose
        vertical centres fall within half a word height share a line, left to right). The
        OCR file lists words in the engine's order, one per row, which is hard to read."""
        o = self.ocr(stem)
        if o is None:
            return None
        spans = sorted((s for s in o.get("spans", []) if s.get("text", "").strip()),
                       key=lambda s: (s.get("page", 1), (s["bbox"][1] + s["bbox"][3]) / 2))
        rows: list[dict] = []
        for s in spans:
            x0, y0, _x1, y1 = s["bbox"]
            yc, h = (y0 + y1) / 2, max(1, y1 - y0)
            last = rows[-1] if rows else None
            if last and last["page"] == s.get("page", 1) and abs(yc - last["yc"]) <= 0.5 * max(
                    h, last["h"]):
                last["words"].append((x0, s["text"]))
            else:
                rows.append({"page": s.get("page", 1), "yc": yc, "h": h,
                             "words": [(x0, s["text"])]})
        if not rows:
            return o.get("full_text", "").splitlines()
        return [" ".join(t for _x, t in sorted(r["words"])) for r in rows]

    # -- the whole readable world as searchable text ------------------------
    def blob(self) -> str:
        if self._blob is None:
            parts = [self._read("efd_contrib.txt"), self._read("ecd.txt"),
                     self._read("postings.jsonl")]
            parts += [self._read(f"docs/nfe/{x}") for x in self.xmls]
            for s in self.scans:
                parts.append("\n".join(self.ocr_lines(s[:-4]) or []))
            self._blob = "\n".join(parts)
        return self._blob


# ---------------------------------------------------------------------------
# tokens: one normal form per kind, so 1.891,76 = 1891,76 = 1891.76
# ---------------------------------------------------------------------------
_AMOUNT = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+,\d{2}|\d+,\d{2}|\d+\.\d{2})(?!\.?\d)")
_DATE = re.compile(r"(?<!\d)(\d{2})/(\d{2})/(\d{4})(?!\d)|(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_DATE_SPED = re.compile(r"(?<=\|)(\d{2})(\d{2})(20\d{2})(?=\|)")
_CNPJ = re.compile(r"(?<!\d)(\d{2})\.?(\d{3})\.?(\d{3})/?(\d{4})-?(\d{2})(?!\d)")


def amounts(text: str) -> set[str]:
    out = set()
    for m in _AMOUNT.finditer(text):
        t = m.group(1)
        t = t.replace(".", "").replace(",", ".") if "," in t else t
        try:
            out.add(str(Decimal(t).quantize(Decimal("0.01"))))
        except InvalidOperation:
            pass
    return out


def dates(text: str) -> set[str]:
    out = set()
    for m in _DATE.finditer(text):
        d, mo, y, y2, mo2, d2 = m.groups()
        out.add(f"{y}-{mo}-{d}" if y else f"{y2}-{mo2}-{d2}")
    for m in _DATE_SPED.finditer(text):
        out.add(f"{m.group(3)}-{m.group(2)}-{m.group(1)}")
    return {x for x in out if "01" <= x[5:7] <= "12" and "01" <= x[8:] <= "31"}


def cnpjs(text: str) -> set[str]:
    return {"".join(m.groups()) for m in _CNPJ.finditer(text)}


def quoted(text: str) -> list[str]:
    found = re.findall(r"\"([^\"\n]{4,80})\"|“([^”\n]{4,80})”|'([^'\n]{4,80})'", text)
    return [next(x for x in g if x) for g in found]


def claim_tokens(detail: str) -> list[tuple[str, str, str]]:
    """(kind, shown text, normal form) for every checkable token of a claim, in a fixed order."""
    out: list[tuple[str, str, str]] = []
    out += [("amount", a, a) for a in sorted(amounts(detail), key=Decimal)]
    out += [("date", d, d) for d in sorted(dates(detail))]
    out += [("cnpj", c, c) for c in sorted(cnpjs(detail))]
    out += [("document_id", d, d) for d in sorted({m.group(0) for m in DOC_ID.finditer(detail)})]
    out += [("account", a, a)
            for a in sorted(set(re.findall(r"(?<![\d.])\d\.\d{2}\.\d{2}(?![\d.])", detail)))]
    out += [("cfop", c, c) for c in sorted(set(re.findall(r"CFOP\s*(\d{4})\b", detail)))]
    seen = set()
    for q in quoted(detail):
        if fold(q) not in seen:
            seen.add(fold(q))
            out.append(("quoted_text", q, fold(q)))
    return out


def has_token(kind: str, norm: str, text: str) -> bool:
    if kind == "amount":
        return norm in amounts(text)
    if kind == "date":
        return norm in dates(text)
    if kind == "cnpj":
        return norm in cnpjs(text)
    if kind == "cfop":
        return re.search(rf"(?<!\d){norm}(?!\d)", text) is not None
    if kind == "quoted_text":
        return norm in fold(text)
    return norm in text


# ---------------------------------------------------------------------------
# resolving a citation
# ---------------------------------------------------------------------------
def _family(file: str) -> str:
    f = file.strip().lower()
    if f.startswith("docs/scans/"):
        return "scan"
    if f.startswith("efd"):
        return "efd"
    if f.startswith("ecd"):
        return "ecd"
    if f.startswith("posting"):
        return "postings"
    if f.startswith(("nfe_xml", "docs/nfe")):
        return "nfe_xml"
    return "unknown"


def _digits(key: str) -> str:
    m = re.search(r"\d+", key)
    return m.group(0) if m else key


def _cap(lines: list[tuple[int, str]]) -> tuple[list[list], int]:
    return [[n, t] for n, t in lines[:MAX_LINES]], max(0, len(lines) - MAX_LINES)


def _annotations(w: World, lines: list[tuple[int, str]]) -> list[dict]:
    """Participant (0150) and account (I050) lines the shown records refer to."""
    out, seen = [], set()
    for _n, t in lines:
        f = t.split("|")
        if len(f) < 2:
            continue
        cands = []
        if f[1] in ("C100", "A100") and len(f) > 4:
            cands.append(("participant", f[4]))
        if f[1] == "I250" and len(f) > 9:
            cands += [("account", f[2]), ("participant", f[9])]
        for kind, code in cands:
            if (kind, code) in seen or not code:
                continue
            seen.add((kind, code))
            if kind == "participant" and code in w.participants:
                src, n, text = w.participants[code]
                out.append({"kind": kind, "code": code, "source": src, "line": n, "text": text})
            if kind == "account" and code in w.accounts:
                n, text = w.accounts[code]
                out.append({"kind": kind, "code": code, "source": "ecd.txt", "line": n,
                            "text": text})
    for _n, t in lines:      # postings.jsonl rows carry the same codes as JSON
        for kind, pat, table in (("account", r'"cod_cta": "([^"]+)"', w.accounts),
                                 ("participant", r'"cod_part": "([^"]+)"', w.participants)):
            for code in re.findall(pat, t):
                if (kind, code) in seen or code not in table:
                    continue
                seen.add((kind, code))
                v = table[code]
                out.append({"kind": kind, "code": code,
                            "source": v[0] if kind == "participant" else "ecd.txt",
                            "line": v[-2], "text": v[-1]})
    return out


def resolve(w: World, c: dict) -> dict:
    """What a citation names in the world. `status`: resolved, not_found, unsupported."""
    fam, rec, key = _family(c["file"]), c["record"].strip(), c["key"].strip()
    r = {"as_cited": c["as_cited"], "family": fam, "status": "not_found", "reading": "",
         "source": None, "lines": [], "lines_omitted": 0, "notes": []}
    lines: list[tuple[int, str]] = []
    if fam in ("efd", "ecd"):
        rel = "efd_contrib.txt" if fam == "efd" else "ecd.txt"
        r["source"] = rel
        r["reading"] = (f"lines of record {PARENT_OF.get(rec, rec)} in {rel} with a field equal "
                        f"to the key" + (", with its child lines"
                                         if PARENT_OF.get(rec, rec) in CHILD_OF else ""))
        tries = [key] + ([key.zfill(6)] if key.isdigit() and len(key) < 6 else [])
        for k in tries:
            lines = w.block(rel, rec, k)
            if lines:
                if k != key:
                    r["notes"].append(f"no record with key {key!r}; matched after zero-padding "
                                      f"to {k!r}")
                break
        if not lines and fam == "ecd" and rec in ("I200", "I250") and w.posting_rows(
                lambda p: (p.get("doc_id") or "").endswith("-" + _digits(key).zfill(6))):
            r["notes"].append("no lançamento has this number; a document with this number "
                              "exists (see linked records)")
    elif fam == "postings":
        r["source"] = "postings.jsonl"
        r["reading"] = "lançamento in postings.jsonl whose num_lcto equals the key"
        if c["file"].strip() != "postings.jsonl":
            r["notes"].append(f"cited as {c['file']!r}; the world file is postings.jsonl "
                              "(the agent saw it as the SQL table `postings`)")
        tries = [key] + ([key.zfill(6)] if key.isdigit() and len(key) < 6 else [])
        for k in tries:
            lines = w.posting_rows(lambda p, k=k: p["num_lcto"] == k)
            if lines:
                if k != key:
                    r["notes"].append(f"matched after zero-padding to {k!r}")
                break
    elif fam == "nfe_xml":
        name = f"NFE-{_digits(key).zfill(6)}.xml"
        r["source"] = f"docs/nfe/{name}"
        r["reading"] = "the NF-e XML whose number equals the key"
        if not c["file"].startswith("docs/nfe"):
            r["notes"].append(f"cited as {c['file']!r}; the world file is docs/nfe/{name} "
                              "(the agent saw it as the SQL table `nfe_xml`)")
        if name in w.xmls:
            lines = list(enumerate(w._read(r["source"]).splitlines(), 1))
    elif fam == "scan":
        name = c["file"].strip().rsplit("/", 1)[-1]
        r["source"] = f"docs/scans/{name}"
        r["reading"] = "the scanned page; the text below is the machine OCR of it at this noise level"
        if name in w.scans:
            r["image_sha256"] = hashlib.sha256(w._read(r["source"], binary=True)).hexdigest()
            o = w.ocr(name[:-4])
            if o:
                r["ocr"] = {"backend": o.get("backend_name"), "mean_conf": o.get("mean_conf"),
                            "doc_type": o.get("doc_type")}
                lines = list(enumerate(w.ocr_lines(name[:-4]), 1))
                r["notes"].append("OCR text is a program's reading and can be wrong; the PNG is "
                                  "the evidence. Words are regrouped into lines by their boxes")
            else:
                lines = [(0, "(no OCR file for this scan)")]
            if _digits(key).zfill(6) not in name:
                r["notes"].append(f"the key {key!r} is not the number in the file name")
    else:
        r["status"] = "unsupported"
        r["reading"] = "this file name is not one the builder knows how to open"
        return r
    if not lines and fam == "ecd" and rec == "I200" and key.isdigit():
        nums = [(int(f[2]), n, "|".join(f)) for n, f in w.ecd
                if f[1] == "I200" and len(f) > 2 and f[2].isdigit()]
        lo = max((x for x in nums if x[0] < int(key)), default=None)
        hi = min((x for x in nums if x[0] > int(key)), default=None)
        near = [[x[1], x[2]] for x in (lo, hi) if x]
        if near:
            r["lines"] = near
            r["notes"].append("no I200 carries this number; the lines shown are the nearest "
                              "lower and higher numbers present (a claim about a missing "
                              "number can only be read against its neighbours)")
    if lines:
        r["status"] = "resolved"
        r["lines"], r["lines_omitted"] = _cap(lines)
        r["annotations"] = _annotations(w, lines)
    return r


def linked_docs(w: World, cits: list[dict], resolved: list[dict], detail: str) -> list[str]:
    ids: set[str] = set()
    for c in cits:
        fam = _family(c["file"])
        if fam == "scan":
            m = DOC_ID.search(c["file"])
            if m:
                ids.add(f"{m.group(1)}-{m.group(2)}")
        elif fam == "nfe_xml" or (fam == "efd" and PARENT_OF.get(c["record"], c["record"]) == "C100"):
            ids.add(f"NFE-{_digits(c['key']).zfill(6)}")
        elif fam == "efd" and PARENT_OF.get(c["record"], c["record"]) == "A100":
            ids.add(f"SERVICE-{_digits(c['key']).zfill(6)}")
    for r in resolved:
        for _n, t in r["lines"]:
            ids.update(f"{m.group(1)}-{m.group(2)}" for m in DOC_ID.finditer(t))
    ids.update(f"{m.group(1)}-{m.group(2)}" for m in DOC_ID.finditer(detail))
    return sorted(ids)


def linked(w: World, doc_id: str, shown: set[tuple[str, int]]) -> dict:
    """Every place the world holds this document, minus lines already shown as cited."""
    kind, num = doc_id.split("-")
    blocks = []

    def add(source: str, what: str, lines: list[tuple[int, str]]):
        fresh = [(n, t) for n, t in lines if (source, n) not in shown]
        if fresh:
            cap, omitted = _cap(fresh)
            blocks.append({"source": source, "what": what, "lines": cap, "lines_omitted": omitted})

    add("postings.jsonl", "lançamentos booked against this document",
        w.posting_rows(lambda p: p.get("doc_id") == doc_id))
    ecd = []
    cur: list[tuple[int, str]] = []
    hit = False
    for n, f in w.ecd:
        if f[1] == "I200":
            if hit:
                ecd += cur
            cur, hit = [(n, "|".join(f))], False
        elif f[1] == "I250" and cur:
            cur.append((n, "|".join(f)))
            hit = hit or doc_id in f
        else:
            if hit:
                ecd += cur
            cur, hit = [], False
    if hit:
        ecd += cur
    add("ecd.txt", "ECD lançamentos (I200 + I250) naming this document", ecd)
    if kind == "NFE":
        add("efd_contrib.txt", "EFD-Contribuições C100 + C170 with this number",
            w.block("efd_contrib.txt", "C100", num))
        if f"{doc_id}.xml" in w.xmls:
            add(f"docs/nfe/{doc_id}.xml", "NF-e XML",
                list(enumerate(w._read(f"docs/nfe/{doc_id}.xml").splitlines(), 1)))
    if kind == "SERVICE":
        add("efd_contrib.txt", "EFD-Contribuições A100 + A170 with this number",
            w.block("efd_contrib.txt", "A100", num))
    scans = []
    for s in w.scans:
        if s.startswith(doc_id) and (f"docs/scans/{s}", 0) not in shown:
            o = w.ocr(s[:-4])
            scans.append({"file": f"docs/scans/{s}",
                          "image_sha256": hashlib.sha256(
                              w._read(f"docs/scans/{s}", binary=True)).hexdigest(),
                          "ocr_mean_conf": o.get("mean_conf") if o else None,
                          "ocr_text": (w.ocr_lines(s[:-4]) or [])[:MAX_LINES]})
    all_lines = [(b["source"], n, t) for b in blocks for n, t in b["lines"]]
    return {"doc_id": doc_id, "exists_in_world": _doc_known(w, doc_id),
            "blocks": blocks, "scans": scans,
            "annotations": _annotations(w, [(n, t) for _s, n, t in all_lines])}


def _doc_known(w: World, doc_id: str) -> bool:
    return any(p.get("doc_id") == doc_id for p in w.postings) or any(
        s.startswith(doc_id) for s in w.scans) or f"{doc_id}.xml" in w.xmls


# ---------------------------------------------------------------------------
# one evidence record
# ---------------------------------------------------------------------------
def class_definitions() -> dict[str, dict]:
    """Class -> the definitions the repo already holds: taxonomy.json (read, not edited) and
    the line of the agent's system prompt that names the class."""
    out: dict[str, dict] = {}
    tax = json.loads((REPO / "taxonomy.json").read_text())
    for d in tax["defect_classes"]:
        out[d["id"]] = {"taxonomy": d["description"], "agent_prompt": None}
    src = (REPO / "src" / "malha" / "model" / "api.py").read_text()
    for cls, text in re.findall(r"^- ([a-z_0-9]+): (.+)$", src, flags=re.MULTILINE):
        out.setdefault(cls, {"taxonomy": None, "agent_prompt": None})
        if out[cls]["agent_prompt"] is None:
            out[cls]["agent_prompt"] = text.strip()
    return out


def evidence_for(w: World, row: dict, world_hash: str) -> dict:
    cits = parse_citations(row["citations"])
    resolved = [resolve(w, c) for c in cits]
    shown = {(r["source"], n) for r in resolved for n, _t in r["lines"]}
    shown |= {(r["source"], 0) for r in resolved if r["family"] == "scan"}
    docs = linked_docs(w, cits, resolved, row["detail"])
    links = [linked(w, d, shown) for d in docs[:MAX_LINKED]]
    cited_text = "\n".join(t for r in resolved for _n, t in r["lines"])
    cited_text += "\n" + "\n".join(a["text"] for r in resolved for a in r.get("annotations", []))
    cited_text += "\n" + "\n".join(r["source"] or "" for r in resolved)
    linked_text = "\n".join(
        [t for lk in links for b in lk["blocks"] for _n, t in b["lines"]]
        + [t for lk in links for s in lk["scans"] for t in s["ocr_text"]]
        + [a["text"] for lk in links for a in lk["annotations"]]
        + [lk["doc_id"] for lk in links if lk["exists_in_world"]])
    tokens = []
    for kind, text, norm in claim_tokens(row["detail"]):
        if has_token(kind, norm, cited_text):
            where = "cited"
        elif has_token(kind, norm, linked_text):
            where = "linked"
        elif (_doc_known(w, norm.replace("-CANH", "")) if kind == "document_id"
              else has_token(kind, norm, w.blob())):
            where = "elsewhere_in_world"
        else:
            where = "not_in_world"
        tokens.append({"kind": kind, "text": text, "where": where})
    keys = sorted({(_family(c["file"]), _digits(c["key"]).zfill(6)) for c in cits})
    return {
        "schema": SCHEMA, "fp_id": row["fp_id"], "audit_order": row["audit_order"],
        "pool": row["pool"], "seed": row["seed"], "world_id": row["world_id"],
        "noise": row["noise"], "world_hash": world_hash,
        "claimed_class": row["claimed_class"],
        "claim_sha256": hashlib.sha256(
            f"{row['claimed_class']}|{row['citations']}|{row['detail']}".encode()).hexdigest(),
        "claim_has_text": bool(row["detail"].strip()),
        "claim_signature": hashlib.sha256(json.dumps(
            [row["pool"], row["seed"], row["claimed_class"], keys]).encode()).hexdigest()[:12],
        "citations": resolved, "linked": links,
        "linked_documents_omitted": max(0, len(docs) - MAX_LINKED),
        "tokens": tokens,
        "checks": {
            "n_citations": len(resolved),
            "n_citations_resolved": sum(r["status"] == "resolved" for r in resolved),
            "citations_not_resolved": [r["as_cited"] for r in resolved
                                       if r["status"] != "resolved"],
            "n_tokens": len(tokens),
            "tokens_by_where": {k: sum(t["where"] == k for t in tokens) for k in WHERE},
            "scan_cited": any(r["family"] == "scan" for r in resolved),
            "min_ocr_mean_conf": min((r["ocr"]["mean_conf"] for r in resolved
                                      if r.get("ocr") and r["ocr"]["mean_conf"] is not None),
                                     default=None),
        },
    }


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
def sheet_name(e: dict) -> str:
    return f"{e['audit_order']:03d}_{e['fp_id']}.md"


def _fence(lines: list[list], omitted: int, numbered: bool = True) -> list[str]:
    out = ["```text"]
    out += [(f"{n:>5}  {t}" if numbered and n else t).replace("```", "'''") for n, t in lines]
    if omitted:
        out.append(f"       ... {omitted} more lines not shown; open the file")
    return [*out, "```"]


def sheet_md(e: dict, row: dict, defs: dict) -> str:
    sl = POOL_SLICE[e["pool"]]
    L = [f"# Evidence sheet {e['audit_order']:03d} — `{e['fp_id']}`", "",
         (f"Written by `{SCRIPT}`; do not edit. A program found the records below. It did not "
          "judge the claim, and nothing here is a verdict. No arm, model, category or "
          "injected-defect information is on this sheet."), "",
         "| | |", "|---|---|",
         f"| world | `{e['world_id']}` (pool `{e['pool']}`, seed {e['seed']}, noise `{e['noise']}`) |",
         f"| world hash | `{e['world_hash']}` (equals the committed manifest) |",
         (f"| regenerate | `uv run python scripts/verify_pool_repro.py --slice {sl} --noise "
          f"{e['noise']} --seeds {e['seed']}-{e['seed']} --workers 1 --keep --pool <scratch>` |"),
         f"| world directory | `<scratch>/{sl}/{e['noise']}/seed{e['seed']}/` |", "",
         "## The claim under audit", "",
         ("Model-written text copied from the blind sheet. It is the thing being judged, not "
          "evidence for itself."), "",
         f"- claimed class: `{e['claimed_class']}`"]
    d = defs.get(e["claimed_class"], {})
    if d.get("taxonomy"):
        L.append(f"- class as `taxonomy.json` describes it: {d['taxonomy']}")
    if d.get("agent_prompt"):
        L.append(f"- class as the agent's instructions describe it: {d['agent_prompt']}")
    L += [f"- citations: `{row['citations']}`", ""]
    if e["claim_has_text"]:
        L += ["> " + row["detail"].replace("\n", "\n> "), ""]
    else:
        L += [("The finding carries no explanatory text: the claim is the class and the "
              "citations alone."), ""]
    L += ["## Cited records", ""]
    for k, r in enumerate(e["citations"], 1):
        L += [f"### {k}. `{r['as_cited']}` — {r['status'].replace('_', ' ')}", ""]
        if r["source"]:
            L.append(f"- file: `{r['source']}`")
        L.append(f"- read as: {r['reading']}")
        if r.get("image_sha256"):
            o = r.get("ocr") or {}
            L.append(f"- image SHA-256: `{r['image_sha256']}`; OCR backend `{o.get('backend')}`, "
                     f"mean confidence {o.get('mean_conf')}")
        L += [f"- note: {n}" for n in r["notes"]]
        L.append("")
        if r["lines"]:
            L += _fence(r["lines"], r["lines_omitted"], numbered=r["family"] != "scan") + [""]
        if r.get("annotations"):
            L += ["Referred to by these lines:", ""]
            L += [f"- {a['kind']} `{a['code']}` ({a['source']} line {a['line']}): `{a['text']}`"
                  for a in r["annotations"]] + [""]
    L += ["## Linked records (same document number; not cited by the claim)", ""]
    any_link = False
    for lk in e["linked"]:
        if not (lk["blocks"] or lk["scans"]):
            if not lk["exists_in_world"]:
                any_link = True
                L += [f"### `{lk['doc_id']}`", "",
                      "No file of the world holds a document with this id.", ""]
            continue
        any_link = True
        L += [f"### `{lk['doc_id']}`", ""]
        for b in lk["blocks"]:
            L += [f"`{b['source']}` — {b['what']}:", ""] + _fence(b["lines"], b["lines_omitted"])
            L.append("")
        for s in lk["scans"]:
            L += [(f"`{s['file']}` — scanned page, image SHA-256 `{s['image_sha256']}`, OCR mean "
                   f"confidence {s['ocr_mean_conf']} (open the PNG; OCR text below):"), ""]
            L += _fence([[0, t] for t in s["ocr_text"]], 0, numbered=False) + [""]
        if lk["annotations"]:
            L += [f"- {a['kind']} `{a['code']}` ({a['source']} line {a['line']}): `{a['text']}`"
                  for a in lk["annotations"]] + [""]
    if not any_link:
        L += ["None beyond the cited records.", ""]
    if e["linked_documents_omitted"]:
        L += [(f"{e['linked_documents_omitted']} further documents named by the claim are not "
              "shown; open them in the world."), ""]
    L += ["## Where the claim's checkable tokens are found (string match, not a judgment)", ""]
    if e["tokens"]:
        L += ["| kind | token in the claim | found |", "|---|---|---|"]
        L += [f"| {t['kind']} | `{t['text']}` | {WHERE_TEXT[t['where']]} |" for t in e["tokens"]]
        L += ["", ("A sum, a rounded figure, a paraphrase or an OCR misreading will show as not "
                   "found although the claim is right; a token can be found although the claim "
                   "built on it is wrong. Read the records.")]
    else:
        L.append("The claim text holds no amount, date, CNPJ, document id, account, CFOP or "
                 "quoted string to look for.")
    c = e["checks"]
    L += ["", "## Before you enter a verdict", "",
          f"- {c['n_citations_resolved']} of {c['n_citations']} citations were resolved by the "
          "program" + ("" if not c["citations_not_resolved"] else
                       ": not resolved: " + ", ".join(f"`{x}`" for x in c["citations_not_resolved"]))
          + ".",
          "- Open every cited scan as an image; do not judge a scan from its OCR text.",
          ("- Enter the verdict in your copy of the CSV, with what you opened in "
           "`evidence_checked`. Codes and the decision order: `docs/FP_AUDIT_REVIEWER.md`."), ""]
    return "\n".join(L)


def index_md(evs: list[dict], reliability: set[str]) -> str:
    L = ["# Evidence sheets for the false-positive hand audit", "",
         (f"Written by `{SCRIPT}`; do not edit. One sheet per sampled item, in `audit_order`, the "
         "order of `../sheets/sheet_primary.csv`. Blind: nothing here names an arm, a model, a "
         "mechanical category or an injected defect. Reviewer guide: "
         "`docs/FP_AUDIT_REVIEWER.md`."), "",
         "`2nd` marks the items of `../sheets/sheet_reliability.csv`.", "",
         "| order | sheet | world | noise | claimed class | citations resolved | 2nd |",
         "|---:|---|---|---|---|---:|:-:|"]
    for e in evs:
        c = e["checks"]
        L.append(f"| {e['audit_order']} | [`{e['fp_id']}`](sheets/{sheet_name(e)}) | "
                 f"`{e['world_id']}` | `{e['noise']}` | `{e['claimed_class']}` | "
                 f"{c['n_citations_resolved']}/{c['n_citations']} | "
                 f"{'x' if e['fp_id'] in reliability else ''} |")
    return "\n".join(L) + "\n"


def manifest(evs: list[dict], worlds: dict) -> dict:
    tok = Counter((t["kind"], t["where"]) for e in evs for t in e["tokens"])
    kinds = sorted({k for k, _ in tok})
    status = Counter(r["status"] for e in evs for r in e["citations"])
    sig = Counter(e["claim_signature"] for e in evs)
    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": "audit aid; holds no verdict and no result about any arm",
        "what": ("for each sampled false positive of the D064 sheet: the records its citations "
                 "name, records linked by document number, and where the claim's checkable "
                 "tokens are found, all read from the regenerated world of the row"),
        "inputs": {f"{FP_DIR}/sheets/sheet_primary.csv": sha256_file(SHEET),
                   "taxonomy.json": sha256_file(REPO / "taxonomy.json"),
                   **{f"results/v22/pool/{s}/POOL_MANIFEST.json":
                      sha256_file(COMMITTED_POOL / s / "POOL_MANIFEST.json")
                      for s in sorted(POOL_SLICE.values())}},
        "never_read": ["sheets/key.csv", "fp_population.jsonl", "<world>/defects.json",
                       "<world>/truth/", "<world>/world.json"],
        "world_files_read": ["efd_contrib.txt", "ecd.txt", "postings.jsonl", "docs/nfe/*.xml",
                             "docs/ocr/*.json", "docs/scans/*.png"],
        "limits": {"max_lines_per_block": MAX_LINES, "max_linked_documents": MAX_LINKED},
        "tesseract_version": worlds["tesseract_version"],
        "n_items": len(evs), "n_worlds": len(worlds["world_hashes"]),
        "world_hashes": worlds["world_hashes"],
        "n_items_without_claim_text": sum(not e["claim_has_text"] for e in evs),
        "citations": {"n": sum(status.values()), "by_status": dict(sorted(status.items()))},
        "items_with_every_citation_resolved": sum(
            e["checks"]["n_citations_resolved"] == e["checks"]["n_citations"] for e in evs),
        "tokens": {"n": sum(tok.values()),
                   "by_kind_and_where": {k: {w: tok[(k, w)] for w in WHERE} for k in kinds},
                   "note": ("string matches over all sampled items together; not broken down by "
                            "arm (the builder does not know the arm) and not a rate of correct "
                            "claims")},
        "repeated_claims": {
            "what": ("items of the sample with the same world, claimed class and cited keys; "
                     "check_v22_fp_verdicts.py warns when one auditor gives them different "
                     "verdicts"),
            "n_groups": sum(n > 1 for n in sig.values()),
            "n_items_in_groups": sum(n for n in sig.values() if n > 1)},
    }


# ---------------------------------------------------------------------------
# build / check
# ---------------------------------------------------------------------------
def build(pool: Path, workers: int = 4) -> tuple[dict[str, str], list[dict], list[dict]]:
    rows = read_sheet()
    worlds = ensure_worlds(pool, worlds_needed(rows), workers)
    defs = class_definitions()
    cache: dict[tuple, World] = {}
    evs = []
    for row in rows:
        k = (row["pool"], row["noise"], row["seed"])
        if k not in cache:
            cache[k] = World(world_dir(pool, *k))
        h = worlds["world_hashes"][f"{row['pool']}/{row['noise']}/seed{row['seed']}"]
        evs.append(evidence_for(cache[k], row, h))
    reliability = {r["fp_id"] for r in read_sheet(RELIABILITY)}
    files = {f"{OUT_DIR}/evidence.jsonl": "".join(
                 json.dumps(e, sort_keys=True, ensure_ascii=False) + "\n" for e in evs),
             f"{OUT_DIR}/EVIDENCE_MANIFEST.json":
                 json.dumps(manifest(evs, worlds), indent=1, sort_keys=True) + "\n",
             f"{OUT_DIR}/INDEX.md": index_md(evs, reliability)}
    for e, row in zip(evs, rows, strict=True):
        files[f"{OUT_DIR}/sheets/{sheet_name(e)}"] = sheet_md(e, row, defs)
    return files, evs, rows


def check_offline() -> list[str]:
    """What can be checked without a world: the committed evidence describes exactly the
    committed sheet, every sheet file exists, and the recorded input hashes are current."""
    errs = []
    rows = read_sheet()
    root = REPO / OUT_DIR
    try:
        evs = [json.loads(x) for x in (root / "evidence.jsonl").read_text().splitlines()]
        man = json.loads((root / "EVIDENCE_MANIFEST.json").read_text())
    except FileNotFoundError as ex:
        return [f"missing {ex.filename}"]
    if [(e["audit_order"], e["fp_id"]) for e in evs] != [(r["audit_order"], r["fp_id"])
                                                         for r in rows]:
        errs.append("evidence.jsonl and sheet_primary.csv differ in items or order")
    for e, r in zip(evs, rows, strict=False):
        want = hashlib.sha256(
            f"{r['claimed_class']}|{r['citations']}|{r['detail']}".encode()).hexdigest()
        if e["claim_sha256"] != want:
            errs.append(f"{e['fp_id']}: the claim on the sheet changed since the evidence was built")
        if not (root / "sheets" / sheet_name(e)).is_file():
            errs.append(f"{e['fp_id']}: sheet file missing")
    extra = {p.name for p in (root / "sheets").glob("*.md")} - {sheet_name(e) for e in evs}
    errs += [f"stray sheet file {x}" for x in sorted(extra)]
    for rel, h in man["inputs"].items():
        if sha256_file(REPO / rel) != h:
            errs.append(f"input changed since the evidence was built: {rel}")
    for name, sl in POOL_SLICE.items():
        committed = json.loads((COMMITTED_POOL / sl / "POOL_MANIFEST.json").read_text())
        for k, h in man["world_hashes"].items():
            p, noise, seed = k.split("/")
            if p == name and committed["world_hashes"].get(f"{noise}/{seed}") != h:
                errs.append(f"{k}: recorded world hash is not the committed one")
    return errs


def write_packet(out: Path, pool: Path, evs: list[dict], files: dict[str, str]) -> int:
    """A local, uncommitted reading packet: each sheet as HTML with the scans it names."""
    out.mkdir(parents=True, exist_ok=True)
    n_img = 0
    links = []
    for e in evs:
        md = files[f"{OUT_DIR}/sheets/{sheet_name(e)}"]
        scans = [r["source"] for r in e["citations"] if r.get("image_sha256")]
        scans += [s["file"] for lk in e["linked"] for s in lk["scans"]]
        imgs = []
        for rel in dict.fromkeys(scans):
            src = world_dir(pool, e["pool"], e["noise"], e["seed"]) / rel
            dst = out / "scans" / f"{e['pool']}_{e['noise']}_seed{e['seed']}" / Path(rel).name
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists():
                shutil.copyfile(src, dst)
                n_img += 1
            imgs.append(f"<h3>{html.escape(rel)}</h3><img src='{dst.relative_to(out)}' "
                        "style='max-width:100%;border:1px solid #999'>")
        name = sheet_name(e)[:-3] + ".html"
        (out / name).write_text(
            "<!doctype html><meta charset='utf-8'><title>" + html.escape(e["fp_id"])
            + "</title><body style='font-family:sans-serif;max-width:1100px;margin:2em auto'>"
            + "<p><a href='index.html'>index</a></p><pre style='white-space:pre-wrap'>"
            + html.escape(md) + "</pre><h2>Scans named by the claim or linked to it</h2>"
            + ("".join(imgs) or "<p>none</p>") + "</body>\n")
        links.append(f"<li><a href='{name}'>{e['audit_order']:03d} {e['fp_id']}</a> "
                     f"{html.escape(e['claimed_class'])}</li>")
    (out / "index.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>FP audit packet</title><body "
        "style='font-family:sans-serif'><h1>False-positive audit: reading packet</h1><p>Local "
        "copy, not evidence and not committed. Enter verdicts in your CSV, not here.</p><ol>"
        + "".join(links) + "</ol></body>\n")
    return n_img


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pool", help="scratch directory for the regenerated worlds (kept)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true",
                    help="write nothing; with --pool rebuild and compare, without it check offline")
    ap.add_argument("--packet", help="also write a local HTML reading packet with the scans here")
    a = ap.parse_args(argv)
    if a.check and not a.pool:
        errs = check_offline()
        for e in errs:
            print(f"evidence: {e}")
        print("fp evidence (offline): " + ("FAIL" if errs else "ok"))
        return 1 if errs else 0
    if not a.pool:
        ap.error("--pool <scratch> is needed to build (the worlds are regenerated there)")
    files, evs, _rows = build(Path(a.pool), a.workers)
    root = REPO / OUT_DIR
    stale = [p for p, text in files.items()
             if not (REPO / p).is_file() or (REPO / p).read_text() != text]
    stray = sorted(str(p.relative_to(REPO)) for p in (root / "sheets").glob("*.md")
                   if str(p.relative_to(REPO)) not in files) if root.is_dir() else []
    if a.check:
        for p in stale + stray:
            print(f"stale: {p}")
        print(f"fp evidence (regenerated {len(evs)} items): " + ("FAIL" if stale or stray else "ok"))
        return 1 if stale or stray else 0
    for p in stray:
        (REPO / p).unlink()
    for p, text in files.items():
        (REPO / p).parent.mkdir(parents=True, exist_ok=True)
        (REPO / p).write_text(text)
    print(f"wrote {len(files)} files ({len(stale)} changed) for {len(evs)} sampled items")
    if a.packet:
        n = write_packet(Path(a.packet), Path(a.pool), evs, files)
        print(f"packet: {a.packet} ({n} scans copied)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
