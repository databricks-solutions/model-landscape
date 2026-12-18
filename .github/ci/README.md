# Hash-locked CI requirements

GitHub Actions installs every third-party Python package from these files with
`pip install --require-hashes`. Nothing is resolved from the index at run time.

| File | Source | Regenerate |
|---|---|---|
| `requirements-ci.txt` | `uv.lock` (all packages, all extras, minus pyspark) | `uv export --frozen --all-packages --all-extras --no-emit-workspace --prune pyspark --format requirements-txt -o .github/ci/requirements-ci.txt` |
| `requirements-runtime.txt` | `uv.lock` (runtime only) | `uv export --frozen --all-packages --no-emit-workspace --format requirements-txt -o .github/ci/requirements-runtime.txt` |
| `build-requirements.txt` | `build-requirements.in` | see the file header |
| `uv-requirements.txt` | `uv-requirements.in` | see the file header |
| `audit-requirements.txt` | `audit-requirements.in` | see the file header |

- After any `uv.lock` change, including Dependabot `uv` PRs, re-run the two
  `uv export` commands and commit the result. The `lockfile-sync` CI job fails
  until you do.
- Compile the three tool files with `--exclude-newer` set to seven days before
  today, so new releases wait out the same cooldown Dependabot uses. Keep
  `setuptools` in `build-requirements.in` at the version in `uv.lock`.
- Dependabot does not update the three tool files; bump them by hand.
- `pyspark` is pruned from `requirements-ci.txt`. It publishes only a 450 MB
  sdist, so leaving it out keeps every CI install wheels-only. The Spark tests
  skip in GitHub Actions (`pytest.importorskip`) and run on Databricks through
  `resources/tests_job.yml`, which sets `MODEL_LANDSCAPE_REQUIRE_SPARK=1`.
