#!/usr/bin/env python3
"""QC note for remote_family slice (zero-id / missing-m8 risk).

Reads an existing ``remote_family_query_slice.tsv`` (+ optional histogram) and
writes ``remote_family_slice_qc.md`` for the coder/reviewer checklist.
Does not re-run MMseqs.

**Descriptive vs confirmatory**
- Running this on a slice from ``run_composition_weak_ac.sh`` (``--max-seqs 1000``
  but **without** ``--require-observed-pident``) is **descriptive QC**.
- A cleaner confirmatory slice requires
  ``sbatch submit/p0a/run_composition_weak_rebuild_a.sh``
  (``--require-observed-pident`` + re-eval; AC-sized resources).
  Light hygiene (``run_composition_weak_hygiene.sh``) no longer accepts
  ``REBUILD_REMOTE=1`` — that path timed out risk; use the rebuild script.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.provenance import git_head_sha, utc_now  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--slice", type=Path,
                   default=Path("phase0/reports/remote_family_query_slice.tsv"))
    p.add_argument("--histogram", type=Path,
                   default=Path("phase0/reports/remote_family_id_histogram.tsv"))
    p.add_argument("--provenance", type=Path, default=None,
                   help="Optional .provenance.json beside the slice.")
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/remote_family_slice_qc.md"))
    args = p.parse_args(argv)

    if not args.slice.is_file():
        print(f"ERROR: missing {args.slice}", file=sys.stderr)
        return 1

    with open(args.slice) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    n = len(rows)
    ids = [float(r["max_same_family_aa_id"]) for r in rows if r.get("max_same_family_aa_id") != ""]
    n_zero = sum(1 for v in ids if v <= 1e-12)
    frac_zero = n_zero / n if n else float("nan")

    sources = Counter(r.get("id_source", "unknown") for r in rows)
    has_m8_col = "n_m8_same_family_hits" in (rows[0] if rows else {})

    lines = [
        "# Remote-family slice QC",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        f"**slice:** `{args.slice}` (n={n})",
        "",
        "## Zero / missing-hit risk",
        "",
        "Absent MMseqs pairs were historically treated as 0% id (`pident.get(..., 0.0)`), "
        "which can admit queries that were merely **not searched enough** (`--max-seqs`), "
        "not truly remote.",
        "",
        "**Scope of this QC run:** descriptive check of whatever slice file is on disk. "
        "`run_composition_weak_ac.sh` raises `--max-seqs` to 1000 but does **not** pass "
        "`--require-observed-pident`. Treat that AC slice as **descriptive**. "
        "For a confirmatory cleaner slice, use "
        "`sbatch submit/p0a/run_composition_weak_rebuild_a.sh` "
        "(adds `--require-observed-pident` + re-eval; AC-sized SLURM envelope).",
        "",
        f"- **zero-id count:** {n_zero} / {n} (**{100 * frac_zero:.1f}%**)"
        if n and math.isfinite(frac_zero) else f"- zero-id: n={n}",
        f"- id_source counts: {dict(sources)}",
        f"- m8 hit column present: **{'yes' if has_m8_col else 'no (older slice)'}**",
        "",
    ]
    if frac_zero == frac_zero and frac_zero > 0.25:
        lines.append(
            "**Flag:** >25% zero-id — re-build with `--max-seqs 1000` "
            "(or higher) and/or `--require-observed-pident` before arguing "
            "pipeline error explains MoE≪BC3."
        )
    elif frac_zero == frac_zero and frac_zero <= 0.10:
        lines.append(
            "**OK:** zero-id fraction ≤10% — missing-m8 default is unlikely to "
            "explain a −15 pp MoE loss by itself."
        )
    else:
        lines.append(
            "**Caution:** non-trivial zero-id mass — inspect histogram; "
            "consider sensitivity rebuild."
        )
    lines.append("")

    if args.histogram.is_file():
        lines.extend([
            "## Id histogram",
            "",
            "| bin | n |",
            "|-----|--:|",
        ])
        with open(args.histogram) as f:
            for r in csv.DictReader(f, delimiter="\t"):
                lines.append(f"| {r.get('bin', '')} | {r.get('n', '')} |")
        lines.append("")

    prov = args.provenance or args.slice.with_suffix(".provenance.json")
    if prov.is_file():
        lines.extend(["## Provenance", "", "```", prov.read_text()[:1500], "```", ""])

    lines.extend([
        "## Coder checklist",
        "",
        "1. If zero-id pile is large → "
        "`sbatch submit/p0a/run_composition_weak_rebuild_a.sh` "
        "(`--require-observed-pident`); do **not** assume silent work-dir m8 reuse "
        "(pass `--pident-m8` / `PIDENT_M8=` explicitly to reuse).",
        "2. Optional exploratory: `--max-pident 30` (not confirmatory without addendum).",
        "3. Re-run Regime A retrieval only after slice change; do not reopen P0-B.",
        "4. Do not claim a new MoE win from descriptive AC QC alone.",
        "",
    ])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    args.output.with_suffix(".json").write_text(json.dumps({
        "n_slice": n,
        "n_zero_id": n_zero,
        "frac_zero_id": frac_zero,
        "id_source": dict(sources),
    }, indent=2) + "\n")
    print(f"wrote {args.output} frac_zero_id={frac_zero:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
