# Releasing model-landscape

`model-landscape` (the app plus the Lens SDK, one package) ships through
GitHub Releases, not PyPI. GitHub Actions is disabled pending legal approval.
Build and publish manually until approval; the release workflow
(`.github/workflows/release.yml`) is kept for future use.

Releases up to 0.2.0 shipped the SDK as a separate `mlflow-lens` wheel tagged
`mlflow-lens-vX.Y.Z`. That package is deprecated; new releases use plain
`vX.Y.Z` tags.

## Cut a release

1. **Decide the version** following [SemVer](https://semver.org/). Patch
   bumps for bugfixes, minor for backward-compatible features, major for
   breaking changes.

2. **Bump the version** in `model_landscape/_version.py`, the only version
   source (`pyproject.toml` reads it at build time), on a feature branch:

   ```python
   __version__ = "0.3.0"
   ```

   Update `EXPECTED_VERSION` in `tests/test_package_metadata.py` and date the
   release in [the changelog](changelog.md). Open a PR into `dev`, get
   review, merge.

3. **Merge `dev` into `main`** via PR when the release is ready to cut.

4. **Tag `main`** with the version:

   ```bash
   git checkout main && git pull
   git tag v0.3.0
   git push origin v0.3.0
   ```

5. **Build, validate, and publish manually** from the tagged checkout:

   ```bash
   scripts/check.sh  # use --frozen for a configured registry mirror
   uv build --out-dir dist/release
   uvx twine check dist/release/*
   uv venv /tmp/model-landscape-release-smoke
   uv pip install --python /tmp/model-landscape-release-smoke/bin/python dist/release/*.whl
   /tmp/model-landscape-release-smoke/bin/python -c 'import model_landscape.lens'
   uv pip install --python /tmp/model-landscape-release-smoke/bin/python "$(ls dist/release/*.whl)[app]"
   /tmp/model-landscape-release-smoke/bin/python -c 'from model_landscape.app import create_app'
   (cd dist/release && shasum -a 256 *.whl *.tar.gz > SHA256SUMS)
   gh release create v0.3.0 dist/release/*.whl dist/release/*.tar.gz \
     dist/release/SHA256SUMS --generate-notes --title "model-landscape 0.3.0"
   ```

   Use an empty `dist/release` directory and a fresh smoke-test environment.
   The first smoke import runs before the `[app]` extra is installed, so it
   proves Lens works with core dependencies only. Confirm `_version.py`
   matches the tag before publishing. Attach the wheel, sdist, and
   `SHA256SUMS`; generated release notes describe merged PRs.

6. **Verify the release**: open
   [/releases](https://github.com/databricks-solutions/model-landscape/releases),
   click the new release, and confirm the three artifacts are attached and
   the install line in the body matches the tag:

   ```bash
   pip install "https://github.com/databricks-solutions/model-landscape/releases/download/v0.3.0/model_landscape-0.3.0-py3-none-any.whl"
   ```

## Pre-flight checks

PR and tag pushes do not currently trigger builds. Include `scripts/check.sh`
output in PRs and run the manual packaging and smoke-install checks above before
publishing. After Actions approval, the release workflow can provide its
configured PR and tag checks.

## If something goes wrong

- **Tag/version mismatch**: check the tag manually until Actions approval. The
  future workflow will fail the build step if the tag (`vX.Y.Z`) doesn't
  match `_version.py`. Delete the bad tag (`git push --delete origin vX.Y.Z`),
  fix `_version.py`, and re-tag.

- **Release published with broken artifacts**: GitHub Releases are
  immutable in spirit but mutable in practice. Edit the release on GitHub
  to mark it as a draft or pre-release, fix the code, bump to the next
  patch version, and re-release. Don't reuse the same version number.

- **Need to yank a release**: edit the release on GitHub and tick "Mark as
  pre-release" + add a `YANKED:` note to the body. Users with the URL
  pinned will still install it; downstream PRs should bump past it.
