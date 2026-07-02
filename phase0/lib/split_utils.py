"""Split-assignment helpers (stdlib-only).

Shared by `05_splits.py`. Implements stratified random assignment plus
leave-genome / leave-genus holdout policies per `schemas/splits.md`.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Callable, Iterable, Iterator, Sequence


SPLIT_NAMES = ("atlas", "calibration", "query", "excluded")
ACTIVE_SPLITS = ("atlas", "calibration", "query")


@dataclass(frozen=True)
class CdsRecord:
    cds_id: str
    genome_id: str
    genus: str
    phylum: str
    eligible: bool
    primary_family_label: str
    broad_label: str


@dataclass(frozen=True)
class SplitAssignment:
    cds_id: str
    split: str
    split_reason: str
    split_policy: str
    seed: int
    holdout_group: str


@dataclass(frozen=True)
class SplitTargets:
    atlas: int
    calibration: int
    query: int

    @classmethod
    def for_phase(cls, phase: str, n_eligible: int) -> SplitTargets:
        """Return atlas/calibration/query targets for a phase label.

        P0-B uses Plan §7 midpoints (16k / 5k / 5k), capped at the eligible
        pool. P0-A uses proportional smoke-test fractions (65/15/20) because
        the 20-genome set has ~68k eligible CDSs — large enough to exercise
        retrieval but not so large that smoke runs are slow.
        """
        phase = phase.upper()
        if phase == "P0-B":
            raw = cls(atlas=16000, calibration=5000, query=5000)
        elif phase == "P0-C":
            raw = cls(atlas=40000, calibration=12000, query=12000)
        else:  # P0-A default
            raw = cls(
                atlas=int(round(0.65 * n_eligible)),
                calibration=int(round(0.15 * n_eligible)),
                query=int(round(0.20 * n_eligible)),
            )
        return raw.scaled_to(n_eligible)

    def scaled_to(self, n_eligible: int) -> SplitTargets:
        """Scale targets down proportionally if they exceed `n_eligible`."""
        total = self.atlas + self.calibration + self.query
        if total <= n_eligible or total == 0:
            return self
        scale = n_eligible / total
        a = int(round(self.atlas * scale))
        c = int(round(self.calibration * scale))
        q = n_eligible - a - c
        if q < 0:
            q = 0
            overflow = a + c + q - n_eligible
            a = max(0, a - overflow // 2)
            c = max(0, c - (overflow - overflow // 2))
        return SplitTargets(atlas=a, calibration=c, query=q)


def stratum_key(rec: CdsRecord) -> str:
    if rec.primary_family_label:
        return f"family:{rec.primary_family_label}"
    if rec.broad_label:
        return f"broad:{rec.broad_label}"
    return f"genome:{rec.genome_id}"


def _assign_pool(
    pool: list[CdsRecord],
    targets: SplitTargets,
    rng: random.Random,
    *,
    split_policy: str,
    seed: int,
    holdout_group: str = "",
) -> list[SplitAssignment]:
    """Assign `pool` (all eligible) into atlas/calibration/query."""
    if not pool:
        return []

    # Group by stratum, shuffle within stratum, round-robin assign to splits
    by_stratum: dict[str, list[CdsRecord]] = defaultdict(list)
    for rec in pool:
        by_stratum[stratum_key(rec)].append(rec)
    for stratum in by_stratum:
        rng.shuffle(by_stratum[stratum])

    # Flatten in stratum order (sorted for determinism) with stratum interleaving
    ordered: list[CdsRecord] = []
    strata = sorted(by_stratum)
    max_len = max(len(by_stratum[s]) for s in strata)
    for i in range(max_len):
        for s in strata:
            if i < len(by_stratum[s]):
                ordered.append(by_stratum[s][i])

    n = len(ordered)
    tgt_total = targets.atlas + targets.calibration + targets.query
    if tgt_total > n:
        targets = targets.scaled_to(n)

    # Compute cut points
    n_atlas = min(targets.atlas, n)
    n_cal = min(targets.calibration, max(0, n - n_atlas))
    n_query = min(targets.query, max(0, n - n_atlas - n_cal))
    # Any remainder → atlas (largest bucket)
    remainder = n - n_atlas - n_cal - n_query
    n_atlas += remainder

    out: list[SplitAssignment] = []
    for i, rec in enumerate(ordered):
        if i < n_atlas:
            split = "atlas"
        elif i < n_atlas + n_cal:
            split = "calibration"
        else:
            split = "query"
        out.append(SplitAssignment(
            cds_id=rec.cds_id,
            split=split,
            split_reason="",
            split_policy=split_policy,
            seed=seed,
            holdout_group=holdout_group if split == "query" and holdout_group else "",
        ))
    return out


def assign_random(
    records: Sequence[CdsRecord],
    targets: SplitTargets,
    seed: int,
) -> list[SplitAssignment]:
    rng = random.Random(seed)
    eligible = [r for r in records if r.eligible]
    ineligible = [r for r in records if not r.eligible]

    out = _assign_pool(eligible, targets, rng, split_policy="random", seed=seed)
    for rec in ineligible:
        out.append(SplitAssignment(
            cds_id=rec.cds_id, split="excluded", split_reason="ineligible",
            split_policy="random", seed=seed, holdout_group="",
        ))
    return _sort_by_input_order(records, out)


def _select_holdout_genomes(
    records: Sequence[CdsRecord],
    n_holdout: int,
    seed: int,
) -> set[str]:
    """Pick `n_holdout` genomes spread across phyla (greedy diversity)."""
    rng = random.Random(seed)
    eligible_by_genome: dict[str, list[CdsRecord]] = defaultdict(list)
    genome_phylum: dict[str, str] = {}
    for r in records:
        if r.eligible:
            eligible_by_genome[r.genome_id].append(r)
            genome_phylum[r.genome_id] = r.phylum or "unknown"

    genomes = sorted(eligible_by_genome)
    if n_holdout >= len(genomes):
        return set(genomes)

    rng.shuffle(genomes)
    selected: list[str] = []
    covered_phyla: set[str] = set()

    # First pass: one genome per phylum
    for g in genomes:
        if len(selected) >= n_holdout:
            break
        p = genome_phylum[g]
        if p not in covered_phyla:
            selected.append(g)
            covered_phyla.add(p)

    # Fill remaining slots
    for g in genomes:
        if len(selected) >= n_holdout:
            break
        if g not in selected:
            selected.append(g)

    return set(selected)


def _select_holdout_genera(
    records: Sequence[CdsRecord],
    n_holdout: int,
    seed: int,
    min_genera_in_atlas_per_phylum: int = 2,
) -> set[str]:
    """Pick holdout genera while leaving enough genera per phylum in atlas."""
    rng = random.Random(seed)
    genus_phylum: dict[str, str] = {}
    genus_counts: Counter = Counter()
    for r in records:
        if r.eligible and r.genus:
            genus_phylum[r.genus] = r.phylum or "unknown"
            genus_counts[r.genus] += 1

    genera = sorted(genus_phylum)
    if n_holdout >= len(genera):
        return set(genera)

    # Genera safe to hold out: phylum still has >= min_genera after removal
    phylum_genera: dict[str, set[str]] = defaultdict(set)
    for g, p in genus_phylum.items():
        phylum_genera[p].add(g)

    safe: list[str] = []
    for g in genera:
        p = genus_phylum[g]
        if len(phylum_genera[p]) > min_genera_in_atlas_per_phylum:
            safe.append(g)

    rng.shuffle(safe)
    selected = safe[:n_holdout]
    if len(selected) < n_holdout:
        remaining = [g for g in genera if g not in selected]
        rng.shuffle(remaining)
        selected.extend(remaining[: n_holdout - len(selected)])
    return set(selected)


def assign_leave_genome(
    records: Sequence[CdsRecord],
    targets: SplitTargets,
    seed: int,
    n_holdout_genomes: int,
) -> list[SplitAssignment]:
    rng = random.Random(seed + 1)
    holdout = _select_holdout_genomes(records, n_holdout_genomes, seed)
    eligible = [r for r in records if r.eligible]
    ineligible = [r for r in records if not r.eligible]

    query_recs = [r for r in eligible if r.genome_id in holdout]
    atlas_pool = [r for r in eligible if r.genome_id not in holdout]

    # Scale atlas/cal targets to atlas_pool size (query size = all holdout eligible)
    atlas_cal_targets = SplitTargets(
        atlas=targets.atlas,
        calibration=targets.calibration,
        query=0,
    ).scaled_to(len(atlas_pool))

    out: list[SplitAssignment] = []
    out.extend(_assign_pool(
        atlas_pool, atlas_cal_targets, rng,
        split_policy="leave_genome", seed=seed,
    ))
    for rec in query_recs:
        out.append(SplitAssignment(
            cds_id=rec.cds_id, split="query", split_reason="",
            split_policy="leave_genome", seed=seed,
            holdout_group=rec.genome_id,
        ))
    for rec in ineligible:
        out.append(SplitAssignment(
            cds_id=rec.cds_id, split="excluded", split_reason="ineligible",
            split_policy="leave_genome", seed=seed, holdout_group="",
        ))
    return _sort_by_input_order(records, out)


def assign_leave_genus(
    records: Sequence[CdsRecord],
    targets: SplitTargets,
    seed: int,
    n_holdout_genera: int,
) -> list[SplitAssignment]:
    rng = random.Random(seed + 2)
    holdout = _select_holdout_genera(records, n_holdout_genera, seed)
    eligible = [r for r in records if r.eligible]
    ineligible = [r for r in records if not r.eligible]

    query_recs = [r for r in eligible if r.genus in holdout]
    atlas_pool = [r for r in eligible if r.genus not in holdout]

    atlas_cal_targets = SplitTargets(
        atlas=targets.atlas,
        calibration=targets.calibration,
        query=0,
    ).scaled_to(len(atlas_pool))

    out: list[SplitAssignment] = []
    out.extend(_assign_pool(
        atlas_pool, atlas_cal_targets, rng,
        split_policy="leave_genus", seed=seed,
    ))
    for rec in query_recs:
        out.append(SplitAssignment(
            cds_id=rec.cds_id, split="query", split_reason="",
            split_policy="leave_genus", seed=seed,
            holdout_group=rec.genus,
        ))
    for rec in ineligible:
        out.append(SplitAssignment(
            cds_id=rec.cds_id, split="excluded", split_reason="ineligible",
            split_policy="leave_genus", seed=seed, holdout_group="",
        ))
    return _sort_by_input_order(records, out)


def _sort_by_input_order(
    records: Sequence[CdsRecord],
    assignments: list[SplitAssignment],
) -> list[SplitAssignment]:
    order = {r.cds_id: i for i, r in enumerate(records)}
    return sorted(assignments, key=lambda a: order[a.cds_id])


def summarize(assignments: Sequence[SplitAssignment]) -> dict[str, int]:
    return Counter(a.split for a in assignments)
