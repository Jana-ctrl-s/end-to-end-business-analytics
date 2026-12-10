"""Run the full platform end-to-end on the REAL UCI Online Retail II dataset.

Usage::

    python -m scripts.run_real_data path/to/online_retail_II.csv

The CSV is both sheets of ``online_retail_II.xlsx`` concatenated
(https://archive.ics.uci.edu/dataset/502/online+retail+ii).
"""

from __future__ import annotations

import os

# Real-data run configuration (must be set before ``src.config`` is imported).
os.environ.setdefault("FEATURE_CUTOFF_DATE", "2010-12-09")
os.environ.setdefault("ENFORCE_KPI_GATES", "false")
# Historical ECB FX rates on the cutoff date and World Bank GDP growth for 2010.
os.environ.setdefault("FX_API_URL", "https://api.frankfurter.dev/v1/2010-12-09?from=USD")
os.environ.setdefault(
    "WORLDBANK_GDP_URL",
    "https://api.worldbank.org/v2/country/{countries}/indicator/NY.GDP.MKTP.KD.ZG"
    "?format=json&per_page=100&date=2010",
)

import json  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

from src.config import get_logger, settings  # noqa: E402
from src.etl.pipeline import ETLPipeline  # noqa: E402
from src.ingestion.load_real_data import (  # noqa: E402
    apply_real_data_specs,
    load_real_online_retail,
)
from src.ml.evaluate import generate_all_evaluations  # noqa: E402
from src.ml.train import train_all_models  # noqa: E402

logger = get_logger(__name__)


def run_real_data(csv_path: Path) -> dict[str, Any]:
    """Load real data, then run ETL, ML training and evaluation unchanged."""
    t0 = time.perf_counter()
    apply_real_data_specs()
    shutil.rmtree(settings.cache_dir, ignore_errors=True)  # never reuse synthetic-run cache
    for stale in ("mlflow.db",):
        (settings.project_root / stale).unlink(missing_ok=True)

    profile = load_real_online_retail(csv_path)
    etl_report = ETLPipeline().run()
    registry = train_all_models()
    error_analysis = generate_all_evaluations()

    cls_m = registry["classification"]["champion_metrics"]
    rev_m = registry["regression"]["champion_metrics"]
    clu_m = registry["clustering"]["champion_metrics"]
    summary: dict[str, Any] = {
        "dataset": profile["source"],
        "feature_cutoff": settings.feature_cutoff_date,
        "customers_modelled": profile["customers_modelled"],
        "churn_rate_pct": profile["churn_rate_pct"],
        "total_pipeline_duration_seconds": round(time.perf_counter() - t0, 2),
        "etl_duration_seconds": etl_report.pipeline_duration_seconds,
        "etl_error_rate_pct": etl_report.post_cleaning_error_rate_pct,
        "classification_champion": registry["classification"]["champion_name"],
        "classification_test_f1": cls_m["test_f1"],
        "classification_test_roc_auc": cls_m["test_roc_auc"],
        "classification_f1_target_0_82_met": cls_m["test_f1"] >= 0.82,
        "regression_champion": registry["regression"]["champion_name"],
        "regression_test_r2": rev_m["test_r2"],
        "regression_test_rmse": rev_m["test_rmse"],
        "regression_baseline_rmse": registry["regression"]["baseline_metrics"]["test_rmse"],
        "regression_r2_target_0_80_met": rev_m["test_r2"] >= 0.80,
        "clustering_champion": registry["clustering"]["champion_name"],
        "clustering_silhouette": clu_m["silhouette_score"],
        "clustering_silhouette_target_0_50_met": clu_m["silhouette_score"] >= 0.50,
        "error_analysis_summary": error_analysis["classification_error_summary"],
    }
    out = settings.reports_dir / "metrics_summary.json"
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    logger.info("Real-data pipeline finished in %.1fs -> %s",
                summary["total_pipeline_duration_seconds"], out)
    return summary


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m scripts.run_real_data <online_retail_II.csv>")
    print(json.dumps(run_real_data(Path(sys.argv[1])), indent=2))
