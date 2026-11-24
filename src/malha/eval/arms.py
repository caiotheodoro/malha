"""Arm registry — every arm produces an EpisodeResult through the same env.
"""

from __future__ import annotations

from pathlib import Path

from ..env.env import (
    AuditoriaEnv,
    scripted_file_as_is,
    scripted_flag_everything,
    scripted_malha_rules,
    scripted_stratified_random,
)
from .scorer import score

TAXONOMY = [
    "unbalanced_entry", "coa_referencial_gap", "j100_vs_i155_break",
    "duplicate_posting", "unrecorded_nfe", "nfe_value_mismatch",
    "apuracao_vs_dre", "participant_master_break", "cutoff_violation",
    "pis_cofins_ineligible_credit", "transitoria_parking",
    "expense_personal_mixed", "layout_violation", "control_total_forgery",
    "sequence_gap",
]

SCRIPTED = {"file_as_is", "flag_everything", "stratified_random", "malha_rules",
            "direct_prompt"}


def run_arm(arm: str, world_dir: str | Path, seed: int = 0):
    env = AuditoriaEnv(world_dir, arm=arm)
    if arm == "file_as_is":
        return scripted_file_as_is(env)
    if arm == "flag_everything":
        return scripted_flag_everything(env, TAXONOMY)
    if arm == "stratified_random":
        return scripted_stratified_random(env, TAXONOMY, seed)
    if arm == "malha_rules":
        return scripted_malha_rules(env)
    if arm == "direct_prompt":
        # one-shot arm stub: uses run_check once then flags — stands in for a
        # model one-shot until model drivers land.
        return scripted_malha_rules(env)
    raise ValueError(f"arm '{arm}' not implemented (scripted: {sorted(SCRIPTED)})")


def evaluate_world(world_dir: str | Path, defects: list[dict], receita_bruta,
                   arm: str, seed: int = 0, profile: str = "neutral") -> dict:
    result = run_arm(arm, world_dir, seed)
    s = score(defects, [f.model_dump() for f in result.findings],
              receita_bruta, profile)
    return {"arm": arm, "world_id": result.world_id, "n_findings": len(result.findings),
            "n_tool_calls": result.n_tool_calls, **s}
