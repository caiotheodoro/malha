"""Post-generation gates for the gen 2.2 registered pools (pool-generation lane).

Reads results/v22/pool/<slice>/ and writes JSON next to this file. Supplements
(does not replace) `scripts/generate_v22_pool.py inventory|oracle`. No model
call, no arm is run. Subcommands:

  static          in-place hash check, cross-noise book identity, OCR backend,
                  stratification as emitted, scan shape by defect status,
                  CNPJ checks, J100 aggregate diagnostic
  regen           compare an independent regeneration (--regen) byte-for-byte
  counterfactual  rebuild every seed with defect_classes=[] in a temp dir and
                  compare the scan inventory / PNG bytes with the pool
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
POOL = ROOT / "results" / "v22" / "pool"
NOISES = ["clean", "mild_scan", "noisy_scan"]
SLICES = {"confirmatory": range(601, 661), "subtle": range(701, 731)}
SCAN_CLASSES = ["scan_personal_expense", "scan_cutoff_delivery",
                "scan_value_alteration", "scan_ineligible_credit_desc"]


def wdir(pool, sl, noise, seed):
    return Path(pool) / sl / noise / f"seed{seed}"


def world_hash(d: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(Path(d).rglob("*")):
        if p.is_file():
            h.update(p.relative_to(d).as_posix().encode()); h.update(b"\0")
            h.update(p.read_bytes()); h.update(b"\0")
    return h.hexdigest()


def png_size(p: Path):
    b = p.read_bytes()[:24]
    return struct.unpack(">II", b[16:24])


def cnpj_ok(c: str) -> bool:
    if len(c) != 14 or not c.isdigit():
        return False
    def dv(base, w):
        r = sum(int(a) * b for a, b in zip(base, w)) % 11
        return 0 if r < 2 else 11 - r
    d1 = dv(c[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    d2 = dv(c[:13], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return c[12:] == f"{d1}{d2}"


def j100_rollup_breaks(ecd_text: str) -> list[dict]:
    """DIAGNOSTIC, not the frozen oracle: J100 rows whose value differs from
    the signed sum of their direct children (child code = parent + '.xx')."""
    rows = {}
    for line in ecd_text.splitlines():
        if line.startswith("|J100|"):
            f = line.strip("|").split("|")
            rows[f[1]] = (Decimal(f[5].replace(".", "").replace(",", ".")), f[6])
    out = []
    for code, (vl, ind) in rows.items():
        kids = [c for c in rows if c.startswith(code + ".") and c.count(".") == code.count(".") + 1]
        if not kids:
            continue
        s = sum((rows[k][0] if rows[k][1] == ind else -rows[k][0]) for k in kids)
        if s != vl:
            out.append({"cod_agl": code, "declared": str(vl), "children_sum": str(s)})
    return out


def _static_world(job):
    sl, noise, seed = job
    d = wdir(POOL, sl, noise, seed)
    man = json.loads((d / "world.json").read_text())
    defects = json.loads((d / "defects.json").read_text())
    defect_scans = {x["params"].get("scan_id") for x in defects
                    if x["defect_class"].startswith("scan_")}
    scans = []
    for jp in sorted((d / "docs" / "ocr").glob("*.json")):
        o = json.loads(jp.read_text())
        png = d / "docs" / "scans" / f"{jp.stem}.png"
        w, h = png_size(png)
        scans.append({"scan_id": jp.stem, "doc_type": o["doc_type"],
                      "backend": f"{o.get('backend_name')}:{o.get('backend_version')}",
                      "w": w, "h": h, "bytes": png.stat().st_size,
                      "is_defect": jp.stem in defect_scans,
                      "image_sha_ok": hashlib.sha256(png.read_bytes()).hexdigest()
                      == o.get("image_sha256")})
    book = {}
    for rel in ["ecd.txt", "efd_contrib.txt", "postings.jsonl", "defects.json",
                "truth/company.json", "truth/postings.jsonl", "truth/apuracao.json"]:
        book[rel] = hashlib.sha256((d / rel).read_bytes()).hexdigest()
    h = hashlib.sha256()
    for p in sorted((d / "docs/nfe").glob("*")):
        h.update(p.name.encode()); h.update(p.read_bytes())
    book["docs/nfe"] = h.hexdigest()
    # truth/ocr_perfect carries page geometry (bboxes, reading order, image
    # hash) that legitimately follows the noise transform; the noise-invariant
    # content is the token multiset of full_text.
    h = hashlib.sha256()
    for p in sorted((d / "truth/ocr_perfect").glob("*.json")):
        h.update(p.name.encode())
        h.update("\x00".join(sorted(json.loads(p.read_text())["full_text"].split())).encode())
    book["truth/ocr_perfect[full_text token multiset]"] = h.hexdigest()
    ecd = (d / "ecd.txt").read_text()
    return {"slice": sl, "noise": noise, "seed": seed, "hash": world_hash(d),
            "gen_version": man.get("gen_version"), "lexical_profile": man.get("lexical_profile"),
            "ocr_backend_used": man.get("ocr_backend_used"), "cnpj": man["truth_fields"]["cnpj"],
            "defect_classes": [x["defect_class"] for x in defects],
            "scans": scans, "book": book, "j100_rollup": j100_rollup_breaks(ecd),
            "j100_defect_rows": [x["params"]["cod_agl"] for x in defects
                                 if x["defect_class"] == "j100_vs_i155_break"]}


def cmd_static(args):
    jobs = [(sl, n, s) for sl, seeds in SLICES.items() for n in NOISES for s in seeds]
    with ProcessPoolExecutor(args.workers) as ex:
        rows = list(ex.map(_static_world, jobs, chunksize=4))
    res = {"problems": []}
    P = res["problems"]
    for sl in SLICES:
        man = json.loads((POOL / sl / "POOL_MANIFEST.json").read_text())
        design = json.loads(next((ROOT / "results/v22/design").glob(f"{sl}_*.json")).read_text())
        R = [r for r in rows if r["slice"] == sl]
        out = res[sl] = {"design_sha256": man["design_sha256"],
                         "design_sha256_matches_design_file": man["design_sha256"] == design["design_sha256"],
                         "manifest_tesseract_versions": man.get("tesseract_versions"),
                         "n_worlds_by_noise": dict(Counter(r["noise"] for r in R))}
        # 1 in-place hash
        bad = [f"{r['noise']}/seed{r['seed']}" for r in R
               if man["world_hashes"].get(f"{r['noise']}/seed{r['seed']}") != r["hash"]]
        out["inplace_hash"] = {"n_checked": len(R), "n_manifest": len(man["world_hashes"]),
                               "mismatches": bad}
        if bad or len(R) != len(man["world_hashes"]):
            P.append(f"{sl}: in-place hash mismatch {bad[:5]}")
        # 2 metadata
        out["gen_versions"] = dict(Counter(r["gen_version"] for r in R))
        out["lexical_profiles"] = dict(Counter(r["lexical_profile"] for r in R))
        if set(out["gen_versions"]) != {"2.2"}:
            P.append(f"{sl}: gen_version {out['gen_versions']}")
        # 3 cross-noise identity of every non-scan artifact
        by_seed = defaultdict(dict)
        for r in R:
            by_seed[r["seed"]][r["noise"]] = r
        diff = Counter()
        for s, d in by_seed.items():
            for rel in d["clean"]["book"]:
                if len({d[n]["book"][rel] for n in NOISES}) != 1:
                    diff[rel] += 1
        out["cross_noise_book_identity"] = {"seeds": len(by_seed),
                                            "artifacts_compared": sorted(by_seed[min(by_seed)]["clean"]["book"]),
                                            "seeds_differing_by_artifact": dict(diff)}
        if diff:
            P.append(f"{sl}: book artifacts differ across noise {dict(diff)}")
        # 4 OCR backend
        ob = {}
        for n in NOISES:
            ob[n] = {"scan_row_backends": dict(Counter(s["backend"] for r in R if r["noise"] == n for s in r["scans"])),
                     "world_json_ocr_backend_used": dict(Counter(json.dumps(r["ocr_backend_used"]) for r in R if r["noise"] == n)),
                     "image_sha256_mismatches": sum(1 for r in R if r["noise"] == n for s in r["scans"] if not s["image_sha_ok"])}
            if n != "clean" and any(not k.startswith("tesseract:5.") for k in ob[n]["scan_row_backends"]):
                P.append(f"{sl}/{n}: non-Tesseract-5 OCR rows {ob[n]['scan_row_backends']}")
            if ob[n]["image_sha256_mismatches"]:
                P.append(f"{sl}/{n}: OCR row image_sha256 mismatch")
        out["ocr_backend"] = ob
        # 5 stratification as emitted (clean; identical across noise by 3)
        C = [r for r in R if r["noise"] == "clean"]
        per = Counter(c for r in C for c in r["defect_classes"])
        out["emitted_worlds_per_class"] = dict(sorted(per.items()))
        out["emitted_worlds_per_scan_class"] = {c: per.get(c, 0) for c in SCAN_CLASSES}
        out["emitted_defects_total"] = sum(per.values())
        out["emitted_matches_design"] = all(
            sorted(r["defect_classes"]) == sorted(w["defect_classes"])
            for r in C for w in design["worlds"] if w["seed"] == r["seed"])
        if not out["emitted_matches_design"]:
            P.append(f"{sl}: emitted defects differ from design")
        if sl == "confirmatory" and min(out["emitted_worlds_per_scan_class"].values()) < 15:
            P.append("confirmatory: a scan class has <15 worlds")
        # 6 scan count / type mix / pixel shape vs defect status
        shape = {}
        for n in NOISES:
            N = [r for r in R if r["noise"] == n]
            def mix(r):
                return json.dumps(dict(sorted(Counter(s["doc_type"] for s in r["scans"]).items())))
            g = defaultdict(list)
            for r in N:
                g[sum(c.startswith("scan_") for c in r["defect_classes"])].append(r)
            by_k = {str(k): {"n_worlds": len(v),
                             "scan_count_distribution": dict(Counter(str(len(r["scans"])) for r in v)),
                             "type_mix_distribution": dict(Counter(mix(r) for r in v))}
                    for k, v in sorted(g.items())}
            by_cls = {}
            for c in SCAN_CLASSES:
                for flag in (True, False):
                    v = [r for r in N if (c in r["defect_classes"]) == flag]
                    by_cls[f"{c}={'present' if flag else 'absent'}"] = {
                        "n_worlds": len(v),
                        "scan_count_distribution": dict(Counter(str(len(r["scans"])) for r in v)),
                        "type_mix_distribution": dict(Counter(mix(r) for r in v))}
            dims = defaultdict(Counter)
            for r in N:
                for s in r["scans"]:
                    dims[f"{s['doc_type']}|{'defect' if s['is_defect'] else 'baseline'}"][f"{s['w']}x{s['h']}"] += 1
            shape[n] = {"by_scan_defect_count": by_k, "by_scan_class_presence": by_cls,
                        "png_dimensions_by_type_and_defect_status": {k: dict(v) for k, v in sorted(dims.items())}}
            if any(len(x["scan_count_distribution"]) != 1 or len(x["type_mix_distribution"]) != 1
                   for x in list(by_k.values()) + list(by_cls.values()) if x["n_worlds"]):
                P.append(f"{sl}/{n}: scan count or type mix varies")
            allmix = {m for x in by_k.values() for m in x["type_mix_distribution"]}
            if len(allmix) != 1:
                P.append(f"{sl}/{n}: type mix differs across scan-defect counts")
        out["scan_shape"] = shape
        # 7 CNPJ
        cn = [r["cnpj"] for r in C]
        out["cnpj"] = {"n": len(cn), "unique": len(set(cn)),
                       "check_digit_valid": sum(cnpj_ok(c) for c in cn)}
        if out["cnpj"]["check_digit_valid"] != len(cn):
            P.append(f"{sl}: CNPJ check digit")
        # 8 J100 aggregate diagnostic (NOT a gate; explains oracle misses)
        jd = []
        fp = 0
        for r in C:
            hit = {x["cod_agl"] for x in r["j100_rollup"]}
            inj = set(r["j100_defect_rows"])
            if inj:
                jd.append({"seed": r["seed"], "injected_row": sorted(inj),
                           "rollup_breaks": r["j100_rollup"]})
            elif hit:
                fp += 1
        out["j100_diagnostic"] = {
            "note": "parent = signed sum of direct children, recomputed from ecd.txt; "
                    "diagnostic only, not part of the frozen oracle",
            "worlds_with_injected_j100_break": jd,
            "worlds_without_j100_defect_showing_rollup_break": fp,
            "n_worlds_checked": len(C)}
    res["pass"] = not P
    (HERE / "pool_gates_static.json").write_text(json.dumps(res, indent=1) + "\n")
    print("static pass=", res["pass"]); [print("  PROBLEM", p) for p in P]


def cmd_regen(args):
    res = {"regen_root": str(args.regen), "note": args.note, "problems": []}
    for sl, seeds in SLICES.items():
        man = json.loads((POOL / sl / "POOL_MANIFEST.json").read_text())
        man2 = json.loads((Path(args.regen) / sl / "POOL_MANIFEST.json").read_text())
        n = 0; bad = []; nfiles = 0; filediff = []
        for noise in NOISES:
            for s in seeds:
                a, b = wdir(POOL, sl, noise, s), wdir(args.regen, sl, noise, s)
                key = f"{noise}/seed{s}"
                n += 1
                if not b.is_dir() or man["world_hashes"][key] != man2["world_hashes"].get(key) \
                        or world_hash(b) != man["world_hashes"][key]:
                    bad.append(key)
                fa = sorted(p.relative_to(a).as_posix() for p in a.rglob("*") if p.is_file())
                fb = sorted(p.relative_to(b).as_posix() for p in b.rglob("*") if p.is_file()) if b.is_dir() else []
                if fa != fb:
                    filediff.append(key + ":filelist")
                for rel in fa:
                    nfiles += 1
                    if rel not in fb or (a / rel).read_bytes() != (b / rel).read_bytes():
                        filediff.append(f"{key}:{rel}")
        res[sl] = {"worlds_compared": n, "world_hash_mismatches": bad,
                   "files_compared": nfiles, "file_byte_mismatches": filediff[:50],
                   "n_file_byte_mismatches": len(filediff),
                   "manifests_identical": man == man2}
        if bad or filediff:
            res["problems"].append(f"{sl}: {len(bad)} world / {len(filediff)} file mismatches")
    res["pass"] = not res["problems"]
    (HERE / "determinism_regen.json").write_text(json.dumps(res, indent=1) + "\n")
    print("regen pass=", res["pass"], res["problems"])


def _cf_world(job):
    sl, seed, profile, noise, tmp = job
    from malha.forge.generator import build_world, emit
    out = Path(tmp) / sl / noise / f"seed{seed}"
    if not (out / "world.json").exists():
        emit(build_world(seed, defect_classes=[], lexical_profile=profile), out, scan_noise=noise)
    pool = wdir(POOL, sl, noise, seed)
    defects = json.loads((pool / "defects.json").read_text())
    dscan = {x["params"].get("scan_id") for x in defects if x["defect_class"].startswith("scan_")}
    a = {p.stem: p for p in (pool / "docs" / "scans").glob("*.png")}
    b = {p.stem: p for p in (out / "docs" / "scans").glob("*.png")}
    ta = {p.stem: json.loads(p.read_text())["doc_type"] for p in (pool / "docs" / "ocr").glob("*.json")}
    tb = {p.stem: json.loads(p.read_text())["doc_type"] for p in (out / "docs" / "ocr").glob("*.json")}
    common = set(a) & set(b)
    base_same = sum(1 for k in common - dscan if a[k].read_bytes() == b[k].read_bytes())
    base_n = len(common - dscan)
    d_dim_same = sum(1 for k in common & dscan if png_size(a[k]) == png_size(b[k]))
    d_bytes_same = sum(1 for k in common & dscan if a[k].read_bytes() == b[k].read_bytes())
    return {"slice": sl, "noise": noise, "seed": seed, "n_pool": len(a), "n_cf": len(b),
            "id_set_equal": set(a) == set(b), "type_map_equal": ta == tb,
            "cf_defects": len(json.loads((out / "defects.json").read_text())),
            "n_scan_defects": len(dscan), "defect_scans_in_cf_plan": len(dscan & set(b)),
            "baseline_scans": base_n, "baseline_png_byte_identical": base_same,
            "defect_scan_same_dimensions": d_dim_same,
            "defect_scan_png_byte_identical": d_bytes_same}


def cmd_counterfactual(args):
    jobs = [(sl, s, "overt" if sl == "confirmatory" else "subtle", n, args.tmp)
            for sl, seeds in SLICES.items() for n in args.noise for s in seeds]
    with ProcessPoolExecutor(args.workers) as ex:
        rows = list(ex.map(_cf_world, jobs))
    res = {"note": "each seed rebuilt with defect_classes=[] (no defect) outside the pool; "
                   "scan inventory compared with the registered world of the same seed",
           "problems": []}
    for sl in SLICES:
        for n in args.noise:
            R = [r for r in rows if r["slice"] == sl and r["noise"] == n]
            agg = {"n_worlds": len(R),
                   "counterfactual_worlds_with_zero_defects": sum(r["cf_defects"] == 0 for r in R),
                   "scan_count_pool_distribution": dict(Counter(str(r["n_pool"]) for r in R)),
                   "scan_count_counterfactual_distribution": dict(Counter(str(r["n_cf"]) for r in R)),
                   "worlds_scan_id_set_equal": sum(r["id_set_equal"] for r in R),
                   "worlds_scan_type_map_equal": sum(r["type_map_equal"] for r in R),
                   "scan_defects": sum(r["n_scan_defects"] for r in R),
                   "scan_defects_on_a_scan_of_the_defect_free_plan": sum(r["defect_scans_in_cf_plan"] for r in R),
                   "baseline_scans": sum(r["baseline_scans"] for r in R),
                   "baseline_scans_png_byte_identical": sum(r["baseline_png_byte_identical"] for r in R),
                   "defect_scans_same_pixel_dimensions": sum(r["defect_scan_same_dimensions"] for r in R),
                   "defect_scans_png_byte_identical": sum(r["defect_scan_png_byte_identical"] for r in R)}
            res.setdefault(sl, {})[n] = agg
            if agg["worlds_scan_id_set_equal"] != len(R) or agg["worlds_scan_type_map_equal"] != len(R) \
                    or agg["scan_defects"] != agg["scan_defects_on_a_scan_of_the_defect_free_plan"]:
                res["problems"].append(f"{sl}/{n}: scan plan depends on defects")
    res["pass"] = not res["problems"]
    (HERE / "scan_inventory_counterfactual.json").write_text(json.dumps(res, indent=1) + "\n")
    print("counterfactual pass=", res["pass"], res["problems"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("static"); s.add_argument("--workers", type=int, default=6); s.set_defaults(fn=cmd_static)
    r = sub.add_parser("regen"); r.add_argument("--regen", required=True); r.add_argument("--note", default=""); r.set_defaults(fn=cmd_regen)
    c = sub.add_parser("counterfactual"); c.add_argument("--tmp", required=True)
    c.add_argument("--noise", nargs="+", default=["clean"]); c.add_argument("--workers", type=int, default=6)
    c.set_defaults(fn=cmd_counterfactual)
    a = ap.parse_args(); a.fn(a)
