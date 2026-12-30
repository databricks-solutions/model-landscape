from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from model_landscape import _dev


@pytest.fixture()
def hook_repo(tmp_path, monkeypatch):
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    source = Path(__file__).resolve().parents[1]
    if not shutil.which("git") or not (source / ".githooks").is_dir():
        pytest.skip("Hook tests require git and the repository .githooks directory")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    hooks = tmp_path / ".githooks"
    hooks.mkdir()
    for name in ("pre-commit", "pre-push"):
        shutil.copy(source / ".githooks" / name, hooks / name)
    monkeypatch.setattr(_dev, "__file__", str(tmp_path / "model_landscape/_dev.py"))
    return tmp_path


def test_init_hooks_is_idempotent(hook_repo):
    for _ in range(2):
        assert _dev.init_hooks() == 0
        result = subprocess.run(
            ["git", "-C", str(hook_repo), "config", "--get", "core.hooksPath"],
            check=True,
            capture_output=True,
            text=True,
        )
        assert result.stdout.strip() == ".githooks"


def test_init_hooks_missing_git(monkeypatch):
    monkeypatch.setattr(_dev.shutil, "which", lambda _: None)
    assert _dev.init_hooks() == 1


def test_init_hooks_missing_directory(hook_repo):
    shutil.rmtree(hook_repo / ".githooks")
    assert _dev.init_hooks() == 1


@pytest.mark.parametrize("frozen", [False, True])
def test_pre_push_requires_opt_in_and_propagates_failure(hook_repo, frozen):
    scripts = hook_repo / "scripts"
    scripts.mkdir()
    check = scripts / "check.sh"
    check.write_text('#!/usr/bin/env bash\nprintf "%s" "$*" > check-args\nexit 7\n')
    check.chmod(0o755)
    env = dict(os.environ, MODEL_LANDSCAPE_CHECK_ON_PUSH="0")
    hook = ["bash", ".githooks/pre-push"]
    assert subprocess.run(hook, cwd=hook_repo, env=env).returncode == 0
    assert not (hook_repo / "check-args").exists()
    env.update(MODEL_LANDSCAPE_CHECK_ON_PUSH="1", MODEL_LANDSCAPE_CHECK_FROZEN=str(int(frozen)))
    assert subprocess.run(hook, cwd=hook_repo, env=env).returncode == 7
    assert (hook_repo / "check-args").read_text() == ("--frozen" if frozen else "")


@pytest.mark.parametrize("failure_at", [0, 1, 2, 3])
def test_pre_commit_freezes_every_uv_command(hook_repo, failure_at):
    staged = hook_repo / "example.py"
    staged.write_text("x = 1\n")
    subprocess.run(["git", "add", "example.py"], cwd=hook_repo, check=True)
    lock = hook_repo / "uv.lock"
    lock.write_text("original lockfile\n")
    bin_dir = hook_repo / "bin"
    bin_dir.mkdir()
    uv = bin_dir / "uv"
    uv.write_text(
        "#!/usr/bin/env bash\n"
        'echo "$*" >> uv-calls\n'
        'if [[ " $* " != *" --frozen "* ]]; then\n'
        '    echo "rewritten by local index" > uv.lock\n'
        "    exit 99\n"
        "fi\n"
        f"if [[ $(wc -l < uv-calls) -eq {failure_at} ]]; then exit 7; fi\n"
    )
    uv.chmod(0o755)
    env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"])
    result = subprocess.run(["bash", ".githooks/pre-commit"], cwd=hook_repo, env=env)
    assert (result.returncode == 0) == (failure_at == 0)
    calls = (hook_repo / "uv-calls").read_text().splitlines()
    expected = [
        "run --frozen --quiet --extra dev ruff --version",
        "run --frozen --quiet --extra dev ruff check --force-exclude --fix --exit-non-zero-on-fix example.py",
        "run --frozen --quiet --extra dev ruff format --force-exclude --check example.py",
    ]
    assert calls == expected[: failure_at or 3]
    assert lock.read_text() == "original lockfile\n"


def test_pre_commit_skips_uv_without_staged_python(hook_repo):
    result = subprocess.run(
        ["bash", ".githooks/pre-commit"], cwd=hook_repo, capture_output=True, text=True
    )
    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr == ""
