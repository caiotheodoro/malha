"""Stage 1 behavioral gate (pre-reg §8): after SFT, the checkpoint must emit
well-formed tool calls AND at least one flag_finding on 3 probe worlds.
A checkpoint that only learned opening loops is not evaluated further.

  uv run python training/mlx_gate_probe.py [--adapter training/mlx_adapter]

Probe worlds: training seeds 301-303 (disjoint from locked 501-530).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, "src")

from malha.env.env import AuditoriaEnvV2
from malha.env.schema import Action
from malha.model.api import SYSTEM_V2

TOOL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)


def probe(seed: int, adapter: str, max_turns: int = 25) -> dict:
    from mlx_lm import load
    from mlx_lm.generate import generate

    model, tok = load("mlx-community/Qwen3-8B-4bit", adapter_path=adapter)
    env = AuditoriaEnvV2(f"results/v2/train_pool/seed{seed}",
                         arm="mlx-sft-probe", enforce_ledger=True)
    obs = env.reset()
    brief = (f"{obs['instruction']}\n\n"
             f"Esquema SQL (colunas-chave):\n{obs.get('schema', '')}")
    messages = [{"role": "system", "content": SYSTEM_V2},
                {"role": "user", "content": brief}]
    wellformed = flags = turns = 0
    for _ in range(max_turns):
        prompt = tok.apply_chat_template(messages, tokenize=False,
                                         add_generation_prompt=True)
        out = generate(model, tok, prompt=prompt, max_tokens=700, verbose=False)
        turns += 1
        # qwen3 chat template pre-fills <tool_call>; completions often start with bare JSON.
        m = TOOL_RE.search("<tool_call>" + out)
        if not m:
            messages.append({"role": "assistant", "content": out})
            continue
        wellformed += 1
        try:
            call = json.loads(m.group(1))
        except json.JSONDecodeError:
            messages.append({"role": "assistant", "content": out})
            continue
        name, args = call.get("name", ""), call.get("arguments", {})
        ob = env.step(Action(kind=name, args=args))
        messages.append({"role": "assistant", "content": out})
        messages.append({"role": "tool", "content": ob.result[:2000]})
        if name == "flag_finding":
            flags += 1
        if env.done:
            break
    if not env.done:
        env.step(Action(kind="submit"))
    res = env.result().model_dump()
    return {"seed": seed, "turns": turns, "wellformed": wellformed,
            "flags": flags, "findings": len(res["findings"]),
            "n_rejected": res.get("n_rejected", 0)}


def main() -> None:
    adapter = "training/mlx_adapter"
    if "--adapter" in sys.argv:
        adapter = sys.argv[sys.argv.index("--adapter") + 1]
    results = [probe(s, adapter) for s in (301, 302, 303)]
    for r in results:
        print(f"seed{r['seed']}: {r['wellformed']} wellformed, {r['flags']} flag attempts, "
              f"{r['findings']} findings, {r['n_rejected']} rejected in {r['turns']} turns")
    total_wf = sum(r["wellformed"] for r in results)
    total_flags = sum(r["flags"] for r in results)
    # D031: flags required on EACH probe world, not aggregate — the first
    # checkpoint passed the aggregate test while instant-submitting on 2/3
    flags_each = all(r["flags"] >= 1 for r in results)
    gate = total_wf >= 5 and total_flags >= 1 and flags_each
    print(f"GATE {'PASS' if gate else 'FAIL'}: {total_wf} wellformed calls, {total_flags} flags")
    Path("training/gate_probe_report.json").write_text(json.dumps(
        {"results": results, "gate": "pass" if gate else "fail"}, indent=2))


if __name__ == "__main__":
    main()
