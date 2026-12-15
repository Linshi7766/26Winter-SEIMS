import unittest

import pandas as pd

try:
    from did_policy_pilot import fit_event_study, fit_twfe_did
    HAS_SM = True
except ImportError:
    HAS_SM = False


def synthetic_did_panel(true_effect=2.5):
    months = [f"2024-{m:02d}" for m in range(7, 13)] + [f"2025-{m:02d}" for m in range(1, 11)]
    rows = []
    entity_fe = {"北京市": 6.0, "上海市": 2.0, "深圳市": 1.0, "杭州市": 3.0}
    for t_idx, month in enumerate(months):
        time_shock = 0.4 * (t_idx % 4) - 0.1 * t_idx
        post = 1.0 if month >= "2025-04" else 0.0
        for city, fe in entity_fe.items():
            treat = 1.0 if city == "北京市" else 0.0
            y = 5.0 + fe + time_shock + true_effect * treat * post
            rows.append({"month": month, "city": city, "employer_share_pct": y, "coverage_flag": "normal"})
    return pd.DataFrame(rows)


@unittest.skipUnless(HAS_SM, "statsmodels/pandas not installed in this Python")
class DidPolicyPilotTests(unittest.TestCase):
    def test_twfe_did_recovers_exact_treatment_effect(self):
        df = synthetic_did_panel(true_effect=2.5)
        res = fit_twfe_did(df, "city", "employer_share_pct", "2025-04", {"北京市"}, normal_only=True)
        self.assertAlmostEqual(res["did_coef"], 2.5, places=4)
        self.assertTrue(res["significant_5pct"])

    def test_event_study_has_zero_pretrends_and_exact_post_jump(self):
        df = synthetic_did_panel(true_effect=2.5)
        rows, pre_p = fit_event_study(df, "city", "employer_share_pct", "2025-04", {"北京市"}, k_min=-4, k_max=4, ref_k=-1)
        by_k = {r["rel_k"]: r["coef"] for r in rows}
        for k in (-4, -3, -2, -1):
            self.assertAlmostEqual(by_k[k], 0.0, places=4)
        for k in (0, 1, 2, 3, 4):
            self.assertAlmostEqual(by_k[k], 2.5, places=4)
        self.assertEqual(pre_p, 1.0)

    def test_event_study_with_noise_computes_finite_se_and_f_test(self):
        df = synthetic_did_panel(true_effect=2.5)
        # Deterministic small residual on control units so sigma^2 > 0
        df["employer_share_pct"] += [0.05 * ((i % 3) - 1) for i in range(len(df))]
        rows, pre_p = fit_event_study(df, "city", "employer_share_pct", "2025-04", {"北京市"}, k_min=-4, k_max=4, ref_k=-1)
        self.assertIsNotNone(pre_p)
        self.assertGreaterEqual(pre_p, 0.0)
        self.assertLessEqual(pre_p, 1.0)
        nonzero_ses = [r["se"] for r in rows if r["rel_k"] != -1]
        self.assertTrue(all(se > 0 for se in nonzero_ses))


if __name__ == "__main__":
    unittest.main()
