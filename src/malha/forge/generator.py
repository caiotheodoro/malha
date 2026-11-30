"""World generator: seed -> complete filing set + oracle truth.

GEN_VERSION 2.2: fixed, defect-independent scan inventory (`SCAN_INVENTORY`)
planned before injection, and `lexical_profile` (overt | subtle).

Produces the world directory layout:
  ecd.txt, efd_contrib.txt, postings.jsonl, docs/nfe/*.xml,
  truth/company.json, truth/postings.jsonl, truth/apuracao.json,
  defects.json, world.json
"""

from __future__ import annotations

import hashlib
import json
import os
import random
from datetime import date
from decimal import Decimal
from pathlib import Path

from . import lexicon
from .company import chart_of_accounts, gen_company
from .defects import inject
from .economy import simulate
from .ledger import derive
from .render import render_ecd, render_efd_contrib, render_nfe_xml, render_postings_jsonl
from .signatures import world_signature

D = Decimal

# v2.2 — the scan inventory is a constant of the generator, not of the world.
SCAN_INVENTORY = {"receipt": 4, "danfe": 8, "nfse": 4, "canhoto": 4}
N_SCANS = sum(SCAN_INVENTORY.values())


class OcrBackendError(RuntimeError):
    """A noisy world was requested but real OCR is not available."""


class ScanInventoryError(ValueError):
    """The economy cannot support the fixed scan inventory."""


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
                defect_classes: list[str] | None = None,
                lexical_profile: str = "overt") -> dict:
    """Build one world. Deterministic: same (seed, defect_classes,
    lexical_profile) -> byte-identical artifacts.

    v2.2: the scan plan (and, under `lexical_profile="subtle"`, the benign
    surface texture) is decided BEFORE defect injection from RNG streams that
    never see the defect list, so which documents are scanned is a function
    of the seed alone."""
    if lexical_profile not in lexicon.LEXICAL_PROFILES:
        raise ValueError(f"unknown lexical_profile {lexical_profile!r}")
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
                taxable = d["direction"] == "out" or d["creditable"]
                it["pis"] = (it["vl_item"] * D("0.0165")).quantize(D("0.01")) if taxable else D(0)
                it["cofins"] = (it["vl_item"] * D("0.076")).quantize(D("0.01")) if taxable else D(0)

    # ---- v2.2: defect-independent paper layer, fixed before injection ----
    world["lexical_profile"] = lexical_profile
    world["seed"] = seed
    scan_rng = random.Random(f"{seed}:scan-plan")
    world["scan_plans"] = plan_scans(world, scan_rng, strict=(months == 12))
    if lexical_profile == "subtle":
        apply_subtle_texture(world, random.Random(f"{seed}:texture"))

    inj_rng = random.Random(seed ^ 0xDEFE)
    world, defects = inject(world, defect_classes, inj_rng,
                            rederive_fn=lambda w: rederive(w, accounts, year, months))
    # scan-class defects may only re-skin a planned scan (never add one)
    planned_ids = {p["scan_id"] for p in world["scan_plans"]}
    stray = set(world.get("scan_overrides", {})) - planned_ids
    if stray:
        raise ScanInventoryError(f"defect override outside the scan plan: {sorted(stray)}")

    truth_fields = {
        "seed": seed, "year": year,
        "cnpj": world["company"]["cnpj"], "nome": world["company"]["nome"],
        "receita_bruta": str(world["stats"]["receita_bruta"]),
        "n_lctos": len(world["lctos"]),
        "n_docs": stats["n_docs"],
    }
    from . import GEN_VERSION
    world["gen_version"] = GEN_VERSION
    world["world_id"] = f"malha-{year}-{seed:05d}"
    world["signature"] = world_signature(truth_fields)
    world["defects"] = defects
    world["truth_fields"] = truth_fields
    return world


def plan_scans(world: dict, rng: random.Random, strict: bool = True) -> list[dict]:
    """Decide which physical documents exist in this world — v2.2.

    Called BEFORE defect injection with an RNG that never sees the defect
    list, so the plan is a function of the seed's economy alone. Every
    12-month world gets exactly `SCAN_INVENTORY`:

      4 receipts  — 2 hospedagem + 2 other travel docs
      8 DANFEs    — 4 sales (2 of them December) + 4 purchases (2 creditable)
      4 canhotos  — one per scanned sale DANFE
      4 NFS-e     — layouts sp, rj, bh, sp

    The stratification inside each type (hospedagem / December / creditable)
    guarantees every scan-class defect has an eligible target INSIDE the
    plan, so injection replaces a baseline scan instead of appending one
    (the v2.0/v2.1 confound: 19.27 / 20.0 / 22.0 visible scans at 0 / 1 / 2
    scan defects, results/v2/scan_inventory_shape.json). The same strata
    exist in defect-free worlds, so their presence carries no signal.

    `strict=False` (worlds shorter than 12 months) takes what the economy
    offers; such worlds are debugging surfaces, not evidence."""
    docs = world["docs"]

    def pick(pool: list, k: int) -> list:
        pool = sorted(pool, key=lambda d: d.doc_id)
        if len(pool) < k:
            if strict:
                raise ScanInventoryError(
                    f"seed {world.get('seed')}: need {k} documents, economy has {len(pool)}")
            k = len(pool)
        return rng.sample(pool, k)

    def split(pool: list, pred, k_pref: int, k_total: int) -> list:
        """k_pref documents satisfying `pred`, then fill to k_total from the rest."""
        first = pick([d for d in pool if pred(d)], k_pref)
        chosen = {d.doc_id for d in first}
        rest = pick([d for d in pool if d.doc_id not in chosen], k_total - len(first))
        return first + rest

    travel = [d for d in docs if d.kind == "travel"]
    sales = [d for d in docs if d.kind == "nfe" and d.direction == "out"]
    purchases = [d for d in docs if d.kind == "nfe" and d.direction == "in"]
    services = [d for d in docs if d.kind == "service"]

    receipts = split(travel, lambda d: "HOSPEDAGEM" in d.items[0].descr, 2, 4)
    sale_scans = split(sales, lambda d: d.dt_doc.month == 12, 2, 4)
    purchase_scans = split(purchases, lambda d: d.creditable, 2, 4)
    nfse = pick(services, 4)

    plans: list[dict] = []

    def add(scan_id: str, doc_id: str, scan_type: str, layout: str = "sp"):
        plans.append({"scan_id": scan_id, "doc_id": doc_id,
                      "scan_type": scan_type, "layout": layout})

    for d in receipts:
        add(d.doc_id, d.doc_id, "receipt")
    for d in sale_scans + purchase_scans:
        add(d.doc_id, d.doc_id, "danfe")
    for d in sale_scans:
        add(f"{d.doc_id}-CANH", d.doc_id, "canhoto")
    for i, d in enumerate(nfse):
        add(d.doc_id, d.doc_id, "nfse", layout=("sp", "rj", "bh")[i % 3])

    if strict:
        got = scan_inventory(plans)
        if got != SCAN_INVENTORY:
            raise ScanInventoryError(f"scan plan {got} != fixed inventory {SCAN_INVENTORY}")
    return sorted(plans, key=lambda p: p["scan_id"])


def scan_inventory(plans: list[dict]) -> dict[str, int]:
    out = {k: 0 for k in SCAN_INVENTORY}
    for p in plans:
        out[p["scan_type"]] = out.get(p["scan_type"], 0) + 1
    return out


def apply_subtle_texture(world: dict, rng: random.Random) -> None:
    """`lexical_profile="subtle"`: give the baseline paper layer and a fixed
    number of ledger narrations realistic, benign wording — before injection,
    from an RNG that never sees the defect list (forge/lexicon.py explains
    which structural cues this removes).

    Writes `world["scan_textures"]` (scan_id -> render overrides, lower
    precedence than a defect override) and appends benign suffixes to
    `lexicon.N_HIST_DECOYS` expense narrations."""
    by_id = {d.doc_id: d for d in world["docs"]}
    textures: dict[str, dict] = {}
    for plan in world["scan_plans"]:           # already sorted by scan_id
        doc = by_id[plan["doc_id"]]
        sid = plan["scan_id"]
        if plan["scan_type"] == "receipt":
            bank = lexicon.BENIGN_RECEIPTS.get(doc.items[0].descr)
            if bank:
                sc = rng.choice(bank)
                from .defects import lexicon_receipt_items
                textures[sid] = {"lines": list(sc["lines"]),
                                 "items": lexicon_receipt_items(sc["lines"], doc.vl_doc),
                                 "guest": sc["guest"]}
        elif plan["scan_type"] == "danfe" and doc.direction == "in":
            items = [vars(it).copy() for it in doc.items]
            para = lexicon.BENIGN_PRODUCT_PARAPHRASE.get(items[0]["descr"])
            if para:
                items[0]["descr"] = rng.choice(para)
                textures[sid] = {"items": items}
        elif plan["scan_type"] == "canhoto":
            dt = doc.dt_doc
            textures[sid] = {"delivery_stamp": lexicon.stamp_subtle(dt.day, dt.month, dt.year)}
    world["scan_textures"] = textures

    lines = [ln for lc in world["lctos"] for ln in lc["lines"]
             if ln["dc"] == "D" and ln["cod_cta"].startswith("4.02.")
             and ln["cod_cta"] not in ("4.02.06", "4.02.07")]
    for ln, suffix in zip(rng.sample(lines, min(lexicon.N_HIST_DECOYS, len(lines))),
                          rng.sample(lexicon.BENIGN_HIST_SUFFIX, lexicon.N_HIST_DECOYS)):
        ln["hist"] += suffix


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
        "lexical_profile": world.get("lexical_profile", "overt"),
        "scan_inventory": scan_inventory(world.get("scan_plans", [])),
        "scan_noise": scan_noise if scan_meta else None,
        "ocr_backend": ocr_backend if scan_meta else None,
        # what actually wrote docs/ocr (name:version), not what was requested
        "ocr_backend_used": world.get("_ocr_backends_used", []) if scan_meta else None,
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
    textures = world.get("scan_textures", {})
    by_id = {d.doc_id: d for d in world["docs"]}
    co = world["company"]
    meta = []
    used_backends: set[str] = set()
    for plan in sorted(plans, key=lambda p: p["scan_id"]):
        scan_id, doc_id = plan["scan_id"], plan["doc_id"]
        d = by_id.get(doc_id)
        if d is None:
            continue
        dd = _doc_to_dict(d)
        part = parts.get(dd.get("cod_part"), {})
        # benign texture (subtle profile) first; a defect override on the same
        # scan replaces the keys it sets. Keyed by scan_id only: a DANFE defect
        # must never leak into the canhoto of the same NF-e.
        ov = {**textures.get(scan_id, {}), **overrides.get(scan_id, {})} or None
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
        if scan_noise != "clean" and not use_real_ocr \
                and os.environ.get("MALHA_ALLOW_PERFECT_OCR_FALLBACK") != "1":
            # gen 2.2 fails closed: a noisy world whose agent-visible text is
            # perfect-layout OCR is not the world its manifest claims
            # (PRE-REGISTRATION-V3 §6.5; D053).
            raise OcrBackendError(
                f"scan_noise={scan_noise} needs the tesseract binary (PATH or "
                "$MALHA_TESSERACT_CMD) with por traineddata; set "
                "MALHA_ALLOW_PERFECT_OCR_FALLBACK=1 only for debugging worlds")
        backend = BACKENDS["tesseract"]() if use_real_ocr else BACKENDS[ocr_backend]()
        used_backends.add(f"{backend.name}:{backend.version}")
        if backend.name == "perfect_layout":
            ocr_spans = backend.from_layout(spans)
        else:
            ocr_spans = backend.extract(out / rel)  # real OCR reads pixels
        payload = cache_payload(scan_id, plan["scan_type"], rel, png,
                                backend.name, backend.version, ocr_spans)
        write_cache(payload, out / "docs" / "ocr" / f"{scan_id}.json")
        meta.append({"scan_id": scan_id, "rel_path": rel,
                     "doc_type": plan["scan_type"]})
    world["_ocr_backends_used"] = sorted(used_backends)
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
