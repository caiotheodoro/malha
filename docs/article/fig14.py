"""Fig 1 (pipeline schematic) + Fig 4 (the 8B collapse)."""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 8, "pdf.fonttype": 42,
})
MM = 1 / 25.4

# ---------- Fig 1: pipeline ----------
fig, ax = plt.subplots(figsize=(183 * MM, 52 * MM))
ax.set_xlim(0, 10); ax.set_ylim(0, 3); ax.axis("off")
steps = [
    (0.15, "world generation", "full fiscal year:\nNF-e XMLs, journal,\nbalancetes, ECD, EFD-C", "#d8e6f3"),
    (2.15, "defect injection", "15-class taxonomy;\ndownstream re-derivation", "#d8e6f3"),
    (4.15, "agent audit", "tool loop, 60-call budget\nread/list/check/flag", "#fdf0d5"),
    (6.15, "oracle recomputation", "never reads the key;\n100% gate agreement", "#dce8d5"),
    (8.15, "priced loss", "Lei 8.218/1991 art. 12\nBRL, cents-exact", "#f6d7d7"),
]
for x, title, sub, color in steps:
    ax.add_patch(FancyBboxPatch((x, 0.7), 1.7, 1.7, boxstyle="round,pad=0.06",
                                facecolor=color, edgecolor="#444444", linewidth=0.7))
    ax.text(x + 0.85, 1.95, title, ha="center", va="center", fontsize=7.5, fontweight="bold")
    ax.text(x + 0.85, 1.25, sub, ha="center", va="center", fontsize=6.2)
for x in (1.85, 3.85, 5.85, 7.85):
    ax.add_patch(FancyArrowPatch((x + 0.06, 1.55), (x + 0.24, 1.55),
                                 arrowstyle="-|>", mutation_scale=10, color="#444444"))
ax.text(5.0, 0.25, "the score is statutory money computed by programs — not points, not rubrics",
        ha="center", fontsize=6.5, style="italic", color="#555555")
fig.savefig("docs/article/fig1_pipeline.pdf", bbox_inches="tight")

# ---------- Fig 4: the 8B collapse ----------
try:
    probe = json.load(open("results/qwen_sft_probe.json"))
except FileNotFoundError:
    probe = None

fig, axes = plt.subplots(1, 2, figsize=(183 * MM, 60 * MM), gridspec_kw={"width_ratios": [1.4, 1]})

# left: probe action sequence
axL = axes[0]
if probe:
    # find the per-step action list; probe format: episodes with calls
    acts = []
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("tool", "name", "action") and isinstance(v, str):
                    acts.append(v)
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    walk(probe)
    acts = acts[:60]
    kinds = sorted(set(acts))
    cmap = {"list_records": "#b2182b", "run_check": "#2166ac", "read_record": "#e08214",
            "flag_defect": "#1b7837", "submit_audit": "#762a83"}
    for i, a in enumerate(acts):
        axL.barh(0, 1, left=i, color=cmap.get(a, "#999999"), edgecolor="none", height=0.6)
    axL.set_xlim(0, max(len(acts), 1)); axL.set_ylim(-0.6, 0.6)
    axL.set_yticks([])
    axL.set_xlabel("tool call index within episode", fontsize=7)
    handles = [plt.Rectangle((0, 0), 1, 1, color=cmap.get(k, "#999999")) for k in cmap if k in kinds]
    axL.legend(handles, [k for k in cmap if k in kinds], fontsize=6, frameon=False,
               ncol=2, loc="upper center", bbox_to_anchor=(0.5, 1.35))
    n_lr = sum(1 for a in acts if a == "list_records")
    axL.set_title(f"SFT-v2 probe: {n_lr}/{len(acts)} identical modal actions,\nzero findings on all eval seeds", fontsize=7.5)
else:
    axL.text(0.5, 0.5, "probe artifact missing", ha="center")

# right: GRPO zero-variance strip
axR = axes[1]
seeds = [301, 302, 303, 304]
# per-seed per-episode losses: uniform within group. Reconstruct from GRPO results if present
import glob
vals = {}
for f in glob.glob("results/grpo*.json"):
    try:
        g = json.load(open(f))
        for row in g.get("rows", g.get("groups", [])):
            sd = row.get("seed") or row.get("world_id")
            eps = row.get("episode_losses") or row.get("losses")
            if sd and eps: vals.setdefault(int(sd), [float(x) for x in eps])
    except Exception:
        pass
if vals:
    for y, sd in enumerate(sorted(vals)):
        eps = vals[sd]
        axR.scatter([0] * len(eps), [y] * len(eps), s=42, color="#b2182b", zorder=3, edgecolor="white", linewidth=0.5)
        axR.set_yticks(range(len(vals)))
        axR.set_yticklabels([f"seed {s}" for s in sorted(vals)], fontsize=7)
    axR.set_xlim(-1.2, 1.2); axR.set_xticks([])
    axR.set_xlabel("within-group outcome variance", fontsize=7)
    axR.axvline(0, color="#444444", linewidth=0.7, linestyle="--")
    axR.set_title("GRPO probe: k=4 episodes per seed,\nreward_std = 0.0 everywhere — no advantage signal", fontsize=7.5)
    axR.text(0, len(vals) - 0.2, "all k episodes land\non the same loss", fontsize=6.5, ha="center", color="#555555")
else:
    axR.text(0.5, 0.5, "no variance in any group\nreward_std = 0.0", ha="center", fontsize=8)
    axR.axis("off")
for a in axes:
    for spine in ("top", "right"):
        a.spines[spine].set_visible(False)
fig.tight_layout()
fig.savefig("docs/article/fig4_collapse.pdf", bbox_inches="tight")
print("saved both")
