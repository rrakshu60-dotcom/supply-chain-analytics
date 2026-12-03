"""Statistical tests used in the analysis. Thresholds (alpha, min group size, bootstrap n) come from config."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def bootstrap_ci(x: np.ndarray, stat=np.mean, n=2000, seed=0, level=0.95):
    rng = np.random.default_rng(seed)
    boots = np.array([stat(rng.choice(x, len(x))) for _ in range(n)])
    lo, hi = np.percentile(boots, [(1 - level) / 2 * 100, (1 + level) / 2 * 100])
    return float(lo), float(hi)


def chi_square_association(df: pd.DataFrame, dim: str, outcome: str, alpha: float) -> dict:
    """Is the outcome rate independent of the category? Chi-square + Cramér's V effect size."""
    ct = pd.crosstab(df[dim], df[outcome])
    chi2, p, dof, _ = stats.chi2_contingency(ct)
    n = ct.values.sum()
    v = np.sqrt(chi2 / (n * (min(ct.shape) - 1)))
    return {"dimension": dim, "chi2": chi2, "dof": dof, "p_value": p, "cramers_v": v,
            "significant": p < alpha, "effect": "large" if v >= .5 else "medium" if v >= .3 else "small" if v >= .1 else "negligible"}


def compare_groups(df: pd.DataFrame, dim: str, value: str, alpha: float, min_n: int) -> dict:
    """Kruskal-Wallis (robust to the skewed profit distribution) + one-way ANOVA for reference."""
    groups = [g[value].dropna().values for _, g in df.groupby(dim, observed=True) if len(g) >= min_n]
    h, p_kw = stats.kruskal(*groups)
    f, p_an = stats.f_oneway(*groups)
    n = sum(len(g) for g in groups)
    eps2 = (h - len(groups) + 1) / (n - len(groups))          # epsilon-squared effect size
    return {"dimension": dim, "metric": value, "groups": len(groups), "kruskal_H": h, "p_kruskal": p_kw,
            "anova_F": f, "p_anova": p_an, "epsilon_sq": eps2, "significant": p_kw < alpha}


def correlation(df: pd.DataFrame, x: str, y: str) -> dict:
    d = df[[x, y]].dropna()
    r_s, p_s = stats.spearmanr(d[x], d[y])
    r_p, p_p = stats.pearsonr(d[x], d[y])
    return {"x": x, "y": y, "spearman_r": r_s, "p_spearman": p_s, "pearson_r": r_p, "p_pearson": p_p, "n": len(d)}


def two_proportion_test(k1, n1, k2, n2) -> dict:
    p1, p2 = k1 / n1, k2 / n2
    p = (k1 + k2) / (n1 + n2)
    z = (p1 - p2) / np.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    se = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    return {"p1": p1, "p2": p2, "diff": p1 - p2, "ci95": (p1 - p2 - 1.96 * se, p1 - p2 + 1.96 * se),
            "z": z, "p_value": 2 * (1 - stats.norm.cdf(abs(z)))}
