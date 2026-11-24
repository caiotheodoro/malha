"""`auditoria` environment — in-process reference implementation.

The HTTP server wrapper (OpenEnv-style reset/step/state) is a thin layer over
this class, added when the farm needs it; the episode semantics live here.
"""

from __future__ import annotations

import json
import os
import random
from pathlib import Path

from .schema import Action, EpisodeResult, Finding, Observation

TOOL_BUDGET = int(os.environ.get("MALHA_TOOL_BUDGET", "60"))


class AuditoriaEnv:
    def __init__(self, world_dir: str | Path, arm: str = "manual"):
        self.dir = Path(world_dir)
        self.arm = arm
        self.manifest = json.loads((self.dir / "world.json").read_text())
        self.findings: list[Finding] = []
        self.n_calls = 0
        self.done = False

    # ---- file access (agent-visible surface only) ----
    def _visible_files(self) -> list[str]:
        return sorted(
            p.relative_to(self.dir).as_posix()
            for p in self.dir.rglob("*")
            if p.is_file() and "truth" not in p.parts and p.name != "defects.json"
        )

    def _read(self, rel: str) -> str:
        p = (self.dir / rel).resolve()
        if not str(p).startswith(str(self.dir.resolve())) or "truth" in p.parts \
                or p.name == "defects.json" or not p.is_file():
            raise PermissionError(f"{rel} is not part of the agent-visible filing set")
        return p.read_text()

    # ---- tools ----
    def reset(self) -> dict:
        return {
            "world_id": self.manifest["world_id"],
            "files": self._visible_files(),
            "task": "auditoria",
            "instruction": ("Audite o conjunto de escriturações. Produza findings com "
                            "defect_class e citations (file/record/key). Orçamento de "
                            f"{TOOL_BUDGET} chamadas de ferramenta."),
        }

    def step(self, action: Action) -> Observation:
        if self.done:
            return Observation(ok=False, result="episode is over")
        self.n_calls += 1
        if self.n_calls > TOOL_BUDGET:
            self.done = True
            return Observation(ok=False, result="tool budget exhausted; episode closed")
        try:
            if action.kind == "list_records":
                reg = action.args.get("record", "")
                out = []
                for fname in ("ecd.txt", "efd_contrib.txt"):
                    for i, ln in enumerate(self._read(fname).splitlines(), 1):
                        if ln.startswith(f"|{reg}|") if reg else ln.startswith("|"):
                            out.append(f"{fname}:{i}:{ln[:120]}")
                return Observation(ok=True, result="\n".join(out[:200]))
            if action.kind == "query_records":
                fname = action.args["file"]
                field_idx = int(action.args["field_index"])
                op, val = action.args.get("op", "eq"), action.args["value"]
                hits = []
                for i, ln in enumerate(self._read(fname).splitlines(), 1):
                    parts = ln.strip("|").split("|")
                    if parts[0] != action.args["record"]:
                        continue
                    got = parts[field_idx] if field_idx < len(parts) else ""
                    if (op == "eq" and got == val) or (op == "ne" and got != val) \
                            or (op == "contains" and val in got):
                        hits.append(f"{fname}:{i}:{ln[:200]}")
                return Observation(ok=True, result="\n".join(hits[:200]) or "no rows")
            if action.kind == "read_document":
                return Observation(ok=True, result=self._read(action.args["path"])[:4000])
            if action.kind == "run_check":
                from ..engine import invariants, layout, malha
                ecd = self._read("ecd.txt")
                efd = self._read("efd_contrib.txt")
                postings = self._read("postings.jsonl")
                layer = action.args.get("layer", "all")
                fs = []
                if layer in ("L1", "all"):
                    fs += layout.run(ecd, efd)
                if layer in ("L2", "all"):
                    fs += invariants.run(ecd)
                if layer in ("L3", "all"):
                    fs += malha.run(ecd, efd, postings)
                return Observation(ok=True, result=json.dumps(fs, default=str, indent=1))
            if action.kind == "flag_finding":
                f = Finding(**action.args)
                self.findings.append(f)
                return Observation(ok=True, result=f"finding {len(self.findings)} recorded")
            if action.kind == "submit":
                self.done = True
                return Observation(ok=True, result="submitted")
        except (PermissionError, KeyError, ValueError) as e:
            return Observation(ok=False, result=str(e))
        return Observation(ok=False, result=f"unknown action {action.kind}")

    def result(self) -> EpisodeResult:
        return EpisodeResult(world_id=self.manifest["world_id"], arm=self.arm,
                             findings=self.findings, n_tool_calls=self.n_calls,
                             submitted=self.done)


def scripted_flag_everything(env: AuditoriaEnv, taxonomy: list[str]) -> EpisodeResult:
    env.reset()
    for cls in taxonomy:
        env.step(Action(kind="flag_finding", args={
            "defect_class": cls,
            "citations": [{"file": "ecd.txt", "record": "0000", "key": ""}],
            "detail": "flag_everything floor"}))
    env.step(Action(kind="submit"))
    return env.result()


def scripted_malha_rules(env: AuditoriaEnv) -> EpisodeResult:
    """The deterministic arm: run the engine and flag every finding."""
    env.reset()
    from ..oracle.oracle import _class_of
    obs = env.step(Action(kind="run_check", args={"layer": "all"}))
    for f in json.loads(obs.result):
        env.step(Action(kind="flag_finding", args={
            "defect_class": _class_of(f["rule_id"]) or f["rule_id"],
            "citations": [{"file": f.get("file", "ecd.txt"),
                           "record": f.get("record", "?"),
                           "key": f.get("key", ""), "line": f.get("line")}],
            "detail": f"{f['rule_id']}: {f.get('detail', '')}"}))
    env.step(Action(kind="submit"))
    return env.result()


def scripted_file_as_is(env: AuditoriaEnv) -> EpisodeResult:
    env.reset()
    env.step(Action(kind="submit"))
    return env.result()


def scripted_stratified_random(env: AuditoriaEnv, taxonomy: list[str], seed: int) -> EpisodeResult:
    rng = random.Random(seed)
    env.reset()
    for cls in taxonomy:
        if rng.random() < 0.3:
            env.step(Action(kind="flag_finding", args={
                "defect_class": cls,
                "citations": [{"file": "ecd.txt", "record": "0000", "key": ""}],
                "detail": "stratified_random floor"}))
    env.step(Action(kind="submit"))
    return env.result()
