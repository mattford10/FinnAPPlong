from unittest import TestCase

from backend.engine import sample_stocks
from backend.ratios import ratio_analysis


class RatioTests(TestCase):
    def stock(self, ticker, data, **extra):
        return dict(ticker=ticker, sector="Financials", source="Yahoo Finance", metrics=data, **extra)

    def test_uses_only_other_fresh_sources_and_normalizes_debt_percent(self):
        company = self.stock("X", {"debtToEquity": 175})
        peers = [self.stock(str(value), {"debtToEquity": value}) for value in (25, 50, 100, 150, 225)]
        stale = self.stock("STALE", {"debtToEquity": 500}, fundamentalsStale=True)
        sample = {"ticker": "SAMPLE", "sector": "Financials", "source": "Sample", "rank": 1}
        rows = ratio_analysis(company, [company, *peers, stale, sample])["ratios"]
        debt = next(row for row in rows if row["key"] == "debtToEquity")
        self.assertEqual((debt["value"], debt["median"], debt["peerCount"]), (1.75, 1, 5))
        self.assertEqual(debt["comparison"], "Above sector median")

    def test_estimates_are_labeled_and_unusable_multiples_are_unavailable(self):
        stock = self.stock("X", {"trailingPE": -6, "fcfYield": .025}, capEstimated=True,
                           factorEstimates={"trailingPE": 10, "profitMargins": .11})
        rows = {row["key"]: row for row in ratio_analysis(stock, [stock])["ratios"]}
        self.assertIsNone(rows["trailingPE"]["value"])
        self.assertEqual(rows["profitMargins"]["source"], "Estimated")
        self.assertEqual(rows["fcfYield"]["comparison"], "Estimate · no comparison")

    def test_all_sample_tickers_show_eight_labeled_values(self):
        stocks = sample_stocks()
        for stock in stocks:
            with self.subTest(ticker=stock["ticker"]):
                rows = ratio_analysis(stock, stocks)["ratios"]
                self.assertEqual(len(rows), 8)
                self.assertTrue(all(row["value"] is not None and row["source"] == "Sample · Estimated" for row in rows))
