import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import collector


class TestCrossBorderFilings(unittest.TestCase):
    def test_hkex_classification_and_normalization(self):
        raw = [
            {
                "STOCK_CODE": "00700",
                "STOCK_NAME": "TENCENT",
                "TITLE": "Next Day Disclosure Return - Share Buy-back",
                "SHORT_TEXT": "Next Day Disclosure Returns<br/>",
                "DATE_TIME": "22/12/2026 18:30",
                "FILE_LINK": "/listedco/listconews/sehk/2026/1222/demo.pdf",
            },
            {
                "STOCK_CODE": "09988",
                "STOCK_NAME": "BABA-W",
                "TITLE": "Disclosure of Interests - Substantial Shareholder",
                "SHORT_TEXT": "SDI Filing",
                "DATE_TIME": "22/12/2026 19:00",
                "FILE_LINK": "/listedco/listconews/sehk/2026/1222/sdi.pdf",
            },
        ]
        recs = collector.normalize_hkex_records(raw)
        self.assertEqual(len(recs), 2)
        self.assertEqual(recs[0]["category"], "share_buyback_or_return")
        self.assertTrue(recs[0]["url"].startswith("https://www1.hkexnews.hk/"))
        self.assertEqual(recs[1]["category"], "insider_or_equity")
        self.assertEqual(len(recs[0]["sha256"]), 16)

    def test_sec_cluster_aggregation(self):
        hits = [
            {"_source": {"display_names": ["CEO Doe", "Acme Corp (ACME)"], "file_date": "2026-12-20", "form": "4"}},
            {"_source": {"display_names": ["CFO Roe", "Acme Corp (ACME)"], "file_date": "2026-12-22", "form": "4"}},
            {"_source": {"display_names": ["Dir Poe", "Beta Inc (BETA)"], "file_date": "2026-12-21", "form": "4"}},
        ]
        clusters = collector.aggregate_sec_form4_clusters(hits)
        self.assertEqual(clusters[0]["issuer"], "Acme Corp (ACME)")
        self.assertEqual(clusters[0]["filing_count"], 2)
        self.assertEqual(clusters[0]["latest_file_date"], "2026-12-22")

    def test_render_html(self):
        snap = {
            "generated_at": "2026-12-22T16:00:00Z",
            "snapshot_sha256": "deadbeef12345678",
            "hkex_count": 1,
            "hkex_buyback_count": 1,
            "sec_form4_total": 100,
            "hkex_filings": [{"stock_code": "00700", "stock_name": "TENCENT", "category": "share_buyback_or_return", "title": "Buy-back", "published_hkt": "22/12/2026", "url": "https://example.com"}],
            "sec_form4_clusters": [{"issuer": "Acme Corp", "filing_count": 3, "latest_file_date": "2026-12-22"}],
        }
        doc = collector.render_html(snap)
        self.assertIn("TENCENT", doc)
        self.assertIn("Acme Corp", doc)


if __name__ == "__main__":
    unittest.main()
