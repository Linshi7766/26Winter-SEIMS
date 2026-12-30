r"""Integrate PR #13 Java JD 18-month panel with PR #14 software policy 54-month timeline.

Implements the bilateral collaboration agreement v0.2 (software-policy-job-integration):
  - 1 row per (month, industry, region, job_group) over 2024-07..2025-12 (no job double-counting)
  - Alignment granularity explicitly labeled as '行业'
  - Preserves exact PR #13 denominators, watermark-dedup audit, and 2024-H2 review status
  - Preserves exact PR #14 policy IDs, active intervals, lag-1m features (leak-free), and caveats
  - Exports traceable 82-policy event table, 27-policy active-interval table, summary JSON,
    2 high-resolution PNG figures (matplotlib), offline HTML report, and README.md.

Standard-library core runs cleanly with no extra dependencies.
For figures: auto-uses local matplotlib (or ..\07-UniSkill复现\environment\plotting if present).
"""

from __future__ import annotations

import argparse
import base64
import csv
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT / "outputs" / "software-policy-job-integration-v0.1"
LOCAL_PLOT_PATH = ROOT.parent / "07-UniSkill复现" / "environment" / "plotting"

DEFAULT_JAVA_CSV = ROOT / "outputs" / "java-jd-202407-202512" / "java_jd_monthly.csv"
DEFAULT_INDUSTRY_CSV = ROOT / "outputs" / "clean-panel-v0.1" / "national_industry_monthly.csv"
DEFAULT_POLICY_MONTHLY_CSV = ROOT / "policy" / "policy_industry_monthly.csv"
DEFAULT_POLICY_MASTER_CSV = ROOT / "policy" / "software_timeline" / "06_时间主表_v2.csv"
DEFAULT_POLICY_LAG_CSV = ROOT / "policy" / "software_timeline" / "08b_上月特征18_v2.csv"
DEFAULT_POLICY_SENS_CSV = ROOT / "policy" / "software_timeline" / "09l_窗口敏感性54.csv"

INDUSTRY_NAME = "软件和信息技术服务业"
REGION_NAME = "全国"
JOB_GROUP = "java_dev_wide"
WINDOW_START = "2024-07"
WINDOW_END = "2025-12"

# Transparent heuristic hint ONLY — NOT a formal A/B classification!
CROSS_INDUSTRY_RE = re.compile(
    r"纺织|养殖|铁路|农业|建筑|炼油|建材|医药|食品|语言文字|信用保险|节粮|节水|航空|电力|医疗|公证|民航|港口|健康保险|安全生产|融资担保|绿色化|会计|财会"
)
# Tighter subset matching our PR #14 review note (12 keywords, 29/240 across 54 months)
STRICT_CROSS_RE = re.compile(
    r"纺织|养殖|铁路|农业|建筑|炼油|建材|医药|食品|语言文字|信用保险|节粮"
)


def read_csv_utf8(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv_utf8(path: Path, fieldnames: List[str], rows: List[Dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def prev_month(ym: str) -> str:
    y, m = map(int, ym.split("-"))
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def build_integration(
    java_csv: Path = DEFAULT_JAVA_CSV,
    industry_csv: Path = DEFAULT_INDUSTRY_CSV,
    policy_monthly_csv: Path = DEFAULT_POLICY_MONTHLY_CSV,
    policy_master_csv: Path = DEFAULT_POLICY_MASTER_CSV,
    policy_lag_csv: Path = DEFAULT_POLICY_LAG_CSV,
    policy_sens_csv: Path = DEFAULT_POLICY_SENS_CSV,
    start: str = WINDOW_START,
    end: str = WINDOW_END,
) -> Tuple[List[Dict[str, object]], List[Dict[str, object]], List[Dict[str, object]], Dict[str, object]]:
    java_rows = [r for r in read_csv_utf8(java_csv) if start <= r["month"] <= end]
    java_by_m = {r["month"]: r for r in java_rows}

    ind_rows = [
        r for r in read_csv_utf8(industry_csv)
        if r["industry"] == INDUSTRY_NAME and start <= r["month"] <= end
    ]
    ind_by_m = {r["month"]: r for r in ind_rows}

    pm_rows = read_csv_utf8(policy_monthly_csv)
    pm_by_m = {r["month"]: r for r in pm_rows}

    master_rows = read_csv_utf8(policy_master_csv)
    master_by_id = {r["ID"]: r for r in master_rows}

    lag_rows = {r["month"]: r for r in read_csv_utf8(policy_lag_csv)}

    sens_all = {
        r["月末"]: r for r in read_csv_utf8(policy_sens_csv) if r["分类"] == "全部"
    }

    months = sorted(java_by_m.keys())
    if not months:
        raise ValueError(f"No Java JD rows found in {start}..{end}")

    integrated: List[Dict[str, object]] = []
    events_in_window: List[Dict[str, object]] = []

    for m in months:
        jr = java_by_m[m]
        ir = ind_by_m[m]
        pr = pm_by_m[m]
        lr = lag_rows[m]
        sr = sens_all[m]

        lm = prev_month(m)
        if lr["上月_month"] != lm:
            raise ValueError(f"Lag month mismatch for {m}: expected {lm}, got {lr['上月_month']}")
        lsr = sens_all[lm]

        # Validate policy_count vs policy_ids
        pids = [x for x in pr["policy_ids"].split("|") if x]
        pcount = int(pr["policy_count"])
        if len(pids) != pcount:
            raise ValueError(f"policy_count mismatch in {m}: {pcount} vs {len(pids)} IDs")

        # Validate non-duplicated job metrics against lag file
        if jr["java_title_valid_jd"] != lr["java_title_valid_jd"]:
            raise ValueError(f"Java count mismatch vs 08b in {m}")

        valid_jd = int(jr["java_title_valid_jd"])
        ind_dedup = int(ir["dedup_postings"])
        wm_dedup = int(jr["verified_watermark_dedup"])
        java_share = round(valid_jd / ind_dedup * 100, 4) if ind_dedup else 0.0
        wm_pct = round(wm_dedup / valid_jd * 100, 4) if valid_jd else 0.0

        unknown_start = int(pr["全部_起点不明"])
        term_unknown = int(pr["全部_期限不明"])

        integrated.append({
            "month": m,
            "industry": INDUSTRY_NAME,
            "region": REGION_NAME,
            "job_group": JOB_GROUP,
            "alignment_granularity": "行业",
            "coverage_flag": jr["coverage_flag"],
            "policy_month_status": "有公开政策（待补A/B原标签）" if pcount > 0 else "已核查且未发现",
            # Industry context (separate denominator!)
            "industry_dedup_postings": ind_dedup,
            "industry_distinct_employers": int(ir["distinct_employers"]),
            "industry_share_pct": float(ir["industry_share_pct"]),
            "employer_share_pct": float(ir["employer_share_pct"]),
            # Java JD metrics (PR #13 exact)
            "java_title_valid_jd": valid_jd,
            "narrow_backend_jd": int(jr["narrow_backend_jd"]),
            "java_share_of_industry_pct": java_share,
            "explicit_verified": int(jr["explicit_verified"]),
            "preferred_verified": int(jr["preferred_verified"]),
            "verified_total": int(jr["verified_total"]),
            "verified_pct": float(jr["verified_pct"]),
            "explicit_pct": float(jr["explicit_pct"]),
            "verified_watermark_dedup": wm_dedup,
            "verified_watermark_dedup_pct": wm_pct,
            "agent_verified": int(jr["agent_verified"]),
            "rag_verified": int(jr["rag_verified"]),
            "llm_verified": int(jr["llm_verified"]),
            "alias_verified": int(jr["alias_verified"]),
            "java_review_status": "ai_assisted_2024h2_pending_human_check" if m <= "2024-12" else "pr11_first_pass",
            # Policy contemporaneous month-end (PR #14 exact)
            "policy_new_count": pcount,
            "policy_ids": pr["policy_ids"],
            "policy_new_supply": int(pr["供给_新增公开"]),
            "policy_new_demand": int(pr["需求_新增公开"]),
            "policy_new_constraint": int(pr["约束_新增公开"]),
            "policy_cum_published": int(pr["全部_累计公开"]),
            "policy_explicit_active": int(pr["全部_明确在期"]),
            "policy_open_active": int(pr["全部_开放期限情景"]),
            "policy_unknown_start": unknown_start,
            "policy_term_unknown": term_unknown,
            "policy_terminated": int(pr["全部_已终止"]),
            "policy_roll_3m": sr["近3个月公开未确认终止"],
            "policy_roll_6m": sr["近6个月公开未确认终止"],
            "policy_roll_12m": sr["近12个月公开未确认终止"],
            "policy_roll_36m": sr["近36个月公开未确认终止"],
            # Policy lagged prev month-end (strictly leak-free from 08b)
            "lag1m_month": lm,
            "lag1m_policy_new_count": int(lr["上月_全部_新增公开"]),
            "lag1m_explicit_active": int(lr["上月_全部_明确在期"]),
            "lag1m_open_active": int(lr["上月_全部_开放期限情景"]),
            "lag1m_unknown_start": int(lr["上月_全部_起点不明"]),
            "lag1m_roll_3m": lsr["近3个月公开未确认终止"],
            "lag1m_roll_6m": lsr["近6个月公开未确认终止"],
            "lag1m_roll_12m": lsr["近12个月公开未确认终止"],
            # Traceability & caveats
            "unknown_end_note": f"截至月末起点不明{unknown_start}份；期限不明{term_unknown}份",
            "ab_label_status": "未逐份补齐（供给/需求/约束不可反推A/B）",
            "four_topic_status": "待逐份补齐",
        })

        for pid in pids:
            rec = master_by_id[pid]
            end_raw = rec["停止适用日"].strip() or rec["明示期限"].strip()
            end_status = "明确" if end_raw else "未知"
            title = rec["标题"]
            events_in_window.append({
                "month": m,
                "policy_id": pid,
                "seq": rec["序号"],
                "category_sdc": rec["分类"],
                "doc_no": rec["文号"],
                "title": title,
                "pub_date": rec["采集公开日"],
                "adopted_start": rec["采用起点"],
                "start_status": rec["起点状态"],
                "explicit_term": rec["明示期限"],
                "stop_date": rec["停止适用日"],
                "end_date_status": end_status,
                "est_5y_boundary_non_orig": rec["推算五周年边界非原文"],
                "cross_industry_title_hint": "是（粗筛提示）" if CROSS_INDUSTRY_RE.search(title) else "否",
                "source_url": rec["链接"],
                "supplement_note": rec["补证说明"],
            })

    # Active-interval table: all policies with non-empty adopted_start that begin on/before window end
    # and did not terminate before window start
    active_intervals: List[Dict[str, object]] = []
    for rec in sorted(master_rows, key=lambda r: (r["采用起点"] or "9999", r["采集公开日"])):
        st = rec["采用起点"].strip()
        if not st or st > f"{end}-31":
            continue
        stop = rec["停止适用日"].strip()
        if stop and stop < f"{start}-01":
            continue
        est5 = rec["推算五周年边界非原文"].strip()
        if stop:
            interval_end = stop
            end_kind = "已明确停止" if stop <= f"{end}-31" else "窗后停止（窗内仍在期）"
        elif est5:
            interval_end = f"{end}-31"
            end_kind = f"明示{rec['明示期限']}（非原文边界{est5}）"
        else:
            interval_end = f"{end}-31"
            end_kind = "终点开放/未知"

        active_intervals.append({
            "policy_id": rec["ID"],
            "seq": rec["序号"],
            "category_sdc": rec["分类"],
            "doc_no": rec["文号"],
            "title": rec["标题"],
            "pub_date": rec["采集公开日"],
            "earliest_avail": rec["补证最早可用"] or rec["采集公开日"],
            "adopted_start": st,
            "start_status": rec["起点状态"],
            "stop_date": stop,
            "explicit_term": rec["明示期限"],
            "est_5y_boundary_non_orig": est5,
            "window_plot_start": max(st, f"{start}-01"),
            "window_plot_end": min(interval_end, f"{end}-31"),
            "end_kind": end_kind,
            "cross_industry_title_hint": "是（粗筛提示）" if CROSS_INDUSTRY_RE.search(rec["标题"]) else "否",
            "source_url": rec["链接"],
        })

    # Compute half-year summary
    def agg(rows: List[Dict[str, object]]) -> Dict[str, object]:
        wide = sum(int(r["java_title_valid_jd"]) for r in rows)
        narrow = sum(int(r["narrow_backend_jd"]) for r in rows)
        ver = sum(int(r["verified_total"]) for r in rows)
        exp = sum(int(r["explicit_verified"]) for r in rows)
        wm = sum(int(r["verified_watermark_dedup"]) for r in rows)
        ag = sum(int(r["agent_verified"]) for r in rows)
        rg = sum(int(r["rag_verified"]) for r in rows)
        lm_c = sum(int(r["llm_verified"]) for r in rows)
        pnew = sum(int(r["policy_new_count"]) for r in rows)
        ps = sum(int(r["policy_new_supply"]) for r in rows)
        pd_ = sum(int(r["policy_new_demand"]) for r in rows)
        pc = sum(int(r["policy_new_constraint"]) for r in rows)
        return {
            "months": len(rows),
            "policy_new": pnew,
            "policy_supply": ps,
            "policy_demand": pd_,
            "policy_constraint": pc,
            "java_wide": wide,
            "java_narrow": narrow,
            "explicit_verified": exp,
            "verified_total": ver,
            "verified_pct": round(ver / wide * 100, 2) if wide else 0.0,
            "wm_dedup": wm,
            "wm_dedup_pct": round(wm / wide * 100, 2) if wide else 0.0,
            "agent": ag,
            "rag": rg,
            "llm": lm_c,
        }

    strict_cross_240 = sum(1 for r in master_rows if STRICT_CROSS_RE.search(r["标题"]))
    broad_cross_82 = sum(1 for r in events_in_window if r["cross_industry_title_hint"].startswith("是"))

    summary = {
        "window": f"{start}..{end}",
        "industry": INDUSTRY_NAME,
        "region": REGION_NAME,
        "job_group": JOB_GROUP,
        "alignment_granularity": "行业",
        "total_policies_54m": len(master_rows),
        "new_policies_window_18m": len(events_in_window),
        "active_intervals_count": len(active_intervals),
        "adopted_start_nonempty_total": sum(1 for r in master_rows if r["采用起点"].strip()),
        "unknown_start_at_2025_12": integrated[-1]["policy_unknown_start"],
        "explicit_active_at_2025_12": integrated[-1]["policy_explicit_active"],
        "open_active_at_2025_12": integrated[-1]["policy_open_active"],
        "terminated_at_2025_12": integrated[-1]["policy_terminated"],
        "strict_cross_industry_hint_240": strict_cross_240,
        "broad_cross_industry_hint_82": broad_cross_82,
        "periods": {
            "2024-H2": agg([r for r in integrated if "2024-07" <= str(r["month"]) <= "2024-12"]),
            "2025-H1": agg([r for r in integrated if "2025-01" <= str(r["month"]) <= "2025-06"]),
            "2025-H2": agg([r for r in integrated if "2025-07" <= str(r["month"]) <= "2025-12"]),
            "18m_total": agg(integrated),
        },
        "caveats": [
            "描述性对齐产物，不包含因果效应估计与政策预测增益检验。",
            "关联粒度为「行业」（软件和信息技术服务业），不代表政策直接定向Java岗位。",
            "当前政策分类为供给/需求/约束，不可反推A/B原标签；四主题（AI/大模型/数字化转型/软件产业扶持）尚未逐份补齐。",
            "观察窗政策主表包含跨行业数字化转型/监管文件（54个月240份中按12个狭义跨行业词粗筛命中29份），不能等价为软件业纯直接扶持政策数。",
            "240份中212份截至2025-12仍起点不明，故基准指标采用采集公开月新增数，开放期限情景（26份）非有效政策总数或置信区间。",
            "Java AI技能命中率1.31%（45/3,439）基于69条关键词命中复核池，未对3,388条未命中JD做全量漏匹配率评估；2024-H2含21条AI辅助初审待人工互核。",
        ],
    }
    return integrated, events_in_window, active_intervals, summary


def ensure_matplotlib():
    try:
        import matplotlib  # noqa: F401
        return
    except ImportError:
        if LOCAL_PLOT_PATH.exists():
            sys.path.insert(0, str(LOCAL_PLOT_PATH))
            import matplotlib  # noqa: F401
            return
        raise


def generate_figures(
    integrated: List[Dict[str, object]],
    active_intervals: List[Dict[str, object]],
    out_dir: Path,
) -> List[Path]:
    ensure_matplotlib()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    import numpy as np
    from matplotlib.patches import Patch

    plt.rcParams.update({
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "figure.facecolor": "#FFFFFF",
        "axes.facecolor": "#FAFBFD",
        "axes.edgecolor": "#CBD5E1",
        "grid.color": "#E2E8F0",
        "grid.linewidth": 0.7,
        "font.size": 10,
    })

    months = [str(r["month"]) for r in integrated]
    short_m = [m[2:] for m in months]  # e.g., 24-07
    x = np.arange(len(months))

    # --- Figure 1: 3-panel aligned timeline ---
    fig, axes = plt.subplots(3, 1, figsize=(13.8, 11.4), sharex=True, gridspec_kw={"height_ratios": [1.08, 1.04, 1.18]})
    fig.subplots_adjust(hspace=0.36, left=0.07, right=0.92, top=0.87, bottom=0.085)

    fig.suptitle(
        "软件行业政策时间轴 × 全国 Java 岗位量与 AI 技能提及率（2024-07 至 2025-12）",
        fontsize=15.5, fontweight="bold", color="#0F172A", y=0.968,
    )
    fig.text(
        0.5, 0.935,
        "描述性对齐（关联粒度：行业，非因果/未验预测增益）｜ 政策：PR #14（18月新增82份，含跨行业文件；无A/B与四主题）｜ 岗位：PR #13（3,439条宽口径JD）",
        ha="center", fontsize=9.8, color="#475569",
    )

    # Shaded period background: 2024-H2 AI pre-review vs 2025 PR #11
    for ax in axes:
        ax.axvspan(-0.5, 5.5, color="#FEF3C7", alpha=0.35, zorder=0)
        ax.grid(axis="y", linestyle="--", zorder=0)
        ax.spines["top"].set_visible(False)

    # Panel A: Policy newly published (stacked S/D/C) + open active情景 line
    ax = axes[0]
    sup = np.array([int(r["policy_new_supply"]) for r in integrated])
    dem = np.array([int(r["policy_new_demand"]) for r in integrated])
    con = np.array([int(r["policy_new_constraint"]) for r in integrated])
    ax.bar(x, sup, width=0.62, color="#2563EB", label="供给类新增", zorder=3)
    ax.bar(x, dem, bottom=sup, width=0.62, color="#0D9488", label="需求类新增", zorder=3)
    ax.bar(x, con, bottom=sup + dem, width=0.62, color="#D97706", label="约束类新增", zorder=3)
    for i, tot in enumerate(sup + dem + con):
        ax.text(i, tot + 0.25, str(tot), ha="center", va="bottom", fontsize=8.4, color="#1E293B", fontweight="bold")
    ax.set_ylabel("当月新增公开\n（篇）", fontsize=10, color="#0F172A")
    ax.set_ylim(0, 16.5)
    ax.set_title("A. 政策端：公开月新增篇数（供给 / 需求 / 约束）与已知在期状态", loc="left", fontsize=11.5, fontweight="bold", color="#0F172A", pad=24)

    ax_r = ax.twinx()
    open_a = [int(r["policy_open_active"]) for r in integrated]
    exp_a = [int(r["policy_explicit_active"]) for r in integrated]
    ax_r.plot(x, open_a, color="#7C3AED", linewidth=2.0, linestyle="--", marker="o", markersize=4.5, label="开放期限情景（25-12共26份）", zorder=4)
    ax_r.plot(x, exp_a, color="#1E293B", linewidth=1.8, marker="s", markersize=4, label="明确在期（有起止）", zorder=4)
    ax_r.set_ylabel("累计在期状态\n（份，右轴）", fontsize=9.5, color="#5B21B6")
    ax_r.set_ylim(0, 34)
    ax_r.spines["top"].set_visible(False)

    # Milestone vertical lines
    for xi, col in [(5, "#475569"), (6, "#B45309"), (9, "#64748B"), (14, "#2563EB"), (15, "#7C3AED")]:
        ax.axvline(xi, color=col, linestyle=":", linewidth=1.1, alpha=0.65, zorder=2)
    ax.annotate("24-12 公开高峰 (12份)", xy=(5, 12.6), xytext=(2.8, 14.3),
                fontsize=8.2, color="#334155", ha="center",
                bbox=dict(boxstyle="round,pad=0.2", fc="#F1F5F9", ec="#CBD5E1", lw=0.6),
                arrowprops=dict(arrowstyle="->", color="#64748B", lw=0.9))
    ax.annotate("25-01 国令790号等\n3份同步施行", xy=(6, 4.3), xytext=(8.2, 13.6),
                fontsize=8.0, color="#92400E", ha="center",
                bbox=dict(boxstyle="round,pad=0.2", fc="#FEF3C7", ec="#F59E0B", lw=0.6),
                arrowprops=dict(arrowstyle="->", color="#B45309", lw=0.9))
    ax.annotate("25-09/10 多份\n施行状态变动", xy=(15, 6.2), xytext=(15.0, 14.0),
                fontsize=8.0, color="#5B21B6", ha="center",
                bbox=dict(boxstyle="round,pad=0.2", fc="#F3E8FF", ec="#C4B5FD", lw=0.6),
                arrowprops=dict(arrowstyle="->", color="#7C3AED", lw=0.9))

    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax_r.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=5, fontsize=8.4, frameon=False)

    # Panel B: Java JD counts + industry active employer share (separate y-axis & denominator)
    ax = axes[1]
    wide = np.array([int(r["java_title_valid_jd"]) for r in integrated])
    narrow = np.array([int(r["narrow_backend_jd"]) for r in integrated])
    ax.bar(x, wide, width=0.62, color="#3B82F6", alpha=0.85, label="Java 开发宽口径有效 JD（合计 3,439）", zorder=3)
    ax.bar(x, narrow, width=0.62, color="#1D4ED8", label="其中窄口径含后端/服务端（合计 137）", zorder=4)
    for i, wv in enumerate(wide):
        ax.text(i, wv + 14, str(wv), ha="center", va="bottom", fontsize=8.2, color="#1E3A8A", fontweight="bold" if wv >= 400 else "normal")
    ax.set_ylabel("Java 有效 JD\n（条）", fontsize=10, color="#0F172A")
    ax.set_ylim(0, 830)
    ax.set_title("B. 招聘端（量）：全国 Java 开发有效 JD 发布量 vs 行业活跃雇主占比（不同分母）", loc="left", fontsize=11.5, fontweight="bold", color="#0F172A", pad=24)
    ax.text(2.5, 745, "2024-H2：AI 辅助初审待互核", ha="center", fontsize=8.6, color="#92400E",
            bbox=dict(boxstyle="round,pad=0.25", fc="#FEF3C7", ec="#F59E0B", lw=0.7))
    ax.text(11.5, 745, "2025：PR #11 首轮人工复核", ha="center", fontsize=8.6, color="#1E3A8A",
            bbox=dict(boxstyle="round,pad=0.25", fc="#EFF6FF", ec="#93C5FD", lw=0.7))

    ax_b = ax.twinx()
    emp_pct = [float(r["employer_share_pct"]) for r in integrated]
    ax_b.plot(x, emp_pct, color="#E11D48", linewidth=2.2, marker="D", markersize=4.5, label="软件业活跃雇主占比 %（右轴，行业分母）", zorder=5)
    ax_b.set_ylabel("行业活跃雇主占比\n（%，右轴）", fontsize=9.5, color="#BE123C")
    ax_b.set_ylim(0, 9.6)
    ax_b.spines["top"].set_visible(False)
    hb1, lb1 = ax.get_legend_handles_labels()
    hb2, lb2 = ax_b.get_legend_handles_labels()
    ax.legend(hb1 + hb2, lb1 + lb2, loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=3, fontsize=8.4, frameon=False)

    # Panel C: Java AI-skill verified_pct & watermark-dedup + agent/rag counts
    ax = axes[2]
    vp = [float(r["verified_pct"]) for r in integrated]
    wmp = [float(r["verified_watermark_dedup_pct"]) for r in integrated]
    ax.plot(x, vp, color="#059669", linewidth=2.4, marker="o", markersize=6, label="AI 技能核实命中率（主口径：45/3,439 = 1.31%）", zorder=5)
    ax.plot(x, wmp, color="#0284C7", linewidth=1.8, linestyle="--", marker="^", markersize=5, label="去水印重复参考（39/3,439 = 1.13%）", zorder=4)
    ax.fill_between(x, vp, color="#10B981", alpha=0.10, zorder=2)

    for i, v in enumerate(vp):
        if v > 0:
            dy = 0.25 if i not in (11, 16) else 0.22
            ax.text(i, v + dy, f"{v:.2f}%", ha="center", va="bottom", fontsize=8.0, color="#065F46", fontweight="bold")
        ag = int(integrated[i]["agent_verified"])
        rg = int(integrated[i]["rag_verified"])
        if ag or rg:
            tag = []
            if ag:
                tag.append(f"A:{ag}")
            if rg:
                tag.append(f"R:{rg}")
            ax.text(i, -0.45, "/".join(tag), ha="center", va="top", fontsize=7.6, color="#7C2D12",
                    bbox=dict(boxstyle="round,pad=0.16", fc="#FFEDD5", ec="#FDBA74", lw=0.6))

    for (x0, x1, avg_val) in [(-0.35, 5.35, 1.00), (5.65, 11.35, 0.65), (11.65, 17.35, 3.08)]:
        ax.hlines(avg_val, x0, x1, colors="#475569", linestyles=":", linewidths=1.3, zorder=3)
    ax.text(2.5, 5.42, "24-H2 均值：1.00%（A=0, R=0）", ha="center", fontsize=8.6, color="#334155",
            bbox=dict(boxstyle="round,pad=0.22", fc="#F8FAFC", ec="#CBD5E1", lw=0.6))
    ax.text(8.5, 5.42, "25-H1 均值：0.65%（A=2, R=0）", ha="center", fontsize=8.6, color="#334155",
            bbox=dict(boxstyle="round,pad=0.22", fc="#F8FAFC", ec="#CBD5E1", lw=0.6))
    ax.text(14.5, 5.42, "25-H2 均值：3.08%（A=5, R=5）", ha="center", fontsize=8.6, color="#065F46", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.22", fc="#ECFDF5", ec="#6EE7B7", lw=0.7))

    ax.axvline(5.5, color="#94A3B8", linestyle="-", linewidth=1.0, alpha=0.7)
    ax.axvline(11.5, color="#94A3B8", linestyle="-", linewidth=1.0, alpha=0.7)
    ax.set_ylabel("AI 技能提及率\n（% of 宽口径 JD）", fontsize=10, color="#0F172A")
    ax.set_ylim(-0.98, 6.15)
    ax.set_title("C. 招聘端（质）：Java 岗位 AI 技能核实命中率与 Agent/RAG 出现月份（橙标 A=Agent 条数, R=RAG 条数）", loc="left", fontsize=11.5, fontweight="bold", color="#0F172A", pad=24)
    ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=2, fontsize=8.5, frameon=False)

    ax.set_xticks(x)
    ax.set_xticklabels(short_m, fontsize=9)
    ax.set_xlabel("观察月份（2024-07 至 2025-12，18 个全国正常覆盖月）", fontsize=10, color="#0F172A", labelpad=6)

    fig.text(
        0.07, 0.015,
        "注：A/B 原标签与四主题分类尚待补齐；240 份主表中 212 份起点不明，仅 27 份采用起点可核实。Java 命中率为 69 条关键词复核池核实结果，未评估未命中全量漏召回。",
        fontsize=8.2, color="#64748B",
    )

    p1 = out_dir / "fig1_policy_job_ai_timeline.png"
    fig.savefig(p1, dpi=200)
    plt.close(fig)

    # --- Figure 2: Active policy intervals Gantt + window sensitivity ---
    fig, (ax_g, ax_w) = plt.subplots(1, 2, figsize=(14.2, 8.2), gridspec_kw={"width_ratios": [1.35, 1.0]})
    fig.subplots_adjust(left=0.23, right=0.97, top=0.84, bottom=0.11, wspace=0.20)
    fig.suptitle(
        "已知起止日期的政策作用区间与滚动公开窗口敏感性（2024-07 至 2025-12）",
        fontsize=14.5, fontweight="bold", color="#0F172A", y=0.955,
    )
    fig.text(
        0.5, 0.915,
        "左图仅绘制 240 份中采用起点可核实的 27 份政策（其余 212 份起点不明未强行画条）；右图对比不同滞后/滚动信号窗口（源自 09l_窗口敏感性54.csv）",
        ha="center", fontsize=9.2, color="#475569",
    )

    cat_colors = {"供给": "#2563EB", "需求": "#0D9488", "约束": "#D97706"}
    # Show all 27 ordered bottom-to-top by start date (newest at top)
    items = list(reversed(active_intervals))
    d_min = datetime.strptime("2024-07-01", "%Y-%m-%d")
    d_max = datetime.strptime("2025-12-31", "%Y-%m-%d")
    d_min_num = mdates.date2num(d_min)
    d_max_num = mdates.date2num(d_max)

    y_pos = np.arange(len(items))
    for i, r in enumerate(items):
        s_num = mdates.date2num(datetime.strptime(str(r["window_plot_start"]), "%Y-%m-%d"))
        e_num = mdates.date2num(datetime.strptime(str(r["window_plot_end"]), "%Y-%m-%d"))
        dur = max(6.0, e_num - s_num)
        col = cat_colors.get(str(r["category_sdc"]), "#64748B")
        is_open = "终点开放" in str(r["end_kind"])
        is_stopped = str(r["end_kind"]) == "已明确停止"
        alpha = 0.92 if not is_open else 0.72
        hatch = "//" if is_open else ""
        ax_g.barh(i, dur, left=s_num, height=0.66, color=col, alpha=alpha, edgecolor=col, linewidth=0.9, hatch=hatch, zorder=3)
        if is_stopped:
            ax_g.scatter([e_num], [i], marker="x", color="#DC2626", s=34, zorder=5, linewidths=1.8)
        elif str(r["adopted_start"]) < "2024-07-01":
            ax_g.text(d_min_num + 5, i, f"← {str(r['adopted_start'])[:7]}起", va="center", ha="left", fontsize=6.6, color="#FFFFFF", fontweight="bold")

    labels = []
    for r in items:
        doc = str(r["doc_no"]).strip()
        if len(doc) > 16:
            # shorten very long multi-ministry decree names
            m_ord = re.search(r"(令\s*第\d+号)", doc)
            doc = f"部委{m_ord.group(1).replace(' ', '')}" if m_ord else doc[:14] + "…"
        title_s = str(r["title"])
        for pref in ["关于印发《", "关于印发", "关于进一步", "关于做好", "国家发展改革委", "工业和信息化部"]:
            title_s = title_s.replace(pref, "")
        title_s = title_s[:10] + ("…" if len(title_s) > 10 else "")
        labels.append(f"{doc or r['policy_id'][:6]} {title_s}")

    ax_g.set_yticks(y_pos)
    ax_g.set_yticklabels(labels, fontsize=7.2, color="#1E293B")
    ax_g.set_xlim(d_min_num - 8, d_max_num + 10)
    ax_g.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    ax_g.xaxis.set_major_formatter(mdates.DateFormatter("%y-%m"))
    ax_g.grid(axis="x", linestyle="--", zorder=0)
    ax_g.spines["top"].set_visible(False)
    ax_g.spines["right"].set_visible(False)
    ax_g.set_title("A. 可核实起点的 27 份政策作用区间（2024-07 至 2025-12 窗内投影）", loc="left", fontsize=10.8, fontweight="bold", pad=22)
    ax_g.set_xlabel("时间（斜线柱 = 终点开放/未知；红 × = 窗内已明确停止适用）", fontsize=9, labelpad=6)

    leg_patches = [
        Patch(facecolor="#2563EB", label="供给类"),
        Patch(facecolor="#0D9488", label="需求类"),
        Patch(facecolor="#D97706", label="约束类"),
        Patch(facecolor="#CBD5E1", edgecolor="#475569", hatch="//", label="终点开放/未知"),
    ]
    ax_g.legend(handles=leg_patches, loc="lower left", bbox_to_anchor=(0.0, 1.005), ncol=4, fontsize=8.2, frameon=False)

    # Right panel: window sensitivity (09l)
    w_new = [int(r["policy_new_count"]) for r in integrated]
    w_3 = [int(r["policy_roll_3m"]) for r in integrated]
    w_6 = [int(r["policy_roll_6m"]) for r in integrated]
    w_12 = [int(r["policy_roll_12m"]) for r in integrated]
    ax_w.plot(x, w_12, color="#7C3AED", linewidth=2.2, marker="s", markersize=4.5, label="近12个月公开未确认终止 (42–62)")
    ax_w.plot(x, w_6, color="#2563EB", linewidth=2.1, marker="o", markersize=4.5, label="近6个月公开未确认终止 (17–33)")
    ax_w.plot(x, w_3, color="#0D9488", linewidth=2.0, marker="^", markersize=4.5, label="近3个月公开未确认终止 (9–19)")
    ax_w.bar(x, w_new, width=0.58, color="#CBD5E1", edgecolor="#94A3B8", linewidth=0.6, label="当月新增公开 (2–12)", zorder=2)

    ax_w.set_xticks(x[::2])
    ax_w.set_xticklabels(short_m[::2], fontsize=8.8)
    ax_w.set_ylabel("政策信号计数（份，按月末）", fontsize=9.8)
    ax_w.set_ylim(0, 74)
    ax_w.grid(axis="y", linestyle="--", zorder=0)
    ax_w.spines["top"].set_visible(False)
    ax_w.spines["right"].set_visible(False)
    ax_w.set_title("B. 政策窗口口径敏感性（源自 09l）", loc="left", fontsize=10.8, fontweight="bold", pad=8)
    ax_w.set_xlabel("观察月份（重叠窗口勿同时堆入短样本模型）", fontsize=9, labelpad=6)
    ax_w.legend(loc="upper left", fontsize=8.1, frameon=True, facecolor="#FFFFFF", edgecolor="#E2E8F0")

    fig.text(
        0.03, 0.015,
        "口径说明：滚动窗口仅表示“近期公开信号（扣除当时可知已终止）”，含未施行与日期未知文件，不等同于法定有效存量。",
        fontsize=8.2, color="#64748B",
    )

    p2 = out_dir / "fig2_policy_active_intervals_and_windows.png"
    fig.savefig(p2, dpi=200)
    plt.close(fig)

    return [p1, p2]


def write_readme(summary: Dict[str, object], integrated: List[Dict[str, object]], events: List[Dict[str, object]], out_dir: Path) -> None:
    p = summary["periods"]
    nov = next(r for r in integrated if r["month"] == "2025-11")
    nov_events = [e for e in events if e["month"] == "2025-11"]
    lines = [
        "# 软件行业政策与 Java 岗位融合 · 首轮对齐产物（v0.1）",
        "",
        "按 [软件行业政策与岗位融合-双人协作约定.md](../../软件行业政策与岗位融合-双人协作约定.md)（v0.2）与 [Issue #12](https://github.com/Linshi7766/26Winter-SEIMS/issues/12) 共识生成，合流 `PR #13`（Java 18 月扩窗）与 `PR #14`（政策 54 月时间轴）。",
        "",
        "## 一、18 个月对齐总览（2024-07 至 2025-12，全国正常覆盖月）",
        "",
        "| 时段 | 政策新增公开（供/需/约） | Java 宽口径 / 窄口径 | AI 核实命中（占比） | 去水印参考（占比） | `agent` / `rag` / `llm` |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, key in [("2024-H2（6月）", "2024-H2"), ("2025-H1（6月）", "2025-H1"), ("2025-H2（6月）", "2025-H2"), ("**18 个月合计**", "18m_total")]:
        d = p[key]
        lines.append(
            f"| {label} | {d['policy_new']}（{d['policy_supply']}/{d['policy_demand']}/{d['policy_constraint']}） "
            f"| {d['java_wide']:,} / {d['java_narrow']} | {d['verified_total']}（{d['verified_pct']:.2f}%） "
            f"| {d['wm_dedup']}（{d['wm_dedup_pct']:.2f}%） | {d['agent']} / {d['rag']} / {d['llm']} |"
        )

    lines.extend([
        "",
        "> 截至 `2025-12` 月末，54 个月主表共 **240 份**政策中：**212 份起点不明**、**明确在期 4 份**、**终点开放 22 份**、**已终止 2 份**；观察窗内新公开 **82 份**。全部 **18 行**均满足「1 月 × 行业 × 地区 × 岗位组」唯一主键，未因多条政策同月命中而重复累计招聘记录；关联粒度标为 **「行业」**。",
        "",
        "## 二、产物清单",
        "",
        "- [`integrated_monthly_202407_202512.csv`](integrated_monthly_202407_202512.csv)：18 行融合主表（含行业背景占比、Java 宽/窄口径与 AI 技能分项、政策同期月度指标、以及严格取上月末的 `lag1m_*` 防泄漏特征列）。",
        "- [`policy_events_window_202407_202512.csv`](policy_events_window_202407_202512.csv)：观察窗内 **82 份**新公开政策逐条明细（含原文链接、文号、起点状态、结束日期状态及跨行业粗筛提示）。",
        "- [`policy_active_intervals_202407_202512.csv`](policy_active_intervals_202407_202512.csv)：采用起点可核实且与观察窗相交的 **27 份**政策作用区间明细。",
        "- [`fig1_policy_job_ai_timeline.png`](fig1_policy_job_ai_timeline.png)：三联对齐主图（政策新增/在期 × Java JD 量与行业雇主占比 × AI 技能提及率与 Agent/RAG 出现）。",
        "- [`fig2_policy_active_intervals_and_windows.png`](fig2_policy_active_intervals_and_windows.png)：已知起点 27 份作用区间甘特图 + 滚动公开窗口敏感性对比。",
        "- [`软件行业政策与岗位融合-对齐看板-20261230.html`](软件行业政策与岗位融合-对齐看板-20261230.html)：零 CDN 离线交互式对齐看板（含可搜索 82 份政策回查表，可直接投影汇报）。",
        "- [`integration_summary.json`](integration_summary.json)：机器可读汇总与口径边界清单。",
        "",
        "## 三、单月双向回查样例（`2025-11`）",
        "",
        f"- **招聘侧（`2025-11`）**：全国软件业去重 `{nov['industry_dedup_postings']:,}` 条、活跃雇主 `{nov['industry_distinct_employers']}` 家（`employer_share_pct = {nov['employer_share_pct']}%`）；Java 宽口径 `{nov['java_title_valid_jd']}` 条（窄口径 `{nov['narrow_backend_jd']}` 条），AI 技能核实命中 `{nov['verified_total']}` 条（`{nov['verified_pct']}%`，`agent={nov['agent_verified']}, rag={nov['rag_verified']}, llm={nov['llm_verified']}`，去水印 `{nov['verified_watermark_dedup']}` 条）。",
        f"- **政策侧（`2025-11` 新公开 `{nov['policy_new_count']}` 份，上月末 `2025-10` 滞后新增 `{nov['lag1m_policy_new_count']}` 份 / 开放期限情景 `{nov['lag1m_open_active']}` 份）**：",
    ])
    for e in nov_events:
        lines.append(
            f"  - `{e['policy_id']}`｜[{e['category_sdc']}] {e['doc_no'] or '无文号'} · 《{e['title']}》（公开日 `{e['pub_date']}`，起点 `{e['start_status']}`，结束 `{e['end_date_status']}`，跨行业提示：`{e['cross_industry_title_hint']}`）→ {e['source_url']}"
        )

    lines.extend([
        "",
        "## 四、口径边界（汇报必声明）",
        "",
    ])
    for i, c in enumerate(summary["caveats"], 1):
        lines.append(f"{i}. {c}")

    lines.extend([
        "",
        "## 五、一键复跑与单元测试",
        "",
        "```powershell",
        "# 1. 运行全部单元测试（含本分支新增的融合校验测试）",
        "python -B -X utf8 -m unittest -v",
        "",
        "# 2. 重新生成全部表、图、离线 HTML 与本说明",
        "python -B -X utf8 .\\integrate_software_policy_jobs.py",
        "```",
        "",
    ])
    (out_dir / "README.md").write_text("\n".join(lines), encoding="utf-8")


def write_offline_html(
    integrated: List[Dict[str, object]],
    events: List[Dict[str, object]],
    summary: Dict[str, object],
    fig_paths: List[Path],
    out_dir: Path,
) -> Path:
    def b64(p: Path) -> str:
        return base64.b64encode(p.read_bytes()).decode("ascii")

    fig1_b64 = b64(fig_paths[0]) if len(fig_paths) > 0 and fig_paths[0].exists() else ""
    fig2_b64 = b64(fig_paths[1]) if len(fig_paths) > 1 and fig_paths[1].exists() else ""
    events_json = json.dumps(events, ensure_ascii=False).replace("</", "<\\/")

    rows_html = []
    for r in integrated:
        m = str(r["month"])
        rev_badge = '<span class="pill warn">AI初审待核</span>' if m <= "2024-12" else '<span class="pill ok">PR#11复核</span>'
        rows_html.append(
            f"<tr>"
            f"<td class='mono'><b>{m}</b></td>"
            f"<td class='num'>{r['policy_new_count']} <span class='muted'>({r['policy_new_supply']}/{r['policy_new_demand']}/{r['policy_new_constraint']})</span></td>"
            f"<td class='num'>{r['policy_explicit_active']} / {r['policy_open_active']}</td>"
            f"<td class='num'>{r['java_title_valid_jd']} <span class='muted'>/ {r['narrow_backend_jd']}</span></td>"
            f"<td class='num'>{r['employer_share_pct']:.2f}%</td>"
            f"<td class='num'><b>{r['verified_total']}</b> ({r['verified_pct']:.2f}%)</td>"
            f"<td class='num'>{r['verified_watermark_dedup']} ({r['verified_watermark_dedup_pct']:.2f}%)</td>"
            f"<td class='num'>{r['agent_verified']} / {r['rag_verified']} / {r['llm_verified']}</td>"
            f"<td>{rev_badge}</td>"
            f"</tr>"
        )

    p = summary["periods"]
    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>SEIMS · 软件行业政策与 Java 岗位融合对齐看板（2024-07 至 2025-12）</title>
<style>
  :root {{
    color-scheme: light dark;
    --c-bg: #eef2f7;
    --c-card: #ffffff;
    --c-soft: #f8fafc;
    --c-bd: #cbd5e1;
    --c-bd2: #e2e8f0;
    --c-fg: #0f172a;
    --c-muted: #475569;
    --c-primary: #2563eb;
    --c-ok: #059669;
    --c-warn: #b45309;
    --c-warn-bg: #fef3c7;
    --c-ok-bg: #d1fae5;
    --c-risk: #b91c1c;
    --c-risk-bg: #fee2e2;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --c-bg: #0b1120;
      --c-card: #1e293b;
      --c-soft: #111827;
      --c-bd: #334155;
      --c-bd2: #293548;
      --c-fg: #f1f5f9;
      --c-muted: #94a3b8;
      --c-primary: #60a5fa;
      --c-ok: #34d399;
      --c-warn: #fbbf24;
      --c-warn-bg: rgba(245, 158, 11, 0.18);
      --c-ok-bg: rgba(16, 185, 129, 0.18);
      --c-risk: #fca5a5;
      --c-risk-bg: rgba(239, 68, 68, 0.18);
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--c-bg); color: var(--c-fg); font: 14px/1.55 "Microsoft YaHei UI","PingFang SC",system-ui,sans-serif; }}
  main {{ max-width: 1320px; margin: 0 auto; padding: 18px 18px 36px; display: flex; flex-direction: column; gap: 16px; }}
  .hero {{ background: linear-gradient(135deg, #0f294e 0%, #1d4ed8 100%); color: #fff; border-radius: 14px; padding: 20px 24px; }}
  .hero h1 {{ margin: 4px 0 6px; font-size: 24px; letter-spacing: -0.02em; }}
  .hero p {{ margin: 0; color: #dbeafe; font-size: 13px; }}
  .hero .tag {{ display: inline-block; font-size: 12px; font-weight: 700; background: rgba(255,255,255,0.16); padding: 2px 10px; border-radius: 999px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }}
  .kpi {{ background: var(--c-card); border: 1px solid var(--c-bd); border-radius: 12px; padding: 12px 14px; border-top: 3px solid var(--c-primary); }}
  .kpi .lbl {{ font-size: 12px; color: var(--c-muted); }}
  .kpi .val {{ font-size: 22px; font-weight: 800; font-variant-numeric: tabular-nums; margin-top: 2px; }}
  .kpi .sub {{ font-size: 12px; color: var(--c-muted); }}
  section.card {{ background: var(--c-card); border: 1px solid var(--c-bd); border-radius: 12px; padding: 16px 18px; }}
  section.card h2 {{ margin: 0 0 10px; font-size: 17px; }}
  .fig {{ width: 100%; height: auto; display: block; border-radius: 8px; border: 1px solid var(--c-bd2); background: #fff; }}
  .tbl-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ padding: 7px 9px; border-bottom: 1px solid var(--c-bd2); text-align: left; vertical-align: top; }}
  th {{ background: var(--c-soft); color: var(--c-muted); font-weight: 700; white-space: nowrap; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .mono {{ font-family: ui-monospace, Consolas, monospace; }}
  .muted {{ color: var(--c-muted); font-size: 11.5px; }}
  .pill {{ display: inline-block; padding: 1px 7px; border-radius: 999px; font-size: 11.5px; font-weight: 600; white-space: nowrap; }}
  .pill.ok {{ background: var(--c-ok-bg); color: var(--c-ok); }}
  .pill.warn {{ background: var(--c-warn-bg); color: var(--c-warn); }}
  .pill.risk {{ background: var(--c-risk-bg); color: var(--c-risk); }}
  .caveats {{ background: var(--c-warn-bg); border-left: 4px solid var(--c-warn); border-radius: 8px; padding: 12px 15px; font-size: 12.8px; }}
  .caveats ul {{ margin: 6px 0 0; padding-left: 20px; }}
  .filters {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; align-items: center; }}
  .filters input, .filters select {{ padding: 6px 10px; border-radius: 8px; border: 1px solid var(--c-bd); background: var(--c-soft); color: var(--c-fg); font-size: 12.5px; font-family: inherit; }}
  a {{ color: var(--c-primary); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  @media (max-width: 820px) {{ .kpis {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
</style>
</head>
<body>
<main>
  <header class="hero">
    <span class="tag">SEIMS 线路一 · software-policy-job-integration-v0.1</span>
    <h1>软件行业政策时间轴 × 全国 Java 岗位量与 AI 技能变化</h1>
    <p>观察窗 2024-07 至 2025-12（18 个全国正常覆盖月）｜ 政策 PR #14（54月240份，观察窗新增82份） × Java JD PR #13（3,439条宽口径）｜ 100% 离线零 CDN</p>
  </header>

  <div class="kpis">
    <div class="kpi" style="border-top-color:#2563eb">
      <div class="lbl">观察窗新公开政策（54 月共 240）</div>
      <div class="val">{p['18m_total']['policy_new']} 份</div>
      <div class="sub">供 {p['18m_total']['policy_supply']} / 需 {p['18m_total']['policy_demand']} / 约 {p['18m_total']['policy_constraint']}（无A/B）</div>
    </div>
    <div class="kpi" style="border-top-color:#0d9488">
      <div class="lbl">Java 有效 JD 候选（宽 / 窄）</div>
      <div class="val">{p['18m_total']['java_wide']:,} 条</div>
      <div class="sub">窄口径后端 {p['18m_total']['java_narrow']} 条（月均 7.6）</div>
    </div>
    <div class="kpi" style="border-top-color:#059669">
      <div class="lbl">AI 技能核实命中（主 / 去水印）</div>
      <div class="val">{p['18m_total']['verified_pct']:.2f}%</div>
      <div class="sub">{p['18m_total']['verified_total']} 条 / 去水印 {p['18m_total']['wm_dedup']} 条 ({p['18m_total']['wm_dedup_pct']:.2f}%)</div>
    </div>
    <div class="kpi" style="border-top-color:#7c3aed">
      <div class="lbl">半年 AI 技能跃迁（24H2 → 25H2）</div>
      <div class="val">{p['2024-H2']['verified_pct']:.2f}% → {p['2025-H2']['verified_pct']:.2f}%</div>
      <div class="sub">Agent 0→5 · RAG 0→5</div>
    </div>
  </div>

  <section class="card">
    <h2>一、三联对齐主图（政策新增与在期 × Java 岗位量与行业活跃度 × AI 技能提及率）</h2>
    <img class="fig" alt="三联对齐主图" src="data:image/png;base64,{fig1_b64}" />
  </section>

  <section class="card">
    <h2>二、已知起点政策作用区间（27/240）与滚动窗口敏感性</h2>
    <img class="fig" alt="政策作用区间与窗口敏感性" src="data:image/png;base64,{fig2_b64}" />
  </section>

  <section class="card">
    <h2>三、18 个月对齐主表（1 月 × 行业 × 全国 × Java 宽口径，无重复计岗）</h2>
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>月份</th>
            <th class="num">政策新增 (供/需/约)</th>
            <th class="num">明确在期 / 开放情景</th>
            <th class="num">Java 宽 / 窄</th>
            <th class="num">行业雇主占比</th>
            <th class="num">AI 核实命中 (%)</th>
            <th class="num">去水印参考 (%)</th>
            <th class="num">A / R / L</th>
            <th>复核状态</th>
          </tr>
        </thead>
        <tbody>{"".join(rows_html)}</tbody>
      </table>
    </div>
  </section>

  <section class="card">
    <h2>四、观察窗 82 份新公开政策双向回查表（可按月 / 分类 / 跨行业提示筛选）</h2>
    <div class="filters">
      <input id="q" type="search" placeholder="搜标题 / 文号 / ID…" />
      <select id="fm"><option value="">全部月份</option>{"".join(f'<option value="{r["month"]}">{r["month"]}</option>' for r in integrated)}</select>
      <select id="fc"><option value="">全部供给/需求/约束</option><option value="供给">供给</option><option value="需求">需求</option><option value="约束">约束</option></select>
      <select id="fx"><option value="">全部跨行业提示</option><option value="否">未命中跨行业词</option><option value="是">含跨行业词提示</option></select>
      <span class="muted" id="cnt"></span>
    </div>
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>公开月</th><th>分类</th><th>文号</th><th>标题与原文</th><th>起点状态</th><th>结束状态</th><th>跨行业提示</th>
          </tr>
        </thead>
        <tbody id="evBody"></tbody>
      </table>
    </div>
  </section>

  <div class="caveats">
    <b>口径边界与诚实声明（汇报必提）</b>
    <ul>
      {"".join(f"<li>{html.escape(str(c))}</li>" for c in summary["caveats"])}
    </ul>
  </div>
</main>
<script>
const EVENTS = {events_json};
function esc(s) {{
  return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}
function render() {{
  const q = document.getElementById('q').value.trim().toLowerCase();
  const fm = document.getElementById('fm').value;
  const fc = document.getElementById('fc').value;
  const fx = document.getElementById('fx').value;
  const list = EVENTS.filter(e => {{
    if (fm && e.month !== fm) return false;
    if (fc && e.category_sdc !== fc) return false;
    if (fx && !e.cross_industry_title_hint.startsWith(fx)) return false;
    if (q && !(e.title + ' ' + e.doc_no + ' ' + e.policy_id).toLowerCase().includes(q)) return false;
    return true;
  }});
  document.getElementById('cnt').textContent = '当前显示 ' + list.length + ' / ' + EVENTS.length + ' 份';
  document.getElementById('evBody').innerHTML = list.map(e => {{
    const xTag = e.cross_industry_title_hint.startsWith('是')
      ? '<span class="pill risk">粗筛提示</span>'
      : '<span class="pill ok">未命中</span>';
    const endTag = e.end_date_status === '明确'
      ? '<span class="pill ok">明确</span>'
      : '<span class="pill warn">未知</span>';
    return '<tr>' +
      '<td class="mono">' + esc(e.month) + '</td>' +
      '<td>' + esc(e.category_sdc) + '</td>' +
      '<td class="mono">' + esc(e.doc_no || '—') + '</td>' +
      '<td><a href="' + esc(e.source_url) + '" target="_blank" rel="noopener">' + esc(e.title) + '</a> <span class="muted">(' + esc(e.policy_id) + ')</span></td>' +
      '<td>' + esc(e.start_status) + '</td>' +
      '<td>' + endTag + '</td>' +
      '<td>' + xTag + '</td>' +
    '</tr>';
  }}).join('');
}}
['q','fm','fc','fx'].forEach(id => document.getElementById(id).addEventListener('input', render));
render();
</script>
</body>
</html>
"""
    out = out_dir / "软件行业政策与岗位融合-对齐看板-20261230.html"
    out.write_text(doc, encoding="utf-8")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Integrate PR #13 Java JD panel and PR #14 policy timeline.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--skip-figures", action="store_true")
    args = parser.parse_args()

    out_dir: Path = args.output
    out_dir.mkdir(parents=True, exist_ok=True)

    integrated, events, active_intervals, summary = build_integration()

    write_csv_utf8(out_dir / "integrated_monthly_202407_202512.csv", list(integrated[0].keys()), integrated)
    write_csv_utf8(out_dir / "policy_events_window_202407_202512.csv", list(events[0].keys()), events)
    write_csv_utf8(out_dir / "policy_active_intervals_202407_202512.csv", list(active_intervals[0].keys()), active_intervals)
    (out_dir / "integration_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    fig_paths: List[Path] = []
    if not args.skip_figures:
        fig_paths = generate_figures(integrated, active_intervals, out_dir)

    write_readme(summary, integrated, events, out_dir)
    html_path = write_offline_html(integrated, events, summary, fig_paths, out_dir)

    print(f"Integrated {len(integrated)} months, {len(events)} window events, {len(active_intervals)} active intervals.")
    print(f"Summary: 18m policy_new={summary['new_policies_window_18m']}, java_wide={summary['periods']['18m_total']['java_wide']}, verified={summary['periods']['18m_total']['verified_total']} ({summary['periods']['18m_total']['verified_pct']}%)")
    print(f"Outputs written to: {out_dir}")
    print(f"HTML report: {html_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
