import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import forecaster
import metaculus_adapter


class TestForecastingEngine(unittest.TestCase):
    def test_calibration_shrinks_toward_half(self):
        p_cal, rat = forecaster.calibrate_probability(0.95, 1000.0, 120)
        self.assertLess(p_cal, 0.95)
        self.assertGreaterEqual(p_cal, 0.01)
        self.assertLessEqual(p_cal, 0.99)
        self.assertIn("shrinkage=", rat)

    def test_brier_score_math(self):
        # Perfect forecasts -> 0.0
        self.assertEqual(forecaster.compute_brier_score([(1.0, 1.0), (0.0, 0.0)]), 0.0)
        # Uniform 0.5 -> 0.25
        self.assertEqual(forecaster.compute_brier_score([(0.5, 1.0), (0.5, 0.0)]), 0.25)
        self.assertIsNone(forecaster.compute_brier_score([]))

    def test_commitment_hash_deterministic(self):
        h1 = forecaster.commitment_hash("2026-12-22", "abc", 0.55, "reason")
        h2 = forecaster.commitment_hash("2026-12-22", "abc", 0.55, "reason")
        h3 = forecaster.commitment_hash("2026-12-22", "abc", 0.56, "reason")
        self.assertEqual(h1, h2)
        self.assertNotEqual(h1, h3)

    def test_metaculus_dry_run_without_token(self):
        res = metaculus_adapter.submit_forecast(12345, 0.62, "test comment")
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "dry_run")


if __name__ == "__main__":
    unittest.main()
