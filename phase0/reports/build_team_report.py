#!/usr/bin/env python3
"""Build shareable team report: figures + self-contained HTML + PPTX.

Usage (from repo root or this directory):
    python phase0/reports/build_team_report.py

Outputs (in phase0/reports/):
    team_status_report.html  — single file, embedded figures, print-to-PDF friendly
    team_status_report.pptx  — slide deck (## headings → slides)
    figures/*.png            — regenerated charts
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
MD_SRC = HERE / "team_status_report.md"
MD_BUILD = HERE / "_team_status_report_build.md"
CSS = HERE / "team_status_report.css"
HTML_OUT = HERE / "team_status_report.html"
PPTX_OUT = HERE / "team_status_report.pptx"
GENERATE = HERE / "generate_team_status_report.py"

YAML_HEADER = """---
title: "MoE Retrieval Annotator — Team Status Report"
author: "Phase 0 · genomeocean-moe-j"
date: "2026-07-06 (final results)"
---

"""


def run(cmd: list[str], *, cwd: Path) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True)


def main() -> int:
    if not MD_SRC.is_file():
        print(f"ERROR: missing {MD_SRC}", file=sys.stderr)
        return 1

    # 1) Regenerate figures from current data
    run([sys.executable, str(GENERATE)], cwd=HERE)

    # 2) Pandoc input with title metadata
    body = MD_SRC.read_text(encoding="utf-8")
    MD_BUILD.write_text(YAML_HEADER + body, encoding="utf-8")

    pandoc = "pandoc"
    try:
        subprocess.run([pandoc, "--version"], capture_output=True, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        print("ERROR: pandoc not found — install pandoc for HTML/PPTX export", file=sys.stderr)
        return 1

    # 3) Self-contained HTML (figures embedded as base64)
    html_cmd = [
        pandoc,
        str(MD_BUILD),
        "-o", str(HTML_OUT),
        "--standalone",
        "--self-contained",
        "--toc",
        "--toc-depth=2",
        "--metadata", "pagetitle=MoE Retrieval Annotator — Team Status Report",
    ]
    if CSS.is_file():
        html_cmd.extend(["--css", str(CSS)])
    run(html_cmd, cwd=HERE)

    # 4) PowerPoint slide deck
    run([
        pandoc,
        str(MD_BUILD),
        "-o", str(PPTX_OUT),
        "-t", "pptx",
        "--slide-level=2",
    ], cwd=HERE)

    MD_BUILD.unlink(missing_ok=True)

    print()
    print("Built:")
    print(f"  HTML (share / print-to-PDF): {HTML_OUT}")
    print(f"  PPTX (present in PowerPoint): {PPTX_OUT}")
    print(f"  Figures:                     {HERE / 'figures'}")
    print()
    print("Tip: open the HTML in a browser → File → Print → Save as PDF")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
