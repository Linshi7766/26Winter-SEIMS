"""Clean 2016-2026.02 recruitment CSVs into standardized monthly/yearly panels.

Outputs (all lightweight, GitHub-friendly CSVs + JSON audit report):
- national_industry_monthly.csv : (month, industry) across 2016-01..2026-02
- national_industry_yearly.csv  : (year, industry) across complete years 2016..2025
- city_industry_monthly.csv     : (month, city, industry) for Top-N cities
- cleaning_audit_monthly.csv    : monthly funnel, active platforms, coverage_flag
- cleaning_report.json          : full cleaning funnel, parameters, Top-N cities
"""

import argparse
import csv
import hashlib
import json
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

csv.field_size_limit(10 * 1024 * 1024)

ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT.parent / "02-招聘数据集" / "分年份"
DEFAULT_OUTPUT = ROOT / "outputs" / "clean-panel-v0.1"

START_DATE = date(2016, 1, 1)
END_DATE = date(2026, 2, 28)
COMPLETE_YEARS = range(2016, 2026)  # 2016..2025 (10 complete years)
LOW_COVERAGE_THRESHOLD = 15000
DEFAULT_TOP_CITIES = 20

REQUIRED_FIELDS = ("招聘发布日期", "工作城市", "上市公司行业", "来源", "企业名称", "招聘岗位", "职位描述")
MISSING_TOKENS = {"", "-", "--", "null", "none", "nan", "n/a", "无", "未知"}
NO_CITY_SUFFIX = {"全国", "海外", "国外", "境外", "香港", "澳门", "台湾", "异地", "不限", "其他"}
CITY_ENDINGS = ("市", "区", "县", "盟", "自治州", "旗", "地区", "新区", "林区", "特别行政区")

NATIONAL_MONTHLY_FIELDS = (
    "month", "industry", "raw_postings", "dedup_postings", "distinct_employers",
    "industry_share_pct", "employer_share_pct", "top1_employer_share",
    "total_market_postings", "total_market_employers", "active_platforms", "coverage_flag",
)
NATIONAL_YEARLY_FIELDS = (
    "year", "industry", "raw_postings", "dedup_postings", "distinct_employers",
    "industry_share_pct", "employer_share_pct", "top1_employer_share",
    "total_market_postings", "total_market_employers", "active_months",
)
CITY_MONTHLY_FIELDS = (
    "month", "city", "industry", "raw_postings", "dedup_postings", "distinct_employers",
    "industry_share_pct", "employer_share_pct", "top1_employer_share",
    "city_market_postings", "city_market_employers", "coverage_flag",
)
AUDIT_MONTHLY_FIELDS = (
    "month", "raw_postings", "dedup_postings", "duplicates_removed", "duplicate_rate_pct",
    "distinct_employers", "distinct_industries", "active_platforms",
    "top_platform", "top_platform_share_pct", "coverage_flag",
)


def normalize_text(value):
    if not value:
        return ""
    if not unicodedata.is_normalized("NFKC", value):
        value = unicodedata.normalize("NFKC", value)
    return " ".join(value.split()).casefold()


def normalize_city(value):
    """Standardize city names (e.g. '北京' / '北京市' -> '北京市')."""
    if not value:
        return ""
    s = unicodedata.normalize("NFKC", value).strip()
    if s.casefold() in MISSING_TOKENS:
        return ""
    if any(sep in s for sep in ("/", ",", "，", "、", ";", "；", " ")):
        return s
    if s in NO_CITY_SUFFIX or s.endswith(CITY_ENDINGS):
        return s
    if 2 <= len(s) <= 5 and all("\u4e00" <= ch <= "\u9fff" for ch in s):
        return s + "市"
    return s


def is_single_city(city):
    return bool(city) and not any(sep in city for sep in ("/", ",", "，", "、", ";", "；", " ")) and city not in NO_CITY_SUFFIX


def parse_iso_date(value):
    s = (value or "").strip()
    if len(s) < 10:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def dedup_digest(month, city, industry, company_norm, job_norm, desc_norm):
    payload = f"{month}\x1f{city}\x1f{industry}\x1f{company_norm}\x1f{job_norm}\x1f{desc_norm}".encode("utf-8")
    return hashlib.blake2b(payload, digest_size=12).digest()


def discover_year_files(input_dir, start_year=2016, end_year=2026):
    found = []
    excluded = []
    for path in sorted(input_dir.glob("上市公司招聘数据*.csv")):
        stem = path.stem.replace("上市公司招聘数据", "")
        if not stem.isdigit():
            continue
        year = int(stem)
        if start_year <= year <= end_year:
            found.append((year, path))
        else:
            excluded.append({"year": year, "file": path.name, "reason": "outside_clean_year_range"})
    return found, excluded


def process_files(files, start_date=START_DATE, end_date=END_DATE,
                  low_coverage_threshold=LOW_COVERAGE_THRESHOLD, top_cities_n=DEFAULT_TOP_CITIES):
    """Stream all yearly CSVs and return (nat_monthly, nat_yearly, city_monthly, audit_monthly, report)."""
    funnel = Counter()
    file_summaries = []

    # Monthly aggregates (all valid rows in window)
    m_raw = Counter()                                  # month -> raw valid rows
    m_dedup = Counter()                                # month -> dedup rows
    m_employers = defaultdict(set)                     # month -> set(co_norm)
    m_platforms = defaultdict(Counter)                 # month -> Counter(source) on dedup rows
    m_ind_raw = defaultdict(Counter)                   # month -> Counter(industry)
    m_ind_dedup = defaultdict(Counter)                 # month -> Counter(industry)
    m_ind_emp_counts = defaultdict(lambda: defaultdict(Counter))  # month -> industry -> Counter(co_norm)

    # Yearly aggregates (complete years only: 2016..2025)
    y_raw = Counter()
    y_dedup = Counter()
    y_employers = defaultdict(set)
    y_ind_raw = defaultdict(Counter)
    y_ind_dedup = defaultdict(Counter)
    y_ind_emp_counts = defaultdict(lambda: defaultdict(Counter))
    y_ind_months = defaultdict(lambda: defaultdict(set))

    # City-level aggregates (kept per month for single cities)
    city_total_dedup = Counter()
    mc_raw = defaultdict(Counter)                      # (month, city) -> Counter(industry)
    mc_dedup = defaultdict(Counter)                    # (month, city) -> Counter(industry)
    mc_employers = defaultdict(set)                    # (month, city) -> set(co_norm)
    mc_ind_emp_counts = defaultdict(lambda: defaultdict(Counter))  # (month, city) -> industry -> Counter(co_norm)

    first_valid_date = None
    last_valid_date = None

    for expected_year, path in files:
        f_stats = Counter()
        # Flush per-month dedup set per yearly file (verified no cross-year leakage; enforced below)
        seen_in_file = defaultdict(set)

        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader)
            missing_cols = sorted(set(REQUIRED_FIELDS) - set(header))
            if missing_cols:
                raise ValueError(f"{path.name}: missing columns {missing_cols}")

            idx_dt = header.index("招聘发布日期")
            idx_city = header.index("工作城市")
            idx_ind = header.index("上市公司行业")
            idx_src = header.index("来源")
            idx_co = header.index("企业名称")
            idx_job = header.index("招聘岗位")
            idx_desc = header.index("职位描述")
            ncols = len(header)

            for row in reader:
                funnel["raw_rows_total"] += 1
                f_stats["raw"] += 1
                if len(row) != ncols:
                    funnel["dropped_malformed_row"] += 1
                    f_stats["malformed"] += 1
                    continue

                posted = parse_iso_date(row[idx_dt])
                if posted is None:
                    funnel["dropped_invalid_date"] += 1
                    f_stats["invalid_date"] += 1
                    continue
                if expected_year is not None and posted.year != expected_year:
                    funnel["dropped_outside_file_year"] += 1
                    f_stats["outside_file_year"] += 1
                    continue
                if posted < start_date or posted > end_date:
                    funnel["dropped_outside_window"] += 1
                    f_stats["outside_window"] += 1
                    continue

                ind = row[idx_ind].strip()
                if ind.casefold() in MISSING_TOKENS:
                    funnel["dropped_missing_industry"] += 1
                    f_stats["missing_industry"] += 1
                    continue

                co_norm = normalize_text(row[idx_co])
                job_norm = normalize_text(row[idx_job])
                if co_norm in MISSING_TOKENS or job_norm in MISSING_TOKENS:
                    funnel["dropped_missing_identity"] += 1
                    f_stats["missing_identity"] += 1
                    continue

                city = normalize_city(row[idx_city])
                src = row[idx_src].strip() or "(空)"
                desc_norm = normalize_text(row[idx_desc])
                month = f"{posted.year:04d}-{posted.month:02d}"
                yr = posted.year

                if first_valid_date is None or posted < first_valid_date:
                    first_valid_date = posted
                if last_valid_date is None or posted > last_valid_date:
                    last_valid_date = posted

                funnel["valid_rows_in_window"] += 1
                f_stats["valid"] += 1
                m_raw[month] += 1
                m_ind_raw[month][ind] += 1
                if yr in COMPLETE_YEARS:
                    y_raw[yr] += 1
                    y_ind_raw[yr][ind] += 1
                if is_single_city(city):
                    mc_raw[(month, city)][ind] += 1

                # Monthly cross-platform deduplication
                digest = dedup_digest(month, city, ind, co_norm, job_norm, desc_norm)
                if digest in seen_in_file[month]:
                    funnel["dropped_monthly_duplicates"] += 1
                    f_stats["duplicates"] += 1
                    continue
                seen_in_file[month].add(digest)

                funnel["retained_dedup_postings"] += 1
                f_stats["retained"] += 1

                m_dedup[month] += 1
                m_employers[month].add(co_norm)
                m_platforms[month][src] += 1
                m_ind_dedup[month][ind] += 1
                m_ind_emp_counts[month][ind][co_norm] += 1

                if yr in COMPLETE_YEARS:
                    y_dedup[yr] += 1
                    y_employers[yr].add(co_norm)
                    y_ind_dedup[yr][ind] += 1
                    y_ind_emp_counts[yr][ind][co_norm] += 1
                    y_ind_months[yr][ind].add(month)

                if is_single_city(city):
                    city_total_dedup[city] += 1
                    mc_dedup[(month, city)][ind] += 1
                    mc_employers[(month, city)].add(co_norm)
                    mc_ind_emp_counts[(month, city)][ind][co_norm] += 1

        file_summaries.append({
            "year": expected_year,
            "file": path.name,
            "ncols": ncols,
            "stats": dict(f_stats),
        })

    months = sorted(m_dedup.keys())
    month_flag = {
        m: ("low_coverage" if m_dedup[m] < low_coverage_threshold else "normal")
        for m in months
    }

    # 1. Audit monthly
    audit_monthly = []
    for m in months:
        raw_n = m_raw[m]
        dedup_n = m_dedup[m]
        dups = raw_n - dedup_n
        top_p, top_p_cnt = m_platforms[m].most_common(1)[0] if m_platforms[m] else ("", 0)
        audit_monthly.append({
            "month": m,
            "raw_postings": raw_n,
            "dedup_postings": dedup_n,
            "duplicates_removed": dups,
            "duplicate_rate_pct": round(dups / raw_n * 100, 2) if raw_n else 0.0,
            "distinct_employers": len(m_employers[m]),
            "distinct_industries": len(m_ind_dedup[m]),
            "active_platforms": len(m_platforms[m]),
            "top_platform": top_p,
            "top_platform_share_pct": round(top_p_cnt / dedup_n * 100, 2) if dedup_n else 0.0,
            "coverage_flag": month_flag[m],
        })

    # 2. National industry monthly
    nat_monthly = []
    for m in months:
        tot_p = m_dedup[m]
        tot_e = len(m_employers[m])
        n_plat = len(m_platforms[m])
        flag = month_flag[m]
        for ind in sorted(m_ind_dedup[m].keys()):
            dp = m_ind_dedup[m][ind]
            emp_cnts = m_ind_emp_counts[m][ind]
            de = len(emp_cnts)
            top1 = emp_cnts.most_common(1)[0][1] if emp_cnts else 0
            nat_monthly.append({
                "month": m,
                "industry": ind,
                "raw_postings": m_ind_raw[m][ind],
                "dedup_postings": dp,
                "distinct_employers": de,
                "industry_share_pct": round(dp / tot_p * 100, 4) if tot_p else 0.0,
                "employer_share_pct": round(de / tot_e * 100, 4) if tot_e else 0.0,
                "top1_employer_share": round(top1 / dp, 4) if dp else 0.0,
                "total_market_postings": tot_p,
                "total_market_employers": tot_e,
                "active_platforms": n_plat,
                "coverage_flag": flag,
            })

    # 3. National industry yearly (complete years 2016..2025)
    nat_yearly = []
    for yr in sorted(y_dedup.keys()):
        tot_p = y_dedup[yr]
        tot_e = len(y_employers[yr])
        for ind in sorted(y_ind_dedup[yr].keys()):
            dp = y_ind_dedup[yr][ind]
            emp_cnts = y_ind_emp_counts[yr][ind]
            de = len(emp_cnts)
            top1 = emp_cnts.most_common(1)[0][1] if emp_cnts else 0
            nat_yearly.append({
                "year": yr,
                "industry": ind,
                "raw_postings": y_ind_raw[yr][ind],
                "dedup_postings": dp,
                "distinct_employers": de,
                "industry_share_pct": round(dp / tot_p * 100, 4) if tot_p else 0.0,
                "employer_share_pct": round(de / tot_e * 100, 4) if tot_e else 0.0,
                "top1_employer_share": round(top1 / dp, 4) if dp else 0.0,
                "total_market_postings": tot_p,
                "total_market_employers": tot_e,
                "active_months": len(y_ind_months[yr][ind]),
            })

    # 4. City industry monthly (Top-N cities)
    top_cities = [c for c, _ in city_total_dedup.most_common(top_cities_n)]
    top_city_set = set(top_cities)
    city_monthly = []
    for m in months:
        flag = month_flag[m]
        for city in sorted(top_city_set):
            key = (m, city)
            if key not in mc_dedup:
                continue
            city_tot_p = sum(mc_dedup[key].values())
            city_tot_e = len(mc_employers[key])
            for ind in sorted(mc_dedup[key].keys()):
                dp = mc_dedup[key][ind]
                emp_cnts = mc_ind_emp_counts[key][ind]
                de = len(emp_cnts)
                top1 = emp_cnts.most_common(1)[0][1] if emp_cnts else 0
                city_monthly.append({
                    "month": m,
                    "city": city,
                    "industry": ind,
                    "raw_postings": mc_raw[key][ind],
                    "dedup_postings": dp,
                    "distinct_employers": de,
                    "industry_share_pct": round(dp / city_tot_p * 100, 4) if city_tot_p else 0.0,
                    "employer_share_pct": round(de / city_tot_e * 100, 4) if city_tot_e else 0.0,
                    "top1_employer_share": round(top1 / dp, 4) if dp else 0.0,
                    "city_market_postings": city_tot_p,
                    "city_market_employers": city_tot_e,
                    "coverage_flag": flag,
                })

    valid_n = funnel["valid_rows_in_window"]
    dup_n = funnel["dropped_monthly_duplicates"]
    report = {
        "window": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "first_valid_date": first_valid_date.isoformat() if first_valid_date else None,
            "last_valid_date": last_valid_date.isoformat() if last_valid_date else None,
            "months_covered": len(months),
            "complete_years_covered": sorted(y_dedup.keys()),
        },
        "dedup_rule": "monthly cross-platform exact match on (month, normalized_city, industry, normalized_company, normalized_job, normalized_description)",
        "low_coverage_threshold_dedup_postings": low_coverage_threshold,
        "low_coverage_months": [m for m in months if month_flag[m] == "low_coverage"],
        "funnel": dict(funnel),
        "monthly_duplicate_rate_pct": round(dup_n / valid_n * 100, 2) if valid_n else 0.0,
        "top_cities": [{"city": c, "dedup_postings": city_total_dedup[c]} for c in top_cities],
        "row_counts": {
            "national_industry_monthly": len(nat_monthly),
            "national_industry_yearly": len(nat_yearly),
            "city_industry_monthly": len(city_monthly),
            "cleaning_audit_monthly": len(audit_monthly),
        },
        "files": file_summaries,
    }
    return nat_monthly, nat_yearly, city_monthly, audit_monthly, report


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--top-cities", type=int, default=DEFAULT_TOP_CITIES)
    parser.add_argument("--low-coverage-threshold", type=int, default=LOW_COVERAGE_THRESHOLD)
    args = parser.parse_args()

    if args.output.exists():
        parser.error("output directory already exists; choose a new --output")

    files, excluded = discover_year_files(args.input)
    if not files:
        raise ValueError(f"No yearly recruitment CSVs (2016-2026) found in {args.input}")

    nat_m, nat_y, city_m, audit_m, report = process_files(
        files,
        low_coverage_threshold=args.low_coverage_threshold,
        top_cities_n=args.top_cities,
    )
    report["excluded_files"] = excluded

    args.output.mkdir(parents=True)
    write_csv(args.output / "national_industry_monthly.csv", NATIONAL_MONTHLY_FIELDS, nat_m)
    write_csv(args.output / "national_industry_yearly.csv", NATIONAL_YEARLY_FIELDS, nat_y)
    write_csv(args.output / "city_industry_monthly.csv", CITY_MONTHLY_FIELDS, city_m)
    write_csv(args.output / "cleaning_audit_monthly.csv", AUDIT_MONTHLY_FIELDS, audit_m)
    (args.output / "cleaning_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Cleaned {report['funnel'].get('raw_rows_total', 0):,} raw -> "
        f"{report['funnel'].get('retained_dedup_postings', 0):,} dedup postings "
        f"({report['monthly_duplicate_rate_pct']}% monthly dup removed) across {report['window']['months_covered']} months"
    )


if __name__ == "__main__":
    main()
