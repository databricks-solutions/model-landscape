#!/usr/bin/env python3
"""Check MLflow compatibility in disposable uv environments without changing uv.lock."""

from __future__ import annotations

import argparse
import importlib.metadata
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEGS = {
    "floor": ("mlflow-skinny==2.20.0", "databricks-sql-connector==3.7.5"),
    "mlflow2": ("mlflow-skinny>=2.20,<3", "databricks-sql-connector>=3.7.5,<4"),
    "mlflow3": ("mlflow-skinny>=3,<4", "databricks-sql-connector[pyarrow]>=4,<5"),
}
ROOT_TESTS = [
    "tests/test_mlflow_artifacts.py",
    "tests/test_mlflow_discovery.py",
    "tests/test_mlflow_roundtrip.py",
]


def worker() -> int:
    for package in ("mlflow-skinny", "databricks-sql-connector", "pandas", "plotly"):
        print(f"{package}=={importlib.metadata.version(package)}", flush=True)
    results = []
    for args in (
        ["-c", "mlflow-lens/pyproject.toml", "mlflow-lens/tests"],
        ROOT_TESTS,
    ):
        results.append(
            subprocess.run(
                [sys.executable, "-m", "pytest", *args, "-q", "-rs", "--tb=short"],
                cwd=ROOT,
                check=False,
            ).returncode
        )
    return int(any(results))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--leg", choices=LEGS, help="Run one leg; default: all three")
    parser.add_argument(
        "--python", default=sys.executable, help="Interpreter for isolated environments"
    )
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        return worker()
    results = {}
    for name in [args.leg] if args.leg else LEGS:
        command = [
            "uv",
            "run",
            "--isolated",
            "--no-project",
            "--python",
            args.python,
            "--refresh-package",
            "mlflow-skinny",
            "--refresh-package",
            "databricks-sql-connector",
            "--with-editable",
            str(ROOT),
            "--with-editable",
            f"{ROOT / 'mlflow-lens'}[dev]",
            # SDK cache/export tests need Arrow with either connector major.
            "--with",
            "pyarrow>=14",
            # Keep SHAP's transitive compiler dependencies on Python 3.10+ releases.
            "--with",
            "numba>=0.59",
            "--with",
            "llvmlite>=0.42",
        ]
        for requirement in LEGS[name]:
            command.extend(["--with", requirement])
        command.extend(["python", "-u", str(Path(__file__).resolve()), "--worker"])
        print(f"=== MLflow compatibility: {name} ===", flush=True)
        # uv's project-lock flags must not constrain these deliberately unpinned environments.
        env = {
            k: v for k, v in os.environ.items() if k not in {"UV_FROZEN", "UV_LOCKED", "UV_NO_SYNC"}
        }
        results[name] = subprocess.run(command, cwd=ROOT, env=env, check=False).returncode
    print("\nMLflow compatibility summary:", flush=True)
    for name, code in results.items():
        print(f"{'FAIL' if code else 'PASS'}: {name} (exit {code})", flush=True)
    return int(any(results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
