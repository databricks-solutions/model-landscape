from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_mlflow.py"


def _module():
    spec = importlib.util.spec_from_file_location("check_mlflow", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_matrix_continues_after_failure_and_uses_isolated_envs(monkeypatch, capsys):
    module = _module()
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=7 if len(calls) == 1 else 0)

    monkeypatch.setattr(module.subprocess, "run", run)
    monkeypatch.setattr(module.sys, "argv", [str(SCRIPT)])
    for variable in ("UV_FROZEN", "UV_LOCKED", "UV_NO_SYNC"):
        monkeypatch.setenv(variable, "1")
    assert module.main() == 1
    assert len(calls) == 3
    for (command, kwargs), requirements in zip(calls, module.LEGS.values()):
        assert "--isolated" in command and "--no-project" in command
        assert all(requirement in command for requirement in requirements)
        assert not {"UV_FROZEN", "UV_LOCKED", "UV_NO_SYNC"} & kwargs["env"].keys()
        assert os.environ["UV_FROZEN"] == "1"
    assert "FAIL: floor (exit 7)" in capsys.readouterr().out


def test_worker_runs_both_suites_after_failure(monkeypatch):
    module = _module()
    calls = []
    monkeypatch.setattr(module.importlib.metadata, "version", lambda _: "test")

    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=1 if len(calls) == 1 else 0)

    monkeypatch.setattr(module.subprocess, "run", run)
    assert module.worker() == 1
    assert "mlflow-lens/tests" in calls[0]
    assert "tests/test_mlflow_roundtrip.py" in calls[1]


def test_unknown_leg_fails_before_running_uv():
    result = subprocess.run(
        ["python3", str(SCRIPT), "--leg", "typo"], capture_output=True, text=True
    )
    assert result.returncode == 2
    assert "invalid choice" in result.stderr
