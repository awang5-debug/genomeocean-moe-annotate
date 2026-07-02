"""Codon table, translation, and CDS statistics (stdlib-only).

Bacterial / archaeal standard code (NCBI transl_table=11 for stop codons; the
codon-to-amino-acid mapping is the same as table 1 except that TTG and GTG may
serve as start codons — handled by callers when needed).
"""

from __future__ import annotations

import math
from collections import Counter


CODON_TABLE: dict[str, str] = {
    "TTT": "F", "TTC": "F", "TTA": "L", "TTG": "L",
    "CTT": "L", "CTC": "L", "CTA": "L", "CTG": "L",
    "ATT": "I", "ATC": "I", "ATA": "I", "ATG": "M",
    "GTT": "V", "GTC": "V", "GTA": "V", "GTG": "V",
    "TCT": "S", "TCC": "S", "TCA": "S", "TCG": "S",
    "CCT": "P", "CCC": "P", "CCA": "P", "CCG": "P",
    "ACT": "T", "ACC": "T", "ACA": "T", "ACG": "T",
    "GCT": "A", "GCC": "A", "GCA": "A", "GCG": "A",
    "TAT": "Y", "TAC": "Y", "TAA": "*", "TAG": "*",
    "CAT": "H", "CAC": "H", "CAA": "Q", "CAG": "Q",
    "AAT": "N", "AAC": "N", "AAA": "K", "AAG": "K",
    "GAT": "D", "GAC": "D", "GAA": "E", "GAG": "E",
    "TGT": "C", "TGC": "C", "TGA": "*", "TGG": "W",
    "CGT": "R", "CGC": "R", "CGA": "R", "CGG": "R",
    "AGT": "S", "AGC": "S", "AGA": "R", "AGG": "R",
    "GGT": "G", "GGC": "G", "GGA": "G", "GGG": "G",
}

# Canonical codon ordering (used by codon_usage_vector and by cds_vectors.npz
# schema). Alphabetical over ACGT gives a stable, reproducible order.
BASES = ("A", "C", "G", "T")
CODON_ORDER: tuple[str, ...] = tuple(
    b1 + b2 + b3 for b1 in BASES for b2 in BASES for b3 in BASES
)  # 64 codons

# Canonical amino acid ordering for aa composition vector (20 standard).
AA_ORDER: tuple[str, ...] = tuple("ACDEFGHIKLMNPQRSTVWY")

_RC = str.maketrans("ACGTNacgtn", "TGCANtgcan")


def revcomp(seq: str) -> str:
    return seq.translate(_RC)[::-1]


def translate(seq: str, stop_at_stop: bool = False) -> str:
    """Translate `seq` codon-by-codon using the standard table.

    Unknown codons (containing anything outside `ACGT`) yield `X`. When
    `stop_at_stop=True`, translation halts at the first `*` (excluding it from
    the output).
    """
    seq = seq.upper()
    out: list[str] = []
    for i in range(0, len(seq) - 2, 3):
        codon = seq[i:i + 3]
        aa = CODON_TABLE.get(codon, "X")
        if aa == "*" and stop_at_stop:
            break
        out.append(aa)
    return "".join(out)


def gc_content(seq: str) -> float:
    """Fraction G+C over ACGT sites (ignores ambiguous / non-standard bases)."""
    seq = seq.upper()
    gc = 0
    valid = 0
    for c in seq:
        if c in ("G", "C"):
            gc += 1
            valid += 1
        elif c in ("A", "T"):
            valid += 1
    return gc / valid if valid else 0.0


def gc3_content(seq: str) -> float:
    """Fraction G+C at the third codon position over full codons only."""
    seq = seq.upper()
    n_codons = len(seq) // 3
    gc = 0
    valid = 0
    for i in range(n_codons):
        c = seq[3 * i + 2]
        if c in ("G", "C"):
            gc += 1
            valid += 1
        elif c in ("A", "T"):
            valid += 1
    return gc / valid if valid else 0.0


def ambiguous_frac(seq: str) -> float:
    """Fraction of characters outside the ACGT alphabet (case-insensitive)."""
    if not seq:
        return 0.0
    seq = seq.upper()
    amb = sum(1 for c in seq if c not in ("A", "C", "G", "T"))
    return amb / len(seq)


def has_internal_stop(nt_seq: str) -> bool:
    """True iff the translated protein contains `*` before its final codon.

    Assumes `nt_seq` is a complete CDS in the correct frame (length % 3 == 0).
    Callers are responsible for checking length divisibility separately.
    """
    aa = translate(nt_seq)
    if not aa:
        return False
    # Trailing stop is expected and not "internal".
    body = aa[:-1] if aa.endswith("*") else aa
    return "*" in body


def has_terminal_stop(nt_seq: str) -> bool:
    """True iff the last codon translates to a stop."""
    if len(nt_seq) < 3:
        return False
    return CODON_TABLE.get(nt_seq[-3:].upper(), "") == "*"


def aa_shannon_entropy(protein_seq: str) -> float:
    """Shannon entropy of the amino-acid composition (natural log), a simple
    low-complexity signal used to flag CDSs for the low-complexity stress set.
    Maximum entropy for 20-aa is `log(20) ≈ 3.00`.
    """
    if not protein_seq:
        return 0.0
    counts = Counter(c for c in protein_seq if c in AA_ORDER)
    total = sum(counts.values())
    if not total:
        return 0.0
    h = 0.0
    for n in counts.values():
        p = n / total
        h -= p * math.log(p)
    return h


def codon_usage_vector(nt_seq: str) -> tuple[float, ...]:
    """Return a 64-tuple of codon frequencies in `CODON_ORDER`.

    Rows sum to 1 (or 0 if no complete standard-alphabet codons exist).
    """
    seq = nt_seq.upper()
    counts = [0] * 64
    total = 0
    idx = {codon: i for i, codon in enumerate(CODON_ORDER)}
    for i in range(0, len(seq) - 2, 3):
        codon = seq[i:i + 3]
        j = idx.get(codon)
        if j is not None:
            counts[j] += 1
            total += 1
    if total == 0:
        return tuple(0.0 for _ in range(64))
    return tuple(c / total for c in counts)


def aa_composition_vector(protein_seq: str) -> tuple[float, ...]:
    """Return a 20-tuple of amino-acid frequencies in `AA_ORDER`.

    Non-standard characters (X, *, U, O) are excluded from the denominator.
    """
    counts = [0] * 20
    total = 0
    idx = {aa: i for i, aa in enumerate(AA_ORDER)}
    for c in protein_seq:
        j = idx.get(c)
        if j is not None:
            counts[j] += 1
            total += 1
    if total == 0:
        return tuple(0.0 for _ in range(20))
    return tuple(c / total for c in counts)


def tetranucleotide_vector(nt_seq: str) -> tuple[float, ...]:
    """Return a 256-tuple of 4-mer frequencies in lexicographic order.

    K-mers containing non-standard bases are dropped from both numerator and
    denominator.
    """
    seq = nt_seq.upper()
    order: dict[str, int] = {}
    i = 0
    for b1 in BASES:
        for b2 in BASES:
            for b3 in BASES:
                for b4 in BASES:
                    order[b1 + b2 + b3 + b4] = i
                    i += 1

    counts = [0] * 256
    total = 0
    for i in range(len(seq) - 3):
        kmer = seq[i:i + 4]
        j = order.get(kmer)
        if j is not None:
            counts[j] += 1
            total += 1
    if total == 0:
        return tuple(0.0 for _ in range(256))
    return tuple(c / total for c in counts)
