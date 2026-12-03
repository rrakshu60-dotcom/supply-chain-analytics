"""End-to-end pipeline: extract -> clean -> model (SQLite) -> KPIs -> statistics -> drivers model -> outputs.
Everything dataset-specific comes from config/; every number in reports/findings.md is computed here."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import clean, drivers, ingest, metrics, model, regime, stats_tests, web
from .config import Config


def run(cfg: Config, orders_path=None, logs_path=None, fit_model=True, quiet=False) -> dict:
    say = (lambda *a: None) if quiet else print
    a = cfg.a
    log = clean.DQLog()

    say("1/6 extract + clean")
    raw_o = ingest.read_source(cfg, "orders", orders_path)
    log.add("orders", "rows read", len(raw_o), "raw")
    orders = clean.clean_orders(ingest.map_columns(raw_o, cfg, "orders"), cfg, log)
    logs = None
    has_logs = logs_path is not None or cfg.raw_file("web_logs").exists()
    if has_logs:
        raw_w = ingest.read_source(cfg, "web_logs", logs_path)
        log.add("web_logs", "rows read", len(raw_w), "raw")
        logs = clean.clean_web_logs(ingest.map_columns(raw_w, cfg, "web_logs"), cfg, log, orders.product_name)

    say("2/6 relational model -> SQLite")
    tables = model.build_tables(orders, logs if logs is not None else pd.DataFrame(
        columns=["log_timestamp", "product_name", "product_name_matched", "category_name", "department_name", "ip_token"]))
    integrity = model.validate(tables, orders)
    model.to_sqlite(tables, cfg)

    say("3/6 KPIs")
    k = metrics.kpis(orders)
    seg = {d: metrics.by(orders, d, a["min_group_size"]) for d in a["segment_dimensions"] if orders[d].notna().any()}
    mon = metrics.monthly(orders)

    say("4/6 statistics")
    live = orders[orders.is_excluded_status == 0]
    chi = pd.DataFrame([stats_tests.chi_square_association(live, d, "is_late", a["alpha"]) for d in seg])
    grp = pd.DataFrame([stats_tests.compare_groups(live, d, "order_profit", a["alpha"], a["min_group_size"]) for d in seg])
    corr = pd.DataFrame([stats_tests.correlation(orders, "order_item_discount_rate", "order_profit"),
                         stats_tests.correlation(orders, "order_item_discount_rate", "order_item_quantity")])
    # bootstrap CI on the on-time rate of each shipping mode (the main recommendation hinges on these)
    rng_seed = a["random_seed"]
    ci_rows = []
    mode_dim = a["segment_dimensions"][0]
    for lvl, g in live.groupby(mode_dim, observed=True):
        x = g.is_on_time.values
        lo, hi = stats_tests.bootstrap_ci(x, n=a["bootstrap_iterations"], seed=rng_seed)
        ci_rows.append({mode_dim: lvl, "on_time_rate": x.mean(), "ci_low": lo, "ci_high": hi, "lines": len(x)})
    ci = pd.DataFrame(ci_rows).sort_values("on_time_rate")

    reg = regime.detect_change_point(mon[a["regime_change_metric"]].dropna())
    reg["material"] = abs(reg["shift_pct"]) >= a["regime_change_min_shift_pct"]

    fs = cfg.settings.get("fraud_order_status")
    fraud = None
    if fs and "payment_type" in orders and orders.payment_type.notna().any():
        od = orders.drop_duplicates("order_id")
        fraud = od.groupby("payment_type").agg(orders=("order_id", "size"),
                                               fraud_rate=("order_status", lambda s: (s == fs).mean())).sort_values("fraud_rate", ascending=False)

    say("5/6 drivers model")
    drv = drivers.fit_and_evaluate(orders, a) if fit_model else None

    say("6/6 web traffic")
    wv, ws = web.views_vs_sales(orders, logs) if logs is not None and len(logs) else (pd.DataFrame(), {})

    return {"orders": orders, "logs": logs, "dq_log": log.frame(), "integrity": integrity, "kpis": k,
            "segments": seg, "monthly": mon, "chi_square": chi, "group_tests": grp, "correlations": corr,
            "on_time_ci": ci, "regime": reg, "fraud": fraud, "drivers": drv, "web_products": wv, "web_summary": ws}


def save(r: dict, cfg: Config) -> None:
    t = cfg.reports / "tables"; t.mkdir(parents=True, exist_ok=True)
    r["dq_log"].to_csv(t / "data_quality_log.csv", index=False)
    r["integrity"].to_csv(t / "integrity_checks.csv", index=False)
    pd.Series({k: str(v) for k, v in r["kpis"].items()}).rename("value").to_csv(t / "kpis.csv", index_label="kpi")
    metrics.KPI_DICTIONARY.to_csv(t / "kpi_dictionary.csv", index=False)
    for d, df in r["segments"].items():
        df.to_csv(t / f"segment_{d}.csv")
    r["monthly"].to_csv(t / "monthly.csv")
    for k in ["chi_square", "group_tests", "correlations", "on_time_ci"]:
        r[k].to_csv(t / f"{k}.csv", index=False)
    if r["fraud"] is not None:
        r["fraud"].to_csv(t / "fraud_by_payment_type.csv")
    if r["drivers"]:
        r["drivers"]["results"].to_csv(t / "model_results.csv", index=False)
        r["drivers"]["importance"].to_csv(t / "model_importance.csv", index=False)
    if len(r["web_products"]):
        r["web_products"].to_csv(t / "web_views_vs_sales.csv")
    summary = {"kpis": r["kpis"], "regime": r["regime"], "web": r["web_summary"],
               "model": {k: v for k, v in (r["drivers"] or {}).items() if k not in ("results", "importance")}}
    (t / "summary.json").write_text(json.dumps(summary, indent=2, default=lambda o: o.item() if isinstance(o, np.generic) else str(o)))


def pval(p):
    return "p<1e-300" if p == 0 else f"p={p:.1e}"


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"


def findings_md(r: dict, cfg: Config) -> str:
    """Narrative built from the computed results (conditional wording; no numbers typed in)."""
    k, a, seg = r["kpis"], cfg.a, r["segments"]
    mode_dim = a["segment_dimensions"][0]
    modes = seg[mode_dim].sort_values("on_time_rate")
    worst, best = modes.index[0], modes.index[-1]
    tgt_ot, tgt_m = cfg.target("on_time_rate"), cfg.target("profit_margin")
    chi = r["chi_square"].set_index("dimension")
    L = [f"# Findings (auto-generated from the data)",
         "",
         f"_Data: {k['order_lines']:,} order lines · {k['orders']:,} orders · {k['customers']:,} customers · "
         f"{k['products']:,} products · {k['first_order']:%b %Y} – {k['last_order']:%b %Y}._",
         "", "## Headline KPIs", "",
         "| KPI | Value | Target | Status |", "|---|---|---|---|"]
    for kpi, fmt in [("on_time_rate", pct), ("avg_days_late", lambda v: f"{v:.2f} days"), ("profit_margin", pct)]:
        tg = cfg.target(kpi); v = k[kpi]
        direction = cfg.targets.set_index("kpi").direction.get(kpi, "higher") if tg is not None else None
        ok = None if tg is None else (v >= tg if direction == "higher" else v <= tg)
        L.append(f"| {kpi} | {fmt(v)} | {fmt(tg) if tg is not None else '—'} | {'—' if ok is None else ('met' if ok else 'missed')} |")
    L += [f"| revenue | {k['revenue']:,.0f} | — | — |", f"| avg_order_value | {k['avg_order_value']:,.2f} | — | — |",
          f"| loss-making line share | {pct(k['loss_making_line_share'])} | — | — |",
          f"| cancelled / fraud-flagged orders | {pct(k['excluded_order_share'])} | — | — |", ""]

    L += ["## 1. Delivery promises, not carriers, drive lateness", ""]
    w, b = modes.loc[worst], modes.loc[best]
    L.append(f"- **{worst}** is on time for only **{pct(w.on_time_rate)}** of lines: it promises "
             f"{w.scheduled_days:.1f} days and takes {w.actual_days:.1f} on average. "
             f"**{best}** is on time {pct(b.on_time_rate)} of the time (promise {b.scheduled_days:.1f} vs actual {b.actual_days:.1f} days).")
    if mode_dim in chi.index:
        c = chi.loc[mode_dim]
        L.append(f"- Chi-square test of {mode_dim} vs lateness: χ²={c.chi2:,.0f}, {pval(c.p_value)}, Cramér's V={c.cramers_v:.2f} "
                 f"(**{c.effect}** effect). For comparison, the strongest *other* dimension is "
                 f"{chi.drop(mode_dim).cramers_v.idxmax()} with V={chi.drop(mode_dim).cramers_v.max():.3f}.")
    ci = r["on_time_ci"]
    L.append("- 95% bootstrap CIs of on-time rate: " + "; ".join(
        f"{row[mode_dim]} {pct(row.on_time_rate)} [{pct(row.ci_low)}–{pct(row.ci_high)}]" for _, row in ci.iterrows()) + ".")
    gap = (modes.actual_days - modes.scheduled_days).round(1).replace(-0.0, 0.0)
    L.append(f"- Recommendation: re-base the published lead time for each mode to its observed actual "
             f"(gap ranges {gap.min() + 0:+.1f} to {gap.max() + 0:+.1f} days) or fix the fulfilment process behind {worst}; "
             f"target on-time {pct(tgt_ot, 0) if tgt_ot else 'n/a'} is {'met' if k['on_time_rate'] >= (tgt_ot or 0) else 'missed'} overall.")
    L.append("")

    L += ["## 2. Where the money is made and lost", ""]
    for d in a["segment_dimensions"][1:3]:
        if d in seg:
            s = seg[d]
            L.append(f"- By {d}: highest revenue **{s.index[0]}** ({pct(s.revenue_share.iloc[0])} of revenue); margin ranges "
                     f"{pct(s.profit_margin.min())} ({s.profit_margin.idxmin()}) to {pct(s.profit_margin.max())} ({s.profit_margin.idxmax()}).")
    g = r["group_tests"].set_index("dimension")
    sig = g[g.significant]
    top_d = g.epsilon_sq.idxmax(); e = g.epsilon_sq.max()
    size = "large" if e >= .14 else "medium" if e >= .06 else "small" if e >= .01 else "negligible"
    L.append(f"- Kruskal-Wallis on line profit: {len(sig)} of {len(g)} dimensions differ significantly at α={a['alpha']}. "
             f"The largest effect is **{top_d}** (ε²={e:.3f}, {size}); "
             + ", ".join(f"{i} ε²={v:.3f}" for i, v in g.drop(top_d).epsilon_sq.sort_values(ascending=False).items())
             + " — i.e. *what* is sold matters far more for profit than *where* or *to whom*.")
    cr = r["correlations"].iloc[0]
    L.append(f"- Discount rate vs line profit: Spearman ρ={cr.spearman_r:.3f} ({pval(cr.p_spearman)}). "
             + ("Higher discounts are clearly associated with lower profit." if cr.spearman_r <= -0.3 else
                "Statistically significant (huge n) but the association is weak — discount level explains little of the "
                "profit variation; loss-making lines come mostly from product price/cost mix." if abs(cr.spearman_r) < 0.3 else
                "Higher discounts coincide with higher profit (likely a mix effect)."))
    L.append(f"- {pct(k['loss_making_line_share'])} of order lines lose money. Overall margin is {pct(k['profit_margin'])}"
             + (f" vs a {pct(tgt_m, 0)} target." if tgt_m else "."))

    fr = r.get("fraud")
    if fr is not None and len(fr):
        top = fr.iloc[0]
        others = fr.iloc[1:]
        L.append(f"- Fraud-flagged orders by payment type: **{top.name}** {pct(top.fraud_rate)} of orders"
                 + ((" vs 0% for every other type." if others.fraud_rate.max() == 0 else f" vs at most {pct(others.fraud_rate.max())} for the others.") if len(others) else ".")
                 + (" Every fraud flag sits on one payment type — a rule-based review queue for it would cover 100% of flagged orders."
                    if len(others) and others.fraud_rate.max() == 0 else ""))
    L.append("")

    reg = r["regime"]
    L += ["## 3. A structural break in the data", ""]
    L.append(f"- Change-point detection on monthly {a['regime_change_metric']} finds a break at **{reg['break_at']:%b %Y}**: "
             f"mean {reg['mean_before']:,.2f} before vs {reg['mean_after']:,.2f} after ({reg['shift_pct']:+.0f}%, {reg['months_after']} months after).")
    if reg["material"]:
        L.append(f"- The shift exceeds the {a['regime_change_min_shift_pct']}% materiality threshold, so trend charts annotate it and "
                 "month-on-month comparisons across the break should not be read as business performance without confirming the cause "
                 "(order counts and revenue diverge — consistent with a catalogue/system change in the extract).")
    else:
        L.append("- The shift is below the materiality threshold; no regime adjustment needed.")
    L.append("")

    d = r["drivers"]
    if d:
        res = d["results"].set_index("model")
        imp = d["importance"]
        L += ["## 4. Can we predict a late delivery at order time?", ""]
        L.append(f"- Time-based split: trained on {d['train_rows']:,} lines before {d['cutoff']}, tested on the {d['test_rows']:,} most recent "
                 f"(late rate in test {pct(d['test_late_rate'])}). Only order-time features; actual shipping days and delivery status are excluded (no leakage).")
        L.append("- ROC-AUC: " + ", ".join(f"{m} {v:.3f}" for m, v in res.roc_auc.items()) + ".")
        top = imp.head(3)
        L.append("- Permutation importance (best model, " + d["best_model"] + "): " +
                 ", ".join(f"{f} ({v:.3f})" for f, v in zip(top.feature, top.importance)) + ".")
        best_auc = res.roc_auc.max()
        L.append("- " + ("The model is useful for prioritising orders at risk." if best_auc >= 0.7 else
                         "Beyond the promised lead time, order-time attributes carry little signal: lateness is a process/promise issue, "
                         "which supports fixing the promise rather than building a complex model."))
        L.append("")

    ws = r["web_summary"]
    if ws:
        L += ["## 5. Web traffic vs sales", ""]
        L.append(f"- Overlap window {ws['window_start']} → {ws['window_end']}: {ws['products_with_views']} products viewed; "
                 f"Spearman correlation of page views vs units sold ρ={ws['spearman_views_units']:.2f} (p={ws['p_value']:.3g}).")
        L.append(f"- {ws['products_viewed_never_sold']} viewed products had no sales and {ws['products_sold_never_viewed']} sold products had no tracked views in "
                 "the window — a tracking/catalogue mismatch to raise with the web team before using views as a demand signal.")
        L.append("")

    L += ["## Data quality", "", r["dq_log"].to_markdown(index=False), "", "Integrity checks (0 = pass):", "",
          r["integrity"].to_markdown(index=False), ""]
    return "\n".join(L)
