"""SQL index tests — schema, SELECT-only enforcement, context propagation,
row fidelity against the source artifacts."""

import json

import pytest

from malha.env.sql_index import build_index, run_query, validate_select
from malha.forge.generator import build_world, emit
from malha.records import parse_file


@pytest.fixture()
def world(tmp_path):
    w = build_world(42, defect_classes=[])
    d = tmp_path / "w"
    emit(w, d)
    return d


def test_tables_exist(world):
    con = build_index(world)
    names = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    for t in ("ecd_i050", "ecd_i155", "ecd_i200", "ecd_i250", "ecd_j100",
              "efd_0150", "efd_c100", "efd_c170", "efd_m200", "postings",
              "nfe_xml", "ocr_docs", "ocr_spans"):
        assert t in names


def test_row_counts_match_source(world):
    con = build_index(world)
    ecd = parse_file((world / "ecd.txt").read_text())
    n_i250 = sum(1 for r in ecd if r.reg == "I250")
    n_sql = con.execute("SELECT COUNT(*) FROM ecd_i250").fetchone()[0]
    assert n_sql == n_i250
    n_post_lines = sum(len(json.loads(l)["lines"])
                       for l in (world / "postings.jsonl").read_text().splitlines()
                       if l.strip())
    assert con.execute("SELECT COUNT(*) FROM postings").fetchone()[0] == n_post_lines


def test_i250_context_propagation(world):
    """I250 rows carry the enclosing I200's num_lcto — the anchor key."""
    con = build_index(world)
    rows = con.execute(
        "SELECT num_lcto, cod_cta, vl_dc FROM ecd_i250 LIMIT 5").fetchall()
    assert all(r[0] for r in rows)
    # cross-check against the raw file: first I200 num_lcto owns first I250s
    ecd = parse_file((world / "ecd.txt").read_text())
    first_lcto = next(r.fields[0] for r in ecd if r.reg == "I200")
    assert rows[0][0] == first_lcto


def test_c170_carries_parent_num_doc(world):
    con = build_index(world)
    rows = con.execute(
        "SELECT num_doc, cfop FROM efd_c170 WHERE num_doc != '' LIMIT 5").fetchall()
    assert rows, "C170 rows must carry enclosing C100 num_doc"
    valid = {r[0] for r in con.execute("SELECT num_doc FROM efd_c100")}
    assert all(r[0] in valid for r in rows)


def test_i155_periodo(world):
    con = build_index(world)
    meses = {r[0] for r in con.execute("SELECT DISTINCT periodo FROM ecd_i155")}
    assert "2025-12" in meses
    assert len(meses) == 12


def test_nfe_xml_index(world):
    con = build_index(world)
    rows = con.execute("SELECT doc_id, num_doc, vl_nf FROM nfe_xml LIMIT 3").fetchall()
    assert rows and rows[0][0].startswith("NFE-")
    assert rows[0][1] and rows[0][2] > 0


def test_numeric_arithmetic(world):
    """comma-decimal SPED numerics must be queryable as REAL."""
    con = build_index(world)
    _cols, rows, err = run_query(
        con, "SELECT num_doc, vl_doc FROM efd_c100 WHERE vl_doc > 1000 ORDER BY vl_doc DESC")
    assert err is None
    assert rows and all(isinstance(r[1], float) for r in rows)
    assert all(rows[i][1] >= rows[i + 1][1] for i in range(len(rows) - 1))


@pytest.mark.parametrize("bad", [
    "INSERT INTO ecd_i250 VALUES (1)",
    "UPDATE ecd_i250 SET vl_dc = 0",
    "DELETE FROM ecd_i250",
    "DROP TABLE ecd_i250",
    "PRAGMA table_info(ecd_i250)",
    "ATTACH DATABASE 'x' AS x",
    "SELECT * FROM ecd_i250; DROP TABLE ecd_i250",
    "CREATE TABLE evil (a)",
])
def test_select_only_enforcement(bad):
    assert validate_select(bad) is not None


def test_key_cols_match_actual_schema(world):
    """D033 regression test: every column advertised in schema_text must exist."""
    from malha.env.sql_index import KEY_COLS
    con = build_index(world)
    for table, cols in KEY_COLS.items():
        actual = {r[1] for r in con.execute(f'PRAGMA table_info("{table}")')}
        assert actual, f"missing table {table}"
        missing = [c for c in cols if c not in actual]
        assert not missing, f"{table} KEY_COLS has nonexistent columns: {missing}"


@pytest.mark.parametrize("good", [
    "SELECT num_doc FROM efd_c100",
    "select * from postings where vl > 10",
    "WITH x AS (SELECT 1) SELECT * FROM x",
    "SELECT COUNT(*) c FROM ecd_i250 GROUP BY cod_cta",
])
def test_valid_selects_pass(good):
    assert validate_select(good) is None


def test_write_execution_blocked_by_authorizer(world):
    """Even if validation is bypassed, the authorizer denies writes."""
    con = build_index(world)
    _, _, err = run_query(con, "SELECT * FROM ecd_i250")
    assert err is None
    import sqlite3
    with pytest.raises((sqlite3.Error, sqlite3.Warning)):  # type: ignore[attr-defined]
        con.set_authorizer(lambda a, *args: sqlite3.SQLITE_DENY)
        con.execute("DELETE FROM ecd_i250")


def test_row_cap(world):
    con = build_index(world)
    _cols, rows, err = run_query(con, "SELECT * FROM ecd_i250", limit=50)
    assert err is None and len(rows) <= 50


def test_index_determinism(world, tmp_path):
    w2 = build_world(42, defect_classes=[])
    d2 = tmp_path / "w2"
    emit(w2, d2)
    con1, con2 = build_index(world), build_index(d2)
    assert (con1.execute("SELECT * FROM ecd_i250 ORDER BY line_no").fetchall()
            == con2.execute("SELECT * FROM ecd_i250 ORDER BY line_no").fetchall())
    assert (con1.execute("SELECT * FROM postings ORDER BY line_no").fetchall()
            == con2.execute("SELECT * FROM postings ORDER BY line_no").fetchall())
