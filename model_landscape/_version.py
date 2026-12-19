"""Single source of truth for the model-landscape package version.

``pyproject.toml`` reads this value at build time, and Lens writers record it
in the ``lens.version`` MLflow tag.
"""

__version__ = "0.3.0"
