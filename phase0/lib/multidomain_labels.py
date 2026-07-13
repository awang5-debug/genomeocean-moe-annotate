"""Multi-domain architecture and composite broad-function labels.

Supports tier-1 (GFF ``pfam_ids``) and tier-2 (HMMER domtblout with coordinates).
Used by ``04b_assign_multidomain_labels.py`` and ``09_multidomain_retrieval.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from lib.broad_rules import NON_EVAL_LABELS, RuleSet, load_rules, rule_matches


@dataclass(frozen=True)
class DomainHit:
    pfam: str
    start: int  # 1-based inclusive
    end: int    # 1-based inclusive
    evalue: float
    bitscore: float = 0.0


DOMAIN_ARCHITECTURE_COLUMNS = (
    "cds_id",
    "n_domains",
    "architecture_pfam",
    "architecture_interpro",
    "architecture_pfam_acc",
    "architecture_interpro_acc",
    "domain_starts_aa",
    "domain_ends_aa",
    "domain_evalues",
    "domain_bitscores",
    "is_multidomain",
    "architecture_class",
    "evaluation_eligible",
)

MULTIDOMAIN_LABEL_COLUMNS = (
    "cds_id",
    "is_multidomain",
    "n_domains",
    "architecture_class",
    "architecture_pfam_acc",
    "component_broad_labels",
    "composite_broad_label",
    "component_pfam",
    "label_source",
    "evaluation_eligible",
)


def strip_pfam_version(acc: str) -> str:
    """Normalize ``PF00005.28`` → ``PF00005``."""
    if acc.startswith("PF") and "." in acc:
        base, _, rest = acc.partition(".")
        if rest[:1].isdigit():
            return base
    return acc


def parse_pfam_ids(raw: str) -> list[str]:
    if not raw:
        return []
    return [strip_pfam_version(p.strip()) for p in raw.split("|") if p.strip()]


def parse_domtblout(path) -> dict[str, list[DomainHit]]:
    """Parse HMMER3 ``--domtblout`` into ordered domain hits per query id."""
    hits: dict[str, list[DomainHit]] = {}
    if not path.is_file():
        return hits
    with open(path) as f:
        for line in f:
            if line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 22:
                continue
            qid = parts[3]
            pfam = strip_pfam_version(parts[1])
            try:
                evalue = float(parts[11])
                bitscore = float(parts[12])
                start = int(parts[17])
                end = int(parts[18])
            except (ValueError, IndexError):
                continue
            if start > end:
                start, end = end, start
            hits.setdefault(qid, []).append(
                DomainHit(pfam=pfam, start=start, end=end, evalue=evalue, bitscore=bitscore),
            )
    return hits


def resolve_overlaps(domains: list[DomainHit]) -> list[DomainHit]:
    """Keep non-overlapping domains; on overlap retain the better (lower) E-value."""
    if not domains:
        return []
    ordered = sorted(domains, key=lambda d: (d.start, d.evalue, d.pfam))
    kept: list[DomainHit] = []
    for dom in ordered:
        replaced = False
        for i, prev in enumerate(kept):
            if dom.start <= prev.end and dom.end >= prev.start:
                if dom.evalue < prev.evalue:
                    kept[i] = dom
                replaced = True
                break
        if not replaced:
            kept.append(dom)
    return sorted(kept, key=lambda d: d.start)


def classify_architecture(
    domains: list[DomainHit] | list[str],
    *,
    has_coordinates: bool,
) -> tuple[int, bool, str]:
    """Return ``(n_domains, is_multidomain, architecture_class)``."""
    if domains and isinstance(domains[0], DomainHit):
        resolved = resolve_overlaps(domains)  # type: ignore[arg-type]
        pfams = [d.pfam for d in resolved]
        n = len(resolved)
    else:
        pfams = list(domains)  # type: ignore[arg-type]
        n = len(pfams)
        resolved = []

    if n == 0:
        return 0, False, "single"
    if n == 1:
        return 1, False, "single"

    unique_pfam = set(pfams)
    if len(unique_pfam) == 1:
        return n, True, "tandem_repeat"
    if not has_coordinates:
        return n, True, "unresolved"
    return n, True, "multi_distinct"


def broad_categories_for_pfam(pfam: str, ruleset: RuleSet) -> set[str]:
    """Distinct broad categories whose Pfam evidence matches a single accession."""
    stub = {
        "pfam_ids": pfam,
        "interpro_ids": "",
        "tigrfam_ids": "",
        "eggnog_og": "",
        "cog_id": "",
        "kegg_ko": "",
        "product_name": "",
        "product_is_generic": "True",
    }
    cats: set[str] = set()
    for rule in ruleset.sorted_rules():
        if rule_matches(rule, stub):
            cat = rule["category"]
            if cat not in NON_EVAL_LABELS:
                cats.add(cat)
    return cats


def broad_components_for_pfams(pfams: Iterable[str], ruleset: RuleSet) -> list[str]:
    """Sorted distinct broad components (one per Pfam hit, unioned)."""
    components: set[str] = set()
    for pfam in pfams:
        components |= broad_categories_for_pfam(pfam, ruleset)
    return sorted(components)


def composite_broad_label(components: Iterable[str]) -> str:
    parts = sorted({c for c in components if c})
    return "+".join(parts)


def architecture_row_from_domains(
    cds_id: str,
    domains: list[DomainHit],
) -> dict[str, str]:
    resolved = resolve_overlaps(domains)
    n, is_md, arch_class = classify_architecture(resolved, has_coordinates=True)
    pfams = [strip_pfam_version(d.pfam) for d in resolved]
    return {
        "cds_id": cds_id,
        "n_domains": str(n),
        "architecture_pfam": "",
        "architecture_interpro": "",
        "architecture_pfam_acc": "|".join(pfams),
        "architecture_interpro_acc": "",
        "domain_starts_aa": "|".join(str(d.start) for d in resolved),
        "domain_ends_aa": "|".join(str(d.end) for d in resolved),
        "domain_evalues": "|".join(f"{d.evalue:.2e}" for d in resolved),
        "domain_bitscores": "|".join(f"{d.bitscore:.1f}" for d in resolved),
        "is_multidomain": "True" if is_md else "False",
        "architecture_class": arch_class,
        "evaluation_eligible": "True" if is_md and arch_class == "multi_distinct" else "False",
    }


def architecture_row_from_gff_pfams(cds_id: str, pfams: list[str]) -> dict[str, str]:
    n, is_md, arch_class = classify_architecture(pfams, has_coordinates=False)
    return {
        "cds_id": cds_id,
        "n_domains": str(n),
        "architecture_pfam": "",
        "architecture_interpro": "",
        "architecture_pfam_acc": "|".join(pfams),
        "architecture_interpro_acc": "",
        "domain_starts_aa": "",
        "domain_ends_aa": "",
        "domain_evalues": "",
        "domain_bitscores": "",
        "is_multidomain": "True" if is_md else "False",
        "architecture_class": arch_class,
        "evaluation_eligible": "False",
    }


def assign_multidomain_label(
    cds_id: str,
    pfams: list[str],
    *,
    architecture_class: str,
    is_multidomain: bool,
    n_domains: int,
    label_source: str,
    ruleset: RuleSet,
    metadata_eligible: bool,
) -> dict[str, str]:
    # Version-strip + uniquify while preserving domain order for architecture string.
    norm_pfams = [strip_pfam_version(p) for p in pfams if p]
    distinct_pfams = sorted(set(norm_pfams))
    components = broad_components_for_pfams(norm_pfams, ruleset)
    composite = composite_broad_label(components)
    # Broad YAML has only ~20 Pfams — ≥2 broad components is almost never met.
    # Primary MD eligibility: ≥2 distinct Pfam accessions (product claim).
    eval_eligible = (
        metadata_eligible
        and is_multidomain
        and architecture_class == "multi_distinct"
        and len(distinct_pfams) >= 2
    )
    return {
        "cds_id": cds_id,
        "is_multidomain": "True" if is_multidomain else "False",
        "n_domains": str(n_domains),
        "architecture_class": architecture_class,
        "architecture_pfam_acc": "|".join(norm_pfams),
        "component_broad_labels": "|".join(components),
        "composite_broad_label": composite,
        "component_pfam": "|".join(distinct_pfams),
        "label_source": label_source,
        "evaluation_eligible": "True" if eval_eligible else "False",
    }


def load_ruleset(rules_path) -> RuleSet:
    return load_rules(rules_path)


def parse_component_labels(raw: str) -> set[str]:
    if not raw:
        return set()
    return {p.strip() for p in raw.split("|") if p.strip()}


def component_recall(query_components: set[str], neighbor_components: set[str]) -> float:
    if not query_components:
        return float("nan")
    if not neighbor_components:
        return 0.0
    return len(query_components & neighbor_components) / len(query_components)
