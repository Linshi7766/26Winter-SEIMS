"""Screen 2025 Java development JD candidates and aggregate reviewed AI signals."""

import argparse
import csv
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
YEAR = 2025
LABELS = {
    "explicit", "preferred", "tool_use", "context", "out_of_scope", "uncertain", "no_signal",
}
REVIEW_FIELDS = (
    "record_id", "month", "source_line", "title", "sample_type", "matched_terms",
    "evidence", "label", "reason",
)


def scan(input_path):
    seen = set()
    denominators = Counter()
    reviews = []
    comparison = {}
    with input_path.open(encoding="utf-8-sig", newline="") as stream:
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
            title = normalize_text(row[title_col])
            if not JAVA_TITLE.search(title) or EXCLUDED_TITLE.search(title):
                continue
            posted = parse_iso_date(row[date_col])
            jd = normalize_text(row[jd_col])
            company = normalize_text(row[company_col])
            if not posted or posted.year != YEAR or jd in MISSING_TOKENS or company in MISSING_TOKENS:
                continue
            month = posted.strftime("%Y-%m")
            key = dedup_digest(
                month, normalize_city(row[city_col]), INDUSTRY, company, title, jd,
            ).hex()
            if key in seen:
                continue
            seen.add(key)
            denominators[month] += 1
            terms = [term for term, pattern in TERMS.items() if pattern.search(jd)]
            kind = "baseline_hit" if terms else "alias_only" if ALIAS.search(jd) else "comparison"
            item = (key, month, line, row[title_col].strip(), kind, "|".join(terms), jd, "", "")
            if kind == "comparison":
                previous = comparison.get(month)
                if previous is None or key < previous[0]:
                    comparison[month] = item
            else:
                reviews.append(item)
    reviews.extend(comparison.values())
    return denominators, sorted(reviews, key=lambda row: (row[4], row[1], row[2]))


def write_rows(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)


def summarize(output_dir, denominators, reviews, review_path):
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT / "上市公司招聘数据2025.csv")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--labels", type=Path, help="Reviewed ID, label and reason CSV")
    args = parser.parse_args()
    denominators, reviews = scan(args.input)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.labels:
        summarize(args.output, denominators, reviews, args.labels)
    else:
        write_rows(args.output / "java_jd_review_local.csv", REVIEW_FIELDS, reviews)
    types = Counter(row[4] for row in reviews)
    print(f"Candidate JD: {sum(denominators.values())}; review records: {dict(types)}")


if __name__ == "__main__":
    main()
