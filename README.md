# Supply-Chain Performance Analytics

An analysis of late deliveries, profit and fraud in 180,519 order lines, using SQL, Python statistics and an Excel KPI workbook.

![Promised vs actual shipping days](reports/figures/01_promise_vs_actual.png)

| | |
|---|---|
| ![Late rate by market and mode](reports/figures/03_late_heatmap.png) | ![Structural break in order value](reports/figures/02_regime_change.png) |

## Business question

Why are most orders delivered late, and where is money made and lost?

## Data

[DataCo Smart Supply Chain](https://www.kaggle.com/datasets/shashwatwork/dataco-smart-supply-chain-for-big-data-analysis) on Kaggle: 180,519 order lines (65,752 orders, January 2015 to January 2018), plus 469,977 web-server log hits from the same dataset. See the Kaggle page for the dataset licence.

## Key findings

All numbers come from [`reports/findings.md`](reports/findings.md), which the pipeline writes from the data.

1. Late deliveries come from unrealistic promises, not geography. First Class promises 1 day and takes 2, so it is never on time. Second Class is on time 20.2% of the time and Standard Class 60.2%. Shipping mode and lateness are strongly linked (Cramér's V = 0.48); the next strongest dimension, region, reaches only 0.021.
2. The overall on-time rate is 42.7% against an 85% target. Setting each mode's promised lead time to its observed time would remove most of the late volume without changing logistics.
3. What is sold drives profit, not where or to whom. Product category has a medium effect on line profit (Kruskal-Wallis ε² = 0.113); market and customer segment have none.
4. 18.7% of order lines lose money, and the margin of 10.8% misses the 12% target. Discount level is only weakly related to profit (Spearman ρ = -0.054).
5. Every fraud-flagged order was paid by bank transfer: 8.2% of transfer orders, against 0% for every other payment type.
6. Average order value drops 61% from November 2017 while order counts keep rising. This points to a catalogue or system change in the data, so the pipeline detects the break and marks it on trend charts.
7. A model that uses only what is known at order time predicts late deliveries with ROC-AUC 0.777 on the most recent orders (logistic regression 0.748, baseline 0.500). Shipping mode is the most important feature.
8. Page views and units sold are moderately correlated (ρ = 0.47), but 36 viewed products never sold and 35 sold products were never viewed. The tracking needs fixing before views are used as a demand signal.

## How it was built

1. **Ingest.** `src/ingest.py` reads the order file and the web logs, maps the source columns to logical names from `config/column_map.csv`, and stops with a clear error if a required column is missing.
2. **Clean.** `src/clean.py` trims text, parses dates in several formats, drops personal data columns and duplicates, and logs every rule with the number of rows it changed.
3. **Model.** `src/model.py` loads customers, products, orders, order items and web hits into SQLite and runs integrity checks.
4. **SQL.** [`sql/analysis_queries.sql`](sql/analysis_queries.sql) has 10 queries using CTEs, `LAG`, moving averages, `DENSE_RANK` partitions, a Pareto running total and cohort retention.
5. **Statistics.** `src/stats_tests.py` runs chi-square with Cramér's V, Kruskal-Wallis and ANOVA with ε², Spearman correlation and bootstrap confidence intervals.
6. **Prediction.** `src/drivers.py` trains logistic regression and gradient boosting on a time-based split, with no post-order fields, and reports permutation importance.
7. **Excel.** `src/excel_report.py` writes [`reports/supply_chain_kpis.xlsx`](reports/supply_chain_kpis.xlsx). Market and shipping-mode drop-downs drive every KPI through `SUMIFS`; targets come from `INDEX/MATCH`; products are ranked with `RANK.EQ`; gaps use conditional formatting. Recalculating in LibreOffice gives the same totals as pandas.

Column names, date formats, status codes, thresholds, model features and KPI targets are all in `config/`. The tests check that renamed columns, a new date format or different status codes need only a config change.

## How to run

```bash
pip install -r requirements.txt
python run_pipeline.py --download          # download from Kaggle into data/raw/ and run everything
python run_pipeline.py                     # or run on CSVs already in data/raw/
python -m pytest                           # 12 tests on the committed sample, no download needed
python notebooks/build_notebook.py         # re-run the notebook
```

Kaggle credentials go in `~/.kaggle/kaggle.json` or the `KAGGLE_USERNAME` and `KAGGLE_KEY` environment variables.

To use a different dataset, point `config/settings.json` at your files, map your headers in `config/column_map.csv`, and set your date formats, status codes and targets.

## Repository layout

```
config/      settings, column map, KPI targets
src/         ingest, clean, model, metrics, stats_tests, drivers, regime, web, sql_runner, excel_report, figures, pipeline
sql/         analysis queries
notebooks/   walkthrough notebook
reports/     findings.md, Excel workbook, figures, tables, SQL results
docs/        data dictionary
data/        raw download and the test sample
tests/       pytest tests
```

## Skills

SQL, Python (pandas, scikit-learn, SciPy), hypothesis testing, KPI analysis, Excel (SUMIFS, INDEX/MATCH, data validation, conditional formatting), data cleaning, predictive modelling.

## Licence

Code: MIT. See [LICENSE](LICENSE).
