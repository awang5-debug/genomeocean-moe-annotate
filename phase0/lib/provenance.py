"""Provenance JSON helpers (stdlib-only)."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_head_sha(repo_root: Path | str | None = None) -> str | None:
    """Return the git HEAD SHA for `repo_root`, or None if git is missing / the
    directory isn't a git repo."""
    try:
        out = subprocess.run(
            ["git", "-C", str(repo_root or "."), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        if out.returncode == 0:
            return out.stdout.strip() or None
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return None


def file_sha256(path: Path | str, chunk_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            buf = f.read(chunk_size)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def write_provenance_json(
    out_path: Path | str,
    *,
    extraction_script: str,
    seed: int,
    input_annotations: list[dict],
    tool_versions: dict[str, str] | None = None,
    extra: dict | None = None,
) -> None:
    """Write a canonical provenance JSON per `cds_metadata.md` §Provenance."""
    doc: dict = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(Path(__file__).resolve().parents[2]),
        "extraction_script": extraction_script,
        "seed": seed,
        "python_version": sys.version.split()[0],
        "host": os.uname().nodename if hasattr(os, "uname") else None,
        "input_annotations": input_annotations,
        "tool_versions": tool_versions or {},
        "genetic_code": 11,
    }
    if extra:
        doc.update(extra)
    with open(out_path, "w") as f:
        json.dump(doc, f, indent=2, sort_keys=False)
        f.write("\n")
