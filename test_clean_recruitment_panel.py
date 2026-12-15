import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path

from clean_recruitment_panel import (
    REQUIRED_FIELDS,
    is_single_city,
    normalize_city,
    process_files,
)


def write_sample_csv(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


class CleanRecruitmentPanelTests(unittest.TestCase):
    def test_normalize_city_merges_bare_and_suffixed(self):
        self.assertEqual(normalize_city("北京"), "北京市")
        self.assertEqual(normalize_city("北京市"), "北京市")
        self.assertEqual(normalize_city("上海"), "上海市")
        self.assertEqual(normalize_city("  深圳  "), "深圳市")
        self.assertEqual(normalize_city("杭州"), "杭州市")
        self.assertEqual(normalize_city("杭州市"), "杭州市")
        self.assertEqual(normalize_city("广州"), "广州市")
        self.assertEqual(normalize_city("苏州"), "苏州市")
        self.assertEqual(normalize_city("大理白族自治州"), "大理白族自治州")
        self.assertEqual(normalize_city("香港"), "香港")
        self.assertEqual(normalize_city("--"), "")
        self.assertTrue(is_single_city("北京市"))
        self.assertFalse(is_single_city("北京市/上海市"))
        self.assertFalse(is_single_city("全国"))

    def test_monthly_cross_platform_dedup_and_shares(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p2025 = root / "上市公司招聘数据2025.csv"
            p2026 = root / "上市公司招聘数据2026.csv"
            header24 = list(REQUIRED_FIELDS) + [""]
            header23 = list(REQUIRED_FIELDS)

            # 2025-05 has:
            # - CoA Software reposted on different day AND different platform (should collapse 3 -> 1)
            # - CoB Software distinct job (1)
            # - CoC Auto distinct job (1)
            # - invalid date (dropped), missing company (dropped)
            # 2025-06 has:
            # - CoA Software again in next month (kept as new monthly posting; yearly employer union stays 2 for Software!)
            write_sample_csv(p2025, header24, [
                ["2025-05-01", "北京", "软件和信息技术服务业", "平台4", "公司A", "Python开发", "熟悉SQL", ""],
                ["2025-05-12", "北京市", "软件和信息技术服务业", "平台4", "公司A", "python开发", "熟悉sql", ""],
                ["2025-05-15", "北京", "软件和信息技术服务业", "平台2", "公司A", "Python开发", "熟悉SQL", ""],
                ["2025-05-18", "上海", "软件和信息技术服务业", "平台4", "公司B", "数据分析", "熟悉Python", ""],
                ["2025-05-20", "北京", "汽车制造业", "平台2", "公司C", "算法工程师", "自动驾驶", ""],
                ["2025-06-03", "北京", "软件和信息技术服务业", "平台4", "公司A", "Python开发", "熟悉SQL", ""],
                ["bad-date", "北京", "软件和信息技术服务业", "平台4", "公司A", "坏日期", "描述", ""],
                ["2025-05-09", "北京", "软件和信息技术服务业", "平台4", "--", "缺企业", "描述", ""],
            ])
            # 2026-02 valid, 2026-03 partial endpoint should be dropped by END_DATE
            write_sample_csv(p2026, header23, [
                ["2026-02-10", "北京", "软件和信息技术服务业", "平台4", "公司A", "AI工程师", "LLM"],
                ["2026-03-05", "北京", "软件和信息技术服务业", "平台4", "公司A", "截尾月岗位", "应被剔除"],
            ])

            nat_m, nat_y, city_m, audit_m, report = process_files(
                [(2025, p2025), (2026, p2026)],
                start_date=date(2025, 1, 1),
                end_date=date(2026, 2, 28),
                low_coverage_threshold=2,
                top_cities_n=2,
            )

            # Funnel verification
            self.assertEqual(report["funnel"]["raw_rows_total"], 10)
            self.assertEqual(report["funnel"]["dropped_invalid_date"], 1)
            self.assertEqual(report["funnel"]["dropped_missing_identity"], 1)
            self.assertEqual(report["funnel"]["dropped_outside_window"], 1)
            self.assertEqual(report["funnel"]["valid_rows_in_window"], 7)
            self.assertEqual(report["funnel"]["dropped_monthly_duplicates"], 2)
            self.assertEqual(report["funnel"]["retained_dedup_postings"], 5)

            # Check 2025-05 Software national monthly row
            may_sw = [r for r in nat_m if r["month"] == "2025-05" and r["industry"] == "软件和信息技术服务业"][0]
            self.assertEqual(may_sw["raw_postings"], 4)
            self.assertEqual(may_sw["dedup_postings"], 2)
            self.assertEqual(may_sw["distinct_employers"], 2)
            self.assertEqual(may_sw["total_market_postings"], 3)
            self.assertAlmostEqual(may_sw["industry_share_pct"], 66.6667, places=3)
            self.assertEqual(may_sw["coverage_flag"], "normal")

            # Check 2025-06 flagged low_coverage (only 1 posting < threshold 2)
            jun_sw = [r for r in nat_m if r["month"] == "2025-06"][0]
            self.assertEqual(jun_sw["coverage_flag"], "low_coverage")

            # Check yearly table excludes 2026 (incomplete year) and computes true employer union for 2025
            self.assertEqual({r["year"] for r in nat_y}, {2025})
            y25_sw = [r for r in nat_y if r["industry"] == "软件和信息技术服务业"][0]
            self.assertEqual(y25_sw["dedup_postings"], 3)      # 2 in May + 1 in June
            self.assertEqual(y25_sw["distinct_employers"], 2)  # CoA + CoB union, not 2+1=3!
            self.assertEqual(y25_sw["active_months"], 2)

            # Check Beijing city table merged '北京' and '北京市'
            bj_may_sw = [r for r in city_m if r["month"] == "2025-05" and r["city"] == "北京市" and r["industry"] == "软件和信息技术服务业"][0]
            self.assertEqual(bj_may_sw["raw_postings"], 3)
            self.assertEqual(bj_may_sw["dedup_postings"], 1)
            self.assertEqual(bj_may_sw["city_market_postings"], 2)
            self.assertAlmostEqual(bj_may_sw["industry_share_pct"], 50.0)


if __name__ == "__main__":
    unittest.main()
