"""POST HOC: the oracle gate asked in the other direction.

    uv run python scripts/posthoc_oracle_converse.py run --pool <dir>   # needs the pool worlds
    uv run python scripts/posthoc_oracle_converse.py --check            # no worlds: summary == render(report)
    uv run python scripts/posthoc_oracle_converse.py --check --pool <dir>   # also recompute the report

Why this exists (docs/DECISIONS.md D119). The registered gate
(PRE-REGISTRATION-V3 section 6.1, `scripts/generate_v22_pool.py oracle`) asks
one question: is every injected defect recomputable from the artifacts. For
the eight substantive classes the frozen oracle answers it *at the site the
injection log names*: `defects.json` hands each check its `num_lcto`,
`num_doc`, `doc_id` or `scan_id`, and the predicate is evaluated there and
nowhere else. The paper says so in its limitations. Three things follow that
the gate does not measure, and a reviewer can ask each of them:

  A. Converse. Does the same predicate hold at a site that was NOT injected?
     If it does, the world holds a defect by the oracle's own definition that
     the answer key lacks, and an arm that reports it is charged a false
     positive.
  B. Engine classes. The gate looks for one finding per injected defect. It
     does not look at findings that match no injected defect, and an anchor
     without a key is matched by any finding on the same record type.
  C. Evidence surface. The gate reads the lossless transcript under `truth/`,
     which no arm can read. How many injected scan defects does the same
     predicate recompute from the OCR text an arm is given, per noise level?

What this script does. It imports the frozen oracle and calls its checks
unchanged; it defines no predicate of its own. For A it builds one synthetic
defect record per candidate site and passes it to the frozen check. A
candidate site is every place the artifacts link the way an injected site is
linked: every ledger entry; every C100 document number with a ledger document
id carrying that number; every scan with the document number in its file
name; every scan with each ledger entry citing its document id. Every
injected site must fall inside that candidate set, and the report says
whether it does. For B it runs the frozen engine once per world and applies
the gate's own matching rule in both directions. For C it runs the registered
sited gate twice, on `truth/ocr_perfect` and on `docs/ocr`.

What it is NOT. It is not registered and changes no registered number, no
gate verdict and no file under `src/` or the sealed inputs. A count of zero
in part A says the answer key is complete with respect to the oracle's own
predicates on these pools; it does not say the worlds hold no other error
(docs/COVERAGE.md), and it says nothing about a predicate the oracle does not
have. The worlds are read from a pool directory and each is held to the
committed `POOL_MANIFEST.json` hash before it is used; a world that does not
match is refused.

No number is typed here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

SCRIPT = "scripts/posthoc_oracle_converse.py"
SCHEMA = "malha-v22-posthoc-oracle-converse-1"
DECISION = "D119"
OUT_DIR = REPO / "results" / "v22_oracle_converse"
OUT = OUT_DIR / "oracle_converse.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
MANIFESTS = REPO / "results" / "v22" / "pool"
GATES = REPO / "results" / "v22" / "design"
SLICES = ("confirmatory", "subtle")
NOISES = ("clean", "mild_scan", "noisy_scan")
FROZEN_SOURCES = ("src/malha/oracle/oracle.py", "src/malha/forge/lexicon.py",
                  "src/malha/engine/layout.py", "src/malha/engine/invariants.py",
                  "src/malha/engine/malha.py")
BOOK_SITED = ("transitoria_parking", "expense_personal_mixed", "cutoff_violation",
              "pis_cofins_ineligible_credit")
SCAN_SITED = ("scan_personal_expense", "scan_cutoff_delivery", "scan_value_alteration",
              "scan_ineligible_credit_desc")
SITED = BOOK_SITED + SCAN_SITED
# files whose bytes the oracle reads; compared across the noise levels of a seed
ORACLE_INPUTS = ("ecd.txt", "efd_contrib.txt", "postings.jsonl")
CONVERSE_KEYS = ("sites_examined", "injected", "injected_inside_candidate_set",
                 "injected_recomputed_at_its_site", "satisfied", "satisfied_and_injected")
SURFACE_KEYS = ("injected", "from_truth_transcript", "from_agent_visible_ocr",
                "check_raised_on_agent_visible_ocr")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _seed(p: Path) -> int:
    return int(p.name.removeprefix("seed"))


# ---------------------------------------------------------------------------
# the frozen checks, called unchanged
# ---------------------------------------------------------------------------

def frozen_check(cls: str, params: dict, efd: str, post: str, ocr: dict[str, str],
                 profile: str) -> bool:
    """The route `oracle.agreement` takes for one sited defect, and nothing else."""
    from malha.oracle import oracle as O
    d = {"defect_class": cls, "params": params}
    if profile == "subtle" and cls in O.SUBTLE_LEXICAL:
        return O.oracle_check_subtle(efd, post, ocr, d) is not None
    if cls in O.SCAN_SUBSTANTIVE:
        return O.oracle_check_scan(efd, post, ocr, d) is not None
    if cls in O.SUBSTANTIVE:
        return O.oracle_check(efd, post, d) is not None
    raise ValueError(f"{cls} is not a sited class")


def site_of(cls: str, params: dict) -> tuple:
    """The identity of a site, from the params the frozen check reads."""
    if cls in ("transitoria_parking", "expense_personal_mixed"):
        return (params["num_lcto"],)
    if cls in ("cutoff_violation", "pis_cofins_ineligible_credit"):
        return (params["num_doc"], params["doc_id"])
    if cls == "scan_personal_expense":
        return (params["num_lcto"], params["scan_id"])
    return (params["num_doc"], params["scan_id"])


def _num(doc_id: str) -> str:
    """Document number inside an id such as NFE-000181 or NFE-000181-CANH."""
    parts = doc_id.split("-")
    return parts[1] if len(parts) > 1 else doc_id


def candidate_sites(efd: str, post: str, ocr: dict[str, str]) -> dict[str, list[dict]]:
    """Every site linked the way an injected site is linked. Params only."""
    from malha.records import parse_file
    lcs = [json.loads(ln) for ln in post.splitlines() if ln.strip()]
    nums = sorted({lc["num_lcto"] for lc in lcs})
    c100 = sorted({r.fields[6] for r in parse_file(efd) if r.reg == "C100"})
    ids_by_num: dict[str, set[str]] = {}
    lctos_by_id: dict[str, set[str]] = {}
    for lc in lcs:
        ids = {lc.get("doc_id")} | {ln.get("num_arq") for ln in lc["lines"]}
        for di in ids:
            if di:
                ids_by_num.setdefault(_num(di), set()).add(di)
                lctos_by_id.setdefault(di, set()).add(lc["num_lcto"])
    out: dict[str, list[dict]] = {}
    for cls in ("transitoria_parking", "expense_personal_mixed"):
        out[cls] = [{"num_lcto": n} for n in nums]
    for cls in ("cutoff_violation", "pis_cofins_ineligible_credit"):
        out[cls] = [{"num_doc": n, "doc_id": di}
                    for n in c100 for di in sorted(ids_by_num.get(n, ()))]
    scans = sorted(ocr)
    for cls in ("scan_cutoff_delivery", "scan_value_alteration",
                "scan_ineligible_credit_desc"):
        out[cls] = [{"num_doc": _num(s), "scan_id": s} for s in scans]
    out["scan_personal_expense"] = [
        {"num_lcto": n, "scan_id": s}
        for s in scans
        for n in sorted(lctos_by_id.get("-".join(s.split("-")[:2]), ()))]
    return out


def converse_world(efd: str, post: str, ocr: dict[str, str], defects: list[dict],
                   profile: str, classes: tuple[str, ...] = SITED) -> dict:
    """Part A for one world: per sited class, the sites where the frozen check holds."""
    cands = candidate_sites(efd, post, ocr)
    out = {}
    for cls in classes:
        injected = sorted({site_of(cls, d["params"]) for d in defects
                           if d["defect_class"] == cls})
        cand_sites = sorted({site_of(cls, p) for p in cands[cls]})
        satisfied = sorted({site_of(cls, p) for p in cands[cls]
                            if frozen_check(cls, p, efd, post, ocr, profile)})
        inj_ok = sorted({site_of(cls, d["params"]) for d in defects
                         if d["defect_class"] == cls
                         and frozen_check(cls, d["params"], efd, post, ocr, profile)})
        out[cls] = {
            "sites_examined": len(cand_sites),
            "injected": len(injected),
            "injected_inside_candidate_set": len(set(injected) & set(cand_sites)),
            "injected_recomputed_at_its_site": len(inj_ok),
            "satisfied": len(satisfied),
            "satisfied_and_injected": len(set(satisfied) & set(injected)),
            "satisfied_not_injected": [list(s) for s in satisfied if s not in set(injected)],
        }
    return out


# ---------------------------------------------------------------------------
# part B: the engine classes, the gate's matching rule in both directions
# ---------------------------------------------------------------------------

def match_kind(defect: dict, finding: dict) -> str | None:
    """`oracle.agreement`'s anchor rule for one (defect, finding) pair."""
    if finding.get("defect_class") != defect["defect_class"]:
        return None
    for a in defect.get("anchors", []):
        if finding.get("record") == a["record"]:
            if not a.get("key"):
                return "record_type_only_anchor_has_no_key"
            if finding.get("key") == a["key"]:
                return "record_and_key"
        elif a.get("key") and finding.get("key") == a["key"]:
            return "key_at_another_record"
    return None


def engine_world(findings: list[dict], defects: list[dict]) -> dict:
    eng = [d for d in defects if d["defect_class"] not in SITED]
    injected_classes = {d["defect_class"] for d in defects}
    per_defect = []
    for d in eng:
        kind = None
        for f in findings:
            kind = match_kind(d, f)
            if kind:
                break
        per_defect.append({"defect_class": d["defect_class"],
                           "match": kind or "not_recovered"})
    extra = []
    for f in findings:
        cls = f.get("defect_class")
        if cls is None:
            extra.append({"rule_id": f["rule_id"], "defect_class": None,
                          "kind": "rule_maps_to_no_class"})
        elif not any(match_kind(d, f) for d in eng):
            extra.append({"rule_id": f["rule_id"], "defect_class": cls,
                          "kind": ("class_injected_other_site" if cls in injected_classes
                                   else "class_not_injected_in_world")})
    return {"findings": len(findings), "per_defect": per_defect, "extra": extra}


# ---------------------------------------------------------------------------
# one seed: hash check, parts A and B once, part C per noise level
# ---------------------------------------------------------------------------

def _ocr(d: Path) -> dict[str, str]:
    return {p.stem: json.loads(p.read_text()).get("full_text", "")
            for p in sorted(d.glob("*.json"))} if d.is_dir() else {}


def _visible_check(cls: str, params: dict, efd: str, post: str, ocr: dict[str, str],
                   profile: str) -> str:
    """The frozen check on OCR text it was not written for. It can raise there
    (an amount it cannot parse); that is counted, not hidden and not repaired."""
    try:
        return "holds" if frozen_check(cls, params, efd, post, ocr, profile) else "no"
    except ArithmeticError:
        return "raised"


def seed_job(job: tuple) -> dict:
    pool, slice_name, seed, hashes = job
    from malha.forge.generator import world_hash
    from malha.oracle.oracle import agreement, recompute
    row: dict = {"slice": slice_name, "seed": seed, "noise": {}}
    input_hashes = {}
    transcripts = {}
    for noise in NOISES:
        w = Path(pool) / slice_name / noise / f"seed{seed}"
        want = hashes.get(f"{noise}/seed{seed}")
        if not w.is_dir() or want is None:
            row["noise"][noise] = {"present": False}
            continue
        got = world_hash(w)
        if got != want:
            raise SystemExit(f"{w}: world hash {got[:16]} is not the committed {want[:16]}")
        man = json.loads((w / "world.json").read_text())
        profile = man.get("lexical_profile", "overt")
        efd = (w / "efd_contrib.txt").read_text()
        post = (w / "postings.jsonl").read_text()
        defects = json.loads((w / "defects.json").read_text())
        perfect = _ocr(w / "truth" / "ocr_perfect")
        visible = _ocr(w / "docs" / "ocr")
        input_hashes[noise] = _sha("".join(
            _sha((w / n).read_bytes()) for n in ORACLE_INPUTS).encode()
            + json.dumps(defects, sort_keys=True).encode())
        transcripts[noise] = _sha(json.dumps(perfect, sort_keys=True).encode())
        scan = {}
        for cls in SCAN_SITED:
            ds = [d for d in defects if d["defect_class"] == cls]
            vis = [_visible_check(cls, d["params"], efd, post, visible, profile) for d in ds]
            scan[cls] = {
                "injected": len(ds),
                "from_truth_transcript": sum(
                    frozen_check(cls, d["params"], efd, post, perfect, profile) for d in ds),
                "from_agent_visible_ocr": sum(v == "holds" for v in vis),
                "check_raised_on_agent_visible_ocr": sum(v == "raised" for v in vis),
            }
        row["noise"][noise] = {"present": True, "hash_ok": True,
                               "ocr_backend": ", ".join(man.get("ocr_backend_used") or []),
                               "visible_equals_truth_transcript": visible == perfect,
                               "scan": scan,
                               # the lossless transcript's line order follows the page
                               # layout of each noise level, so the scan classes are
                               # asked again at every level
                               "converse": converse_world(efd, post, perfect, defects,
                                                          profile, SCAN_SITED)}
        if "converse" not in row:      # filings, ledger and defect list: once per seed
            findings = recompute((w / "ecd.txt").read_text(), efd, post)
            gate = agreement(defects, findings, efd, post, perfect, lexical_profile=profile)
            row["profile"] = profile
            row["measured_on"] = noise
            row["gate"] = {"total": gate["total"], "found": gate["found"],
                           "missed": sorted(p["defect_class"] for p in gate["per_defect"]
                                            if not p["found"])}
            row["converse"] = converse_world(efd, post, perfect, defects, profile,
                                             BOOK_SITED)
            row["engine"] = engine_world(findings, defects)
    row["book_inputs_identical_across_noise"] = len(set(input_hashes.values())) <= 1
    row["truth_transcripts_identical_across_noise"] = len(set(transcripts.values())) <= 1
    row["noise_levels_present"] = sorted(input_hashes)
    return row


# ---------------------------------------------------------------------------
# aggregate
# ---------------------------------------------------------------------------

def aggregate(rows: list[dict]) -> dict:
    out: dict = {}
    for sl in SLICES:
        rs = sorted((r for r in rows if r["slice"] == sl), key=lambda r: r["seed"])
        if not rs:
            continue

        def _sum(cells: list[tuple[int, dict]]) -> dict:
            c = {k: sum(v[k] for _, v in cells) for k in CONVERSE_KEYS}
            c["satisfied_not_injected"] = sum(len(v["satisfied_not_injected"]) for _, v in cells)
            c["sites_satisfied_not_injected"] = [
                {"seed": seed, "site": site}
                for seed, v in cells for site in v["satisfied_not_injected"]]
            return c

        conv = []
        for cls in BOOK_SITED:
            conv.append({"defect_class": cls, "noise": "any",
                         **_sum([(r["seed"], r["converse"][cls]) for r in rs])})
        for cls in SCAN_SITED:
            for noise in NOISES:
                cells = [(r["seed"], r["noise"][noise]["converse"][cls]) for r in rs
                         if r["noise"].get(noise, {}).get("present")]
                if cells:
                    conv.append({"defect_class": cls, "noise": noise, **_sum(cells)})
        match = Counter()
        extra = Counter()
        worlds_extra = set()
        for r in rs:
            for p in r["engine"]["per_defect"]:
                match[(p["defect_class"], p["match"])] += 1
            for e in r["engine"]["extra"]:
                extra[(e["kind"], e["defect_class"] or "", e["rule_id"])] += 1
                worlds_extra.add(r["seed"])
        scan = {}
        for noise in NOISES:
            present = [r for r in rs if r["noise"].get(noise, {}).get("present")]
            if not present:
                continue
            per = {}
            for cls in SCAN_SITED:
                per[cls] = {k: sum(r["noise"][noise]["scan"][cls][k] for r in present)
                            for k in SURFACE_KEYS}
            scan[noise] = {
                "worlds": len(present),
                "ocr_backends": sorted({str(r["noise"][noise]["ocr_backend"]) for r in present}),
                "worlds_where_visible_ocr_is_the_truth_transcript": sum(
                    r["noise"][noise]["visible_equals_truth_transcript"] for r in present),
                "classes": per,
                "total": {k: sum(v[k] for v in per.values()) for k in SURFACE_KEYS}}
        gate_file = GATES / f"oracle_gate_{sl}.json"
        committed = json.loads(gate_file.read_text()) if gate_file.exists() else {}
        committed_clean = committed.get("clean", {})
        total = sum(r["gate"]["total"] for r in rs)
        found = sum(r["gate"]["found"] for r in rs)
        out[sl] = {
            "worlds": len(rs),
            "seeds": [rs[0]["seed"], rs[-1]["seed"]],
            "lexical_profiles": sorted({r["profile"] for r in rs}),
            "worlds_hash_verified": sum(
                1 for r in rs for n in NOISES if r["noise"].get(n, {}).get("hash_ok")),
            "seeds_whose_filings_ledger_and_defect_list_are_identical_across_noise": sum(
                r["book_inputs_identical_across_noise"] for r in rs),
            "seeds_whose_truth_transcripts_are_identical_across_noise": sum(
                r["truth_transcripts_identical_across_noise"] for r in rs),
            "registered_gate_reproduced": {
                "defects_total": total, "defects_found": found,
                "missed_classes": dict(sorted(Counter(
                    c for r in rs for c in r["gate"]["missed"]).items())),
                "committed_file": str(gate_file.relative_to(REPO)),
                "committed_total": committed_clean.get("defects_total"),
                "committed_found": committed_clean.get("defects_found"),
                "equals_committed": (total == committed_clean.get("defects_total")
                                     and found == committed_clean.get("defects_found")),
            },
            "converse": conv,
            "converse_total": {k: sum(v[k] for v in conv)
                               for k in (*CONVERSE_KEYS, "satisfied_not_injected")},
            "engine": {
                "findings": sum(r["engine"]["findings"] for r in rs),
                "injected_engine_defects": sum(len(r["engine"]["per_defect"]) for r in rs),
                "match_kinds": [{"defect_class": c, "match": m, "n": n}
                                for (c, m), n in sorted(match.items())],
                "match_kind_totals": dict(sorted(Counter(
                    {m: sum(n for (_, mm), n in match.items() if mm == m)
                     for (_, m) in match}).items())),
                "findings_matching_no_injected_defect": sum(extra.values()),
                "worlds_with_such_a_finding": len(worlds_extra),
                "by_kind": dict(sorted(Counter(
                    {k: sum(n for (kk, _, _), n in extra.items() if kk == k)
                     for (k, _, _) in extra}).items())),
                "detail": [{"kind": k, "defect_class": c or None, "rule_id": rid, "n": n}
                           for (k, c, rid), n in sorted(extra.items())],
            },
            "evidence_surface": scan,
        }
    return out


def build(pool: Path, workers: int, seeds: list[int] | None = None) -> dict:
    jobs = []
    manifests = {}
    for sl in SLICES:
        mf = MANIFESTS / sl / "POOL_MANIFEST.json"
        man = json.loads(mf.read_text())
        manifests[sl] = {"file": str(mf.relative_to(REPO)), "sha256": _sha(mf.read_bytes()),
                         "gen_version": man["gen_version"],
                         "design_sha256": man["design_sha256"]}
        ss = sorted({int(k.split("seed")[1]) for k in man["world_hashes"]})
        for s in ss:
            if seeds is None or s in seeds:
                jobs.append((str(pool), sl, s, man["world_hashes"]))
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            rows = list(ex.map(seed_job, jobs))
    else:
        rows = [seed_job(j) for j in jobs]
    return {
        "schema": SCHEMA, "script": SCRIPT, "decision": DECISION,
        "status": "post hoc, not registered; changes no registered number and no gate verdict",
        "pool_manifests": manifests,
        "frozen_sources_sha256": {p: _sha((REPO / p).read_bytes()) for p in FROZEN_SOURCES},
        "noise_levels": list(NOISES),
        "slices": aggregate(rows),
    }


# ---------------------------------------------------------------------------
# render
# ---------------------------------------------------------------------------

def render(rep: dict) -> str:
    L = [
        "# The oracle gate asked in the other direction (post hoc, " + rep["decision"] + ")",
        "",
        f"Generated by `{rep['script']}` from the pool worlds, each held to the committed",
        "`POOL_MANIFEST.json` hash. Do not hand-edit. Post hoc and not registered: no registered",
        "number, gate verdict, frozen file or sealed input changes.",
        "",
        "The registered gate asks whether every injected defect is recomputable from the",
        "artifacts, at the site the injection log names. The three parts below ask what it does",
        "not. The frozen oracle is imported and called unchanged; no predicate is defined here.",
        "",
    ]
    for sl, s in rep["slices"].items():
        g = s["registered_gate_reproduced"]
        L += [
            (f"## Pool `{sl}` (seeds {s['seeds'][0]}–{s['seeds'][1]}, wording "
            f"{', '.join(s['lexical_profiles'])})"),
            "",
            (f"- Worlds: {s['worlds']}; world directories held to their committed hash: "
            f"{s['worlds_hash_verified']}."),
            (f"- Filings, ledger and defect list are byte-identical across the noise levels of a "
            f"seed in {s['seeds_whose_filings_ledger_and_defect_list_are_identical_across_noise']} "
            f"of {s['worlds']} seeds: the book classes and part B are measured once per seed."),
            (f"- The lossless transcripts are identical across the noise levels in "
            f"{s['seeds_whose_truth_transcripts_are_identical_across_noise']} of {s['worlds']} "
            "seeds (their line order follows the page layout of each level): the scan classes "
            "are asked at every level."),
            f"- Registered gate reproduced: {g['defects_found']} of {g['defects_total']} injected "
            f"defects recomputed (committed `{g['committed_file']}`: {g['committed_found']} of "
            f"{g['committed_total']}; equal: {'yes' if g['equals_committed'] else 'NO'})"
            + (f"; missed: {', '.join(f'{c} x{n}' for c, n in g['missed_classes'].items())}."
               if g["missed_classes"] else "."),
            "",
            "### A. Converse of the sited checks",
            "",
            "A site is every place linked the way an injected site is linked. \"Holds\" is the",
            "frozen check returning a finding there. The last column is the count the gate cannot",
            "see: sites where the oracle's own predicate holds and the answer key has no defect.",
            "",
            ("| class | noise | sites examined | injected | injected inside the examined set | "
            "injected, holds at its site | holds anywhere | holds, not injected |"),
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
        for v in s["converse"]:
            L.append(f"| `{v['defect_class']}` | {v['noise']} | {v['sites_examined']} | "
                     f"{v['injected']} | "
                     f"{v['injected_inside_candidate_set']} | "
                     f"{v['injected_recomputed_at_its_site']} | {v['satisfied']} | "
                     f"{v['satisfied_not_injected']} |")
        t = s["converse_total"]
        L.append(f"| **all rows** | | {t['sites_examined']} | {t['injected']} | "
                 f"{t['injected_inside_candidate_set']} | "
                 f"{t['injected_recomputed_at_its_site']} | {t['satisfied']} | "
                 f"{t['satisfied_not_injected']} |")
        L.append("")
        extras = [(v["defect_class"], v["noise"], e) for v in s["converse"]
                  for e in v["sites_satisfied_not_injected"]]
        if extras:
            L.append("Sites where the check holds and nothing was injected:")
            L.append("")
            for cls, noise, e in extras:
                L.append(f"- seed {e['seed']}, noise {noise}, `{cls}`, site "
                         f"{' / '.join(e['site'])}")
        else:
            L.append("No site outside the injection log satisfies a frozen sited check.")
        e = s["engine"]
        L += [
            "",
            "### B. Engine classes: how the gate matched, and what it did not look at",
            "",
            (f"The frozen engine emits {e['findings']} findings over the pool; "
            f"{e['injected_engine_defects']} injected defects are of the engine classes."),
            "",
            "| how an injected defect was matched | defects |",
            "|---|---:|",
        ]
        for m, n in e["match_kind_totals"].items():
            L.append(f"| {m.replace('_', ' ')} | {n} |")
        L += [
            "",
            "| class | match | defects |",
            "|---|---|---:|",
        ]
        for r in e["match_kinds"]:
            L.append(f"| `{r['defect_class']}` | {r['match'].replace('_', ' ')} | {r['n']} |")
        L += [
            "",
            (f"Engine findings that match no injected defect under the gate's own rule: "
            f"{e['findings_matching_no_injected_defect']}, in "
            f"{e['worlds_with_such_a_finding']} of {s['worlds']} worlds. The gate does not "
            "count them."),
            "",
        ]
        if e["detail"]:
            L += ["| kind | class the rule maps to | rule | findings |", "|---|---|---|---:|"]
            for r in e["detail"]:
                cls = f"`{r['defect_class']}`" if r["defect_class"] else "none"
                L.append(f"| {r['kind'].replace('_', ' ')} | {cls} | `{r['rule_id']}` | {r['n']} |")
            L.append("")
        L += [
            "### C. Evidence surface of the scan classes",
            "",
            "The same sited check, on the lossless transcript under `truth/` (what the gate reads)",
            "and on the OCR text the world gives an arm under `docs/ocr`.",
            "",
            ("| noise | worlds | OCR backend of `docs/ocr` | worlds where it equals the lossless "
            "transcript | class | injected | recomputed from `truth/` | recomputed from "
            "`docs/ocr` | check raised on `docs/ocr` |"),
            "|---|---:|---|---:|---|---:|---:|---:|---:|",
        ]
        for noise, v in s["evidence_surface"].items():
            for cls, c in list(v["classes"].items()) + [("**all four**", v["total"])]:
                name = cls if cls.startswith("**") else f"`{cls}`"
                L.append(f"| {noise} | {v['worlds']} | {', '.join(v['ocr_backends'])} | "
                         f"{v['worlds_where_visible_ocr_is_the_truth_transcript']} | {name} | "
                         f"{c['injected']} | {c['from_truth_transcript']} | "
                         f"{c['from_agent_visible_ocr']} | "
                         f"{c['check_raised_on_agent_visible_ocr']} |")
        L.append("")
    L += [
        "## How to read it",
        "",
        "- Part A is a statement about the oracle's own predicates on these worlds. A zero in",
        "  the last column means the answer key is complete with respect to them: no arm can be",
        "  charged a false positive for reporting something the oracle itself would certify.",
        "  It does not mean the worlds hold no other error, and it cannot see a defect the",
        "  oracle has no predicate for.",
        "- Part B's unmatched findings are claims an engine arm makes about a class or a site",
        "  the injection log does not hold. The scorer prices them in every arm that starts",
        "  from the engine; the gate verdict does not depend on them.",
        "- Part C is not an arm. A pixel arm reads the image, and the floors use their own",
        "  rules. It says on which text the 100% the gate asks for is asserted. \"Raised\" is the",
        "  frozen check failing on an amount it cannot parse in that text: the predicate is",
        "  not defined there, which is a different thing from the evidence being absent.",
        "  A check that holds on recognised text can also hold because a digit was misread;",
        "  the column counts where the predicate returns a finding, not why.",
        "- Frozen sources read, by SHA-256: "
        + "; ".join(f"`{p}` {h[:12]}" for p, h in rep["frozen_sources_sha256"].items()) + ".",
        "",
    ]
    return "\n".join(L)


def dump(rep: dict) -> str:
    return json.dumps(rep, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", nargs="?", choices=["run"], help="write the artifact (needs --pool)")
    ap.add_argument("--pool", help="directory holding <slice>/<noise>/seed<N> worlds")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--print-seeds", type=int, nargs="+", metavar="SEED",
                    help="debugging: print the summary for these seeds and write nothing")
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail if a committed output differs")
    a = ap.parse_args(argv)
    if a.check:
        if not OUT.exists() or not SUMMARY.exists():
            print("missing: " + str(OUT_DIR.relative_to(REPO)))
            return 1
        rep = json.loads(OUT.read_text())
        stale = []
        if SUMMARY.read_text() != render(rep):
            stale.append(str(SUMMARY.relative_to(REPO)))
        now = {p: _sha((REPO / p).read_bytes()) for p in FROZEN_SOURCES}
        if now != rep["frozen_sources_sha256"]:
            stale.append("frozen source hashes")
        for m in rep["pool_manifests"].values():
            if _sha((REPO / m["file"]).read_bytes()) != m["sha256"]:
                stale.append(m["file"])
        if a.pool and dump(build(Path(a.pool), a.workers)) != OUT.read_text():
            stale.append(str(OUT.relative_to(REPO)))
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc oracle converse: committed outputs are current"
              + (" (report recomputed from the pool)" if a.pool else
                 " (summary, source hashes and manifests; pool not read)"))
        return 0
    if a.print_seeds and a.pool:
        print(render(build(Path(a.pool), a.workers, seeds=a.print_seeds)))
        return 0
    if a.cmd != "run" or not a.pool:
        ap.error("`run --pool <dir>` or `--check`")
    rep = build(Path(a.pool), a.workers)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT.write_text(dump(rep))
    SUMMARY.write_text(render(rep))
    print(f"wrote {OUT.relative_to(REPO)}\nwrote {SUMMARY.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
