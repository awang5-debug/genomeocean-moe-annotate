"""Regression tests for phase0 milestone sign-off fusion logic."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT))

from lib.paired_stats import fusion_verdict  # noqa: E402


def _load_signoff():
    path = _ROOT / "p0a" / "24_phase0_milestone_signoff.py"
    spec = importlib.util.spec_from_file_location("milestone_signoff", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestFusionVerdict(unittest.TestCase):
    def test_aggregate_plus_ci_crosses_zero_is_inconclusive(self):
        self.assertEqual(
            fusion_verdict(aggregate_positive=True, ci_lo=-0.0061, p_sign=0.56),
            "fusion_inconclusive",
        )

    def test_supported_requires_ci_and_p(self):
        self.assertEqual(
            fusion_verdict(aggregate_positive=True, ci_lo=0.001, p_sign=0.01),
            "fusion_supported",
        )

    def test_negative_when_aggregate_not_positive(self):
        self.assertEqual(
            fusion_verdict(aggregate_positive=False, ci_lo=0.01, p_sign=0.01),
            "fusion_negative",
        )


class TestSignoffHybridParsing(unittest.TestCase):
    def test_parse_closeout_hybrid_row(self):
        mod = _load_signoff()
        sample = """
| split | identity | n | delta | 95% CI | wins/losses/ties | p(sign) |
| leave_genus | hard | 5063 | 0.0026 | [-0.0061, 0.0109] | 252/239/4572 | 0.5574 |
"""
        parsed = mod._hybrid_paired_from_md(sample, split="leave_genus", identity="hard")
        self.assertIsNotNone(parsed)
        delta, lo, hi, p = parsed
        self.assertAlmostEqual(delta, 0.0026)
        self.assertAlmostEqual(lo, -0.0061)
        self.assertAlmostEqual(hi, 0.0109)
        self.assertAlmostEqual(p, 0.5574)
        self.assertEqual(
            fusion_verdict(aggregate_positive=True, ci_lo=lo, p_sign=p),
            "fusion_inconclusive",
        )


if __name__ == "__main__":
    unittest.main()
