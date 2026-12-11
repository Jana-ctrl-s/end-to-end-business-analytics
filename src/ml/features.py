"""Feature definitions, preprocessing pipelines, and cluster persona mapping."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

CLASSIFICATION_NUM_FEATURES: list[str] = [
    "account_tenure_days",
    "recency_days",
    "order_frequency",
    "hist_total_revenue_usd",
    "hist_total_profit_usd",
    "avg_order_value_usd",
    "recent_90d_revenue_usd",
    "spend_momentum_ratio",
    "return_rate",
    "support_tickets_count",
    "gdp_growth_pct",
    "fx_rate_to_usd",
]

CLASSIFICATION_CAT_FEATURES: list[str] = [
    "segment",
    "macro_region",
    "primary_category",
]

REGRESSION_NUM_FEATURES: list[str] = list(CLASSIFICATION_NUM_FEATURES) + ["log_hist_revenue"]
REGRESSION_CAT_FEATURES: list[str] = list(CLASSIFICATION_CAT_FEATURES)

CLUSTERING_FEATURES: list[str] = [
    "recency_days",
    "order_frequency",
    "log_hist_revenue",
    "support_tickets_count",
]


def build_tabular_preprocessor(
    num_features: list[str],
    cat_features: list[str],
) -> ColumnTransformer:
    """Create a scikit-learn ColumnTransformer for numeric scaling and one-hot encoding.

    Args:
        num_features: Numeric column names.
        cat_features: Categorical column names.

    Returns:
        Configured ``ColumnTransformer``.
    """
    return ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), num_features),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                cat_features,
            ),
        ],
        remainder="drop",
    )


def build_clustering_scaler() -> StandardScaler:
    """Create a StandardScaler for RFM + engagement clustering features."""
    return StandardScaler()


def derive_persona_map(df: pd.DataFrame, labels: np.ndarray) -> dict[int, str]:
    """Deterministically assign semantic business persona labels to cluster IDs.

    Args:
        df: Customer 360 DataFrame containing clustering features.
        labels: Integer cluster assignments matching rows of ``df``.

    Returns:
        Mapping from integer cluster ID to business persona name.
    """
    temp = df[CLUSTERING_FEATURES].copy()
    temp["cluster_id"] = labels
    centroids = temp.groupby("cluster_id").mean()

    remaining = set(centroids.index.tolist())
    persona_map: dict[int, str] = {}

    def _take(column: str, name: str) -> None:
        cid = int(centroids[column].loc[sorted(remaining)].idxmax())
        persona_map[cid] = name
        remaining.remove(cid)

    # Names describe only observed purchasing behaviour
    _take("log_hist_revenue", "Top Wholesale Buyers")
    _take("recency_days", "Lapsed Buyers")
    _take("log_hist_revenue", "Regular Buyers")
    for rem_id in remaining:
        persona_map[int(rem_id)] = "Occasional Buyers"

    return persona_map
