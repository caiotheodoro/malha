"""Regression tests for SPED semantic correctness beyond pipe-count validity."""
from decimal import Decimal

from malha.forge.generator import build_world
from malha.forge.render import render_efd_contrib, render_nfe_xml
from malha.spec import EFD_CONTRIB


def _parse(line: str, reg: str) -> dict:
    parts = line.strip().split("|")[1:-1]
    spec = EFD_CONTRIB.records[reg]
    assert parts[0] == reg
    return {
        f.code.lower(): parts[f.index - 1]
        for f in spec.fields
        if f.index - 1 < len(parts)
    }


def test_efd_indicator_direction_and_tax_semantics():
    world = build_world(101, months=1, defect_classes=[])
    lines = render_efd_contrib(world).splitlines()

    assert _parse(lines[1], "0001")["ind_mov"] == "0"
    r0110 = _parse(next(l for l in lines if l.startswith("|0110|")), "0110")
    assert r0110["cod_inc_trib"] == "1"
    assert r0110["ind_reg_cum"] == ""

    docs = {d["num_doc"]: d for d in world["c_docs"]}
    c100 = [_parse(l, "C100") for l in lines if l.startswith("|C100|")]
    out = next(r for r in c100 if docs[r["num_doc"]]["direction"] == "out")
    inn = next(r for r in c100 if docs[r["num_doc"]]["direction"] == "in")
    assert (out["ind_oper"], out["ind_emit"]) == ("1", "0")
    assert (inn["ind_oper"], inn["ind_emit"]) == ("0", "1")

    current_doc = None
    rows = []
    for line in lines:
        if line.startswith("|C100|"):
            current_doc = _parse(line, "C100")["num_doc"]
        elif line.startswith("|C170|"):
            r = _parse(line, "C170")
            r["direction"] = docs[current_doc]["direction"]
            r["creditable"] = docs[current_doc]["creditable"]
            rows.append(r)
    out_item = next(r for r in rows if r["direction"] == "out")
    assert out_item["cst_pis"] == out_item["cst_cofins"] == "01"
    assert Decimal(out_item["vl_pis"].replace(",", ".")) > 0
    assert Decimal(out_item["vl_cofins"].replace(",", ".")) > 0
    credit_item = next(r for r in rows if r["direction"] == "in" and r["creditable"])
    noncredit_item = next(r for r in rows if r["direction"] == "in" and not r["creditable"])
    assert credit_item["cst_pis"] == "50"
    assert noncredit_item["cst_pis"] == "70"


def test_control_block_counts_include_control_records():
    world = build_world(102, months=1, defect_classes=[])
    lines = render_efd_contrib(world).splitlines()
    counts = {
        _parse(l, "9900")["reg_blc"]: int(_parse(l, "9900")["qtd_reg_blc"])
        for l in lines if l.startswith("|9900|")
    }
    actual = {}
    for line in lines:
        reg = line.split("|")[1]
        actual[reg] = actual.get(reg, 0) + 1
    assert set(counts) == set(actual)
    assert counts == actual
    assert "9900" in counts and "9990" in counts and "9999" in counts
    assert int(_parse(lines[-1], "9999")["qtd_lin"]) == len(lines)


def test_nfe_emitter_recipient_follow_direction():
    world = build_world(103, months=1, defect_classes=[])
    parts = {p["cod_part"]: p for p in world["participants"]}
    outdoc = next(d for d in world["c_docs"] if d["direction"] == "out")
    indoc = next(d for d in world["c_docs"] if d["direction"] == "in")
    outxml = render_nfe_xml(outdoc, world["company"], parts)
    inxml = render_nfe_xml(indoc, world["company"], parts)
    assert f"<emit><CNPJ>{world['company']['cnpj']}</CNPJ>" in outxml
    assert f"<dest><CNPJ>{parts[outdoc['cod_part']]['cnpj']}</CNPJ>" in outxml
    assert f"<emit><CNPJ>{parts[indoc['cod_part']]['cnpj']}</CNPJ>" in inxml
    assert f"<dest><CNPJ>{world['company']['cnpj']}</CNPJ>" in inxml
