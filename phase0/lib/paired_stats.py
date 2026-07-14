"""Paired query-level retrieval diagnostics (bootstrap CI + sign test)."""

from __future__ import annotations

import math
import random
import re
from collections import defaultdict


def pct(vals: list[int]) -> float:
    return sum(vals) / len(vals) if vals else float("nan")


def bootstrap_delta(
    a: list[float] | list[int],
    b: list[float] | list[int],
    n_boot: int = 2000,
    seed: int = 7,
) -> tuple[float, float, float]:
    """Paired bootstrap CI for mean(a) − mean(b). Works for 0/1 hits or continuous scores."""
    rng = random.Random(seed)
    n = min(len(a), len(b))
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    aa = [float(x) for x in a[:n]]
    bb = [float(x) for x in b[:n]]
    delta = pct(aa) - pct(bb)
    draws: list[float] = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        draws.append(sum(aa[i] for i in idx) / n - sum(bb[i] for i in idx) / n)
    draws.sort()
    lo = draws[int(0.025 * len(draws))]
    hi = draws[int(0.975 * len(draws))]
    return delta, lo, hi


def sign_test(
    a: list[float] | list[int],
    b: list[float] | list[int],
    *,
    eps: float = 1e-12,
) -> tuple[int, int, int, float]:
    """Two-sided normal approx sign test on paired differences (works for floats)."""
    wins = losses = ties = 0
    for x, y in zip(a, b):
        d = float(x) - float(y)
        if d > eps:
            wins += 1
        elif d < -eps:
            losses += 1
        else:
            ties += 1
    n = wins + losses
    if n == 0:
        return wins, losses, ties, float("nan")
    z = (wins - n / 2.0) / math.sqrt(n / 4.0)
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return wins, losses, ties, p


def hit_map_from_per_query(
    rows: list[dict[str, str]],
    *,
    split: str,
    identity: str,
    view: str,
) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        v = r.get("feature_view") or r.get("baseline_name", "")
        if r.get("split_policy") != split:
            continue
        if r.get("identity_setting") != identity:
            continue
        if v != view:
            continue
        qid = r.get("query_cds_id", "")
        if not qid:
            continue
        out[qid] = int(r.get("hit_at_10", "0"))
    return out


def paired_comparison(
    focus_rows: list[dict[str, str]],
    control_rows: list[dict[str, str]],
    *,
    focus_view: str,
    control_view: str,
    split: str,
    identity: str,
) -> tuple[float, float, float, float] | None:
    """Return (delta, ci_lo, ci_hi, p_sign) for paired queries, or None."""
    a_map = hit_map_from_per_query(focus_rows, split=split, identity=identity, view=focus_view)
    b_map = hit_map_from_per_query(control_rows, split=split, identity=identity, view=control_view)
    qids = sorted(set(a_map) & set(b_map))
    if not qids:
        return None
    a = [a_map[q] for q in qids]
    b = [b_map[q] for q in qids]
    delta, lo, hi = bootstrap_delta(a, b)
    _, _, _, p = sign_test(a, b)
    return delta, lo, hi, p


_PAIRED_ROW = re.compile(
    r"^\|\s*(\w+)\s*\|\s*(\w+)\s*\|\s*\d+\s*\|\s*"
    r"([-\d.]+)\s*\|\s*\[([-\d.]+),\s*([-\d.]+)\]\s*\|\s*\d+/\d+/\d+\s*\|\s*([\d.]+|nan)\s*\|",
)


def parse_paired_row_from_md(
    text: str,
    *,
    split: str,
    identity: str,
) -> tuple[float, float, float, float] | None:
    """Parse a paired diagnostics markdown table row for split/identity."""
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        m = _PAIRED_ROW.match(line.strip())
        if not m:
            continue
        row_split, row_id, delta_s, lo_s, hi_s, p_s = m.groups()
        if row_split != split or row_id != identity:
            continue
        try:
            return float(delta_s), float(lo_s), float(hi_s), float(p_s)
        except ValueError:
            continue
    return None


def fusion_verdict(
    *,
    aggregate_positive: bool,
    ci_lo: float | None,
    p_sign: float | None,
    alpha: float = 0.05,
) -> str:
    """Return fusion_supported | fusion_inconclusive | fusion_negative."""
    if not aggregate_positive:
        return "fusion_negative"
    if ci_lo is None or p_sign is None or math.isnan(ci_lo) or math.isnan(p_sign):
        return "fusion_inconclusive"
    if ci_lo > 0 and p_sign < alpha:
        return "fusion_supported"
    return "fusion_inconclusive"
