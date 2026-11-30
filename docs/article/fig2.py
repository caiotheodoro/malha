"""Fig 2 — the regime map: paired margin vs malha_rules over P(autuacao)."""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 8, "axes.linewidth": 0.6, "pdf.fonttype": 42,
})

s = json.load(open("results/loss_profile_sensitivity.json"))
profs = ["conservative", "neutral", "aggressive"]
x = [0.05, 0.15, 0.40]
series = {}
for agent, color, marker in [("gemini-hydrogen", "#2166ac", "o"), ("deepseek", "#b2182b", "s")]:
    means, lo, hi = [], [], []
    for p in profs:
        mr = s[p][agent]["malha_rules"]
        m = float(mr["mean_diff_brl"]) / 1000
        ci = [float(v) / 1000 for v in mr["ci95_brl"]]
        means.append(m); lo.append(m - ci[0]); hi.append(ci[1] - m)
    series[agent] = (means, lo, hi, color, marker)

MM = 1 / 25.4
fig, ax = plt.subplots(figsize=(89 * MM, 70 * MM))
for agent, (means, lo, hi, color, marker) in series.items():
    ax.errorbar(x, means, yerr=[lo, hi], color=color, marker=marker, markersize=3.5,
                linewidth=1.2, capsize=2, elinewidth=0.8, label=agent)
ax.axhline(0, color="black", linewidth=0.7, linestyle="--")
ax.set_xscale("log")
ax.set_xticks(x)
ax.set_xticklabels(["0.05", "0.15", "0.40"])
ax.minorticks_off()
ax.set_xlabel("P(autuação) — enforcement intensity", fontsize=7)
ax.set_ylabel("margin vs malha_rules (k BRL)", fontsize=7)
ax.tick_params(labelsize=6.5)
ax.legend(fontsize=6.5, frameon=False, loc="lower left")
for spine in ("top", "right"):
    ax.spines[spine].set_visible(False)
ax.annotate("agent better", xy=(0.16, -6), fontsize=6, color="#2166ac")
ax.annotate("rules better", xy=(0.16, 7.5), fontsize=6, color="#b2182b")
fig.savefig("docs/article/fig2_regime_map.pdf", bbox_inches="tight")
fig.savefig("docs/article/fig2_regime_map.png", dpi=300, bbox_inches="tight")
print("saved")
