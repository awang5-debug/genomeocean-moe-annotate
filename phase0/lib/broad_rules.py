"""Load and apply broad-function label rules (Phase 0 §9).

Rules live in ``phase0/data/broad_label_rules.yaml``. Product-name regexes
are the primary evidence on the current corpus (Pfam/InterPro sparse in GFF
Dbxref); Pfam/InterPro rules fire when those columns are populated.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore[assignment]

NON_EVAL_LABELS = frozenset({"mixed-ambiguous", "hypothetical-uncharacterized"})

_EVIDENCE_COLS = {
    "pfam": "pfam_ids",
    "interpro": "interpro_ids",
    "tigrfam": "tigrfam_ids",
    "eggnog_og": "eggnog_og",
    "cog": "cog_id",
    "kegg_ko": "kegg_ko",
}


@dataclass
class BroadLabelResult:
    broad_label: str
    broad_label_rule_id: str
    broad_label_confidence: str
    contributing_evidence: str
    alternate_categories: str
    evaluation_eligible: bool


@dataclass
class RuleSet:
    schema_version: str
    vocabulary: tuple[str, ...]
    rules: list[dict[str, Any]]
    fallback: dict[str, str]
    rules_yaml_sha256: str = ""

    def sorted_rules(self) -> list[dict[str, Any]]:
        return sorted(
            self.rules,
            key=lambda r: (-int(r.get("priority", 0)), str(r.get("id", ""))),
        )


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_pipe_ids(raw: str) -> set[str]:
    if not raw:
        return set()
    return {x.strip() for x in raw.split("|") if x.strip()}


def _strip_pfam_version(acc: str) -> str:
    """Normalize ``PF00005.28`` → ``PF00005`` for rule matching."""
    if acc.startswith("PF") and "." in acc:
        base, _, rest = acc.partition(".")
        if rest[:1].isdigit():
            return base
    return acc


def _normalize_id_set(ids: set[str], *, pfam: bool) -> set[str]:
    if not pfam:
        return ids
    return {_strip_pfam_version(x) for x in ids}


def _row_has_evidence(row: dict[str, str]) -> bool:
    for col in _EVIDENCE_COLS.values():
        if row.get(col, ""):
            return True
    if row.get("product_is_generic") == "False" and row.get("product_name", ""):
        return True
    return False


def _match_id_list(
    row: dict[str, str],
    col: str,
    key_prefix: str,
    required: list[str],
    mode: str,
) -> list[str]:
    have = _parse_pipe_ids(row.get(col, ""))
    if not have or not required:
        return []
    pfam = key_prefix == "pfam"
    have_n = _normalize_id_set(have, pfam=pfam)
    req = _normalize_id_set(set(required), pfam=pfam)
    if mode.endswith("_all"):
        if req <= have_n:
            return [f"{key_prefix}:{x}" for x in sorted(req)]
        return []
    hits = sorted(req & have_n)
    return [f"{key_prefix}:{x}" for x in hits]


def _match_product_regex(
    row: dict[str, str],
    patterns: list[str],
) -> list[str]:
    if row.get("product_is_generic") != "False":
        return []
    name = row.get("product_name", "")
    if not name:
        return []
    out: list[str] = []
    for pat in patterns:
        if re.search(pat, name, flags=re.IGNORECASE):
            out.append(f"product:{pat}")
            break
    return out


def rule_matches(rule: dict[str, Any], row: dict[str, str]) -> list[str]:
    evidence = rule.get("evidence") or {}
    matched: list[str] = []

    for key, col in _EVIDENCE_COLS.items():
        any_key = f"{key}_any"
        all_key = f"{key}_all"
        if any_key in evidence:
            matched.extend(
                _match_id_list(row, col, key, evidence[any_key], any_key),
            )
        if all_key in evidence:
            matched.extend(
                _match_id_list(row, col, key, evidence[all_key], all_key),
            )

    if "product_regex" in evidence:
        matched.extend(_match_product_regex(row, evidence["product_regex"]))

    return matched


def _confidence_from_evidence(matched: list[str]) -> str:
    kinds = {m.split(":", 1)[0] for m in matched}
    if kinds & {"pfam", "interpro", "tigrfam"}:
        return "high"
    if kinds & {"eggnog_og", "cog", "kegg_ko"}:
        return "medium"
    if "product" in kinds:
        return "low"
    return "none"


def assign_broad_components(row: dict[str, str], ruleset: RuleSet) -> frozenset[str]:
    """All distinct evaluable broad categories with evidence on this row.

    Unlike ``assign_broad_label``, multi-category hits are preserved (not collapsed
    to ``mixed-ambiguous``). Used for multi-domain composite labels.
    """
    cats: set[str] = set()
    for rule in ruleset.sorted_rules():
        if rule_matches(rule, row):
            cat = rule["category"]
            if cat not in NON_EVAL_LABELS:
                cats.add(cat)
    return frozenset(cats)


def assign_broad_label(row: dict[str, str], ruleset: RuleSet) -> BroadLabelResult:
    hits: list[tuple[dict[str, Any], list[str]]] = []
    for rule in ruleset.sorted_rules():
        ev = rule_matches(rule, row)
        if ev:
            hits.append((rule, ev))

    if not hits:
        if _row_has_evidence(row):
            label = ruleset.fallback.get("category", "mixed-ambiguous")
            rule_id = ""
            conf = "none"
            contrib = ""
        else:
            label = ruleset.fallback.get(
                "hypothetical_category", "hypothetical-uncharacterized",
            )
            rule_id = ""
            conf = "none"
            contrib = ""
        return BroadLabelResult(
            broad_label=label,
            broad_label_rule_id=rule_id,
            broad_label_confidence=conf,
            contributing_evidence=contrib,
            alternate_categories="",
            evaluation_eligible=label not in NON_EVAL_LABELS,
        )

    categories = {r["category"] for r, _ in hits}
    all_ev = [e for _, ev in hits for e in ev]
    rule_ids = "|".join(r["id"] for r, _ in hits)

    if len(categories) > 1:
        alts = "|".join(sorted(categories))
        return BroadLabelResult(
            broad_label="mixed-ambiguous",
            broad_label_rule_id=rule_ids,
            broad_label_confidence="none",
            contributing_evidence="|".join(all_ev[:20]),
            alternate_categories=alts,
            evaluation_eligible=False,
        )

    rule, ev = hits[0]
    alts = ""
    if len(hits) > 1:
        alts = "|".join(sorted({r["category"] for r, _ in hits[1:]}))

    return BroadLabelResult(
        broad_label=rule["category"],
        broad_label_rule_id=rule["id"],
        broad_label_confidence=_confidence_from_evidence(ev),
        contributing_evidence="|".join(ev),
        alternate_categories=alts,
        evaluation_eligible=rule["category"] not in NON_EVAL_LABELS,
    )


def _parse_rules_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)
    text = path.read_text()
    if path.suffix.lower() == ".json":
        return json.loads(text)
    if yaml is not None:
        return yaml.safe_load(text)
    json_path = path.with_suffix(".json")
    if json_path.is_file():
        return json.loads(json_path.read_text())
    raise RuntimeError(
        f"PyYAML not installed and no JSON fallback at {json_path}; "
        "pip install pyyaml or commit phase0/data/broad_label_rules.json",
    )


def _ruleset_from_raw(raw: dict[str, Any], source_path: Path) -> RuleSet:
    vocab = tuple(raw.get("vocabulary") or ())
    rules = list(raw.get("rules") or [])
    fallback = dict(raw.get("fallback") or {})

    for rule in rules:
        cat = rule.get("category")
        if cat not in vocab:
            raise ValueError(f"rule {rule.get('id')}: unknown category {cat!r}")
        if "id" not in rule or "evidence" not in rule:
            raise ValueError(f"malformed rule: {rule!r}")

    fb_cat = fallback.get("category")
    fb_hyp = fallback.get("hypothetical_category")
    if fb_cat not in vocab or fb_hyp not in vocab:
        raise ValueError("fallback categories must be in vocabulary")

    return RuleSet(
        schema_version=str(raw.get("schema_version", "")),
        vocabulary=vocab,
        rules=rules,
        fallback=fallback,
        rules_yaml_sha256=_sha256(source_path),
    )


def load_rules(path: Path) -> RuleSet:
    if path.suffix.lower() == ".json":
        return _ruleset_from_raw(_parse_rules_file(path), path)
    if path.is_file() and yaml is not None:
        return _ruleset_from_raw(_parse_rules_file(path), path)
    json_path = path.with_suffix(".json")
    if json_path.is_file():
        return _ruleset_from_raw(json.loads(json_path.read_text()), json_path)
    if path.is_file():
        return _ruleset_from_raw(_parse_rules_file(path), path)
    raise FileNotFoundError(path)
