from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def git(repo, env, *arguments):
    return subprocess.run(
        ["git", "-C", str(repo), *map(str, arguments)],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def deploy(repo, env, *arguments):
    return subprocess.run(
        ["/bin/bash", str(repo / "scripts/deploy_docs.sh"), *arguments],
        cwd=repo.parent,
        env=env,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def docs_repo(tmp_path):
    repo = tmp_path / "source repo"
    scripts = repo / "scripts"
    scripts.mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "scripts/deploy_docs.sh", scripts)
    (repo / "docs").mkdir()
    (repo / "docs/_build_gallery.py").write_text(
        "import os\n"
        "from pathlib import Path\n"
        "Path(os.environ['TEST_BUILD_MARKER']).touch()\n"
        "Path('docs/generated.md').touch()\n"
    )
    (repo / "mkdocs.yml").write_text("site_name: Test\n")
    (repo / "README.md").write_text("Test\n")
    (repo / "mlflow-lens/src").mkdir(parents=True)
    (repo / "mlflow-lens/README.md").write_text("SDK\n")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "docs-test"\nversion = "0.0.0"\nrequires-python = ">=3.10"\n'
    )
    (repo / ".venv").symlink_to(Path(sys.executable).parent.parent, target_is_directory=True)
    (repo / ".gitignore").write_text(".venv\n")
    site_source = tmp_path / "site-content"
    site_source.mkdir()
    (site_source / "index.html").write_text("Site")
    modules = tmp_path / "modules"
    modules.mkdir()
    (modules / "mkdocs.py").write_text(
        "import os, shutil, sys\n"
        "from pathlib import Path\n"
        "assert sys.argv[1:] == ['build', '--strict']\n"
        "assert Path('docs/generated.md').exists()\n"
        "assert Path('README.md').exists()\n"
        "assert Path('mlflow-lens/README.md').exists()\n"
        "assert Path('mlflow-lens/src').is_dir()\n"
        "if os.environ.get('TEST_BUILD_FAIL'):\n"
        "    sys.exit(7)\n"
        "shutil.copytree(os.environ['TEST_SITE_SOURCE'], 'site')\n"
    )
    staging = tmp_path / "staging"
    staging.mkdir()
    env = dict(
        os.environ,
        PYTHONPATH=str(modules),
        TMPDIR=str(staging),
        UV_OFFLINE="1",
        UV_PROJECT_ENVIRONMENT=str(repo / ".venv"),
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_COUNT="0",
        GIT_ALLOW_PROTOCOL="file",
        GIT_TERMINAL_PROMPT="0",
        TEST_BUILD_MARKER=str(tmp_path / "build-called"),
        TEST_SITE_SOURCE=str(site_source),
    )
    git(repo, env, "init", "--quiet", "--initial-branch=dev")
    git(repo, env, "config", "user.name", "Docs Test")
    git(repo, env, "config", "user.email", "docs@example.test")
    git(repo, env, "add", "--all")
    git(repo, env, "commit", "--quiet", "-m", "Docs source")
    remote = tmp_path / "remote.git"
    git(repo, env, "init", "--quiet", "--bare", remote)
    git(repo, env, "remote", "add", "origin", remote)
    return repo, env, staging, remote


@pytest.mark.parametrize(
    "arguments",
    [
        ["--dry-run"],
        ["--remote", "https://github.com/example/docs.git", "--dry-run"],
        ["--dry-run", "--remote", "other"],
    ],
)
def test_dry_run_builds_in_temporary_copy_without_git(docs_repo, arguments):
    repo, env, staging, remote = docs_repo
    trace = repo.parent / "git-trace"
    env["GIT_TRACE"] = str(trace)
    result = deploy(repo, env, *arguments)
    assert result.returncode == 0, result.stderr
    assert "dry run skipped publishing" in result.stdout
    assert not (repo / "docs/generated.md").exists()
    assert not (repo / "site").exists()
    assert Path(env["TEST_BUILD_MARKER"]).is_file()
    assert not trace.exists()
    assert not list(staging.glob("model-landscape-publish.*"))
    assert git(repo, env, "status", "--porcelain") == ""
    assert git(remote, env, "for-each-ref", "refs/heads") == ""


@pytest.mark.parametrize("dry_run", [False, True])
def test_build_failure_stops_and_cleans_up(docs_repo, dry_run):
    repo, env, staging, remote = docs_repo
    env["TEST_BUILD_FAIL"] = "1"
    result = deploy(repo, env, *(["--dry-run"] if dry_run else []))
    assert result.returncode == 7
    assert git(remote, env, "for-each-ref", "refs/heads") == ""
    assert not list(staging.glob("model-landscape-publish.*"))


@pytest.mark.parametrize("arguments", [["--unknown"], ["--remote"], ["--remote", "--dry-run"]])
def test_invalid_arguments_fail_before_build(docs_repo, arguments):
    repo, env, staging, remote = docs_repo
    result = deploy(repo, env, *arguments)
    assert result.returncode == 2
    assert not Path(env["TEST_BUILD_MARKER"]).exists()
    assert not list(staging.glob("model-landscape-publish.*"))
    assert git(remote, env, "for-each-ref", "refs/heads") == ""


def test_first_publish_creates_parentless_gh_pages_commit(docs_repo):
    repo, env, staging, remote = docs_repo
    result = deploy(repo, env)
    assert result.returncode == 0, result.stderr
    head = git(remote, env, "rev-parse", "gh-pages")
    assert git(remote, env, "rev-list", "--parents", "-n", "1", "gh-pages") == head
    assert git(remote, env, "show", "gh-pages:index.html") == "Site"
    assert git(remote, env, "show", "gh-pages:.nojekyll") == ""
    assert git(remote, env, "log", "-1", "--format=%B", "gh-pages") == "Publish documentation"
    assert git(repo, env, "status", "--porcelain") == ""
    assert git(repo, env, "branch", "--show-current") == "dev"
    assert not list(staging.glob("model-landscape-publish.*"))


def test_second_publish_preserves_history_and_deletes_stale_files(docs_repo):
    repo, env, staging, remote = docs_repo
    site_source = Path(env["TEST_SITE_SOURCE"])
    stale = site_source / "stale.html"
    stale.write_text("Stale")
    first = deploy(repo, env)
    assert first.returncode == 0, first.stderr
    first_head = git(remote, env, "rev-parse", "gh-pages")
    assert "stale.html" in git(remote, env, "ls-tree", "--name-only", "gh-pages").splitlines()
    stale.unlink()
    (site_source / "index.html").write_text("Updated site")
    second = deploy(repo, env, "--remote", str(remote))
    assert second.returncode == 0, second.stderr
    assert git(remote, env, "rev-parse", "gh-pages^") == first_head
    assert git(remote, env, "rev-list", "--count", "gh-pages") == "2"
    assert git(remote, env, "show", "gh-pages:index.html") == "Updated site"
    assert git(remote, env, "ls-tree", "--name-only", "gh-pages").splitlines() == [
        ".nojekyll",
        "index.html",
    ]
    assert git(repo, env, "status", "--porcelain") == ""
    assert not list(staging.glob("model-landscape-publish.*"))


def test_identical_content_does_not_publish_another_commit(docs_repo):
    repo, env, staging, remote = docs_repo
    first = deploy(repo, env)
    assert first.returncode == 0, first.stderr
    first_head = git(remote, env, "rev-parse", "gh-pages")
    second = deploy(repo, env)
    assert second.returncode == 0, second.stderr
    assert "nothing to publish" in second.stdout
    assert git(remote, env, "rev-parse", "gh-pages") == first_head
    assert git(remote, env, "rev-list", "--count", "gh-pages") == "1"
    assert git(repo, env, "status", "--porcelain") == ""
    assert not list(staging.glob("model-landscape-publish.*"))


def test_non_fast_forward_push_leaves_concurrent_publication_untouched(docs_repo):
    repo, env, staging, remote = docs_repo
    first = deploy(repo, env)
    assert first.returncode == 0, first.stderr
    first_head = git(remote, env, "rev-parse", "gh-pages")
    writer = repo.parent / "concurrent-writer"
    git(repo, env, "clone", "--quiet", "--branch", "gh-pages", remote, writer)
    git(writer, env, "config", "user.name", "Other Publisher")
    git(writer, env, "config", "user.email", "other@example.test")
    (writer / "index.html").write_text("Concurrent site")
    git(writer, env, "add", "--all")
    git(writer, env, "commit", "--quiet", "-m", "Concurrent publication")
    concurrent_head = git(writer, env, "rev-parse", "HEAD")
    git(remote, env, "fetch", "--quiet", writer, "HEAD")
    assert git(remote, env, "rev-parse", "gh-pages") == first_head
    template = repo.parent / "git-template"
    hooks = template / "hooks"
    hooks.mkdir(parents=True)
    post_commit = hooks / "post-commit"
    post_commit.write_text(
        '#!/bin/sh\ngit --git-dir="$TEST_REMOTE" update-ref '
        'refs/heads/gh-pages "$TEST_CONCURRENT_HEAD" "$TEST_FIRST_HEAD"\n'
    )
    post_commit.chmod(0o755)
    env.update(
        GIT_CONFIG_COUNT="1",
        GIT_CONFIG_KEY_0="init.templateDir",
        GIT_CONFIG_VALUE_0=str(template),
        TEST_REMOTE=str(remote),
        TEST_CONCURRENT_HEAD=concurrent_head,
        TEST_FIRST_HEAD=first_head,
    )
    Path(env["TEST_SITE_SOURCE"], "index.html").write_text("Losing publication")
    result = deploy(repo, env)
    assert result.returncode != 0
    assert "[rejected]" in result.stderr
    assert "fetch first" in result.stderr or "non-fast-forward" in result.stderr
    assert git(remote, env, "rev-parse", "gh-pages") == concurrent_head
    assert git(remote, env, "rev-parse", "gh-pages^") == first_head
    assert git(remote, env, "show", "gh-pages:index.html") == "Concurrent site"
    assert git(remote, env, "rev-list", "--count", "gh-pages") == "2"
    assert git(repo, env, "status", "--porcelain") == ""
    assert not list(staging.glob("model-landscape-publish.*"))


@pytest.mark.parametrize("change", ["unstaged", "staged", "untracked"])
def test_dirty_tree_refuses_publication_before_build(docs_repo, change):
    repo, env, staging, remote = docs_repo
    source = repo / ("untracked.md" if change == "untracked" else "README.md")
    source.write_text("Uncommitted changes")
    if change == "staged":
        git(repo, env, "add", "README.md")
    elif change == "untracked":
        git(repo, env, "config", "status.showUntrackedFiles", "no")
    result = deploy(repo, env)
    assert result.returncode == 1
    assert "uncommitted changes" in result.stderr
    assert not Path(env["TEST_BUILD_MARKER"]).exists()
    assert git(remote, env, "for-each-ref", "refs/heads") == ""
    assert source.read_text() == "Uncommitted changes"
    assert not list(staging.glob("model-landscape-publish.*"))


def test_dirty_tree_allows_dry_run(docs_repo):
    repo, env, staging, remote = docs_repo
    (repo / "README.md").write_text("Uncommitted changes")
    result = deploy(repo, env, "--dry-run")
    assert result.returncode == 0, result.stderr
    assert "dry run skipped publishing" in result.stdout
    assert Path(env["TEST_BUILD_MARKER"]).is_file()
    assert git(remote, env, "for-each-ref", "refs/heads") == ""
    assert (repo / "README.md").read_text() == "Uncommitted changes"
    assert not list(staging.glob("model-landscape-publish.*"))


@pytest.mark.parametrize("branch", ["dev", "feature/docs"])
def test_publication_warns_only_outside_dev(docs_repo, branch):
    repo, env, staging, remote = docs_repo
    if branch != "dev":
        git(repo, env, "switch", "--quiet", "-c", branch)
    result = deploy(repo, env)
    assert result.returncode == 0, result.stderr
    if branch == "dev":
        assert "Warning:" not in result.stderr
    else:
        assert f"Warning: publishing docs from {branch}; expected dev." in result.stderr
    assert git(remote, env, "show", "gh-pages:index.html") == "Site"
    assert git(repo, env, "status", "--porcelain") == ""
    assert not list(staging.glob("model-landscape-publish.*"))
