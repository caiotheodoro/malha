"""malha CLI: gen / check / oracle / eval commands."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

import typer

app = typer.Typer(help="malha — SPED-native RLVR environment for accounting agents")


@app.command()
def generate(seed: int = typer.Option(...), out: Path = typer.Option(...),
             year: int = 2025, months: int = 12,
             defects: str | None = None):
    """Generate one world (deterministic under seed)."""
    from .forge.generator import build_world, emit, world_hash
    classes = defects.split(",") if defects else None
    world = build_world(seed=seed, year=year, months=months, defect_classes=classes)
    paths = emit(world, out)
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
    gate = agreement(defects, findings)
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
    receita = Decimal(str(truth.get("receita_bruta", "0")))
    rows = [evaluate_world(w, defects, receita, a.strip(), seed, profile)
            for a in arms.split(",")]
    print(json.dumps(rows, indent=1))


def main():
    app()


if __name__ == "__main__":
    main()
