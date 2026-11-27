
import pytest

from malha.forge.generator import build_world, emit, world_hash


@pytest.mark.parametrize("seed", [7, 11, 42])
def test_same_seed_byte_identical(tmp_path, seed):
    w1 = build_world(seed)
    w2 = build_world(seed)
    d1, d2 = tmp_path / "w1", tmp_path / "w2"
    emit(w1, d1)
    emit(w2, d2)
    assert world_hash(d1) == world_hash(d2)
    for p in sorted(d1.rglob("*")):
        if p.is_file():
            assert p.read_bytes() == (d2 / p.relative_to(d1)).read_bytes()


def test_different_seed_differs(tmp_path):
    w1 = build_world(1)
    w2 = build_world(2)
    d1, d2 = tmp_path / "a", tmp_path / "b"
    emit(w1, d1)
    emit(w2, d2)
    assert world_hash(d1) != world_hash(d2)


def test_synthetic_cnpj_convention(tmp_path):
    w = build_world(5)
    assert w["company"]["cnpj"].startswith("99")
    for p in w["participants"]:
        assert p["cnpj"].startswith("99")
