"""Runs every '-- name:' query in sql/analysis_queries.sql against the SQLite model and saves CSVs."""
from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

from . import config


def split_queries(text: str) -> dict[str, str]:
    parts = re.split(r"^-- name:\s*(\S+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def render(sql: str, settings: dict) -> str:
    def sub(m):
        key = m.group(1)
        if key not in settings or not isinstance(settings[key], (str, int, float)):
            raise KeyError(f"SQL placeholder {{{{{key}}}}} has no scalar value in settings.json")
        return str(settings[key]).replace("'", "''")
    return re.sub(r"\{\{(\w+)\}\}", sub, sql)


def run(cfg=None, quiet=False) -> dict[str, pd.DataFrame]:
    cfg = cfg or config.load()
    out = cfg.reports / "sql"; out.mkdir(parents=True, exist_ok=True)
    qs = split_queries(render((Path(__file__).resolve().parents[1] / "sql" / "analysis_queries.sql").read_text(), cfg.settings))
    res = {}
    with sqlite3.connect(cfg.processed / "supply_chain.db") as con:
        for name, q in qs.items():
            res[name] = pd.read_sql_query(q, con)
            res[name].to_csv(out / f"{name}.csv", index=False)
            if not quiet:
                print(f"\n== {name} ({len(res[name])} rows)\n{res[name].head(12).to_string(index=False)}")
    return res


if __name__ == "__main__":
    run(quiet="-q" in sys.argv)
