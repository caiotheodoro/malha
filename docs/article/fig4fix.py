import json, re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 8, "pdf.fonttype": 42,
})
MM = 1 / 25.4

probe = json.load(open("results/qwen_sft_probe.json"))
acts = []
for t in probe[:60]:
    m = re.search(r'"name":\s*"(\w+)"', t["raw"])
    a = m.group(1) if m else "other"
    rm = re.search(r'"record":\s*"(\w+)"', t["raw"])
    acts.append((a, rm.group(1) if rm else ""))

fig, axes = plt.subplots(1, 2, figsize=(183 * MM, 58 * MM), gridspec_kw={"width_ratios": [1.5, 1]})

axL = axes[0]
cmap = {"list_records": "#b2182b", "run_check": "#2166ac", "read_record": "#e08214",
        "read_document": "#e08214", "flag_defect": "#1b7837", "submit_audit": "#762a83", "other": "#999999"}
for i, (a, rec) in enumerate(acts):
    axL.barh(0, 1, left=i, color=cmap.get(a, "#999999"), edgecolor="none", height=0.6)
    if a == "list_records" and rec == "I200":
        axL.barh(0, 1, left=i, color="#b2182b", edgecolor="none", height=0.6)
axL.set_xlim(0, len(acts)); axL.set_ylim(-0.55, 0.55)
axL.set_yticks([])
axL.set_xlabel("tool-call index within episode", fontsize=7)
kinds = []
for a, _ in acts:
    if a not in kinds: kinds.append(a)
handles = [plt.Rectangle((0, 0), 1, 1, color=cmap.get(k, "#999999")) for k in kinds]
axL.legend(handles, kinds, fontsize=6, frameon=False, ncol=len(kinds),
           loc="upper center", bbox_to_anchor=(0.5, -0.22))
n_i200 = sum(1 for a, r in acts if a == "list_records" and r == "I200")
axL.set_title(f"(a) SFT-v2 probe, seed 201: {n_i200}/{len(acts)} calls are the same\n"
              f"list_records(I200) action — never reads, never flags, never submits", fontsize=7)
for spine in ("top", "right", "left"):
    axL.spines[spine].set_visible(False)

axR = axes[1]
axR.axis("off")
rows = [
    ("seeds 301–304", "hardness span incl. duplicate_posting"),
    ("k = 4 episodes/group", "GRPO group baseline"),
    ("init: base and SFT", "both collapse identically"),
    ("temperature up to 1.2", "variance does not appear"),
    ("", ""),
    ("reward_std = 0.0", "every episode in every group"),
    ("episodes_trained = 0", "no advantage signal exists"),
]
y = 1.0
axR.set_title("(b) GRPO smoke + probe: RL cannot start", fontsize=7, loc="left")
for label, val in rows:
    if label:
        axR.text(0, y, label, fontsize=6.8, fontweight="bold" if "=" in label else "normal")
        axR.text(0, y - 0.09, val, fontsize=6.2, color="#555555")
    y -= 0.19
axR.set_xlim(0, 1); axR.set_ylim(-0.3, 1.1)
fig.tight_layout()
fig.savefig("docs/article/fig4_collapse.pdf", bbox_inches="tight")
print("ok")
