"""Build a monthly recruitment sample and replay one-month-ahead baselines."""

import argparse
import calendar
import csv
import hashlib
import json
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from statistics import mean

CITY = "北京市"
INDUSTRY = "软件和信息技术服务业"
INPUT_YEARS = range(2022, 2027)
KEY_FIELDS = ("企业名称", "招聘岗位", "工作区域", "工作地点", "职位描述")
INPUT_FIELDS = ("招聘发布日期", "工作城市", "上市公司行业", "来源", *KEY_FIELDS)
MONTH_FIELDS = (
    "month", "city", "industry", "source", "raw", "count", "duplicates",
    "missing_identity", "source_total", "status",
)
PREDICTION_FIELDS = ("target_month", "cutoff_month", "model", "actual", "prediction", "absolute_error")
METRIC_FIELDS = ("model", "months", "mae")


def normalize(value):
    value = unicodedata.normalize("NFKC", value)
    return " ".join(value.split()).casefold()


def month_offset(month, offset):
    year, number = divmod(int(month[:4]) * 12 + int(month[5:]) - 1 + offset, 12)
    return f"{year:04d}-{number + 1:02d}"


def audit_months(files):
    source_counts = Counter()
    raw_counts = Counter()
    missing_identity = Counter()
    fingerprints = defaultdict(set)
    metadata = []
    last_date = date.min

    for year, path in files:
        stats = Counter()
        first_seen = last_seen = None
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader)
            missing = sorted(set(INPUT_FIELDS) - set(header))
            if missing:
                raise ValueError(f"{path.name}: missing columns {missing}")
            date_idx, city_idx, industry_idx, source_idx, *identity_indexes = (
                header.index(field) for field in INPUT_FIELDS
            )
            for row in reader:
                stats["raw"] += 1
                if len(row) != len(header):
                    stats["malformed"] += 1
                    continue
                try:
                    posted = date.fromisoformat(row[date_idx].strip())
                except ValueError:
                    stats["invalid_date"] += 1
                    continue
                if posted.year != year:
                    stats["outside_file_year"] += 1
                    continue

                stats["valid_in_year"] += 1
                first_seen = posted if first_seen is None else min(first_seen, posted)
                last_seen = posted if last_seen is None else max(last_seen, posted)
                month = f"{year}-{posted.month:02d}"
                source = row[source_idx].strip()
                if source in {"", "-", "--"}:
                    stats["missing_source"] += 1
                    continue
                group = month, source
                source_counts[group] += 1
                if row[city_idx].strip() not in {"北京", CITY} or row[industry_idx].strip() != INDUSTRY:
                    continue

                raw_counts[group] += 1
                identity = [normalize(row[index]) for index in identity_indexes]
                if identity[0] in {"", "-", "--"} or identity[1] in {"", "-", "--"}:
                    missing_identity[group] += 1
                    continue
                key = json.dumps([posted.isoformat(), *identity], ensure_ascii=False).encode("utf-8")
                fingerprints[group].add(hashlib.sha256(key).digest())

        if last_seen:
            last_date = max(last_date, last_seen)
        metadata.append({
            "year": year, "file": path.name, "bytes": path.stat().st_size,
            "first_date": first_seen.isoformat() if first_seen else None,
            "last_date": last_seen.isoformat() if last_seen else None,
            "rows": dict(stats),
        })

    if last_date == date.min:
        raise ValueError("No valid posting dates in the source files")
    sources = sorted({source for _, source in raw_counts})
    if not sources:
        raise ValueError("No rows in the chosen city and industry")

    rows = []
    month = f"{min(year for year, _ in files)}-01"
    end = last_date.isoformat()[:7]
    partial_endpoint = last_date.day < calendar.monthrange(last_date.year, last_date.month)[1]
    while month <= end:
        for source in sources:
            group = month, source
            raw = raw_counts[group]
            count = len(fingerprints.get(group, ()))
            missing = missing_identity[group]
            if month == end and partial_endpoint:
                status = "partial_endpoint"
            elif not source_counts[group]:
                status = "no_source_records"
            elif not raw:
                status = "no_scope_records"
            elif not count:
                status = "no_identified_records"
            else:
                status = "observed"
            rows.append({
                "month": month, "city": CITY, "industry": INDUSTRY, "source": source,
                "raw": raw, "count": count if raw else None, "duplicates": raw - missing - count,
                "missing_identity": missing, "source_total": source_counts[group], "status": status,
            })
        month = month_offset(month, 1)
    return rows, {"last_date": last_date.isoformat(), "partial_endpoint": partial_endpoint, "files": metadata}


def backtest(rows, source, year):
    counts = {
        row["month"]: row["count"] for row in rows
        if row["source"] == source and row["status"] == "observed"
    }
    detail = []
    errors = defaultdict(list)
    months = [f"{year}-{i:02d}" for i in range(1, 13)]
    for target in months:
        prior = [month_offset(target, offset) for offset in (-1, -2, -3, -12)]
        if target not in counts or any(month not in counts for month in prior):
            continue
        predictions = {
            "last_month": counts[prior[0]],
            "last_year": counts[prior[3]],
            "mean_last_3": mean(counts[month] for month in prior[:3]),
        }
        actual = counts[target]
        for model, prediction in predictions.items():
            error = abs(prediction - actual)
            errors[model].append(error)
            detail.append({
                "target_month": target, "cutoff_month": prior[0], "model": model,
                "actual": actual, "prediction": prediction, "absolute_error": error,
            })
    metrics = [
        {"model": model, "months": len(values), "mae": round(mean(values), 4)}
        for model, values in errors.items()
    ]
    return detail, metrics


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    folder = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=folder.parent / "02-招聘数据集" / "分年份")
    parser.add_argument("--output", type=Path, default=folder / "outputs" / "v0.1")
    parser.add_argument("--source", default="平台4")
    parser.add_argument("--test-year", type=int, default=2025)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists; choose a new --output")

    files = [(year, args.input / f"上市公司招聘数据{year}.csv") for year in INPUT_YEARS]
    rows, audit = audit_months(files)
    detail, metrics = backtest(rows, args.source, args.test_year)
    audit.update({
        "city": CITY, "industry": INDUSTRY, "test_source": args.source, "test_year": args.test_year,
        "backtested_months": sorted({row["target_month"] for row in detail}),
    })
    args.output.mkdir(parents=True)
    write_csv(args.output / "monthly_postings.csv", MONTH_FIELDS, rows)
    write_csv(args.output / "backtest_predictions.csv", PREDICTION_FIELDS, detail)
    write_csv(args.output / "backtest_metrics.csv", METRIC_FIELDS, metrics)
    (args.output / "coverage_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print(f"{len(rows)} monthly source rows, {len(audit['backtested_months'])} backtested months")


if __name__ == "__main__":
    main()
