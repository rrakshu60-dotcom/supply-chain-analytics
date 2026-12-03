"""Joins web-traffic logs (product page views) to sales over the period where both sources overlap."""
from __future__ import annotations

import pandas as pd
from scipy import stats


def overlap_window(orders: pd.DataFrame, logs: pd.DataFrame):
    return max(orders.order_date.min(), logs.log_timestamp.min()), min(orders.order_date.max(), logs.log_timestamp.max())


def views_vs_sales(orders: pd.DataFrame, logs: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    start, end = overlap_window(orders, logs)
    o = orders[(orders.order_date >= start) & (orders.order_date <= end)]
    lg = logs[(logs.log_timestamp >= start) & (logs.log_timestamp <= end) & logs.product_name_matched.notna()]
    v = lg.groupby("product_name_matched").size().rename("page_views")
    s = o.groupby("product_name").agg(units=("order_item_quantity", "sum"), revenue=("sales", "sum"),
                                      orders=("order_id", "nunique"))
    j = s.join(v, how="outer").fillna(0)
    j["orders_per_1000_views"] = (j.orders / j.page_views.where(j.page_views > 0)) * 1000
    both = j[(j.page_views > 0) & (j.units > 0)]
    r, p = stats.spearmanr(both.page_views, both.units) if len(both) > 2 else (float("nan"), float("nan"))
    return j.sort_values("page_views", ascending=False), {
        "window_start": str(start.date()), "window_end": str(end.date()), "products_with_views": int((j.page_views > 0).sum()),
        "products_viewed_never_sold": int(((j.page_views > 0) & (j.units == 0)).sum()),
        "products_sold_never_viewed": int(((j.page_views == 0) & (j.units > 0)).sum()),
        "spearman_views_units": r, "p_value": p}
