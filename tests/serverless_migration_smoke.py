# Databricks notebook source
# ruff: noqa: E402, F821
# Test-branch-only harness; run with a dedicated schema and synthetic temp views.
import contextlib
import dataclasses
import io
import json
import os
import sys

repo_root = dbutils.widgets.get("repo_root")
warehouse_id = dbutils.widgets.get("warehouse_id")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
principal = dbutils.widgets.get("principal_client_id")
# Keep test-only grant statements within the requested namespace and identity.
import re

assert all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", name) for name in (catalog, schema))
assert re.fullmatch(r"[0-9a-fA-F-]{36}", principal)
os.chdir(repo_root)
sys.path.insert(0, repo_root)
sys.dont_write_bytecode = True
os.environ["MODEL_LANDSCAPE_REQUIRE_SPARK"] = "1"

import pytest
from pyspark.sql.utils import is_remote

from model_landscape.services.control_plane import build_repository
from model_landscape.services.spark_refresh import SparkRefreshRepository

assert is_remote(), "The smoke test must use Spark Connect/serverless"
repository = build_repository(
    warehouse_id=warehouse_id,
    catalog=catalog,
    schema=schema,
    use_lakebase_read_model=False,
)
repository.ensure_control_plane(create_catalog=False)
repository._warehouse.execute(f"GRANT USE CATALOG ON CATALOG `{catalog}` TO `{principal}`")
repository._warehouse.execute(
    f"GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA `{catalog}`.`{schema}` TO `{principal}`"
)

captured = []
original = SparkRefreshRepository.build_daily_profiles


def capture(self, *args, **kwargs):
    result = original(self, *args, **kwargs)
    captured.append(dataclasses.asdict(result))
    return result


buffer = io.StringIO()
with pytest.MonkeyPatch.context() as patch:
    patch.setattr(SparkRefreshRepository, "build_daily_profiles", capture)
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = pytest.main(
            [
                "tests/test_spark_refresh.py",
                "-q",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                "-k",
                "build_daily_profiles or daily_numeric_feature or daily_classification_metrics",
            ]
        )
result = {
    "pytest_exit_code": int(code),
    "output": buffer.getvalue(),
    "profiles": captured,
    "is_remote": is_remote(),
}
if int(code):
    raise RuntimeError(json.dumps(result, default=str))
dbutils.notebook.exit(json.dumps(result, default=str))
