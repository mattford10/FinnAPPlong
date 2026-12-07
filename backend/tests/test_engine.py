import unittest
from datetime import date

import numpy as np

from backend.engine import (
    DEFENSIVE_SECTORS, GROWTH_SECTORS, PROFILES, UNIVERSE, backtest, business_days,
    close_metrics, model_portfolio, preset_weights, rebalance_at_close, sample_history,
    sample_stocks, score_stocks,
)


class RankingTests(unittest.TestCase):
    def test_missing_ratios_are_neutral_and_flagged(self):
        records = [
            {"ticker": "VALID", "sector": "Sector", "metrics": {"trailingPE": 12, "debtToEquity": 20}},
            {"ticker": "INVALID", "sector": "Sector", "metrics": {"trailingPE": -8, "debtToEquity": -5}},
        ]
        invalid = next(row for row in score_stocks(records) if row["ticker"] == "INVALID")
        self.assertEqual(invalid["score"], 50)
        self.assertEqual(invalid["factors"]["trailingPE"], 50)
        self.assertEqual(invalid["factorEstimates"]["trailingPE"], 12)
        self.assertIn("debtToEquity", invalid["estimated"])
        self.assertEqual(invalid["coverage"], 0)
        self.assertEqual(invalid["rating"], "Hold")
        self.assertTrue(invalid["ratingProvisional"])

    def test_valuation_scores_prefer_industry_comparable_ratios(self):
        records = [
            {"ticker": sector + str(i), "sector": sector, "metrics": {"trailingPE": base + i}}
            for sector, base in [("A", 10), ("B", 50)] for i in range(5)
        ]
        scored = {row["ticker"]: row for row in score_stocks(records)}
        self.assertEqual(scored["A0"]["factors"]["trailingPE"], 90)
        self.assertEqual(scored["B0"]["factors"]["trailingPE"], 90)
        self.assertEqual(scored["B0"]["factorPeerGroup"]["trailingPE"], "B")
        self.assertEqual(scored["B4"]["factors"]["trailingPE"], 10)

    def test_price_metrics_sort_observation_dates(self):
        days = business_days(date(2024, 1, 1), date(2024, 8, 1))
        prices = {str(day): 100 + i for i, day in enumerate(days)}
        values = close_metrics(dict(reversed(prices.items())))
        self.assertAlmostEqual(values["momentum"], (99 + len(prices)) / (len(prices) - 27) - 1)
        self.assertGreater(values["technical"], 0)

    def test_sample_series_is_stable_across_request_windows(self):
        first = sample_history("MSFT", date(2025, 12, 1), date(2026, 2, 1))
        second = sample_history("MSFT", date(2025, 12, 31), date(2026, 3, 1))
        self.assertEqual(first["2025-12-31"], 100)
        self.assertEqual(first["2026-01-05"], second["2026-01-05"])


class PortfolioTests(unittest.TestCase):
    def test_profiles_diversify_and_respect_weight_bounds(self):
        models = [model_portfolio(p, sample_stocks(), date(2026, 12, 7)) for p in PROFILES]
        self.assertLess(models[0]["risk"], models[1]["risk"])
        self.assertLess(models[1]["risk"], models[2]["risk"])
        self.assertGreater(sum(models[0]["sectors"].get(k, 0) for k in DEFENSIVE_SECTORS), 50)
        self.assertGreater(sum(models[2]["sectors"].get(k, 0) for k in GROWTH_SECTORS), 50)
        for model in models:
            assumptions = model["assumptions"]
            self.assertAlmostEqual(sum(row["weight"] for row in model["allocation"]), 100, places=2)
            self.assertTrue(all(assumptions["minimumWeight"] <= row["weight"] <= assumptions["maxPositionWeight"]
                                for row in model["allocation"]))
            self.assertTrue(all(weight <= assumptions["maxSectorWeight"] for weight in model["sectors"].values()))

    def test_presets_are_in_universe_and_independent_of_current_scores(self):
        for profile in PROFILES:
            self.assertAlmostEqual(sum(preset_weights(profile).values()), 1.0)
            self.assertFalse(preset_weights(profile).keys() - UNIVERSE.keys())

    def test_rebalance_fee_is_funded_by_trading_volume(self):
        holdings = np.array([800., 200.])
        target = np.array([.5, .5])
        remaining = rebalance_at_close(holdings, target, .01)
        self.assertAlmostEqual(remaining, 994)
        self.assertAlmostEqual(1000 - remaining, .01 * np.abs(remaining * target - holdings).sum())


class BacktestTests(unittest.TestCase):
    def test_unrebalanced_curve_matches_buy_and_hold_and_benchmarks(self):
        days = [str(day) for day in business_days(date(2023, 12, 1), date(2024, 2, 1))]
        split = next(i for i, day in enumerate(days) if day[:4] == "2024")
        prices = {
            "A": {d: 100 if i < split else 80 for i, d in enumerate(days)},
            "B": {d: 100 if i < len(days) - 1 else 140 for i, d in enumerate(days)},
        }
        result = backtest(prices, {"A": 1, "B": 1, "MISSING": 0}, {"Benchmark": "A"}, 1000, "none", 5, .02)
        self.assertAlmostEqual(result["stats"]["Portfolio"]["drawdown"], -10)
        self.assertAlmostEqual(result["stats"]["Portfolio"]["total"], 10)
        self.assertAlmostEqual(result["stats"]["Benchmark"]["total"], -20)
        self.assertEqual(result["annual"]["2023"]["Portfolio"], 0)
        self.assertEqual(result["annual"]["2024"]["Portfolio"], 10)
        self.assertEqual(result["curve"][-1]["Portfolio"], 1100)

    def test_constant_series_reports_undefined_sharpe(self):
        days = business_days(date(2025, 5, 1), date(2025, 8, 1))
        data = {"A": {str(day): 100 for day in days}}
        stats = backtest(data, {"A": 1}, {}, 1000, "monthly", 5, .02)["stats"]["Portfolio"]
        self.assertEqual(stats["total"], 0)
        self.assertIsNone(stats["sharpe"])

    def test_nonpositive_prices_raise_validation_error(self):
        days = business_days(date(2025, 5, 1), date(2025, 8, 1))
        with self.assertRaisesRegex(ValueError, "finite and positive"):
            backtest({"A": {str(day): 0 for day in days}}, {"A": 1}, {}, 1000, "none", 0, .02)


if __name__ == "__main__":
    unittest.main()
