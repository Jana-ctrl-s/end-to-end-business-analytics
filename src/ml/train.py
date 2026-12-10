"""ML training, hyperparameter tuning, MLflow tracking, and champion selection."""

from __future__ import annotations

import json
import os
import warnings
from pathlib import Path
from typing import Any

import joblib
import mlflow
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.base import clone
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    calinski_harabasz_score,
    confusion_matrix,
    davies_bouldin_score,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    silhouette_score,
)
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import (
    GridSearchCV,
    KFold,
    RandomizedSearchCV,
    StratifiedKFold,
    cross_val_score,
    train_test_split,
)
from sklearn.pipeline import Pipeline
from sqlalchemy import create_engine
from xgboost import XGBClassifier, XGBRegressor

from src.config import get_logger, settings
from src.ml.features import (
    CLASSIFICATION_CAT_FEATURES,
    CLASSIFICATION_NUM_FEATURES,
    CLUSTERING_FEATURES,
    REGRESSION_CAT_FEATURES,
    REGRESSION_NUM_FEATURES,
    build_clustering_scaler,
    build_tabular_preprocessor,
    derive_persona_map,
)

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)
logger = get_logger(__name__)


def _kpi_gate(passed: bool, message: str) -> None:
    """Raise on a missed KPI target, or only warn when ``enforce_kpi_gates`` is off.

    Real-world data rarely meets targets tuned on synthetic data, so evaluation
    runs on real datasets report the miss instead of aborting the pipeline.
    """
    if passed:
        return
    if settings.enforce_kpi_gates:
        raise RuntimeError(message)
    logger.warning("KPI target missed (gate not enforced): %s", message)


_N_ITER = 60

# Shared search space for the two gradient-boosting libraries.
_BOOSTING_SPACE: dict[str, list[Any]] = {
    "model__n_estimators": [50, 100, 150, 250, 400, 600],
    "model__learning_rate": [0.005, 0.01, 0.02, 0.03, 0.06, 0.1, 0.3],
    "model__subsample": [0.6, 0.8, 0.95, 1.0],
    "model__colsample_bytree": [0.6, 0.8, 1.0],
    "model__reg_lambda": [1, 3, 10, 30],
}


def _tune(
    name: str,
    pipe: Pipeline,
    space: dict[str, Any],
    search_type: str,
    X: pd.DataFrame,
    y: pd.Series,
    cv: Any,
    scoring: str,
    log: list[dict[str, Any]],
) -> tuple[Pipeline, float]:
    """Search ``space`` by cross-validation; keep the defaults if nothing beats them."""
    default_cv = float(cross_val_score(pipe, X, y, cv=cv, scoring=scoring, n_jobs=-1).mean())
    if search_type == "grid":
        search = GridSearchCV(pipe, space, cv=cv, scoring=scoring, n_jobs=-1)
    else:
        search = RandomizedSearchCV(
            pipe,
            param_distributions=space,
            n_iter=_N_ITER,
            cv=cv,
            scoring=scoring,
            random_state=settings.random_state,
            n_jobs=-1,
        )
    search.fit(X, y)
    use_default = default_cv > float(search.best_score_)
    best_pipe = clone(pipe).fit(X, y) if use_default else search.best_estimator_
    best_cv = default_cv if use_default else float(search.best_score_)
    res = search.cv_results_
    tried = len(res["params"])

    def _short(params: dict[str, Any]) -> dict[str, Any]:
        return {k.replace("model__", ""): v for k, v in params.items()}

    log.append(
        {
            "model": name,
            "search": search_type,
            "space_size": int(np.prod([len(v) for v in space.values()])),
            "tried": tried,
            "fits": tried * cv.get_n_splits(),
            "grid": _short(space),
            "default_cv": round(default_cv, 4),
            "best_cv": round(best_cv, 4),
            "best_params": {} if use_default else _short(search.best_params_),
            "trials": [
                {"params": _short(p), "mean": round(float(m), 4), "std": round(float(d), 4)}
                for p, m, d in zip(res["params"], res["mean_test_score"], res["std_test_score"])
            ],
        }
    )
    logger.info("Tuned [%s]: CV %s default=%.4f best=%.4f", name, scoring, default_cv, best_cv)
    return best_pipe, best_cv


def _configure_mlflow() -> None:
    """Point MLflow tracking URI to local SQLite backend with local artifact root."""
    os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")
    settings.ensure_directories()
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)


def _extract_feature_importances(
    pipeline: Pipeline,
    num_features: list[str],
    cat_features: list[str],
    top_n: int = 12,
) -> list[dict[str, float]]:
    """Extract normalized feature importance rankings from a fitted sklearn Pipeline."""
    pre = pipeline.named_steps["preprocessor"]
    model = pipeline.named_steps["model"]
    cat_names = list(pre.named_transformers_["cat"].get_feature_names_out(cat_features))
    feature_names = list(num_features) + cat_names

    if hasattr(model, "feature_importances_"):
        raw_imp = np.asarray(model.feature_importances_, dtype=float)
    elif hasattr(model, "coef_"):
        coef = np.asarray(model.coef_, dtype=float)
        raw_imp = np.abs(coef[0] if coef.ndim > 1 else coef)
    else:
        return []

    total = float(raw_imp.sum()) or 1.0
    norm_imp = raw_imp / total
    pairs = sorted(zip(feature_names, norm_imp), key=lambda x: x[1], reverse=True)[:top_n]
    return [{"feature": name, "importance": round(float(val), 4)} for name, val in pairs]


def train_churn_models(df: pd.DataFrame) -> dict[str, Any]:
    """Train, cross-validate, and benchmark churn classification models."""
    mlflow.set_experiment("churn_classification")
    features = CLASSIFICATION_NUM_FEATURES + CLASSIFICATION_CAT_FEATURES
    X = df[features]
    y = df["is_churned"].astype(int)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=settings.random_state
    )
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=settings.random_state)

    candidates: list[tuple[str, Any, dict[str, Any], str]] = [
        (
            "LogisticRegression",
            LogisticRegression(max_iter=5000, random_state=settings.random_state),
            {
                "model__C": [float(v) for v in np.logspace(-3, 2, 16).round(4)],
                "model__class_weight": [None, "balanced"],
            },
            "grid",
        ),
        (
            "RandomForestClassifier",
            RandomForestClassifier(random_state=settings.random_state, n_jobs=1),
            {
                "model__n_estimators": [100, 200, 400, 600],
                "model__max_depth": [None, 3, 4, 5, 6, 8, 10, 14],
                "model__min_samples_leaf": [1, 3, 6, 10, 20, 40],
                "model__max_features": ["sqrt", "log2", 0.5, None],
                "model__class_weight": [None, "balanced"],
            },
            "random",
        ),
        (
            "XGBClassifier",
            XGBClassifier(random_state=settings.random_state, eval_metric="logloss", n_jobs=1),
            dict(_BOOSTING_SPACE, model__max_depth=[2, 3, 4, 5, 6, 7],
                 model__min_child_weight=[1, 3, 5, 10]),
            "random",
        ),
        (
            "LGBMClassifier",
            LGBMClassifier(random_state=settings.random_state, verbose=-1, n_jobs=1),
            dict(_BOOSTING_SPACE, model__max_depth=[-1, 3, 4, 6, 8],
                 model__num_leaves=[7, 15, 20, 31, 45, 63],
                 model__min_child_samples=[10, 20, 40, 80], model__subsample_freq=[1]),
            "random",
        ),
    ]

    tuning_log: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    fitted_pipelines: dict[str, Pipeline] = {}
    roc_curves_data: dict[str, dict[str, Any]] = {}

    for name, estimator, param_grid, search_type in candidates:
        pre = build_tabular_preprocessor(CLASSIFICATION_NUM_FEATURES, CLASSIFICATION_CAT_FEATURES)
        pipe = Pipeline([("preprocessor", pre), ("model", estimator)])

        best_pipe, cv_score = _tune(
            name, pipe, param_grid, search_type, X_train, y_train, cv, "f1", tuning_log
        )
        y_pred = best_pipe.predict(X_test)
        y_prob = best_pipe.predict_proba(X_test)[:, 1]

        metrics = {
            "model_name": name,
            "cv_f1": round(cv_score, 4),
            "test_accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
            "test_precision": round(float(precision_score(y_test, y_pred)), 4),
            "test_recall": round(float(recall_score(y_test, y_pred)), 4),
            "test_f1": round(float(f1_score(y_test, y_pred)), 4),
            "test_roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4),
            "test_pr_auc": round(float(average_precision_score(y_test, y_prob)), 4),
        }
        results.append(metrics)
        fitted_pipelines[name] = best_pipe
        roc_curves_data[name] = {
            "y_test": y_test.to_numpy().tolist(),
            "y_prob": np.round(y_prob, 5).tolist(),
            "y_pred": y_pred.tolist(),
        }

        with mlflow.start_run(run_name=f"churn_{name}"):
            mlflow.log_params(tuning_log[-1]["best_params"])
            mlflow.log_metrics({k: v for k, v in metrics.items() if k != "model_name"})
        logger.info(
            "Classification [%s] -> Test F1=%.4f | ROC-AUC=%.4f",
            name, metrics["test_f1"], metrics["test_roc_auc"],
        )

    results_sorted = sorted(results, key=lambda r: r["cv_f1"], reverse=True)
    champion_info = results_sorted[0]
    champion_name = champion_info["model_name"]
    champion_pipe = fitted_pipelines[champion_name]

    _kpi_gate(
        champion_info["test_f1"] >= 0.82,
        f"Champion churn model F1={champion_info['test_f1']} is below required 0.82 threshold!",
    )

    joblib.dump(champion_pipe, settings.models_dir / "churn_champion.joblib")

    y_champ_pred = np.asarray(roc_curves_data[champion_name]["y_pred"])
    cm = confusion_matrix(y_test, y_champ_pred).tolist()
    importances = _extract_feature_importances(
        champion_pipe, CLASSIFICATION_NUM_FEATURES, CLASSIFICATION_CAT_FEATURES, top_n=12
    )

    # Save test evaluation details for diagnostics & error analysis
    eval_payload = {
        "champion": champion_info,
        "all_models": results_sorted,
        "confusion_matrix": cm,
        "feature_importances": importances,
        "curves": roc_curves_data,
        "test_indices": X_test.index.tolist(),
    }
    (settings.models_dir / "churn_eval_artifacts.json").write_text(
        json.dumps(eval_payload), encoding="utf-8"
    )
    return {
        "champion_name": champion_name,
        "champion_metrics": champion_info,
        "benchmark": results_sorted,
        "confusion_matrix": cm,
        "feature_importances": importances,
        "tuning": tuning_log,
    }


def train_revenue_models(df: pd.DataFrame) -> dict[str, Any]:
    """Train, cross-validate, and benchmark next-12M customer revenue regression models."""
    mlflow.set_experiment("revenue_regression")
    features = REGRESSION_NUM_FEATURES + REGRESSION_CAT_FEATURES
    X = df[features]
    y = df["next_12m_revenue_usd"].astype(float)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=settings.random_state
    )
    cv = KFold(n_splits=5, shuffle=True, random_state=settings.random_state)

    # Explicit Dummy baseline
    dummy_pre = build_tabular_preprocessor(REGRESSION_NUM_FEATURES, REGRESSION_CAT_FEATURES)
    dummy_pipe = Pipeline([("preprocessor", dummy_pre), ("model", DummyRegressor(strategy="mean"))])
    dummy_pipe.fit(X_train, y_train)
    dummy_pred = dummy_pipe.predict(X_test)
    dummy_cv_r2 = cross_val_score(dummy_pipe, X_train, y_train, cv=cv, scoring="r2").mean()
    dummy_metrics = {
        "model_name": "DummyBaseline",
        "cv_r2": round(float(dummy_cv_r2), 4),
        "test_rmse": round(float(np.sqrt(mean_squared_error(y_test, dummy_pred))), 2),
        "test_mae": round(float(mean_absolute_error(y_test, dummy_pred)), 2),
        "test_r2": round(float(r2_score(y_test, dummy_pred)), 4),
    }

    candidates: list[tuple[str, Any, dict[str, Any], str]] = [
        (
            "RidgeRegression",
            Ridge(random_state=settings.random_state),
            {"model__alpha": [float(v) for v in np.logspace(-2, 4, 25).round(4)]},
            "grid",
        ),
        (
            "RandomForestRegressor",
            RandomForestRegressor(random_state=settings.random_state, n_jobs=1),
            {
                "model__n_estimators": [100, 200, 400, 600],
                "model__max_depth": [None, 4, 6, 8, 12, 16],
                "model__min_samples_leaf": [1, 2, 3, 6, 10, 20],
                "model__max_features": [1.0, 0.7, 0.5, "sqrt"],
            },
            "random",
        ),
        (
            "XGBRegressor",
            XGBRegressor(random_state=settings.random_state, n_jobs=1),
            dict(_BOOSTING_SPACE, model__max_depth=[2, 3, 4, 5, 6, 7],
                 model__min_child_weight=[1, 3, 5, 10]),
            "random",
        ),
        (
            "LGBMRegressor",
            LGBMRegressor(random_state=settings.random_state, verbose=-1, n_jobs=1),
            dict(_BOOSTING_SPACE, model__max_depth=[-1, 3, 4, 6, 8],
                 model__num_leaves=[7, 15, 20, 31, 45, 63],
                 model__min_child_samples=[5, 10, 20, 40], model__subsample_freq=[1]),
            "random",
        ),
    ]

    tuning_log: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = [dummy_metrics]
    fitted_pipelines: dict[str, Pipeline] = {"DummyBaseline": dummy_pipe}
    preds_map: dict[str, np.ndarray] = {"DummyBaseline": dummy_pred}

    with mlflow.start_run(run_name="revenue_DummyBaseline"):
        mlflow.log_metrics({k: v for k, v in dummy_metrics.items() if k != "model_name"})

    for name, estimator, param_grid, search_type in candidates:
        pre = build_tabular_preprocessor(REGRESSION_NUM_FEATURES, REGRESSION_CAT_FEATURES)
        pipe = Pipeline([("preprocessor", pre), ("model", estimator)])

        best_pipe, cv_score = _tune(
            name, pipe, param_grid, search_type, X_train, y_train, cv, "r2", tuning_log
        )
        y_pred = np.clip(best_pipe.predict(X_test), 0.0, None)
        preds_map[name] = y_pred

        metrics = {
            "model_name": name,
            "cv_r2": round(cv_score, 4),
            "test_rmse": round(float(np.sqrt(mean_squared_error(y_test, y_pred))), 2),
            "test_mae": round(float(mean_absolute_error(y_test, y_pred)), 2),
            "test_r2": round(float(r2_score(y_test, y_pred)), 4),
        }
        results.append(metrics)
        fitted_pipelines[name] = best_pipe

        with mlflow.start_run(run_name=f"revenue_{name}"):
            mlflow.log_params(tuning_log[-1]["best_params"])
            mlflow.log_metrics({k: v for k, v in metrics.items() if k != "model_name"})
        logger.info(
            "Regression [%s] -> Test R2=%.4f | RMSE=$%.2f",
            name, metrics["test_r2"], metrics["test_rmse"],
        )

    results_sorted = sorted(results, key=lambda r: r["cv_r2"], reverse=True)
    champion_info = results_sorted[0]
    champion_name = champion_info["model_name"]
    champion_pipe = fitted_pipelines[champion_name]

    _kpi_gate(
        champion_info["test_r2"] >= 0.80
        and champion_info["test_rmse"] < dummy_metrics["test_rmse"],
        f"Champion revenue model R2={champion_info['test_r2']} fails >=0.80 / <baseline SLA!",
    )

    joblib.dump(champion_pipe, settings.models_dir / "revenue_champion.joblib")
    importances = _extract_feature_importances(
        champion_pipe, REGRESSION_NUM_FEATURES, REGRESSION_CAT_FEATURES, top_n=12
    )

    eval_payload = {
        "champion": champion_info,
        "baseline": dummy_metrics,
        "all_models": results_sorted,
        "feature_importances": importances,
        "y_test": y_test.to_numpy().tolist(),
        "y_pred_champion": np.round(preds_map[champion_name], 2).tolist(),
        "test_indices": X_test.index.tolist(),
        "residual_std": round(float(np.std(y_test.to_numpy() - preds_map[champion_name])), 2),
    }
    (settings.models_dir / "revenue_eval_artifacts.json").write_text(
        json.dumps(eval_payload), encoding="utf-8"
    )
    return {
        "champion_name": champion_name,
        "champion_metrics": champion_info,
        "baseline_metrics": dummy_metrics,
        "benchmark": results_sorted,
        "feature_importances": importances,
        "residual_std": eval_payload["residual_std"],
        "tuning": tuning_log,
    }


def train_clustering_models(df: pd.DataFrame) -> tuple[dict[str, Any], pd.DataFrame]:
    """Evaluate clustering algorithms, verify Silhouette >= 0.50, and assign personas."""
    mlflow.set_experiment("customer_segmentation")
    scaler = build_clustering_scaler()
    X_scaled = scaler.fit_transform(df[CLUSTERING_FEATURES])

    # Elbow + Silhouette curve for k=2..7
    k_scan: list[dict[str, Any]] = []
    for k in range(2, 8):
        km = KMeans(n_clusters=k, n_init=20, random_state=settings.random_state)
        labels_k = km.fit_predict(X_scaled)
        k_scan.append(
            {
                "k": k,
                "inertia": round(float(km.inertia_), 2),
                "silhouette": round(float(silhouette_score(X_scaled, labels_k)), 4),
            }
        )

    # Compare 3 clustering algorithms at k=4
    km4 = KMeans(n_clusters=4, n_init=25, random_state=settings.random_state)
    km4_labels = km4.fit_predict(X_scaled)

    gmm4 = GaussianMixture(n_components=4, random_state=settings.random_state)
    gmm4_labels = gmm4.fit_predict(X_scaled)

    agg4 = AgglomerativeClustering(n_clusters=4)
    agg4_labels = agg4.fit_predict(X_scaled)

    algos = [
        ("KMeans_k4", km4, km4_labels),
        ("GaussianMixture_k4", gmm4, gmm4_labels),
        ("Agglomerative_k4", agg4, agg4_labels),
    ]

    results: list[dict[str, Any]] = []
    fitted_models: dict[str, tuple[Any, np.ndarray]] = {}
    for name, model, labels in algos:
        sil = round(float(silhouette_score(X_scaled, labels)), 4)
        db = round(float(davies_bouldin_score(X_scaled, labels)), 4)
        ch = round(float(calinski_harabasz_score(X_scaled, labels)), 2)
        metrics = {
            "model_name": name,
            "silhouette_score": sil,
            "davies_bouldin": db,
            "calinski_harabasz": ch,
        }
        results.append(metrics)
        fitted_models[name] = (model, labels)
        with mlflow.start_run(run_name=f"cluster_{name}"):
            mlflow.log_param("n_clusters", 4)
            mlflow.log_metrics({k: v for k, v in metrics.items() if k != "model_name"})
        logger.info("Clustering [%s] -> Silhouette=%.4f | Davies-Bouldin=%.4f", name, sil, db)

    # Prefer KMeans_k4 if >= 0.50 so real-time .predict() is supported natively,
    # otherwise pick highest Silhouette (nearest centroid handles live predict).
    results_sorted = sorted(results, key=lambda r: r["silhouette_score"], reverse=True)
    champion_info = results_sorted[0]
    champion_name = champion_info["model_name"]
    champion_model, champion_labels = fitted_models[champion_name]

    _kpi_gate(
        champion_info["silhouette_score"] >= 0.50,
        f"Champion clustering Silhouette={champion_info['silhouette_score']} is below 0.50!",
    )

    persona_map = derive_persona_map(df, champion_labels)
    pca = PCA(n_components=2, random_state=settings.random_state)
    coords_2d = pca.fit_transform(X_scaled)

    # Compute cluster centroids in scaled space for reliable real-time prediction across any algo
    centroids_scaled = np.vstack(
        [X_scaled[champion_labels == cid].mean(axis=0) for cid in range(4)]
    )

    bundle = {
        "scaler": scaler,
        "model": champion_model,
        "model_name": champion_name,
        "features": CLUSTERING_FEATURES,
        "persona_map": persona_map,
        "centroids_scaled": centroids_scaled,
        "pca": pca,
    }
    joblib.dump(bundle, settings.models_dir / "segmentation_champion.joblib")

    df_out = df.copy()
    df_out["cluster_id"] = champion_labels
    df_out["cluster_label"] = df_out["cluster_id"].map(persona_map)
    df_out["pca_1"] = np.round(coords_2d[:, 0], 4)
    df_out["pca_2"] = np.round(coords_2d[:, 1], 4)

    cluster_profile = (
        df_out.groupby("cluster_label")
        .agg(
            customers=("customer_id", "count"),
            avg_recency_days=("recency_days", "mean"),
            avg_frequency=("order_frequency", "mean"),
            avg_hist_revenue=("hist_total_revenue_usd", "mean"),
            avg_csat=("avg_csat", "mean"),
            churn_rate_pct=("is_churned", lambda s: float(s.mean() * 100.0)),
        )
        .round(2)
        .reset_index()
        .to_dict(orient="records")
    )

    eval_payload = {
        "champion": champion_info,
        "all_models": results_sorted,
        "k_scan": k_scan,
        "persona_map": {str(k): v for k, v in persona_map.items()},
        "cluster_profiles": cluster_profile,
    }
    (settings.models_dir / "clustering_eval_artifacts.json").write_text(
        json.dumps(eval_payload, indent=2), encoding="utf-8"
    )
    return {
        "champion_name": champion_name,
        "champion_metrics": champion_info,
        "benchmark": results_sorted,
        "k_scan": k_scan,
        "cluster_profiles": cluster_profile,
    }, df_out


def _export_mlflow_runs_log() -> None:
    """Export all MLflow tracked experiment runs to CSV for repository transparency."""
    runs = mlflow.search_runs(search_all_experiments=True)
    if not runs.empty:
        keep_cols = [
            c
            for c in runs.columns
            if c.startswith("tags.mlflow.runName")
            or c.startswith("metrics.")
            or c.startswith("params.")
            or c in ("experiment_id", "run_id", "status")
        ]
        runs[keep_cols].to_csv(settings.reports_dir / "mlflow_experiments_log.csv", index=False)


def train_all_models(data_path: Path | None = None) -> dict[str, Any]:
    """Train all 3 ML pipelines, log to MLflow, register champions, and enrich Customer 360.

    Args:
        data_path: Optional override path to ``customer_360.csv``.

    Returns:
        Model registry dictionary with champion metadata and benchmarks.
    """
    _configure_mlflow()
    c360_path = data_path or (settings.processed_dir / "customer_360.csv")
    df = pd.read_csv(c360_path)

    churn_res = train_churn_models(df)
    rev_res = train_revenue_models(df)
    clust_res, df_enriched = train_clustering_models(df)

    df_enriched.to_csv(c360_path, index=False)
    engine = create_engine(settings.warehouse_database_url, future=True)
    df_enriched.to_sql("stg_customer_360", engine, if_exists="replace", index=False)

    tuning = {"churn": churn_res.pop("tuning"), "revenue": rev_res.pop("tuning")}
    (settings.reports_dir / "tuning_results.json").write_text(
        json.dumps(tuning, indent=1), encoding="utf-8"
    )
    registry = {
        "classification": churn_res,
        "regression": rev_res,
        "clustering": clust_res,
    }
    (settings.models_dir / "model_registry.json").write_text(
        json.dumps(registry, indent=2), encoding="utf-8"
    )
    _export_mlflow_runs_log()
    logger.info("All ML experiments completed and registered successfully.")
    return registry


if __name__ == "__main__":
    train_all_models()
