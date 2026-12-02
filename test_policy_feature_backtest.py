import unittest

from policy_feature_backtest import (
    build_rows, fit_predict, leave_one_out, load_policy, run, solve,
)
from recruitment_baseline import month_offset


def solved_policy():
    months = {}
    for number in range(1, 13):
        months[f"2024-{number:02d}"] = {"review_status": "reviewed", "include": [], "hold": []}
    months["2024-04"]["include"] = ["a"]
    months["2024-06"]["hold"] = ["b"]
    return months


def solved_recruitment():
    values = [10, 12, 11, 20, 15, 13, 14, 16, 15, 17, 30, 26, 28]
    return {f"2024-{number:02d}": value for number, value in enumerate(values[:12], start=1)} | {"2025-01": values[12]}


class SolveTests(unittest.TestCase):
    def test_recovers_exact_coefficients(self):
        matrix = [[3.0, 6.0, 3.0], [6.0, 14.0, 6.0], [3.0, 6.0, 14.0]]
        rhs = [12.0, 26.0, 23.0]
        self.assertEqual(solve(matrix, rhs), [1.0, 1.0, 1.0])

    def test_returns_none_for_duplicate_columns(self):
        self.assertIsNone(solve([[2.0, 2.0], [2.0, 2.0]], [4.0, 4.0]))

    def test_predicts_a_known_line(self):
        training = [([1.0, float(x), float(p)], 2.0 + 3.0 * x - 5.0 * p) for x, p in ((1, 0), (2, 0), (3, 1), (4, 1))]
        prediction, coefficient = fit_predict(training, [1.0, 5.0, 1.0])
        self.assertAlmostEqual(prediction, 12.0)
        self.assertAlmostEqual(coefficient, -5.0)


class RowTests(unittest.TestCase):
    def test_skips_target_month_after_an_unreviewed_policy_month(self):
        policy = solved_policy()
        policy["2024-03"]["review_status"] = "unreviewed"
        rows, skipped = build_rows(solved_recruitment(), policy, "2024-04", "2024-05", False)
        self.assertEqual([row["target_month"] for row in rows], ["2024-05"])
        self.assertEqual([item["target_month"] for item in skipped], ["2024-04"])

    def test_hold_events_count_only_in_the_wide_scenario(self):
        narrow, _ = build_rows(solved_recruitment(), solved_policy(), "2024-07", "2024-07", False)
        wide, _ = build_rows(solved_recruitment(), solved_policy(), "2024-07", "2024-07", True)
        self.assertEqual((narrow[0]["policy_prev"], wide[0]["policy_prev"]), (0, 1))

    def test_three_month_feature_needs_three_reviewed_months(self):
        rows, _ = build_rows(solved_recruitment(), solved_policy(), "2024-04", "2024-05", False)
        self.assertEqual([row["policy_3m"] for row in rows], [0, 1])


class ModelTests(unittest.TestCase):
    def make_rows(self, policy_of):
        return [{"target_month": f"2025-{number:02d}", "lag1": float(number * 3),
                 "actual": 2.0 + 3.0 * number * 3 - 5.0 * policy_of(number), "policy_prev": float(policy_of(number)),
                 "policy_3m": float(policy_of(number))} for number in range(1, 9)]

    def test_policy_term_is_recovered_when_the_relation_is_exact(self):
        for row, prediction, coefficient in leave_one_out(self.make_rows(lambda n: n % 2), "policy_prev"):
            self.assertAlmostEqual(prediction, row["actual"])
            self.assertAlmostEqual(coefficient, -5.0)

    def test_constant_policy_feature_is_reported_as_unidentifiable(self):
        predictions = leave_one_out(self.make_rows(lambda n: 0), "policy_prev")
        self.assertEqual([prediction for _, prediction, _ in predictions], [None] * 8)

    def test_run_reports_both_scenarios_on_the_same_months(self):
        recruitment = solved_recruitment()
        monthly, predictions, metrics, summary = run(recruitment, solved_policy(), "2024-04", "2025-01")
        naive = [m for m in metrics if m["model"] == "naive_last" and m["window"] == "prev_month_window"]
        self.assertEqual({m["scenario"] for m in naive}, {"main", "wide"})
        for entry in naive:
            months = entry["months"]
            targets = summary[entry["scenario"]]["target_months"]
            expected = sum(abs(recruitment[row] - recruitment[month_offset(row, -1)]) for row in targets) / months
            self.assertAlmostEqual(entry["mae"], round(expected, 4))
        self.assertIn("2024-07", summary["wide"]["target_months_with_previous_month_policy"])
        self.assertNotIn("2024-07", summary["main"]["target_months_with_previous_month_policy"])
        self.assertTrue(any(row["model"] == "ols_lag1_policy_3m" for row in predictions))
        self.assertEqual(sum(row["included_events"] for row in monthly), 1)


class LoadingTests(unittest.TestCase):
    def test_events_join_their_publication_month(self):
        events = [
            {"city": "北京市", "industry": "软件和信息技术服务业", "decision": "include",
             "published_date": "2025-08-08", "policy_id": "x"},
            {"city": "北京市", "industry": "软件和信息技术服务业", "decision": "hold",
             "published_date": "2025-01-20", "policy_id": "y"},
            {"city": "北京市", "industry": "软件和信息技术服务业", "decision": "exclude",
             "published_date": "2025-02-01", "policy_id": "z"},
        ]
        coverage = [{"policy_month": "2025-01", "review_status": "reviewed"},
                    {"policy_month": "2025-08", "review_status": "reviewed"}]
        policy = load_policy(events, coverage)
        self.assertEqual(policy["2025-08"], {"review_status": "reviewed", "include": ["x"], "hold": []})
        self.assertEqual(policy["2025-01"]["hold"], ["y"])
        self.assertNotIn("z", policy["2025-01"]["include"] + policy["2025-01"]["hold"])


if __name__ == "__main__":
    unittest.main()
