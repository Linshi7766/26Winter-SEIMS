"""Measure employer concentration inside the monthly recruitment scope.

Reads the yearly CSVs in streaming mode and reports how much of each month's
in-scope postings come from the largest employers.
"""

import argparse
import csv
import hashlib
import json
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from recruitment_baseline import CITY, INDUSTRY, KEY_FIELDS

ROOT = Path(__file__).resolve().parent


def norm(value):
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()


def analyse(paths, target_months, source):
    fingerprints = defaultdict(set)
    companies = defaultdict(Counter)
    raw = Counter()
    header = None
    indexes = {}
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            current = next(reader)
            if header is None:
                header = current
                needed = ("招聘发布日期", "工作城市", "上市公司行业", "来源", *KEY_FIELDS)
                missing = sorted(set(needed) - set(header))
                if missing:
                    raise ValueError(f"{path.name}: missing columns {missing}")
                indexes = {name: header.index(name) for name in needed}
            elif current != header:
                raise ValueError(f"{path.name}: header differs from the first file")
            for row in reader:
                if len(row) != len(header):
                    continue
                posted = row[indexes["招聘发布日期"]].strip()
                if posted[:7] not in target_months:
                    continue
                if row[indexes["来源"]].strip() != source:
                    continue
                if row[indexes["工作城市"]].strip() not in {"北京", CITY}:
                    continue
                if row[indexes["上市公司行业"]].strip() != INDUSTRY:
                    continue
                company = norm(row[indexes["企业名称"]])
                job = norm(row[indexes["招聘岗位"]])
                if company in {"", "-", "--"} or job in {"", "-", "--"}:
                    continue
                month = posted[:7]
                raw[month] += 1
                fields = [posted, *[norm(row[indexes[name]]) for name in KEY_FIELDS]]
                key = hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode("utf-8")).digest()
                if key in fingerprints[month]:
                    continue
                fingerprints[month].add(key)
                companies[month][company] += 1
    rows = []
    for month in sorted(target_months):
        counts = companies[month]
        total = sum(counts.values())
        if not total:
            continue
        top = counts.most_common(10)
        rows.append({
            "month": month, "raw_in_scope": raw[month], "identified_postings": total,
            "distinct_employers": len(counts),
            "top1_share": round(top[0][1] / total, 4),
            "top3_share": round(sum(value for _, value in top[:3]) / total, 4),
            "top5_share": round(sum(value for _, value in top[:5]) / total, 4),
            "hhi": round(sum((value / total) ** 2 for value in counts.values()), 4),
            "top_employers": "｜".join(f"{name}:{value}" for name, value in top),
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT.parent / "02-招聘数据集" / "分年份")
    parser.add_argument("--years", default="2025")
    parser.add_argument("--months", default="2025-09,2025-10,2025-11,2025-12")
    parser.add_argument("--source", default="平台4")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs" / "employer-concentration-v0.1")
    args = parser.parse_args()
    months = set(args.months.split(","))
    years = [int(value) for value in args.years.split(",")]
    paths = [args.input / f"上市公司招聘数据{year}.csv" for year in years]
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(path)
    rows = analyse(paths, months, args.source)
    if not rows:
        raise ValueError("No in-scope postings in the requested months")
    if args.output.exists():
        raise FileExistsError(args.output)
    args.output.mkdir(parents=True)
    with (args.output / "monthly_concentration.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.output / "run.json").write_text(json.dumps({
        "source": args.source, "city": CITY, "industry": INDUSTRY, "months": sorted(months),
        "files": [path.name for path in paths], "deduplication": "same source/date/city/industry and normalized company, job, district, location, description",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for row in rows:
        print(f"{row['month']}  n={row['identified_postings']:4d}  firms={row['distinct_employers']:3d}  top1={row['top1_share']:.3f}  top5={row['top5_share']:.3f}  hhi={row['hhi']:.3f}")


if __name__ == "__main__":
    main()
