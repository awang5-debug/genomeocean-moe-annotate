#!/usr/bin/env python3
"""Compare BLAST / DIAMOND-ultra ceiling arms to sealed MoE/BC3 on DIAMOND gaps.

Emits contingency tables stratified by DIAMOND gap phenotype. Non-product:
never authorizes MoE Pass or DIAMOND_MoE_BC3.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from collections import Counter, defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("compare_blast_moe")

FORBIDDEN = [
    "moe_product_pass",
    "DIAMOND_MoE_BC3",
    "blast_proves_moe_useless_without_bc3",
    "softer_blast_voting",
]


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _truthy(raw: str) -> bool:
    return str(raw).strip().lower() in {"1", "true", "yes"}


def _qid(row: dict[str, str]) -> str:
    return (row.get("query_cds_id") or row.get("cds_id") or "").strip()


def index_preds(rows: list[dict[str, str]], method: str | None = None) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in rows:
        if method is not None:
            m = (r.get("method") or "").strip()
            if m and m != method:
                continue
        qid = _qid(r)
        if qid:
            out[qid] = r
    return out


# Sequence arms: called/correct require is_gap==0 (57 bitscore+qcov+topk).
# MoE/BC3 keep sealed abstain semantics. hit_rate always uses n_raw_hits>0.
SEQUENCE_ARMS = frozenset({"BLAST_gap", "DIAMOND_ultra_gap"})


def broad_correct(
    row: dict[str, str] | None,
    *,
    sequence_arm: bool = False,
) -> bool | None:
    if not row:
        return None
    true = (row.get("true_broad_label") or "").strip()
    if not true or true in NON_EVAL_LABELS:
        return None
    if sequence_arm:
        # Traditional fill: must clear gap gates; soft abstain=0 alone is not enough
        if _truthy(row.get("is_gap", "1")):
            return False
        if _truthy(row.get("abstain", "")):
            return False
    elif _truthy(row.get("abstain", "")):
        return False
    pred = (row.get("predicted_broad_label") or "").strip()
    if not pred:
        return None if not sequence_arm else False
    return pred == true


def has_raw_hit(row: dict[str, str] | None) -> bool:
    if not row:
        return False
    try:
        return int(float(row.get("n_raw_hits", "0") or 0)) > 0
    except ValueError:
        return False


def _is_called(row: dict[str, str] | None, *, sequence_arm: bool) -> bool:
    if not row:
        return False
    pred = (row.get("predicted_broad_label") or "").strip()
    if not pred:
        return False
    if sequence_arm:
        return not _truthy(row.get("is_gap", "1"))
    return not _truthy(row.get("abstain", ""))


def contingency(
    ids: list[str],
    a: dict[str, dict],
    b: dict[str, dict],
    *,
    a_sequence: bool = False,
    b_sequence: bool = False,
) -> dict:
    """a vs b on broad correctness among evaluable pairs."""
    both = a_only = b_only = neither = 0
    n_eval = 0
    for qid in ids:
        ca = broad_correct(a.get(qid), sequence_arm=a_sequence)
        cb = broad_correct(b.get(qid), sequence_arm=b_sequence)
        if ca is None or cb is None:
            continue
        n_eval += 1
        if ca and cb:
            both += 1
        elif ca and not cb:
            a_only += 1
        elif cb and not ca:
            b_only += 1
        else:
            neither += 1
    return {
        "n_evaluable": n_eval,
        "both_correct": both,
        "a_only": a_only,
        "b_only": b_only,
        "neither": neither,
    }


def arm_summary(
    ids: list[str],
    preds: dict[str, dict],
    *,
    sequence_arm: bool = False,
) -> dict:
    n = len(ids)
    n_raw = sum(1 for q in ids if has_raw_hit(preds.get(q)))
    n_call = 0
    n_ok = 0
    n_eval = 0
    for q in ids:
        r = preds.get(q)
        ok = broad_correct(r, sequence_arm=sequence_arm)
        if ok is None:
            continue
        n_eval += 1
        if _is_called(r, sequence_arm=sequence_arm):
            n_call += 1
        if ok:
            n_ok += 1
    return {
        "n": n,
        "n_with_raw_hit": n_raw,
        "hit_rate": (n_raw / n) if n else 0.0,
        "n_evaluable": n_eval,
        "n_called": n_call,
        "n_correct": n_ok,
        "precision_among_called": (n_ok / n_call) if n_call else None,
        "coverage": (n_call / n_eval) if n_eval else 0.0,
        "call_gate": "is_gap==0" if sequence_arm else "abstain==0",
    }


def interpret_primary(blast: dict, moe: dict, ultra: dict | None) -> dict:
    """Provisional decision-table language for no_raw_alignment primary stratum.

    Thresholds (hit_rate≥0.25, coverage≥0.15, etc.) are heuristics for triage —
    not locked science. Sequence-arm coverage/precision must use is_gap==0.
    """
    b_hit = blast.get("hit_rate") or 0.0
    b_cov = blast.get("coverage") or 0.0
    notes = []
    decision = "incomplete"
    if b_hit >= 0.25 and b_cov >= 0.15:
        decision = "under_searched_gaps"
        notes.append(
            "BLAST recovers alignments/calls on many no_raw_alignment gaps — "
            "DIAMOND-sensitive under-search is plausible; MoE wins here may not "
            "be non-homology biology."
        )
    elif b_hit < 0.10 and b_cov < 0.10:
        decision = "hard_cases_remain"
        notes.append(
            "BLAST ≈ empty like DIAMOND on no_raw_alignment — not explained by "
            "DIAMOND speed tradeoff alone; MoE complementarity remains allowed "
            "as non-product research."
        )
    else:
        decision = "mixed_recovery"
        notes.append("Partial BLAST recovery; report strata without product claims.")

    if ultra:
        u_hit = ultra.get("hit_rate") or 0.0
        if u_hit >= 0.8 * b_hit and b_hit >= 0.25:
            notes.append(
                "DIAMOND-ultra recovers similarly to BLAST — prefer ultra-DIAMOND "
                "as traditional fill before invoking NCBI BLAST cost."
            )
        elif b_hit - u_hit >= 0.15:
            notes.append(
                "BLAST recovers beyond DIAMOND-ultra — true BLAST ceiling gap "
                "relative to DIAMOND modes."
            )

    return {
        "decision": decision,
        "notes": notes,
        "thresholds_are_provisional_heuristics": True,
        "threshold_policy": (
            "hit_rate>=0.25 & coverage>=0.15 (and ultra contrasts) are provisional "
            "triage heuristics, not locked science"
        ),
        "product_pass_authorized": False,
        "moe_as_default_gap_filler": False,
    }


def build_package(
    *,
    cohort_ids: list[str],
    phenotypes: dict[str, str],
    arms: dict[str, dict[str, dict]],
    provenance: dict | None,
) -> dict:
    by_pheno: dict[str, list[str]] = defaultdict(list)
    for qid in cohort_ids:
        by_pheno[phenotypes.get(qid) or "unknown"].append(qid)

    strata = {}
    for pheno, ids in sorted(by_pheno.items(), key=lambda x: -len(x[1])):
        arm_blocks = {
            name: arm_summary(
                ids, preds, sequence_arm=(name in SEQUENCE_ARMS),
            )
            for name, preds in arms.items()
        }
        contig = {}
        if "BLAST_gap" in arms and "MoE_gap" in arms:
            contig["BLAST_vs_MoE"] = contingency(
                ids, arms["BLAST_gap"], arms["MoE_gap"],
                a_sequence=True, b_sequence=False,
            )
            contig["BLAST_vs_MoE"]["a_name"] = "BLAST_gap"
            contig["BLAST_vs_MoE"]["b_name"] = "MoE_gap"
        if "BLAST_gap" in arms and "BC3_gap" in arms:
            contig["BLAST_vs_BC3"] = contingency(
                ids, arms["BLAST_gap"], arms["BC3_gap"],
                a_sequence=True, b_sequence=False,
            )
            contig["BLAST_vs_BC3"]["a_name"] = "BLAST_gap"
            contig["BLAST_vs_BC3"]["b_name"] = "BC3_gap"
        if "MoE_gap" in arms and "BC3_gap" in arms:
            contig["MoE_vs_BC3"] = contingency(
                ids, arms["MoE_gap"], arms["BC3_gap"],
                a_sequence=False, b_sequence=False,
            )
            contig["MoE_vs_BC3"]["a_name"] = "MoE_gap"
            contig["MoE_vs_BC3"]["b_name"] = "BC3_gap"
        if "BLAST_gap" in arms and "DIAMOND_ultra_gap" in arms:
            contig["BLAST_vs_DIAMOND_ultra"] = contingency(
                ids, arms["BLAST_gap"], arms["DIAMOND_ultra_gap"],
                a_sequence=True, b_sequence=True,
            )
            contig["BLAST_vs_DIAMOND_ultra"]["a_name"] = "BLAST_gap"
            contig["BLAST_vs_DIAMOND_ultra"]["b_name"] = "DIAMOND_ultra_gap"
        strata[pheno] = {
            "n": len(ids),
            "arms": arm_blocks,
            "contingency": contig,
        }

    primary = strata.get("no_raw_alignment") or {}
    primary_interp = interpret_primary(
        (primary.get("arms") or {}).get("BLAST_gap") or {},
        (primary.get("arms") or {}).get("MoE_gap") or {},
        (primary.get("arms") or {}).get("DIAMOND_ultra_gap"),
    )

    return {
        "claim": "blast_gap_ceiling_compare",
        "workstream": "C",
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "n_cohort": len(cohort_ids),
        "phenotype_counts": dict(Counter(phenotypes.get(q, "unknown") for q in cohort_ids)),
        "strata": strata,
        "primary_stratum": "no_raw_alignment",
        "primary_interpretation": primary_interp,
        "product_pass_authorized": False,
        "moe_as_default_gap_filler": False,
        "ceiling_provenance": provenance,
        "claim_boundary": (
            "Workstream C: sequence-search ceiling on DIAMOND gaps vs MoE/BC3. "
            "Does not authorize MoE Pass or DIAMOND_MoE_BC3. Primary science = "
            "no_raw_alignment; postmask_shortfall is not a DIAMOND-speed failure."
        ),
        "forbidden": FORBIDDEN,
    }


def render_md(pkg: dict) -> str:
    pi = pkg.get("primary_interpretation") or {}
    lines = [
        "# Workstream C — BLAST ceiling on DIAMOND gaps vs MoE",
        "",
        f"**n_cohort:** `{pkg.get('n_cohort')}`  ",
        f"**primary stratum:** `{pkg.get('primary_stratum')}`  ",
        f"**primary decision:** `{pi.get('decision')}`  ",
        f"**product_pass_authorized:** `{pkg.get('product_pass_authorized')}`  ",
        f"**moe_as_default_gap_filler:** `{pkg.get('moe_as_default_gap_filler')}`",
        "",
        "## Claim boundary",
        "",
        pkg.get("claim_boundary", ""),
        "",
        "## Primary interpretation (`no_raw_alignment`)",
        "",
        f"**thresholds provisional:** `{pi.get('thresholds_are_provisional_heuristics')}`  ",
        f"**threshold policy:** {pi.get('threshold_policy', '')}",
        "",
    ]
    for n in pi.get("notes") or []:
        lines.append(f"- {n}")
    lines.extend(["", "## Phenotype counts", ""])
    for k, v in sorted((pkg.get("phenotype_counts") or {}).items(), key=lambda x: -x[1]):
        lines.append(f"- `{k}`: {v}")

    lines.extend(["", "## Strata", ""])
    for pheno, block in (pkg.get("strata") or {}).items():
        lines.append(f"### `{pheno}` (n={block.get('n')})")
        lines.append("")
        lines.append("| arm | hit_rate | coverage | precision@called | n_correct |")
        lines.append("|-----|---------:|---------:|-----------------:|----------:|")
        for name, arm in (block.get("arms") or {}).items():
            prec = arm.get("precision_among_called")
            prec_s = f"{prec:.3f}" if isinstance(prec, float) else "—"
            lines.append(
                f"| `{name}` | {arm.get('hit_rate', 0):.3f} | "
                f"{arm.get('coverage', 0):.3f} | {prec_s} | {arm.get('n_correct')} |"
            )
        lines.append("")
        for cname, c in (block.get("contingency") or {}).items():
            lines.append(
                f"- `{cname}`: both={c.get('both_correct')} "
                f"a_only={c.get('a_only')} b_only={c.get('b_only')} "
                f"neither={c.get('neither')} (n_eval={c.get('n_evaluable')})"
            )
        lines.append("")

    lines.extend(["## Forbidden", ""])
    for fb in pkg.get("forbidden") or []:
        lines.append(f"- `{fb}`")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cohort-ids", type=Path, required=True)
    p.add_argument("--cohort-phenotypes", type=Path, required=True)
    p.add_argument("--blast-predictions", type=Path, default=None)
    p.add_argument("--diamond-ultra-predictions", type=Path, default=None)
    p.add_argument("--moe-predictions", type=Path, required=True)
    p.add_argument("--bc3-predictions", type=Path, required=True)
    p.add_argument("--moe-method", default="MoE_gap")
    p.add_argument("--bc3-method", default="BC3_aa")
    p.add_argument(
        "--ceiling-provenance",
        type=Path,
        default=None,
    )
    p.add_argument(
        "--output",
        type=Path,
        default=Path("phase0/reports/blast_gap_ceiling.md"),
    )
    p.add_argument(
        "--team-reviews-copy",
        type=Path,
        default=Path("team_reviews/artifacts/blast_gap_ceiling.md"),
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (args.cohort_ids, args.cohort_phenotypes, args.moe_predictions, args.bc3_predictions):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    cohort_ids = []
    for r in _rows(args.cohort_ids):
        qid = (r.get("cds_id") or r.get("query_cds_id") or "").strip()
        if qid:
            cohort_ids.append(qid)
    phenotypes = {
        (r.get("cds_id") or "").strip(): (r.get("gap_phenotype") or "").strip()
        for r in _rows(args.cohort_phenotypes)
        if r.get("cds_id")
    }

    arms: dict[str, dict[str, dict]] = {}
    if args.blast_predictions and args.blast_predictions.is_file():
        arms["BLAST_gap"] = index_preds(_rows(args.blast_predictions), "BLAST_gap")
        if not arms["BLAST_gap"]:
            arms["BLAST_gap"] = index_preds(_rows(args.blast_predictions), None)
    if args.diamond_ultra_predictions and args.diamond_ultra_predictions.is_file():
        arms["DIAMOND_ultra_gap"] = index_preds(
            _rows(args.diamond_ultra_predictions), "DIAMOND_ultra_gap",
        )
        if not arms["DIAMOND_ultra_gap"]:
            arms["DIAMOND_ultra_gap"] = index_preds(
                _rows(args.diamond_ultra_predictions), None,
            )
    arms["MoE_gap"] = index_preds(_rows(args.moe_predictions), args.moe_method)
    if not arms["MoE_gap"]:
        arms["MoE_gap"] = index_preds(_rows(args.moe_predictions), None)
    arms["BC3_gap"] = index_preds(_rows(args.bc3_predictions), args.bc3_method)
    if not arms["BC3_gap"]:
        arms["BC3_gap"] = index_preds(_rows(args.bc3_predictions), None)

    prov = None
    if args.ceiling_provenance and args.ceiling_provenance.is_file():
        prov = json.loads(args.ceiling_provenance.read_text())

    pkg = build_package(
        cohort_ids=cohort_ids,
        phenotypes=phenotypes,
        arms=arms,
        provenance=prov,
    )
    pkg["inputs"] = {
        "cohort_ids_sha256": file_sha256(args.cohort_ids),
        "moe_predictions_sha256": file_sha256(args.moe_predictions),
        "bc3_predictions_sha256": file_sha256(args.bc3_predictions),
        "blast_predictions_sha256": (
            file_sha256(args.blast_predictions)
            if args.blast_predictions and args.blast_predictions.is_file() else None
        ),
    }

    md = render_md(pkg)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(md + "\n")
    args.output.with_suffix(".json").write_text(
        json.dumps(pkg, indent=2, sort_keys=True) + "\n"
    )
    if args.team_reviews_copy and str(args.team_reviews_copy) != "none":
        args.team_reviews_copy.parent.mkdir(parents=True, exist_ok=True)
        args.team_reviews_copy.write_text(md + "\n")
        args.team_reviews_copy.with_suffix(".json").write_text(
            json.dumps(pkg, indent=2, sort_keys=True) + "\n"
        )
    LOG.info(
        "wrote %s decision=%s",
        args.output, (pkg.get("primary_interpretation") or {}).get("decision"),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
