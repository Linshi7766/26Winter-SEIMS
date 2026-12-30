# SEIMS 算法线路一：未来岗位规模与行业机会预测

本仓库承载「校企智配系统 SEIMS」算法线路一的**数据清洗、无政策基准预测、政策—行业特征提取与双线合流对照**全部代码、标准中间表与协作交接记录。

> **当前主线状态（2026-12-30 · `PR #1–#11、#13–#14` 已合入 `main @ 54df05c` · 融合分支 `software-policy-job-integration` 待合入 · 单测 `35/35` 通过）**
>
> - **招聘基准与细粒度岗位线（[@Linshi7766](https://github.com/Linshi7766)）**：已完成 899.6 万条全量清洗与 7 模型 24 月零泄漏回测底板（WAPE `40.06% → 7.42%`）；`PR #13` 已合入 `2024-07` 至 `2025-12`（18 个正常月）Java 岗位扩窗面板（`outputs/java-jd-202407-202512/`：宽口径 **3,439 条**、窄口径后端 **137 条**，69 条复核核实命中 **45 条 / `1.31%`**，去水印参考 **39 条 / `1.13%`**，2024-H2 `1.00%` → 2025-H1 `0.65%` → 2025-H2 **`3.08%`**）。
> - **政策特征线（[@CherryZhang123321](https://github.com/CherryZhang123321)）**：`PR #6` 已合入 14,874 份政策正文包与标注样本；`PR #14`（`54df05c`）已合入 54 个月政策时间轴（`2021-07`–`2025-12` 共 **240 份**、观察窗新增 **82 份**，`policy/policy_industry_monthly.csv` 与 `policy/software_timeline/`）。待补齐 A/B 原标签、四主题分类、`07b`/`09e`/`09m` 缺件及 2024-H2 新增 21 条复核回执。
> - **首轮双线融合（本分支 `software-policy-job-integration`）**：已完成 [outputs/software-policy-job-integration-v0.1/](outputs/software-policy-job-integration-v0.1/README.md)（18 行唯一粒度对齐表、82 份观察窗政策回查表、27 份已知起点作用区间表、2 张 200 DPI 对齐图及离线交互 HTML 看板），全仓 **`35/35`** 单测通过；下一步待伙伴复核后合入 `main`，再进入预测增益消融与正式 DID 检验。

---

## 一、快速导航（当前有效唯一入口）

> **致协作者与 AI Agent**：仓库保留了早期试跑产物以便追溯。开展新实验、拼表或引用数字时，**请只读取下表中的当前有效入口**，不要误用底部「历史存档」目录的旧口径数据。

| 类别 | 路径 | 说明 |
| :--- | :--- | :--- |
| **协作交接总账** | [HANDOFF.md](HANDOFF.md) | 最新双线进度、PR #1–#14 里程碑与下一步待办 |
| **双线融合对齐产物** | [outputs/software-policy-job-integration-v0.1/](outputs/software-policy-job-integration-v0.1/README.md) | **首轮融合输出**（18 行主表、82 份回查表、27 份作用区间、2 图与离线 HTML 看板） |
| **政策 54 月时间轴** | [policy/software_timeline/README.md](policy/software_timeline/README.md) | **PR #14 已合入**：`policy/policy_industry_monthly.csv`（54 月/240 份）、对齐表与滞后特征 |
| **双人融合协作约定** | [软件行业政策与岗位融合-双人协作约定.md](软件行业政策与岗位融合-双人协作约定.md) | **v0.2 已确认**（2026-12-22 于 [Issue #12](https://github.com/Linshi7766/26Winter-SEIMS/issues/12) 敲定范围，PR #14 已交首版月表） |
| **Java JD 18 月扩窗面板** | [outputs/java-jd-202407-202512/](outputs/java-jd-202407-202512/README.md) | **当前拼表用岗位月表**（`2024-07` 至 `2025-12`，3,439 候选、69 条复核、45 条命中 / `1.31%`） |
| **Java JD 2025 单年试跑** | [outputs/java-jd-pilot-2025/](outputs/java-jd-pilot-2025/README.md) | PR #11 原 2025 年单年试跑保留兼容 |
| **软件岗位目录与分类** | [outputs/软件行业招聘岗位目录-汇总.md](outputs/软件行业招聘岗位目录-汇总.md) · [参考来源](软件行业岗位分类-参考来源.md) | 108.3 万去重标题初判汇总（PR #10）与国标/职业大典依据（PR #9） |
| **软件活跃度多维分析** | [outputs/软件行业活跃雇主占比-多维分析.html](outputs/软件行业活跃雇主占比-多维分析.html) | 全国年/月、共同正常月、前 20 城对比与发帖强度（PR #7） |
| **招聘汇报长卷** | [outputs/SEIMS线路一-阶段成果长卷汇报-20261216.html](outputs/SEIMS线路一-阶段成果长卷汇报-20261216.html) | 100% 离线交互式长卷汇报（清洗 · 10年趋势 · 7模型回测） |
| **政策阶段汇报** | [outputs/招聘与政策研究_阶段进展汇报_20261216.pptx](outputs/招聘与政策研究_阶段进展汇报_20261216.pptx) | 伙伴政策清洗、行业归类 V27 验收与下一步方案（PR #6） |
| **标准招聘面板** | [outputs/clean-panel-v0.1/](outputs/clean-panel-v0.1/README.md) | **拼表主表**：全国行业月表 (`national_industry_monthly.csv`) / 年表 / 前20城月表 / 覆核表 |
| **7 模型回测底板** | [七模型滚动回测对比报告-20261215.md](七模型滚动回测对比报告-20261215.md) | 24 月零泄漏滚动回测报告，明细在 `outputs/benchmark-v0.1/` |
| **数据质量审计** | [招聘数据质量审计报告-20261215.md](招聘数据质量审计报告-20261215.md) | 899.6 万行全量审计（重发率 12%–15%、2022 平台断崖证据） |
| **政策正文与标注** | [policy/政策附件与行业关联算法_阶段交接_20261216.md](policy/政策附件与行业关联算法_阶段交接_20261216.md) | 14,874 份政策正文压缩包 + `policy/annotation_samples/` 3 份验收样本 |
| **高清分析图** | [outputs/figures-v0.1/](outputs/figures-v0.1/) | `fig1` 清洗稳定性、`fig2` 十年行业趋势、`fig3` 七模型回测（`fig4` 为 DID 探索图留存备查） |
| **探索性 DID 试点** | [DID政策有效性检验试点报告-20261215.md](DID政策有效性检验试点报告-20261215.md) | 北京试点脚本与诊断留存，待全国政策特征定稿后升级复跑 |

---

## 二、核心实测结果速览

### 1. 全量招聘数据清洗与口径稳定性（2016-01 至 2026-02）
- 原始扫描 `8,996,049` 行 → 剔除 2026-03 截尾月（`-19,064`）、缺失身份/无效日期（`-208`）、同月跨平台重发（`-497,326`，占 `5.54%`，2024–2025 高达 `12%–15%`）→ 保留 **`8,479,451`** 条唯一岗（122 完整月，标记 21 个 `<15,000` 条的低覆盖月）。
- 全国软件业正常月（99 个月）10 年波动率（变异系数 CV）：
  - 原始绝对条数：`1.12`（受 2022 活跃采集平台从 43–88 个骤降至 2–5 个影响）
  - 去重岗位占比 (`industry_share_pct`)：`0.35`（降 69%）
  - **推荐主口径 · 活跃雇主占比 (`employer_share_pct`)：`0.28`（降 75%）**

### 2. 7 模型 24 个月零泄漏滚动回测（2024–2025，5 大重点行业正常月均值 WAPE）

| 模型 | 模型定位 | 活跃雇主占比 WAPE (%) | 去重绝对条数 WAPE (%) |
| :--- | :--- | ---: | ---: |
| **上月值预测** (`naive_last`) | 最简单基线 | **7.42%** | 47.19% |
| **SARIMA** | 经典时间序列主力 | **8.03%** | **40.06%**（5 行业全第 1） |
| **移动平均(3月)** (`moving_avg_3`) | 平滑趋势基线 | 10.07% | 57.36% |
| **岭回归** (`ridge`) | 线性特征预测 | 10.25% | 44.88% |
| **XGBoost** | 非线性对照 | 13.00% | 54.91% |
| **LightGBM** | 非线性树模型 | 13.23% | 53.05% |
| **去年同期预测** (`seasonal_naive`) | 纯季节性基线 | 28.82% | 91.76% |

> 换用「活跃雇主占比」后，平均误差较旧绝对条数口径压缩超 **80%**；SARIMA 在医药制造（**3.91%**）与汽车制造（**7.77%**）拿下全场第一，下一步接入政策特征后直接升级为 **SARIMAX**，并与岭回归/多行业面板树模型同窗对照。

---

## 三、双人（+ 双 Agent）协作约定

为避免并行开发出现合并冲突或字段对不上，双方约定以下三条边界：

1. **目录分工（互不踩踏）**
   - **招聘清洗与基准/合流建模（Linshi7766）**：维护根目录清洗/回测/画图脚本及 `outputs/clean-panel-*`、`outputs/benchmark-*`、`outputs/figures-*`。
   - **政策清洗与行业特征提取（CherryZhang123321）**：政策提取脚本、标注样本与定稿月度政策表统一放在 `policy/` 下（阶段汇报可放在 `outputs/`）。
2. **下周拼表接口契约（强烈建议锁死字段）**
   - 政策侧定稿后建议导出：`policy/policy_industry_monthly.csv`（UTF-8 编码）。
   - 主键与招聘主表 [national_industry_monthly.csv](outputs/clean-panel-v0.1/national_industry_monthly.csv) 严格一致：
     - `month`：`YYYY-MM` 字符串（如 `2025-04`）
     - `industry`：国标/证监会行业全称（如 `软件和信息技术服务业`、`医药制造业`、`汽车制造业`）
     - 特征列：`policy_count_A`、`policy_count_AB`（以及可选的滞后窗口列、规划/专项分类列或政策力度列）
3. **分支与大文件规则**
   - 每轮改动在各自功能分支完成，跑通单测后提 PR 审阅合入 `main`。
   - **原始招聘全表与 >10 MB 的大型压缩包留存本地/网盘，不再反复覆盖提交进 Git**；仓库仅沉淀代码、标注样本、轻量汇总表与报告。

---

## 四、核心脚本与一键复跑

```powershell
# 1. 运行全部 35 项单元测试（每次提 PR 前必跑）
python -B -X utf8 -m unittest -v

# 2. 重新生成双线融合表、两张高清图、离线看板 HTML 与说明
python -B -X utf8 .\integrate_software_policy_jobs.py

# 3. 重跑全量招聘数据清洗（需本地指定原始招聘分年目录）
python -B -X utf8 .\clean_recruitment_panel.py --input "<本地招聘CSV目录>" --output .\outputs\clean-panel-rerun

# 4. 重跑 7 模型 24 个月滚动回测（直接读取仓库内标准清洗面板）
python -B -X utf8 .\model_benchmark.py --input .\outputs\clean-panel-v0.1\national_industry_monthly.csv --output .\outputs\benchmark-rerun

# 5. 重绘高清分析图
python -B -X utf8 .\plot_analysis_figures.py

# 6. 重跑 2024-07 至 2025-12 Java 岗位 AI 技能扩窗面板（需本地指定分年 CSV 目录）
python -B -X utf8 .\java_jd_pilot.py --start 2024-07 --end 2025-12 --output .\outputs\java-jd-202407-202512 --labels .\outputs\java-jd-202407-202512\java_jd_labels.csv

# 7. 兼容重跑 2025 年单年试跑
python -B -X utf8 .\java_jd_pilot.py --input "<本地2025招聘CSV>" --output .\outputs\java-jd-pilot-rerun --labels .\outputs\java-jd-pilot-2025\java_jd_labels.csv
```

---

## 五、历史存档目录（仅留存追溯，新开发勿直接引用）

仓库早期（2026-11-26 至 2026-12-06）北京单城/平台 4 试跑代码与产物保留以备追溯：
- 脚本：`recruitment_baseline.py`、`rolling_backtest.py`、`employer_concentration.py`、`policy_feature_backtest.py`、`align_policy_pilot.py`
- 产物：`outputs/v0.1/`、`outputs/rolling-v0.1/`、`outputs/employer-concentration-v0.1/`、`outputs/policy-gain-v0.1/`、`招聘发布量预测-首轮回测展示.html`
- 文档：`伙伴政策链路PPT复核-20261202.md`、`政策数据摘录要求-20261130.md`、`政策特征同窗回测比较-20261202.md`、`滚动回测与雇主集中度-20261206.md`
