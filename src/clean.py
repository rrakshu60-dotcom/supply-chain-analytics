"""TRANSFORM: wrangling rules applied generically from config; every rule is logged."""
from __future__ import annotations

import pandas as pd

from .config import Config


class DQLog(list):
    def add(self, source, rule, rows, action):
        self.append({"source": source, "rule": rule, "rows_affected": int(rows), "action": action})

    def frame(self):
        return pd.DataFrame(self)


def parse_dates(s: pd.Series, formats: list[str]) -> pd.Series:
    s = s.astype("string").str.strip()
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    for f in formats:
        todo = out.isna() & s.notna() & s.ne("")
        if not todo.any():
            break
        out.loc[todo] = pd.to_datetime(s[todo], format=f, errors="coerce")
    return out


def standardise(df: pd.DataFrame, cfg: Config, source: str, log: DQLog) -> pd.DataFrame:
    df = df.copy()
    for c in cfg.cols(source, "text"):
        if df[c].notna().any():
            before = df[c].copy()
            df[c] = df[c].astype("string").str.strip().replace("", pd.NA)
            n = int(((before != df[c]) & before.notna() & df[c].notna()).sum())
            if n:
                log.add(source, f"trim {c}", n, "leading/trailing spaces removed")
    for c in cfg.cols(source, "number"):
        num = pd.to_numeric(df[c], errors="coerce")
        bad = df[c].notna() & df[c].astype("string").ne("") & num.isna()
        if bad.any():
            log.add(source, f"number {c}", bad.sum(), "unparseable -> null")
        df[c] = num
    for c in cfg.cols(source, "date"):
        parsed = parse_dates(df[c], cfg.settings["date_formats"].get(c, ["%Y-%m-%d"]))
        bad = df[c].notna() & parsed.isna()
        req = cfg.column_map.query("source == @source and logical_name == @c").required.iloc[0]
        if req and bad.mean() > 0.01:
            raise ValueError(f"[{source}] {c}: {bad.mean():.1%} of dates unparseable with "
                             f"{cfg.settings['date_formats'].get(c)} — add the format to settings.json")
        if bad.any():
            log.add(source, f"date {c}", bad.sum(), "unparseable -> null")
        df[c] = parsed
    return df


def clean_orders(raw: pd.DataFrame, cfg: Config, log: DQLog) -> pd.DataFrame:
    df = standardise(raw, cfg, "orders", log)
    pii = [c for c in cfg.settings.get("drop_columns_pii", []) if c in df]
    df = df.drop(columns=pii)
    log.add("orders", "PII columns", len(pii), f"dropped: {', '.join(pii)}")
    key = cfg.settings["keys"]["order_line"]
    n = df.duplicated().sum(); df = df.drop_duplicates()
    log.add("orders", "exact duplicate lines", n, "dropped")
    n = df[key].duplicated().sum()
    if n:
        df = df.drop_duplicates(key); log.add("orders", f"duplicate {key}", n, "kept first")
    # derived fields
    df["days_late"] = df["actual_days"] - df["scheduled_days"]
    df["is_late"] = (df["days_late"] > 0).astype(int)
    df["is_on_time"] = 1 - df["is_late"]
    df["order_month"] = df["order_date"].dt.to_period("M").dt.to_timestamp()
    df["order_weekday"] = df["order_date"].dt.dayofweek
    df["order_hour"] = df["order_date"].dt.hour
    excluded = cfg.settings.get("excluded_order_statuses", [])
    df["is_excluded_status"] = df["order_status"].isin(excluded).astype(int)
    log.add("orders", "excluded order statuses", df.is_excluded_status.sum(),
            f"flagged ({', '.join(excluded)}); excluded from delivery KPIs, kept for fraud/cancellation KPIs")
    # consistency check against the vendor's own late flag (if present)
    if df["late_delivery_risk"].notna().any():
        live = df.is_excluded_status == 0
        mism = (df.loc[live, "late_delivery_risk"].fillna(-1) != df.loc[live, "is_late"]).sum()
        log.add("orders", "derived is_late vs vendor late_delivery_risk (non-excluded lines)", mism,
                "mismatches (0 = vendor flag reproduced from shipping days)")
    return df


def clean_web_logs(raw: pd.DataFrame, cfg: Config, log: DQLog, product_names: pd.Series) -> pd.DataFrame:
    df = standardise(raw, cfg, "web_logs", log)
    n = df.duplicated().sum(); df = df.drop_duplicates()
    log.add("web_logs", "exact duplicate hits", n, "dropped")
    # match log product names to the order system's product master (case/space-insensitive)
    norm = lambda s: s.astype("string").str.lower().str.replace(r"\s+", " ", regex=True).str.strip()  # noqa: E731
    master = pd.Series(product_names.unique())
    lookup = dict(zip(norm(master), master))
    df["product_name_matched"] = norm(df["product_name"]).map(lookup)
    unmatched = df["product_name_matched"].isna()
    log.add("web_logs", "product not in order product master", unmatched.sum(),
            f"{df.loc[unmatched, 'product_name'].nunique()} distinct names kept as unmatched")
    df["log_month"] = df["log_timestamp"].dt.to_period("M").dt.to_timestamp()
    return df
