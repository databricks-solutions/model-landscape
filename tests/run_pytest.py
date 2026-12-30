# Databricks notebook source
# ruff: noqa: E402, F821  # Databricks notebook: cell-split imports + injected `dbutils`
# MAGIC %md
# MAGIC # Run the pytest suite on Databricks (serverless)
# MAGIC
# MAGIC Thin runner invoked by the `model-landscape-tests` job (`resources/tests_job.yml`). The test modules
# MAGIC live as `.py` files under `tests/` (app tests plus the Lens SDK tests in `tests/lens/`); this
# MAGIC notebook copies the repo to local disk, installs the package with its app/shap extras and the test
# MAGIC dependencies, then runs the suite.
# MAGIC `repo_root` is `${workspace.file_path}`.
# MAGIC
# MAGIC **Why copy to local disk?** The Databricks workspace filesystem intercepts files carrying the
# MAGIC `# Databricks notebook source` header and refuses to import them as plain modules
# MAGIC (`tutorial/_resources/data_generator.py` is one). Running from a local-disk copy makes them import
# MAGIC normally, and also avoids the read-only-bytecode issue on /Workspace.

# COMMAND ----------

import os
import shutil
import subprocess
import sys
import tempfile

repo_root = dbutils.widgets.get("repo_root")
os.environ["MODEL_LANDSCAPE_REQUIRE_SPARK"] = dbutils.widgets.get("MODEL_LANDSCAPE_REQUIRE_SPARK")

# Copy the repo to ephemeral local disk (skip heavy / irrelevant dirs).
local_root = tempfile.mkdtemp(prefix="ml_tests_")
shutil.copytree(
    repo_root,
    local_root,
    dirs_exist_ok=True,
    ignore=shutil.ignore_patterns(
        ".git",
        "site",
        "build",
        "dist",
        "mlruns",
        "*.egg-info",
        "__pycache__",
        ".venv",
        "node_modules",
    ),
)
print("Copied repo to:", local_root)

# Install the package with the app and shap extras from the local-disk copy,
# plus the test-only part of [dev]. Not [dev] itself: its spark extra would
# replace serverless's own PySpark client with the PyPI wheel.
subprocess.check_call(
    [
        sys.executable,
        "-m",
        "pip",
        "install",
        "-q",
        f"{local_root}[app,shap]",
        "pytest>=8.3,<10.0",
        "xgboost>=2.0,<4.0",
        "lightgbm>=4.0,<5.0",
    ]
)

# COMMAND ----------

import contextlib
import io

import pytest

sys.dont_write_bytecode = True
os.chdir(local_root)
print("Running pytest from:", os.getcwd())

buf = io.StringIO()
with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
    # Keep tests in the notebook process for its active serverless Spark session.
    retcode = int(pytest.main(["tests", "-v", "--tb=short", "-p", "no:cacheprovider"]))
output = buf.getvalue()
print(output)

# COMMAND ----------

# Surface a compact result. On failure, extract the FAILURES/ERRORS section (not trailing warnings).
status = "PASSED" if int(retcode) == 0 else "FAILED"
detail = output[-2500:]
for marker in ("= FAILURES =", "= ERRORS ="):
    if int(retcode) != 0 and marker in output:
        start = output.index(marker)
        end = output.find("warnings summary", start)
        if end == -1:
            end = len(output)
        detail = output[start:end][:3500]
        break
# Include the pytest summary lines
summary_lines = []
for line in output.splitlines():
    if " passed" in line or " failed" in line or " error" in line:
        summary_lines.append(line)

summary = "\n".join(summary_lines)
result = f"{status} (exit {int(retcode)})\n{summary}\n\n{detail}"
if int(retcode) != 0:
    raise Exception(result)  # fail the task so CI reflects test failures
dbutils.notebook.exit(result)
