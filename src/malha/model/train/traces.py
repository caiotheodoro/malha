"""SFT trace curation — two free sources of gold demonstrations.

1. `rules_trace`: the scripted malha_rules arm replays a perfect policy on
   engine-detectable defects — mechanically gold, zero cost, one per world.
2. `trajectory_to_messages`: converts a recorded ApiArm trajectory into
   chat-format messages; the caller keeps only zero-loss episodes, which
   are the substantive-class gold slice (a whiffed episode is worthless
   data — it teaches "submit clean").

Traces are OpenAI messages-format so SFT on any chat template survives the
templating boundary.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from ...env.env import AuditoriaEnv
from ...env.schema import Action
from ..api import SYSTEM


def _brief(env: AuditoriaEnv) -> dict:
    obs = env.reset()
    return {
        "role": "user",
        "content": (f"{obs['instruction']}\n\nArquivos do conjunto:\n"
                    + "\n".join(f"- {f}" for f in obs["files"])),
    }


def _assistant_tool_call(name: str, args: dict) -> tuple[dict, str]:
    call_id = f"call_{uuid.uuid4().hex[:20]}"
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": call_id, "type": "function",
                        "function": {"name": name, "arguments": json.dumps(args)}}],
    }, call_id


def rules_trace(world_dir: str | Path) -> dict:
    """Gold policy trace: run_check(all) -> flag each engine finding -> submit."""
    from ...oracle.oracle import _class_of

    env = AuditoriaEnv(world_dir, arm="sft-trace")
    messages = [{"role": "system", "content": SYSTEM}, _brief(env)]

    msg, call_id = _assistant_tool_call("run_check", {"layer": "all"})
    messages.append(msg)
    obs = env.step(Action(kind="run_check", args={"layer": "all"}))
    messages.append({"role": "tool", "tool_call_id": call_id,
                     "content": obs.result[:4000]})

    findings = json.loads(obs.result)
    for f in findings:
        args = {
            "defect_class": _class_of(f["rule_id"]) or f["rule_id"],
            "detail": f"{f['rule_id']}: {f.get('detail', '')}",
            "citations": [{"file": f.get("file", "ecd.txt"),
                           "record": f.get("record", "?"),
                           "key": f.get("key", "")}],
        }
        msg, call_id = _assistant_tool_call("flag_finding", args)
        messages.append(msg)
        ob = env.step(Action(kind="flag_finding", args=args))
        messages.append({"role": "tool", "tool_call_id": call_id,
                         "content": ob.result[:4000]})

    msg, call_id = _assistant_tool_call("submit", {})
    messages.append(msg)
    ob = env.step(Action(kind="submit"))
    messages.append({"role": "tool", "tool_call_id": call_id,
                     "content": ob.result[:4000]})
    return {"messages": messages, "world_id": env.manifest["world_id"],
            "source": "malha_rules", "n_flags": len(findings)}


def trajectory_to_messages(traj_path: str | Path,
                           world_dir: str | Path | None = None) -> dict | None:
    """Reconstruct chat messages from a recorded ApiArm trajectory.

    Entries alternate {"model_out"} (assistant, holds tool_call ids) and
    {"tool"/"obs"} (tool results, in tool_call order). The trajectory log
    doesn't carry the system+brief prefix — `world_dir` rebuilds it via the
    env reset, required for SFT. Returns None on a trajectory with no model
    turns."""
    entries = [json.loads(l) for l in Path(traj_path).read_text().splitlines() if l.strip()]
    messages = []
    if world_dir is not None:
        env = AuditoriaEnv(world_dir, arm="sft-trace")
        messages = [{"role": "system", "content": SYSTEM}, _brief(env)]
    pending_tools = 0
    for e in entries:
        if "model_out" in e:
            msg = dict(e["model_out"])
            msg["role"] = "assistant"
            messages.append(msg)
            pending_tools = len(msg.get("tool_calls") or [])
        elif "tool" in e and messages:
            tc = (messages[-1].get("tool_calls") or [])
            call_id = tc[len(tc) - pending_tools]["id"] if pending_tools else "call_?"
            pending_tools = max(pending_tools - 1, 0)
            messages.append({"role": "tool", "tool_call_id": call_id,
                             "content": e["obs"][:4000]})
    if not any(m["role"] == "assistant" for m in messages):
        return None
    return {"messages": messages, "source": Path(traj_path).stem}
