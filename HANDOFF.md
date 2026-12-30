# SEIMS 线路一进度与双线交接

## 当前协作状态（2026-12-30 · `PR #1–#11、#13–#14` 已合入 `main @ 54df05c` · 融合分支待合入 · 单测 `35/35`）

当前算法线路一已完成**双线底表入库与首轮描述性融合对齐**，下一步在伙伴复核后进入**口径补齐（A/B 与四主题）与预测增益消融 / 正式 DID 检验**：

| 主线 | 负责人 | 已完成交付 | 下一步待办 |
| :--- | :--- | :--- | :--- |
| **招聘数据清洗、基准预测与细粒度岗位线** | `@Linshi7766` | 899.6 万条全量清洗面板、7 模型 24 月零泄漏回测底板、`PR #7–#11` 细粒度产出、`PR #13`（`fb01af5`）18 个月 Java JD 扩窗（3,439 宽 / 137 窄，45 条命中 / `1.31%`，去水印 39 条 / `1.13%`） | ① 等伙伴抽检 2024-H2 新增的 21 条初审记录；② 配合系统组确定模块 8「数据看板」字段与展示角色 |
| **政策清洗与行业特征提取线** | `@CherryZhang123321` | `PR #6`（`b09a051`）政策正文包与标注样本；`PR #14`（`54df05c`）已合入 54 个月政策时间轴（`2021-07`–`2025-12` 共 240 份、观察窗新增 82 份、`policy/policy_industry_monthly.csv` 与 `08_对齐18_v2.csv`/`08b_上月特征18_v2.csv`） | ① 补齐 `07b`/`09e`/`09m` 缺件；② 分阶段补齐 A/B 原标签、4 类主题标签及跨行业政策过滤（现 240 份中含 29 份跨行业标题词粗筛提示）；③ 抽检 2024-H2 的 21 条 Java AI 初审 |
| **双线融合（首轮对齐）** | `@Linshi7766` 汇总 · `@CherryZhang123321` 复核 | 分支 `software-policy-job-integration` 已产出 [outputs/software-policy-job-integration-v0.1/](outputs/software-policy-job-integration-v0.1/README.md)（18 行对齐表、82 份政策回查表、27 份作用区间表、2 张 200 DPI 图、零 CDN 离线 HTML 看板）与 `test_integrate_software_policy_jobs.py`（全仓 **`35/35`** 单测通过） | 伙伴复核事件/落月/抽样月份并合入 `main`；待 A/B 与四主题冻结后跑 4 档消融同窗预测对比 |

### 下一步合流接口速查（详见 [协作约定 v0.2](软件行业政策与岗位融合-双人协作约定.md) 与 [README.md](README.md#三双人--双-agent协作约定)）
- **确认入口**：[Issue #12｜软件行业政策与岗位融合样例范围](https://github.com/Linshi7766/26Winter-SEIMS/issues/12)（范围已定，PR #13 与 PR #14 已合入）。
- **融合产出主表**：**`outputs/software-policy-job-integration-v0.1/integrated_monthly_202407_202512.csv`**（18 行唯一粒度，`alignment_granularity=行业`，同时含同期与 `lag1m_*` 防泄漏特征）。
- **底表入口**：招聘侧 `outputs/clean-panel-v0.1/national_industry_monthly.csv`、`outputs/java-jd-202407-202512/java_jd_monthly.csv`；政策侧 `policy/policy_industry_monthly.csv`、`policy/software_timeline/`（读取 CSV 请用 `utf-8-sig`）。
- **系统侧衔接**：与系统组对齐 SEIMS 模块 8「数据看板」对外展示口径（面向高校就业中心、运营/企业管理员及是否开学生端只读入口）。

---

## 阶段进展时间线（按倒序归档）

### 2026-12-30 · PR #14 合入政策 54 月表 & 首轮双线融合分支（`software-policy-job-integration`）
- 审阅伙伴 12-29 推送的 `codex/software-timeline-1229`（`1296e08`），全量校验 54/54 主键唯一、240/240 主表链接齐全、与 PR #13 全部 25 个共享列 0 差异、`08b` 滞后值 0 差异；创建并合并 [PR #14](https://github.com/Linshi7766/26Winter-SEIMS/pull/14) 入 `main`（`54df05c`）。
- 在 `software-policy-job-integration` 分支完成 `integrate_software_policy_jobs.py`、`test_integrate_software_policy_jobs.py`（全仓 **`35/35`** 单测通过）与 `outputs/software-policy-job-integration-v0.1/`（18 行对齐表、82 份观察窗政策回查表、27 份作用区间表、2 张 200 DPI 图、零 CDN 离线 HTML 看板与复现说明），并同步修订 `README.md`、`HANDOFF.md` 与协作约定 v0.2 状态勾选。

### 2026-12-22 · Issue #12 范围确认与 Java JD 18 个月扩窗面板（已通过 [PR #13](https://github.com/Linshi7766/26Winter-SEIMS/pull/13) 合入 `main` `fb01af5`）
- `@CherryZhang123321` 于 `2026-12-22 01:10`（北京时间）在 [Issue #12](https://github.com/Linshi7766/26Winter-SEIMS/issues/12) 回复确认 6 项共识：Java 后端开发（三指标全留）、全国口径、`2024-07` 至 `2025-12` 观察窗（另向前多留 36 个月历史政策）、保留原文与起止/未知及 A/B 标签、新增人工智能/大模型/数字化转型/软件产业扶持 4 类主题标签、先验收对齐再做预测与正式 DID。
- 将 `java_jd_pilot.py` 扩展支持跨年窗口、`narrow_backend_jd` 参考分母、`agent/rag/llm/alias` 分项与 HTML/水印重复审计列（旧 2025 单年模式 100% 向后兼容），新增 `test_java_jd_pilot.py`（全仓 **31/31** 单测通过）。
- 生成 [`outputs/java-jd-202407-202512/`](outputs/java-jd-202407-202512/README.md)：18 个正常月宽口径 3,439 条（窄口径 137 条），69 条复核核实命中 **45 条 / `1.31%`**（明确要求 27、加分项 18；去水印重复参考 39 条 / `1.13%`）；半年对比显现跃迁：**2024-H2 `1.00%`（仅 `llm`/`aigc`）→ 2025-H1 `0.65%`（`agent` 萌芽）→ 2025-H2 `3.08%`（`agent=5, rag=5` 爆发）**。
- 更新 [协作约定 v0.2](软件行业政策与岗位融合-双人协作约定.md)、[README.md](README.md) 与本交接页。

### 2026-12-21 · PR #7–#11 合入 `main`（`647dad1`）与确认 Issue #12
- 将 12-17 推送的 5 个功能分支全部开 PR 并合并入 `main`（`ce65eb7..647dad1`，零冲突，本地已快进同步）：
  - [PR #7](https://github.com/Linshi7766/26Winter-SEIMS/pull/7)（`bb9da91`）：[软件行业活跃雇主占比-多维分析.html](outputs/软件行业活跃雇主占比-多维分析.html)
  - [PR #8](https://github.com/Linshi7766/26Winter-SEIMS/pull/8)（`820e2a4`）：[软件行业政策与岗位融合-双人协作约定.md](软件行业政策与岗位融合-双人协作约定.md)（v0.1 草案）
  - [PR #9](https://github.com/Linshi7766/26Winter-SEIMS/pull/9)（`3ff27e8`）：[软件行业岗位分类-参考来源.md](软件行业岗位分类-参考来源.md)
  - [PR #10](https://github.com/Linshi7766/26Winter-SEIMS/pull/10)（`d1d80e8`）：[软件行业招聘岗位目录-汇总.md](outputs/软件行业招聘岗位目录-汇总.md)（1,170,230 原始 → 1,083,144 去重、469,965 规范化标题）
  - [PR #11](https://github.com/Linshi7766/26Winter-SEIMS/pull/11)（`647dad1`）：[java_jd_pilot.py](java_jd_pilot.py) 与 [outputs/java-jd-pilot-2025/](outputs/java-jd-pilot-2025/README.md)（2025 年 Java 开发候选 1,944 条有效 JD，首轮复核 48 条，核实命中 30 条 / `1.54%`，明确要求 13、加分项 17；11 月 `4.49%`、12 月 `3.38%`）
- 开启协作确认 [Issue #12](https://github.com/Linshi7766/26Winter-SEIMS/issues/12)，等待 `@CherryZhang123321` 勾选确认首轮样例岗位组、地理范围、共同月份窗口与交付日期。

### 2026-12-16 · PR #6 伙伴政策线阶段交接已合入 `main`（`b09a051`）
- 合并 `@CherryZhang123321` 提交的 `codex/progress-2026-12-16` 分支（7 个文件，单测保持 `27/27` 通过）：
  - [政策附件与行业关联算法交接](policy/政策附件与行业关联算法_阶段交接_20261216.md)
  - [招聘与政策研究阶段进展汇报 PPT](outputs/招聘与政策研究_阶段进展汇报_20261216.pptx)
  - 政策正文压缩包 `policy/国务院与部门政策正文_20261216.zip`（14,874 条，36.2 MB）
  - 3 份标注验收样本 `policy/annotation_samples/`（核查独立验收 20 条中 V27 的 7 处偏差全部为 A/B 角色互换，合并 A+B 直接相关命中率达 20/20）
  - 脱敏招聘抽样 `outputs/job_sample_脱敏抽样.csv`（260 行）
- 同步补充仓库整理与离线汇报长卷：[SEIMS线路一-阶段成果长卷汇报-20261216.html](outputs/SEIMS线路一-阶段成果长卷汇报-20261216.html)（已按双线分工剔除未定稿政策 DID 段落，聚焦招聘基准线汇报）。

### 2026-12-15 深夜 · PR #5 核心分析图与北京政策 DID 探索试点（`7534067`）
- 完成 4 张高分辨率分析图（`outputs/figures-v0.1/`：`fig1` 清洗稳定性、`fig2` 十年行业趋势与政策时点、`fig3` 七模型回测、`fig4` DID 诊断）及北京试点脚本 `did_policy_pilot.py`、`plot_analysis_figures.py`（[DID 试点报告](DID政策有效性检验试点报告-20261215.md)，27/27 单测通过）。
- 试点诊断（探索性留存，待全国政策定稿后升级）：北京 2025-04 单城 0/1 冲击在 `employer_share_pct` 上呈微弱正向但不显著（跨城市 `+0.44 pp, p=0.624`；跨行业 `+0.62 pp, p=0.740`），且 2025-03 春招起峰（18.1%）干扰事前平行趋势（`p=0.0116`）；同时证实不过滤 `low_coverage` 断崖月会制造 `-3.63 pp (p=0.0023)` 的伪显著。

### 2026-12-15 晚 · PR #4 七模型 24 月零泄漏滚动回测底板
- 完成 [七模型对比报告](七模型滚动回测对比报告-20261215.md) 与 `model_benchmark.py`（24/24 单测通过）。在 `national_industry_monthly.csv` 上对 5 行业 × 3 目标 × 2024–2025（24 月，20 正常月）跑完上月值、去年同期、移动平均、SARIMA、岭回归、LightGBM、XGBoost 共 2,520 次外推。
- 5 行业正常月平均 WAPE：活跃雇主占比上月值 **7.42%** / **SARIMA 8.03%**（医药 3.91%、汽车 7.77% 全场第一）/ 岭回归 10.25% / XGBoost 13.00% / LightGBM 13.23%；去重绝对条数由 **SARIMA 40.06%** 排名第一。

### 2026-12-15 · PR #3 全量数据审计与 2016–2026.02 标准清洗面板
- 完成 [招聘数据质量审计报告](招聘数据质量审计报告-20261215.md) 与 `clean_recruitment_panel.py`（[面板说明](outputs/clean-panel-v0.1/README.md)，22 项单测通过）。
- 流式清洗 `8,996,049` 行（剔除 2014/15 空表、8 行无效日期、200 行缺身份、19,064 行 2026-03 截尾、497,326 行月度跨平台重发），保留 `8,479,451` 条唯一岗，全国软件业正常月 CV 从 `1.12` 降至 `industry_share_pct` **0.35**、`employer_share_pct` **0.28**。

### 2026-12-06 · PR #2 滚动回测与雇主集中度诊断（历史存档）
- 完成 [滚动回测与雇主集中度-20261206.md](滚动回测与雇主集中度-20261206.md)：只用目标月前历史拟合，加粗政策条数的 6 组比较全部劣于无政策基线；定位单企刷岗集中度问题（11 月软通动力占 80/274），推动转向「活跃雇主占比」口径。

### 2026-11-30 至 12-02 · PR #1 首轮北京平台 4 基线与市经信局政策复核（历史存档）
- [x] 核完 2024-12 至 2025-11 北京市经信局主目录 108 份文件，纳入 3 条（[逐月复核](policy/2024年12月至2025年11月政策覆盖复核.md) · [覆盖核查表](policy/monthly_coverage_review.csv)）。
- [x] 完成长期规划到北京落实案例核查（国发〔2025〕11 号 → 京发改〔2026〕1185 号，[案例](policy/长期规划到北京落实案例-20261202.md)）。
- [x] 完成首轮平台 4 同窗对比（[政策特征同窗回测比较-20261202.md](政策特征同窗回测比较-20261202.md)），为转向全国全量清洗与专业政策行业匹配提供前置证据。
