"""Static figures for the README/report (validated palette; one axis per chart; zero baselines for bars)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mt  # noqa: E402
import numpy as np  # noqa: E402

from .config import Config  # noqa: E402

CAT = ["#257de0", "#f47230", "#00b894", "#f2a600"]
TEXT, MUTED, GRID, GREY, CRIT = "#191919", "#666666", "#e7e7e7", "#c4c4c4", "#dc3c3d"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "axes.titleweight": "bold",
                     "axes.titlecolor": TEXT, "axes.titlesize": 12, "axes.titlelocation": "left", "figure.dpi": 110})


def _save(fig, path):
    fig.tight_layout(); fig.savefig(path, dpi=150, facecolor="white"); plt.close(fig)


def build(r: dict, cfg: Config) -> list[str]:
    out = cfg.reports / "figures"; out.mkdir(parents=True, exist_ok=True)
    a = cfg.a; paths = []
    mode_dim = a["segment_dimensions"][0]
    m = r["segments"][mode_dim].sort_values("on_time_rate")

    # 1. promise vs actual days per mode (dumbbell) — the key finding
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    y = np.arange(len(m))
    ax.hlines(y, m.scheduled_days, m.actual_days, color=GREY, lw=2)
    ax.scatter(m.scheduled_days, y, s=70, color=CAT[0], zorder=3, label="Promised (scheduled) days")
    ax.scatter(m.actual_days, y, s=70, color=CAT[1], zorder=3, label="Actual days")
    for i, (_, row) in enumerate(m.iterrows()):
        ax.text(max(row.scheduled_days, row.actual_days) + 0.12, i, f"on time {row.on_time_rate:.0%}", va="center", color=TEXT, fontsize=9)
    ax.set_yticks(y, m.index); ax.set_xlim(0, max(m.actual_days.max(), m.scheduled_days.max()) + 1.3)
    ax.set_xlabel("Shipping days (mean)"); ax.grid(axis="x", color=GRID); ax.legend(frameon=False, loc="lower right", fontsize=8)
    ax.set_title(f"Lateness comes from the promise: {m.index[0]} promises {m.scheduled_days.iloc[0]:.0f} day(s), delivers in {m.actual_days.iloc[0]:.0f}")
    p = out / "01_promise_vs_actual.png"; _save(fig, p); paths.append(p)

    # 2. monthly AOV with change point
    mon = r["monthly"]; reg = r["regime"]; metric = a["regime_change_metric"]
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    ax.plot(mon.index, mon[metric], color=CAT[0], lw=2)
    ax.axvline(reg["break_at"], color=CRIT, lw=1.2, ls="--")
    ax.text(reg["break_at"], mon[metric].max(), f"  break {reg['break_at']:%b %Y} ({reg['shift_pct']:+.0f}%)", color=CRIT, va="top", fontsize=9)
    ax.set_ylim(0, mon[metric].max() * 1.1); ax.grid(axis="y", color=GRID)
    ax.set_ylabel(metric.replace("_", " ")); ax.set_title(f"Automatic change-point detection on monthly {metric.replace('_', ' ')}")
    p = out / "02_regime_change.png"; _save(fig, p); paths.append(p)

    # 3. late-rate heatmap rows x mode (single-hue sequential)
    rows = cfg.settings["excel"]["pivot_rows"]
    live = r["orders"][r["orders"].is_excluded_status == 0]
    piv = live.pivot_table(index=rows, columns=mode_dim, values="is_late", aggfunc="mean")[m.index[::-1]]
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    im = ax.imshow(piv.values, cmap="Reds", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(piv.shape[1]), piv.columns); ax.set_yticks(range(piv.shape[0]), piv.index)
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            v = piv.values[i, j]
            ax.text(j, i, f"{v:.0%}", ha="center", va="center", color="white" if v > .6 else TEXT, fontsize=9)
    ax.spines[:].set_visible(False); fig.colorbar(im, ax=ax, format=mt.PercentFormatter(1), shrink=.8)
    ax.set_title(f"Late rate by {rows} × {mode_dim}: the mode matters, the {rows} barely does")
    p = out / "03_late_heatmap.png"; _save(fig, p); paths.append(p)

    # 4. model importance
    if r["drivers"]:
        imp = r["drivers"]["importance"].head(8).iloc[::-1]
        fig, ax = plt.subplots(figsize=(7.5, 3.4))
        cols = [CAT[0] if i == len(imp) - 1 else GREY for i in range(len(imp))]
        ax.barh(imp.feature, imp.importance, xerr=imp["std"], color=cols, error_kw={"ecolor": MUTED, "lw": 1})
        ax.axvline(0, color=MUTED, lw=.8); ax.grid(axis="x", color=GRID)
        auc = r["drivers"]["results"].roc_auc.max()
        ax.set_xlabel("Drop in test ROC-AUC when the feature is shuffled")
        ax.set_title(f"What predicts a late delivery at order time? (best AUC {auc:.2f})")
        p = out / "04_model_importance.png"; _save(fig, p); paths.append(p)

    # 5. revenue & margin by market (two charts, not a dual axis)
    mk = r["segments"][rows].sort_values("revenue")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.2), sharey=True)
    a1.barh(mk.index, mk.revenue / 1e6, color=CAT[0]); a1.set_xlabel("Revenue (millions)"); a1.set_title(f"Revenue by {rows}")
    a2.barh(mk.index, mk.profit_margin, color=CAT[2]); a2.xaxis.set_major_formatter(mt.PercentFormatter(1, 0))
    a2.set_xlabel("Profit margin"); a2.set_title("Profit margin")
    for ax_ in (a1, a2):
        ax_.grid(axis="x", color=GRID)
    p = out / "05_market_revenue_margin.png"; _save(fig, p); paths.append(p)

    # 6. web views vs units
    wv = r["web_products"]
    if len(wv):
        both = wv[(wv.page_views > 0) & (wv.units > 0)]
        fig, ax = plt.subplots(figsize=(7.5, 3.6))
        ax.scatter(wv.page_views, wv.units, s=18, color=GREY, label="all products")
        ax.scatter(both.page_views, both.units, s=22, color=CAT[0], label="viewed and sold")
        ax.set_xscale("symlog"); ax.set_yscale("symlog"); ax.grid(color=GRID)
        ax.set_xlabel("Page views (log)"); ax.set_ylabel("Units sold (log)"); ax.legend(frameon=False, fontsize=8)
        ws = r["web_summary"]
        ax.set_title(f"Page views vs units sold, {ws['window_start']} → {ws['window_end']} (ρ={ws['spearman_views_units']:.2f})")
        p = out / "06_views_vs_units.png"; _save(fig, p); paths.append(p)
    return [str(p) for p in paths]
