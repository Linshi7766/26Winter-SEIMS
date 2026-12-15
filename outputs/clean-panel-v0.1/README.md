# 招聘数据标准清洗面板 v0.1（2016-01 至 2026-02）

> 生成脚本：`clean_recruitment_panel.py` ｜ 生成日期：2026-12-15  
> 输入：`02-招聘数据集/分年份/上市公司招聘数据2016.csv` 至 `2026.csv`（自动排除 2014/15 稀疏表与 2026-03 截尾月）。

## 一、清洗漏斗核对

| 步骤 | 行数 | 占比 / 说明 |
|---|---:|---|
| 原始输入总行数（2016–2026） | 8,996,049 | 11 个分年文件，自动按列名兼容 23/24 列 |
| 剔除无效日期 | −8 | 8 个年份各 1 行 |
| 剔除缺失企业名或岗位名 | −200 | 空值 / `-` / `--` |
| 剔除 2026-03 截尾月（> 2026-02-28） | −19,064 | 2026-03 仅至 3 月 10 日 |
| 有效窗口内行数（2016-01 ~ 2026-02） | **8,976,777** | 覆盖 **122 个完整月** / **2016–2025 共 10 个完整年** |
| **月度跨平台去重移除** | **−497,326** | **5.54%**（2024 年 14.4%、2025 年 11.9%），按同月+规范化城市/行业/企业/岗位/描述合并 |
| **最终保留去重发布条数** | **8,479,451** | 21 个低覆盖月（全市场月度去重 < 15,000 条）标为 `low_coverage` |

## 二、文件清单

| 文件 | 行数 | 主键 | 用途 |
|---|---:|---|---|
| [national_industry_monthly.csv](national_industry_monthly.csv) | 9,650 | `month` + `industry` | 全国 × 行业 × 月（122 月）：画趋势对齐图、跨行业 **DID**、**ARIMA/ARIMAX** |
| [national_industry_yearly.csv](national_industry_yearly.csv) | 843 | `year` + `industry` | 全国 × 行业 × 年（2016–2025）：**4 年毕业跨度**与五年规划 2–5 年传导 |
| [city_industry_monthly.csv](city_industry_monthly.csv) | 109,354 | `month` + `city` + `industry` | Top 20 城市（统一带 `市`）× 行业 × 月：地方政策对齐、跨城市 **DID** |
| [cleaning_audit_monthly.csv](cleaning_audit_monthly.csv) | 122 | `month` | 每月大盘去重率、活跃平台数、最大平台占比、`coverage_flag` |
| [cleaning_report.json](cleaning_report.json) | — | — | 完整漏斗统计、Top 20 城市清单与分年明细 |

## 三、清洗与指标重构效果验证（全国 · 软件和信息技术服务业，2016–2025）

| 指标 | 全部 120 月 CV | 正常覆盖月（99 月）CV | 正常月最大/最小倍数 |
|---|---:|---:|---:|
| 原始发布条数 `raw_postings` | 1.26 | 1.12 | 77.7x |
| 月度去重条数 `dedup_postings` | 1.28 | 1.13 | 81.7x |
| 活跃雇主数 `distinct_employers` | 0.71 | 0.60 | 13.3x |
| 行业发布量占比 `industry_share_pct` | 0.55 | **0.35** | 6.7x |
| **活跃雇主占比 `employer_share_pct`** | **0.39** | **0.28** | **5.5x** |

- 跨 2022 平台断崖（2021 → 2022 原始条数骤降 70%），全国软件行业 **`employer_share_pct` 仍保持平稳（7.02% → 7.54%）**，适合做跨 10 年长周期对齐、DID 与 ARIMA 建模。

## 四、伙伴快速对接示例（Python / pandas）

```python
import pandas as pd

panel = pd.read_csv("outputs/clean-panel-v0.1/national_industry_monthly.csv")
# 过滤采集断崖月（稳健性检验可对比不过滤版本）
panel_normal = panel[panel["coverage_flag"] == "normal"]

# 与政策表按 month + industry 一键合并
# merged = panel_normal.merge(policy_monthly, on=["month", "industry"], how="left")
```

## 五、复跑命令

```powershell
python -B -X utf8 -m unittest -v
python -B -X utf8 clean_recruitment_panel.py --output outputs/clean-panel-rerun
```
