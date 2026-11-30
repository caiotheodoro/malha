"""The committed stratification design for seeds 601-660 / 701-730 —
checked from the design files alone; no pool world is built."""
import importlib.util
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("generate_v22_pool",
                                              ROOT / "scripts" / "generate_v22_pool.py")
gp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gp)


def _load(name):
    return json.loads(gp.design_path(name).read_text())


def test_committed_design_matches_script():
    for name in gp.SLICES:
        assert _load(name) == gp.design_payload(name)


def test_design_is_deterministic():
    assert gp.design_payload("confirmatory") == gp.design_payload("confirmatory")
    assert gp.design_payload("subtle") == gp.design_payload("subtle")


def test_confirmatory_stratification():
    d = _load("confirmatory")
    rows = d["worlds"]
    assert [r["seed"] for r in rows] == list(range(601, 661))
    per = Counter(c for r in rows for c in r["defect_classes"])
    for c in gp.SCAN_CLASSES:
        assert per[c] == 15
    assert Counter(len(r["scan_classes"]) for r in rows) == {0: 10, 1: 40, 2: 10}
    for r in rows:
        assert 1 <= len(r["defect_classes"]) <= 3
        assert len(set(r["defect_classes"])) == len(r["defect_classes"])
        assert r["lexical_profile"] == "overt"
    book = [per[c] for c in gp.BOOK_CLASSES]
    assert max(book) - min(book) <= 1 and min(book) >= 4


def test_subtle_stratification():
    d = _load("subtle")
    rows = d["worlds"]
    assert [r["seed"] for r in rows] == list(range(701, 731))
    per = Counter(c for r in rows for c in r["defect_classes"])
    for c in gp.SUBTLE_LEXICAL:
        assert per[c] == 15
    pairs = Counter(tuple(sorted(r["lexical_classes"])) for r in rows)
    assert len(pairs) == 6 and set(pairs.values()) == {5}
    for r in rows:
        assert r["lexical_profile"] == "subtle"
        assert 2 <= len(r["defect_classes"]) <= 3
        assert len(set(r["defect_classes"])) == len(r["defect_classes"])


def test_pools_are_disjoint_from_every_earlier_seed_range():
    used = set(range(501, 531)) | set(range(101, 106)) | {7, 13, 42, 999} | set(range(201, 231))
    conf = set(gp.SLICES["confirmatory"]["seeds"])
    sub = set(gp.SLICES["subtle"]["seeds"])
    assert not conf & sub and not (conf | sub) & used


def test_registered_slices_are_guarded_by_the_prereg_tag():
    assert gp.REGISTERED == {"confirmatory", "subtle"}
    assert gp.PREREG_TAG == "prereg-v3"
