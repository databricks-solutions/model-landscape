"""Generate ``docs/api.md`` from Lens (`model_landscape.lens`) docstrings.

The docs are plain Markdown rendered by GitHub, so there is no doc-site
plugin to pull signatures at build time. This script writes them into a
checked-in page instead, and ``tests/test_docs.py`` fails when the page is
stale.

Usage:
    uv run python scripts/build_api_docs.py           # rewrite docs/api.md
    uv run python scripts/build_api_docs.py --check   # exit 1 if stale
"""

from __future__ import annotations

import argparse
import importlib
import inspect
import re
import sys
import textwrap
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = REPO_ROOT / "docs" / "api.md"

# (module, title, explicit members or None for every public function defined there)
SECTIONS: list[tuple[str, str, list[str] | None]] = [
    (
        "model_landscape.lens.classifier",
        "Classifier panels",
        [
            "roc_auc",
            "confusion_matrix",
            "precision_recall",
            "classification_report",
            "class_prediction_error",
            "discrimination_threshold",
        ],
    ),
    (
        "model_landscape.lens.regressor",
        "Regressor panels",
        ["prediction_error", "residuals", "alpha_selection"],
    ),
    (
        "model_landscape.lens.model_selection",
        "Model-selection panels",
        ["learning_curve", "validation_curve", "feature_importances", "cv_scores"],
    ),
    ("model_landscape.lens.panels", "Panel artifacts (low-level)", None),
    ("model_landscape.lens.drift", "Training-run drift", None),
    ("model_landscape.lens.summary", "Run summary", None),
]

SECTION_HEADERS = {
    "Args",
    "Arguments",
    "Parameters",
    "Returns",
    "Yields",
    "Raises",
    "Example",
    "Examples",
    "Note",
    "Notes",
}
LIST_SECTIONS = {"Args", "Arguments", "Parameters", "Raises"}
CODE_SECTIONS = {"Example", "Examples"}
ENTRY = re.compile(r"^(\*{0,2}[A-Za-z_][\w.]*)(\s*\([^)]*\))?:\s*(.*)$")


def anchor(name: str) -> str:
    """GitHub heading anchor for a ``### `name` `` heading."""
    return re.sub(r"[^\w\- ]", "", name.lower()).replace(" ", "-")


def _inline(text: str) -> str:
    text = re.sub(r":\w+:`~?([^`]+)`", r"`\1`", text)
    return re.sub(r"``([^`]+)``", r"`\1`", text)


def render_docstring(doc: str | None) -> str:
    if not doc:
        return "_No docstring._"
    lines = inspect.cleandoc(doc).splitlines()
    out: list[str] = []
    section: str | None = None
    body: list[str] = []

    def flush() -> None:
        if section is None:
            text = "\n".join(body).strip()
            if text:
                out.append(_inline(text))
        elif section in CODE_SECTIONS:
            code = textwrap.dedent("\n".join(body)).strip("\n")
            code = "\n".join(
                line.removeprefix(">>> ").removeprefix("... ") for line in code.split("\n")
            )
            out.append(f"**{section}**\n\n```python\n{code}\n```")
        elif section in LIST_SECTIONS:
            items: list[str] = []
            for raw in textwrap.dedent("\n".join(body)).splitlines():
                match = ENTRY.match(raw)
                if match and not raw.startswith(" "):
                    name, kind, desc = match.groups()
                    kind = f" {kind.strip()}" if kind else ""
                    items.append(f"- `{name}`{kind}: {desc}".rstrip())
                elif raw.strip() and items:
                    items[-1] += " " + raw.strip()
            out.append(f"**{section}**\n\n" + _inline("\n".join(items)))
        else:
            text = " ".join(line.strip() for line in body if line.strip())
            out.append(f"**{section}**\n\n{_inline(text)}")

    for line in lines:
        header = line.strip().rstrip(":")
        if line.strip().endswith(":") and header in SECTION_HEADERS and not line.startswith(" "):
            flush()
            section, body = header, []
        else:
            body.append(line)
    flush()
    return "\n\n".join(part for part in out if part.strip())


def _annotation(value: object) -> str:
    if isinstance(value, str):
        return value
    return inspect.formatannotation(value)


def format_signature(func) -> str:
    """Signature as callers see it, with quoted annotations unquoted.

    Panel functions wrapped by ``quickfn`` take the implementation's
    parameters plus keyword-only ``log`` and ``run_id``, and return the figure.
    """
    impl = getattr(func, "__wrapped_impl__", None)
    signature = inspect.signature(impl or func)
    params = list(signature.parameters.values())
    returns = signature.return_annotation
    if impl is not None:
        extra = [
            inspect.Parameter(
                "log", inspect.Parameter.KEYWORD_ONLY, default=False, annotation="bool"
            ),
            inspect.Parameter(
                "run_id", inspect.Parameter.KEYWORD_ONLY, default=None, annotation="str | None"
            ),
        ]
        var_kw = [p for p in params if p.kind is inspect.Parameter.VAR_KEYWORD]
        params = [p for p in params if p.kind is not inspect.Parameter.VAR_KEYWORD] + extra + var_kw
        returns = "plotly.graph_objects.Figure"

    rendered: list[str] = []
    star_done = False
    for param in params:
        if param.kind is inspect.Parameter.KEYWORD_ONLY and not star_done:
            if not any(p.kind is inspect.Parameter.VAR_POSITIONAL for p in params):
                rendered.append("*")
            star_done = True
        prefix = {inspect.Parameter.VAR_POSITIONAL: "*", inspect.Parameter.VAR_KEYWORD: "**"}.get(
            param.kind, ""
        )
        text = prefix + param.name
        if param.annotation is not inspect.Parameter.empty:
            text += f": {_annotation(param.annotation)}"
        if param.default is not inspect.Parameter.empty:
            text += f" = {param.default!r}"
        rendered.append(text)
    tail = "" if returns is inspect.Signature.empty else f" -> {_annotation(returns)}"
    return f"({', '.join(rendered)}){tail}"


def public_functions(module) -> list[str]:
    return [
        name
        for name, obj in inspect.getmembers(module, inspect.isfunction)
        if obj.__module__ == module.__name__ and not name.startswith("_")
    ]


def build() -> str:
    parts = [
        "# Lens API reference",
        "",
        "<!-- Generated by scripts/build_api_docs.py; do not edit by hand. -->",
        "",
        "Every panel function returns a Plotly figure. Pass `log=True` inside an active",
        "MLflow run to log `lens/panels/<type>.json` and an interactive `<type>.html`.",
        "See the [panel gallery](gallery.md) for a rendered example of each panel.",
        "",
    ]
    toc: list[str] = []
    body: list[str] = []
    for module_name, title, members in SECTIONS:
        module = importlib.import_module(module_name)
        names = members if members is not None else public_functions(module)
        toc.append(f"- [{title}](#{anchor(title)}): `{module_name}`")
        body += [f"## {title}", ""]
        if module.__doc__ and members is None:
            body += [_inline(inspect.cleandoc(module.__doc__)), ""]
        for name in names:
            func = getattr(module, name)
            body += [
                f"### `{name}`",
                "",
                f"```python\n{module_name}.{name}{format_signature(func)}\n```",
                "",
                render_docstring(func.__doc__),
                "",
            ]
    return "\n".join(parts + toc + [""] + body).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="exit 1 if docs/api.md is stale")
    args = parser.parse_args(argv)
    content = build()
    if args.check:
        if OUTPUT.read_text() != content:
            print(f"{OUTPUT.relative_to(REPO_ROOT)} is stale; run scripts/build_api_docs.py")
            return 1
        return 0
    OUTPUT.write_text(content)
    print(f"wrote {OUTPUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
