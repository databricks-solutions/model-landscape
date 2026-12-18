"""Spark refresh result types that do not import pyspark.

Kept separate from ``spark_refresh`` so modules that only need the type (the
refresh runner, tests) import without pyspark installed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SparkDailyProfiles:
    daily_quality_profile_rows: list[dict[str, Any]]
    daily_class_quality_profile_rows: list[dict[str, Any]]
    daily_feature_profile_rows: list[dict[str, Any]]
    daily_class_feature_profile_rows: list[dict[str, Any]]
    daily_performance_profile_rows: list[dict[str, Any]]
    daily_label_metric_rows: list[dict[str, Any]]
    performance_bin_specs: dict[str, tuple[float, ...]]
