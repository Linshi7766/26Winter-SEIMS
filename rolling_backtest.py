"""Rolling-origin backtest: every forecast is fitted only on months before its target.

This is the diagnostic-free counterpart of policy_feature_backtest.py, whose
leave-one-out design fits on months after the target as well.
"""

import argparse
import csv
import json
from pathlib import Path

from policy_feature_backtest import build_rows, extra, fit_predict, load_policy, load_recruitment, read_rows
from recruitment_baseline import CITY, INDUSTRY, month_offset

ROOT = Path(__file__).resolve().parent
SOURCE = "平台4"
MODEL_FEATURES = {"naive_last": None, "ols_lag1": "", "ols_lag1_policy_prev": "policy_prev", "ols_lag1_policy_3m": "policy_3m"}
FIELDS = ("scenario", "subset", "target_month", "model", "actual", "prediction", "absolute_error",
          "policy_feature", "policy_coefficient", "training_months")
METRIC_FIELDS = ("scenario", "subset", "model", "months", "mae", "wape", "training_months_first", "training_months_last")


def predict_one(target, training, feature):
    """Fit on past rows only; return (prediction, policy coefficient)."""
    if feature is None:
        return float(target["lag1"]), None
    fitted = [row for row in training if not feature or row[feature] is not None]
    if len(fitted) < 3:
        return None, None
    pairs = [([1.0, row["lag1"], *extra(row, feature)], float(row["actual"])) for row in fitted]
    prediction, coefficient = fit_predict(pairs, [1.0, target["lag1"], *extra(target, feature)])
    # Without a policy feature the last coefficient is the lag slope, not a policy effect.
    return prediction, coefficient if feature else None


def rolling(rows, model, feature):
    results = []
    for index, target in enumerate(rows):
        prediction, coefficient = predict_one(target, rows[:index], feature)
        results.append({
            "target_month": target["target_month"], "actual": target["actual"],
            "prediction": prediction, "policy_coefficient": coefficient,
            "policy_feature": target[feature] if feature else "", "training_months": index,
        })
    return results


def metric(results, key):
    """Return the metric row, or None when no month in the subset has a prediction."""
    usable = [item for item in results if item["prediction"] is not None]
    if not usable:
        return None
    errors = [abs(item["prediction"] - item["actual"]) for item in usable]
    return {
        "scenario": key[0], "subset": key[1], "model": key[2], "months": len(usable),
        "mae": round(sum(errors) / len(errors), 4),
        "wape": round(sum(errors) / sum(item["actual"] for item in usable), 4),
        "training_months_first": min((item["training_months"] for item in usable), default=0),
        "training_months_last": max((item["training_months"] for item in usable), default=0),
    }


def run(recruitment, policy, start, end):
    predictions, metrics, summary = [], [], {}
    for scenario, wide in (("main", False), ("wide", True)):
        rows, skipped = build_rows(recruitment, policy, start, end, wide)
        summary[scenario] = {"skipped": skipped, "policy_feature_unavailable": {
            feature: [row["target_month"] for row in rows if feature and row[feature] is None]
            for feature in ("policy_prev", "policy_3m")
        }}
        for subset, allowed, models in (
            ("core", {"", "policy_prev"}, ("naive_last", "ols_lag1", "ols_lag1_policy_prev")),
            ("three_month", {"", "policy_prev", "policy_3m"}, tuple(MODEL_FEATURES)),
        ):
            available = [row for row in rows if not (subset == "three_month" and row["policy_3m"] is None)]
            results = {}
            for model in models:
                feature = MODEL_FEATURES[model]
                if feature not in allowed and feature is not None:
                    continue
                items = rolling(available, model, feature)
                results[model] = items
            common = set.intersection(*[
                {item["target_month"] for item in items if item["prediction"] is not None}
                for items in results.values()
            ])
            if not common:
                # No month is scorable by every model in this subset; keep the other subsets.
                summary[scenario].setdefault("empty_subsets", []).append(subset)
                continue
            results = {model: [item for item in items if item["target_month"] in common]
                       for model, items in results.items()}
            for model, items in results.items():
                feature = MODEL_FEATURES[model]
                for item in items:
                    predictions.append({
                        "scenario": scenario, "subset": subset, "target_month": item["target_month"],
                        "model": model, "actual": item["actual"],
                        "prediction": "" if item["prediction"] is None else round(item["prediction"], 4),
                        "absolute_error": "" if item["prediction"] is None else round(abs(item["prediction"] - item["actual"]), 4),
                        "policy_feature": item["policy_feature"],
                        "policy_coefficient": "" if item["policy_coefficient"] is None else round(item["policy_coefficient"], 4),
                        "training_months": item["training_months"],
                    })
                metrics.append(metric(items, (scenario, subset, model)))
                if feature in ("policy_prev", "policy_3m"):
                    coefficients = [item["policy_coefficient"] for item in items if item["policy_coefficient"] is not None]
                    summary[scenario].setdefault("coefficients", {})[f"{subset}/{model}"] = {
                        "n": len(coefficients),
                        "min": round(min(coefficients), 4) if coefficients else None,
                        "max": round(max(coefficients), 4) if coefficients else None,
                        "negative": sum(value < 0 for value in coefficients),
                        "positive": sum(value > 0 for value in coefficients),
                    }
    return predictions, metrics, summary


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--monthly", type=Path, default=ROOT / "outputs" / "v0.1" / "monthly_postings.csv")
    parser.add_argument("--events", type=Path, default=ROOT / "policy" / "pilot_events.csv")
    parser.add_argument("--coverage", type=Path, default=ROOT / "policy" / "monthly_coverage_review.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs" / "rolling-v0.1")
    parser.add_argument("--start", default="2025-01")
    parser.add_argument("--end", default="2025-12")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists; choose a new --output")
    recruitment = load_recruitment(read_rows(args.monthly), SOURCE)
    policy = load_policy(read_rows(args.events), read_rows(args.coverage))
    predictions, metrics, summary = run(recruitment, policy, args.start, args.end)
    if not metrics:
        raise ValueError("No target months available")
    args.output.mkdir(parents=True)
    write_csv(args.output / "rolling_predictions.csv", FIELDS, predictions)
    write_csv(args.output / "metrics.csv", METRIC_FIELDS, metrics)
    summary.update({"city": CITY, "industry": INDUSTRY, "source": SOURCE,
                    "start": args.start, "end": args.end,
                    "method": "each target is fitted on earlier target months only; minimum 3 training months for fitted models"})
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(predictions)} predictions, {len(metrics)} metric rows")


if __name__ == "__main__":
    main()
