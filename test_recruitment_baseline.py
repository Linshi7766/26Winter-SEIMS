import csv
import tempfile
import unittest
from pathlib import Path

from recruitment_baseline import audit_months, backtest


class BaselineTests(unittest.TestCase):
    def test_source_duplicates_missing_identity_and_cutoff(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "2024.csv"
            fields = [
                "招聘发布日期", "工作城市", "上市公司行业", "来源",
                "企业名称", "招聘岗位", "工作区域", "工作地点", "职位描述",
            ]
            record = ["2024-01-10", "北京", "软件和信息技术服务业", "平台4",
                      "公司", "工程师", "海淀", "办公楼", "职责"]
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(fields)
                writer.writerow(record)
                writer.writerow([record[0], "北京市", *record[2:]])
                writer.writerow([*record[:3], "平台2", *record[4:]])
                writer.writerow([*record[:4], "", *record[5:]])
                writer.writerow(["2024-03-10", *record[1:]])
            rows, summary = audit_months([(2024, path)])
        lookup = {(row["month"], row["source"]): row for row in rows}
        jan = lookup["2024-01", "平台4"]
        self.assertEqual((jan["raw"], jan["count"], jan["duplicates"], jan["missing_identity"]), (3, 1, 1, 1))
        self.assertEqual(lookup["2024-01", "平台2"]["count"], 1)
        self.assertEqual(lookup["2024-02", "平台4"]["status"], "no_source_records")
        self.assertEqual(lookup["2024-03", "平台4"]["status"], "partial_endpoint")
        self.assertEqual(summary["last_date"], "2024-03-10")

    def test_backtest_uses_identical_dates_and_past_values(self):
        months = [f"2024-{month:02d}" for month in range(1, 13)] + ["2025-01", "2025-02"]
        rows = [
            {"month": month, "count": index, "source": "平台4", "status": "observed"}
            for index, month in enumerate(months, 1)
        ]
        rows[-1]["status"] = "partial_endpoint"
        detail, summary = backtest(rows, "平台4", 2025)
        self.assertEqual({row["target_month"] for row in detail}, {"2025-01"})
        self.assertEqual({row["model"]: row["prediction"] for row in detail},
                         {"last_month": 12, "last_year": 1, "mean_last_3": 11})
        self.assertEqual({row["model"]: row["mae"] for row in summary},
                         {"last_month": 1, "last_year": 12, "mean_last_3": 2})
        rows[10]["status"] = "no_source_records"
        self.assertEqual(backtest(rows, "平台4", 2025), ([], []))


if __name__ == "__main__":
    unittest.main()
