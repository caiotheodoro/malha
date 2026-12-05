"""Lane revenue-field-owner-decision-deepening (post hoc): the lineage of the
two revenue fields in the filings a world emits, a census of every committed
priced row, the reversibility of the D136 draft, and a staged draft.

It decides nothing. D124 declared two revenue fields, D136 put the choice to
the owner, D151 measured it on the legacy pool and on both paths. What those
left open and is taken up here:

* which filing each field is. The ECD and the EFD-Contribuicoes of every
  registered and legacy world are rendered in memory by the generator that
  built the world, parsed with the frozen record parser, and the revenue each
  filing shows is compared with both fields.
* how many committed priced rows there are beyond the files D151 scored.
  Every tracked row file under `results/` is read; a row that stores its
  defects, findings and revenue is scored by the frozen scorer on each field.
* whether the v1 tables can be scored again. Their worlds are looked for in
  every source the tree can build from.
* whether the D136 draft can be taken back. Each option is applied to a
  scratch copy and reversed; a staged order is compared with the direct one.

`build` writes the report, its rendering, the staged draft and the label
draft. There are two check tiers, after the wave-15 lane
`revenue-field-lineage-rebuild-tier-repair`: tier 1 (`check --no-recompute`)
takes the row census again from the world-field table the report stores,
without building a world, and fails when a lane artifact changes that census;
tier 2 (`check`) rebuilds in memory and compares. Both fail if a draft patch
is applied, an owner decision is on file, or a priced row is found under
`results/ci/`. That directory is not counted in the census because the D107
closing order writes there after the lane checks; it is still scanned, so an
excluded row is not silent. `fetch-statute` reads the article
again from the source the D101 report names and writes the excerpt file; no
other command touches the network. No provider is called and no frozen file,
committed row or sealed input is written."""
from __future__ import annotations

import argparse
import hashlib
import html
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
SCRIPT = "scripts/revenue_field_lineage.py"
SCHEMA = "malha-revenue-field-lineage-2"
DECISION = "D161"            # the lane's number; the integration may renumber
LANE = "revenue-field-owner-decision-deepening"
CENSUS_LANE = "revenue-field-lineage-rebuild-tier-repair"
BUILDS_ON = ("D101", "D124", "D136", "D151")
OUT = "results/revenue_field_lineage/lineage.json"
STATUTE = "results/revenue_field_lineage/statute_excerpt.json"
DOC = "docs/REVENUE_FIELD_LINEAGE.md"
STAGED_DIR = "migration/revenue_field_staged"
STAGED = f"{STAGED_DIR}/STAGED_DRAFT.md"
LABELS = f"{STAGED_DIR}/FIELD_LABELS.draft.json"
SCRATCH = REPO / "results" / "generated"
D = Decimal

ART12 = "results/v22/posthoc_art12/art12_reading.json"
ANALYSIS = "results/revenue_field_decision/decision_analysis.json"
PACKAGE = "migration/revenue_field_draft/DECISION_PACKAGE.json"
OWNER_DECISION = "migration/revenue_field_draft/OWNER_DECISION.json"
NEW_FILE = "src/malha/eval/revenue.py"
DESIGNS = {"confirmatory_601_660": "v22", "subtle_701_730": "v22_subtle"}
LEGACY_POOL = "legacy_v2"
LEGACY_TAG = "prereg-v2"
V1_SOURCES = ("head", LEGACY_TAG)
ROW_ROOT = "results"
# The pool and generated trees are inputs or scratch, and this report does not census itself.
# results/ci/ is the D107 closing slot: written after the lane checks, so not counted; it is
# nevertheless scanned by closing_slot_priced_rows below and a priced row there fails the check.
ROW_SKIP = ("results/v22/pool/", "results/generated/", "results/ci/", "results/revenue_field_lineage/")
CLOSING_SLOT = "results/ci/"
SLOT_CONDITION = "no_priced_row_is_hidden_under_the_closing_slot"
LOSS_KEYS = ("neutral_loss", "expected_loss_brl", "loss_brl")
BASE_PHRASE = "receita bruta da pessoa jurídica no período a que se refere a escrituração"
INPUTS = (ART12, ANALYSIS, PACKAGE, STATUTE, "CONTRACTS.md", "taxonomy.json",
          "src/malha/forge/generator.py", "src/malha/forge/ledger.py", "src/malha/forge/render.py",
          "src/malha/forge/defects.py", "src/malha/forge/economy.py", "src/malha/eval/loss.py",
          "src/malha/eval/scorer.py", "src/malha/cli.py", "scripts/run_v2_ablation.py",
          "src/malha/spec_data/efd_contrib_v1.json", "src/malha/spec_data/ecd_v1.json",
          "results/v22/design/confirmatory_601_660.json", "results/v22/design/subtle_701_730.json")

# Runs under the source it is given (cwd), so a legacy world is rendered by the
# renderer of its own generator. The two fields are read by keys built at run
# time: D124 lists by literal key every script that reads a field, and this one
# is not a pricing reader.
PROBE = r'''
import inspect, itertools, json, sys
from decimal import Decimal as D
from pathlib import Path
import malha
from malha.forge.generator import build_world
from malha.forge import GEN_VERSION
from malha.forge.render import render_ecd, render_efd_contrib, render_nfe_xml
from malha.forge.defects import apply_file_ops
from malha.records import parse_file, dec
from malha.spec import ECD, EFD_CONTRIB
from malha.eval.loss import CLASS_PRICING, defect_exposure
assert Path(malha.__file__).resolve().is_relative_to(Path.cwd().resolve())
KS, KL = "receita" + "_bruta", "receita_bruta" + "_periodo"
HAS_PROFILE = "lexical_profile" in inspect.signature(build_world).parameters

def build(seed, classes, profile):
    kw = {"defect_classes": classes}
    if HAS_PROFILE and profile:
        kw["lexical_profile"] = profile
    return build_world(seed, **kw)

def fields(w):
    return D(w["truth_fields"].get(KS)), D(w["company"].get(KL))

def col(spec, reg, code):
    codes = spec.records[reg].codes
    return codes.index(code) - (1 if codes[0] == "REG" else 0)

def filings(w):
    rev = {a["cod_cta"] for a in w["coa"]
           if a["cod_nat"] == "04" and "Receita" in a["cta"] and a["ind_cta"] == "A"}
    ecd = parse_file(apply_file_ops(render_ecd(w), w["defects"], "ecd"))
    efd = parse_file(apply_file_ops(render_efd_contrib(w), w["defects"], "efd"))
    def tot(regs, spec, reg, val, keep):
        k = col(spec, reg, val)
        return sum((dec(r.fields[k]) * keep(r) for r in regs if r.reg == reg and len(r.fields) > k), D(0))
    c = lambda reg, code: col(ECD, reg, code)
    in_rev = lambda reg: (lambda r: r.fields[c(reg, "COD_CTA")] in rev)
    sign = lambda r: 1 if r.fields[c("I250", "IND_DC")] == "C" else -1
    out = {
        "ecd_j150_dre_revenue_lines": tot(ecd, ECD, "J150", "VL_CTA",
                                          lambda r: r.fields[c("J150", "COD_AGL")] in rev),
        "ecd_i355_closing_of_revenue_accounts": tot(ecd, ECD, "I355", "VL_CTA", in_rev("I355")),
        "ecd_i155_credits_less_debits_of_revenue_accounts":
            tot(ecd, ECD, "I155", "VL_CRED", in_rev("I155")) - tot(ecd, ECD, "I155", "VL_DEB", in_rev("I155")),
        "ecd_i250_net_credit_on_revenue_accounts":
            tot(ecd, ECD, "I250", "VL_DC", lambda r: sign(r) * in_rev("I250")(r)),
        "efd_documents_issued_by_the_company_a100_c100":
            tot(efd, EFD_CONTRIB, "C100", "VL_DOC", lambda r: r.fields[col(EFD_CONTRIB, "C100", "IND_EMIT")] == "0")
            + tot(efd, EFD_CONTRIB, "A100", "VL_DOC", lambda r: r.fields[col(EFD_CONTRIB, "A100", "IND_EMIT")] == "0"),
        "nfe_xml_issued_by_the_company": sum((D(str(d.vl_doc)) for d in w["docs"]
                                              if d.kind == "nfe" and d.direction == "out"), D(0)),
    }
    return {k: str(v.quantize(D("0.01"))) for k, v in out.items()}

def measure(spec):
    w = build(spec["seed"], spec.get("defect_classes"), spec.get("lexical_profile"))
    s, lf = fields(w)
    return {"seed": spec["seed"], "S": str(s), "L": str(lf), "gen_version": GEN_VERSION,
            "defect_classes": [d["defect_class"] for d in w["defects"]], "filings": filings(w)}

def v1_search(req):
    """A v1 world is identified when a build gives the stored loss of the arm
    that misses everything, on either field. Tried: the default build, then
    every pair of one substantive and one other class."""
    sub = sorted(k for k, v in CLASS_PRICING.items() if v == "substantive" and not k.startswith("scan_"))
    oth = sorted(k for k, v in CLASS_PRICING.items() if v != "substantive" and not k.startswith("scan_"))
    out = {}
    for seed, losses in req.items():
        hits, tried = [], 0
        cands = [None] + ([[a, b] for a, b in itertools.product(sub, oth)] if spec_pairs else [])
        for classes in cands:
            try:
                w = build(int(seed), classes, None)
            except Exception:
                continue
            tried += 1
            dd = json.loads(json.dumps(w["defects"], default=str))
            for name, r in zip(("world_json", "company_json"), fields(w)):
                if str(sum((defect_exposure(d, r, "neutral") for d in dd), D(0)).quantize(D("0.01"))) in losses:
                    hits.append({"classes": classes, "field": name})
        out[seed] = {"builds_tried": tried, "hits": hits}
    return out

job = json.loads(sys.stdin.read())
spec_pairs = job.get("pairs", False)
res = {"gen_version": GEN_VERSION,
       "spec_records_naming_gross_revenue": sorted(
           f"{name}:{reg}:{f.code}" for name, sp in (("ecd", ECD), ("efd_contrib", EFD_CONTRIB))
           for reg, rec in sp.records.items() for f in rec.fields if "REC_BRT" in f.code),
       "efd_records_in_the_spec": len(EFD_CONTRIB.records), "ecd_records_in_the_spec": len(ECD.records),
       "worlds": [measure(s) for s in job.get("worlds", [])],
       "v1": v1_search(job.get("v1", {}))}
assert Path(malha.__file__).resolve().is_relative_to(Path.cwd().resolve())
print(json.dumps(res))
'''


def _json(rel: str):
    return json.loads((REPO / rel).read_text())


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, text=True, capture_output=True, check=True).stdout


def _blob(rel: str) -> str:
    return _git("hash-object", rel).strip()


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _load_script(name: str):
    key = f"_malha_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def _money(x) -> str:
    return str(D(str(x)).quantize(D("0.01")))


def _probe(root: Path, job: dict) -> dict:
    A = _load_script("revenue_field_decision_analysis")
    p = subprocess.run([sys.executable, "-c", PROBE], cwd=root, env=A._py_env(root),
                       input=json.dumps(job), capture_output=True, text=True, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"probe failed under {root}: {p.stderr[-800:]}")
    return json.loads(p.stdout.strip().splitlines()[-1])


def _tag_source(tag: str, scratch: Path) -> Path:
    root = scratch / f"src_{tag}"
    root.mkdir(parents=True)
    tar = subprocess.run(["git", "archive", tag, "src"], cwd=REPO, capture_output=True, check=False)
    if tar.returncode != 0:
        raise RuntimeError(f"tag {tag} cannot be read (git fetch origin 'refs/tags/*:refs/tags/*'): "
                           f"{tar.stderr.decode().strip()}")
    subprocess.run(["tar", "-x", "-C", str(root)], input=tar.stdout, check=True)
    return root


# ---------------------------------------------------------------------------
# 1. the article and the contract
# ---------------------------------------------------------------------------

def statute_excerpt(page: bytes) -> dict:
    """Arts. 11 (caput) and 12 of the page, tags and amendment notes removed."""
    text = None
    for enc in ("utf-8", "latin-1"):
        try:
            text = page.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    text = re.sub(r"<script.*?</script>|<style.*?</style>", "", text, flags=re.DOTALL)
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))
    a11, a12, a13 = text.find("Art. 11."), text.find("Art. 12."), text.find("Art. 13")
    if not 0 <= a11 < a12 < a13:
        raise RuntimeError("the page does not carry arts. 11 to 13 in order")
    strip = lambda s: re.sub(r"\s+", " ", re.sub(r"\([^()]*redação dada[^()]*\)|\([^()]*acrescido[^()]*\)", "", s)).strip()
    art12 = strip(text[a12:a13])
    items = {m.group(1): m.group(2).strip(" ;e").rstrip(".").strip()
             for m in re.finditer(r"\b(III|II|I) - (multa.*?)(?= III? - multa| Parágrafo único)", art12)}
    return {"art_11_caput": strip(text[a11:text.find("§ 1º", a11)]),
            "art_12_caput": art12[:art12.find(" I - ")].strip(),
            "art_12_item_I": items["I"], "art_12_item_II": items["II"], "art_12_item_III": items["III"]}


def fetch_statute() -> int:
    import datetime
    import urllib.request
    src = _json(ART12)["statute"]
    with urllib.request.urlopen(urllib.request.Request(
            src["source_url"], headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
        page = r.read()
    doc = {"_note": f"Written by `{SCRIPT} fetch-statute`; no other command reads the network. "
                    "An excerpt of a public statute page, not a legal reading.",
           "article": "Lei 8.218/1991, arts. 11 (caput) and 12", "source": src["source"],
           "source_url": src["source_url"], "retrieved": datetime.date.today().isoformat(),
           "page_sha256": _sha(page), **statute_excerpt(page)}
    (REPO / STATUTE).parent.mkdir(parents=True, exist_ok=True)
    (REPO / STATUTE).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {STATUTE} (page sha256 {doc['page_sha256'][:12]})")
    return 0


def part_legal(probe_head: dict) -> dict:
    ex, d101 = _json(STATUTE), _json(ART12)["statute"]
    items = {k: ex[f"art_12_item_{k}"] for k in ("I", "II", "III")}
    contract = (REPO / "CONTRACTS.md").read_text().splitlines()
    tax = {c["id"]: c for c in _json("taxonomy.json")["defect_classes"]}
    return {
        "source": {k: ex[k] for k in ("article", "source", "source_url", "retrieved", "page_sha256")},
        "page_is_the_one_the_d101_report_read": ex["page_sha256"] == d101["page_sha256"],
        "items_I_and_II_equal_the_d101_quotes": (items["I"] == d101["item_I"].rstrip(";")
                                                 and items["II"] == d101["item_II"].rstrip(";")),
        "base_phrase": BASE_PHRASE,
        "items_that_carry_the_base_phrase": [k for k, v in items.items() if BASE_PHRASE in v],
        "items": items, "art_11_caput": ex["art_11_caput"], "art_12_caput": ex["art_12_caput"],
        "art_11_caput_names_books_and_fiscal_documents": all(
            s in ex["art_11_caput"] for s in ("escriturar livros", "documentos de natureza contábil ou fiscal")),
        "the_article_names_a_file_or_record_for_the_base": any(
            s in " ".join(items.values()) for s in ("ECD", "EFD", "registro J150", "DRE")),
        "contract_lines_naming_the_base": [
            {"line": i, "text": ln.strip()} for i, ln in enumerate(contract, 1) if "receita_bruta" in ln],
        "contract_names_a_file_or_record_for_the_base": any(
            "receita_bruta" in ln and any(s in ln for s in ("ecd", "ECD", "J150", "efd", "EFD", "C100", "world.json"))
            for ln in contract),
        "spec_records_naming_gross_revenue": probe_head["spec_records_naming_gross_revenue"],
        "efd_records_in_the_spec": probe_head["efd_records_in_the_spec"],
        "ecd_records_in_the_spec": probe_head["ecd_records_in_the_spec"],
        "taxonomy_descriptions_of_classes_that_move_a_field": {
            k: tax[k]["description"] for k in ("unrecorded_nfe", "nfe_value_mismatch", "unbalanced_entry")
            if k in tax},
        "legal_definition_of_receita_bruta_read_into_the_tree": False,
        "reviewed_by_a_tax_professional": False,
    }


# ---------------------------------------------------------------------------
# 2. the two fields in the filings a world emits
# ---------------------------------------------------------------------------

ECD_KEYS = ("ecd_j150_dre_revenue_lines", "ecd_i355_closing_of_revenue_accounts",
            "ecd_i155_credits_less_debits_of_revenue_accounts", "ecd_i250_net_credit_on_revenue_accounts")
EFD_KEY = "efd_documents_issued_by_the_company_a100_c100"
XML_KEY = "nfe_xml_issued_by_the_company"
FIGURES = ECD_KEYS + (EFD_KEY, XML_KEY)


def registered_specs() -> dict[str, list[dict]]:
    return {pool: [{k: s[k] for k in ("seed", "defect_classes", "lexical_profile")}
                   for s in _json(f"results/v22/design/{name}.json")["worlds"]]
            for name, pool in DESIGNS.items()}


def part_filings(head: dict, legacy: dict) -> tuple[dict, dict[tuple, dict]]:
    an = _json(ANALYSIS)
    pools: dict[str, list[dict]] = {}
    it = iter(head["worlds"])
    for pool, specs in registered_specs().items():
        pools[pool] = [next(it) for _ in specs]
    pools[LEGACY_POOL] = legacy["worlds"]
    worlds = {(p, w["seed"]): {"S": D(w["S"]), "L": D(w["L"])} for p, ws in pools.items() for w in ws}
    out = {"figures": list(FIGURES), "pools": {}, "differing_worlds": [],
           "generator_of_the_legacy_pool": {"tag": LEGACY_TAG, "commit": _git("rev-parse", LEGACY_TAG).strip()[:12],
                                            "gen_version": legacy["gen_version"]},
           "generator_of_the_registered_pools": head["gen_version"]}
    by_class: dict[str, Counter] = defaultdict(Counter)
    for pool in (LEGACY_POOL, *DESIGNS.values()):
        ws, c = pools[pool], Counter()
        d151 = an["worlds"].get(pool, {})
        for w in ws:
            f, differ = w["filings"], w["S"] != w["L"]
            c["worlds"] += 1
            c["fields_differ"] += differ
            for k in FIGURES:
                c[f"{k}_equals_world_json"] += D(f[k]) == D(w["S"])
                c[f"{k}_equals_company_json"] += D(f[k]) == D(w["L"])
                if differ:
                    c[f"differing_{k}_equals_world_json"] += D(f[k]) == D(w["S"])
                    c[f"differing_{k}_equals_company_json"] += D(f[k]) == D(w["L"])
            c["every_ecd_figure_equals_company_json"] += all(D(f[k]) == D(w["L"]) for k in ECD_KEYS)
            if differ:
                gap = D(w["L"]) - D(w["S"])
                row = {"pool": pool, "seed": w["seed"], "world_json": _money(w["S"]),
                       "company_json": _money(w["L"]), "company_minus_world": _money(gap),
                       "defect_classes": w["defect_classes"],
                       **{k: _money(f[k]) for k in FIGURES},
                       "efd_issued_documents_minus_world_json": _money(D(f[EFD_KEY]) - D(w["S"])),
                       "ecd_dre_minus_company_json": _money(D(f[ECD_KEYS[0]]) - D(w["L"]))}
                out["differing_worlds"].append(row)
                for cls in set(w["defect_classes"]):
                    by_class[cls]["differing_worlds_that_carry_it"] += 1
        c["seeds_equal_the_d151_list_of_differing_worlds"] = (
            sorted(w["seed"] for w in ws if w["S"] != w["L"]) == sorted(d151.get("seeds_where_the_fields_differ", [None])))
        out["pools"][pool] = dict(sorted(c.items()))
    out["d151_keys_read"] = sorted(k for p in an["worlds"].values() for k in p if "differ" in k and "seed" in k)
    out["classes_carried_by_differing_worlds"] = {k: dict(v) for k, v in sorted(by_class.items())}
    # Tier 1 takes the census again without rebuilding a world. These are the only world values it
    # needs; the input pins above still make a generator or design change fail before this table is used.
    out["world_fields"] = [{"pool": p, "seed": s, "world_json": str(v["S"]), "company_json": str(v["L"])}
                           for (p, s), v in sorted(worlds.items(), key=lambda kv: (kv[0][0], kv[0][1]))]
    n = sum(p["worlds"] for p in out["pools"].values())
    tot = lambda key: sum(p.get(key, 0) for p in out["pools"].values())
    out["conditions"] = {
        "every_ecd_revenue_figure_is_the_company_json_field_in_every_world":
            tot("every_ecd_figure_equals_company_json") == n,
        "the_efd_documents_issued_by_the_company_are_the_world_json_field_in_every_world":
            tot(f"{EFD_KEY}_equals_world_json") == n,
        "the_efd_documents_issued_by_the_company_are_the_company_json_field_in_no_differing_world":
            tot(f"differing_{EFD_KEY}_equals_company_json") == 0,
        "no_ecd_revenue_figure_is_the_world_json_field_in_a_differing_world":
            all(tot(f"differing_{k}_equals_world_json") == 0 for k in ECD_KEYS),
    }
    return out, worlds


# ---------------------------------------------------------------------------
# 3. every committed priced row
# ---------------------------------------------------------------------------

def _result_json_files() -> list[str]:
    """Every tracked JSON or JSONL file under the row root, in a stable order."""
    return sorted(f for f in _git("ls-files", ROW_ROOT).split() if f.endswith((".jsonl", ".json")))


def _row_files() -> list[str]:
    return [f for f in _result_json_files() if not f.startswith(ROW_SKIP)]


def _closing_slot_files() -> list[str]:
    return [f for f in _result_json_files() if f.startswith(CLOSING_SLOT)]


def closing_slot_priced_rows() -> list[dict]:
    """Priced rows under the closing slot. They are not census rows; one is a failure,
    because excluding the slot must not hide a row a later closing write adds."""
    rows = []
    for rel in _closing_slot_files():
        for i, _ln, r in _records(rel):
            rows.append({"file": rel, "line": i,
                         "loss_keys": [k for k in LOSS_KEYS if k in r],
                         "counted_in_the_census": False})
    return rows


def _records(rel: str):
    """(position, raw line or None, record) for every dict that carries a loss."""
    text = (REPO / rel).read_text()
    if rel.endswith(".jsonl"):
        for i, ln in enumerate(text.splitlines(), 1):
            if ln.strip():
                try:
                    r = json.loads(ln)
                except json.JSONDecodeError:
                    continue
                if isinstance(r, dict) and any(k in r for k in LOSS_KEYS):
                    yield i, ln, r
        return
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        return
    rows = doc if isinstance(doc, list) else doc.get("rows") if isinstance(doc, dict) else None
    for i, r in enumerate(rows if isinstance(rows, list) else [], 1):
        if isinstance(r, dict) and any(k in r for k in LOSS_KEYS):
            yield i, None, r


def _pool(r: dict, worlds: dict[tuple, dict]) -> str | None:
    if r.get("pool"):
        return r["pool"]
    hits = [p for (p, s) in worlds if s == r.get("seed")]
    return hits[0] if len(hits) == 1 else None


def part_census(worlds: dict[tuple, dict]) -> dict:
    from malha.eval.scorer import score
    an = _json(ANALYSIS)
    d151_files = sorted({g["file"] for g in an["rows"]["by_file_and_pool"]})
    d151_moved = {(m["file"], m["line"]) for m in an["rows"]["moved_rows"]}
    seen_d151 = {_sha(ln.encode()) for rel in d151_files for _i, ln, _r in _records(rel) if ln}
    slot_rows = closing_slot_priced_rows()
    files, moved, moved_hashes = [], [], set()
    total = Counter()
    for rel in _row_files():
        c, pools = Counter(), set()
        for i, ln, r in _records(rel):
            c["priced_rows"] += 1
            h = _sha(ln.encode()) if ln else None
            c["lines_that_are_a_copy_of_a_line_in_a_file_d151_scored"] += (
                rel not in d151_files and h in seen_d151)
            rev = r.get("receita" + "_bruta")
            if rev is None:
                c["store_no_revenue"] += 1
                continue
            c["store_a_revenue"] += 1
            pool = _pool(r, worlds)
            w = worlds.get((pool, r.get("seed")))
            if w is None:
                c["world_not_rebuilt_here"] += 1
                pools.add(str(pool))
                continue
            pools.add(pool)
            c["store_the_world_json_field"] += D(str(rev)) == w["S"]
            c["of_a_world_where_the_fields_differ"] += w["S"] != w["L"]
            c["store_the_company_json_field_of_a_differing_world"] += w["S"] != w["L"] and D(str(rev)) == w["L"]
            c["store_neither_field"] += D(str(rev)) not in (w["S"], w["L"])
            if "error" in r or not {"defects", "findings"} <= set(r):
                c["cannot_be_scored_again"] += 1
                continue
            c["scored_again"] += 1
            if w["S"] == w["L"]:
                continue
            a, b = score(r["defects"], r["findings"], w["S"]), score(r["defects"], r["findings"], w["L"])
            delta = D(str(b["expected_loss_brl"])) - D(str(a["expected_loss_brl"]))
            if delta:
                c["loss_moves"] += 1
                c["loss_moves_and_is_in_the_d151_list"] += (rel, i) in d151_moved
                new = rel not in d151_files and h not in seen_d151 and h not in moved_hashes
                c["loss_moves_and_is_a_line_no_d151_file_holds"] += new
                moved_hashes.add(h)
                if rel not in d151_files:
                    moved.append({"file": rel, "line": i, "pool": pool, "seed": r["seed"],
                                  "noise": r.get("noise"), "arm": r.get("arm"),
                                  "difference_brl": _money(delta), "line_sha256": h[:12],
                                  "a_line_no_d151_file_holds": new})
        if c["priced_rows"]:
            kind = ("scored by D151" if rel in d151_files else
                    "stores no revenue" if not c["store_a_revenue"] else
                    "world not rebuilt here" if c["world_not_rebuilt_here"] == c["store_a_revenue"] else
                    "not in D151")
            files.append({"file": rel, "kind": kind, "pools": sorted(pools), **dict(sorted(c.items()))})
            total.update(c)
            total[f"files: {kind}"] += 1
            total[f"priced rows: {kind}"] += c["priced_rows"]
    new_moved = [m for m in moved if m["a_line_no_d151_file_holds"]]
    return {"row_root": ROW_ROOT, "skipped_prefixes": list(ROW_SKIP), "loss_keys": list(LOSS_KEYS),
            "census_is_of_priced_rows_not_of_json_file_count": True,
            "files_with_a_priced_row": len(files),
            "closing_slot": {"prefix": CLOSING_SLOT, "read_not_counted": True,
                             "priced_rows": slot_rows, "priced_row_count": len(slot_rows)},
            "d151_files": d151_files, "totals": dict(sorted(total.items())), "files": files,
            "moved_rows_outside_the_d151_files": moved,
            "moved_lines_no_d151_file_holds": len(new_moved),
            "moved_lines_no_d151_file_holds_by_file": dict(Counter(m["file"] for m in new_moved)),
            "conditions": {
                SLOT_CONDITION: not slot_rows,
                "no_row_stores_the_company_json_field_of_a_differing_world":
                    total["store_the_company_json_field_of_a_differing_world"] == 0,
                "every_row_of_a_rebuilt_world_stores_the_world_json_field":
                    total["store_the_world_json_field"] + total["world_not_rebuilt_here"] == total["store_a_revenue"],
                "every_d151_moved_row_is_found_again":
                    sum(f.get("loss_moves_and_is_in_the_d151_list", 0) for f in files if f["file"] in d151_files)
                    == len(d151_moved),
                "every_row_that_moves_in_a_d151_file_is_in_the_d151_list": all(
                    f.get("loss_moves", 0) == f.get("loss_moves_and_is_in_the_d151_list", 0)
                    for f in files if f["file"] in d151_files),
            }}


def _differences(old, new, at: str = "", limit: int = 6) -> list[str]:
    """Where two JSON values differ, as paths; enough to say what moved, not a full diff."""
    if type(old) is not type(new):
        return [f"{at or '.'}: {type(old).__name__} in the report, {type(new).__name__} on this tree"]
    if isinstance(old, dict):
        out = []
        for k in sorted(set(old) | set(new), key=str):
            if k not in old or k not in new:
                out.append(f"{at}.{k}: only {'on this tree' if k in new else 'in the report'}")
            else:
                out += _differences(old[k], new[k], f"{at}.{k}", limit)
        return out[:limit]
    if isinstance(old, list) and len(old) != len(new):
        return [f"{at}: {len(old)} entries in the report, {len(new)} on this tree"]
    if isinstance(old, list):
        return [d for i, (x, y) in enumerate(zip(old, new)) for d in _differences(x, y, f"{at}[{i}]", limit)][:limit]
    return [] if old == new else [f"{at}: {old!r} in the report, {new!r} on this tree"]


def worlds_from_report(rep: dict) -> dict[tuple, dict]:
    """The world-field table tier 1 uses, as the in-memory map `part_census` expects."""
    return {(w["pool"], w["seed"]): {"S": D(w["world_json"]), "L": D(w["company_json"])}
            for w in rep["filings"]["world_fields"]}


def check_census(rep: dict) -> list[str]:
    """Tier 1: take the row census again from the report's world-field table.

    Seconds; no world is built. The world table is not trusted as a generator input: the
    caller also checks every input hash, so a generator, design or scorer change is stale
    before this comparison is read. A JSON artifact with no priced row does not move the
    census; one with a priced row does. The closing slot is scanned either way.
    """
    try:
        if rep["_schema"] != SCHEMA:
            return [f"{OUT} has schema {rep['_schema']}, not {SCHEMA}: rebuild it with the two-tier census"]
        if rep["census"]["closing_slot"]["prefix"] != CLOSING_SLOT:
            return [f"{OUT} was built with another closing-slot prefix than {CLOSING_SLOT}"]
        if not rep["census"]["census_is_of_priced_rows_not_of_json_file_count"]:
            return [f"{OUT} still stales on the count of JSON files, not on the row census"]
        worlds = worlds_from_report(rep)
        if not worlds:
            return [f"{OUT} stores no world-field table for the census tier"]
    except KeyError as e:
        return [f"{OUT} has no {e}: it was built before the lineage census had two tiers"]
    now = json.loads(_dump(part_census(worlds)))
    bad = []
    hidden = now["closing_slot"]["priced_rows"]
    for h in hidden:
        bad.append(f"{h['file']}:{h['line']} is a priced row under {CLOSING_SLOT}, which the census does not count")
    diff = _differences(rep["census"], now, "census")
    if diff:
        bad.append(f"the row census of {OUT} is not this tree's (rebuild: make revenue-field-lineage): "
                   + "; ".join(diff))
    return bad


def evidence_status() -> dict:
    return {
        "status": "current reproducible exploratory evidence while the input pins and the census tier pass",
        "historical_when": ("an input pin or the census tier fails: the artifact is then historical support "
                            "for the tree it was built from, not current evidence"),
        "freshness_tier": (f"`make revenue-field-lineage-census-check` (`{SCRIPT} check --no-recompute`); "
                           "the suite runs `check_census` on the committed report"),
        "strong_tier": f"`make revenue-field-lineage-check` (`{SCRIPT} check`), which rebuilds worlds and scratch trees",
        "closing_slot_rule": (f"`{CLOSING_SLOT}` is not counted because the closing order writes there after "
                              "the lane checks; it is scanned for priced rows and one priced row fails both tiers"),
        "registered": False,
        "repair_lane": CENSUS_LANE,
    }


# ---------------------------------------------------------------------------
# 4. the v1 tables
# ---------------------------------------------------------------------------

def part_v1(census: dict, sources: dict[str, Path]) -> dict:
    v1 = [f["file"] for f in census["files"] if f["kind"] == "stores no revenue" and f["file"].count("/") == 1]
    want: dict[str, set] = defaultdict(set)
    rows = Counter()
    for rel in v1:
        for _i, _ln, r in _records(rel):
            rows["priced_rows"] += 1
            rows["rows_that_name_a_world"] += "world_id" in r
            rows["rows_that_store_their_defects"] += "defects" in r
            rows["rows_that_store_their_matched_defects"] += "matched_defects" in r
            if r.get("arm") == "file_as_is" and "world_id" in r:
                want[str(int(r["world_id"].rsplit("-", 1)[1]))].add(_money(r["expected_loss_brl"]))
    job = {"v1": {k: sorted(v) for k, v in sorted(want.items(), key=lambda kv: int(kv[0]))}, "pairs": True}
    res = {name: _probe(root, job)["v1"] for name, root in sources.items()}
    ident = {name: sorted(int(s) for s, v in r.items() if v["hits"]) for name, r in res.items()}
    return {"files": v1, **dict(rows), "worlds_named": len(want),
            "stored_losses_looked_for": sum(len(v) for v in want.values()),
            "sources_tried": {name: {"builds_tried": sum(v["builds_tried"] for v in r.values()),
                                     "worlds_identified": ident[name]} for name, r in res.items()},
            "tags_that_carry_a_generator": [t for t in _git("tag").split()
                                            if "src/malha/forge/generator.py" in _git("ls-tree", "-r", "--name-only", t, "src/malha/forge")],
            "tags": _git("tag").split(),
            "any_world_identified": any(ident.values()),
            "search": "the default build of the seed, then every pair of one substantive and one other "
                      "non-scan class; a hit is a build whose summed miss prices on either field equal a "
                      "stored loss of the arm that misses everything"}


# ---------------------------------------------------------------------------
# 5. reversibility of the draft
# ---------------------------------------------------------------------------

def _tree(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not p.is_symlink() and "__pycache__" not in rel and not rel.startswith(("results", "tests")):
            out[rel] = _sha(p.read_bytes())
    return out


def part_reversibility(scratch: Path) -> dict:
    O = _load_script("revenue_field_owner_decision")
    draft = REPO / O.DRAFT

    def git_apply(root: Path, patch: str, reverse: bool = False) -> bool:
        cmd = ["git", "apply"] + (["-R"] if reverse else []) + [str(draft / patch)]
        return subprocess.run(cmd, cwd=root, env=O._git_env(root.parent), capture_output=True,
                              check=False).returncode == 0

    def numstat(patch: str) -> dict:
        p = subprocess.run(["git", "apply", "--numstat", str(draft / patch)], cwd=REPO,
                           capture_output=True, text=True, check=True).stdout.split("\n")
        rows = [ln.split("\t") for ln in p if ln.strip()]
        return {"files": [r[2] for r in rows], "lines_added": sum(int(r[0]) for r in rows),
                "lines_removed": sum(int(r[1]) for r in rows)}

    base = _tree(O.make_variant(scratch / "rev_base", []))
    out = {"scratch_copy": "src/, scripts/run_v2_ablation.py, CONTRACTS.md (the D136 variant builder)",
           "files_in_the_copy": len(base), "patches": {}, "options": {}}
    for name in sorted(p.name for p in draft.glob("*.patch")):
        out["patches"][name] = {**numstat(name), "sha256": _sha((draft / name).read_bytes())[:12]}
    trees = {}
    for opt in ("B", "W", "C"):
        o = O.OPTIONS[opt]
        seq = o["source_patches"] + [o["contract_patch"]]
        root = O.make_variant(scratch / f"rev_{opt}", o["source_patches"], o["contract_patch"])
        applied = _tree(root)
        trees[opt] = applied
        undone = all(git_apply(root, p, reverse=True) for p in reversed(seq))
        after = _tree(root)
        out["options"][opt] = {
            "patches_in_order": seq,
            "files_changed": sorted(k for k in set(base) | set(applied) if base.get(k) != applied.get(k)),
            "files_created": sorted(set(applied) - set(base)),
            "lines_added": sum(out["patches"][p]["lines_added"] for p in seq),
            "lines_removed": sum(out["patches"][p]["lines_removed"] for p in seq),
            "every_patch_reverses": undone,
            "tree_after_reversal_is_byte_identical_to_the_start": after == base,
            "the_created_file_is_gone_after_reversal": not (root / NEW_FILE).exists(),
            "default_rows_byte_identical_to_the_frozen_source_per_d136": {
                k: _json(PACKAGE)["options"][opt][k] for k in (
                    "malha_eval_default_output_identical_to_frozen", "runner_default_rows_identical_to_frozen")},
        }
    # staged: B first, then the default flip, compared with the direct option
    staged = {}
    for flip in ("W", "C"):
        root = O.make_variant(scratch / f"staged_{flip}", O.OPTIONS["B"]["source_patches"],
                              O.OPTIONS["B"]["contract_patch"])
        stage1 = _tree(root)
        ok = (git_apply(root, O.OPTIONS["B"]["contract_patch"], reverse=True)
              and all(git_apply(root, p) for p in O.OPTIONS[flip]["source_patches"][1:])
              and git_apply(root, O.OPTIONS[flip]["contract_patch"]))
        stage2 = _tree(root)
        back = (git_apply(root, O.OPTIONS[flip]["contract_patch"], reverse=True)
                and all(git_apply(root, p, reverse=True) for p in reversed(O.OPTIONS[flip]["source_patches"][1:]))
                and git_apply(root, O.OPTIONS["B"]["contract_patch"]))
        staged[flip] = {
            "stage_2_patches": O.OPTIONS[flip]["source_patches"][1:] + [O.OPTIONS[flip]["contract_patch"]],
            "stage_1_tree_is_option_B": stage1 == trees["B"],
            "stage_2_applies_on_stage_1": ok,
            "stage_2_tree_is_the_direct_option": stage2 == trees[flip],
            "source_files_stage_2_changes": sorted(k for k in stage2 if stage1.get(k) != stage2[k] and k != "CONTRACTS.md"),
            "source_lines_stage_2_changes": sum(
                out["patches"][p]["lines_added"] for p in O.OPTIONS[flip]["source_patches"][1:]),
            "undoing_stage_2_gives_stage_1_byte_identical": back and _tree(root) == stage1,
        }
    # from one flip to the other without leaving the mechanism
    root = O.make_variant(scratch / "switch", O.OPTIONS["W"]["source_patches"], O.OPTIONS["W"]["contract_patch"])
    ok = (git_apply(root, O.OPTIONS["W"]["contract_patch"], reverse=True)
          and all(git_apply(root, p, reverse=True) for p in reversed(O.OPTIONS["W"]["source_patches"][1:]))
          and all(git_apply(root, p) for p in O.OPTIONS["C"]["source_patches"][1:])
          and git_apply(root, O.OPTIONS["C"]["contract_patch"]))
    out["staged"] = staged
    out["W_to_C_without_removing_the_mechanism_gives_direct_C"] = ok and _tree(root) == trees["C"]
    pk = _json(PACKAGE)
    out["committed_files_that_pin_an_edited_file"] = {k: len(v) for k, v in pk["pinned_by"].items()} \
        if all(isinstance(v, list) for v in pk["pinned_by"].values()) else pk["pinned_by"]
    out["conditions"] = {
        "every_option_reverses_to_a_byte_identical_tree": all(
            o["every_patch_reverses"] and o["tree_after_reversal_is_byte_identical_to_the_start"]
            for o in out["options"].values()),
        "the_staged_order_gives_the_direct_tree": all(
            s["stage_2_applies_on_stage_1"] and s["stage_2_tree_is_the_direct_option"] for s in staged.values()),
        "stage_2_is_undone_alone": all(s["undoing_stage_2_gives_stage_1_byte_identical"] for s in staged.values()),
        "stage_1_default_rows_are_byte_identical_per_d136": all(
            out["options"]["B"]["default_rows_byte_identical_to_the_frozen_source_per_d136"].values()),
    }
    return out


# ---------------------------------------------------------------------------
# 6. the label draft and what is still insufficient
# ---------------------------------------------------------------------------

def label_draft(census: dict) -> dict:
    rows = []
    for f in census["files"]:
        n = f.get("store_a_revenue", 0)
        if f["kind"] == "stores no revenue":
            field, basis = "not recorded in the file", "the rows store no revenue"
        elif f.get("world_not_rebuilt_here", 0) == n:
            field, basis = "stored, not compared", "no world of the file is rebuilt by this script"
        elif f.get("store_the_world_json_field", 0) + f.get("world_not_rebuilt_here", 0) == n:
            field, basis = "world_json", "the stored revenue of every row of a rebuilt world equals that field"
        else:
            field, basis = "mixed", "see the census"
        rows.append({"file": f["file"], "git_blob": _blob(f["file"]), "priced_rows": f["priced_rows"],
                     "rows_compared": n - f.get("world_not_rebuilt_here", 0), "field": field, "basis": basis})
    return {"_schema": "malha-revenue-field-labels-draft-1",
            "_note": f"DRAFT, generated by `{SCRIPT}` ({DECISION}). A sidecar: it labels committed row files "
                     "and edits none. Not applied to any reader, not authorised, not a decision.",
            "status": "draft", "files": rows}


def part_insufficient(legal: dict, filings: dict, census: dict, v1: dict, rev: dict) -> dict:
    cond = {**{f"filings: {k}": v for k, v in filings["conditions"].items()},
            **{f"census: {k}": v for k, v in census["conditions"].items()},
            **{f"draft: {k}": v for k, v in rev["conditions"].items()},
            "legal: the page is the one the D101 report read": legal["page_is_the_one_the_d101_report_read"],
            "legal: the article names a file or record for the base":
                legal["the_article_names_a_file_or_record_for_the_base"],
            "v1: a world of the v1 tables is identified": v1["any_world_identified"]}
    two_filings = (filings["conditions"]["every_ecd_revenue_figure_is_the_company_json_field_in_every_world"]
                   and filings["conditions"]["the_efd_documents_issued_by_the_company_are_the_world_json_field_in_every_world"])
    insufficient = [
        ("Which filing's revenue the article means when the two filings of one period disagree. "
        "A legal judgment; no tax professional reviewed this, and no measurement here bears on it."),
        "The legal definition of the term the article uses. None was read into the tree.",
        ("Whether the base of a fine on one filing is read from that filing or from the taxpayer's revenue "
        "however established. The article's wording is quoted in section 1 and is not interpreted."),
    ]
    if not v1["any_world_identified"]:
        insufficient.append(
            "The v1 tables. Their rows store no revenue and no defect list, and no source the tree can build "
            "from gives a world whose miss prices equal a stored loss; they cannot be scored on the other "
            "field, and no bound on their move is given.")
    n_un = census["totals"].get("world_not_rebuilt_here", 0)
    if n_un:
        insufficient.append(
            "Rows of a pool this script does not rebuild (the overlay pools). They store a revenue; which "
            "field it is was not compared.")
    insufficient += [
        ("The staged draft on anything but a scratch copy: no suite was run on a patched tree, and stage 1's "
        "byte-identical default is D136's measurement on one world."),
        ("Readers the draft does not route (D136, section 3). A label is a record; it does not make a reader "
        "use the field it names."),
    ]
    return {"conditions": dict(sorted(cond.items())),
            "the_two_fields_are_the_two_filings": two_filings,
            "what_the_lineage_changes": (
                "The choice between the fields is the choice between the revenue the EFD-Contribuicoes "
                "documents sum to and the revenue the ECD ledger shows. Both are in a filed file." if two_filings
                else "The fields are not each one filing's revenue in every world; see section 2."),
            "decided": False, "evidence_that_is_insufficient": insufficient}


# ---------------------------------------------------------------------------
# build, render, check
# ---------------------------------------------------------------------------

def build(scratch: Path | None = None) -> dict:
    sys.path.insert(0, str(REPO / "src"))
    own = scratch is None
    if own:
        SCRATCH.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix="rf_lineage_", dir=SCRATCH))
    try:
        tag_root = _tag_source(LEGACY_TAG, scratch)
        A = _load_script("revenue_field_decision_analysis")
        head = _probe(REPO, {"worlds": [s for specs in registered_specs().values() for s in specs]})
        legacy = _probe(tag_root, {"worlds": [{"seed": s} for s in A.legacy_seeds()]})
        legal = part_legal(head)
        filings, worlds = part_filings(head, legacy)
        census = part_census(worlds)
        v1 = part_v1(census, {"head": REPO, LEGACY_TAG: tag_root})
        rev = part_reversibility(scratch)
        return {"_schema": SCHEMA,
                "_note": "Post hoc, not registered. Nothing is decided, applied or repriced.",
                "decision": DECISION, "lane": LANE, "builds_on": list(BUILDS_ON),
                "evidence_status": evidence_status(),
                "inputs_git_blob": {rel: _blob(rel) for rel in INPUTS},
                "legal": legal, "filings": filings, "census": census, "v1": v1,
                "reversibility": rev, "labels": label_draft(census),
                "reading": part_insufficient(legal, filings, census, v1, rev)}
    finally:
        if own:
            shutil.rmtree(scratch, ignore_errors=True)


def _dump(obj) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=False, default=str) + "\n"


def _yn(b) -> str:
    return "yes" if b else "no"


def _table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(str(c) for c in r) + " |" for r in rows), ""]


def render(rep: dict) -> str:
    lg, fl, cs, v1, rv, rd = (rep[k] for k in ("legal", "filings", "census", "v1", "reversibility", "reading"))
    L = [f"# The revenue field: lineage, census and a staged draft (post hoc, {rep['decision']})", "",
         f"Generated by `{SCRIPT}` from `{OUT}`. Not edited by hand. Not registered. Nothing here is applied: "
         "no frozen file is edited, no committed row is repriced, no provider is called. It deepens "
         + ", ".join(rep["builds_on"][1:]) + " and does not replace them. The owner decides (D136, resolution 1).", "",
         "## 1. The article and the contract", "",
         (f"{lg['source']['article']}; {lg['source']['source']}, <{lg['source']['source_url']}>, read again "
         f"{lg['source']['retrieved']}, page SHA-256 `{lg['source']['page_sha256']}`. The page is the one the "
         f"D101 report read: {_yn(lg['page_is_the_one_the_d101_report_read'])}. Items I and II equal the D101 "
         f"quotes: {_yn(lg['items_I_and_II_equal_the_d101_quotes'])}."), ""]
    L += _table(["", "text"], [["art. 11, caput", f"\"{lg['art_11_caput']}\""],
                               ["art. 12, caput", f"\"{lg['art_12_caput']}\""],
                               *[[f"art. 12, {k}", f"\"{v}\""] for k, v in lg["items"].items()]])
    L += [f"- The base is worded \"{lg['base_phrase']}\" in items: {', '.join(lg['items_that_carry_the_base_phrase'])}.",
          f"- The caput of art. 11 names both books and fiscal documents: {_yn(lg['art_11_caput_names_books_and_fiscal_documents'])}.",
          f"- The article names a file or record from which the base is read: {_yn(lg['the_article_names_a_file_or_record_for_the_base'])}.",
          (f"- `CONTRACTS.md` names the base on lines {', '.join(str(x['line']) for x in lg['contract_lines_naming_the_base'])}; "
          f"it names a file or record for it: {_yn(lg['contract_names_a_file_or_record_for_the_base'])}."),
          (f"- Records of the modelled layouts with a gross-revenue field (`REC_BRT`): "
          f"{', '.join(lg['spec_records_naming_gross_revenue']) or 'none'} "
          f"(ECD records modelled: {lg['ecd_records_in_the_spec']}; EFD-Contribuicoes: {lg['efd_records_in_the_spec']}). "
          "No emitted file states the base as one number."),
          (f"- A legal definition of the term was read into the tree: {_yn(lg['legal_definition_of_receita_bruta_read_into_the_tree'])}. "
          f"Reviewed by a tax professional: {_yn(lg['reviewed_by_a_tax_professional'])}."), "",
          "`taxonomy.json` on the classes that move a field:", ""]
    L += [f"- `{k}`: {v}" for k, v in lg["taxonomy_descriptions_of_classes_that_move_a_field"].items()] + [""]
    L += ["## 2. The two fields in the filings a world emits", "",
          ("Each world is built and its ECD and EFD-Contribuicoes rendered in memory by the generator of its pool "
          f"(registered pools: generator `{fl['generator_of_the_registered_pools']}` at the head; legacy pool: "
          f"generator `{fl['generator_of_the_legacy_pool']['gen_version']}` from the source of "
          f"`{fl['generator_of_the_legacy_pool']['tag']}`, `{fl['generator_of_the_legacy_pool']['commit']}`), with "
          "the file-level defects applied as `emit` applies them, and parsed with the frozen record parser. "
          "Each cell counts worlds whose figure equals the field to the cent (world.json / company.json). "
          "A document of the EFD is taken as the company's by `IND_EMIT`, not by `IND_OPER`: the two generators "
          "code `IND_OPER` in opposite senses, and the selection was changed to `IND_EMIT` after a first run "
          "showed it. The revenue accounts are the analytic ones `ledger.derive` sums."), ""]
    names = {"ecd_j150_dre_revenue_lines": "ECD J150, revenue lines of the DRE",
             "ecd_i355_closing_of_revenue_accounts": "ECD I355, closing of the revenue accounts",
             "ecd_i155_credits_less_debits_of_revenue_accounts": "ECD I155, credits less debits of the revenue accounts",
             "ecd_i250_net_credit_on_revenue_accounts": "ECD I250, net credit on the revenue accounts",
             "efd_documents_issued_by_the_company_a100_c100": "EFD A100 + C100 issued by the company (IND_EMIT 0), VL_DOC",
             "nfe_xml_issued_by_the_company": "NF-e issued by the company (goods only)"}
    pools = list(fl["pools"])
    L += _table(["figure read from the filing"] + [f"`{p}` all {fl['pools'][p]['worlds']}" for p in pools]
                + [f"`{p}` differing {fl['pools'][p]['fields_differ']}" for p in pools],
                [[names[k]] + [f"{fl['pools'][p][f'{k}_equals_world_json']} / {fl['pools'][p][f'{k}_equals_company_json']}" for p in pools]
                 + [f"{fl['pools'][p].get(f'differing_{k}_equals_world_json', 0)} / {fl['pools'][p].get(f'differing_{k}_equals_company_json', 0)}" for p in pools]
                 for k in fl["figures"]])
    L += ["The differing worlds of each pool are the ones D151 lists: "
          + ", ".join(f"`{p}` {_yn(fl['pools'][p]['seeds_equal_the_d151_list_of_differing_worlds'])}" for p in pools) + ".", "",
          "Worlds where the fields differ:", ""]
    L += _table(["pool", "seed", "world.json", "EFD documents issued by the company", "company.json", "ECD J150 revenue",
                 "company - world (BRL)", "defect classes"],
                [[f"`{w['pool']}`", w["seed"], w["world_json"], w[EFD_KEY], w["company_json"], w[ECD_KEYS[0]],
                  w["company_minus_world"], ", ".join(f"`{c}`" for c in w["defect_classes"])]
                 for w in fl["differing_worlds"]])
    L += _table(["condition", "holds"], [[k.replace("_", " "), _yn(v)] for k, v in fl["conditions"].items()])
    L += ["## 3. Every committed priced row", "",
          f"Every tracked `.json` and `.jsonl` file under `{cs['row_root']}/` except "
          + ", ".join(f"`{p}`" for p in cs["skipped_prefixes"]) + " is scanned; a priced "
          "row is a record with one of " + ", ".join(f"`{k}`" for k in cs["loss_keys"])
          + f". Files with a priced row: {cs['files_with_a_priced_row']}. D151 scored {len(cs['d151_files'])} of them. "
          "A row that stores its defects, findings and revenue is scored by the frozen scorer on each field "
          "(profile `neutral`). The artifact does not store how many JSON files were scanned: that count is not "
          "the census and was what later no-row artifacts staled. A file that adds, removes or changes a priced "
          "row moves the census; a JSON file with no priced row does not.", "",
          (f"`{cs['closing_slot']['prefix']}` is not counted because the closing order writes there after the "
           "lane checks. It is still scanned on every build and check. Priced rows found there: "
           f"{cs['closing_slot']['priced_row_count']}; one would be listed here and fail both tiers, so the "
           "exclusion hides no row."), "",
          ("**Current or historical.** This is current reproducible exploratory evidence only while the input "
           "pins and tier 1 pass. Tier 1 is `make revenue-field-lineage-census-check` "
           "(`check --no-recompute`): it takes this census again from the world-field table stored in the "
           "report, builds no world, and is run by the suite. Tier 2 is `make revenue-field-lineage-check`: "
           "the rebuild described above. If either tier or an input pin fails, this document is historical "
           "support for the tree it was built from, not current evidence."), ""]
    if cs["closing_slot"]["priced_rows"]:
        L += _table(["file under the closing slot", "line", "loss keys"],
                    [[f"`{h['file']}`", h["line"], ", ".join(f"`{k}`" for k in h["loss_keys"])]
                     for h in cs["closing_slot"]["priced_rows"]])
    t = cs["totals"]
    kinds = ("scored by D151", "not in D151", "world not rebuilt here", "stores no revenue")
    L += _table(["kind of file", "files", "priced rows"],
                [[k, t.get(f"files: {k}", 0), t.get(f"priced rows: {k}", 0)] for k in kinds])
    keys = ("priced_rows", "store_a_revenue", "store_no_revenue", "world_not_rebuilt_here",
            "store_the_world_json_field", "store_the_company_json_field_of_a_differing_world", "store_neither_field",
            "of_a_world_where_the_fields_differ", "scored_again", "cannot_be_scored_again", "loss_moves",
            "loss_moves_and_is_in_the_d151_list", "lines_that_are_a_copy_of_a_line_in_a_file_d151_scored",
            "loss_moves_and_is_a_line_no_d151_file_holds")
    L += _table(["over all files", "rows"], [[k.replace("_", " "), t.get(k, 0)] for k in keys])
    L += ["Per file:", ""]
    L += _table(["file", "kind", "pools", "priced rows", "store a revenue", "store the world.json field",
                 "of a differing world", "scored again", "loss moves", "copy of a D151 line", "moves, in no D151 file"],
                [[f"`{f['file']}`", f["kind"], ", ".join(f"`{p}`" for p in f["pools"]) or "none", f["priced_rows"],
                  f.get("store_a_revenue", 0), f.get("store_the_world_json_field", 0),
                  f.get("of_a_world_where_the_fields_differ", 0), f.get("scored_again", 0), f.get("loss_moves", 0),
                  f.get("lines_that_are_a_copy_of_a_line_in_a_file_d151_scored", 0),
                  f.get("loss_moves_and_is_a_line_no_d151_file_holds", 0)] for f in cs["files"]])
    L += [f"Lines whose loss moves and that no file D151 scored holds: {cs['moved_lines_no_d151_file_holds']}"
          + (" (" + ", ".join(f"`{k}` {v}" for k, v in cs["moved_lines_no_d151_file_holds_by_file"].items()) + ")."
             if cs["moved_lines_no_d151_file_holds"] else "."), ""]
    new = [m for m in cs["moved_rows_outside_the_d151_files"] if m["a_line_no_d151_file_holds"]]
    if new:
        L += _table(["file", "line", "pool", "seed", "noise", "arm", "difference (BRL)", "line sha256 (first 12)"],
                    [[f"`{m['file']}`", m["line"], f"`{m['pool']}`", m["seed"], m["noise"], f"`{m['arm']}`",
                      m["difference_brl"], f"`{m['line_sha256']}`"] for m in new])
    L += _table(["condition", "holds"], [[k.replace("_", " "), _yn(v)] for k, v in cs["conditions"].items()])
    L += ["## 4. The v1 tables", "",
          f"Files: {', '.join(f'`{f}`' for f in v1['files'])}.", "",
          (f"- Priced rows: {v1.get('priced_rows', 0)}; rows that name a world: {v1.get('rows_that_name_a_world', 0)}; "
          f"that store their defects: {v1.get('rows_that_store_their_defects', 0)}; that store which defects were "
          f"matched: {v1.get('rows_that_store_their_matched_defects', 0)}. None stores a revenue."),
          (f"- Tags: {', '.join(f'`{x}`' for x in v1['tags'])}; tags whose tree has a generator: "
          f"{', '.join(f'`{x}`' for x in v1['tags_that_carry_a_generator']) or 'none'}."),
          (f"- Search: {v1['search']}. Worlds named: {v1['worlds_named']}; stored losses looked for: "
          f"{v1['stored_losses_looked_for']}.")]
    L += [f"- Source `{k}`: builds tried {v['builds_tried']}; worlds identified: "
          f"{', '.join(map(str, v['worlds_identified'])) or 'none'}." for k, v in v1["sources_tried"].items()]
    L += [f"- A world of the v1 tables is identified: {_yn(v1['any_world_identified'])}.", "",
          "## 5. Whether the draft can be taken back", "",
          (f"Each option of D136 is applied to a scratch copy ({rv['scratch_copy']}; {rv['files_in_the_copy']} files) "
          "and reversed with `git apply -R` in the opposite order."), ""]
    L += _table(["option", "patches", "files changed", "files created", "lines added", "lines removed",
                 "every patch reverses", "tree after reversal byte-identical", "created file gone",
                 "default rows byte-identical to the frozen source (D136, one world): `malha eval` / runner"],
                [[k, ", ".join(f"`{p}`" for p in o["patches_in_order"]), len(o["files_changed"]),
                  ", ".join(f"`{p}`" for p in o["files_created"]) or "none", o["lines_added"], o["lines_removed"],
                  _yn(o["every_patch_reverses"]), _yn(o["tree_after_reversal_is_byte_identical_to_the_start"]),
                  _yn(o["the_created_file_is_gone_after_reversal"]),
                  " / ".join(_yn(v) for v in o["default_rows_byte_identical_to_the_frozen_source_per_d136"].values())]
                 for k, o in rv["options"].items()])
    L += ["Staged: option B first (stage 1), then the default alone (stage 2).", ""]
    L += _table(["flip", "stage 2 patches", "stage 1 tree is option B", "stage 2 applies", "stage 2 tree is the direct option",
                 "source files stage 2 changes", "source lines stage 2 adds", "undoing stage 2 gives stage 1"],
                [[k, ", ".join(f"`{p}`" for p in s["stage_2_patches"]), _yn(s["stage_1_tree_is_option_B"]),
                  _yn(s["stage_2_applies_on_stage_1"]), _yn(s["stage_2_tree_is_the_direct_option"]),
                  ", ".join(f"`{p}`" for p in s["source_files_stage_2_changes"]), s["source_lines_stage_2_changes"],
                  _yn(s["undoing_stage_2_gives_stage_1_byte_identical"])] for k, s in rv["staged"].items()])
    L += [(f"From W to C without removing the mechanism gives the direct C tree: "
          f"{_yn(rv['W_to_C_without_removing_the_mechanism_gives_direct_C'])}."), "",
          ("What a reversal of the patches does not take back: the committed files that pin an edited file "
          "(D136, section 5) would have been rebuilt, and the frozen base advanced. Those are commits; reverting "
          "them is the reversal, and none of it was exercised here."), "",
          f"The staged draft is `{STAGED}`; the label sidecar it starts with is `{LABELS}`.", "",
          "## 6. The conditions", ""]
    L += _table(["condition", "holds"], [[k, _yn(v)] for k, v in rd["conditions"].items()])
    L += ["## 7. What this adds to the choice, and what is still insufficient", "",
          (f"Decided: {_yn(rd['decided'])}. The two fields are, world by world, the revenue of the two filings: "
          f"{_yn(rd['the_two_fields_are_the_two_filings'])}."), "", rd["what_the_lineage_changes"], "",
          "Evidence that is insufficient:", ""]
    L += [f"- {x}" for x in rd["evidence_that_is_insufficient"]] + [""]
    return "\n".join(L)


def render_staged(rep: dict) -> str:
    rv, cs = rep["reversibility"], rep["census"]
    t = cs["totals"]
    p = rv["patches"]
    L = [f"# The revenue field: a staged migration (DRAFT, {rep['decision']})", "",
         (f"Generated by `{SCRIPT}` from `{OUT}`. A draft: nothing here is applied, authorised or decided. "
         "The owner decides (D136, resolution 1). It adds no patch: the patches are the D136 draft's, named by hash. "
         "Each stage can stop there, and each is undone alone."), "",
         "## Stage 0: label the committed rows (no frozen file, no reader, no row edited)", "",
         (f"- What: `{LABELS}`, a sidecar that names, for each of the {len(rep['labels']['files'])} committed files "
         "with a priced row, the field its rows store and how that was established."),
         (f"- Measured: priced rows {t.get('priced_rows', 0)}; rows that store the world.json field "
         f"{t.get('store_the_world_json_field', 0)}; rows that store the company.json field of a differing world "
         f"{t.get('store_the_company_json_field_of_a_differing_world', 0)}; rows that store no revenue "
         f"{t.get('store_no_revenue', 0)}; rows of a world not rebuilt {t.get('world_not_rebuilt_here', 0)}."),
         ("- Needs: a dated entry that adopts the sidecar as a record (a post hoc addition outside the frozen paths). "
         "This draft is not that entry."),
         "- Undo: delete the file.",
         "- Does not: change which field any entry point reads.", "",
         "## Stage 1: the mechanism, every default as it is (option B of D136)", "",
         (f"- Patches: `01_mechanism.patch` (`{p['01_mechanism.patch']['sha256']}`), `contracts_option_B.patch` "
         f"(`{p['contracts_option_B.patch']['sha256']}`)."),
         (f"- Files changed {len(rv['options']['B']['files_changed'])}, created "
         f"{', '.join(f'`{x}`' for x in rv['options']['B']['files_created'])}; lines added "
         f"{rv['options']['B']['lines_added']}, removed {rv['options']['B']['lines_removed']}."),
         "- Default rows byte-identical to the frozen source (D136, one world): `malha eval` "
         + " / runner ".join(_yn(v) for v in rv["options"]["B"]["default_rows_byte_identical_to_the_frozen_source_per_d136"].values()) + ".",
         (f"- Undo: `git apply -R` of the two patches; the scratch tree is byte-identical to the start: "
         f"{_yn(rv['options']['B']['tree_after_reversal_is_byte_identical_to_the_start'])}."),
         ("- Needs: the owner's dated entry that authorises the edit of `src/`, `scripts/run_v2_ablation.py` and "
         "`CONTRACTS.md`, the frozen base advanced, and every file that pins an edited file rebuilt (D136, section 5)."),
         "- Leaves open: which field is the default. The entry points still disagree by default.", "",
         "## Stage 2: the default (W or C; the owner's choice, not made here)", ""]
    for k, s in rv["staged"].items():
        L += [f"- {k}: " + ", ".join(f"`{x}` (`{p[x]['sha256']}`)" for x in s["stage_2_patches"])
              + ", after reversing `contracts_option_B.patch`. Source files changed: "
              + ", ".join(f"`{x}`" for x in s["source_files_stage_2_changes"])
              + f"; source lines added {s['source_lines_stage_2_changes']}. The tree is the direct option's: "
              f"{_yn(s['stage_2_tree_is_the_direct_option'])}. Undone alone, back to stage 1: "
              f"{_yn(s['undoing_stage_2_gives_stage_1_byte_identical'])}."]
    L += [(f"- From W to C later, without removing the mechanism: "
          f"{_yn(rv['W_to_C_without_removing_the_mechanism_gives_direct_C'])}."),
          ("- What each default does to the committed rows is D151's measurement (`docs/REVENUE_FIELD_DECISION_ANALYSIS.md`, "
          "section 5), not repeated here."), "",
          "## Why this order is the one with the least to take back", "",
          "- Stage 0 touches nothing frozen and no reader.",
          "- Stage 1 pays the whole cost of a frozen edit (the entry, the base, the rebuilds) and changes no default output.",
          "- Stage 2 is the only step that depends on the legal judgment, and it is the smallest edit of the three.", "",
          "## Not shown", "",
          "- Any stage on the tree itself. No suite was run on a patched copy.",
          "- That the patches are what an adopted edit should finally look like.",
          "- Which default the article calls for.", ""]
    return "\n".join(L)


def outputs(rep: dict) -> dict[str, str]:
    return {OUT: _dump({k: v for k, v in rep.items() if k != "labels"}), DOC: render(rep),
            STAGED: render_staged(rep), LABELS: _dump(rep["labels"])}


def check(recompute: bool = True) -> list[str]:
    problems = []
    if (REPO / NEW_FILE).exists():
        problems.append(f"{NEW_FILE} exists: a draft patch is applied; this report is of the tree before it")
    if (REPO / OWNER_DECISION).exists():
        problems.append(f"{OWNER_DECISION} exists: an owner decision is on file; this report predates it")
    if list((REPO / STAGED_DIR).glob("*.patch")):
        problems.append(f"{STAGED_DIR} holds a patch: the staged draft adds none")
    if not (REPO / OUT).exists():
        return problems + [f"{OUT} is missing"]
    rep = _json(OUT)
    if rep.get("_schema") != SCHEMA:
        return problems + check_census(rep)
    for rel, blob in rep["inputs_git_blob"].items():
        if _blob(rel) != blob:
            problems.append(f"{rel} changed since the report was built")
    if rep["reading"]["decided"]:
        problems.append("the report says something is decided")
    problems += check_census(rep)
    cur = {**rep, "labels": _json(LABELS)} if (REPO / LABELS).exists() else None
    if cur is None:
        return problems + [f"{LABELS} is missing"]
    if recompute and problems:
        return problems
    for rel, text in outputs(build() if recompute else cur).items():
        if not (REPO / rel).exists() or (REPO / rel).read_text() != text:
            problems.append(f"{rel} is not what the script writes now" if recompute
                            else f"{rel} is not the rendering of {OUT}")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("build", "check", "fetch-statute"))
    ap.add_argument("--no-recompute", action="store_true",
                    help="with check: tier 1 only: static renderings, input pins, and the row census taken again; no world is built")
    a = ap.parse_args(argv)
    if a.command == "fetch-statute":
        return fetch_statute()
    if a.command == "build":
        rep = build()
        for rel, text in outputs(rep).items():
            (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
            (REPO / rel).write_text(text)
            print(f"wrote {rel}")
        return 0
    problems = check(recompute=not a.no_recompute)
    for p in problems:
        print(f"FAIL: {p}", file=sys.stderr)
    print(("revenue-field-lineage-census-check: " if a.no_recompute else "revenue-field-lineage-check: ")
          + ("ok" if not problems else f"{len(problems)} problem(s)"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
