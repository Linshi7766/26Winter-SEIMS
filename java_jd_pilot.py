"""Screen Java development JD candidates and aggregate reviewed AI skill signals.

Backward-compatible with the 2025 single-year pilot (outputs/java-jd-pilot-2025/),
and supports multi-year windows such as 2024-07..2025-12 aligned with Issue #12.
"""

import argparse
import csv
import hashlib
import re
from collections import Counter
from pathlib import Path

from clean_recruitment_panel import (
    DEFAULT_INPUT,
    MISSING_TOKENS,
    dedup_digest,
    normalize_city,
    normalize_text,
    parse_iso_date,
)


INDUSTRY = "软件和信息技术服务业"
JAVA_TITLE = re.compile(r"java.{0,8}(?:后端|开发)|(?:后端|服务端).{0,8}java", re.I)
BACKEND_NARROW = re.compile(r"后端|服务端", re.I)
EXCLUDED_TITLE = re.compile(r"实习|外包|测试|讲师|运维|售前")
TERMS = {
    "agent": re.compile(r"智能体|(?<![a-z])agents?(?![a-z])", re.I),
    "rag": re.compile(r"(?<![a-z])rag(?![a-z])|检索增强生成", re.I),
    "llm": re.compile(r"大模型|大语言模型|(?<![a-z])llms?(?![a-z])", re.I),
}
ALIAS = re.compile(
    r"langchain|langgraph|dify|deepseek|文心一言|通义千问|chatgpt|openai|"
    r"向量数据库|向量检索|提示词工程|生成式人工智能|aigc|生成式ai",
    re.I,
)
HTML_TAG = re.compile(r"<[^>]+>")
VENDOR_WATERMARK = re.compile(
    r"(?:关注公众号\s*)?马\s*克\s*数\s*据\s*(?:网|官\s*网)?|"
    r"来自\s*[:：]?\s*马克团队|"
    r"搜索\s*马\s*克\s*数\s*据\s*网|"
    r"来自\s*马\s*-\s*克\s*-\s*数\s*-\s*据\s*-\s*官\s*网|"
    r"www\.macrodatas\.cn|macrodatas\.cn",
    re.I,
)
WATERMARK_WRAPPER = re.compile(r"(?:该)?数据由\s*(?:马克团队\s*)?整理", re.I)
YEAR = 2025
LABELS = {
    "explicit", "preferred", "tool_use", "context", "out_of_scope", "uncertain", "no_signal",
}
REVIEW_FIELDS = (
    "record_id", "month", "source_line", "title", "sample_type", "matched_terms",
    "evidence", "label", "reason",
)
WINDOW_REVIEW_FIELDS = (
    "record_id", "month", "source_file", "source_line", "title", "is_narrow_backend",
    "sample_type", "matched_terms", "alias_terms", "watermark_dedup_key", "evidence",
    "label", "reason", "review_source",
)


def strip_html_and_watermark(text):
    """Strip HTML tags and known vendor watermarks strictly for duplicate-audit flagging."""
    cleaned = HTML_TAG.sub(" ", text)
    cleaned = VENDOR_WATERMARK.sub(" ", cleaned)
    cleaned = WATERMARK_WRAPPER.sub(" ", cleaned)
    cleaned = re.sub(r"[。.\s]+$", "", cleaned)
    cleaned = re.sub(r"\s+", "", cleaned).casefold()
    return cleaned


def month_range_years(start_month, end_month):
    start_year = int(start_month[:4])
    end_year = int(end_month[:4])
    return list(range(start_year, end_year + 1))


def scan_window(input_paths, start_month, end_month):
    """Scan one or more yearly CSV files over closed month range [start_month, end_month].

    Returns (denominators, narrow_denominators, reviews) where reviews preserves the
    exact record_id digest of clean_recruitment_panel.py for full cross-table alignment.
    """
    denominators = Counter()
    narrow_denominators = Counter()
    reviews = []
    comparison = {}

    for input_path in input_paths:
        path = Path(input_path)
        seen = set()
        match = re.search(r"(20\d{2})", path.name)
        expected_year = int(match.group(1)) if match else None
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            header = next(reader)
            date_col, city_col, industry_col, company_col, title_col, jd_col = (
                header.index(key) for key in (
                    "招聘发布日期", "工作城市", "上市公司行业", "企业名称", "招聘岗位", "职位描述",
                )
            )
            previous_line = reader.line_num
            for row in reader:
                line = previous_line + 1
                previous_line = reader.line_num
                if len(row) != len(header) or row[industry_col].strip() != INDUSTRY:
                    continue
                title_raw = row[title_col].strip()
                title = normalize_text(title_raw)
                if not JAVA_TITLE.search(title) or EXCLUDED_TITLE.search(title):
                    continue
                posted = parse_iso_date(row[date_col])
                jd = normalize_text(row[jd_col])
                company = normalize_text(row[company_col])
                if not posted or jd in MISSING_TOKENS or company in MISSING_TOKENS:
                    continue
                if expected_year is not None and posted.year != expected_year:
                    continue
                month = posted.strftime("%Y-%m")
                if not (start_month <= month <= end_month):
                    continue
                city_norm = normalize_city(row[city_col])
                key = dedup_digest(month, city_norm, INDUSTRY, company, title, jd).hex()
                if key in seen:
                    continue
                seen.add(key)
                denominators[month] += 1
                is_narrow = bool(BACKEND_NARROW.search(title))
                if is_narrow:
                    narrow_denominators[month] += 1
                terms = [term for term, pattern in TERMS.items() if pattern.search(jd)]
                alias_hits = sorted({m.lower() for m in ALIAS.findall(jd)})
                kind = "baseline_hit" if terms else "alias_only" if alias_hits else "comparison"
                wm_payload = "|".join((
                    month, city_norm, INDUSTRY, company, title, strip_html_and_watermark(jd),
                ))
                wm_key = hashlib.sha256(wm_payload.encode("utf-8")).hexdigest()[:16]
                item = {
                    "record_id": key,
                    "month": month,
                    "source_file": path.name,
                    "source_line": line,
                    "title": title_raw,
                    "is_narrow_backend": is_narrow,
                    "sample_type": kind,
                    "matched_terms": "|".join(terms),
                    "alias_terms": "|".join(alias_hits),
                    "watermark_dedup_key": wm_key,
                    "evidence": jd,
                }
                if kind == "comparison":
                    previous = comparison.get(month)
                    if previous is None or key < previous["record_id"]:
                        comparison[month] = item
                else:
                    reviews.append(item)

    reviews.extend(comparison.values())
    reviews.sort(key=lambda r: (r["sample_type"], r["month"], r["source_file"], r["source_line"]))
    return denominators, narrow_denominators, reviews


def scan(input_path):
    """Legacy single-year (2025) scan returning original 9-tuple review rows."""
    denominators, _, rich_reviews = scan_window([input_path], f"{YEAR}-01", f"{YEAR}-12")
    legacy_reviews = [
        (
            r["record_id"], r["month"], r["source_line"], r["title"],
            r["sample_type"], r["matched_terms"], r["evidence"], "", "",
        )
        for r in rich_reviews
    ]
    return denominators, legacy_reviews


def write_rows(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)


def write_csv_utf8(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)


def load_coverage_flags(audit_csv):
    flags = {}
    if audit_csv and Path(audit_csv).exists():
        with Path(audit_csv).open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                flags[row["month"]] = row["coverage_flag"]
    return flags


def summarize_window(
    output_dir, denominators, narrow_denominators, rich_reviews, review_path,
    coverage_audit=None, evidence_output=None,
):
    with Path(review_path).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    reviewed = {row["record_id"]: row for row in rows}
    scan_rows = {row["record_id"]: row for row in rich_reviews}
    if len(reviewed) != len(rows) or reviewed.keys() != scan_rows.keys():
        missing = sorted(scan_rows.keys() - reviewed.keys())
        extra = sorted(reviewed.keys() - scan_rows.keys())
        raise ValueError(
            f"Reviewed record IDs must match the scan exactly (missing={len(missing)}, extra={len(extra)})."
        )

    counts = Counter()
    term_verified = Counter()
    wm_verified_keys = {}
    narrow_verified = Counter()
    evidence_rows = []
    for key in sorted(scan_rows.keys(), key=lambda k: (scan_rows[k]["sample_type"], scan_rows[k]["month"], scan_rows[k]["source_line"])):
        scan_r = scan_rows[key]
        rev_r = reviewed[key]
        label = rev_r["label"].strip()
        reason = rev_r["reason"].strip()
        if label not in LABELS or not reason:
            raise ValueError(f"Missing review label or reason for {key}")
        month = scan_r["month"]
        sample_type = scan_r["sample_type"]
        counts[month, sample_type, label] += 1
        if label in ("explicit", "preferred"):
            if scan_r["is_narrow_backend"]:
                narrow_verified[month] += 1
            wm_verified_keys.setdefault(month, set()).add(scan_r["watermark_dedup_key"])
            matched = set(filter(None, scan_r["matched_terms"].split("|")))
            for t in ("agent", "rag", "llm"):
                if t in matched:
                    term_verified[month, t] += 1
            if sample_type == "alias_only":
                term_verified[month, "alias"] += 1
        evidence_rows.append((
            key, month, scan_r["source_file"], scan_r["source_line"], scan_r["title"],
            "1" if scan_r["is_narrow_backend"] else "0", sample_type,
            scan_r["matched_terms"], scan_r["alias_terms"], scan_r["watermark_dedup_key"],
            scan_r["evidence"], label, reason, rev_r.get("review_source", ""),
        ))

    coverage_flags = load_coverage_flags(coverage_audit)
    fields = (
        "month", "industry", "scope", "coverage_flag",
        "java_title_valid_jd", "narrow_backend_jd",
        "baseline_hit", "alias_only", "comparison_reviewed",
        "explicit_verified", "preferred_verified", "verified_total",
        "verified_pct", "explicit_pct",
        "narrow_backend_verified", "verified_watermark_dedup",
        "agent_verified", "rag_verified", "llm_verified", "alias_verified",
        "tool_use", "context", "out_of_scope", "uncertain", "no_signal",
    )
    monthly_rows = []
    for month in sorted(denominators):
        sizes = {
            sample: sum(counts[month, sample, label] for label in LABELS)
            for sample in ("baseline_hit", "alias_only", "comparison")
        }
        by_label = {label: sum(counts[month, sample, label] for sample in sizes) for label in LABELS}
        verified = by_label["explicit"] + by_label["preferred"]
        denom = denominators[month]
        monthly_rows.append((
            month, INDUSTRY, "全国样本／Java 开发标题候选（另附后端窄口径）",
            coverage_flags.get(month, "unknown"),
            denom, narrow_denominators[month],
            sizes["baseline_hit"], sizes["alias_only"], sizes["comparison"],
            by_label["explicit"], by_label["preferred"], verified,
            round(100 * verified / denom, 4),
            round(100 * by_label["explicit"] / denom, 4),
            narrow_verified[month], len(wm_verified_keys.get(month, set())),
            term_verified[month, "agent"], term_verified[month, "rag"],
            term_verified[month, "llm"], term_verified[month, "alias"],
            by_label["tool_use"], by_label["context"], by_label["out_of_scope"],
            by_label["uncertain"], by_label["no_signal"],
        ))
    write_csv_utf8(Path(output_dir) / "java_jd_monthly.csv", fields, monthly_rows)
    if evidence_output:
        ev_path = Path(evidence_output)
        ev_path.parent.mkdir(parents=True, exist_ok=True)
        write_rows(ev_path, WINDOW_REVIEW_FIELDS, evidence_rows)
    return monthly_rows


def summarize(output_dir, denominators, reviews, review_path):
    """Legacy single-year (2025) summary preserving exact original schema."""
    with review_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    reviewed = {row["record_id"]: row for row in rows}
    scan_rows = {row[0]: row for row in reviews}
    if len(reviewed) != len(rows) or reviewed.keys() != scan_rows.keys():
        raise ValueError("Reviewed record IDs must match the scan exactly.")
    counts = Counter()
    for key, row in reviewed.items():
        month, sample_type = scan_rows[key][1], scan_rows[key][4]
        if row["label"] not in LABELS or not row["reason"].strip():
            raise ValueError(f"Missing review label or reason for {key}")
        counts[month, sample_type, row["label"]] += 1

    fields = (
        "month", "industry", "scope", "java_title_valid_jd", "baseline_hit",
        "alias_only", "comparison_reviewed", "explicit_verified", "preferred_verified",
        "verified_total", "verified_pct", "tool_use", "context", "out_of_scope", "uncertain", "no_signal",
    )
    monthly_rows = []
    for month in sorted(denominators):
        sizes = {
            sample: sum(counts[month, sample, label] for label in LABELS)
            for sample in ("baseline_hit", "alias_only", "comparison")
        }
        by_label = {label: sum(counts[month, sample, label] for sample in sizes) for label in LABELS}
        verified = by_label["explicit"] + by_label["preferred"]
        monthly_rows.append((
            month, INDUSTRY, "全国样本／Java 开发标题候选",
            denominators[month], sizes["baseline_hit"], sizes["alias_only"],
            sizes["comparison"], by_label["explicit"], by_label["preferred"],
            verified, round(100 * verified / denominators[month], 4),
            by_label["tool_use"], by_label["context"], by_label["out_of_scope"], by_label["uncertain"],
            by_label["no_signal"],
        ))
    write_rows(output_dir / "java_jd_monthly.csv", fields, monthly_rows)


def resolve_inputs(input_arg, start_month, end_month):
    if input_arg is None:
        base = DEFAULT_INPUT
        if start_month and end_month:
            return [base / f"上市公司招聘数据{yr}.csv" for yr in month_range_years(start_month, end_month)]
        return [base / f"上市公司招聘数据{YEAR}.csv"]
    p = Path(input_arg)
    if p.is_dir():
        years = month_range_years(start_month, end_month) if (start_month and end_month) else [YEAR]
        return [p / f"上市公司招聘数据{yr}.csv" for yr in years]
    return [p]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Yearly CSV file or directory containing 上市公司招聘数据YYYY.csv")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--labels", type=Path, help="Reviewed ID, label and reason CSV")
    parser.add_argument("--start", help="Optional window start month YYYY-MM (enables multi-year window mode)")
    parser.add_argument("--end", help="Optional window end month YYYY-MM (enables multi-year window mode)")
    parser.add_argument(
        "--coverage-audit", type=Path,
        default=Path(__file__).resolve().parent / "outputs" / "clean-panel-v0.1" / "cleaning_audit_monthly.csv",
        help="Optional monthly audit CSV for coverage_flag in window mode",
    )
    parser.add_argument("--evidence-output", type=Path, help="Optional local path to write full JD evidence CSV")
    args = parser.parse_args()

    window_mode = bool(args.start or args.end)
    if window_mode and not (args.start and args.end):
        raise SystemExit("Both --start and --end must be supplied together.")

    args.output.mkdir(parents=True, exist_ok=True)
    if window_mode:
        input_paths = resolve_inputs(args.input, args.start, args.end)
        denominators, narrow_denominators, rich_reviews = scan_window(input_paths, args.start, args.end)
        if args.labels:
            summarize_window(
                args.output, denominators, narrow_denominators, rich_reviews, args.labels,
                coverage_audit=args.coverage_audit, evidence_output=args.evidence_output,
            )
        else:
            out_rows = [
                (
                    r["record_id"], r["month"], r["source_file"], r["source_line"], r["title"],
                    "1" if r["is_narrow_backend"] else "0", r["sample_type"],
                    r["matched_terms"], r["alias_terms"], r["watermark_dedup_key"],
                    r["evidence"], "", "", "",
                )
                for r in rich_reviews
            ]
            write_rows(args.output / "java_jd_review_local.csv", WINDOW_REVIEW_FIELDS, out_rows)
        types = Counter(row["sample_type"] for row in rich_reviews)
        print(
            f"Window {args.start}..{args.end} | Candidate JD: {sum(denominators.values())} "
            f"(narrow backend: {sum(narrow_denominators.values())}); review records: {dict(types)}"
        )
    else:
        input_path = resolve_inputs(args.input, None, None)[0]
        denominators, reviews = scan(input_path)
        if args.labels:
            summarize(args.output, denominators, reviews, args.labels)
        else:
            write_rows(args.output / "java_jd_review_local.csv", REVIEW_FIELDS, reviews)
        types = Counter(row[4] for row in reviews)
        print(f"Candidate JD: {sum(denominators.values())}; review records: {dict(types)}")


if __name__ == "__main__":
    main()
