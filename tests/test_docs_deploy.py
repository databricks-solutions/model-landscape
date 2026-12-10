from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def docs_repo(tmp_path):
    repo = tmp_path / "repo"
    scripts = repo / "scripts"
    scripts.mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "scripts/deploy_docs.sh", scripts)
    (repo / "docs").mkdir()
    (repo / "docs/_build_gallery.py").write_text(
        "from pathlib import Path\nPath('docs/generated.md').touch()\n"
    )
    (repo / "mkdocs.yml").write_text("site_name: Test\n")
    (repo / "README.md").write_text("Test\n")
    (repo / "mlflow-lens/src").mkdir(parents=True)
    (repo / "mlflow-lens/README.md").write_text("SDK\n")
    commands = tmp_path / "bin"
    commands.mkdir()
    uv = commands / "uv"
    uv.write_text('#!/bin/bash\nprintf "%s\\n" "$TEST_PYTHON"\n')
    uv.chmod(0o755)
    git = commands / "git"
    git.write_text('#!/bin/bash\ntouch "$TEST_GIT_CALLED"\nexit 99\n')
    git.chmod(0o755)
    modules = tmp_path / "modules"
    modules.mkdir()
    (modules / "mkdocs.py").write_text(
        "import os, sys\n"
        "from pathlib import Path\n"
        "assert sys.argv[1:] == ['build', '--strict']\n"
        "assert Path('docs/generated.md').exists()\n"
        "assert Path('README.md').exists()\n"
        "assert Path('mlflow-lens/README.md').exists()\n"
        "assert Path('mlflow-lens/src').is_dir()\n"
        "sys.exit(7) if os.environ.get('TEST_BUILD_FAIL') else None\n"
        "Path('site').mkdir()\n"
        "Path('site/index.html').write_text('Site')\n"
    )
    staging = tmp_path / "staging"
    staging.mkdir()
    env = dict(
        os.environ,
        PATH=f"{commands}{os.pathsep}{os.environ['PATH']}",
        PYTHONPATH=str(modules),
        TMPDIR=str(staging),
        TEST_PYTHON=sys.executable,
        TEST_GIT_CALLED=str(tmp_path / "git-called"),
    )
    return repo, env, staging


@pytest.mark.parametrize(
    "arguments",
    [
        ["--dry-run"],
        ["--remote", "https://github.com/example/docs.git", "--dry-run"],
        ["--dry-run", "--remote", "other"],
    ],
)
def test_dry_run_builds_in_temporary_copy_without_git(docs_repo, arguments):
    repo, env, staging = docs_repo
    result = subprocess.run(
        ["/bin/bash", str(repo / "scripts/deploy_docs.sh"), *arguments],
        cwd=staging,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "dry run skipped publishing" in result.stdout
    assert not (repo / "docs/generated.md").exists()
    assert not (repo / "site").exists()
    assert not Path(env["TEST_GIT_CALLED"]).exists()
    assert not list(staging.iterdir())


def test_build_failure_stops_and_cleans_up(docs_repo):
    repo, env, staging = docs_repo
    env["TEST_BUILD_FAIL"] = "1"
    result = subprocess.run(
        ["/bin/bash", str(repo / "scripts/deploy_docs.sh"), "--dry-run"], env=env
    )
    assert result.returncode == 7
    assert not Path(env["TEST_GIT_CALLED"]).exists()
    assert not list(staging.iterdir())


@pytest.mark.parametrize("arguments", [["--unknown"], ["--remote"], ["--remote", "--dry-run"]])
def test_invalid_arguments_fail_before_build(docs_repo, arguments):
    repo, env, staging = docs_repo
    result = subprocess.run(
        ["/bin/bash", str(repo / "scripts/deploy_docs.sh"), *arguments], env=env
    )
    assert result.returncode == 2
    assert not Path(env["TEST_GIT_CALLED"]).exists()
    assert not list(staging.iterdir())
