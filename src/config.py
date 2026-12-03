"""Configuration loader — all dataset-specific names, paths, formats and thresholds live in config/."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Config:
    settings: dict
    column_map: pd.DataFrame
    targets: pd.DataFrame
    root: Path = ROOT
    processed: Path = field(init=False)
    reports: Path = field(init=False)

    def __post_init__(self):
        self.processed = self.root / "data" / "processed"
        self.reports = self.root / "reports"

    def raw_file(self, source: str) -> Path:
        s = self.settings["source"]
        return self.root / s["raw_dir"] / s["files"][source]["file"]

    def cols(self, source: str, dtype: str | None = None) -> list[str]:
        m = self.column_map[self.column_map.source == source]
        return (m[m.dtype == dtype] if dtype else m).logical_name.tolist()

    @property
    def a(self) -> dict:
        return self.settings["analysis"]

    def target(self, kpi: str) -> float | None:
        t = self.targets.set_index("kpi")["target"]
        return float(t[kpi]) if kpi in t else None


def load(config_dir: Path | None = None, root: Path | None = None) -> Config:
    d = Path(config_dir or ROOT / "config")
    cmap = pd.read_csv(d / "column_map.csv", dtype=str, keep_default_na=False)
    cmap["required"] = cmap.required.str.lower().eq("true")
    return Config(json.loads((d / "settings.json").read_text()), cmap, pd.read_csv(d / "kpi_targets.csv"),
                  Path(root or d.parent))
