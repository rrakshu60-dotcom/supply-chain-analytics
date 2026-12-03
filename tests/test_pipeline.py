"""Tests run on a real committed sample of the Kaggle extract (data/sample) — no synthetic business data.
They prove the pipeline is driven by config: renamed columns, new date formats and different status codes
need only config edits."""
import json
import shutil
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from src import config, ingest, pipeline, regime, sql_runner

ROOT = Path(__file__).resolve().parents[1]
ORDERS = ROOT / "data/sample/orders_sample.csv"
LOGS = ROOT / "data/sample/web_logs_sample.csv"


def make_config(tmp_path, edit_settings=None, edit_map=None):
    shutil.copytree(ROOT / "config", tmp_path / "config")
    s = json.loads((tmp_path / "config/settings.json").read_text())
    if edit_settings:
        edit_settings(s)
    s["analysis"]["min_group_size"] = 30
    (tmp_path / "config/settings.json").write_text(json.dumps(s))
    if edit_map:
        m = pd.read_csv(tmp_path / "config/column_map.csv", dtype=str, keep_default_na=False)
        edit_map(m).to_csv(tmp_path / "config/column_map.csv", index=False)
    return config.load(tmp_path / "config", tmp_path)


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("base")
    cfg = make_config(tmp)
    return cfg, pipeline.run(cfg, ORDERS, LOGS, quiet=True)


def test_integrity_checks_pass(base):
    _, r = base
    assert (r["integrity"].failing == 0).all(), r["integrity"]


def test_derived_late_flag_reproduces_vendor_flag(base):
    _, r = base
    row = r["dq_log"][r["dq_log"].rule.str.startswith("derived is_late")]
    assert int(row.rows_affected.iloc[0]) == 0


def test_pii_dropped(base):
    _, r = base
    assert not {"customer_email", "customer_password", "customer_fname"} & set(r["orders"].columns)


def test_sql_matches_pandas(base):
    cfg, r = base
    pipeline.save(r, cfg)
    res = sql_runner.run(cfg, quiet=True)
    k = res["01_kpi_overview"].iloc[0]
    assert k.orders == r["kpis"]["orders"]
    assert k.revenue == pytest.approx(r["kpis"]["revenue"], abs=0.01)
    assert k.on_time_rate_lines == pytest.approx(r["kpis"]["on_time_rate"], abs=1e-4)
    with sqlite3.connect(cfg.processed / "supply_chain.db") as con:
        assert con.execute("select count(*) from order_items").fetchone()[0] == len(r["orders"])


def test_renamed_and_reordered_columns_only_need_column_map(tmp_path, base):
    _, r0 = base
    raw = pd.read_csv(ORDERS, encoding="latin-1", dtype=str, keep_default_na=False)
    ren = {"Sales": "Gross Sales", "Shipping Mode": "Ship Mode", "order date (DateOrders)": "OrderDate"}
    raw = raw.rename(columns=ren)[list(reversed(raw.rename(columns=ren).columns))]
    p = tmp_path / "renamed.csv"; raw.to_csv(p, index=False, encoding="latin-1")

    def edit(m):
        m.loc[m.source_column.isin(ren), "source_column"] = m.source_column.map(ren)
        return m
    cfg = make_config(tmp_path, edit_map=edit)
    r = pipeline.run(cfg, p, LOGS, fit_model=False, quiet=True)
    assert r["kpis"]["revenue"] == pytest.approx(r0["kpis"]["revenue"])
    assert r["kpis"]["on_time_rate"] == pytest.approx(r0["kpis"]["on_time_rate"])


def test_missing_required_column_fails_clearly(tmp_path):
    raw = pd.read_csv(ORDERS, encoding="latin-1", dtype=str, keep_default_na=False).drop(columns=["Order Id"])
    p = tmp_path / "bad.csv"; raw.to_csv(p, index=False, encoding="latin-1")
    cfg = make_config(tmp_path)
    with pytest.raises(ingest.SchemaError, match="order_id"):
        pipeline.run(cfg, p, LOGS, fit_model=False, quiet=True)


def test_new_date_format_fixed_by_config(tmp_path, base):
    _, r0 = base
    raw = pd.read_csv(ORDERS, encoding="latin-1", dtype=str, keep_default_na=False)
    col = "order date (DateOrders)"
    raw[col] = pd.to_datetime(raw[col], format="%m/%d/%Y %H:%M").dt.strftime("%d.%m.%Y %H:%M")
    p = tmp_path / "dates.csv"; raw.to_csv(p, index=False, encoding="latin-1")
    cfg = make_config(tmp_path)
    with pytest.raises(ValueError, match="unparseable"):
        pipeline.run(cfg, p, LOGS, fit_model=False, quiet=True)
    cfg2 = make_config(tmp_path / "b", edit_settings=lambda s: s["date_formats"]["order_date"].insert(0, "%d.%m.%Y %H:%M"))
    r = pipeline.run(cfg2, p, LOGS, fit_model=False, quiet=True)
    assert r["kpis"]["first_order"] == r0["kpis"]["first_order"]


def test_excluded_statuses_come_from_config(tmp_path, base):
    _, r0 = base
    cfg = make_config(tmp_path, edit_settings=lambda s: s.update(excluded_order_statuses=[]))
    r = pipeline.run(cfg, ORDERS, LOGS, fit_model=False, quiet=True)
    assert r["orders"].is_excluded_status.sum() == 0 < r0["orders"].is_excluded_status.sum()


def test_sql_placeholders_rendered_and_validated():
    assert sql_runner.render("x = '{{a}}'", {"a": "Z"}) == "x = 'Z'"
    with pytest.raises(KeyError):
        sql_runner.render("{{missing}}", {})


def test_change_point_detects_step():
    s = pd.Series([10.0] * 12 + [5.0] * 6, index=pd.period_range("2020-01", periods=18, freq="M"))
    res = regime.detect_change_point(s)
    assert str(res["break_at"]) == "2021-01" and res["shift_pct"] == pytest.approx(-50)


def test_model_has_no_leakage_features():
    a = config.load().a
    feats = set(a["model_features_categorical"] + a["model_features_numeric"])
    assert not feats & {"actual_days", "days_late", "delivery_status", "late_delivery_risk", "is_on_time", "shipping_date"}


def test_excel_is_formula_driven(base):
    from openpyxl import load_workbook
    from src import excel_report
    cfg, r = base
    out = excel_report.build(r, cfg)
    ws = load_workbook(out)["Dashboard"]
    assert str(ws["B8"].value).startswith("=SUMIFS(")
    assert str(ws["B13"].value).startswith("=IFERROR(1-")
