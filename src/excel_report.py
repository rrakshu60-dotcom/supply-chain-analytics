"""Builds a formula-driven Excel workbook (reports/supply_chain_kpis.xlsx).

All dashboard numbers are LIVE formulas (SUMIFS / COUNTIFS / INDEX-MATCH / RANK) over the 'Fact' sheet, so the
workbook recalculates when a reader changes the Market / Mode drop-downs or pastes in a refreshed extract.
Dimensions and top-N come from config (settings.json → excel), not from the code."""
from __future__ import annotations

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

from .config import Config

BLUE, TEXT, MUTED, GRID = "257DE0", "191919", "666666", "E7E7E7"
GOOD, BAD = "C9F0CF", "F8D0D0"
HDR = PatternFill("solid", fgColor=BLUE)
THIN = Border(bottom=Side(style="thin", color=GRID))


def _fact(orders: pd.DataFrame, rows: str, cols: str) -> pd.DataFrame:
    """Additive aggregate at month x rows-dim x cols-dim x segment grain (orders are order-level attributes, so
    distinct-order counts stay additive at this grain)."""
    d = orders.copy()
    d["live"] = 1 - d.is_excluded_status
    d["late_live"] = d.is_late * d.live
    seg = "customer_segment"
    g = d.groupby(["order_month", rows, cols, seg], observed=True).agg(
        orders=("order_id", "nunique"), lines=("order_item_id", "count"), live_lines=("live", "sum"),
        late_lines=("late_live", "sum"), units=("order_item_quantity", "sum"), revenue=("sales", "sum"),
        discount=("order_item_discount", "sum"), profit=("order_profit", "sum")).reset_index()
    g["order_month"] = g.order_month.dt.date
    return g


def _write_df(ws, df: pd.DataFrame, r0=1, c0=1, table_name=None, num_formats=None):
    for j, c in enumerate(df.columns):
        cell = ws.cell(r0, c0 + j, c); cell.font = Font(bold=True, color="FFFFFF"); cell.fill = HDR
    for i, row in enumerate(df.itertuples(index=False), start=1):
        for j, v in enumerate(row):
            ws.cell(r0 + i, c0 + j, None if pd.isna(v) else (v.item() if hasattr(v, "item") else v))
    if num_formats:
        for col, fmt in num_formats.items():
            j = list(df.columns).index(col)
            for i in range(1, len(df) + 1):
                ws.cell(r0 + i, c0 + j).number_format = fmt
    if table_name:
        ref = f"{get_column_letter(c0)}{r0}:{get_column_letter(c0 + len(df.columns) - 1)}{r0 + len(df)}"
        t = Table(displayName=table_name, ref=ref)
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
        ws.add_table(t)
    for j, c in enumerate(df.columns):
        ws.column_dimensions[get_column_letter(c0 + j)].width = max(10, min(40, len(str(c)) + 4))


def build(r: dict, cfg: Config) -> str:
    ex = cfg.settings["excel"]
    rows, cols, top_n = ex["pivot_rows"], ex["pivot_columns"], int(ex["top_n_products"])
    orders = r["orders"]
    fact = _fact(orders, rows, cols)
    n = len(fact) + 1                                   # last data row on Fact
    C = {c: get_column_letter(i + 1) for i, c in enumerate(fact.columns)}
    rng = lambda c: f"Fact!${C[c]}$2:${C[c]}${n}"        # noqa: E731

    wb = Workbook()
    dash = wb.active; dash.title = "Dashboard"
    wsf = wb.create_sheet("Fact"); _write_df(wsf, fact, table_name="Fact",
                                             num_formats={"revenue": "#,##0", "profit": "#,##0", "discount": "#,##0", "order_month": "yyyy-mm"})
    lists = wb.create_sheet("Lists")
    row_vals = ["(All)"] + sorted(fact[rows].dropna().unique().tolist())
    col_vals = ["(All)"] + sorted(fact[cols].dropna().unique().tolist())
    for i, v in enumerate(row_vals, 1): lists.cell(i, 1, v)
    for i, v in enumerate(col_vals, 1): lists.cell(i, 2, v)
    tg = wb.create_sheet("Targets"); _write_df(tg, cfg.targets, table_name="Targets")

    # ---------- Dashboard ----------
    dash.sheet_view.showGridLines = False
    dash["A1"] = "Supply-chain KPI dashboard"; dash["A1"].font = Font(size=18, bold=True, color=TEXT)
    dash["A2"] = (f"Source: {cfg.settings['source']['kaggle_dataset']} · {orders.order_date.min():%b %Y}–{orders.order_date.max():%b %Y} · "
                  "all figures are live formulas over the Fact sheet; pick filters in B4:B5")
    dash["A2"].font = Font(italic=True, color=MUTED)
    dash["A4"], dash["A5"] = rows.replace("_", " ").title(), cols.replace("_", " ").title()
    dash["B4"], dash["B5"] = "(All)", "(All)"
    for c in ("B4", "B5"):
        dash[c].fill = PatternFill("solid", fgColor="FFF6D6"); dash[c].font = Font(bold=True)
    dv1 = DataValidation(type="list", formula1=f"=Lists!$A$1:$A${len(row_vals)}"); dv1.add("B4")
    dv2 = DataValidation(type="list", formula1=f"=Lists!$B$1:$B${len(col_vals)}"); dv2.add("B5")
    dash.add_data_validation(dv1); dash.add_data_validation(dv2)
    crit = (f'{rng(rows)},IF($B$4="(All)","*",$B$4),{rng(cols)},IF($B$5="(All)","*",$B$5)')

    def S(col):
        return f"SUMIFS({rng(col)},{crit})"
    kpis = [
        ("Orders", f"={S('orders')}", "#,##0", None),
        ("Revenue", f"={S('revenue')}", "#,##0", None),
        ("Profit", f"={S('profit')}", "#,##0", None),
        ("Profit margin", f"=IFERROR({S('profit')}/{S('revenue')},0)", "0.0%", "profit_margin"),
        ("Avg order value", f"=IFERROR({S('revenue')}/{S('orders')},0)", "#,##0.00", None),
        ("On-time rate", f"=IFERROR(1-{S('late_lines')}/{S('live_lines')},0)", "0.0%", "on_time_rate"),
        ("Discount % of revenue", f"=IFERROR({S('discount')}/{S('revenue')},0)", "0.0%", None),
    ]
    dash["A7"], dash["B7"], dash["C7"], dash["D7"] = "KPI", "Value", "Target", "Gap"
    for c in "ABCD":
        dash[f"{c}7"].font = Font(bold=True, color="FFFFFF"); dash[f"{c}7"].fill = HDR
    for i, (name, f, fmt, tkey) in enumerate(kpis, start=8):
        dash[f"A{i}"] = name; dash[f"B{i}"] = f; dash[f"B{i}"].number_format = fmt
        for c in "ABCD":
            dash[f"{c}{i}"].border = THIN
        if tkey:
            dash[f"C{i}"] = f'=IFERROR(INDEX(Targets!$B:$B,MATCH("{tkey}",Targets!$A:$A,0)),"")'
            dash[f"C{i}"].number_format = fmt
            dash[f"D{i}"] = f'=IF(C{i}="","",B{i}-C{i})'; dash[f"D{i}"].number_format = "+0.0%;-0.0%"
            dash.conditional_formatting.add(f"D{i}", CellIsRule(operator="greaterThanOrEqual", formula=["0"], fill=PatternFill("solid", fgColor=GOOD)))
            dash.conditional_formatting.add(f"D{i}", CellIsRule(operator="lessThan", formula=["0"], fill=PatternFill("solid", fgColor=BAD)))
    dash.column_dimensions["A"].width = 26; dash.column_dimensions["B"].width = 16
    for c in "CDEFGHIJ":
        dash.column_dimensions[c].width = 14

    # Late-rate matrix rows x cols (pivot built with formulas)
    r0 = 17
    dash[f"A{r0 - 1}"] = f"Late-delivery rate by {rows} × {cols} (excl. cancelled/fraud)"; dash[f"A{r0 - 1}"].font = Font(bold=True, size=12)
    cv = col_vals[1:]; rv = row_vals[1:]
    dash.cell(r0, 1, rows).font = Font(bold=True)
    for j, c in enumerate(cv, start=2):
        dash.cell(r0, j, c).font = Font(bold=True)
    for i, rvv in enumerate(rv, start=r0 + 1):
        dash.cell(i, 1, rvv)
        for j in range(2, len(cv) + 2):
            cl, rl = get_column_letter(j), f"$A{i}"
            dash.cell(i, j, f"=IFERROR(SUMIFS({rng('late_lines')},{rng(rows)},{rl},{rng(cols)},{cl}${r0})"
                            f"/SUMIFS({rng('live_lines')},{rng(rows)},{rl},{rng(cols)},{cl}${r0}),\"\")").number_format = "0%"
    mat = f"B{r0 + 1}:{get_column_letter(len(cv) + 1)}{r0 + len(rv)}"
    dash.conditional_formatting.add(mat, ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max", end_color="DC3C3D"))

    # Monthly trend block (formulas) + native line chart
    months = sorted(fact.order_month.unique())
    m0 = r0 + len(rv) + 3
    dash.cell(m0 - 1, 1, "Monthly revenue and orders (respond to filters)").font = Font(bold=True, size=12)
    for j, h in enumerate(["Month", "Revenue", "Orders", "AOV"], start=1):
        dash.cell(m0, j, h).font = Font(bold=True)
    for i, m in enumerate(months, start=m0 + 1):
        dash.cell(i, 1, m).number_format = "yyyy-mm"
        mc = f"{rng('order_month')},$A{i},{crit}"
        dash.cell(i, 2, f"=SUMIFS({rng('revenue')},{mc})").number_format = "#,##0"
        dash.cell(i, 3, f"=SUMIFS({rng('orders')},{mc})").number_format = "#,##0"
        dash.cell(i, 4, f"=IFERROR(B{i}/C{i},0)").number_format = "#,##0"
    last = m0 + len(months)
    ch = LineChart(); ch.title = "Revenue by month"; ch.height, ch.width = 7, 18; ch.legend = None
    ch.add_data(Reference(dash, min_col=2, min_row=m0, max_row=last), titles_from_data=True)
    ch.set_categories(Reference(dash, min_col=1, min_row=m0 + 1, max_row=last))
    ch.series[0].graphicalProperties.line.solidFill = BLUE; ch.series[0].graphicalProperties.line.width = 22000
    ch.y_axis.majorGridlines = None; ch.x_axis.number_format = "yyyy-mm"
    dash.add_chart(ch, f"F{m0}")
    ch2 = LineChart(); ch2.title = "Average order value by month"; ch2.height, ch2.width = 7, 18; ch2.legend = None
    ch2.add_data(Reference(dash, min_col=4, min_row=m0, max_row=last), titles_from_data=True)
    ch2.set_categories(Reference(dash, min_col=1, min_row=m0 + 1, max_row=last))
    ch2.series[0].graphicalProperties.line.solidFill = "F47230"; ch2.series[0].graphicalProperties.line.width = 22000
    dash.add_chart(ch2, f"F{m0 + 16}")

    # ---------- Products sheet: top N with RANK + INDEX/MATCH ----------
    ps = wb.create_sheet("Products", 1)
    prod = orders.groupby(["product_name", "category_name"], observed=True).agg(
        revenue=("sales", "sum"), profit=("order_profit", "sum"), units=("order_item_quantity", "sum"),
        lines=("order_item_id", "count")).reset_index()
    _write_df(ps, prod, r0=1, c0=1, table_name="ProductStats", num_formats={"revenue": "#,##0", "profit": "#,##0"})
    pn = len(prod) + 1
    ps.cell(1, 7, "margin").font = Font(bold=True, color="FFFFFF"); ps.cell(1, 7).fill = HDR
    ps.cell(1, 8, "revenue_rank").font = Font(bold=True, color="FFFFFF"); ps.cell(1, 8).fill = HDR
    for i in range(2, pn + 1):
        ps.cell(i, 7, f"=IFERROR(D{i}/C{i},0)").number_format = "0.0%"
        ps.cell(i, 8, f"=_xlfn.RANK.EQ(C{i},$C$2:$C${pn},0)+COUNTIF($C$2:C{i},C{i})-1")
    ps.cell(1, 10, f"Top {top_n} products by revenue (INDEX/MATCH on rank)").font = Font(bold=True, size=12)
    for j, h in enumerate(["rank", "product", "category", "revenue", "margin", "cum. share"], start=10):
        ps.cell(2, j, h).font = Font(bold=True, color="FFFFFF"); ps.cell(2, j).fill = HDR
    for k in range(1, top_n + 1):
        i = k + 2
        ps.cell(i, 10, k)
        for j, src in [(11, "A"), (12, "B"), (13, "C"), (14, "G")]:
            ps.cell(i, j, f"=INDEX(${src}$2:${src}${pn},MATCH($J{i},$H$2:$H${pn},0))")
        ps.cell(i, 13).number_format = "#,##0"; ps.cell(i, 14).number_format = "0.0%"
        ps.cell(i, 15, f"=SUM($M$3:M{i})/SUM($C$2:$C${pn})").number_format = "0.0%"
    ps.conditional_formatting.add(f"N3:N{top_n + 2}", CellIsRule(operator="lessThan", formula=["0"], fill=PatternFill("solid", fgColor=BAD)))
    ps.column_dimensions["K"].width = 44; ps.column_dimensions["A"].width = 44
    bc = BarChart(); bc.type = "bar"; bc.title = f"Top {min(top_n, 10)} products by revenue"; bc.legend = None
    bc.add_data(Reference(ps, min_col=13, min_row=2, max_row=min(top_n, 10) + 2), titles_from_data=True)
    bc.set_categories(Reference(ps, min_col=11, min_row=3, max_row=min(top_n, 10) + 2))
    bc.series[0].graphicalProperties.solidFill = BLUE; bc.y_axis.majorGridlines = None
    bc.x_axis.scaling.orientation = "maxMin"; bc.height, bc.width = 9, 20
    ps.add_chart(bc, f"J{top_n + 5}")

    # ---------- Stats + DQ sheets (values, for reference) ----------
    st = wb.create_sheet("Statistics")
    _write_df(st, r["chi_square"].round(6), r0=1, table_name="ChiSquare")
    _write_df(st, r["group_tests"].round(6), r0=len(r["chi_square"]) + 4, table_name="GroupTests")
    dq = wb.create_sheet("DataQuality"); _write_df(dq, r["dq_log"], table_name="DQLog")
    _write_df(dq, r["integrity"], r0=len(r["dq_log"]) + 4, table_name="Integrity")
    dq.column_dimensions["B"].width = 50; dq.column_dimensions["D"].width = 70

    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=1, max_row=1):
            for c in row:
                c.alignment = Alignment(vertical="center")
    out = cfg.reports / "supply_chain_kpis.xlsx"
    wb.save(out)
    return str(out)
