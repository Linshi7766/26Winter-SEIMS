import unittest

from rolling_backtest import metric, predict_one, rolling


def rows_with_relation(n=9):
    return [{
        "target_month": f"2025-{number:02d}", "lag1": float(number * 3),
        "actual": 2.0 + 3.0 * number * 3 + 5.0 * (number % 2),
        "policy_prev": float(number % 2), "policy_3m": float(number % 2),
    } for number in range(1, n + 1)]


class RollingTests(unittest.TestCase):
    def test_naive_uses_last_month_without_fitting(self):
        prediction, coefficient = predict_one(rows_with_relation()[5], [], None)
        self.assertEqual(prediction, 18.0)
        self.assertIsNone(coefficient)

    def test_fitted_model_needs_three_past_months(self):
        rows = rows_with_relation()
        self.assertEqual(predict_one(rows[2], rows[:2], "policy_prev"), (None, None))
        prediction, coefficient = predict_one(rows[3], rows[:3], "policy_prev")
        self.assertAlmostEqual(prediction, rows[3]["actual"])
        self.assertAlmostEqual(coefficient, 5.0)

    def test_forecast_does_not_change_when_a_later_month_changes(self):
        rows = rows_with_relation()
        before = rolling(rows, "ols_lag1_policy_prev", "policy_prev")[3]["prediction"]
        rows[6] = dict(rows[6], actual=99999.0)
        after = rolling(rows, "ols_lag1_policy_prev", "policy_prev")[3]["prediction"]
        self.assertEqual(before, after)

    def test_earlier_targets_are_not_predicted_before_there_is_history(self):
        items = rolling(rows_with_relation(), "ols_lag1", "")
        self.assertEqual([item["prediction"] for item in items[:3]], [None, None, None])
        self.assertIsNotNone(items[3]["prediction"])

    def test_metric_reports_only_usable_months(self):
        items = rolling(rows_with_relation(), "ols_lag1", "")
        result = metric(items, ("main", "core", "ols_lag1"))
        self.assertEqual(result["months"], 6)
        self.assertEqual(result["training_months_first"], 3)
        self.assertEqual(result["training_months_last"], 8)


if __name__ == "__main__":
    unittest.main()
