"""One command: python run_pipeline.py [--download] [--orders PATH] [--logs PATH] [--no-model] [--skip-excel] [--skip-figures]"""
import argparse
import subprocess
import sys

from src import config, pipeline


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config-dir"); p.add_argument("--orders"); p.add_argument("--logs")
    p.add_argument("--download", action="store_true"); p.add_argument("--no-model", action="store_true")
    p.add_argument("--skip-excel", action="store_true"); p.add_argument("--skip-figures", action="store_true")
    args = p.parse_args()
    cfg = config.load(args.config_dir)
    if args.download:
        subprocess.run([sys.executable, "scripts/kaggle_download.py", "--config", str(cfg.root / "config/settings.json")], check=True)
    r = pipeline.run(cfg, args.orders, args.logs, fit_model=not args.no_model)
    pipeline.save(r, cfg)
    (cfg.reports / "findings.md").write_text(pipeline.findings_md(r, cfg))
    from src import sql_runner
    sql_runner.run(cfg, quiet=True)
    if not args.skip_excel:
        from src import excel_report
        excel_report.build(r, cfg)
    if not args.skip_figures:
        from src import figures
        figures.build(r, cfg)
    print(f"\nDone. See {cfg.reports}/findings.md")


if __name__ == "__main__":
    main()
