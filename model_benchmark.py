"""7-model rolling-origin benchmark on the standardized clean recruitment panel.

Models (matching team benchmark table):
1. naive_last     : 上月值预测（最简单基线）
2. seasonal_naive : 去年同期预测（季节性基线）
3. moving_avg_3   : 移动平均（平滑趋势，过去 3 个月均值）
4. sarima         : SARIMA（时间序列分析）
5. ridge          : 岭回归（线性预测）
6. lightgbm       : LightGBM（非线性预测）
7. xgboost        : XGBoost（对照实验）

Strict no-leakage guarantee:
For every target month t, all lag/rolling features and model parameters are computed
solely from observations strictly prior to month t.
"""

import argparse
import csv
import json
import math
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from statsmodels.tsa.statespace.sarimax import SARIMAX
from xgboost import XGBRegressor

ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "outputs" / "clean-panel-v0.1" / "national_industry_monthly.csv"
DEFAULT_OUTPUT = ROOT / "outputs" / "benchmark-v0.1"

DEFAULT_INDUSTRIES = (
    "软件和信息技术服务业",
    "计算机、通信和其他电子设备制造业",
    "医药制造业",
    "汽车制造业",
    "电气机械和器材制造业",
)
DEFAULT_TARGETS = ("employer_share_pct", "industry_share_pct", "dedup_postings")

MODEL_LABELS = {
    "naive_last": "上月值预测",
    "seasonal_naive": "去年同期预测",
    "moving_avg_3": "移动平均(3月)",
    "sarima": "SARIMA",
    "ridge": "岭回归",
    "lightgbm": "LightGBM",
    "xgboost": "XGBoost",
}
MODEL_ORDER = tuple(MODEL_LABELS.keys())

FEATURE_COLS = [
    "lag_1", "lag_2", "lag_3", "lag_6", "lag_12",
    "roll_mean_3", "roll_mean_6", "roll_mean_12", "roll_std_3",
    "mom_diff_1", "month_sin", "month_cos", "prev_low_cov",
]


def build_series_frame(df, industry, target):
    """Build a strictly chronologically ordered monthly frame for one (industry, target)."""
    sub = df[df["industry"] == industry].copy()
    if sub.empty:
        raise ValueError(f"Industry not found: {industry}")
    sub = sub.sort_values("month").reset_index(drop=True)
    # Build complete monthly calendar between first and last month so lag_12 is exact
    all_months = pd.period_range(sub["month"].iloc[0], sub["month"].iloc[-1], freq="M").astype(str)
    full = pd.DataFrame({"month": all_months}).merge(sub, on="month", how="left")
    full["y"] = full[target].astype(float)
    full["is_low_cov"] = (full["coverage_flag"].fillna("low_coverage") == "low_coverage").astype(float)
    full["month_num"] = full["month"].str.slice(5, 7).astype(int)

    # Strictly past-only features (shift >= 1)
    y = full["y"]
    full["lag_1"] = y.shift(1)
    full["lag_2"] = y.shift(2)
    full["lag_3"] = y.shift(3)
    full["lag_6"] = y.shift(6)
    full["lag_12"] = y.shift(12)
    full["roll_mean_3"] = y.shift(1).rolling(3, min_periods=3).mean()
    full["roll_mean_6"] = y.shift(1).rolling(6, min_periods=6).mean()
    full["roll_mean_12"] = y.shift(1).rolling(12, min_periods=12).mean()
    full["roll_std_3"] = y.shift(1).rolling(3, min_periods=3).std(ddof=0)
    full["mom_diff_1"] = full["lag_1"] - full["lag_2"]
    full["month_sin"] = np.sin(2.0 * np.pi * full["month_num"] / 12.0)
    full["month_cos"] = np.cos(2.0 * np.pi * full["month_num"] / 12.0)
    full["prev_low_cov"] = full["is_low_cov"].shift(1)
    return full


def predict_sarima(y_hist):
    """Fit SARIMA on past history only and forecast 1 step ahead."""
    series = pd.Series(y_hist, dtype=float).ffill().bfill()
    if len(series) < 24:
        return float(series.iloc[-1])
    candidates = [
        ((1, 1, 1), (1, 0, 0, 12)),
        ((1, 0, 1), (1, 0, 0, 12)),
        ((1, 1, 0), (0, 0, 0, 0)),
    ]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for order, seasonal_order in candidates:
            try:
                model = SARIMAX(
                    series,
                    order=order,
                    seasonal_order=seasonal_order,
                    enforce_stationarity=False,
                    enforce_invertibility=False,
                )
                fitted = model.fit(disp=False, maxiter=100)
                pred = float(fitted.forecast(steps=1).iloc[0])
                if math.isfinite(pred):
                    return max(0.0, pred)
            except Exception:
                continue
    return max(0.0, float(series.iloc[-1]))


def predict_tabular(model_name, X_train, y_train, X_test):
    """Fit a tabular regressor on past rows only and return 1-step prediction."""
    if model_name == "ridge":
        reg = make_pipeline(
            StandardScaler(),
            RidgeCV(alphas=np.array([0.1, 1.0, 5.0, 10.0, 50.0, 100.0])),
        )
    elif model_name == "lightgbm":
        reg = LGBMRegressor(
            n_estimators=80,
            max_depth=3,
            num_leaves=7,
            learning_rate=0.05,
            min_child_samples=8,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.8,
            reg_lambda=5.0,
            random_state=42,
            n_jobs=1,
            verbosity=-1,
        )
    elif model_name == "xgboost":
        reg = XGBRegressor(
            n_estimators=80,
            max_depth=3,
            learning_rate=0.05,
            min_child_weight=5,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_lambda=5.0,
            random_state=42,
            n_jobs=1,
            verbosity=0,
        )
    else:
        raise ValueError(f"Unknown tabular model: {model_name}")

    reg.fit(X_train, y_train)
    pred = float(reg.predict(X_test)[0])
    return max(0.0, pred)


def rolling_evaluate_one(frame, industry, target, test_start="2024-01", test_end="2025-12"):
    """Run strict expanding-window 1-step-ahead rolling forecast for all 7 models."""
    test_indices = frame.index[(frame["month"] >= test_start) & (frame["month"] <= test_end)].tolist()
    pred_rows = []

    for idx in test_indices:
        row = frame.loc[idx]
        if pd.isna(row["y"]):
            continue
        hist = frame.iloc[:idx]
        valid_train = hist.dropna(subset=["y", *FEATURE_COLS])
        if len(valid_train) < 24 or row[FEATURE_COLS].isna().any():
            continue

        X_train = valid_train[FEATURE_COLS].to_numpy(dtype=float)
        y_train = valid_train["y"].to_numpy(dtype=float)
        X_test = row[FEATURE_COLS].to_numpy(dtype=float).reshape(1, -1)
        y_hist = hist["y"].dropna().to_numpy(dtype=float)

        preds = {
            "naive_last": max(0.0, float(row["lag_1"])),
            "seasonal_naive": max(0.0, float(row["lag_12"])),
            "moving_avg_3": max(0.0, float(row["roll_mean_3"])),
            "sarima": predict_sarima(y_hist),
            "ridge": predict_tabular("ridge", X_train, y_train, X_test),
            "lightgbm": predict_tabular("lightgbm", X_train, y_train, X_test),
            "xgboost": predict_tabular("xgboost", X_train, y_train, X_test),
        }

        actual = float(row["y"])
        lag1 = float(row["lag_1"])
        cov = str(row["coverage_flag"]) if pd.notna(row["coverage_flag"]) else "low_coverage"

        for model_name in MODEL_ORDER:
            p = preds[model_name]
            pred_rows.append({
                "industry": industry,
                "target": target,
                "target_month": row["month"],
                "coverage_flag": cov,
                "model": model_name,
                "model_label": MODEL_LABELS[model_name],
                "actual": round(actual, 4),
                "lag_1": round(lag1, 4),
                "prediction": round(p, 4),
                "absolute_error": round(abs(p - actual), 4),
                "squared_error": round((p - actual) ** 2, 6),
                "training_months": len(valid_train),
            })

    return pred_rows


def summarize_metrics(pred_rows):
    """Aggregate MAE, RMSE, WAPE, and directional accuracy for all_months and normal_only."""
    df = pd.DataFrame(pred_rows)
    if df.empty:
        return []
    metric_rows = []
    for (industry, target), grp in df.groupby(["industry", "target"], sort=False):
        for subset_name, sub in (
            ("all_test_months", grp),
            ("normal_coverage_only", grp[grp["coverage_flag"] == "normal"]),
        ):
            if sub.empty:
                continue
            for model_name in MODEL_ORDER:
                m = sub[sub["model"] == model_name]
                if m.empty:
                    continue
                actuals = m["actual"].to_numpy(dtype=float)
                preds = m["prediction"].to_numpy(dtype=float)
                lag1s = m["lag_1"].to_numpy(dtype=float)
                abs_err = np.abs(preds - actuals)
                mae = float(abs_err.mean())
                rmse = float(np.sqrt(np.mean((preds - actuals) ** 2)))
                denom = float(np.abs(actuals).sum())
                wape = float(abs_err.sum() / denom) if denom > 0 else float("nan")
                # Directional accuracy vs lag_1 (excluding flat actual == lag_1)
                act_dir = np.sign(actuals - lag1s)
                pred_dir = np.sign(preds - lag1s)
                non_flat = act_dir != 0
                if non_flat.any():
                    dir_acc = float((act_dir[non_flat] == pred_dir[non_flat]).mean() * 100.0)
                else:
                    dir_acc = float("nan")

                metric_rows.append({
                    "industry": industry,
                    "target": target,
                    "subset": subset_name,
                    "model": model_name,
                    "model_label": MODEL_LABELS[model_name],
                    "months": int(len(m)),
                    "mae": round(mae, 4),
                    "rmse": round(rmse, 4),
                    "wape": round(wape, 4),
                    "directional_acc_pct": round(dir_acc, 1) if math.isfinite(dir_acc) else "",
                })
    return metric_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--industries", nargs="+", default=list(DEFAULT_INDUSTRIES))
    parser.add_argument("--targets", nargs="+", default=list(DEFAULT_TARGETS))
    parser.add_argument("--test-start", default="2024-01")
    parser.add_argument("--test-end", default="2025-12")
    args = parser.parse_args()

    if args.output.exists():
        parser.error("output directory already exists; choose a new --output")

    df = pd.read_csv(args.input, encoding="utf-8-sig")
    all_preds = []
    for industry in args.industries:
        for target in args.targets:
            frame = build_series_frame(df, industry, target)
            rows = rolling_evaluate_one(frame, industry, target, args.test_start, args.test_end)
            all_preds.extend(rows)
            print(f"Done: {industry} | {target} -> {len(rows)} predictions", flush=True)

    metrics = summarize_metrics(all_preds)
    args.output.mkdir(parents=True)

    pd.DataFrame(all_preds).to_csv(args.output / "benchmark_predictions.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(metrics).to_csv(args.output / "benchmark_metrics.csv", index=False, encoding="utf-8-sig")

    # Build concise summary of best model per (industry, target, subset)
    winners = {}
    mdf = pd.DataFrame(metrics)
    for (ind, tgt, sub), g in mdf.groupby(["industry", "target", "subset"], sort=False):
        best = g.sort_values("mae").iloc[0]
        winners.setdefault(ind, {}).setdefault(tgt, {})[sub] = {
            "best_model": best["model"],
            "best_model_label": best["model_label"],
            "mae": float(best["mae"]),
            "wape": float(best["wape"]),
            "months": int(best["months"]),
        }

    summary = {
        "input": str(args.input.relative_to(ROOT)) if args.input.is_relative_to(ROOT) else str(args.input),
        "test_window": {"start": args.test_start, "end": args.test_end},
        "models": MODEL_LABELS,
        "features": FEATURE_COLS,
        "industries": args.industries,
        "targets": args.targets,
        "total_predictions": len(all_preds),
        "total_metric_rows": len(metrics),
        "winners_by_mae": winners,
    }
    (args.output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Saved {len(all_preds)} predictions & {len(metrics)} metric rows to {args.output}")


if __name__ == "__main__":
    main()
