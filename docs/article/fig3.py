"""Fig 3 — failure-mode geometry: episode-loss heatmaps, 30 worlds x k=3,
hydrogen vs deepseek. Academic standards: restrained sequential color,
183mm print width, vector PDF + 300dpi PNG."""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from decimal import Decimal

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 8, "axes.linewidth": 0.6, "xtick.major.width": 0.6,
    "ytick.major.width": 0.6, "pdf.fonttype": 42,
})

def load(report, arm):
    rep = json.load(open(report))
    data = {}
    for row in rep["rows"]:
        if row["arm"] != arm:
            continue
        seed = int(row["world_id"].rsplit("-", 1)[-1])
        data[seed] = [float(Decimal(x)) for x in row["episode_losses"]]
    return data

h = load("results/rollout_c2_h2_k3_30.json", "gemini-hydrogen")
d = load("results/rollout_c2_ds_k3_30_merged.json", "deepseek")
seeds = sorted(set(h) & set(d))
# order worlds by hydrogen mean loss so bands are visible
seeds.sort(key=lambda s: sum(h[s]) / 3)

MM = 1 / 25.4
fig, axes = plt.subplots(1, 2, figsize=(183 * MM, 100 * MM), sharey=True)
vmax = 60000
for ax, data, title in [(axes[0], h, "gemini-4-hydrogen"), (axes[1], d, "deepseek-v4-pro")]:
    M = np.array([[data[s][ep] for ep in range(3)] for s in seeds])
    ax.imshow(np.log10(M + 1), aspect="auto", cmap="Reds", vmin=0, vmax=np.log10(vmax),
              interpolation="nearest")
    ax.set_title(title, fontsize=8, pad=4)
    ax.set_xlabel("episode", fontsize=7)
    ax.set_xticks(range(3))
    ax.set_xticklabels(["1", "2", "3"], fontsize=7)
    ax.set_yticks(range(0, 30, 5))
    ax.set_yticklabels([str(i + 1) for i in range(0, 30, 5)], fontsize=6)
    for spine in ax.spines.values():
        spine.set_visible(False)
axes[0].set_ylabel("world (sorted by hydrogen mean loss)", fontsize=7)
sm = plt.cm.ScalarMappable(cmap="Reds", norm=plt.Normalize(0, np.log10(vmax)))
cb = fig.colorbar(sm, ax=axes, fraction=0.02, pad=0.02)
cb.set_label("episode loss (log10 BRL+1)", fontsize=7)
cb.ax.tick_params(labelsize=6)
fig.align_ylabels()
fig.savefig("docs/article/fig3_failure_geometry.pdf", bbox_inches="tight")
fig.savefig("docs/article/fig3_failure_geometry.png", dpi=300, bbox_inches="tight")
print("saved")
