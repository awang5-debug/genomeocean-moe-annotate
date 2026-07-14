#!/usr/bin/env python3
"""Aggregate composition-weak regime outcomes → pass / partial / fail.

Reads ``*.json`` sidecars from ``33_composition_weak_eval_summary.py``.
Primary confirmatory regime = ``remote_family`` (prereg § multiplicity).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.provenance import git_head_sha, utc_now  # noqa: E402

PRIMARY = "remote_family"
# Canonical Phase 1B names (no "bp" suffix). Schema docs may say short_fragment_900bp;
# accept that alias so decision does not mark B missing after a *_bp summary write.
ORDER = ["remote_family", "short_fragment_900", "short_fragment_600", "hypothetical_but_evidenced"]
REGIME_ALIASES = {
    "short_fragment_900bp": "short_fragment_900",
    "short_fragment_600bp": "short_fragment_600",
    "short_fragment_300bp": "short_fragment_300",  # not in ORDER; normalize if seen
}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--results-json", type=Path, action="append", default=[],
                   help="Repeatable paths to 33_* .json sidecars.")
    p.add_argument("--results-glob", default="phase0/reports/*_eval_summary.json")
    p.add_argument("--min-n", type=int, default=500)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/composition_weak_decision.md"))
    args = p.parse_args(argv)

    paths = list(args.results_json)
    if not paths:
        paths = sorted(Path().glob(args.results_glob))
    # also pick common names
    for name in (
        "remote_family_eval_summary.json",
        "hypothetical_evidenced_eval_summary.json",
        "short_fragment_600_eval_summary.json",
        "short_fragment_900_eval_summary.json",
    ):
        cand = Path("phase0/reports") / name
        if cand.is_file() and cand not in paths:
            paths.append(cand)

    results = []
    for path in paths:
        if not path.is_file():
            continue
        data = json.loads(path.read_text())
        data["_path"] = str(path)
        reg = data.get("regime")
        if reg in REGIME_ALIASES:
            data["regime"] = REGIME_ALIASES[reg]
            data["regime_alias_from"] = reg
        results.append(data)

    by_reg = {r.get("regime"): r for r in results if r.get("regime")}

    lines = [
        "# Composition-weak decision",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        "",
        "Prereg: `phase0/reports/phase1b_composition_weak_preregistration.md`",
        "",
        "## Regime table",
        "",
        "| regime | n_scored | hit@10 win | power (n≥500) | role |",
        "|--------|---------:|-----------:|--------------:|------|",
    ]

    wins = []
    for reg in ORDER:
        r = by_reg.get(reg)
        if not r:
            lines.append(f"| `{reg}` | — | — | — | missing |")
            continue
        n = int(r.get("n_scored") or 0)
        win = bool(r.get("hit_win"))
        if win:
            wins.append(reg)
        role = "PRIMARY" if reg == PRIMARY else "supporting"
        lines.append(
            f"| `{reg}` | {n} | {'YES' if win else 'no'} | "
            f"{'OK' if n >= args.min_n else 'low'} | {role} |"
        )

    primary = by_reg.get(PRIMARY)
    primary_win = bool(primary and primary.get("hit_win"))
    any_win = bool(wins)
    supporting_only = any_win and not primary_win

    if primary_win and primary and int(primary.get("n_scored") or 0) >= args.min_n:
        verdict = "Pass (niche found — Regime A)"
    elif primary_win:
        verdict = "Pass (niche) with **power waiver needed** (n<500 on A)"
    elif supporting_only:
        verdict = "Partial (supporting regime only — not confirmatory Pass)"
    elif not results:
        verdict = "Incomplete (no result JSON yet)"
    elif "short_fragment_900" not in by_reg and "short_fragment_600" not in by_reg:
        # A/C finished fail, B never run — path B incomplete but A closes confirmatory Fail
        if PRIMARY in by_reg and not primary_win:
            verdict = (
                "Fail on finished arms (A±C); Regime B still **incomplete** "
                "(not a fragment Fail)"
            )
        else:
            verdict = "Incomplete (B missing; A not decisive)"
    else:
        verdict = "Fail (no regime met hit@10 win rule)"

    lines.extend([
        "",
        f"## Verdict: **{verdict}**",
        "",
        "### Binding constraints",
        "",
        "- Confirmatory Pass requires Regime **A** (`remote_family`) under prereg multiplicity, "
        "unless science lead files a dated addendum.",
        "- **Do not scale to P0-B** from this document alone — even on Pass.",
        "- Phase 1 full-pool negatives remain standing.",
        "",
        "### Inputs",
        "",
    ])
    for r in results:
        lines.append(f"- `{r.get('_path')}` regime=`{r.get('regime')}`")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.output}")
    print(f"VERDICT={verdict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
