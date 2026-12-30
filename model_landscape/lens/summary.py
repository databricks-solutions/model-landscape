"""Build, cache, and load structured run summaries from MLflow experiments."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import mlflow
import pandas as pd
from mlflow.entities import Run

from model_landscape._version import __version__
from model_landscape.lens._artifacts import log_json_artifact
from model_landscape.lens._compat import has_logged_models

SUMMARY_ARTIFACT_PATH = "lens/summary.json"

_logger = logging.getLogger(__name__)


def log(
    task: str,
    primary_metric: str,
    score: float,
    dataset: str = "",
    notes: str = "",
    extra: dict | None = None,
) -> dict:
    """Log a structured summary artifact to the active MLflow run.

    The summary is stored as a JSON artifact at ``lens/summary.json``
    and enables fast ranking, filtering, and comparison across runs.

    If the active run already has a logged model (MLflow 3.x), its ID is
    written as ``logged_model_id`` (see :func:`_get_logged_model_id`). The
    field is omitted when no model has been logged yet, so call ``log()``
    after logging the model to record it.
    """
    payload: dict = {
        "lens_version": __version__,
        "schema_version": "1",
        "task": task,
        "primary_metric": primary_metric,
        "score": score,
        "dataset": dataset,
        "notes": notes,
    }
    logged_model_id = _active_run_logged_model_id()
    if logged_model_id:
        payload["logged_model_id"] = logged_model_id
    if extra:
        payload.update(extra)

    mlflow.set_tag("lens.version", __version__)
    mlflow.set_tag("lens.has_summary", "true")

    log_json_artifact(payload, artifact_path="lens", filename="summary.json")
    return payload


def build(
    experiment_ids: list[str],
    tags: dict[str, str] | None = None,
    cache_path: str | None = None,
) -> pd.DataFrame:
    """Build or update a summary index for runs across experiments.

    If *cache_path* points to an existing index, only new runs are processed
    (append-only). Returns a DataFrame of all indexed run envelopes.
    """
    cached = load(cache_path) if cache_path else pd.DataFrame()
    cached_run_ids = set(cached["run_id"].tolist()) if not cached.empty else set()

    envelopes: list[dict] = []
    for eid in experiment_ids:
        for run in _search_all_runs(eid, tags):
            if run.info.run_id in cached_run_ids:
                continue
            envelopes.append(_run_to_envelope(run))

    if not envelopes:
        return cached

    new_df = pd.DataFrame(envelopes)
    combined = pd.concat([cached, new_df], ignore_index=True) if not cached.empty else new_df
    return combined


_JSON_COLUMNS = {"metrics", "params", "tags", "summary"}


def cache(index: pd.DataFrame, path: str) -> None:
    """Persist the summary index to a parquet file (append-only semantics).

    Dict columns are serialized as JSON strings to avoid pyarrow struct issues.
    """
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df = index.copy()
    for col in _JSON_COLUMNS:
        if col in df.columns:
            df[col] = df[col].apply(lambda v: json.dumps(v) if isinstance(v, (dict, list)) else v)
    df.to_parquet(path, index=False)


def load(path: str | None) -> pd.DataFrame:
    """Load a previously cached summary index. Returns empty DataFrame if missing."""
    if not path or not Path(path).exists():
        return pd.DataFrame()
    try:
        df = pd.read_parquet(path)
        for col in _JSON_COLUMNS:
            if col in df.columns:
                df[col] = df[col].apply(lambda v: json.loads(v) if isinstance(v, str) else v)
        return df
    except Exception:
        return pd.DataFrame()


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_PAGE_SIZE = 1000

# MLflow's filter grammar has no reliable escape for quotes inside a literal,
# so tag keys and values that could break out of one are rejected.
_UNSAFE_FILTER_CHARS = frozenset("'\"\\`")


def _check_filter_literal(value: str, label: str) -> None:
    if any(char in _UNSAFE_FILTER_CHARS or ord(char) < 32 for char in value):
        raise ValueError(
            f"{label} {value!r} cannot contain quotes, backticks, backslashes, or control characters."
        )


def _search_all_runs(experiment_id: str, tags: dict[str, str] | None = None) -> list[Run]:
    """Paginate through all runs in an experiment, defeating the 1000-run cap."""
    filter_parts: list[str] = []
    if tags:
        for k, v in tags.items():
            _check_filter_literal(str(k), "Tag key")
            _check_filter_literal(str(v), "Tag value")
            filter_parts.append(f"tags.`{k}` = '{v}'")
    filter_string = " AND ".join(filter_parts) if filter_parts else ""

    all_runs: list[Run] = []
    page_token: str | None = None
    while True:
        result = mlflow.tracking.MlflowClient().search_runs(
            experiment_ids=[experiment_id],
            filter_string=filter_string,
            max_results=_PAGE_SIZE,
            page_token=page_token,
        )
        all_runs.extend(result)
        page_token = result.token if hasattr(result, "token") else None
        if not page_token or len(result) < _PAGE_SIZE:
            break

    return all_runs


def _run_to_envelope(run: Run) -> dict:
    """Convert an MLflow Run into a Lens run envelope."""
    info = run.info
    data = run.data

    summary_data = _load_summary_artifact(info.run_id)
    logged_model_id = _get_logged_model_id(run) if has_logged_models() else None

    envelope = {
        "lens_version": __version__,
        "schema_version": "1",
        "run_id": info.run_id,
        "experiment_id": info.experiment_id,
        "run_name": info.run_name or "",
        "status": info.status,
        "start_time": info.start_time,
        "end_time": info.end_time,
        "duration_s": (
            (info.end_time - info.start_time) / 1000.0
            if info.end_time and info.start_time
            else None
        ),
        "indexed_at": datetime.now(timezone.utc).isoformat(),
        "has_lens_artifacts": summary_data is not None,
        "metrics": data.metrics,
        "params": data.params,
        "tags": {k: v for k, v in data.tags.items() if not k.startswith("mlflow.")},
        "summary": summary_data,
    }

    if logged_model_id:
        envelope["logged_model_id"] = logged_model_id

    return envelope


def _load_summary_artifact(run_id: str) -> dict | None:
    """Attempt to download and parse the lens/summary.json artifact from a run."""
    try:
        client = mlflow.tracking.MlflowClient()
        tmp_path = client.download_artifacts(run_id, "lens/summary.json")
        return json.loads(Path(tmp_path).read_text())
    except Exception:
        return None


def _active_run_logged_model_id() -> str | None:
    """Return the logged model ID of the active run, or ``None``."""
    if not has_logged_models():
        return None
    active = mlflow.active_run()
    if active is None:
        return None
    try:
        # Re-fetch: the active Run object does not track outputs logged later.
        run = mlflow.tracking.MlflowClient().get_run(active.info.run_id)
    except Exception:
        _logger.debug("Could not fetch active run %s", active.info.run_id, exc_info=True)
        return None
    return _get_logged_model_id(run)


def _get_logged_model_id(run: Run) -> str | None:
    """Extract the LoggedModel ID for a run, if any.

    MLflow 3.x records logged models in ``run.outputs.model_outputs``; that is
    read first. The legacy ``mlflow.loggedModel*`` run tag is a fallback. Runs
    without outputs (or MLflow 2.x runs, which have no ``outputs`` attribute)
    and without the tag return ``None``.

    When a run has several model outputs, the most recent one is chosen:

    1. Only outputs at the highest ``step`` are considered. ``step`` is the
       training step the model was logged at (``log_model(step=...)``,
       default 0), not a logging order, so a model logged later at a lower
       step loses to one logged earlier at a higher step.
    2. A single output at that step wins without any API call. Ties are broken
       by the latest LoggedModel ``creation_timestamp``, fetched with one
       ``get_logged_model`` call per tied output.
    3. Tied outputs whose lookup fails are skipped. Deleted models are
       detected this way (the store reports them as not found), so they only
       get skipped when their step is tied; nothing is looked up for a single
       top-step output.
    4. If every lookup fails, the last listed output at the highest step is
       returned. Skips and this fallback are logged at debug level.
    """
    model_id = _model_id_from_outputs(run)
    if model_id:
        return model_id
    try:
        for key, val in run.data.tags.items():
            if key.startswith("mlflow.loggedModel"):
                return val
    except Exception:
        pass
    return None


def _model_id_from_outputs(run: Run) -> str | None:
    """Return the most recent model ID from ``run.outputs.model_outputs``."""
    outputs = getattr(run, "outputs", None)
    model_outputs = [
        o for o in (getattr(outputs, "model_outputs", None) or []) if getattr(o, "model_id", None)
    ]
    if not model_outputs:
        return None

    top_step = max(getattr(o, "step", 0) or 0 for o in model_outputs)
    tied = [o for o in model_outputs if (getattr(o, "step", 0) or 0) == top_step]
    if len(tied) == 1:
        return tied[0].model_id

    client = mlflow.tracking.MlflowClient()
    best_id: str | None = None
    best_created = -1
    for output in tied:
        try:
            created = client.get_logged_model(output.model_id).creation_timestamp or 0
        except Exception:
            _logger.debug(
                "Skipping logged model %s: lookup failed or model deleted",
                output.model_id,
                exc_info=True,
            )
            continue
        if created > best_created:
            best_id, best_created = output.model_id, created
    if best_id is None:
        _logger.debug(
            "All logged model lookups failed for run %s; using last output at step %s",
            getattr(getattr(run, "info", None), "run_id", "?"),
            top_step,
        )
        return tied[-1].model_id
    return best_id
