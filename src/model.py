"""LOAD: normalise the flat extract into relational tables (3NF-ish) in SQLite for SQL analysis."""
from __future__ import annotations

import sqlite3

import pandas as pd

from .config import Config

CUSTOMER_COLS = ["customer_id", "customer_segment", "customer_city", "customer_state", "customer_country"]
PRODUCT_COLS = ["product_id", "product_name", "category_id", "category_name", "department_name", "product_price"]
ORDER_COLS = ["order_id", "customer_id", "order_date", "shipping_date", "order_status", "payment_type", "shipping_mode",
              "market", "order_region", "order_country", "order_city", "scheduled_days", "actual_days", "days_late",
              "is_late", "delivery_status", "is_excluded_status"]
ITEM_COLS = ["order_item_id", "order_id", "product_id", "order_item_quantity", "order_item_product_price",
             "order_item_discount", "order_item_discount_rate", "sales", "order_item_total", "order_profit"]


def build_tables(orders: pd.DataFrame, logs: pd.DataFrame) -> dict[str, pd.DataFrame]:
    def pick(cols):
        return [c for c in cols if c in orders]
    t = {
        "customers": orders[pick(CUSTOMER_COLS)].drop_duplicates("customer_id"),
        "products": orders[pick(PRODUCT_COLS)].drop_duplicates("product_id"),
        "orders": orders[pick(ORDER_COLS)].drop_duplicates("order_id"),
        "order_items": orders[pick(ITEM_COLS)],
        "web_hits": logs[["log_timestamp", "product_name", "product_name_matched", "category_name", "department_name", "ip_token"]],
    }
    return t


def validate(t: dict[str, pd.DataFrame], orders: pd.DataFrame) -> pd.DataFrame:
    checks = [
        ("order_items rows = cleaned order lines", len(t["order_items"]) - len(orders)),
        ("order_id unique in orders", t["orders"].order_id.duplicated().sum()),
        ("order-level attributes constant within an order",
         len(orders.drop_duplicates(["order_id", "order_date", "shipping_mode", "customer_id"])) - len(t["orders"])),
        ("every item has an order", (~t["order_items"].order_id.isin(t["orders"].order_id)).sum()),
        ("every item has a product", (~t["order_items"].product_id.isin(t["products"].product_id)).sum()),
        ("every order has a customer", (~t["orders"].customer_id.isin(t["customers"].customer_id)).sum()),
        ("sales reconcile (items vs flat file)", round(abs(t["order_items"].sales.sum() - orders.sales.sum()), 2)),
    ]
    return pd.DataFrame(checks, columns=["check", "failing"])


def to_sqlite(t: dict[str, pd.DataFrame], cfg: Config) -> None:
    cfg.processed.mkdir(parents=True, exist_ok=True)
    db = cfg.processed / "supply_chain.db"
    if db.exists():
        db.unlink()
    with sqlite3.connect(db) as con:
        for name, df in t.items():
            d = df.copy()
            for c in d.select_dtypes("datetime").columns:
                d[c] = d[c].dt.strftime("%Y-%m-%d %H:%M:%S")
            d.to_sql(name, con, index=False)
        con.executescript("""
            CREATE INDEX ix_items_order ON order_items(order_id);
            CREATE INDEX ix_items_product ON order_items(product_id);
            CREATE INDEX ix_orders_date ON orders(order_date);
        """)
