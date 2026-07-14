# Databricks notebook source
# ruff: noqa: E402, F821  # Databricks notebook: cell-split imports + injected `dbutils`
# MAGIC %md
# MAGIC # Run the model-landscape pytest suite on Databricks (serverless)
# MAGIC
# MAGIC Thin runner invoked by the `model-landscape-tests` job (`resources/tests_job.yml`). The test modules
# MAGIC live as `.py` files under `tests/`; this notebook copies the repo to local disk, installs the package
# MAGIC (+ mlflow-lens sub-package) + pytest, then drives `pytest`. `repo_root` is `${workspace.file_path}`.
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

# Install the package + the mlflow-lens workspace sub-package (test_data_generator imports it)
# from the local-disk copy, plus test deps.
subprocess.check_call(
    [
        sys.executable,
        "-m",
        "pip",
        "install",
        "-q",
        local_root,
        f"{local_root}/mlflow-lens",
        "pytest>=8.3,<10.0",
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
    retcode = pytest.main(["tests", "-v", "--tb=short", "-p", "no:cacheprovider"])
output = buf.getvalue()
print(output)

# COMMAND ----------

# Surface a compact result. On failure, extract the FAILURES/ERRORS section (not trailing warnings).
status = "PASSED" if int(retcode) == 0 else "FAILED"
detail = output[-2500:]
for marker in ("= FAILURES =", "= ERRORS ="):
    if int(retcode) != 0 and marker in output:
        start = output.index(marker)
        end = output.index("warnings summary") if "warnings summary" in output else len(output)
        detail = output[start:end][:3500]
        break
# Always include the short test summary line
summary_line = ""
for line in output.splitlines():
    if " passed" in line or " failed" in line or " error" in line:
        summary_line = line

result = f"{status} (exit {int(retcode)})\n{summary_line}\n\n{detail}"
if int(retcode) != 0:
    raise Exception(result)  # fail the task so CI reflects test failures
dbutils.notebook.exit(result)
