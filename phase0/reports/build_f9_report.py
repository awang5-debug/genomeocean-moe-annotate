#!/usr/bin/env python3
"""Build F9 experiment report (md + html + pptx)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MD = HERE / "f9_experiment_report.md"
HTML = HERE / "f9_experiment_report.html"
PPTX = HERE / "f9_experiment_report.pptx"
GEN = HERE / "generate_f9_experiment_report.py"


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, cwd=HERE, check=True)


def main() -> int:
    run([sys.executable, str(GEN)])
    run(["pandoc", str(MD), "-o", str(HTML), "--standalone", "--self-contained", "--toc"])
    run(["pandoc", str(MD), "-o", str(PPTX), "-t", "pptx", "--slide-level=2"])
    print(f"Built: {HTML}")
    print(f"Built: {PPTX}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
