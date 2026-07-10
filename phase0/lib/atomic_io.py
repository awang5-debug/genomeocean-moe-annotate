"""Atomic file writes for numpy archives and JSON (stdlib + numpy only)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import numpy as np


def npz_tmp_path(final_path: str | Path) -> Path:
    """Temp path for atomic NPZ write (must end with .npz so numpy won't double-append)."""
    path = Path(final_path)
    if path.suffix != ".npz":
        raise ValueError(f"expected .npz destination, got {path}")
    return path.with_suffix(".tmp.npz")


def atomic_savez_compressed(
    final_path: str | Path,
    *,
    required_keys: tuple[str, ...] | None = None,
    **arrays: np.ndarray,
) -> Path:
    """Write a compressed NPZ atomically; verify keys before and after replace.

    NumPy appends ``.npz`` when the path does not already end in ``.npz``.
    Use ``*.tmp.npz`` as the staging name (not ``*.npz.tmp``).
    """
    final = Path(final_path)
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = npz_tmp_path(final)
    try:
        np.savez_compressed(str(tmp), **arrays)
        if not tmp.is_file():
            raise FileNotFoundError(f"np.savez_compressed did not create {tmp}")
        if required_keys:
            with np.load(tmp) as z:
                missing = [k for k in required_keys if k not in z.files]
                if missing:
                    raise ValueError(f"{tmp} missing keys: {missing}")
        os.replace(tmp, final)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    if required_keys:
        with np.load(final) as z:
            missing = [k for k in required_keys if k not in z.files]
            if missing:
                raise ValueError(f"{final} missing keys after replace: {missing}")
    return final


def atomic_write_json(final_path: str | Path, data: Any, *, indent: int = 2) -> Path:
    """Write JSON atomically via a sibling ``.tmp`` file."""
    final = Path(final_path)
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.with_name(final.name + f".{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent)
        os.replace(tmp, final)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    if not final.is_file():
        raise FileNotFoundError(f"atomic json write failed: {final}")
    return final


def atomic_write_text(final_path: str | Path, text: str, *, encoding: str = "utf-8") -> Path:
    """Write text atomically; use a pid-unique tmp to avoid concurrent-job races."""
    final = Path(final_path)
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.with_name(final.name + f".{os.getpid()}.tmp")
    try:
        tmp.write_text(text, encoding=encoding)
        os.replace(tmp, final)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    if not final.is_file():
        raise FileNotFoundError(f"atomic text write failed: {final}")
    return final
