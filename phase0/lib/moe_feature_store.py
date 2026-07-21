"""Load aligned MoE feature matrices (F1–F9, pooling variants) for retrieval."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import numpy as np

MOE_VIEW_NAMES = (
    "F1", "F2", "F3", "F4", "F5", "F7", "F9",
    "F9_300", "F9_600", "F9_900",
    "F7_max", "F7_meanmax", "F7_tertile", "F7_slide_max", "F7_entropy_weighted",
)

# Additional matrices written by Phase 1C geometry / ablation scripts.
GEOM_VIEW_PREFIXES = (
    "F7_pca", "F2_pca", "F5_pca", "F7_no_", "F7_drop_", "F7_noise_",
)


@dataclass
class MoEFeatures:
    """Aligned MoE feature arrays indexed like cds_metadata.tsv rows."""

    f2: np.ndarray
    f1: np.ndarray | None = None
    f3: np.ndarray | None = None
    f4: np.ndarray | None = None
    f5: np.ndarray | None = None
    f7: np.ndarray | None = None
    f9: np.ndarray | None = None
    f9_300: np.ndarray | None = None
    f9_600: np.ndarray | None = None
    f9_900: np.ndarray | None = None
    f10: np.ndarray | None = None
    extra: dict[str, np.ndarray] = field(default_factory=dict)

    @classmethod
    def load(
        cls,
        features_dir: Path,
        n_rows: int | None = None,
        *,
        require_f2: bool = True,
        requested_views: Iterable[str] | None = None,
    ) -> MoEFeatures:
        f2_path = features_dir / "F2.npy"
        if require_f2 and not f2_path.is_file():
            raise FileNotFoundError(f2_path)
        f2 = np.load(f2_path) if f2_path.is_file() else None
        if f2 is not None and n_rows is not None and f2.shape[0] != n_rows:
            raise ValueError(f"F2 rows {f2.shape[0]} != metadata {n_rows}")

        def _load(name: str) -> np.ndarray | None:
            path = features_dir / f"{name}.npy"
            if not path.is_file():
                return None
            arr = np.load(path)
            if n_rows is not None and arr.shape[0] != n_rows:
                raise ValueError(f"{name} rows {arr.shape[0]} != metadata {n_rows}")
            return arr

        requested = (
            {name.upper() for name in requested_views}
            if requested_views is not None else None
        )
        def _load_requested(name: str) -> np.ndarray | None:
            if requested is not None and name.upper() not in requested:
                return None
            return _load(name)

        extra: dict[str, np.ndarray] = {}
        for v in ("F7_max", "F7_meanmax", "F7_tertile", "F7_slide_max", "F7_entropy_weighted"):
            if requested is not None and v.upper() not in requested:
                continue
            arr = _load(v)
            if arr is not None:
                extra[v] = arr

        # Geometry / ablation / residual views (any F*_pca*, F7_no_*, …).
        for path in sorted(features_dir.glob("*.npy")):
            stem = path.stem
            if stem in {"F1", "F2", "F3", "F4", "F5", "F7", "F9",
                        "F9_300", "F9_600", "F9_900", "F10"}:
                continue
            if stem in extra:
                continue
            if not any(stem.startswith(p) or stem.startswith(p.upper())
                       or stem.startswith(p.lower())
                       for p in GEOM_VIEW_PREFIXES) and not stem.startswith("F7_"):
                # Allow other explicit F7_* derivatives used by Phase 1C.
                if not (stem.startswith("F7_") or stem.startswith("F2_pca")):
                    continue
            if requested is not None and stem.upper() not in requested:
                continue
            arr = np.load(path)
            if n_rows is not None and arr.shape[0] != n_rows:
                raise ValueError(f"{stem} rows {arr.shape[0]} != metadata {n_rows}")
            extra[stem] = arr

        return cls(
            f2=f2 if f2 is not None else np.full((n_rows or 0, 96), np.nan, dtype=np.float32),
            f1=_load_requested("F1"),
            f3=_load_requested("F3"),
            f4=_load_requested("F4"),
            f5=_load_requested("F5"),
            f7=_load_requested("F7"),
            f9=_load_requested("F9"),
            f9_300=_load_requested("F9_300"),
            f9_600=_load_requested("F9_600"),
            f9_900=_load_requested("F9_900"),
            f10=_load_requested("F10"),
            extra=extra,
        )

    def matrix(self, name: str) -> np.ndarray:
        # Pooling views live in ``extra`` with mixed-case ids (F7_tertile).
        # Match case-insensitively so callers can pass any casing.
        if name in self.extra:
            return self.extra[name]
        key = name.upper()
        for ek, arr in self.extra.items():
            if ek.upper() == key:
                return arr
        if key == "F1":
            if self.f1 is None:
                raise ValueError("F1 not loaded")
            return self.f1
        if key == "F2":
            return self.f2
        if key == "F3":
            if self.f3 is None:
                raise ValueError("F3 not loaded")
            return self.f3
        if key == "F4":
            if self.f4 is None:
                raise ValueError("F4 not loaded")
            return self.f4
        if key == "F5":
            if self.f5 is None:
                raise ValueError("F5 not loaded")
            return self.f5
        if key == "F7":
            if self.f7 is None:
                raise ValueError("F7 not loaded")
            return self.f7
        if key == "F9":
            if self.f9 is None:
                raise ValueError("F9 not loaded")
            return self.f9
        if key == "F9_300":
            if self.f9_300 is None:
                raise ValueError("F9_300 not loaded")
            return self.f9_300
        if key == "F9_600":
            if self.f9_600 is None:
                raise ValueError("F9_600 not loaded")
            return self.f9_600
        if key == "F9_900":
            if self.f9_900 is None:
                raise ValueError("F9_900 not loaded")
            return self.f9_900
        if key == "F10":
            if self.f10 is None:
                raise ValueError("F10 not loaded")
            return self.f10
        raise ValueError(name)

    def has_view(self, name: str) -> bool:
        try:
            mat = self.matrix(name)
        except ValueError:
            return False
        return bool(np.isfinite(mat).any())

    def available_moe_views(self) -> set[str]:
        out: set[str] = set()
        for v in MOE_VIEW_NAMES:
            if self.has_view(v):
                out.add(v)
        for v in self.extra:
            if self.has_view(v):
                out.add(v)
        return out

    def primary_view(self) -> str:
        for v in ("F7", "F7_meanmax", "F7_max", "F9", "F2", "F1", "F5", "F3", "F4"):
            if v in self.available_moe_views():
                return v
        return "F2"
