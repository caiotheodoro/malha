"""Extract SPED field tables from vendored python-sped registros.py sources.

Provenance (recorded in the output JSON):
  - ecd_registros.py          -> https://github.com/sped-br/python-sped/blob/master/sped/ecd/registros.py
  - efd_contrib_registros.py  -> https://github.com/sped-br/python-sped/blob/master/sped/efd/pis_cofins/registros.py

These sources encode the official leiaute field orders. They are a *seed* for
the L1 layout validator, not a replacement for the official Guia Pratico PDFs:
data/spec/EXTRACTION.md records the gap and the trigger that resolves it.

Usage: uv run python scripts/extract_spec.py
Output: data/spec/ecd_v1.json, data/spec/efd_contrib_v1.json
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

SPEC_SRC = Path(__file__).resolve().parent.parent / "data" / "spec" / "src"
OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "spec"

# v1 record coverage. Everything outside these lists is declared unchecked in
# docs/COVERAGE.md.
ECD_V1 = [
    "0000", "0001", "0150", "0990",
    "I001", "I010", "I050", "I051", "I075", "I100", "I150", "I155",
    "I200", "I250", "I350", "I355", "I990",
    "J001", "J005", "J100", "J150", "J990",
    "9001", "9900", "9990", "9999",
]
EFD_V1 = [
    "0000", "0001", "0110", "0140", "0150", "0190", "0200", "0990",
    "A001", "A100", "A170", "A990",
    "C001", "C010", "C100", "C170", "C190", "C500", "C501", "C505", "C990",
    "M001", "M100", "M105", "M200", "M500", "M505", "M600", "M990",
    "9001", "9900", "9990", "9999",
]

CLASS_RE = re.compile(r"class Registro(\w+)\(Registro\):")
CAMPO_RE = re.compile(
    r"Campo(Fixo|Data|Numerico|Alfanumerico)?\(([^)]*)\)", re.DOTALL
)

# Known quirks in the vendored source, normalized here and documented so a
# reviewer can check each against the official leiaute:
#  - C100 lists CHV_NFE twice (index 9 and 10); the leiaute carries it once, at
#    position 10. We drop the index-9 duplicate.
#  - 'COD_SIT;' carries a stray semicolon in the source code field name.
#
# OVERRIDES — fields the vendored source omits vs the official Guia Pratico
# leiaute (high-confidence corrections only; the full cross-check is the
# trigger in data/spec/EXTRACTION.md). Format: reg -> inserted field dicts,
# positioned by 'index'.
OVERRIDES = {
    "efd": {
        "0000": [
            {"index": 3, "code": "TIPO_ESCRIT", "kind": "text", "required": True},
            {"index": 4, "code": "IND_SIT_ESP", "kind": "text", "required": False},
            {"index": 9, "code": "CNPJ", "kind": "text", "required": True},
        ],
        "0150": [
            {"index": 5, "code": "CNPJ", "kind": "text", "required": False},
        ],
        "C010": [
            {"index": 2, "code": "CNPJ", "kind": "text", "required": True},
        ],
    },
    "ecd": {},
}


def _apply_overrides(module: str, records: dict[str, dict]) -> None:
    for reg_id, ins in OVERRIDES.get(module, {}).items():
        if reg_id not in records:
            continue
        fields = records[reg_id]["fields"]
        existing = {f["code"] for f in fields}
        for f in ins:
            if f["code"] in existing:
                continue
            f.setdefault("required", False)
            fields.append(f)
        fields.sort(key=lambda x: x.get("index", 0))
        for i, f in enumerate(fields, start=1):
            f["index"] = i
def _fix_quirks(reg_id: str, fields: list[dict]) -> list[dict]:
    for f in fields:
        if "code" in f:
            f["code"] = f["code"].rstrip(";")
    out = []
    dropped_first = False
    n_chv = sum(1 for f in fields if f.get("code") == "CHV_NFE")
    for f in fields:
        if (
            reg_id == "C100"
            and f.get("code") == "CHV_NFE"
            and n_chv > 1
            and not dropped_first
        ):
            dropped_first = True
            continue
        out.append(f)
    return out


def parse_args(argstr: str) -> dict:
    """Parse a Campo(...) argument list into a dict."""
    parts = [p.strip() for p in argstr.split(",")]
    positional = [p for p in parts if "=" not in p]
    kw = {}
    for p in parts:
        if "=" in p:
            k, v = p.split("=", 1)
            kw[k.strip()] = v.strip()
    out: dict = {}
    if len(positional) >= 1:
        out["index"] = int(positional[0])
    if len(positional) >= 2:
        out["code"] = positional[1].strip("'\"")
    if len(positional) >= 3:
        out["fixed"] = positional[2].strip("'\"")
    if "precisao" in kw:
        out["precision"] = int(kw["precisao"])
    if "tamanho" in kw:
        out["length"] = int(kw["tamanho"])
    if "obrigatorio" in kw:
        out["required"] = kw["obrigatorio"] == "True"
    return out


KIND_MAP = {
    "Fixo": "fixed",
    "Data": "date",
    "Numerico": "numeric",
    "Alfanumerico": "text",
    None: "text",
}


def extract(source: Path, subset: list[str]) -> dict:
    text = source.read_text(encoding="utf-8")
    records: dict[str, dict] = {}
    matches = list(CLASS_RE.finditer(text))
    for i, m in enumerate(matches):
        reg_id = m.group(1)
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[start:end]
        doc_match = re.search(r'"""(.*?)"""', block, re.DOTALL)
        doc = " ".join(doc_match.group(1).split()) if doc_match else ""
        fields = []
        for cm in CAMPO_RE.finditer(block):
            kind, args = cm.group(1), cm.group(2)
            f = parse_args(args)
            f["kind"] = KIND_MAP[kind]
            f.setdefault("required", kind == "Fixo")
            fields.append(f)
        fields.sort(key=lambda f: f.get("index", 0))
        fields = _fix_quirks(reg_id, fields)
        records[reg_id] = {"description": doc, "fields": fields}

    module = "efd" if "efd" in source.name else "ecd"
    _apply_overrides(module, records)

    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    return {
        "provenance": {
            "source_url": f"https://github.com/sped-br/python-sped/blob/master/{source.name.replace('efd_contrib', 'sped/efd/pis_cofins').replace('ecd', 'sped/ecd')}",
            "source_sha256": sha,
            "extracted_at": "2026-11-24",
            "note": "Seed spec transcoded from python-sped encodings of the official leiaute. See data/spec/EXTRACTION.md for the verification trigger against the official Guia Pratico.",
        },
        "coverage": subset,
        "records": {r: records[r] for r in subset if r in records},
        "missing_from_source": [r for r in subset if r not in records],
    }


def main() -> int:
    ecd = extract(SPEC_SRC / "ecd_registros.py", ECD_V1)
    efd = extract(SPEC_SRC / "efd_contrib_registros.py", EFD_V1)
    (OUT_DIR / "ecd_v1.json").write_text(json.dumps(ecd, indent=2, ensure_ascii=False) + "\n")
    (OUT_DIR / "efd_contrib_v1.json").write_text(json.dumps(efd, indent=2, ensure_ascii=False) + "\n")
    print(f"ECD: {len(ecd['records'])}/{len(ECD_V1)} records extracted; missing={ecd['missing_from_source']}")
    print(f"EFD-Contrib: {len(efd['records'])}/{len(EFD_V1)} records extracted; missing={efd['missing_from_source']}")
    return 0 if not ecd["missing_from_source"] and not efd["missing_from_source"] else 1


if __name__ == "__main__":
    sys.exit(main())
