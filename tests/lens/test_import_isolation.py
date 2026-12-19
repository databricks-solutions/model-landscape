"""`pip install model-landscape` (no extras) must be enough to use Lens.

The app-only dependencies live in the ``[app]`` extra, so no module under
``model_landscape.lens`` may import them. A subprocess blocks those packages
with a meta-path hook, then imports every Lens module.
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# databricks.sdk is not listed: MLflow 2.x imports it, so it is a transitive core dependency.
APP_ONLY_MODULES = (
    "dash",
    "dash_bootstrap_components",
    "databricks.sql",
    "psycopg",
    "pyspark",
    "shap",
)

_SCRIPT = textwrap.dedent(
    """
    import importlib
    import importlib.abc
    import pkgutil
    import sys

    BLOCKED = {blocked!r}


    class BlockAppDependencies(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path, target=None):
            if any(fullname == name or fullname.startswith(name + ".") for name in BLOCKED):
                raise ImportError(f"blocked app-only dependency: {{fullname}}")
            return None


    for name in list(sys.modules):
        if any(name == blocked or name.startswith(blocked + ".") for blocked in BLOCKED):
            del sys.modules[name]
    sys.meta_path.insert(0, BlockAppDependencies())

    import model_landscape.lens as lens
    from model_landscape.lens.classifier import roc_auc  # noqa: F401

    imported = []
    for module in pkgutil.walk_packages(lens.__path__, prefix="model_landscape.lens."):
        importlib.import_module(module.name)
        imported.append(module.name)

    leaked = sorted(
        name
        for name in sys.modules
        if any(name == blocked or name.startswith(blocked + ".") for blocked in BLOCKED)
    )
    assert not leaked, leaked
    print(len(imported))
    """
)


def test_lens_imports_without_app_only_dependencies() -> None:
    result = subprocess.run(
        [sys.executable, "-c", _SCRIPT.format(blocked=APP_ONLY_MODULES)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert int(result.stdout.strip().splitlines()[-1]) > 20
