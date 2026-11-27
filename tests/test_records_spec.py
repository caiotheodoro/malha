from decimal import Decimal

from malha.records import parse_line, render_record
from malha.spec import ECD, EFD_CONTRIB, Spec


def test_render_record_order_and_comma_decimal():
    line = render_record(ECD, "I155", {
        "COD_CTA": "1.01.01", "VL_SLD_INI": Decimal("100.50"), "IND_DC_INI": "D",
        "VL_DEB": Decimal(10), "VL_CRED": Decimal(0),
        "VL_SLD_FIN": Decimal("110.50"), "IND_DC_FIN": "D",
    })
    assert line.startswith("|I155|")
    assert "100,50" in line
    reg, fields = parse_line(line)
    assert reg == "I155"
    assert fields[0] == "1.01.01"


def test_parse_line_rejects_malformed():
    assert parse_line("not a record") is None
    assert parse_line("|I155|unclosed") is None


def test_spec_integrity_and_coverage():
    s = Spec.load("ecd")
    for reg in s.coverage:
        assert reg in s.records, f"coverage reg {reg} missing from spec"
    s2 = Spec.load("efd_contrib")
    for reg in s2.coverage:
        assert reg in s2.records


def test_efd_0000_has_cnpj_after_override():
    codes = [f.code for f in EFD_CONTRIB.records["0000"].fields]
    assert "CNPJ" in codes
    assert "TIPO_ESCRIT" in codes
