#!/usr/bin/env bash
# Download frozen Phase 2 panel genomes (science lead / LRC).
#
# REQUIRED — point outputs at LRC scratch:
#   export PHASE2_FASTA_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/fasta
#   export PHASE2_GFF_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/gff3
#
# Usage:
#   bash phase0/p0a/fetch_phase2_panel_genomes.sh              # dry-run (validates SHA + URLs)
#   bash phase0/p0a/fetch_phase2_panel_genomes.sh --smoke 2    # download 2 genomes as preflight
#   bash phase0/p0a/fetch_phase2_panel_genomes.sh --run        # full 150; asserts every ID present
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PANEL="${PHASE2_PANEL:-${REPO}/phase0/data/phase2_panel_genomes.tsv}"
EXPECTED_SHA="${PHASE2_PANEL_SHA256:-0ee71c349a405025ac779bfa6733496887e115b245a5546e3944bda04b946449}"
OUT_FASTA="${PHASE2_FASTA_DIR:-}"
OUT_GFF="${PHASE2_GFF_DIR:-}"

MODE="dry"   # dry | run | smoke
SMOKE_N=0
if [[ "${1:-}" == "--run" ]]; then
  MODE="run"
elif [[ "${1:-}" == "--smoke" ]]; then
  MODE="smoke"
  SMOKE_N="${2:?--smoke requires N (e.g. --smoke 2)}"
fi

if [[ -z "${OUT_FASTA}" || -z "${OUT_GFF}" ]]; then
  echo "ERROR: set PHASE2_FASTA_DIR and PHASE2_GFF_DIR (prefer LRC scratch)." >&2
  echo "Example:" >&2
  echo "  export PHASE2_FASTA_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/fasta" >&2
  echo "  export PHASE2_GFF_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/gff3" >&2
  exit 1
fi

case "${OUT_FASTA}" in
  /clusterfs/*)
    if [[ "${PHASE2_ALLOW_CLUSTERFS_DOWNLOAD:-}" != "1" ]]; then
      echo "ERROR: PHASE2_FASTA_DIR is under /clusterfs (Dori). Use LRC scratch or set PHASE2_ALLOW_CLUSTERFS_DOWNLOAD=1" >&2
      exit 1
    fi
    ;;
esac

if ! command -v curl >/dev/null 2>&1; then
  echo "ERROR: curl not found on PATH" >&2
  exit 1
fi

# Prefer PYTHON if set; else python3.11 then python3
if [[ -z "${PYTHON:-}" ]]; then
  if command -v python3.11 >/dev/null 2>&1; then
    PYTHON=python3.11
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON=python3
  else
    echo "ERROR: need python3.11 or python3" >&2
    exit 1
  fi
fi

mkdir -p "${OUT_FASTA}" "${OUT_GFF}"
export PANEL EXPECTED_SHA OUT_FASTA OUT_GFF MODE SMOKE_N
"${PYTHON}" <<'PY'
from __future__ import annotations

import csv
import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

panel = Path(os.environ["PANEL"])
expected = os.environ["EXPECTED_SHA"].strip().lower()
out_fa = Path(os.environ["OUT_FASTA"])
out_gff = Path(os.environ["OUT_GFF"])
mode = os.environ["MODE"]
smoke_n = int(os.environ.get("SMOKE_N") or 0)

if not panel.is_file():
    print(f"ERROR: missing panel {panel}", file=sys.stderr)
    sys.exit(1)

h = hashlib.sha256()
with open(panel, "rb") as f:
    for chunk in iter(lambda: f.read(1 << 20), b""):
        h.update(chunk)
got = h.hexdigest()
if got != expected:
    print(
        f"ERROR: panel sha256 mismatch\n  got  {got}\n  want {expected}",
        file=sys.stderr,
    )
    sys.exit(1)
print(f"# panel sha256 OK ({got[:16]}…)", flush=True)

rows = list(csv.DictReader(open(panel), delimiter="\t"))
if len(rows) != 150:
    print(f"ERROR: panel has {len(rows)} rows; want 150", file=sys.stderr)
    sys.exit(1)

ids = [r.get("genome_id") or r["assembly_accession"] for r in rows]
if len(set(ids)) != 150:
    print("ERROR: genome_id / accession not unique", file=sys.stderr)
    sys.exit(1)

jobs: list[tuple[str, str, str, Path]] = []  # gid, kind, url, dest
bad_rows: list[str] = []
for r in rows:
    ftp = (r.get("ftp_path") or "").rstrip("/")
    gid = r.get("genome_id") or r["assembly_accession"]
    if not ftp or ftp == "na":
        bad_rows.append(f"{gid}: no ftp_path")
        continue
    if not ftp.startswith("https://"):
        bad_rows.append(f"{gid}: ftp_path must be https:// (got {ftp[:32]}…)")
        continue
    stem = ftp.split("/")[-1]
    fa_url = f"{ftp}/{stem}_genomic.fna.gz"
    gff_url = f"{ftp}/{stem}_genomic.gff.gz"
    jobs.append((gid, "fna", fa_url, out_fa / f"{gid}.fna.gz"))
    jobs.append((gid, "gff", gff_url, out_gff / f"{gid}.gff.gz"))

if bad_rows:
    print("ERROR: invalid panel rows:", file=sys.stderr)
    for line in bad_rows:
        print(f"  {line}", file=sys.stderr)
    sys.exit(1)

if len(jobs) != 300:
    print(f"ERROR: expected 300 download jobs, got {len(jobs)}", file=sys.stderr)
    sys.exit(1)

work = jobs
if mode == "smoke":
    if smoke_n <= 0:
        print("ERROR: --smoke N must be positive", file=sys.stderr)
        sys.exit(1)
    # first N genomes → 2N files
    keep_ids = {r.get("genome_id") or r["assembly_accession"] for r in rows[:smoke_n]}
    work = [j for j in jobs if j[0] in keep_ids]
    print(f"# SMOKE mode: {smoke_n} genomes ({len(work)} files)", flush=True)

print(f"# {len(rows)} panel genomes → fasta={out_fa} gff={out_gff}", flush=True)
print(f"# mode={mode} jobs_this_invocation={len(work)}", flush=True)

if mode == "dry":
    for gid, kind, url, dest in work:
        print(
            f"curl -fL --retry 5 --retry-delay 2 -o {dest} {url}",
            flush=True,
        )
    print("# dry-run OK; next: --smoke 2 then --run", flush=True)
    sys.exit(0)


def download_atomic(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".partial")
    if tmp.exists():
        tmp.unlink()
    cmd = [
        "curl", "-fL", "--retry", "5", "--retry-delay", "2",
        "--connect-timeout", "30", "--max-time", "600",
        "-o", str(tmp), url,
    ]
    try:
        subprocess.check_call(cmd)
    except subprocess.CalledProcessError:
        if tmp.exists():
            tmp.unlink()
        raise
    if not tmp.is_file() or tmp.stat().st_size <= 0:
        if tmp.exists():
            tmp.unlink()
        raise RuntimeError(f"empty download for {url}")
    tmp.replace(dest)


failures: list[str] = []
for i, (gid, kind, url, dest) in enumerate(work, start=1):
    if dest.is_file() and dest.stat().st_size > 0:
        print(f"# [{i}/{len(work)}] cached {dest.name}", flush=True)
        continue
    print(f"# [{i}/{len(work)}] fetch {dest.name}", flush=True)
    try:
        download_atomic(url, dest)
    except Exception as exc:
        failures.append(f"{gid}/{kind}: {exc}")
    time.sleep(0.25)

if failures:
    print(f"ERROR: {len(failures)} download failures:", file=sys.stderr)
    for line in failures[:30]:
        print(f"  {line}", file=sys.stderr)
    if len(failures) > 30:
        print(f"  … +{len(failures) - 30} more", file=sys.stderr)
    sys.exit(1)

# Completeness: every expected ID for this mode, not a raw directory glob
want_ids = sorted({j[0] for j in work})
missing_fa = [gid for gid in want_ids if not (out_fa / f"{gid}.fna.gz").is_file()
              or (out_fa / f"{gid}.fna.gz").stat().st_size <= 0]
missing_gff = [gid for gid in want_ids if not (out_gff / f"{gid}.gff.gz").is_file()
               or (out_gff / f"{gid}.gff.gz").stat().st_size <= 0]
n_fa_ok = len(want_ids) - len(missing_fa)
n_gff_ok = len(want_ids) - len(missing_gff)
print(f"# counts for this mode: fasta={n_fa_ok}/{len(want_ids)} gff={n_gff_ok}/{len(want_ids)}", flush=True)
if missing_fa or missing_gff:
    print("ERROR: missing files after download", file=sys.stderr)
    for gid in missing_fa[:10]:
        print(f"  missing fasta {gid}", file=sys.stderr)
    for gid in missing_gff[:10]:
        print(f"  missing gff {gid}", file=sys.stderr)
    sys.exit(1)

if mode == "run" and (n_fa_ok != 150 or n_gff_ok != 150):
    print(
        f"ERROR: full run expected 150/150; got fasta={n_fa_ok} gff={n_gff_ok}",
        file=sys.stderr,
    )
    sys.exit(1)

print(f"# download complete ({mode}): fasta={n_fa_ok} gff={n_gff_ok}", flush=True)
PY
