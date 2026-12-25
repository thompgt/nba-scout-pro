"""MLflow experiment tracking for the pipeline's models (archetypes, true impact). Free, local, no account.

Every `build_gold` run becomes one MLflow run, with a nested run per model and season holding its
parameters, fit metrics, outputs and (for archetypes) a registered model version. The run is tagged with
the Iceberg snapshot id of each silver table it read, so any result can be traced to its exact input data.

Storage defaults to `<lake>/mlflow.db` (runs) and `<lake>/mlartifacts/` (files); override with
MLFLOW_TRACKING_URI. Set NBA_MLFLOW=0 to turn tracking off. Browse runs with:

    mlflow ui --backend-store-uri sqlite:///lake/mlflow.db

All helpers are no-ops when no run is active, so model code can call them unconditionally.
"""
from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path

import pandas as pd

from .config import Settings

log = logging.getLogger(__name__)
EXPERIMENT = "nba-scout-gold"


def enabled() -> bool:
    return os.getenv("NBA_MLFLOW", "1").strip().lower() not in ("0", "false", "no", "off")


def _mlflow():
    import mlflow  # imported lazily: it is slow to import and only needed when tracking

    return mlflow


def _active() -> bool:
    return enabled() and _mlflow().active_run() is not None


def configure(settings: Settings) -> None:
    mlflow = _mlflow()
    uri = os.getenv("MLFLOW_TRACKING_URI") or f"sqlite:///{settings.lake_root.joinpath('mlflow.db').as_posix()}"
    mlflow.set_tracking_uri(uri)
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        artifacts = settings.lake_root / "mlartifacts"
        artifacts.mkdir(parents=True, exist_ok=True)
        mlflow.create_experiment(EXPERIMENT, artifact_location=artifacts.as_uri())
    mlflow.set_experiment(EXPERIMENT)


def snapshot_tags(catalog, identifiers: list[str]) -> dict[str, str]:
    """Iceberg snapshot id per input table: the data version this run was trained on."""
    tags = {}
    for ident in identifiers:
        if catalog.table_exists(ident):
            snap = catalog.load_table(ident).current_snapshot()
            tags[f"snapshot.{ident}"] = str(snap.snapshot_id) if snap else "empty"
    return tags


@contextmanager
def pipeline_run(settings: Settings, tags: dict[str, str] | None = None) -> Iterator[None]:
    if not enabled():
        yield
        return
    configure(settings)
    mlflow = _mlflow()
    with mlflow.start_run(run_name="gold", tags=tags or {}) as run:
        log.info("mlflow: tracking run %s in %s", run.info.run_id, mlflow.get_tracking_uri())
        yield


def child_run(name: str, tags: dict[str, str] | None = None):
    """Nested run under the active pipeline run (no-op without one)."""
    if not _active():
        return nullcontext()
    return _mlflow().start_run(run_name=name, nested=True, tags=tags or {})


def log_params(params: dict) -> None:
    if _active():
        _mlflow().log_params({k: str(v) for k, v in params.items()})


def log_metrics(metrics: dict[str, float], step: int | None = None) -> None:
    if _active():
        _mlflow().log_metrics({k: float(v) for k, v in metrics.items() if pd.notna(v)}, step=step)


def log_frame(df: pd.DataFrame, filename: str) -> None:
    """Store a model's output table as a Parquet artifact of the active run."""
    if not _active():
        return
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / filename
        df.to_parquet(path, index=False)
        _mlflow().log_artifact(str(path))


def log_sklearn(model, name: str, registered_name: str, example: pd.DataFrame) -> None:
    """Log a fitted scikit-learn model and register it as a new version of `registered_name`."""
    if not _active():
        return
    import sklearn

    _mlflow().sklearn.log_model(model, name=name, registered_model_name=registered_name,
                                input_example=example, pip_requirements=[f"scikit-learn=={sklearn.__version__}"])
