"""Generate Figure 5: v2.1 Noise Crossover & Multimodal Separation directly from
results/v2/analysis.json (zero transcribed numbers).

Usage: uv run python scripts/plot_v21_crossover.py
Writes: paper/figures/fig5_v21_noise_crossover.pdf (+ .png)
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt

# Matplotlib's default PDF Type 3 fonts are valid but needlessly brittle in a
# source package. Embed TrueType outlines instead; the data and layout are unchanged.
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["ps.fonttype"] = 42

ANALYSIS = Path("results/v2/analysis.json")
OUT_PDF = Path("paper/figures/fig5_v21_noise_crossover.pdf")
OUT_PNG = Path("paper/figures/fig5_v21_noise_crossover.png")
NOISES = ["clean", "mild_scan", "noisy_scan"]
X_LABELS = ["Clean scan", "Mild scan", "Noisy scan"]


def main() -> None:
    a = json.loads(ANALYSIS.read_text())
    grid = a["grid"]["neutral_r250"]

    series = [
        ("malha_rules", "malha_rules (SPED floor)", "#6b7280", "--", "s", 1.8),
        ("ocr_rules", "ocr_rules (naive Tesseract floor)", "#dc2626", "-", "o", 2.2),
        ("ocr_rules_book4", "ocr_rules_book4 (strong deterministic floor)", "#7c3aed", "-", "h", 2.5),
        ("agent_v2_ledger+deepseek-flash", "deepseek-flash (v2.0 pre-fix)", "#9ca3af", ":", "^", 1.8),
        ("agent_v2_fixed+deepseek-flash", "deepseek-flash (v2.1 fixed, text)", "#2563eb", "-", "D", 2.3),
        ("agent_v2_vlm+glm-flash", "glm-5.3-flash (v2.1 true VLM)", "#059669", "-", "P", 2.6),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0), dpi=180)

    # Panel A: Mean neutral expected loss across noise
    for arm, label, color, ls, mk, lw in series:
        xs, ys = [], []
        for i, n in enumerate(NOISES):
            cell = grid.get(f"{arm}|{n}")
            if cell and cell.get("n_worlds", 0) >= 20:
                xs.append(i)
                ys.append(cell["mean_loss"] / 1000.0)
        if xs:
            ax1.plot(xs, ys, label=label, color=color, linestyle=ls,
                     marker=mk, linewidth=lw, markersize=6.5)

    ax1.set_xticks([0, 1, 2])
    ax1.set_xticklabels(X_LABELS)
    ax1.set_ylabel("Mean expected loss (k BRL / world)")
    ax1.set_title("(a) Noise crossover: strong floor vs. v2.1 agents")
    ax1.set_ylim(0, 18.0)
    ax1.grid(True, linestyle=":", alpha=0.5)
    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=7.4, loc="lower center", ncol=2)

    # Panel B: Paired bootstrap contrasts (neutral, R$250)
    contrasts = [
        ("strong floor − vlm (clean)", "book4_minus_agent_v2_vlm+glm-flash|clean", "#7c3aed"),
        ("strong floor − vlm (mild)", "book4_minus_agent_v2_vlm+glm-flash|mild_scan", "#7c3aed"),
        ("strong floor − vlm (noisy)", "book4_minus_agent_v2_vlm+glm-flash|noisy_scan", "#7c3aed"),
        ("H1 v2.0: rules − ds (clean)", "rules_minus_agent_v2_ledger+deepseek-flash|clean", "#9ca3af"),
        ("H1 v2.1: rules − ds (clean)", "rules_minus_agent_v2_fixed+deepseek-flash|clean", "#2563eb"),
        ("H1 v2.1: rules − vlm (noisy)", "rules_minus_agent_v2_vlm+glm-flash|noisy_scan", "#059669"),
        ("H3 v2.0: ocr − ds (noisy)", "ocr_minus_agent_v2_ledger+deepseek-flash|noisy_scan", "#9ca3af"),
        ("H3 v2.1: ocr − ds (noisy)", "ocr_minus_agent_v2_fixed+deepseek-flash|noisy_scan", "#2563eb"),
        ("H3 v2.1: ocr − vlm (noisy)", "ocr_minus_agent_v2_vlm+glm-flash|noisy_scan", "#059669"),
    ]
    labels, pts, lo_err, hi_err, colors = [], [], [], [], []
    for lbl, key, col in contrasts:
        bt = a["contrasts"].get(key)
        if not bt:
            continue
        pt = bt["point"] / 1000.0
        lo = bt["ci95"][0] / 1000.0
        hi = bt["ci95"][1] / 1000.0
        labels.append(lbl)
        pts.append(pt)
        lo_err.append(pt - lo)
        hi_err.append(hi - pt)
        colors.append(col)

    y_pos = list(range(len(labels)))[::-1]
    ax2.axvline(0.0, color="#111827", linewidth=1.0, linestyle="--")
    for y, pt, le, he, col in zip(y_pos, pts, lo_err, hi_err, colors):
        ax2.errorbar(pt, y, xerr=[[le], [he]], fmt="o", color=col,
                     ecolor=col, elinewidth=2.0, capsize=4, markersize=6)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(labels, fontsize=8.0)
    ax2.set_xlabel(r"$\Delta$EL (k BRL / world; positive = agent better)")
    ax2.set_title("(b) Paired bootstrap 95% CIs (n=30 worlds)")
    ax2.grid(True, axis="x", linestyle=":", alpha=0.5)

    plt.tight_layout(rect=[0, 0.13, 1, 1])
    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PDF, bbox_inches="tight")
    fig.savefig(OUT_PNG, bbox_inches="tight")
    print(f"wrote {OUT_PDF} and {OUT_PNG}")


if __name__ == "__main__":
    main()
