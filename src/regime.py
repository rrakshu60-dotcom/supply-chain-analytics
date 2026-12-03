"""Detects structural breaks in a monthly metric (e.g. a sudden change in average order value caused by a
catalogue/system change). Uses a single change-point search minimising within-segment squared error,
then reports the shift size; the analysis flags months after a material break instead of silently mixing regimes."""
from __future__ import annotations

import numpy as np
import pandas as pd


def detect_change_point(series: pd.Series, min_segment: int = 3) -> dict:
    y = series.values.astype(float)
    best_k, best_cost = None, np.inf
    for k in range(min_segment, len(y) - min_segment + 1):
        cost = ((y[:k] - y[:k].mean()) ** 2).sum() + ((y[k:] - y[k:].mean()) ** 2).sum()
        if cost < best_cost:
            best_k, best_cost = k, cost
    before, after = y[:best_k].mean(), y[best_k:].mean()
    return {"break_at": series.index[best_k], "mean_before": before, "mean_after": after,
            "shift_pct": (after / before - 1) * 100, "months_after": len(y) - best_k}
