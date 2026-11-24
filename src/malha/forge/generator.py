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
from .ledger import derive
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

    derived = derive(lctos, docs, accounts, year, months)

    world = {
        "company": {**vars(profile), "receita_bruta_periodo": str(derived["receita"])},
        "periodo": {"dt_ini": date(year, 1, 1),
                    "dt_fin": date(year, months, 28) if months < 12 else date(year, 12, 31)},
        "participants": [vars(p) for p in customers + suppliers],
        "participants_efd": [dict(vars(p)) for p in customers + suppliers],
        "coa": [vars(a) for a in accounts],
        "historicos": [{"cod": f"H{i:03d}", "descr": d}
                       for i, d in enumerate(["Vendas mercadorias", "Compras insumos",
                                              "Folha de pagamento", "Conta de energia"], 1)],
        "balancetes": derived["balancetes"],
        "lctos": [_lc_to_dict(lc) for lc in lctos],
        "i355": derived["i355"],
        "j100": derived["j100"],
        "j150": derived["j150"],
        "apuracao": derived["apuracao"],
        "receita": derived["receita"],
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
                it["pis"] = (it["vl_item"] * D("0.0165")).quantize(D("0.01")) if d["creditable"] else D(0)
                it["cofins"] = (it["vl_item"] * D("0.076")).quantize(D("0.01")) if d["creditable"] else D(0)

    inj_rng = random.Random(seed ^ 0xDEFE)
    world, defects = inject(world, defect_classes, inj_rng,
                            rederive_fn=lambda w: rederive(w, accounts, year, months))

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


def rederive(world: dict, accounts: list, year: int, months: int = 12) -> None:
    """Recompute every derived key from the (post-injection) ledger + docs."""
    from .economy import Lancamento, PostingLine

    lctos = [
        Lancamento(lc["num_lcto"], lc["dt_lcto"], lc["ind_lcto"],
                   [PostingLine(**ln) for ln in lc["lines"]], lc["doc_id"])
        for lc in world["lctos"]
    ]
    d = derive(lctos, world["docs"], accounts, year, months)
    for k in ("balancetes", "i355", "j100", "j150", "apuracao"):
        world[k] = d[k]
    world["company"]["receita_bruta_periodo"] = str(d["receita"])


def emit(world: dict, out_dir: Path) -> dict[str, Path]:
    """Write the world directory. Returns path map."""
    out = Path(out_dir)
    (out / "truth").mkdir(parents=True, exist_ok=True)
    (out / "docs" / "nfe").mkdir(parents=True, exist_ok=True)

    parts = {p["cod_part"]: p for p in world["participants"]}
    co = world["company"]
    paths = {}
    from .defects import apply_file_ops
    paths["ecd"] = out / "ecd.txt"
    paths["ecd"].write_text(apply_file_ops(render_ecd(world), world["defects"], "ecd"))
    paths["efd"] = out / "efd_contrib.txt"
    paths["efd"].write_text(apply_file_ops(render_efd_contrib(world), world["defects"], "efd"))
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
