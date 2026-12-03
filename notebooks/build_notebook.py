"""Generates and executes notebooks/supply_chain_analysis.ipynb from the project modules (no logic lives only in the notebook)."""
from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

HERE = Path(__file__).resolve().parent
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
    md("# Supply-chain performance analysis (DataCo, Kaggle)\n"
       "Walk-through of the pipeline in `src/`: wrangling → KPIs → statistics → late-delivery model → regime check → web traffic. "
       "Every threshold, column name and format is read from `config/`."),
    code("import sys; sys.path.insert(0, '..')\nimport pandas as pd\npd.set_option('display.float_format', '{:,.4f}'.format)\n"
         "from src import config, pipeline, metrics\ncfg = config.load()\nr = pipeline.run(cfg, quiet=True)"),
    md("## 1. Data wrangling log\nEvery cleaning rule is logged with the number of rows it touched."),
    code("r['dq_log']"),
    code("r['integrity']  # 0 = pass"),
    md("## 2. KPI dictionary and headline values"),
    code("metrics.KPI_DICTIONARY"),
    code("pd.Series(r['kpis'])"),
    md("## 3. Segments"),
    code("for d, df in r['segments'].items():\n    display(df[['lines','revenue','revenue_share','profit_margin','on_time_rate','scheduled_days','actual_days']].head(8).style.set_caption(d))"),
    md("## 4. Statistical tests\nChi-square + Cramér's V for lateness; Kruskal-Wallis (+ANOVA) for profit; Spearman correlation; bootstrap CIs."),
    code("r['chi_square']"), code("r['group_tests']"), code("r['correlations']"), code("r['on_time_ci']"),
    code("r['fraud']"),
    md("## 5. Monthly trend and structural break"),
    code("from IPython.display import Image\nprint(r['regime'])\nImage('../reports/figures/02_regime_change.png')"),
    md("## 6. Late-delivery model (order-time features only, time-based hold-out)"),
    code("print({k: v for k, v in r['drivers'].items() if k not in ('results','importance')})\nr['drivers']['results']"),
    code("r['drivers']['importance']"),
    code("Image('../reports/figures/04_model_importance.png')"),
    md("## 7. Web traffic vs sales"),
    code("print(r['web_summary'])\nr['web_products'].head(15)"),
    md("## 8. Key figure\nThe promise for each shipping mode against what is delivered."),
    code("Image('../reports/figures/01_promise_vs_actual.png')"),
    md("See `reports/findings.md` for the generated narrative and `reports/supply_chain_kpis.xlsx` for the formula-driven workbook."),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}})
ExecutePreprocessor(timeout=900, kernel_name="python3").preprocess(nb, {"metadata": {"path": str(HERE)}})
nbf.write(nb, HERE / "supply_chain_analysis.ipynb")
print("notebook written")
