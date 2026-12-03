"""Late-delivery risk model using ONLY information available when the order is placed
(no leakage: actual shipping days / delivery status are excluded). Features and target from config.

Two models, honestly compared on a time-based hold-out (train on earlier orders, test on the latest):
  * logistic regression (interpretable baseline)
  * gradient boosting (non-linear)
plus permutation importance to explain what drives the prediction."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def time_split(df: pd.DataFrame, test_fraction: float):
    cut = df.order_date.quantile(1 - test_fraction)
    return df[df.order_date < cut], df[df.order_date >= cut], cut


def fit_and_evaluate(df: pd.DataFrame, a: dict) -> dict:
    cat, num, y = a["model_features_categorical"], a["model_features_numeric"], a["model_target"]
    d = df[df.is_excluded_status == 0].dropna(subset=cat + num + [y])
    train, test, cut = time_split(d, a["model_test_fraction_by_time"])
    pre = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=50), cat),
                             ("num", StandardScaler(), num)])
    models = {
        "baseline (train late-rate)": None,
        "logistic regression": Pipeline([("pre", pre), ("m", LogisticRegression(max_iter=2000))]),
        "gradient boosting": Pipeline([("pre", ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=50), cat),
                                                                  ("num", "passthrough", num)], sparse_threshold=0)),
                                       ("m", HistGradientBoostingClassifier(random_state=a["random_seed"], max_iter=300, learning_rate=0.08))]),
    }
    results, fitted = [], {}
    for name, m in models.items():
        if m is None:
            p = np.full(len(test), train[y].mean())
        else:
            m.fit(train[cat + num], train[y]); p = m.predict_proba(test[cat + num])[:, 1]; fitted[name] = m
        results.append({"model": name, "roc_auc": roc_auc_score(test[y], p) if m is not None else 0.5,
                        "avg_precision": average_precision_score(test[y], p)})
    best_name = max(fitted, key=lambda k: next(r["roc_auc"] for r in results if r["model"] == k))
    sample = test.sample(min(len(test), 8000), random_state=a["random_seed"])
    imp = permutation_importance(fitted[best_name], sample[cat + num], sample[y], scoring="roc_auc",
                                 n_repeats=5, random_state=a["random_seed"])
    importance = pd.DataFrame({"feature": cat + num, "importance": imp.importances_mean, "std": imp.importances_std}) \
        .sort_values("importance", ascending=False)
    return {"results": pd.DataFrame(results), "importance": importance, "best_model": best_name,
            "train_rows": len(train), "test_rows": len(test), "cutoff": str(cut.date()),
            "test_late_rate": float(test[y].mean())}
