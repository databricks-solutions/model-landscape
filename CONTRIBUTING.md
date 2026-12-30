# Contributing to Model Landscape

This repository is maintained by Databricks and intended for contributions from Databricks Field Engineers. While the repository is public and meant to accelerate machine learning projects that use Databricks, external contributions are not currently accepted. Feel free to open an issue with requests or suggestions.

## Code Standards

- **Python**: Follow PEP 8 conventions
- **Documentation**: Add to docs/ folder
- **Type hints**: Include type annotations for public functions
- **Naming**: Use lowercase with hyphens for distribution names (for example `model-landscape`) and lowercase with underscores for Python packages (for example `model_landscape.lens`)

## Local checks and hooks

Run the full check before every PR and paste the summary into the PR:

```bash
scripts/check.sh
# When a uv index mirror differs from the lockfile registry:
scripts/check.sh --frozen
```

The script syncs the package with the dev extra, checks ruff
lint and formatting, checks the SDK and app MLflow integration on the declared
floors and latest MLflow 2.x/3.x in isolated environments, runs the pytest suite
(including the Lens tests in `tests/lens/`), and checks that `docs/api.md` matches the SDK docstrings. Default `--locked` sync verifies the
lock; `--frozen` uses it without registry revalidation. Neither mode updates the
lockfile. Failed steps stop the script and print a failure summary.

Run the MLflow matrix independently (also useful while unrelated root tests fail):

```bash
uv run --frozen --extra dev python scripts/check_mlflow.py
# Single leg:
uv run --frozen --extra dev python scripts/check_mlflow.py --leg mlflow3
```

The matrix prints actual dependency versions and runs every leg even if one
fails. It checks all SDK tests and the app's MLflow discovery/artifact tests;
it does not run Spark tests. Each leg resolves dependencies from the configured
package index without editing `uv.lock` or the project's virtual environment.
`--frozen` on the outer command protects the project lock; the isolated matrix
intentionally resolves the latest release within each supported major.

Install hooks once per clone with `uv run model-landscape-init-hooks`.
The installer sets `core.hooksPath` to `.githooks`, which may bypass a
machine-wide hooks manager (including secret scanning). Check the existing
hook configuration and integrate required organization hooks before installing.
Pre-commit runs ruff on staged Python files. The pre-push check runs against
the current working tree, not the pushed commits. Opt into full pre-push checks:

```bash
MODEL_LANDSCAPE_CHECK_ON_PUSH=1 git push
# Mirror-configured machines:
MODEL_LANDSCAPE_CHECK_ON_PUSH=1 MODEL_LANDSCAPE_CHECK_FROZEN=1 git push
```

## Spark tests on Databricks

The 16 tests in `tests/test_spark_refresh.py` skip when local Spark cannot
start. The existing serverless test job in `resources/tests_job.yml` invokes
`tests/run_pytest.py` for the whole suite. Run an already deployed job
with an explicitly chosen profile:

```bash
databricks bundle run run_tests --profile <profile>
# Add -t warehouse_only when using that bundle target.
```

Include the job result in PRs that change Spark behavior. Local skips do not
verify serverless execution. The job sets `MODEL_LANDSCAPE_REQUIRE_SPARK=1`
through a notebook parameter that the runner exports; unavailable Spark fails
that job instead of skipping coverage.

## Pull Request Process

1. Create a feature branch from `dev`
2. Make your changes with clear, descriptive commits
3. Test your changes against a Databricks workspace
4. Open a PR with:
   - Brief description of the change
   - Any relevant context or motivation
   - Testing performed
5. Address review feedback

## CI availability

GitHub Actions is disabled pending legal approval. PRs must include
`scripts/check.sh` output; GitHub checks do not currently run on PRs. Existing
workflows remain unchanged for when Actions receives approval. Spark tests run
via the Databricks test job described above. Do not enable Actions or change
repository settings as part of a contribution.

## Security

- Never commit credentials, tokens, or sensitive data
- Use synthetic data for examples and tests
- Review changes for potential security issues before submitting

## License

By submitting a contribution, you agree that your contributions will be licensed under the same terms as the project (see [LICENSE.md](LICENSE.md)).

You certify that:
- You have the right to submit the contribution
- Your contribution does not include confidential or proprietary information
- You grant Databricks the right to use, modify, and distribute your contribution
