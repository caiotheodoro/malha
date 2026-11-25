"""Statutory expected-loss model. Prices are law, not invented weights:
Lei 8.218/1991 art. 12 (via RFB SPED guidance + IN 2003/2021, IN 1252/2012).

  presentation   = 0.5% of receita bruta      (art. 12, I)
  incorrect/omit = 5% of the operation value, capped at 1% of receita (art. 12, II)
  P(autuação)    = judgment parameter — declared profile, never smuggled.

Profiles (CONTRACTS): conservative / neutral / aggressive differ ONLY in the
P(autuação) assumption for substantive classes; the statutory piece is fixed.
"""

from __future__ import annotations

from decimal import Decimal

D = Decimal

PRESENTATION_RATE = D("0.005")          # 0.5% receita bruta
INCORRECT_RATE = D("0.05")              # 5% op. value
INCORRECT_CAP_RATE = D("0.01")          # cap: 1% receita bruta
LATE_DAILY = D("0.0002")                # 0.02%/day, cap 1% receita
PRE_PROCEDURE_FACTOR = D("0.5")         # halved before official procedure
MULTA_AUTUACAO = D("0.75")              # multa de ofício
REWORK_COST = D("250.00")               # cost per false positive finding (BRL)

PROFILES = {
    "conservative": {"p_autuacao_substantive": D("0.05")},
    "neutral": {"p_autuacao_substantive": D("0.15")},
    "aggressive": {"p_autuacao_substantive": D("0.40")},
}

# class -> pricing basis: 'presentation' | ('operation', est_op_value_field)
# | 'substantive' (P(autuação) x [multa + tributo] on op value)
CLASS_PRICING = {
    "unbalanced_entry": "presentation",
    "coa_referencial_gap": "presentation",
    "layout_violation": "presentation",
    "control_total_forgery": "presentation",
    "participant_master_break": "presentation",
    "j100_vs_i155_break": "operation",
    "duplicate_posting": "operation",
    "unrecorded_nfe": "operation_plus_autuacao",
    "nfe_value_mismatch": "operation",
    "apuracao_vs_dre": "operation",
    "cutoff_violation": "substantive",
    "pis_cofins_ineligible_credit": "substantive",
    "transitoria_parking": "substantive",
    "expense_personal_mixed": "substantive",
    "sequence_gap": "presentation",
    "scan_personal_expense": "substantive",
    "scan_cutoff_delivery": "substantive",
    "scan_value_alteration": "operation_plus_autuacao",
    "scan_ineligible_credit_desc": "substantive",
}


def defect_exposure(defect: dict, receita_bruta: Decimal, profile: str = "neutral") -> Decimal:
    """Expected statutory exposure if this defect is missed, in BRL."""
    basis = CLASS_PRICING.get(defect["defect_class"], "presentation")
    op_value = D(defect.get("params", {}).get("vl_doc", "0"))
    if basis == "presentation":
        return (receita_bruta * PRESENTATION_RATE).quantize(D("0.01"))
    if basis == "operation":
        return min(op_value * INCORRECT_RATE, receita_bruta * INCORRECT_CAP_RATE).quantize(D("0.01"))
    if basis == "operation_plus_autuacao":
        stat = min(op_value * INCORRECT_RATE, receita_bruta * INCORRECT_CAP_RATE)
        p = PROFILES[profile]["p_autuacao_substantive"]
        return (stat + p * op_value * (D(1) + MULTA_AUTUACAO)).quantize(D("0.01"))
    # substantive
    p = PROFILES[profile]["p_autuacao_substantive"]
    return (p * op_value * (D(1) + MULTA_AUTUACAO)).quantize(D("0.01"))


def expected_loss(defects: list[dict], findings: list[dict], matched: set[int],
                  receita_bruta: Decimal, profile: str = "neutral",
                  rework_cost: Decimal | None = None,
                  n_fp: int | None = None) -> Decimal:
    """Loss = Σ exposure over MISSED defects + Σ REWORK_COST over FP findings.

    `matched` is the set of defect indices recovered by findings (from scorer).
    `n_fp` is the scorer's false-positive count (D028: redundant-but-correct
    findings excluded). When omitted — legacy callers — falls back to the
    v1 granularity count len(findings) - len(matched).
    """
    total = D(0)
    for i, d in enumerate(defects):
        if i not in matched:
            total += defect_exposure(d, receita_bruta, profile)
    if n_fp is None:
        n_fp = max(len(findings) - len(matched), 0)
    return total + (rework_cost if rework_cost is not None else REWORK_COST) * n_fp
