"""Leave-one-out comparison of next-month recruitment forecasts with and without a policy feature.

Every model uses the same target months, the same lagged recruitment input and the same
least-squares fitting, so any difference comes only from the policy count.
"""

import argparse
import csv
import json
from pathlib import Path

from recruitment_baseline import CITY, INDUSTRY, month_offset

ROOT = Path(__file__).resolve().parent
SOURCE = "平台4"
MONTH_FIELDS = ("policy_month", "review_status", "included_events", "hold_events", "included_ids", "hold_ids")
PREDICTION_FIELDS = (
    "window", "scenario", "target_month", "model", "actual", "prediction",
    "absolute_error", "policy_feature", "policy_coefficient",
)
METRIC_FIELDS = (
    "window", "scenario", "model", "months", "mae", "wape",
    "months_better_than_base", "months_worse_than_base",
)
# (model name, extra feature). None keeps last month's value; "" fits on lag only.
MODELS = (
    ("naive_last", None),
    ("ols_lag1", ""),
    ("ols_lag1_policy_prev", "policy_prev"),
    ("ols_lag1_policy_3m", "policy_3m"),
)
WINDOWS = (("prev_month_window", {"policy_prev"}), ("three_month_window", {"policy_prev", "policy_3m"}))


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_recruitment(rows, source):
    counts = {}
    for row in rows:
        if (row["city"], row["industry"], row["source"]) != (CITY, INDUSTRY, source):
            continue
        if row["status"] != "observed":
            continue
        if row["month"] in counts:
            raise ValueError(f"Duplicate recruitment month: {row['month']}")
        counts[row["month"]] = int(row["count"])
    return counts


def load_policy(events, coverage):
    """Return each policy month's review status and its event ids by decision."""
    months = {row["policy_month"]: {
        "review_status": row["review_status"], "include": [], "hold": [],
    } for row in coverage}
    for row in events:
        if (row["city"], row["industry"]) != (CITY, INDUSTRY) or row["decision"] not in {"include", "hold"}:
            continue
        month = row["published_date"][:7]
        if month not in months:
            months[month] = {"review_status": "unlisted", "include": [], "hold": []}
        months[month][row["decision"]].append(row["policy_id"])
    return months


def solve(matrix, rhs):
    """Solve a square system by elimination; return None when it is not identifiable."""
    size = len(rhs)
    augmented = [list(row) + [value] for row, value in zip(matrix, rhs)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda r: abs(augmented[r][column]))
        scale = max(abs(augmented[r][column]) for r in range(size)) or 1.0
        if abs(augmented[pivot][column]) < 1e-9 * scale:
            return None
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column] / augmented[column][column]
            for cell in range(column, size + 1):
                augmented[row][cell] -= factor * augmented[column][cell]
    return [augmented[row][size] / augmented[row][row] for row in range(size)]


def fit_predict(training, target):
    """Fit y on the given feature vectors and predict one more feature vector."""
    columns = len(target)
    cross = [[0.0] * columns for _ in range(columns)]
    loads = [0.0] * columns
    for features, value in training:
        for i in range(columns):
            loads[i] += features[i] * value
            for j in range(columns):
                cross[i][j] += features[i] * features[j]
    coefficients = solve(cross, loads)
    if coefficients is None:
        return None, None
    return sum(c * x for c, x in zip(coefficients, target)), coefficients[-1]


def extra(row, feature):
    return [] if not feature else [float(row[feature])]


def leave_one_out(rows, feature):
    """Predict every row with a model fitted on all the other rows."""
    predictions = []
    for index, row in enumerate(rows):
        training = [
            ([1.0, item["lag1"], *extra(item, feature)], float(item["actual"]))
            for position, item in enumerate(rows) if position != index
        ]
        prediction, coefficient = fit_predict(training, [1.0, row["lag1"], *extra(row, feature)])
        predictions.append((row, prediction, coefficient if feature else None))
    return predictions


def build_rows(recruitment, policy, start, end, wide):
    """One row per target month whose lagged recruitment and previous policy month are usable."""
    rows, skipped = [], []
    month = start
    while month <= end:
        previous = month_offset(month, -1)
        status = policy.get(previous, {}).get("review_status")
        if month not in recruitment or previous not in recruitment or status != "reviewed":
            skipped.append({"target_month": month, "previous_policy_month_status": status})
        else:
            count = len(policy[previous]["include"]) + (len(policy[previous]["hold"]) if wide else 0)
            earlier = [policy.get(month_offset(month, offset), {}) for offset in (-2, -3)]
            usable = all(item.get("review_status") == "reviewed" for item in earlier)
            rows.append({"target_month": month, "lag1": recruitment[previous], "actual": recruitment[month],
                         "policy_prev": count, "policy_3m": None})
            if usable:
                rows[-1]["policy_3m"] = count + sum(
                    len(item["include"]) + (len(item["hold"]) if wide else 0) for item in earlier
                )
        month = month_offset(month, 1)
    return rows, skipped


def run(recruitment, policy, start, end):
    monthly = [{
        "policy_month": month, "review_status": entry["review_status"],
        "included_events": len(entry["include"]), "hold_events": len(entry["hold"]),
        "included_ids": "｜".join(sorted(entry["include"])), "hold_ids": "｜".join(sorted(entry["hold"])),
    } for month, entry in sorted(policy.items())]
    predictions, metrics, summary = [], [], {}
    for scenario, wide in (("main", False), ("wide", True)):
        rows, skipped = build_rows(recruitment, policy, start, end, wide)
        summary[scenario] = {
            "target_months": [row["target_month"] for row in rows], "skipped": skipped,
            "target_months_with_previous_month_policy": [row["target_month"] for row in rows if row["policy_prev"]],
            "unidentifiable_fits": {},
        }
        for window, allowed in WINDOWS:
            usable = rows if window == "prev_month_window" else [row for row in rows if row["policy_3m"] is not None]
            if len(usable) < 4:
                continue
            errors = {}
            for model, feature in MODELS:
                if feature is None:
                    pairs = [(row, float(row["lag1"]), None) for row in usable]
                elif feature in allowed or feature == "":
                    pairs = leave_one_out(usable, feature)
                else:
                    continue
                failed = sum(prediction is None for _, prediction, _ in pairs)
                pairs = [p for p in pairs if p[1] is not None]
                if failed:
                    summary[scenario]["unidentifiable_fits"][f"{window}/{model}"] = failed
                if not pairs:
                    continue
                errors[model] = {row["target_month"]: abs(prediction - float(row["actual"])) for row, prediction, _ in pairs}
                for row, prediction, coefficient in pairs:
                    predictions.append({
                        "window": window, "scenario": scenario, "target_month": row["target_month"],
                        "model": model, "actual": row["actual"], "prediction": round(prediction, 4),
                        "absolute_error": round(abs(prediction - row["actual"]), 4),
                        "policy_feature": "" if not feature else row[feature],
                        "policy_coefficient": "" if feature == "" or feature is None else round(coefficient, 4),
                    })
            for model, model_errors in errors.items():
                shared = [month for month in model_errors if month in errors["ols_lag1"]]
                actual = sum(recruitment[month] for month in model_errors)
                metrics.append({
                    "window": window, "scenario": scenario, "model": model,
                    "months": len(model_errors),
                    "mae": round(sum(model_errors.values()) / len(model_errors), 4),
                    "wape": round(sum(model_errors.values()) / actual, 4),
                    "months_better_than_base": sum(model_errors[m] < errors["ols_lag1"][m] - 1e-9 for m in shared),
                    "months_worse_than_base": sum(model_errors[m] > errors["ols_lag1"][m] + 1e-9 for m in shared),
                })
    return monthly, predictions, metrics, summary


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
    parser.add_argument("--output", type=Path, default=ROOT / "outputs" / "policy-gain-v0.1")
    parser.add_argument("--start", default="2025-01")
    parser.add_argument("--end", default="2025-12")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists; choose a new --output")

    recruitment = load_recruitment(read_rows(args.monthly), SOURCE)
    policy = load_policy(read_rows(args.events), read_rows(args.coverage))
    monthly, predictions, metrics, summary = run(recruitment, policy, args.start, args.end)
    if not metrics:
        raise ValueError("No usable target months")
    args.output.mkdir(parents=True)
    write_csv(args.output / "policy_monthly.csv", MONTH_FIELDS, monthly)
    write_csv(args.output / "loo_predictions.csv", PREDICTION_FIELDS, predictions)
    write_csv(args.output / "metrics.csv", METRIC_FIELDS, metrics)
    summary.update({"city": CITY, "industry": INDUSTRY, "source": SOURCE, "start": args.start, "end": args.end})
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(predictions)} predictions, {len(metrics)} metric rows")


if __name__ == "__main__":
    main()
