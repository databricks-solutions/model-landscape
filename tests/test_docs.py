"""Docs are plain Markdown rendered by GitHub; keep links and generated pages honest."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MARKDOWN_FILES = sorted(
    [
        *REPO_ROOT.glob("*.md"),
        *(REPO_ROOT / "docs").glob("*.md"),
        *(REPO_ROOT / "mlflow-lens").glob("*.md"),
        *(REPO_ROOT / "tutorial").glob("*.md"),
    ]
)
FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_REF = re.compile(r"<(?:img|a)\b[^>]*?\b(?:src|href)=\"([^\"]+)\"")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.MULTILINE)


def _prose(text: str) -> str:
    return INLINE_CODE.sub("", FENCE.sub("", text))


def github_anchors(path: Path) -> set[str]:
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for heading in HEADING.findall(FENCE.sub("", path.read_text())):
        slug = re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")
        n = counts.get(slug, 0)
        counts[slug] = n + 1
        anchors.add(slug if n == 0 else f"{slug}-{n}")
    return anchors


def _local_refs(path: Path) -> list[str]:
    text = _prose(path.read_text())
    refs = LINK.findall(text) + HTML_REF.findall(text)
    return [ref for ref in refs if not re.match(r"^[a-z][a-z0-9+.-]*:", ref)]


@pytest.mark.parametrize("path", MARKDOWN_FILES, ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_relative_links_and_anchors_resolve(path: Path) -> None:
    broken: list[str] = []
    for ref in _local_refs(path):
        target, _, fragment = ref.partition("#")
        resolved = (path.parent / target).resolve() if target else path
        if not resolved.exists():
            broken.append(f"{ref} (missing file)")
        elif fragment and resolved.suffix == ".md" and fragment not in github_anchors(resolved):
            broken.append(f"{ref} (missing anchor)")
    assert broken == []


def test_docs_do_not_point_at_retired_pages_site() -> None:
    offenders = [
        str(path.relative_to(REPO_ROOT))
        for path in [
            *MARKDOWN_FILES,
            REPO_ROOT / "pyproject.toml",
            REPO_ROOT / "mlflow-lens/pyproject.toml",
        ]
        if "github.io" in path.read_text()
    ]
    assert offenders == []
    assert not (REPO_ROOT / "mkdocs.yml").exists()


def test_api_reference_matches_sdk_docstrings() -> None:
    spec = importlib.util.spec_from_file_location(
        "build_api_docs", REPO_ROOT / "scripts" / "build_api_docs.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert (REPO_ROOT / "docs" / "api.md").read_text() == module.build(), (
        "docs/api.md is stale; run `uv run python scripts/build_api_docs.py`"
    )


def test_gallery_images_exist_for_every_panel_section() -> None:
    page = (REPO_ROOT / "docs" / "gallery.md").read_text()
    images = re.findall(r"!\[[^\]]*\]\((gallery/[\w]+\.png)\)", page)

    assert len(images) == 13
    for image in images:
        assert (REPO_ROOT / "docs" / image).is_file(), image
