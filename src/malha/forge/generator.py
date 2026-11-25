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
        "travel_docs": [_doc_to_dict(d) for d in docs if d.kind == "travel"],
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

    scan_rng = random.Random(f"{seed}:scan-plan")
    world["scan_plans"] = plan_scans(world, scan_rng)

    truth_fields = {
        "seed": seed, "year": year,
        "cnpj": world["company"]["cnpj"], "nome": world["company"]["nome"],
        "receita_bruta": str(world["stats"]["receita_bruta"]),
        "n_lctos": len(world["lctos"]),
        "n_docs": stats["n_docs"],
        "defects": [d["defect_class"] for d in defects],
    }
    from . import GEN_VERSION
    world["gen_version"] = GEN_VERSION
    world["world_id"] = f"malha-{year}-{seed:05d}"
    world["seed"] = seed
    world["signature"] = world_signature(truth_fields)
    world["defects"] = defects
    world["truth_fields"] = truth_fields
    return world


def plan_scans(world: dict, rng: random.Random) -> list[dict]:
    """Decide which physical documents exist in this world (v2 scan layer).

    Receipts cover every travel expense (they are the paper layer of travel);
    DANFE/NFS-e/canhoto are sampled. Any doc carrying a defect scan override
    is force-included so the evidence always renders."""
    plans: list[dict] = []
    seen: set[str] = set()
    overrides = world.get("scan_overrides", {})

    def add(scan_id: str, doc_id: str, scan_type: str, layout: str = "sp"):
        if scan_id in seen:
            return
        seen.add(scan_id)
        plans.append({"scan_id": scan_id, "doc_id": doc_id,
                      "scan_type": scan_type, "layout": layout})

    for d in world.get("travel_docs", []):
        add(d["doc_id"], d["doc_id"], "receipt")

    nfes = world["c_docs"]
    sales = [d for d in nfes if d["direction"] == "out"]
    purchases = [d for d in nfes if d["direction"] == "in"]
    rng.shuffle(sales)
    rng.shuffle(purchases)
    for d in sales[:2] + purchases[:2]:
        add(d["doc_id"], d["doc_id"], "danfe")
    for d in sales[:2]:
        add(f"{d['doc_id']}-CANH", d["doc_id"], "canhoto")

    svc = list(world["a_docs"])
    rng.shuffle(svc)
    for i, d in enumerate(svc[:3]):
        add(d["doc_id"], d["doc_id"], "nfse", layout=("sp", "rj", "bh")[i % 3])

    # defect overrides force inclusion — evidence must always render
    by_id = {d.doc_id: d for d in world["docs"]}
    for scan_id in overrides:
        doc_id = scan_id.removesuffix("-CANH")
        dd = by_id.get(doc_id)
        if dd is None:
            continue
        if scan_id.endswith("-CANH"):
            add(scan_id, doc_id, "canhoto")
        elif dd.kind == "travel":
            add(scan_id, doc_id, "receipt")
        elif dd.kind == "service":
            add(scan_id, doc_id, "nfse")
        elif dd.kind == "nfe":
            add(scan_id, doc_id, "danfe")
    return plans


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


def emit(world: dict, out_dir: Path, scan_noise: str = "clean",
         ocr_backend: str = "perfect") -> dict[str, Path]:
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

    scan_meta = render_scan_layer(world, out, parts, scan_noise, ocr_backend)

    (out / "truth" / "company.json").write_text(json.dumps(co, default=str, indent=1))
    (out / "truth" / "postings.jsonl").write_text(render_postings_jsonl(world["lctos"]))
    (out / "truth" / "apuracao.json").write_text(json.dumps(world["apuracao"], default=str, indent=1))
    (out / "defects.json").write_text(json.dumps(world["defects"], default=str, indent=1))
    manifest = {
        "world_id": world["world_id"], "seed": world["seed"],
        "signature": world["signature"], "truth_fields": world["truth_fields"],
        "gen_version": world.get("gen_version", "gen-v1"),
        "scan_noise": scan_noise if scan_meta else None,
        "ocr_backend": ocr_backend if scan_meta else None,
        "n_scans": len(scan_meta),
        "files": sorted(p.name for p in out.rglob("*") if p.is_file()),
    }
    (out / "world.json").write_text(json.dumps(manifest, indent=1))
    return paths


def render_scan_layer(world: dict, out: Path, parts: dict,
                      scan_noise: str, ocr_backend: str) -> list[dict]:
    """Render every planned scan, degrade per the world's noise regime, OCR
    once, and write docs/scans/*.png + docs/ocr/*.json (the cache episodes
    read). Deterministic: per-scan RNG seeded from world seed + scan_id."""
    from ..ocr import BACKENDS, cache_payload, write_cache
    from .scans import degrade, render_scan, scan_png

    plans = world.get("scan_plans", [])
    if not plans:
        return []
    (out / "docs" / "scans").mkdir(parents=True, exist_ok=True)
    (out / "docs" / "ocr").mkdir(parents=True, exist_ok=True)
    overrides = world.get("scan_overrides", {})
    by_id = {d.doc_id: d for d in world["docs"]}
    co = world["company"]
    meta = []
    for plan in sorted(plans, key=lambda p: p["scan_id"]):
        scan_id, doc_id = plan["scan_id"], plan["doc_id"]
        d = by_id.get(doc_id)
        if d is None:
            continue
        dd = _doc_to_dict(d)
        part = parts.get(dd.get("cod_part"), {})
        ov = overrides.get(scan_id) or overrides.get(doc_id)
        canvas, spans = render_scan(plan["scan_type"], dd, co, part, ov,
                                    layout=plan.get("layout", "sp"))
        scan_rng = random.Random(f"{world['seed']}:{scan_id}")
        img, spans = degrade(canvas.img, spans, scan_noise, scan_rng)
        png = scan_png(img)
        rel = f"docs/scans/{scan_id}.png"
        (out / rel).write_bytes(png)

        # dual cache: perfect layout extraction always — it is the oracle's
        # evidence base, written under truth/ (never agent-visible). The
        # agent-visible cache is perfect for clean scans; under scan noise it
        # is real OCR over degraded pixels (tesseract), so noise degrades the
        # TEXT agents read, not just the pixels.
        perfect = BACKENDS["perfect"]()
        perfect_spans = perfect.from_layout(spans)
        (out / "truth" / "ocr_perfect").mkdir(parents=True, exist_ok=True)
        write_cache(cache_payload(scan_id, plan["scan_type"], rel, png,
                                  perfect.name, perfect.version, perfect_spans),
                    out / "truth" / "ocr_perfect" / f"{scan_id}.json")

        use_real_ocr = scan_noise != "clean" and BACKENDS["tesseract"].available()
        backend = BACKENDS["tesseract"]() if use_real_ocr else BACKENDS[ocr_backend]()
        if backend.name == "perfect_layout":
            ocr_spans = backend.from_layout(spans)
        else:
            ocr_spans = backend.extract(out / rel)  # real OCR reads pixels
        payload = cache_payload(scan_id, plan["scan_type"], rel, png,
                                backend.name, backend.version, ocr_spans)
        write_cache(payload, out / "docs" / "ocr" / f"{scan_id}.json")
        meta.append({"scan_id": scan_id, "rel_path": rel,
                     "doc_type": plan["scan_type"]})
    return meta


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
