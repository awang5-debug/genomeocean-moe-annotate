"""Open plain or gzip-compressed text files for FASTA/GFF readers."""

from __future__ import annotations

import gzip
from pathlib import Path
from typing import TextIO


def open_text(source) -> tuple[TextIO, bool]:
    """Return ``(file_obj, should_close)`` for a path or already-open handle.

    Paths ending in ``.gz`` are opened with ``gzip.open`` in text mode.
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        if path.name.endswith(".gz"):
            return gzip.open(path, "rt", encoding="utf-8", errors="replace"), True
        return open(path, "r", encoding="utf-8", errors="replace"), True
    return source, False
