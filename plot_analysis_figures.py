r"""Generate 4 publication-ready Chinese analysis figures from clean-panel-v0.1, benchmark-v0.1 & did-pilot-v0.1.

Requires matplotlib (available via PYTHONPATH=..\07-UniSkill复现\environment\plotting) + pandas.
Outputs to outputs/figures-v0.1/:
  1. fig1_cleaning_stability_10yr.png  : 清洗前后 10 年稳定性对比（绝对条数 vs 相对占比）
  2. fig2_policy_alignment_trends.png  : 5 大行业 10 年走势 + 北京 vs 沪深软件业政策时点对齐
  3. fig3_seven_model_benchmark.png    : 7 模型 24 个月滚动回测排行与逐月预测曲线
  4. fig4_did_parallel_trends.png      : 北京 AI 政策（2025-04）双重差分（DID）试点与平行趋势诊断
"""

import argparse
import json
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
CLEAN_DIR = ROOT / "outputs" / "clean-panel-v0.1"
BENCH_DIR = ROOT / "outputs" / "benchmark-v0.1"
DID_DIR = ROOT / "outputs" / "did-pilot-v0.1"
POLICY_CSV = ROOT / "policy" / "pilot_events.csv"
DEFAULT_OUTPUT = ROOT / "outputs" / "figures-v0.1"

# Global clean editorial styling
plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#FAFBFD",
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.9,
    "grid.color": "#E2E8F0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.8,
    "xtick.color": "#334155",
    "ytick.color": "#334155",
    "text.color": "#0F172A",
})


def shade_low_coverage(ax, months, flags, label_once=True):
    labeled = False
    i = 0
    n = len(months)
    while i < n:
        if flags[i] == "low_coverage":
            j = i
            while j + 1 < n and flags[j + 1] == "low_coverage":
                j += 1
            ax.axvspan(
                i - 0.45, j + 0.45,
                color="#E2E8F0", alpha=0.55, zorder=0,
                label="低采集覆盖月 (<1.5万条)" if (label_once and not labeled) else None,
            )
            labeled = True
            i = j + 1
        else:
            i += 1


def make_fig1(nat_m, out_path):
    """Fig 1: 2016-2025 National Software Industry - Raw/Dedup Counts vs Share Stability."""
    sw = nat_m[(nat_m["industry"] == "软件和信息技术服务业") & (nat_m["month"] <= "2025-12")].sort_values("month").reset_index(drop=True)
    x = np.arange(len(sw))
    months = sw["month"].tolist()
    flags = sw["coverage_flag"].tolist()

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13.5, 8.0), sharex=True, gridspec_kw={"height_ratios": [1, 1.05]})
    fig.subplots_adjust(hspace=0.25, top=0.855, bottom=0.09, left=0.075, right=0.97)

    fig.suptitle("图 1：数据清洗与指标重构效果（全国·软件和信息技术服务业，2016–2025）", fontsize=15.5, fontweight="bold", y=0.96)
    fig.text(0.5, 0.912, "绝对发布条数受 2022 平台采集断崖影响剧烈（正常月 CV = 1.12）；改用相对占比后跨 10 年趋于平稳（CV 降至 0.28）",
             ha="center", fontsize=10.5, color="#475569")

    # Top panel: raw & dedup postings
    shade_low_coverage(ax1, months, flags, label_once=True)
    ax1.fill_between(x, sw["dedup_postings"] / 1000.0, color="#93C5FD", alpha=0.35, zorder=2)
    ax1.plot(x, sw["raw_postings"] / 1000.0, color="#94A3B8", lw=1.2, ls=":", label="原始发布条数（千条）", zorder=3)
    ax1.plot(x, sw["dedup_postings"] / 1000.0, color="#1D4ED8", lw=2.0, label="月度去重条数（千条，正常月 CV = 1.13）", zorder=4)

    cliff_idx = months.index("2022-01")
    ax1.axvline(cliff_idx, color="#DC2626", ls="--", lw=1.4, zorder=5)
    ax1.annotate(
        "2022-01 平台采集断崖\n活跃平台 43→3 个，年量骤降 70%",
        xy=(cliff_idx, 40), xytext=(cliff_idx - 29, 48),
        fontsize=9.5, fontweight="bold", color="#B91C1C",
        bbox=dict(boxstyle="round,pad=0.35", fc="#FEF2F2", ec="#FECACA"),
        arrowprops=dict(arrowstyle="->", color="#DC2626", lw=1.2),
    )
    ax1.set_ylabel("月度发布条数（千条）", fontsize=10.5, fontweight="bold")
    ax1.set_title("A. 绝对条数口径：平台数量骤变导致序列断层，无法直接跨 10 年建模", loc="left", fontsize=11.5, fontweight="bold", pad=8)
    ax1.grid(True, axis="y")
    ax1.legend(loc="upper right", frameon=True, facecolor="#FFFFFF", edgecolor="#E2E8F0", fontsize=9.5)
    ax1.set_ylim(0, 74)

    # Bottom panel: share percentages
    shade_low_coverage(ax2, months, flags, label_once=False)
    ax2.plot(x, sw["industry_share_pct"], color="#F59E0B", lw=1.8, alpha=0.88, label="行业发布量占比 %（正常月 CV = 0.35）", zorder=3)
    ax2.plot(x, sw["employer_share_pct"], color="#059669", lw=2.3, label="活跃雇主占比 %（正常月 CV = 0.28，最稳）", zorder=4)
    ax2.axvline(cliff_idx, color="#DC2626", ls="--", lw=1.4, zorder=5)
    ax2.annotate(
        "跨 2022 断崖仍连续\n年度雇主占比 7.02% → 7.54%",
        xy=(cliff_idx, 7.6), xytext=(cliff_idx - 26, 26.5),
        fontsize=9.5, fontweight="bold", color="#065F46",
        bbox=dict(boxstyle="round,pad=0.35", fc="#ECFDF5", ec="#A7F3D0"),
        arrowprops=dict(arrowstyle="->", color="#059669", lw=1.2),
    )
    ax2.set_ylabel("占全市场比重（%）", fontsize=10.5, fontweight="bold")
    ax2.set_title("B. 相对占比口径：用当月全市场总量做分母，对冲爬虫扩缩容与单家刷屏", loc="left", fontsize=11.5, fontweight="bold", pad=8)
    ax2.grid(True, axis="y")
    ax2.legend(loc="upper left", frameon=True, facecolor="#FFFFFF", edgecolor="#E2E8F0", fontsize=9.5)
    ax2.set_ylim(0, 44)

    tick_pos = [i for i, m in enumerate(months) if m.endswith("-01")]
    tick_lbl = [months[i][:4] + "-01" for i in tick_pos]
    ax2.set_xticks(tick_pos)
    ax2.set_xticklabels(tick_lbl, fontsize=9.5)
    ax2.set_xlim(-1, len(months))

    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def make_fig2(nat_y, city_m, policy_df, out_path):
    """Fig 2: Top 5 Industry 10-Yr Yearly Shares + Beijing vs SH/SZ Software Policy Alignment."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13.5, 8.6), gridspec_kw={"height_ratios": [1, 1.15]})
    fig.subplots_adjust(hspace=0.36, top=0.855, bottom=0.14, left=0.075, right=0.97)

    fig.suptitle("图 2：多行业十年结构演变 & 北京市软件业政策时点对齐图", fontsize=15.5, fontweight="bold", y=0.96)
    fig.text(0.5, 0.912, "上：2016–2025 五大重点行业年度活跃雇主占比对比（支持 4 年跨度验证）；下：2024–2026.02 北京 vs 沪深对照与政策时间线（DID 前奏）",
             ha="center", fontsize=10.2, color="#475569")

    # Top panel: 5 industries yearly employer_share_pct
    ind_styles = [
        ("计算机、通信和其他电子设备制造业", "电子设备制造", "#2563EB", "o", 0.0),
        ("电气机械和器材制造业", "电气机械制造", "#7C3AED", "s", 0.0),
        ("软件和信息技术服务业", "软件和信息技术服务业", "#DC2626", "D", 0.34),
        ("医药制造业", "医药制造业", "#059669", "^", -0.28),
        ("汽车制造业", "汽车制造业", "#D97706", "v", -0.18),
    ]
    years = sorted(nat_y["year"].unique())
    for ind, short, col, mk, dy in ind_styles:
        sub = nat_y[nat_y["industry"] == ind].sort_values("year")
        lw = 2.8 if ind == "软件和信息技术服务业" else 1.9
        ax1.plot(sub["year"], sub["employer_share_pct"], color=col, marker=mk, markersize=6, lw=lw, label=short)
        last_v = sub[sub["year"] == 2025]["employer_share_pct"].iloc[0]
        ax1.text(2025.09, last_v + dy, f"{last_v:.2f}%", fontsize=9.0, fontweight="bold" if ind == "软件和信息技术服务业" else "normal", color=col, va="center")

    ax1.set_title("A. 全国五大重点行业年度「活跃雇主占比 %」（2016–2025 共 10 个完整年）", loc="left", fontsize=11.5, fontweight="bold", pad=8)
    ax1.set_ylabel("年度活跃雇主占比（%）", fontsize=10.5, fontweight="bold")
    ax1.set_xticks(years)
    ax1.set_xlim(2015.7, 2025.75)
    ax1.grid(True, axis="y")
    ax1.legend(loc="upper left", ncol=5, frameon=True, facecolor="#FFFFFF", edgecolor="#E2E8F0", fontsize=9.2)
    ax1.set_ylim(2, 16)

    # Bottom panel: Beijing vs SH/SZ average (2024-01 ~ 2026-02) + verified Beijing policy events
    sw_c = city_m[(city_m["industry"] == "软件和信息技术服务业") & (city_m["month"] >= "2024-01")].copy()
    piv = sw_c[sw_c["city"].isin(["北京市", "上海市", "深圳市"])].pivot(index="month", columns="city", values="employer_share_pct")
    cov_map = sw_c.drop_duplicates("month").set_index("month")["coverage_flag"].to_dict()
    months = piv.index.tolist()
    flags = [cov_map.get(m, "normal") for m in months]
    x = np.arange(len(months))
    bj = piv["北京市"].to_numpy(dtype=float)
    ctrl = piv[["上海市", "深圳市"]].mean(axis=1).to_numpy(dtype=float)
    diff = bj - ctrl

    shade_low_coverage(ax2, months, flags, label_once=True)
    ax2.plot(x, bj, color="#DC2626", marker="o", markersize=5, lw=2.4, label="北京市·软件业（实验组，活跃雇主占比 %）", zorder=4)
    ax2.plot(x, ctrl, color="#2563EB", marker="s", markersize=4.5, lw=2.0, ls="--", label="上海+深圳均值·软件业（跨城市对照组 %）", zorder=3)
    ax2.fill_between(x, ctrl, bj, color="#FCA5A5", alpha=0.22, label="组间差值（北京 − 沪深均值）", zorder=2)

    # Annotate verified included Beijing policies from pilot_events.csv
    inc = policy_df[policy_df["decision"] == "include"].copy()
    inc["pm"] = inc["published_date"].str.slice(0, 7)
    policy_notes = {
        "2024-04": ("2024-04\n京经信发20/22号\n(创新高地+绿色)", 25.0),
        "2025-04": ("2025-04\n京经信发19号\n(AI应用行动方案)", 24.5),
        "2025-05": ("2025-05\n京经信发27号\n(AI赋能工业化)", 24.5),
        "2025-08": ("2025-08\n高精尖资金指南\n(第三批申报)", 21.8),
    }
    for pm, (txt, y_txt) in policy_notes.items():
        if pm in months:
            px = months.index(pm)
            ax2.axvline(px, color="#059669", ls="-.", lw=1.4, zorder=5)
            ha = "right" if pm == "2025-04" else ("left" if pm == "2025-05" else "center")
            dx = -0.35 if pm == "2025-04" else (0.35 if pm == "2025-05" else 0.0)
            ax2.text(
                px + dx, y_txt, txt, ha=ha, va="top", fontsize=8.5, fontweight="bold", color="#065F46",
                bbox=dict(boxstyle="round,pad=0.25", fc="#ECFDF5", ec="#6EE7B7", alpha=0.92),
                zorder=6,
            )

    ax2.set_title("B. 北京市软件业 vs 沪深对照组月度走势与已核验北京专项政策时点（2024-01 至 2026-02）", loc="left", fontsize=11.5, fontweight="bold", pad=8)
    ax2.set_ylabel("城市内活跃雇主占比（%）", fontsize=10.5, fontweight="bold")
    ax2.set_xticks(x[::2])
    ax2.set_xticklabels([months[i] for i in range(0, len(months), 2)], fontsize=9.2, rotation=20)
    ax2.set_xlim(-0.6, len(months) - 0.4)
    ax2.set_ylim(2, 28.5)
    ax2.grid(True, axis="y")
    ax2.legend(loc="upper center", bbox_to_anchor=(0.5, -0.19), ncol=4, frameon=True, facecolor="#FFFFFF", edgecolor="#E2E8F0", fontsize=9.0)

    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def make_fig3(metrics_df, preds_df, out_path):
    """Fig 3: 7-Model Benchmark Ranking (5-Industry Mean WAPE) + Software Monthly Forecast Curves."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.2, 6.2), gridspec_kw={"width_ratios": [1.0, 1.25]})
    fig.subplots_adjust(wspace=0.24, top=0.83, bottom=0.14, left=0.11, right=0.97)

    fig.suptitle("图 3：七模型 24 个月滚动回测对比（2024-01 至 2025-12，无政策纯招聘基线）", fontsize=15.5, fontweight="bold", y=0.95)
    fig.text(0.5, 0.89, "左：5 大重点行业正常覆盖月平均 WAPE（活跃雇主占比误差仅为绝对条数的 1/5，SARIMA 综合最强）；右：全国软件业逐月预测拟合对比",
             ha="center", fontsize=10.2, color="#475569")

    # Left panel: grouped horizontal bars for employer_share_pct vs dedup_postings (5-industry mean WAPE)
    sub = metrics_df[metrics_df["subset"] == "normal_coverage_only"]
    emp_avg = sub[sub["target"] == "employer_share_pct"].groupby("model_label")["wape"].mean() * 100.0
    cnt_avg = sub[sub["target"] == "dedup_postings"].groupby("model_label")["wape"].mean() * 100.0
    order = emp_avg.sort_values(ascending=False).index.tolist()  # best at top

    y = np.arange(len(order))
    h = 0.36
    b1 = ax1.barh(y + h / 2, [emp_avg[m] for m in order], height=h, color="#059669", label="活跃雇主占比 WAPE %（新口径）")
    b2 = ax1.barh(y - h / 2, [cnt_avg[m] for m in order], height=h, color="#94A3B8", alpha=0.85, label="去重绝对条数 WAPE %（旧口径）")

    for bar in b1:
        v = bar.get_width()
        ax1.text(v + 1.0, bar.get_y() + bar.get_height() / 2, f"{v:.1f}%", va="center", fontsize=9.2, fontweight="bold", color="#065F46")
    for bar in b2:
        v = bar.get_width()
        ax1.text(v + 1.0, bar.get_y() + bar.get_height() / 2, f"{v:.1f}%", va="center", fontsize=8.8, color="#475569")

    ax1.set_yticks(y)
    ax1.set_yticklabels(order, fontsize=10.2, fontweight="bold")
    ax1.set_xlabel("5 大行业平均 WAPE（%，越低越准）", fontsize=10.2, fontweight="bold")
    ax1.set_title("A. 7 模型 5 行业均值对比（口径 vs 模型）", loc="left", fontsize=11.5, fontweight="bold", pad=10)
    ax1.set_xlim(0, 122)
    ax1.grid(True, axis="x")
    ax1.legend(loc="upper right", frameon=True, facecolor="#FFFFFF", edgecolor="#E2E8F0", fontsize=9.2)

    # Right panel: Software industry employer_share_pct actual vs SARIMA, Ridge, LightGBM
    swp = preds_df[(preds_df["industry"] == "软件和信息技术服务业") & (preds_df["target"] == "employer_share_pct")].copy()
    actual_df = swp[swp["model"] == "sarima"].sort_values("target_month").reset_index(drop=True)
    months = actual_df["target_month"].tolist()
    flags = actual_df["coverage_flag"].tolist()
    x = np.arange(len(months))

    shade_low_coverage(ax2, months, flags, label_once=True)
    ax2.plot(x, actual_df["actual"], color="#0F172A", marker="o", markersize=5, lw=2.5, label="真实值（活跃雇主占比 %）", zorder=5)

    curves = [
        ("sarima", "SARIMA (正常月 WAPE 14.6%)", "#DC2626", "-", 2.1),
        ("ridge", "岭回归 (21.3%)", "#2563EB", "--", 1.8),
        ("lightgbm", "LightGBM (32.6%，小样本偏高回拉)", "#D97706", "-.", 1.7),
    ]
    for m_key, lbl, col, ls, lw in curves:
        m_df = swp[swp["model"] == m_key].sort_values("target_month")
        ax2.plot(x, m_df["prediction"], color=col, ls=ls, lw=lw, label=lbl, zorder=4)

    ax2.set_title("B. 全国软件业逐月滚动预测曲线（2024-01 至 2025-12）", loc="left", fontsize=11.5, fontweight="bold", pad=10)
    ax2.set_ylabel("活跃雇主占比（%）", fontsize=10.2, fontweight="bold")
    ax2.set_xticks(x[::3])
    ax2.set_xticklabels([months[i] for i in range(0, len(months), 3)], fontsize=9.2, rotation=20)
    ax2.set_xlim(-0.5, len(months) - 0.5)
    ax2.set_ylim(2.8, 10.8)
    ax2.grid(True, axis="y")
    ax2.legend(loc="upper right", frameon=True, facecolor="#FFFFFF", edgecolor="#E2E8F0", fontsize=8.8)

    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def make_fig4(city_m, did_summary, out_path):
    """Fig 4: Beijing 2025-04 AI policy DID event-study & treated-vs-control trends."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.2, 6.2))
    fig.subplots_adjust(left=0.06, right=0.97, top=0.81, bottom=0.15, wspace=0.20)

    fig.suptitle(
        "图 4｜北京市 AI 行动方案（2025-04）双重差分（DID）试点与平行趋势诊断",
        fontsize=15, fontweight="bold", y=0.955,
    )
    fig.text(
        0.5, 0.895,
        "正常覆盖窗口（2024-07 至 2026-02）· 活跃雇主占比口径：如实呈现动态系数、95% 置信区间与春招季节性干扰",
        ha="center", fontsize=10.2, color="#475569",
    )

    # Panel A: Cross-City Event Study (k=-6..+6, ref k=-1)
    es = pd.DataFrame(did_summary["event_study"]["cross_city"]).sort_values("rel_k")
    pre_p = did_summary["event_study"]["cross_city_pretrend_wald_p"]
    did_row = next(
        r for r in did_summary["results"]
        if r["spec_id"] == "cross_city_2025_04_ai"
        and r["outcome"] == "employer_share_pct"
        and r["coverage"] == "normal_only"
    )

    ax1.axvspan(-0.5, 6.5, color="#FEE2E2", alpha=0.35, zorder=0)
    ax1.axhline(0.0, color="#64748B", lw=1.2, ls="-", zorder=1)
    ax1.axvline(-0.5, color="#DC2626", lw=1.6, ls="--", zorder=2)

    pre_mask = es["rel_k"] < -1
    ref_mask = es["rel_k"] == -1
    post_mask = es["rel_k"] >= 0

    for mask, col, lbl in (
        (pre_mask, "#475569", "政策前动态系数（95% CI）"),
        (post_mask, "#DC2626", "政策后动态系数（95% CI）"),
    ):
        sub = es[mask]
        yerr = np.vstack([sub["coef"] - sub["ci95_low"], sub["ci95_high"] - sub["coef"]])
        ax1.errorbar(
            sub["rel_k"], sub["coef"], yerr=yerr, fmt="o", color=col,
            ecolor=col, elinewidth=1.6, capsize=3.5, markersize=6, label=lbl, zorder=4,
        )
    ref_row = es[ref_mask]
    ax1.scatter(ref_row["rel_k"], ref_row["coef"], color="#0F172A", marker="D", s=55, zorder=5, label="基准月 k=-1（2025-03）")

    ax1.text(-0.35, 5.2, "2025-04 政策落地 →", fontsize=9.2, fontweight="bold", color="#B91C1C", ha="left")
    ax1.text(
        -5.8, -10.5,
        f"TWFE DID = {did_row['did_coef']:+.2f} pp (HC3 SE={did_row['se_hc3']:.2f}, p={did_row['p_value']:.3f}，不显著)\n"
        f"事前联合平行趋势 F 检验: p = {pre_p:.4f}（未通过，春招 k=-1 已先冲高）",
        fontsize=8.8, color="#1E293B",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#FFFBEB", edgecolor="#F59E0B", lw=1.0),
    )

    tick_ks = list(range(-6, 7))
    month_map = {
        -6: "24-10", -5: "24-11", -4: "24-12", -3: "25-01", -2: "25-02", -1: "25-03",
        0: "25-04", 1: "25-05", 2: "25-06", 3: "25-07", 4: "25-08", 5: "25-09", 6: "25-10",
    }
    ax1.set_xticks(tick_ks)
    ax1.set_xticklabels([f"{k:+d}\n{month_map[k]}" if k != 0 else "0\n25-04" for k in tick_ks], fontsize=8.3)
    ax1.set_xlim(-6.6, 6.6)
    ax1.set_ylim(-11.5, 6.4)
    ax1.set_ylabel("相对基准月差异系数（百分点 pp）", fontsize=10.2, fontweight="bold")
    ax1.set_xlabel("相对政策发布月（k = 0 为 2025-04）", fontsize=10.0, fontweight="bold")
    ax1.set_title("A. 跨城市事件研究动态系数（北京 vs 9 个对照城市）", loc="left", fontsize=11.3, fontweight="bold", pad=10)
    ax1.grid(True, axis="y")
    ax1.legend(loc="upper left", frameon=True, facecolor="#FFFFFF", edgecolor="#E2E8F0", fontsize=8.5)

    # Panel B: Raw 20-month group trends (2024-07 .. 2026-02)
    ctrl_cities = [
        "上海市", "深圳市", "杭州市", "广州市",
        "成都市", "武汉市", "南京市", "苏州市", "重庆市",
    ]
    sub_c = city_m[
        (city_m["industry"] == "软件和信息技术服务业")
        & (city_m["month"] >= "2024-07")
        & (city_m["month"] <= "2026-02")
    ].copy()
    bj = sub_c[sub_c["city"] == "北京市"].sort_values("month")
    ctrl = sub_c[sub_c["city"].isin(ctrl_cities)].groupby("month")["employer_share_pct"].agg(
        mean="mean",
        q25=lambda s: s.quantile(0.25),
        q75=lambda s: s.quantile(0.75),
    ).reset_index().sort_values("month")

    months = bj["month"].tolist()
    x = np.arange(len(months))
    ev_idx = months.index("2025-04")

    ax2.axvspan(ev_idx - 0.5, len(months) - 0.5, color="#FEE2E2", alpha=0.28, zorder=0)
    ax2.axvline(ev_idx - 0.5, color="#DC2626", lw=1.6, ls="--", zorder=2)

    ax2.fill_between(x, ctrl["q25"], ctrl["q75"], color="#93C5FD", alpha=0.35, label="9 城对照四分位区间 (IQR)")
    ax2.plot(x, ctrl["mean"], color="#2563EB", marker="s", markersize=4.5, lw=2.2, label="9 个对照城市均值（软件业）", zorder=4)
    ax2.plot(x, bj["employer_share_pct"].values, color="#DC2626", marker="o", markersize=5.2, lw=2.4, label="北京市（处理组，软件业）", zorder=5)

    # Pre/Post mean horizontal guides
    ax2.hlines(did_row["treated_pre_mean"], 0, ev_idx - 0.6, colors="#B91C1C", linestyles=":", lw=1.6)
    ax2.hlines(did_row["treated_post_mean"], ev_idx - 0.4, len(months) - 1, colors="#B91C1C", linestyles=":", lw=1.6)
    ax2.hlines(did_row["control_pre_mean"], 0, ev_idx - 0.6, colors="#1D4ED8", linestyles=":", lw=1.6)
    ax2.hlines(did_row["control_post_mean"], ev_idx - 0.4, len(months) - 1, colors="#1D4ED8", linestyles=":", lw=1.6)

    ax2.text(
        3.2, did_row["treated_pre_mean"] + 0.65,
        f"政前均值 {did_row['treated_pre_mean']:.2f}%",
        fontsize=8.6, color="#991B1B", fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.18", facecolor="#FFFFFF", edgecolor="none", alpha=0.85),
    )
    ax2.text(
        len(months) - 0.6, did_row["treated_post_mean"] + 0.65,
        f"政后均值 {did_row['treated_post_mean']:.2f}%",
        fontsize=8.6, color="#991B1B", fontweight="bold", ha="right",
        bbox=dict(boxstyle="round,pad=0.18", facecolor="#FFFFFF", edgecolor="none", alpha=0.85),
    )
    ax2.text(
        0.2, 4.1,
        f"9 城对照政前均值 {did_row['control_pre_mean']:.2f}%",
        fontsize=8.4, color="#1D4ED8", fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.18", facecolor="#FFFFFF", edgecolor="none", alpha=0.85),
    )
    ax2.text(
        len(months) - 0.6, 4.1,
        f"9 城对照政后均值 {did_row['control_post_mean']:.2f}%",
        fontsize=8.4, color="#1D4ED8", fontweight="bold", ha="right",
        bbox=dict(boxstyle="round,pad=0.18", facecolor="#FFFFFF", edgecolor="none", alpha=0.85),
    )

    mar_idx = months.index("2025-03")
    mar_val = float(bj.loc[bj["month"] == "2025-03", "employer_share_pct"].iloc[0])
    ax2.annotate(
        f"2025-03 春招起峰 ({mar_val:.1f}%)\n先于 04 月政策，触发事前差异",
        xy=(mar_idx - 0.15, mar_val),
        xytext=(0.4, 18.0),
        fontsize=8.6, color="#7C2D12", fontweight="bold",
        arrowprops=dict(arrowstyle="->", color="#B45309", lw=1.3),
        bbox=dict(boxstyle="round,pad=0.32", facecolor="#FFF7ED", edgecolor="#FDBA74", lw=0.9),
    )

    ax2.set_xticks(x[::3])
    ax2.set_xticklabels([months[i] for i in range(0, len(months), 3)], fontsize=8.8, rotation=20)
    ax2.set_xlim(-0.5, len(months) - 0.5)
    ax2.set_ylim(3.0, 21.0)
    ax2.set_ylabel("软件业活跃雇主占比（%）", fontsize=10.2, fontweight="bold")
    ax2.set_xlabel("月份（全部为正常覆盖月，n = 200）", fontsize=10.0, fontweight="bold")
    ax2.set_title("B. 处理组 vs 对照组政策前后走势（2024-07 至 2026-02）", loc="left", fontsize=11.3, fontweight="bold", pad=10)
    ax2.grid(True, axis="y")
    ax2.legend(loc="upper right", frameon=True, facecolor="#FFFFFF", edgecolor="#E2E8F0", fontsize=8.4)

    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--copy-to", type=Path, default=None)
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    nat_m = pd.read_csv(CLEAN_DIR / "national_industry_monthly.csv", encoding="utf-8-sig")
    nat_y = pd.read_csv(CLEAN_DIR / "national_industry_yearly.csv", encoding="utf-8-sig")
    city_m = pd.read_csv(CLEAN_DIR / "city_industry_monthly.csv", encoding="utf-8-sig")
    policy_df = pd.read_csv(POLICY_CSV, encoding="utf-8-sig")
    metrics_df = pd.read_csv(BENCH_DIR / "benchmark_metrics.csv", encoding="utf-8-sig")
    preds_df = pd.read_csv(BENCH_DIR / "benchmark_predictions.csv", encoding="utf-8-sig")

    f1 = args.output / "fig1_cleaning_stability_10yr.png"
    f2 = args.output / "fig2_policy_alignment_trends.png"
    f3 = args.output / "fig3_seven_model_benchmark.png"
    generated = [f1, f2, f3]

    make_fig1(nat_m, f1)
    make_fig2(nat_y, city_m, policy_df, f2)
    make_fig3(metrics_df, preds_df, f3)

    did_json = DID_DIR / "summary.json"
    if did_json.exists():
        did_summary = json.loads(did_json.read_text(encoding="utf-8"))
        f4 = args.output / "fig4_did_parallel_trends.png"
        make_fig4(city_m, did_summary, f4)
        generated.append(f4)

    if args.copy_to:
        args.copy_to.mkdir(parents=True, exist_ok=True)
        for p in generated:
            shutil.copy2(p, args.copy_to / p.name)

    for p in generated:
        print(f"Generated: {p} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
