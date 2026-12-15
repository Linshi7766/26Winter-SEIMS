import unittest

import numpy as np
import pandas as pd

try:
    from model_benchmark import MODEL_ORDER, build_series_frame, rolling_evaluate_one, summarize_metrics
    HAS_ML_DEPS = True
except ImportError:
    HAS_ML_DEPS = False


def synthetic_panel(n_months=60):
    months = pd.period_range("2021-01", periods=n_months, freq="M").astype(str)
    t = np.arange(n_months, dtype=float)
    y = 10.0 + 0.05 * t + 2.0 * np.sin(2.0 * np.pi * (t % 12) / 12.0)
    return pd.DataFrame({
        "month": months,
        "industry": "测试行业",
        "employer_share_pct": y,
        "coverage_flag": ["normal"] * n_months,
    })


@unittest.skipUnless(HAS_ML_DEPS, "ML dependencies (statsmodels/lightgbm/xgboost/sklearn) not installed in this Python")
class ModelBenchmarkTests(unittest.TestCase):
    def test_features_have_zero_future_leakage(self):
        df = synthetic_panel(60)
        f1 = build_series_frame(df, "测试行业", "employer_share_pct")
        rows1 = rolling_evaluate_one(f1, "测试行业", "employer_share_pct", "2025-01", "2025-02")

        # Mutate a future month (2025-06) dramatically; 2025-01 & 2025-02 predictions must be identical
        df2 = df.copy()
        df2.loc[df2["month"] == "2025-06", "employer_share_pct"] = 99999.0
        f2 = build_series_frame(df2, "测试行业", "employer_share_pct")
        rows2 = rolling_evaluate_one(f2, "测试行业", "employer_share_pct", "2025-01", "2025-02")

        self.assertEqual(len(rows1), 14)  # 2 months x 7 models
        self.assertEqual(rows1, rows2)

    def test_all_seven_models_produce_metrics(self):
        df = synthetic_panel(60)
        frame = build_series_frame(df, "测试行业", "employer_share_pct")
        rows = rolling_evaluate_one(frame, "测试行业", "employer_share_pct", "2025-01", "2025-03")
        metrics = summarize_metrics(rows)
        models_seen = {m["model"] for m in metrics if m["subset"] == "all_test_months"}
        self.assertEqual(models_seen, set(MODEL_ORDER))


if __name__ == "__main__":
    unittest.main()
