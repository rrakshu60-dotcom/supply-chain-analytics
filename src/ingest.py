"""EXTRACT: read each source, map source -> logical column names, validate. Generic for any source in config."""
from __future__ import annotations

import pandas as pd

from .config import Config


class SchemaError(ValueError):
    pass


def read_source(cfg: Config, source: str, path=None) -> pd.DataFrame:
    enc = cfg.settings["source"]["files"][source].get("encoding", "utf-8")
    return pd.read_csv(path or cfg.raw_file(source), encoding=enc, dtype=str, keep_default_na=False, low_memory=False)


def map_columns(raw: pd.DataFrame, cfg: Config, source: str) -> pd.DataFrame:
    m = cfg.column_map[cfg.column_map.source == source]
    stripped = {c.strip(): c for c in raw.columns}            # tolerate stray spaces in headers
    missing = m[m.required & ~m.source_column.isin(stripped)]
    if len(missing):
        raise SchemaError(f"[{source}] required columns missing: "
                          + ", ".join(f"{r.logical_name} ('{r.source_column}')" for r in missing.itertuples())
                          + " — update config/column_map.csv")
    present = m[m.source_column.isin(stripped)]
    df = raw[[stripped[c] for c in present.source_column]].copy()
    df.columns = present.logical_name.tolist()
    for c in m.logical_name[~m.source_column.isin(stripped)]:
        df[c] = pd.NA
    return df


def load_dictionary(cfg: Config) -> pd.DataFrame:
    """The vendor's data dictionary: 'FIELD : description' -> tidy table (used to document columns)."""
    d = read_source(cfg, "dictionary")
    d.columns = ["field", "description"]
    d["field"] = d.field.str.strip()
    d["description"] = d.description.str.replace(r"^\s*:\s*", "", regex=True).str.strip()
    return d
