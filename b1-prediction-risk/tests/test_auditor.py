import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import auditor


class TestPredictionRuleAuditor(unittest.TestCase):
    def test_clean_objective_market_gets_grade_a(self):
        market = {
            "id": "1",
            "slug": "fed-rate-cut",
            "question": "Will the Fed cut rates by at least 25 bps?",
            "description": "Resolves YES if the FOMC target range lower bound decreases by at least 25 bps as published at https://www.federalreserve.gov before 2027-01-31 23:59 UTC (rounded to nearest 1 bps).",
            "resolutionSource": "https://www.federalreserve.gov",
            "outcomePrices": '["0.42", "0.58"]',
            "volume24hr": "50000",
            "volumeNum": "250000",
        }
        res = auditor.audit_market_rules(market)
        self.assertEqual(res["grade"], "A")
        self.assertEqual(res["dispute_risk"], "low")
        self.assertEqual(res["safety_score"], 100)

    def test_ambiguous_uma_trap_flagged(self):
        market = {
            "id": "2",
            "slug": "fuzzy-event",
            "question": "Will Token X exceed $10 soon?",
            "description": "This resolves YES if it is widely reported by credible reports and at our sole discretion roughly reaches the mark.",
            "outcomePrices": '["0.65", "0.35"]',
            "volume24hr": "200000",
            "volumeNum": "2500000",
        }
        res = auditor.audit_market_rules(market)
        codes = {f["code"] for f in res["flags"]}
        self.assertIn("AMBIGUOUS_REPORTING", codes)
        self.assertIn("DISCRETIONARY_CLAUSE", codes)
        self.assertIn("MISSING_PRIMARY_URL", codes)
        self.assertIn("NUMERIC_BOUNDARY_GAP", codes)
        self.assertIn("HIGH_STAKES_DISPUTE_EXPOSURE", codes)
        self.assertEqual(res["dispute_risk"], "high")
        self.assertEqual(res["grade"], "F")

    def test_affiliate_ref_appended(self):
        res = auditor.audit_market_rules({"id": "3", "slug": "demo-mkt", "question": "Test?", "description": "At https://example.com UTC."}, affiliate_ref="finverity")
        self.assertIn("r=finverity", res["url"])


if __name__ == "__main__":
    unittest.main()
