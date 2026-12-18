"""Compute context tagging for MLflow runs.

Tags the active run with the Databricks cluster ID so the run can be
related to compute records later. This module does not compute DBU or
dollar costs, and neither Lens nor the Model Landscape app joins
these tags against ``system.billing.usage`` today. Treat the tags as
context for your own queries.
"""

from __future__ import annotations

import mlflow

from model_landscape._version import __version__
from model_landscape.lens._config import get_cluster_id, is_on_databricks


def log_cost_context() -> dict[str, str]:
    """Tag the active run with compute context.

    Always sets ``lens.version``. On Databricks clusters, also sets
    ``lens.cluster_id`` and ``lens.cost_eligible``. Off Databricks, only
    ``lens.version`` is set. No cost is computed.

    Returns:
        The dict of tags that were set.
    """
    tags: dict[str, str] = {"lens.version": __version__}

    if not is_on_databricks():
        mlflow.set_tags(tags)
        return tags

    cluster_id = get_cluster_id()
    if cluster_id:
        tags["lens.cluster_id"] = cluster_id
        tags["lens.cost_eligible"] = "true"

    mlflow.set_tags(tags)
    return tags
