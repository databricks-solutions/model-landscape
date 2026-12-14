"""The app and the SDK each ship a copy of the drift engine.

The app does not depend on mlflow-lens at runtime, so the PSI / JS / KL
engine is duplicated on purpose. This test keeps the two copies identical.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_COPY = ROOT / "model_landscape" / "analytics" / "drift.py"
SDK_COPY = ROOT / "mlflow-lens" / "src" / "mlflow_lens" / "analytics" / "drift.py"


def test_app_and_sdk_drift_engines_are_identical() -> None:
    assert APP_COPY.read_bytes() == SDK_COPY.read_bytes(), (
        f"{APP_COPY.relative_to(ROOT)} and {SDK_COPY.relative_to(ROOT)} have diverged; "
        "apply the same change to both files."
    )
