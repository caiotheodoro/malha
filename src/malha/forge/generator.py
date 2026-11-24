"""World generator: seed -> complete filing set + oracle truth.

Produces the world directory layout:
  ecd.txt, efd_contrib.txt, postings.jsonl, docs/nfe/*.xml,
  truth/company.json, truth/postings.jsonl, truth/apuracao.json,
  defects.json, world.json
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import date
from decimal import Decimal
from pathlib import Path

from .company import chart_of_accounts, gen_company
from .defects import inject
from .economy import simulate
from .ledger import closing_balances, j100_rows, j150_rows, monthly_balances
from .render import render_ecd, render_efd_contrib, render_nfe_xml, render_postings_jsonl
from .signatures import world_signature

D = Decimal


def _lc_to_dict(lc) -> dict:
    return {
        "num_lcto": lc.num_lcto, "dt_lcto": lc.dt_lcto,
        "vl_lcto": lc.vl_lcto, "ind_lcto": lc.ind_lcto,
        "lines": [vars(l) for l in lc.lines], "doc_id": lc.doc_id,
    }


def _doc_to_dict(d) -> dict:
    out = vars(d).copy()
    out["items"] = [vars(i) for i in d.items]
    return out


def build_world(seed: int, year: int = 2025, months: int = 12,
                defect_classes: list[str] | None = None) -> dict:
    """Build one world. Deterministic: same seed -> byte-identical artifacts."""
    rng = random.Random(seed)
    profile, customers, suppliers = gen_company(rng, f"malha-{year}-{seed:05d}")
    docs, lctos, stats = simulate(rng, profile, customers, suppliers, year, months)
    accounts = chart_of_accounts()

    monthly = monthly_balances(lctos, accounts, months, year)
    closing = closing_balances(lctos, accounts, year)

    # apuração is computed from revenue postings (books), per CONTRACTS —
    # a doc-vs-books break is itself a detectable defect class.
    rev_ctas = {a.cod_cta for a in accounts if a.cod_nat == "04" and "Receita" in a.cta}
    receita = sum(
        (line.vl for lc in lctos for line in lc.lines
         if line.cod_cta in rev_ctas and line.dc == "C"), D(0))
    receita -= sum(
        (line.vl for lc in lctos for line in lc.lines
         if line.cod_cta in rev_ctas and line.dc == "D"), D(0))
    pis_rate, cof_rate = D("0.0165"), D("0.076")
    # apuração totals derive from the accrual postings themselves so M200/M600
    # equal the books to the centavo (MALHA-APUR-BASE recomputes the same sum).
    pis_dev = sum((l.vl for lc in lctos for l in lc.lines
                   if l.cod_cta.startswith("4.02.06") and l.dc == "D"), D(0))
    cof_dev = sum((l.vl for lc in lctos for l in lc.lines
                   if l.cod_cta.startswith("4.02.07") and l.dc == "D"), D(0))
    pis_bc = sum((d.vl_doc for d in docs if d.creditable), D(0))
    pis_cred = sum((d.pis_cred for d in docs if d.creditable), D(0))
    cof_cred = sum((d.cofins_cred for d in docs if d.creditable), D(0))
    apuracao = {
        "pis_bc_cred": pis_bc, "pis_cred_tot": pis_cred,
        "pis_cred_usado": min(pis_cred, pis_dev), "pis_devido": pis_dev,
        "cof_bc_cred": pis_bc, "cof_cred_tot": cof_cred,
        "cof_cred_usado": min(cof_cred, cof_dev), "cof_devido": cof_dev,
    }

    i355 = [
        {"cod_cta": a.cod_cta, "vl": closing.get(a.cod_cta, D(0)),
         "ind_dc": a.ind_dc_default}
        for a in accounts if a.cod_nat == "04" and a.ind_cta == "A"
    ]

    world = {
        "company": {**vars(profile), "receita_bruta_periodo": str(receita)},
        "periodo": {"dt_ini": date(year, 1, 1),
                    "dt_fin": date(year, months, 28) if months < 12 else date(year, 12, 31)},
        "participants": [vars(p) for p in customers + suppliers],
        "participants_efd": [dict(vars(p)) for p in customers + suppliers],
        "coa": [vars(a) for a in accounts],
        "historicos": [{"cod": f"H{i:03d}", "descr": d}
                       for i, d in enumerate(["Vendas mercadorias", "Compras insumos",
                                              "Folha de pagamento", "Conta de energia"], 1)],
        "balancetes": [
            ((p_ini, p_fin), [
                {"cod_cta": r.cod_cta, "sld_ini": r.sld_ini, "ind_ini": r.ind_ini,
                 "deb": r.deb, "cred": r.cred, "sld_fin": r.sld_fin, "ind_fin": r.ind_fin,
                 "nature": r.nature}
                for r in rows])
            for (p_ini, p_fin), rows in monthly],
        "lctos": [_lc_to_dict(lc) for lc in lctos],
        "i355": i355,
        "j100": j100_rows(accounts, closing),
        "j150": j150_rows(accounts, closing),
        "apuracao": apuracao,
        "a_docs": [_doc_to_dict(d) for d in docs if d.kind == "service"],
        "c_docs": [_doc_to_dict(d) for d in docs if d.kind == "nfe"],
        "c500_docs": [_doc_to_dict(d) for d in docs if d.kind == "energy"],
        "docs": docs,
        "stats": stats,
    }
    # item-level tax per doc (needed by item records)
    for docset in (world["a_docs"], world["c_docs"], world["c500_docs"]):
        for d in docset:
            for it in d["items"]:
                it["pis"] = (it["vl_item"] * pis_rate).quantize(D("0.01")) if d["creditable"] else D(0)
                it["cofins"] = (it["vl_item"] * cof_rate).quantize(D("0.01")) if d["creditable"] else D(0)

    inj_rng = random.Random(seed ^ 0xDEFE)
    world, defects = inject(world, defect_classes, inj_rng)

    truth_fields = {
        "seed": seed, "year": year,
        "cnpj": world["company"]["cnpj"], "nome": world["company"]["nome"],
        "receita_bruta": str(world["stats"]["receita_bruta"]),
        "n_lctos": len(world["lctos"]),
        "n_docs": stats["n_docs"],
        "defects": [d["defect_class"] for d in defects],
    }
    world["world_id"] = f"malha-{year}-{seed:05d}"
    world["seed"] = seed
    world["signature"] = world_signature(truth_fields)
    world["defects"] = defects
    world["truth_fields"] = truth_fields
    return world


def emit(world: dict, out_dir: Path) -> dict[str, Path]:
    """Write the world directory. Returns path map."""
    out = Path(out_dir)
    (out / "truth").mkdir(parents=True, exist_ok=True)
    (out / "docs" / "nfe").mkdir(parents=True, exist_ok=True)

    parts = {p["cod_part"]: p for p in world["participants"]}
    co = world["company"]
    paths = {}
    paths["ecd"] = out / "ecd.txt"
    paths["ecd"].write_text(render_ecd(world))
    paths["efd"] = out / "efd_contrib.txt"
    paths["efd"].write_text(render_efd_contrib(world))
    paths["postings"] = out / "postings.jsonl"
    paths["postings"].write_text(render_postings_jsonl(world["lctos"]))
    for d in world["docs"]:
        if d.kind != "nfe":
            continue
        dd = _doc_to_dict(d)
        (out / "docs" / "nfe" / f"{d.doc_id}.xml").write_text(render_nfe_xml(dd, co, parts))
    (out / "truth" / "company.json").write_text(json.dumps(co, default=str, indent=1))
    (out / "truth" / "postings.jsonl").write_text(render_postings_jsonl(world["lctos"]))
    (out / "truth" / "apuracao.json").write_text(json.dumps(world["apuracao"], default=str, indent=1))
    (out / "defects.json").write_text(json.dumps(world["defects"], default=str, indent=1))
    manifest = {
        "world_id": world["world_id"], "seed": world["seed"],
        "signature": world["signature"], "truth_fields": world["truth_fields"],
        "files": sorted(p.name for p in out.rglob("*") if p.is_file()),
    }
    (out / "world.json").write_text(json.dumps(manifest, indent=1))
    return paths


def world_hash(world_dir: Path) -> str:
    """SHA-256 over sorted file bytes — the determinism check."""
    h = hashlib.sha256()
    for p in sorted(Path(world_dir).rglob("*")):
        if p.is_file():
            h.update(p.relative_to(world_dir).as_posix().encode())
            h.update(b"\0")
            h.update(p.read_bytes())
            h.update(b"\0")
    return h.hexdigest()
