"""malha CLI: gen / check / oracle / eval commands."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(help="malha — SPED-native RLVR environment for accounting agents")


@app.command()
def generate(seed: Annotated[int, typer.Option()], out: Annotated[Path, typer.Option()],
             year: int = 2025, months: int = 12,
             defects: str | None = None, scan_noise: str = "clean",
             ocr_backend: str = "perfect"):
    """Generate one world (deterministic under seed)."""
    from .forge.generator import build_world, emit, world_hash
    classes = defects.split(",") if defects else None
    world = build_world(seed=seed, year=year, months=months, defect_classes=classes)
    paths = emit(world, out, scan_noise=scan_noise, ocr_backend=ocr_backend)
    print(json.dumps({"world_id": world["world_id"], "signature": world["signature"],
                      "hash": world_hash(out), "defects": [d["defect_class"] for d in world["defects"]],
                      "files": [str(p) for p in paths.values()]}))


@app.command()
def verify(world_dir: Path):
    """Run L1+L2+L3 on a world dir; prints findings JSON."""
    from .oracle.oracle import recompute
    w = Path(world_dir)
    findings = recompute((w / "ecd.txt").read_text(),
                         (w / "efd_contrib.txt").read_text(),
                         (w / "postings.jsonl").read_text())
    print(json.dumps({"n_findings": len(findings), "findings": findings}, default=str, indent=1))


@app.command()
def oracle(world_dir: Path):
    """Oracle gate: engine findings vs defects.json — must agree 100%."""
    from .oracle.oracle import agreement, recompute
    w = Path(world_dir)
    findings = recompute((w / "ecd.txt").read_text(),
                         (w / "efd_contrib.txt").read_text(),
                         (w / "postings.jsonl").read_text())
    defects = json.loads((w / "defects.json").read_text())
    ocr_texts = {}
    ocr_dir = w / "truth" / "ocr_perfect"
    if not ocr_dir.is_dir():
        ocr_dir = w / "docs" / "ocr"
    if ocr_dir.is_dir():
        for jp in sorted(ocr_dir.glob("*.json")):
            ocr_texts[jp.stem] = json.loads(jp.read_text()).get("full_text", "")
    profile = json.loads((w / "world.json").read_text()).get("lexical_profile", "overt")
    gate = agreement(defects, findings,
                     (w / "efd_contrib.txt").read_text(),
                     (w / "postings.jsonl").read_text(), ocr_texts,
                     lexical_profile=profile)
    print(json.dumps(gate, default=str, indent=1))
    sys.exit(0 if gate["agreement"] == 1.0 else 1)


@app.command()
def eval(world_dir: Path, arms: str = "file_as_is,flag_everything,stratified_random,malha_rules",
         profile: str = "neutral", seed: int = 0):
    """Score scripted arms on one world."""
    from .eval.arms import evaluate_world
    w = Path(world_dir)
    defects = json.loads((w / "defects.json").read_text())
    truth = json.loads((w / "truth" / "company.json").read_text())
    receita = Decimal(str(truth.get("receita_bruta_periodo", truth.get("receita_bruta", "0"))))
    rows = [evaluate_world(w, defects, receita, a.strip(), seed, profile)
            for a in arms.split(",")]
    print(json.dumps(rows, indent=1))


@app.command()
def rollout(seeds: str = "42", arms: str = "malha_rules,gemini-2.5-flash",
            out: Path = Path("results/rollout.json"), profile: str = "neutral",
            year: int = 2025, defects: str | None = None, episodes: int = 1):
    """Generate a world pool and run arms across it; writes priced table +
    paired bootstrap intervals."""
    import json as _json

    from .eval.runner import generate_pool, paired_bootstrap, run_arms
    seed_list = [int(s) for s in seeds.split(",")]
    classes = defects.split(",") if defects else None
    pool_root = out.parent / "generated"
    dirs = generate_pool(seed_list, pool_root, year, classes)
    defects_by = {d.name: _json.loads((d / "defects.json").read_text()) for d in dirs}
    receita_by = {d.name: Decimal(str(_json.loads((d / "truth" / "company.json").read_text())
                                     ["receita_bruta_periodo"])) for d in dirs}
    arm_list = [a.strip() for a in arms.split(",")]
    rows = run_arms(dirs, defects_by, receita_by, arm_list,
                    profile=profile, traj_root=out.parent / "trajectories",
                    episodes=episodes)
    intervals = {}
    for arm in arm_list:
        if arm != "file_as_is":
            intervals[f"{arm}_vs_file_as_is"] = paired_bootstrap(rows, arm, "file_as_is")
    report = {"seeds": seed_list, "arms": arm_list, "profile": profile,
              "rows": rows, "intervals": intervals}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_json.dumps(report, indent=1))
    print(_json.dumps({"rows": len(rows), "out": str(out), "intervals": intervals}, indent=1))


def main():
    app()


if __name__ == "__main__":
    main()
