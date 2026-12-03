"""KPI definitions (single source of truth). Delivery KPIs exclude cancelled/fraud orders (config)."""
from __future__ import annotations

import pandas as pd

KPI_DICTIONARY = pd.DataFrame([
    ("on_time_rate", "Order lines delivered within scheduled days ÷ lines (excl. excluded statuses)", "higher"),
    ("avg_days_late", "Mean(actual − scheduled shipping days), excl. excluded statuses", "lower"),
    ("revenue", "Σ sales", "higher"),
    ("profit", "Σ order item profit", "higher"),
    ("profit_margin", "profit ÷ revenue", "higher"),
    ("avg_order_value", "revenue ÷ distinct orders", "higher"),
    ("items_per_order", "order lines ÷ distinct orders", "—"),
    ("avg_discount_rate", "mean discount rate per line", "lower"),
    ("loss_making_line_share", "share of lines with negative profit", "lower"),
    ("excluded_order_share", "distinct orders cancelled/suspected fraud ÷ orders", "lower"),
], columns=["kpi", "definition", "better"])


def kpis(df: pd.DataFrame) -> dict:
    d = df[df.is_excluded_status == 0]
    orders = df.order_id.nunique()
    return {
        "order_lines": len(df), "orders": orders, "customers": df.customer_id.nunique(), "products": df.product_id.nunique(),
        "revenue": df.sales.sum(), "profit": df.order_profit.sum(),
        "profit_margin": df.order_profit.sum() / df.sales.sum(),
        "avg_order_value": df.sales.sum() / orders, "items_per_order": len(df) / orders,
        "avg_discount_rate": df.order_item_discount_rate.mean(),
        "loss_making_line_share": (df.order_profit < 0).mean(),
        "on_time_rate": d.is_on_time.mean(), "avg_days_late": d.days_late.mean(),
        "excluded_order_share": df.loc[df.is_excluded_status == 1, "order_id"].nunique() / orders,
        "first_order": df.order_date.min(), "last_order": df.order_date.max(),
    }


def by(df: pd.DataFrame, dim: str, min_n: int = 0) -> pd.DataFrame:
    d = df[df.is_excluded_status == 0]
    g = d.groupby(dim, observed=True).agg(lines=("order_item_id", "count"), orders=("order_id", "nunique"),
                                          revenue=("sales", "sum"), profit=("order_profit", "sum"),
                                          on_time_rate=("is_on_time", "mean"), avg_days_late=("days_late", "mean"),
                                          scheduled_days=("scheduled_days", "mean"), actual_days=("actual_days", "mean"))
    g["profit_margin"] = g.profit / g.revenue
    g["revenue_share"] = g.revenue / g.revenue.sum()
    return g[g.lines >= min_n].sort_values("revenue", ascending=False)


def monthly(df: pd.DataFrame) -> pd.DataFrame:
    m = df.groupby("order_month").agg(revenue=("sales", "sum"), orders=("order_id", "nunique"),
                                      lines=("order_item_id", "count"), profit=("order_profit", "sum"),
                                      on_time_rate=("is_on_time", "mean"))
    m["avg_order_value"] = m.revenue / m.orders
    m["profit_margin"] = m.profit / m.revenue
    m["on_time_rolling_3m"] = m.on_time_rate.rolling(3).mean()
    return m
