"""v2.2 runner infrastructure: explicit pool / output paths, lane isolation,
retriable errors, provenance, deterministic merge, campaign plan, builder.

No network, no API key: API episodes are driven by fake env/driver hooks."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


R = _load("run_v2_ablation")
C = _load("run_v22_campaign")
M = _load("merge_v22_shards")

HYBRID = "agent_v2_vlm_book4+glm-flash"


@pytest.fixture(scope="module")
def pool(tmp_path_factory):
    """One real generated world: <pool>/clean/seed901."""
    root = tmp_path_factory.mktemp("v22pool")
    cfg = R.RunConfig(root=root, pool_root=root / "pool", pool_label="t22",
                      seeds=[901], noises=["clean"], extended=True)
    R.generate(cfg)
    return cfg


def _cfg(pool, out: Path, **kw) -> R.RunConfig:
    base = {"root": pool.root, "pool_root": pool.pool_root, "pool_label": "t22",
            "seeds": [901], "noises": ["clean"], "out": out, "extended": True}
    base.update(kw)
    return R.RunConfig(**base)


# ---------------------------------------------------------------- parsing
def test_parse_seeds_and_shards_partition_worlds():
    seeds = R.parse_seeds("601-660")
    assert seeds == list(range(601, 661))
    assert R.parse_seeds("503,501,510-512,501") == [501, 503, 510, 511, 512]
    parts = [R.shard_seeds(seeds, (i, 4)) for i in range(4)]
    assert sorted(s for p in parts for s in p) == seeds          # cover
    assert sum(len(p) for p in parts) == len(seeds)              # disjoint
    with pytest.raises(ValueError):
        R.parse_shard("4/4")


def test_resolve_out_bare_name_is_legacy_path_else_explicit(tmp_path):
    assert R.resolve_out(Path("results/v2"), "episodes_v21.jsonl", "x") == \
        Path("results/v2/episodes_v21.jsonl")
    assert R.resolve_out(Path("results/v2"), None, "x.jsonl") == Path("results/v2/x.jsonl")
    explicit = tmp_path / "shards" / "a.jsonl"
    assert R.resolve_out(Path("results/v2"), str(explicit), "x") == explicit
    assert R.resolve_out(Path("results/v2"), "lanes/a.jsonl", "x") == Path("lanes/a.jsonl")


def test_cli_flags_switch_to_explicit_lane(tmp_path):
    a = R._parser().parse_args(["api", "--pool-root", str(tmp_path / "p"), "--seeds", "601-604",
                                "--shard", "1/2", "--expect-gen-version", "2.2",
                                "--out", str(tmp_path / "s.jsonl")])
    cfg = R.config_from_args(a)
    assert cfg.extended and cfg.pool_root == tmp_path / "p"
    assert cfg.lane_seeds() == [602, 604]
    legacy = R.config_from_args(R._parser().parse_args(["api", "--out", "episodes_v21.jsonl"]))
    assert not legacy.extended and legacy.pool_root == R.POOL and legacy.seeds == R.SEEDS


# ---------------------------------------------------------------- scripted lane
def test_scripted_lane_provenance_resume_and_determinism(pool, tmp_path):
    out = tmp_path / "lane" / "scripted.jsonl"
    arms = ["file_as_is", "malha_rules"]
    assert R.scripted(_cfg(pool, out), arms=arms) == 0
    rows, corrupt = R.read_rows(out)
    assert corrupt == 0 and [r["arm"] for r in rows] == arms
    manifest = json.loads((pool.world_dir(901, "clean") / "world.json").read_text())
    for r in rows:
        assert r["pool"] == "t22" and r["noise"] == "clean" and r["seed"] == 901
        assert r["gen_version"] == manifest["gen_version"]
        assert r["scan_noise"] == manifest["scan_noise"] == "clean"
        assert r["world_signature"] == manifest["signature"]
        assert r["runner_version"] == R.RUNNER_VERSION
        assert r["arm_kind"] == "scripted" and r["cost_usd"] == 0.0
        assert "ocr_backend" in r and "ocr_backend_observed" in r
        assert "findings" in r and "defects" in r and "receita_bruta" in r
    before = out.read_bytes()
    assert R.scripted(_cfg(pool, out), arms=arms) == 0       # resume: nothing to do
    assert out.read_bytes() == before
    out2 = tmp_path / "lane2" / "scripted.jsonl"
    R.scripted(_cfg(pool, out2), arms=arms)
    assert out2.read_bytes() == before                        # byte-deterministic rows
    runs, _ = R.read_rows(Path(str(out) + ".runs.jsonl"))
    assert len(runs) == 2 and runs[0]["pool_root"] == str(pool.pool_root)


def test_scripted_errors_are_rows_and_are_retried(pool, tmp_path):
    out = tmp_path / "s.jsonl"
    cfg = _cfg(pool, out, seeds=[901, 902])                   # 902 was never generated
    assert R.scripted(cfg, arms=["file_as_is", "no_such_arm"]) == 3
    rows, _ = R.read_rows(out)
    kinds = sorted(r.get("error_kind", "ok") for r in rows)
    assert kinds == ["interface_missing", "ok", "world_missing", "world_missing"]
    assert R._done_keys(out) == {("file_as_is", "clean", 901, 0)}
    R.scripted(cfg, arms=["file_as_is", "no_such_arm"])       # only error cells rerun
    rows2, _ = R.read_rows(out)
    assert len(rows2) == len(rows) + 3
    assert sum("error" not in r for r in rows2) == 1


def test_expect_gen_version_fails_closed(pool, tmp_path):
    out = tmp_path / "s.jsonl"
    assert R.scripted(_cfg(pool, out, expect_gen_version="0.0-nope"), arms=["file_as_is"]) == 1
    (row,), _ = R.read_rows(out)
    assert row["error_kind"] == "provenance_mismatch" and "findings" not in row


def test_lane_lock_blocks_second_writer_and_tail_is_repaired(pool, tmp_path):
    out = tmp_path / "s.jsonl"
    with R.LaneLock(out):
        with pytest.raises(SystemExit) as e:
            R.scripted(_cfg(pool, out), arms=["file_as_is"])
        assert e.value.code == R.EXIT_LANE_LOCKED
    assert not out.exists()
    out.write_text('{"arm": "file_as_is", "noise": "clean", "seed": 901, "epi')  # torn write
    assert R.scripted(_cfg(pool, out), arms=["file_as_is"]) == 0
    rows, corrupt = R.read_rows(out)
    assert corrupt == 1 and len(rows) == 1 and "error" not in rows[0]


# ---------------------------------------------------------------- API lane (fake driver)
class _FakeEnv:
    def __init__(self, prepass=None):
        if prepass is not None:
            self.prepass = prepass


class _FakeDriver:
    vision = True
    calls = 0
    fail_first = 0
    exc: Exception = RuntimeError("boom")

    def run(self, env, traj_path=None):
        type(self).calls += 1
        if type(self).calls <= type(self).fail_first:
            raise type(self).exc
        return {"findings": [], "n_tool_calls": 3, "n_rejected": 0,
                "api_usage": {"prompt_tokens": 1_000_000, "completion_tokens": 100_000,
                              "n_requests": 4}}


def env_ok(world_dir, arm_name, spec):
    return _FakeEnv(prepass=spec["prepass"])


def env_no_prepass(world_dir, arm_name, spec):
    return _FakeEnv()


def make_driver(arm_name, spec):
    return _FakeDriver()


HOOK = f"{Path(__file__).as_posix()}"


@pytest.fixture()
def fake(monkeypatch):
    # the hook loader execs this file under another module name; share state
    # through the class object the hook module defines
    mod = R._load_hook(f"{HOOK}:make_driver").__globals__
    drv = mod["_FakeDriver"]
    drv.calls, drv.fail_first, drv.exc = 0, 0, RuntimeError("boom")
    monkeypatch.setattr(R, "_load_hook", lambda spec: mod[spec.split(":")[1]])
    return drv


def test_hybrid_variant_spec_is_not_plain_vlm():
    spec = R.variant_spec("agent_v2_vlm_book4")
    assert spec["prepass"] == "ocr_rules_book4" and spec["vision"] and spec["enforce_ledger"]
    assert R.variant_spec("agent_v2_vlm")["prepass"] == R.DEFAULT_PREPASS
    assert R.variant_spec("agent_v2_sql")["enforce_ledger"] is False
    assert R.variant_spec("agent_v1")["env"] == "v1"


def test_hybrid_fails_closed_without_prepass_interface(pool, tmp_path, fake):
    out = tmp_path / "api.jsonl"
    cfg = _cfg(pool, out, env_factory=f"{HOOK}:env_no_prepass",
               arm_factory=f"{HOOK}:make_driver")
    rc = R.api("glm-flash", ["clean"], episodes=1, workers=1,
               variants=["agent_v2_vlm_book4"], cfg=cfg)
    assert rc == R.EXIT_ERRORS_REMAIN
    (row,), _ = R.read_rows(out)
    assert row["arm"] == HYBRID and row["error_kind"] == "interface_missing"
    assert fake.calls == 0                                    # no model call was made
    assert R._done_keys(out) == set()                         # cell stays retriable


def test_api_row_provenance_cost_and_error_retry(pool, tmp_path, fake):
    out = tmp_path / "api.jsonl"
    fake.fail_first = 1
    cfg = _cfg(pool, out, env_factory=f"{HOOK}:env_ok", arm_factory=f"{HOOK}:make_driver")
    kw = {"episodes": 2, "workers": 1, "variants": ["agent_v2_vlm_book4"]}
    assert R.api("glm-flash", ["clean"], cfg=cfg, **kw) == R.EXIT_ERRORS_REMAIN
    rows, _ = R.read_rows(out)
    assert sorted("error" in r for r in rows) == [False, True]
    assert R.api("glm-flash", ["clean"], cfg=cfg, **kw) == R.EXIT_OK      # retries the error
    assert R.api("glm-flash", ["clean"], cfg=cfg, **kw) == R.EXIT_OK      # nothing left
    rows, _ = R.read_rows(out)
    ok = [r for r in rows if "error" not in r]
    assert len(rows) == 3 and sorted(r["episode"] for r in ok) == [0, 1]
    r = ok[0]
    assert r["arm"] == HYBRID and r["variant"] == "agent_v2_vlm_book4"
    assert r["family"] == "glm-flash" and r["prepass"] == "ocr_rules_book4"
    assert r["vision"] is True and r["pool"] == "t22" and r["n_requests"] == 4
    p_in, p_out = R.token_prices()["glm-flash"]               # price list, not a literal
    assert r["price_usd_per_1m"] == [p_in, p_out]
    assert r["cost_usd"] == pytest.approx(p_in * 1.0 + p_out * 0.1)
    assert {"gen_version", "scan_noise", "ocr_backend", "world_signature", "model",
            "ts_utc", "wall_s", "attempts"} <= set(r)
    # --prepass override is recorded, and trajectories live next to the shard
    assert R._traj_dir(cfg) == out.parent / "traj" / out.stem


def test_quota_breaker_leaves_cells_pending(pool, tmp_path, fake):
    out = tmp_path / "api.jsonl"
    fake.fail_first, fake.exc = 10 ** 6, RuntimeError("Error code: 429 quota")
    cfg = _cfg(pool, out, env_factory=f"{HOOK}:env_ok", arm_factory=f"{HOOK}:make_driver",
               quota_breaker=2)
    rc = R.api("glm-flash", ["clean"], episodes=6, workers=1,
               variants=["agent_v2_vlm_book4"], cfg=cfg)
    assert rc == R.EXIT_QUOTA
    rows, _ = R.read_rows(out)
    # the breaker trips after 2; an episode already in flight may still land
    assert 2 <= len(rows) < 6 and all(r["error_kind"] == "quota" for r in rows)
    assert fake.calls == len(rows)                            # 429 is not retried in-episode
    assert R._done_keys(out) == set()                         # every cell still retriable


# ---------------------------------------------------------------- campaign
def test_campaign_lanes_never_collide_and_cover_the_grid():
    lanes = C.expand(C.DEFAULT_CAMPAIGN)
    outs = [ln["out"] for ln in lanes]
    assert len(outs) == len(set(outs))
    hyb = [ln for ln in lanes if ln["arms"] == [HYBRID] and ln["pool"] == "v22"]
    assert hyb and sorted(s for ln in hyb for s in ln["seeds"]) == list(range(601, 661))
    assert {ln["pool"] for ln in lanes if ln["arms"] == [HYBRID]} == \
        {"v22", "v22_subtle", "legacy_v2"}
    argv = C.lane_argv(hyb[0])
    assert argv[argv.index("--pool-root") + 1] == "results/v22/pool/confirmatory"
    assert argv[argv.index("--out") + 1] == hyb[0]["out"]
    assert argv[argv.index("--expect-gen-version") + 1] == "2.2"
    a = R._parser().parse_args(argv[3:])                      # runner accepts the plan
    assert R.config_from_args(a).lane_seeds() == hyb[0]["seeds"]
    moved = C.load_campaign(None, ["pools.v22.pool_root=/data/p"])
    assert C.expand(moved)[0]["pool_root"] == "/data/p"
    assert C.DEFAULT_CAMPAIGN["pools"]["v22"]["pool_root"] == "results/v22/pool/confirmatory"


def test_campaign_status_counts_ok_error_pending(tmp_path):
    camp = {"name": "t", "root": str(tmp_path), "pools": {"p": {"pool_root": "x", "seeds": "1-4"}},
            "lanes": [{"pool": "p", "kind": "api", "noises": ["clean"], "family": "f",
                       "variant": "v", "episodes": 1, "shards": 2}]}
    lanes = C.expand(camp)
    assert [ln["seeds"] for ln in lanes] == [[1, 3], [2, 4]]
    R._append(Path(lanes[0]["out"]), {"arm": "v+f", "noise": "clean", "seed": 1, "episode": 0,
                                      "error": "x", "error_kind": "quota"})
    R._append(Path(lanes[0]["out"]), {"arm": "v+f", "noise": "clean", "seed": 1, "episode": 0})
    R._append(Path(lanes[0]["out"]), {"arm": "v+f", "noise": "clean", "seed": 3, "episode": 0,
                                      "error": "x", "error_kind": "transient"})
    st = C.lane_status(lanes[0])
    assert (st["ok"], st["error"], st["pending"]) == (1, 1, 0)
    assert st["error_kinds"] == {"transient": 1} and not st["complete"]
    assert C.lane_status(lanes[1])["pending"] == 2


# ---------------------------------------------------------------- merge
def _row(arm, seed, ep=0, pool="t22", **kw):
    r = {"arm": arm, "noise": "clean", "seed": seed, "episode": ep, "pool": pool,
         "world_id": f"w{seed}", "findings": [], "defects": [], "receita_bruta": "1.00",
         "gen_version": "2.2", "scan_noise": "clean", "world_signature": f"sig{seed}"}
    r.update(kw)
    return r


def _write(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_merge_is_deterministic_dedupes_and_keeps_errors_out(tmp_path):
    a, b = tmp_path / "s" / "a.jsonl", tmp_path / "s" / "b.jsonl"
    err = {"arm": "x", "noise": "clean", "seed": 2, "episode": 0, "pool": "t22",
           "error": "boom", "error_kind": "transient"}
    _write(a, [_row("x", 3), err, _row("x", 1)])
    _write(b, [_row("x", 2), _row("x", 1), _row("a", 9),
               {"arm": "x", "noise": "clean", "seed": 7, "episode": 0, "pool": "t22",
                "error": "never fixed", "error_kind": "quota"}])
    (tmp_path / "s" / "a.jsonl.runs.jsonl").write_text('{"cmd": "api"}\n')   # sidecar ignored
    shards = M.find_shards([str(tmp_path / "s")])
    assert [p.name for p in shards] == ["a.jsonl", "b.jsonl"]
    merged, man = M.merge(shards)
    assert [(r["arm"], r["seed"]) for r in merged] == [("a", 9), ("x", 1), ("x", 2), ("x", 3)]
    assert man["n_duplicate_success_rows"] == 1 and man["conflicts"] == []
    assert [e["cell"][3] for e in man["unresolved_errors"]] == [7]   # seed 2 healed by shard b
    again, _ = M.merge(list(reversed(shards)))
    assert M.render(again) == M.render(merged)                # lane finish order is irrelevant
    out = tmp_path / "merged.jsonl"
    assert M.main(["--shards", str(tmp_path / "s"), "--out", str(out)]) == 0
    assert M.main(["--shards", str(tmp_path / "s"), "--out", str(out), "--strict"]) == 1
    assert out.read_text() == M.render(merged)
    assert json.loads(Path(str(out) + ".manifest.json").read_text())["n_merged_rows"] == 4


def test_merge_flags_conflicts_and_bad_provenance(tmp_path):
    s = tmp_path / "s"
    _write(s / "a.jsonl", [_row("x", 1), _row("x", 2, gen_version="2.0"),
                           _row("x", 3, scan_noise="noisy_scan"),
                           _row("y+f", 4, arm_kind="api", n_requests=0)])
    _write(s / "b.jsonl", [_row("x", 1, findings=[{"defect_class": "other"}]),
                           _row("z", 1, world_signature="DIFFERENT")])
    merged, man = M.merge(M.find_shards([str(s)]), expect_gen={"t22": "2.2"})
    assert [(r["arm"], r["seed"]) for r in merged] == [("x", 1), ("z", 1)]
    assert merged[0]["findings"] == []                        # first in path order kept
    assert len(man["conflicts"]) == 1
    probs = " | ".join(p["problem"] for p in man["provenance_problems"])
    for needle in ("gen_version", "scan_noise", "n_requests == 0", "world signature"):
        assert needle in probs


# ---------------------------------------------------------------- builder
def test_builder_keeps_pools_apart_and_refuses_incomplete_contrasts(pool, tmp_path):
    T = _load("build_v22_tables")
    out = tmp_path / "s.jsonl"
    R.scripted(_cfg(pool, out), arms=["file_as_is", "malha_rules"])
    real, _ = R.read_rows(out)
    rows = []
    for seed in range(601, 607):                              # six cloned worlds
        for r in real:
            if not (r["arm"] == "malha_rules" and seed == 606):   # one arm misses a world
                rows.append({**r, "seed": seed, "pool": "v22"})
    rows += [{**r, "pool": "legacy_v2"} for r in real]
    ep = tmp_path / "episodes.jsonl"
    _write(ep, rows)
    specs = [{"a": "file_as_is", "b": "malha_rules", "label": "t"},
             {"a": "file_as_is", "b": HYBRID, "label": "hybrid"}]
    an = T.build([str(ep)], "legacy_v2", specs, [("malha_rules", "file_as_is")],
                 {"v22": set(range(601, 607))}, False, "permissive")
    assert sorted(an["pools"]) == ["legacy_v2", "v22"]
    pa = an["pools"]["v22"]
    assert pa["cells"]["malha_rules|clean"]["missing_seeds"] == [606]
    c = pa["contrasts"]["file_as_is_minus_malha_rules|clean"]
    assert c["status"] == "incomplete" and "ci95" not in c
    assert pa["contrasts"][f"file_as_is_minus_{HYBRID}|clean"]["status"] == "not_run"
    assert pa["grid"]["neutral_r250"]["file_as_is|clean"]["n_worlds"] == 6
    assert an["pools"]["legacy_v2"]["grid"]["neutral_r250"]["file_as_is|clean"]["n_worlds"] == 1

    an2 = T.build([str(ep)], "legacy_v2", specs, [("malha_rules", "file_as_is")],
                  {"v22": set(range(601, 606))}, False, "permissive")
    c2 = an2["pools"]["v22"]["contrasts"]["file_as_is_minus_malha_rules|clean"]
    assert c2["status"] == "ok" and c2["n_worlds"] == 5
    # same numbers as the v2 scoring path, by construction
    wm = T.B.world_means([r for r in rows if r["pool"] == "v22"], "neutral", T.PRIMARY_REWORK)
    ref = T.B.paired_bootstrap(wm["file_as_is|clean"], wm["malha_rules|clean"])
    assert c2["point"] == ref["point"] and c2["ci95"] == ref["ci95"]
    assert c2["loo_range"][0] <= c2["point"] <= c2["loo_range"][1]
    added = an2["pools"]["v22"]["added_over"]["malha_rules_over_file_as_is|clean"]
    assert added["status"] == "ok" and added["lost_tp"] == 0

    od = tmp_path / "out"
    assert T.main(["--episodes", str(ep), "--out-dir", str(od),
                   "--expect-seeds", "v22=601-606", "--draft-tables"]) == 0
    grid = (od / "tables" / "v22_primary_grid.tex").read_text()
    assert grid.startswith("% auto-generated by scripts/build_v22_tables.py from ")
    assert grid.count("\\begin{tabular}") == 1 and "not run" in grid   # unrun arms are rows
    assert "not run" in (od / "tables" / "v22_subtle.tex").read_text()
    # D099: the frontier table of that name is scripts/build_v22_paper.py's; this
    # script's analysis-only version is a draft, written apart and only on request
    assert not (od / "tables" / "v22_frontier.tex").exists()
    assert "not run" in (od / "tables" / T.DRAFT_DIR / "v22_frontier.tex").read_text()
    with pytest.raises(SystemExit):                           # unmerged duplicates are fatal
        T.load_rows([str(ep), str(ep)], "legacy_v2")


def test_exact_interval_and_holm():
    T = _load("build_v22_tables")
    lo, hi = T.clopper_pearson(0, 15)
    assert lo == 0.0 and 0.2 < hi < 0.23
    assert T.clopper_pearson(15, 15)[1] == 1.0 and T.clopper_pearson(0, 0) is None
    h = T.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert h == {"a": pytest.approx(0.03), "c": pytest.approx(0.06), "b": pytest.approx(0.06)}
