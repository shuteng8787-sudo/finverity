import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import oracle


class TestDefiRiskOracle(unittest.TestCase):
    def test_peg_grades(self):
        self.assertEqual(oracle.peg_grade(5), "A+")
        self.assertEqual(oracle.peg_grade(25), "A")
        self.assertEqual(oracle.peg_grade(60), "B")
        self.assertEqual(oracle.peg_grade(120), "C")
        self.assertEqual(oracle.peg_grade(300), "F")

    def test_normalize_stablecoins_filters_and_computes_bps(self):
        assets = [
            {"symbol": "USDT", "name": "Tether", "pegType": "peggedUSD", "circulating": {"peggedUSD": 1e11}, "price": 1.0005},
            {"symbol": "DEPEG", "name": "BadUSD", "pegType": "peggedUSD", "circulating": {"peggedUSD": 1e8}, "price": 0.97},
            {"symbol": "EURC", "name": "Euro", "pegType": "peggedEUR", "circulating": {"peggedEUR": 1e8}, "price": 1.0},
        ]
        out = oracle.normalize_stablecoins(assets)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["peg_grade"], "A+")
        self.assertEqual(out[1]["peg_grade"], "F")
        self.assertEqual(out[1]["deviation_bps"], 300.0)

    def test_missing_price_is_unknown_not_a_plus(self):
        assets = [
            {"symbol": "NOPRICE", "name": "MissingUSD", "pegType": "peggedUSD", "circulating": {"peggedUSD": 1e8}, "price": None},
        ]
        out = oracle.normalize_stablecoins(assets)
        self.assertEqual(len(out), 1)
        self.assertIsNone(out[0]["price_usd"])
        self.assertIsNone(out[0]["deviation_bps"])
        self.assertEqual(out[0]["peg_grade"], "UNKNOWN")

    def test_lending_drain_penalizes_health(self):
        protos = [
            {"slug": "aave-v3", "name": "Aave V3", "category": "Lending", "tvl": 2e10, "change_1d": 0.5, "change_7d": 2.0},
            {"slug": "morpho", "name": "Morpho", "category": "Lending", "tvl": 5e9, "change_1d": -12.0, "change_7d": -25.0},
        ]
        out = oracle.normalize_lending_protocols(protos)
        self.assertEqual(out[0]["health_score"], 100)
        self.assertEqual(out[1]["health_score"], 30)

    def test_yield_spike_detector(self):
        pools = [
            {"project": "p1", "chain": "Base", "symbol": "USDC", "stablecoin": True, "tvlUsd": 2e6, "apy": 35.5},
            {"project": "p2", "chain": "Base", "symbol": "USDC", "stablecoin": True, "tvlUsd": 50000, "apy": 99.0},
            {"project": "p3", "chain": "Base", "symbol": "ETH", "stablecoin": False, "tvlUsd": 1e7, "apy": 40.0},
        ]
        spikes = oracle.detect_yield_spikes(pools)
        self.assertEqual(len(spikes), 1)
        self.assertEqual(spikes[0]["project"], "p1")


if __name__ == "__main__":
    unittest.main()
