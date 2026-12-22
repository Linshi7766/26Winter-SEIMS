"""Unit tests for java_jd_pilot.py (legacy 2025 mode + multi-year window mode)."""

import csv
import tempfile
import unittest
from pathlib import Path

import java_jd_pilot as pilot


HEADER = ("招聘发布日期", "工作城市", "上市公司行业", "来源", "企业名称", "招聘岗位", "职位描述")


def write_csv(path, rows):
    with Path(path).open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)


class JavaJdPilotTests(unittest.TestCase):
    def test_word_boundaries_do_not_false_match(self):
        self.assertIsNone(pilot.TERMS["agent"].search("Responsible for project management and engagement"))
        self.assertIsNotNone(pilot.TERMS["agent"].search("参与 AI Agent 与智能体编排"))
        self.assertIsNone(pilot.TERMS["rag"].search("storage average drag leverage"))
        self.assertIsNotNone(pilot.TERMS["rag"].search("熟悉 RAG 检索增强生成"))
        self.assertIsNotNone(pilot.TERMS["llm"].search("调用 LLMs 接口与大模型部署"))

    def test_strip_html_and_watermark_groups_duplicates(self):
        a = "<p>负责大模型后端开发。</p>该数据由<马克数据网>整理"
        b = "负责大模型后端开发。 www.macrodatas.cn"
        c = "负责大模型后端开发。。数据由马 克 数 据整理"
        d = "负责大模型后端开发。来自:马克团队"
        self.assertEqual(pilot.strip_html_and_watermark(a), pilot.strip_html_and_watermark(b))
        self.assertEqual(pilot.strip_html_and_watermark(a), pilot.strip_html_and_watermark(c))
        self.assertEqual(pilot.strip_html_and_watermark(a), pilot.strip_html_and_watermark(d))

    def test_scan_window_filters_months_dedups_and_splits_narrow_backend(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p24 = root / "上市公司招聘数据2024.csv"
            p25 = root / "上市公司招聘数据2025.csv"
            audit = root / "audit.csv"
            write_csv(p24, [
                # Out of window (2024-06) -> ignored
                ("2024-06-15", "北京", pilot.INDUSTRY, "p1", "甲公司", "Java开发", "负责大模型后端"),
                # Excluded title -> ignored
                ("2024-08-01", "北京", pilot.INDUSTRY, "p1", "甲公司", "Java开发实习", "负责大模型"),
                # Wrong industry -> ignored
                ("2024-08-01", "北京", "医药制造业", "p1", "甲公司", "Java开发", "负责大模型"),
                # Valid narrow backend + watermark duplicate pair in 2024-08
                ("2024-08-02", "北京", pilot.INDUSTRY, "p1", "甲公司", "Java后端工程师", "<p>负责大模型后端</p>www.macrodatas.cn"),
                ("2024-08-03", "北京市", pilot.INDUSTRY, "p2", "甲公司", "Java后端工程师", "负责大模型后端。关注公众号马克数据网"),
                # Valid wide comparison in 2024-08
                ("2024-08-05", "上海", pilot.INDUSTRY, "p1", "乙公司", "Java开发工程师", "负责SpringBoot系统开发"),
            ])
            write_csv(p25, [
                # Valid 2025-11 hit with agent + rag + llm
                ("2025-11-10", "北京", pilot.INDUSTRY, "p1", "丙公司", "Java开发工程师", "熟悉 Agent、RAG 与大模型应用"),
                # Valid 2025-11 alias_only
                ("2025-11-12", "北京", pilot.INDUSTRY, "p1", "丁公司", "Java后端开发", "了解 LangChain 优先"),
                # Out of window (2025-12 excluded when end=2025-11)
                ("2025-12-01", "北京", pilot.INDUSTRY, "p1", "戊公司", "Java后端", "大模型开发"),
                # Exact monthly duplicate -> dropped
                ("2025-11-20", "北京市", pilot.INDUSTRY, "p2", "丙公司", "Java开发工程师", "熟悉 Agent、RAG 与大模型应用"),
            ])
            with audit.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(("month", "coverage_flag"))
                w.writerow(("2024-08", "normal"))
                w.writerow(("2025-11", "normal"))

            denom, narrow, reviews = pilot.scan_window([p24, p25], "2024-07", "2025-11")
            self.assertEqual(dict(denom), {"2024-08": 3, "2025-11": 2})
            self.assertEqual(dict(narrow), {"2024-08": 2, "2025-11": 1})
            self.assertEqual(len(reviews), 5)  # 2 watermark hits + 1 comparison + 1 hit + 1 alias

            labels_path = root / "labels.csv"
            with labels_path.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(("record_id", "label", "reason"))
                for r in reviews:
                    lbl = (
                        "explicit" if r["sample_type"] == "baseline_hit"
                        else "preferred" if r["sample_type"] == "alias_only"
                        else "no_signal"
                    )
                    w.writerow((r["record_id"], lbl, "unit test"))

            out_dir = root / "out"
            out_dir.mkdir()
            pilot.summarize_window(out_dir, denom, narrow, reviews, labels_path, coverage_audit=audit)
            with (out_dir / "java_jd_monthly.csv").open(encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)
            r08, r11 = rows[0], rows[1]
            # 2024-08: 2 explicit watermark-dups -> verified_total=2, verified_watermark_dedup=1
            self.assertEqual(r08["coverage_flag"], "normal")
            self.assertEqual(r08["java_title_valid_jd"], "3")
            self.assertEqual(r08["narrow_backend_jd"], "2")
            self.assertEqual(r08["explicit_verified"], "2")
            self.assertEqual(r08["verified_watermark_dedup"], "1")
            self.assertEqual(r08["llm_verified"], "2")
            self.assertEqual(r08["agent_verified"], "0")
            # 2025-11: 1 explicit (agent+rag+llm) + 1 preferred (alias)
            self.assertEqual(r11["explicit_verified"], "1")
            self.assertEqual(r11["preferred_verified"], "1")
            self.assertEqual(r11["verified_total"], "2")
            self.assertEqual(r11["narrow_backend_verified"], "1")
            self.assertEqual(r11["agent_verified"], "1")
            self.assertEqual(r11["rag_verified"], "1")
            self.assertEqual(r11["llm_verified"], "1")
            self.assertEqual(r11["alias_verified"], "1")
            self.assertEqual(r11["verified_pct"], "100.0")
            self.assertEqual(r11["explicit_pct"], "50.0")

    def test_summarize_window_rejects_mismatched_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p25 = root / "上市公司招聘数据2025.csv"
            write_csv(p25, [
                ("2025-11-10", "北京", pilot.INDUSTRY, "p1", "丙公司", "Java开发", "大模型"),
            ])
            denom, narrow, reviews = pilot.scan_window([p25], "2025-11", "2025-11")
            labels_path = root / "bad_labels.csv"
            with labels_path.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(("record_id", "label", "reason"))
                w.writerow(("deadbeef", "explicit", "mismatch"))
            with self.assertRaises(ValueError):
                pilot.summarize_window(root, denom, narrow, reviews, labels_path)


if __name__ == "__main__":
    unittest.main()
