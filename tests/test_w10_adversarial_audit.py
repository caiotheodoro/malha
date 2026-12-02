"""Claims the wave-10 adversarial audit found no test reading (D164).

1. The paper's availability paragraph names a public Hugging Face dataset and what is
   under `corrected/` there. The committed observation of that remote
   (release/hf-v2.2/REMOTE_STATE.json) is the only file that can back it; the paragraph
   is held to it, and to the absence of an upload receipt for v2.2.
2. The sentences that say an upload happened are searched in three more first-read files.
3. README.md states the D150 split of the H5 margin without a figure; each thing it
   says is held to results/v22/posthoc_h5_counterfactual/h5_counterfactual.json.

Nothing is rebuilt and no network is used.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import release_ordering as ro

HF = REPO / "release/hf-v2.2"
REMOTE = json.loads((HF / "REMOTE_STATE.json").read_text())
# what the paragraph lists, and the test for a path under corrected/ that is one
PACKAGE = {
    "analysis tables and JSON": lambda p: p.endswith(".json"),
    "an earlier draft of this paper": lambda p: p.endswith(".pdf"),
    "the slim source/analysis snapshot": lambda p: "source-snapshot" in p,
    "compressed locked-pool": lambda p: "locked-pool" in p,
    "trajectory archives": lambda p: "trajectories" in p,
    "SHA-256 checksums": lambda p: "SHA256SUMS" in p,
}


def availability() -> str:
    tex = (REPO / "paper/malha.tex").read_text()
    body = tex[tex.index(r"\section*{Disclosures and availability}"):tex.index(r"\bibliographystyle")]
    return " ".join(body.split())


def corrected_paths(remote: dict) -> list[str]:
    return [p for p in remote["paths"] if p.startswith("corrected/")]


def package_problems(text: str, remote: dict) -> list[str]:
    bad = []
    m = re.search(r"\\url\{https://huggingface\.co/datasets/([^/}]+/[^/}]+)/tree/main/corrected\}", text)
    if not m:
        return ["the paragraph names no dataset URL ending in /tree/main/corrected"]
    if not (remote.get("observed") and remote.get("exists") and remote.get("private") is False):
        bad.append("the committed observation does not say the dataset exists and is public")
    if m.group(1) != remote.get("repo_id") or remote.get("repo_type") != "dataset":
        bad.append(f"the paragraph names {m.group(1)}, the observation {remote.get('repo_id')}")
    under = corrected_paths(remote)
    for phrase, is_one in PACKAGE.items():
        if phrase not in text:
            bad.append(f"the paragraph no longer lists: {phrase}")
        elif not any(is_one(p) for p in under):
            bad.append(f"listed and not under corrected/ in the observation: {phrase}")
    return bad


def test_the_availability_paragraph_is_what_the_committed_remote_observation_lists():
    assert package_problems(availability(), REMOTE) == []


def test_the_pdf_in_the_package_is_not_called_this_pdf():
    """The package was last changed before the paper's date line; its PDF is a draft."""
    text = availability()
    assert "this PDF" not in text
    assert "That package predates v2.2" in text and "are not yet part of it" in text
    # the same thing from the committed files: no receipt of an upload, no v2.2 path seen
    assert not (HF / "UPLOAD_RECEIPT.json").exists()
    assert not [p for p in REMOTE["paths"] if p.startswith("v2.2/")]
    plan = json.loads((HF / "UPLOAD_PLAN.json").read_text())
    assert plan["effect"]["added"] > 0 and plan["effect"]["deleted"] == 0


def test_negative_control_a_package_item_the_remote_does_not_hold_is_named():
    less = {**REMOTE, "paths": [p for p in REMOTE["paths"] if "trajectories" not in p]}
    assert package_problems(availability(), less) == [
        "listed and not under corrected/ in the observation: trajectory archives"]
    assert package_problems(availability(), {**REMOTE, "private": True})
    other = availability().replace("/malha-benchmark/", "/malha-worlds/")
    assert any("names" in b for b in package_problems(other, REMOTE))


def test_three_more_first_read_files_are_claim_surfaces(tmp_path):
    for rel in ("llms.txt", ".zenodo.json", "paper/blog.md"):
        assert rel in ro.CLAIM_SURFACES and (REPO / rel).is_file(), rel
    assert ro.claim_problems(REPO) == []
    # control: the sentence is found in each of them when no receipt backs it
    for rel in ("llms.txt", ".zenodo.json", "paper/blog.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("The v2.2 folder was uploaded to Hugging Face.\n")
        bad = ro.claim_problems(tmp_path)
        assert len(bad) == 1 and bad[0].startswith(rel), bad
        (tmp_path / rel).unlink()


def d150_paragraph() -> str:
    readme = (REPO / "README.md").read_text()
    start = readme.index('**"The whole margin" is a reading of the mean (post hoc, D150).**')
    return readme[start:readme.index("\n", start)]


def d150_problems(para: str, art: dict) -> list[str]:
    d = art["normalisation_only"]["decomposition"]
    share = d["shares"]["parser_term_over_registered_margin"]
    recall = art["semantic_only"]["recall_under_both_wordings"]
    says = {
        "On the mean the parser term is larger than the margin": share["point"] > 1,
        "an interval whose lower end is below one": share["ci95"][0] < 1 < share["ci95"][1],
        "in a minority of resamples a part of the margin is not the parser":
            0.5 < share["share_of_resamples_at_least_one"] < 1,
        "the residual is not resolved in either direction": d["terms"]["residual"]["decision"] == "not_resolved",
        "its recall is lower under the rewording than under the original wording":
            all(recall["agent"][k]["change_reworded_minus_original"]["reading"] == "lower_under_rewording"
                for k in ("count", "exposure")),
        "measured against a rule that recovers nothing there":
            recall["frozen_floor"]["reworded"] == {"count": 0.0, "exposure": 0.0},
        "Not a registered reading": art["status"] == "post_hoc",
        "one cell, one agent arm": art["cell"]["n_worlds"] == 30,
    }
    return [s for s, holds in says.items() if s not in para or not holds]


def test_the_readme_d150_paragraph_says_what_the_artifact_holds_and_types_no_figure():
    art = json.loads((REPO / "results/v22/posthoc_h5_counterfactual/h5_counterfactual.json").read_text())
    para = d150_paragraph()
    assert d150_problems(para, art) == []
    assert "results/v22/posthoc_h5_counterfactual/SUMMARY.md" in para
    assert "post hoc" in para and "not in the paper" in para
    # the only digits are those of the decision number, the hypothesis and the paths
    assert not re.search(r"\d", re.sub(r"D150|v22|[Hh]5", "", para))
    # the paper does not carry it (D150 keeps it out); a later wave that adds it moves this line
    assert "posthoc_h5_counterfactual" not in (REPO / "paper/malha.tex").read_text()


def test_negative_control_an_artifact_that_reads_otherwise_fails_the_paragraph():
    art = json.loads((REPO / "results/v22/posthoc_h5_counterfactual/h5_counterfactual.json").read_text())
    art["normalisation_only"]["decomposition"]["shares"]["parser_term_over_registered_margin"]["ci95"][0] = 1.01
    assert d150_problems(d150_paragraph(), art) == ["an interval whose lower end is below one"]
    art["normalisation_only"]["decomposition"]["terms"]["residual"]["decision"] = "supported_direction"
    assert "the residual is not resolved in either direction" in d150_problems(d150_paragraph(), art)
