"""Read-only SQLite index over the visible filing set.

Built deterministically at reset() from ecd.txt, efd_contrib.txt,
postings.jsonl, docs/nfe/*.xml and (v2 scan worlds) docs/ocr/*.json — never
from truth/. Column names come positionally from the vendored spec tables
(never re-hardcoded); SPED comma-decimal numerics are stored as REAL so
agents can filter arithmetically, everything else stays TEXT as rendered.

Enforcement: sqlite3 authorizer allows SELECT/READ/FUNCTION only; writes,
PRAGMA, ATTACH and statement chaining are rejected before execution.
"""

from __future__ import annotations

import json
import re
import sqlite3
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..records import parse_file
from ..spec import ECD, EFD_CONTRIB

# table -> (source file, SPED record) — provenance for receipt minting.
TABLE_ORIGIN = {
    "ecd_i050": ("ecd.txt", "I050"),
    "ecd_i155": ("ecd.txt", "I155"),
    "ecd_i200": ("ecd.txt", "I200"),
    "ecd_i250": ("ecd.txt", "I250"),
    "ecd_j100": ("ecd.txt", "J100"),
    "ecd_j150": ("ecd.txt", "J150"),
    "efd_0150": ("efd_contrib.txt", "0150"),
    "efd_c100": ("efd_contrib.txt", "C100"),
    "efd_c170": ("efd_contrib.txt", "C170"),
    "efd_m200": ("efd_contrib.txt", "M200"),
    "efd_m600": ("efd_contrib.txt", "M600"),
    "postings": ("postings.jsonl", "LCTO"),
    "nfe_xml": ("docs/nfe", "NFe"),
    "ocr_docs": ("docs/ocr", "OCR"),
    "ocr_spans": ("docs/ocr", "OCR"),
}

# key columns a citation may anchor on, per table — first hit wins for the
# row's primary observed_record, the rest are indexed as alternates.
KEY_COLUMNS = ["num_lcto", "num_doc", "doc_id", "cod_part", "cod_cta", "cod_agl"]

MAX_ROWS = 50
MAX_CELL = 300
MAX_OUT_CHARS = 2500


def _num(s: str):
    """Comma-decimal SPED numeric -> float for REAL storage; else None."""
    if s == "" or s is None:
        return None
    try:
        return float(Decimal(s.replace(",", ".")))
    except (InvalidOperation, AttributeError):
        return None


def _spec_columns(spec, reg: str) -> list[tuple[str, str]]:
    """(column_name, kind) for the post-REG positional fields of a record."""
    rec = spec.records[reg]
    return [(f.code.lower(), f.kind) for f in rec.fields[1:]]


def _create(con: sqlite3.Connection, table: str,
            cols: list[tuple[str, str]], extra: list[tuple[str, str]]) -> None:
    defs = ["line_no INTEGER"]
    seen = {"line_no"}
    for name, kind in extra + cols:
        if name in seen:
            continue
        seen.add(name)
        aff = "REAL" if kind == "numeric" else "TEXT"
        defs.append(f'"{name}" {aff}')
    con.execute(f'CREATE TABLE "{table}" ({", ".join(defs)})')


def _insert(con: sqlite3.Connection, table: str, row: dict) -> None:
    cols = list(row.keys())
    ph = ", ".join("?" for _ in cols)
    names = ", ".join(f'"{c}"' for c in cols)
    con.execute(f'INSERT INTO "{table}" ({names}) VALUES ({ph})',
                [row[c] for c in cols])


def _coerce(fields: list[str], cols: list[tuple[str, str]]) -> dict:
    out = {}
    for i, (name, kind) in enumerate(cols):
        raw = fields[i] if i < len(fields) else ""
        if kind == "numeric":
            out[name] = _num(raw)
        else:
            out[name] = raw
    return out


def build_index(world_dir: str | Path) -> sqlite3.Connection:
    """Parse the visible filing set into an in-memory read-only database."""
    w = Path(world_dir)
    con = sqlite3.connect(":memory:", check_same_thread=False)

    # ---- ECD tables (context: enclosing I150 periodo / I200 num_lcto) ----
    ecd_tables = {r: f"ecd_{r.lower()}" for r in
                  ("I050", "I155", "I200", "I250", "J100", "J150")}
    ecd_cols = {r: _spec_columns(ECD, r) for r in ecd_tables}
    _create(con, "ecd_i050", ecd_cols["I050"], [])
    _create(con, "ecd_i155", ecd_cols["I155"], [("periodo", "text")])
    _create(con, "ecd_i200", ecd_cols["I200"], [])
    _create(con, "ecd_i250", ecd_cols["I250"], [("num_lcto", "text"),
                                                ("dt_lcto", "text")])
    _create(con, "ecd_j100", ecd_cols["J100"], [])
    _create(con, "ecd_j150", ecd_cols["J150"], [])

    ecd_text = (w / "ecd.txt").read_text()
    periodo, num_lcto, dt_lcto = "", "", ""
    for rec in parse_file(ecd_text):
        if rec.reg == "I150":
            dt_fin = rec.fields[1] if len(rec.fields) > 1 else ""
            periodo = f"{dt_fin[4:8]}-{dt_fin[2:4]}" if len(dt_fin) == 8 else ""
            continue
        if rec.reg == "I200":
            num_lcto = rec.fields[0] if rec.fields else ""
            dt_lcto = rec.fields[1] if len(rec.fields) > 1 else ""
        if rec.reg not in ecd_tables:
            continue
        row = {"line_no": rec.line, **_coerce(rec.fields, ecd_cols[rec.reg])}
        if rec.reg == "I155":
            row["periodo"] = periodo
        elif rec.reg == "I250":
            row["num_lcto"] = num_lcto
            row["dt_lcto"] = dt_lcto
        _insert(con, ecd_tables[rec.reg], row)

    # ---- EFD tables (context: enclosing C100 num_doc for C170) ----
    efd_tables = {r: f"efd_{r.lower()}" for r in
                  ("0150", "C100", "C170", "M200", "M600")}
    efd_cols = {r: _spec_columns(EFD_CONTRIB, r) for r in efd_tables}
    _create(con, "efd_0150", efd_cols["0150"], [])
    _create(con, "efd_c100", efd_cols["C100"], [])
    _create(con, "efd_c170", efd_cols["C170"], [("num_doc", "text")])
    _create(con, "efd_m200", efd_cols["M200"], [])
    _create(con, "efd_m600", efd_cols["M600"], [])

    efd_text = (w / "efd_contrib.txt").read_text()
    cur_doc = ""
    num_doc_idx = next(i for i, (n, _) in enumerate(efd_cols["C100"])
                       if n == "num_doc")
    for rec in parse_file(efd_text):
        if rec.reg == "C100":
            cur_doc = rec.fields[num_doc_idx] if len(rec.fields) > num_doc_idx else ""
        if rec.reg not in efd_tables:
            continue
        row = {"line_no": rec.line, **_coerce(rec.fields, efd_cols[rec.reg])}
        if rec.reg == "C170":
            row["num_doc"] = cur_doc
        _insert(con, efd_tables[rec.reg], row)

    # ---- postings (line-granular, parent context carried down) ----
    _create(con, "postings", [
        ("num_lcto", "text"), ("dt_lcto", "text"), ("doc_id", "text"),
        ("vl_lcto", "numeric"), ("ind_lcto", "text"), ("cod_cta", "text"),
        ("dc", "text"), ("vl", "numeric"), ("hist", "text"),
        ("cod_part", "text"), ("num_arq", "text"),
    ], [])
    postings_path = w / "postings.jsonl"
    if postings_path.exists():
        for i, ln in enumerate(postings_path.read_text().splitlines(), 1):
            if not ln.strip():
                continue
            p = json.loads(ln)
            for line in p.get("lines", []):
                _insert(con, "postings", {
                    "line_no": i, "num_lcto": p.get("num_lcto", ""),
                    "dt_lcto": p.get("dt_lcto", ""), "doc_id": p.get("doc_id") or "",
                    "vl_lcto": _num(str(p.get("vl_lcto", ""))),
                    "ind_lcto": p.get("ind_lcto", ""),
                    "cod_cta": line.get("cod_cta", ""), "dc": line.get("dc", ""),
                    "vl": _num(str(line.get("vl", ""))),
                    "hist": line.get("hist", ""),
                    "cod_part": line.get("cod_part", "") or "",
                    "num_arq": line.get("num_arq", "") or "",
                })

    # ---- NF-e XML index ----
    _create(con, "nfe_xml", [
        ("doc_id", "text"), ("num_doc", "text"), ("chv_nfe", "text"),
        ("dt_emi", "text"), ("cnpj_emit", "text"), ("vl_nf", "numeric"),
        ("cfops_json", "text"), ("items_json", "text"),
    ], [])
    nfe_dir = w / "docs" / "nfe"
    if nfe_dir.is_dir():
        for i, xp in enumerate(sorted(nfe_dir.glob("*.xml")), 1):
            try:
                root = ET.fromstring(xp.read_text())
            except ET.ParseError:
                continue

            def txt(tag: str, root: ET.Element = root) -> str:
                el = root.find(f".//{tag}")
                return el.text if el is not None and el.text else ""

            cfops = sorted({el.text for el in root.iter("CFOP") if el.text})
            items = [{"cfop": (p.findtext("CFOP") or ""),
                      "xprod": (p.findtext("xProd") or ""),
                      "vprod": (p.findtext("vProd") or "")}
                     for p in root.iter("prod")]
            inf = root.find(".//infNFe")
            chv = (inf.get("Id") or "")[3:] if inf is not None else ""
            _insert(con, "nfe_xml", {
                "line_no": i, "doc_id": xp.stem, "num_doc": txt("nNF"),
                "chv_nfe": chv, "dt_emi": txt("dhEmi"), "cnpj_emit": txt("CNPJ"),
                "vl_nf": _num(txt("vNF")), "cfops_json": json.dumps(cfops),
                "items_json": json.dumps(items, ensure_ascii=False),
            })

    # ---- OCR cache tables (populated in v2 scan worlds; empty otherwise) ----
    _create(con, "ocr_docs", [
        ("doc_id", "text"), ("doc_type", "text"), ("rel_path", "text"),
        ("page_count", "numeric"), ("mean_conf", "numeric"), ("full_text", "text"),
    ], [])
    _create(con, "ocr_spans", [
        ("doc_id", "text"), ("page", "numeric"), ("span_id", "text"),
        ("x0", "numeric"), ("y0", "numeric"), ("x1", "numeric"), ("y1", "numeric"),
        ("text", "text"), ("conf", "numeric"),
    ], [])
    ocr_dir = w / "docs" / "ocr"
    if ocr_dir.is_dir():
        for i, jp in enumerate(sorted(ocr_dir.glob("*.json")), 1):
            doc = json.loads(jp.read_text())
            _insert(con, "ocr_docs", {
                "line_no": i, "doc_id": doc.get("doc_id", jp.stem),
                "doc_type": doc.get("doc_type", ""), "rel_path": doc.get("rel_path", ""),
                "page_count": doc.get("page_count", 1),
                "mean_conf": doc.get("mean_conf", 0.0),
                "full_text": doc.get("full_text", ""),
            })
            for sp in doc.get("spans", []):
                bb = sp.get("bbox", [0, 0, 0, 0])
                _insert(con, "ocr_spans", {
                    "line_no": i, "doc_id": doc.get("doc_id", jp.stem),
                    "page": sp.get("page", 1), "span_id": sp.get("span_id", ""),
                    "x0": bb[0], "y0": bb[1], "x1": bb[2], "y1": bb[3],
                    "text": sp.get("text", ""), "conf": sp.get("conf", 0.0),
                })

    con.execute("PRAGMA query_only = ON")
    return con


# ---- SELECT-only enforcement ----

_FORBIDDEN = ("pragma", "attach", "detach", "insert", "update", "delete",
              "drop", "create", "alter", "replace", "vacuum", "reindex",
              "begin", "commit", "rollback", "savepoint")


def validate_select(sql: str) -> str | None:
    """Return an error string when the statement is not a single SELECT."""
    s = sql.strip().rstrip(";").strip()
    if not s:
        return "empty statement"
    if ";" in s:
        return "a single SELECT statement only — no chained statements"
    low = s.lower()
    if not low.startswith(("select", "with")):
        return "SELECT statements only"
    for kw in _FORBIDDEN:
        # keyword as a whole word anywhere outside of string literals is
        # rejected; the authorizer is the second line of defense.
        if re.search(rf"\b{kw}\b", low):
            return f"read-only index — '{kw}' is not allowed"
    return None


def _authorizer(action, arg1, arg2, dbname, source):
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ,
                  sqlite3.SQLITE_FUNCTION):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def run_query(con: sqlite3.Connection, sql: str, limit: int = MAX_ROWS
              ) -> tuple[list[str], list[tuple], str | None]:
    """Execute a validated read-only query. Returns (columns, rows, error)."""
    err = validate_select(sql)
    if err:
        return [], [], err
    limit = max(1, min(int(limit), MAX_ROWS))
    con.set_authorizer(_authorizer)
    try:
        cur = con.execute(sql.strip().rstrip(";"))
        cols = [d[0] for d in cur.description or []]
        rows = cur.fetchmany(limit + 1)
        rows = rows[:limit]
        return cols, rows, None
    except (sqlite3.Error, sqlite3.Warning) as e:  # type: ignore[attr-defined]
        return [], [], f"sql error: {e}"
    finally:
        con.set_authorizer(None)


def format_rows(cols: list[str], rows: list[tuple]) -> str:
    """Compact pipe table, cell-capped, budgeted to <MAX_OUT_CHARS."""
    out = []
    if cols:
        out.append("|".join(cols))
    total = len(out[0]) if out else 0
    for row in rows:
        line = "|".join(str(c)[:MAX_CELL] if c is not None else "" for c in row)
        if total + len(line) + 1 > MAX_OUT_CHARS:
            out.append("…")
            break
        out.append(line)
        total += len(line) + 1
    return "\n".join(out) or "no rows"


# key columns per table for the brief — join keys, money, dates, ids only.
# Full column discovery is one cheap SELECT * LIMIT 3 away when needed; the
# brief budget is for judgment, not data dictionary (D026 horizon fix).
KEY_COLS = {
    "ecd_i200": ["num_lcto", "dt_lcto", "vl_lcto"],
    "ecd_i250": ["num_lcto", "dt_lcto", "cod_cta", "vl_dc", "ind_dc", "hist", "num_arq"],
    "efd_0150": ["cod_part", "nome", "cnpj"],
    "efd_c100": ["num_doc", "cod_part", "dt_doc", "vl_doc", "ind_oper"],
    "efd_c170": ["num_doc", "cfop", "vl_item", "vl_pis", "vl_cofins", "descr_compl"],
    "efd_m200": ["vl_tot_cont_nc_per", "vl_tot_cred_desc", "vl_tot_cont_nc_dev", "vl_tot_cont_rec"],
    "efd_m600": ["vl_tot_cont_nc_per", "vl_tot_cred_desc", "vl_tot_cont_nc_dev", "vl_tot_cont_rec"],
    "postings": ["num_lcto", "dt_lcto", "doc_id", "vl_lcto", "cod_cta", "dc", "hist"],
    "nfe_xml": ["doc_id", "num_doc", "dt_emi", "vl_nf", "cnpj_emit", "cfops_json"],
    "ocr_docs": ["doc_id", "doc_type", "full_text", "mean_conf"],
    "ocr_spans": ["doc_id", "span_id", "text", "conf", "x0", "y0", "x1", "y1"],
}


def schema_text(con: sqlite3.Connection) -> str:
    """Key-columns-only listing — compact enough for the horizon budget."""
    lines = []
    for (tname,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        cols = KEY_COLS.get(tname)
        if cols is None:
            cols = [r[1] for r in con.execute(f'PRAGMA table_info("{tname}")')][:6]
        lines.append(f"{tname}({', '.join(cols)})")
    return "\n".join(lines)
