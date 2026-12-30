import csv
import unittest
from pathlib import Path

from integrate_software_policy_jobs import (
    DEFAULT_POLICY_MONTHLY_CSV,
    build_integration,
    prev_month,
    read_csv_utf8,
)


class TestIntegrateSoftwarePolicyJobs(unittest.TestCase):
    def test_unique_monthly_grain_and_no_job_double_counting(self):
        integrated, events, active_intervals, summary = build_integration()
        self.assertEqual(len(integrated), 18)
        keys = {(r["month"], r["industry"], r["region"], r["job_group"]) for r in integrated}
        self.assertEqual(len(keys), 18)
        self.assertTrue(all(r["alignment_granularity"] == "行业" for r in integrated))

        # Exact PR #13 reconciliation (zero duplicate summation across multi-policy months)
        self.assertEqual(sum(int(r["java_title_valid_jd"]) for r in integrated), 3439)
        self.assertEqual(sum(int(r["narrow_backend_jd"]) for r in integrated), 137)
        self.assertEqual(sum(int(r["verified_total"]) for r in integrated), 45)
        self.assertEqual(sum(int(r["verified_watermark_dedup"]) for r in integrated), 39)
        self.assertEqual(sum(int(r["agent_verified"]) for r in integrated), 7)
        self.assertEqual(sum(int(r["rag_verified"]) for r in integrated), 5)

        # Exact PR #14 reconciliation
        self.assertEqual(sum(int(r["policy_new_count"]) for r in integrated), 82)
        self.assertEqual(len(events), 82)
        self.assertEqual(len({e["policy_id"] for e in events}), 82)
        self.assertTrue(all(e["source_url"].startswith("http") for e in events))
        self.assertEqual(summary["total_policies_54m"], 240)
        self.assertEqual(summary["unknown_start_at_2025_12"], 212)
        self.assertEqual(summary["explicit_active_at_2025_12"], 4)
        self.assertEqual(summary["open_active_at_2025_12"], 26)
        self.assertEqual(summary["terminated_at_2025_12"], 2)
        self.assertEqual(len(active_intervals), 27)

    def test_lag1m_features_have_no_future_leakage(self):
        integrated, _, _, _ = build_integration()
        pm_by_m = {r["month"]: r for r in read_csv_utf8(DEFAULT_POLICY_MONTHLY_CSV)}
        for r in integrated:
            lm = prev_month(str(r["month"]))
            self.assertEqual(r["lag1m_month"], lm)
            ref = pm_by_m[lm]
            self.assertEqual(r["lag1m_policy_new_count"], int(ref["全部_新增公开"]))
            self.assertEqual(r["lag1m_explicit_active"], int(ref["全部_明确在期"]))
            self.assertEqual(r["lag1m_open_active"], int(ref["全部_开放期限情景"]))
            self.assertEqual(r["lag1m_unknown_start"], int(ref["全部_起点不明"]))

    def test_half_year_aggregates_and_review_flags(self):
        integrated, _, _, summary = build_integration()
        p = summary["periods"]
        self.assertEqual(p["2024-H2"]["policy_new"], 29)
        self.assertEqual(p["2025-H1"]["policy_new"], 26)
        self.assertEqual(p["2025-H2"]["policy_new"], 27)
        self.assertAlmostEqual(p["2024-H2"]["verified_pct"], 1.00, places=2)
        self.assertAlmostEqual(p["2025-H1"]["verified_pct"], 0.65, places=2)
        self.assertAlmostEqual(p["2025-H2"]["verified_pct"], 3.08, places=2)

        for r in integrated:
            if str(r["month"]) <= "2024-12":
                self.assertEqual(r["java_review_status"], "ai_assisted_2024h2_pending_human_check")
            else:
                self.assertEqual(r["java_review_status"], "pr11_first_pass")

    def test_bom_safe_csv_read(self):
        rows = read_csv_utf8(DEFAULT_POLICY_MONTHLY_CSV)
        self.assertEqual(len(rows), 54)
        self.assertIn("month", rows[0])
        self.assertNotIn("\ufeffmonth", rows[0])


if __name__ == "__main__":
    unittest.main()
