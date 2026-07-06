"""Regression test for atomic NPZ save (numpy double-.npz extension trap)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "phase0"))

from lib.atomic_io import (  # noqa: E402
    atomic_savez_compressed,
    atomic_write_json,
    npz_tmp_path,
)


def test_npz_tmp_path_ends_with_npz() -> None:
    p = npz_tmp_path("/tmp/out/moe_f1_fingerprints.npz")
    assert p.name == "moe_f1_fingerprints.tmp.npz"
    assert str(p).endswith(".npz")


def test_atomic_savez_not_double_extension(tmp_path: Path) -> None:
    final = tmp_path / "shard" / "moe_f1_fingerprints.npz"
    x = np.zeros((3, 96), dtype=np.float32)
    atomic_savez_compressed(
        final,
        required_keys=("fingerprints", "f3"),
        fingerprints=x,
        f3=x,
    )
    assert final.is_file()
    assert not (tmp_path / "shard" / "moe_f1_fingerprints.npz.tmp").exists()
    assert not (tmp_path / "shard" / "moe_f1_fingerprints.npz.tmp.npz").exists()
    with np.load(final) as z:
        assert z.files == ["fingerprints", "f3"]
        assert z["fingerprints"].shape == (3, 96)


def test_broken_tmp_suffix_would_fail(tmp_path: Path) -> None:
    """Document the bug: fp_path + '.tmp' makes numpy write *.npz.tmp.npz."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    bad_tmp = tmp_path / "moe_f1_fingerprints.npz.tmp"
    np.savez_compressed(str(bad_tmp), x=np.array([1]))
    assert not bad_tmp.is_file()
    assert (tmp_path / "moe_f1_fingerprints.npz.tmp.npz").is_file()


def test_atomic_savez_empty_arrays(tmp_path: Path) -> None:
    final = tmp_path / "empty.npz"
    empty = np.zeros((0, 96), dtype=np.float32)
    empty_f4 = np.zeros((0, 336), dtype=np.float32)
    empty_f5 = np.zeros((0, 716), dtype=np.float32)
    atomic_savez_compressed(
        final,
        required_keys=("fingerprints", "f3", "f4", "f5"),
        fingerprints=empty,
        f3=empty,
        f4=empty_f4,
        f5=empty_f5,
    )
    with np.load(final) as z:
        assert z["fingerprints"].shape == (0, 96)


def test_atomic_write_json(tmp_path: Path) -> None:
    path = tmp_path / "meta.json"
    atomic_write_json(path, [{"genome": "g1"}])
    assert json.loads(path.read_text()) == [{"genome": "g1"}]


if __name__ == "__main__":
    d = Path("/tmp/atomic_npz_test")
    d.mkdir(parents=True, exist_ok=True)
    test_npz_tmp_path_ends_with_npz()
    test_atomic_savez_not_double_extension(d)
    test_broken_tmp_suffix_would_fail(d / "bug")
    test_atomic_savez_empty_arrays(d / "empty")
    test_atomic_write_json(d)
    print("atomic_npz_save OK")
