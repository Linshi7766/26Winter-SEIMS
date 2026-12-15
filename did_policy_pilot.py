"""Two-way fixed effects Difference-in-Differences (DID) & event-study pilot.

Tests whether verified Beijing software/AI policy shocks (2024-04 and 2025-04) produced
a statistically significant relative shift in software-sector hiring share compared with:
  Design A (Cross-City DID)     : Beijing vs 9 other Top-10 cities in the same industry
  Design B (Cross-Industry DID) : Software vs 4 non-software industries within Beijing

Uses OLS with entity fixed effects + month fixed effects and HC3 heteroskedasticity-robust
standard errors (statsmodels). Produces reproducible tables + event-study coefficients.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parent
DEFAULT_CITY_PANEL = ROOT / "outputs" / "clean-panel-v0.1" / "city_industry_monthly.csv"
DEFAULT_OUTPUT = ROOT / "outputs" / "did-pilot-v0.1"

TARGET_INDUSTRY = "软件和信息技术服务业"
TREATED_CITY = "北京市"
CONTROL_CITIES = (
    "上海市", "深圳市", "杭州市", "广州市",
    "成都市", "武汉市", "南京市", "苏州市", "重庆市",
)
CONTROL_INDUSTRIES = (
    "医药制造业",
    "汽车制造业",
    "电气机械和器材制造业",
    "房地产业",
)


def month_diff(m_a, m_b):
    """Signed month difference m_a - m_b in integer months."""
    ya, ma = int(m_a[:4]), int(m_a[5:7])
    yb, mb = int(m_b[:4]), int(m_b[5:7])
    return (ya - yb) * 12 + (ma - mb)


def fit_twfe_did(df, entity_col, outcome_col, event_month, treat_entities,
                 normal_only=False):
    """Estimate y_it = beta * (Treat_i * Post_t) + alpha_i + gamma_t + eps_it with HC3 SE."""
    work = df.copy()
    if normal_only and "coverage_flag" in work.columns:
        work = work[work["coverage_flag"] == "normal"].copy()
    work = work.dropna(subset=[outcome_col]).copy()
    work["treat"] = work[entity_col].isin(treat_entities).astype(float)
    work["post"] = (work["month"] >= event_month).astype(float)
    work["did"] = work["treat"] * work["post"]

    if work["did"].nunique() < 2 or work["treat"].nunique() < 2 or work["post"].nunique() < 2:
        raise ValueError("Insufficient variation in treat/post/did for TWFE estimation")

    ent_dummies = pd.get_dummies(work[entity_col], prefix="e", drop_first=True, dtype=float)
    time_dummies = pd.get_dummies(work["month"], prefix="t", drop_first=True, dtype=float)
    X = pd.concat([pd.Series(1.0, index=work.index, name="const"), work[["did"]], ent_dummies, time_dummies], axis=1)
    y = work[outcome_col].astype(float)

    res = sm.OLS(y, X).fit(cov_type="HC3")
    coef = float(res.params["did"])
    se = float(res.bse["did"])
    pval = float(res.pvalues["did"])
    ci_low, ci_high = [float(v) for v in res.conf_int().loc["did"]]

    # Raw 2x2 cell means for intuitive reporting
    cells = {}
    for tr_val, tr_lbl in ((1.0, "treated"), (0.0, "control")):
        for po_val, po_lbl in ((0.0, "pre"), (1.0, "post")):
            sub = work[(work["treat"] == tr_val) & (work["post"] == po_val)][outcome_col]
            cells[f"{tr_lbl}_{po_lbl}_mean"] = round(float(sub.mean()), 4) if len(sub) else None

    return {
        "n_obs": int(len(work)),
        "n_entities": int(work[entity_col].nunique()),
        "n_months": int(work["month"].nunique()),
        "did_coef": round(coef, 4),
        "se_hc3": round(se, 4),
        "t_stat": round(float(res.tvalues["did"]), 4),
        "p_value": round(pval, 4),
        "ci95_low": round(ci_low, 4),
        "ci95_high": round(ci_high, 4),
        "significant_5pct": bool(pval < 0.05),
        "r2": round(float(res.rsquared), 4),
        **cells,
    }


def fit_event_study(df, entity_col, outcome_col, event_month, treat_entities,
                    k_min=-6, k_max=6, ref_k=-1, normal_only=False):
    """Estimate dynamic Treat_i * 1{t - t0 = k} coefficients relative to ref_k.

    Note: When only 1 entity is treated, each treated cell (i=treat, t=t0+k) has
    leverage h_ii = 1 and zero in-sample residual, so HC3 divides by (1 - h_ii) = 0
    and HC1 drops the treated unit's error variance. Therefore we use pooled OLS
    (homoskedastic) SEs for single-treated-unit event studies and HC3 otherwise.
    """
    work = df.copy()
    if normal_only and "coverage_flag" in work.columns:
        work = work[work["coverage_flag"] == "normal"].copy()
    work = work.dropna(subset=[outcome_col]).copy()
    work["rel_k"] = [month_diff(m, event_month) for m in work["month"]]
    work = work[(work["rel_k"] >= k_min) & (work["rel_k"] <= k_max)].copy()
    work["treat"] = work[entity_col].isin(treat_entities).astype(float)

    ks = sorted(k for k in work["rel_k"].unique() if k != ref_k)
    inter_cols = {}
    for k in ks:
        col_name = f"k_{k:+d}"
        inter_cols[k] = col_name
        work[col_name] = work["treat"] * (work["rel_k"] == k).astype(float)

    ent_dummies = pd.get_dummies(work[entity_col], prefix="e", drop_first=True, dtype=float)
    time_dummies = pd.get_dummies(work["month"], prefix="t", drop_first=True, dtype=float)
    X = pd.concat(
        [pd.Series(1.0, index=work.index, name="const"), work[list(inter_cols.values())], ent_dummies, time_dummies],
        axis=1,
    )
    y = work[outcome_col].astype(float)
    n_treated = int(work.loc[work["treat"] == 1.0, entity_col].nunique())
    cov_type = "nonrobust" if n_treated <= 1 else "HC3"
    res = sm.OLS(y, X).fit(cov_type=cov_type)

    rows = [{
        "rel_k": int(ref_k),
        "coef": 0.0,
        "se": 0.0,
        "se_type": cov_type,
        "p_value": 1.0,
        "ci95_low": 0.0,
        "ci95_high": 0.0,
    }]
    for k, col_name in inter_cols.items():
        ci_l, ci_h = [float(v) for v in res.conf_int().loc[col_name]]
        rows.append({
            "rel_k": int(k),
            "coef": round(float(res.params[col_name]), 4),
            "se": round(float(res.bse[col_name]), 4),
            "se_type": cov_type,
            "p_value": round(float(res.pvalues[col_name]), 4),
            "ci95_low": round(ci_l, 4),
            "ci95_high": round(ci_h, 4),
        })
    rows.sort(key=lambda r: r["rel_k"])

    # Joint pre-trend F-test (H0: all pre-period k < 0 coefficients == 0)
    pre_cols = [col for k, col in inter_cols.items() if k < 0]
    pre_f_p = None
    if pre_cols:
        if float(np.sum(res.resid ** 2)) < 1e-18:
            max_pre = max(abs(float(res.params[c])) for c in pre_cols)
            pre_f_p = 1.0 if max_pre < 1e-9 else 0.0
        else:
            idx_map = {name: i for i, name in enumerate(res.params.index)}
            R = np.zeros((len(pre_cols), len(res.params)))
            for row_i, name in enumerate(pre_cols):
                R[row_i, idx_map[name]] = 1.0
            ft = res.f_test(R)
            pre_f_p = round(float(ft.pvalue), 4)

    return rows, pre_f_p


def run_pilot(city_panel):
    results = []
    # Design A: Cross-City DID (Beijing vs 9 other Top-10 cities in Software)
    sw_cities = city_panel[
        (city_panel["industry"] == TARGET_INDUSTRY)
        & (city_panel["city"].isin([TREATED_CITY, *CONTROL_CITIES]))
    ].copy()

    specs_city = [
        ("cross_city_2025_04_ai", "2025-04", "2024-07", "2026-02", "2025-04 北京AI行动方案(19/27号)"),
        ("cross_city_2024_04_hub", "2024-04", "2023-07", "2025-03", "2024-04 北京信息软件高地(20/22号)"),
    ]
    for spec_id, ev_m, w_start, w_end, desc in specs_city:
        sub = sw_cities[(sw_cities["month"] >= w_start) & (sw_cities["month"] <= w_end)]
        for outcome in ("employer_share_pct", "industry_share_pct"):
            for norm_only, cov_lbl in ((True, "normal_only"), (False, "all_months")):
                est = fit_twfe_did(sub, "city", outcome, ev_m, {TREATED_CITY}, normal_only=norm_only)
                results.append({
                    "spec_id": spec_id,
                    "design": "跨城市DID（北京 vs 9城）",
                    "event_month": ev_m,
                    "event_desc": desc,
                    "window": f"{w_start}..{w_end}",
                    "outcome": outcome,
                    "coverage": cov_lbl,
                    **est,
                })

    # Design B: Cross-Industry DID within Beijing (Software vs 4 non-software industries)
    bj_inds = city_panel[
        (city_panel["city"] == TREATED_CITY)
        & (city_panel["industry"].isin([TARGET_INDUSTRY, *CONTROL_INDUSTRIES]))
    ].copy()
    specs_ind = [
        ("cross_industry_2025_04_ai", "2025-04", "2024-07", "2026-02", "2025-04 北京AI行动方案(19/27号)"),
        ("cross_industry_2024_04_hub", "2024-04", "2023-07", "2025-03", "2024-04 北京信息软件高地(20/22号)"),
    ]
    for spec_id, ev_m, w_start, w_end, desc in specs_ind:
        sub = bj_inds[(bj_inds["month"] >= w_start) & (bj_inds["month"] <= w_end)]
        for outcome in ("employer_share_pct", "industry_share_pct"):
            for norm_only, cov_lbl in ((True, "normal_only"), (False, "all_months")):
                est = fit_twfe_did(sub, "industry", outcome, ev_m, {TARGET_INDUSTRY}, normal_only=norm_only)
                results.append({
                    "spec_id": spec_id,
                    "design": "跨行业DID（软件 vs 4对照行业）",
                    "event_month": ev_m,
                    "event_desc": desc,
                    "window": f"{w_start}..{w_end}",
                    "outcome": outcome,
                    "coverage": cov_lbl,
                    **est,
                })

    # Event study for the cleanest normal-coverage window: 2025-04 AI policy, k=-6..+6
    es_sub = sw_cities[(sw_cities["month"] >= "2024-10") & (sw_cities["month"] <= "2025-10")]
    es_city_emp, pre_p_city = fit_event_study(
        es_sub, "city", "employer_share_pct", "2025-04", {TREATED_CITY}, k_min=-6, k_max=6, ref_k=-1, normal_only=True
    )
    es_bj_sub = bj_inds[(bj_inds["month"] >= "2024-10") & (bj_inds["month"] <= "2025-10")]
    es_ind_emp, pre_p_ind = fit_event_study(
        es_bj_sub, "industry", "employer_share_pct", "2025-04", {TARGET_INDUSTRY}, k_min=-6, k_max=6, ref_k=-1, normal_only=True
    )
    event_study = {
        "event_month": "2025-04",
        "outcome": "employer_share_pct",
        "cross_city_pretrend_wald_p": pre_p_city,
        "cross_city": es_city_emp,
        "cross_industry_pretrend_wald_p": pre_p_ind,
        "cross_industry": es_ind_emp,
    }
    return results, event_study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_CITY_PANEL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    if args.output.exists():
        parser.error("output directory already exists; choose a new --output")

    panel = pd.read_csv(args.input, encoding="utf-8-sig")
    results, event_study = run_pilot(panel)
    args.output.mkdir(parents=True)

    pd.DataFrame(results).to_csv(args.output / "did_results.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(event_study["cross_city"]).to_csv(args.output / "event_study_cross_city.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(event_study["cross_industry"]).to_csv(args.output / "event_study_cross_industry.csv", index=False, encoding="utf-8-sig")
    (args.output / "summary.json").write_text(
        json.dumps({"results": results, "event_study": event_study}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Saved {len(results)} DID specs + event study to {args.output}")


if __name__ == "__main__":
    main()
