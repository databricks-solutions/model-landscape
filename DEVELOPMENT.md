# Development notes

Working notes for the people shipping Model Landscape. Keep it short —
when something becomes long-lived, move it into the docs site
(`docs/`) or `mlflow-lens/RELEASING.md`.

## Checks and automation

GitHub Actions is disabled pending legal approval. Existing workflows remain
unchanged for future use; they do not currently run on PRs or tag pushes.
Every PR must include `scripts/check.sh` output. Use `scripts/check.sh --frozen`
when a configured uv mirror differs from the lockfile registry. The script runs
ruff, both pytest suites, gallery generation, and the strict docs build.

Run `uv run model-landscape-init-hooks` once per clone. Pre-commit keeps ruff;
`MODEL_LANDSCAPE_CHECK_ON_PUSH=1 git push` opts into the full pre-push check.
Add `MODEL_LANDSCAPE_CHECK_FROZEN=1` for mirror-configured machines.

The root suite includes 16 Spark refresh tests that can skip locally. The
existing serverless job (`resources/tests_job.yml`) runs both root and SDK
suites through `tests/run_pytest.py`. Run an already deployed job with
`databricks bundle run run_tests --profile <profile>` (add `-t warehouse_only`
when appropriate). Choose the profile explicitly and include Spark job results
for Spark changes. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Publish documentation without Actions

The default source branch is `dev`. Build and review its docs locally before
publishing the static output to `gh-pages`:

```bash
uv sync --all-packages --extra dev --extra docs --frozen
scripts/deploy_docs.sh --dry-run
scripts/deploy_docs.sh
```

The script runs gallery generation and `mkdocs build --strict` in a temporary
copy, adds `.nojekyll`, and cleans up on exit. It leaves tracked docs/gallery
sources and the working tree unchanged. `--dry-run` stops before any Git remote
access or push. Publishing preserves existing `gh-pages` history and uses a
normal push (no force); a concurrent publisher can cause a rejected push, in
which case run the script again. The first publish creates `gh-pages`.
Publishing refuses uncommitted changes, including staged and untracked files,
and warns when the current branch is not `dev`. Commit or stash changes and
switch to the intended source branch before publishing. Dry runs allow dirty
trees so changes can undergo validation before a commit.

The push remote defaults to `origin`. Choose another remote name or an HTTPS
URL with `--remote` when SSH fails SAML SSO. Authenticate GitHub CLI with the
intended account first (`gh auth login --hostname github.com` if needed), then
select ScottHMcKean and configure gh's HTTPS credential helper:

```bash
gh auth switch --hostname github.com --user ScottHMcKean
gh auth setup-git --hostname github.com
scripts/deploy_docs.sh --remote https://github.com/databricks-solutions/model-landscape.git
```

Use a remote URL without a token and let the credential helper supply it.
Do not put a token in `--remote`: process listings and shell history can expose
it. Authorize the account's credentials for the organization's SAML SSO when
required, and never store tokens in source files.

One-time owner setup (after the first publish creates the branch):

1. Open the repository's **Settings -> Pages**.
2. Set **Source: Deploy from a branch**.
3. Select **gh-pages** and **/ (root)**, then **Save**.
4. Check <https://databricks-solutions.github.io/model-landscape/> and
   <https://databricks-solutions.github.io/model-landscape/getting_started.html>.
   Keep the homepage URL in repository settings pointed at the site root.

Ordinary branch/Jekyll builds require Actions. GitHub's
[July 8, 2024 Pages changelog](https://github.blog/changelog/2024-07-08-pages-legacy-worker-sunset/)
explicitly documents the exception: with Actions unavailable or disabled, a
root `.nojekyll` file bypasses Jekyll and deploys prebuilt static assets directly.
This does not use the retired legacy Pages worker. The
[current publishing-source documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
still describes a Pages deployment workflow even for prebuilt `.nojekyll`
branches; a visible `pages-build-deployment` run alone does not establish that
repository Actions must be enabled for the documented exception. Owner
publication must verify the live result under this repository's policies.
If GitHub blocks that deployment, leave Actions disabled pending legal approval
and report the blocker. Do not change repository settings to enable Actions.
Keep `.github/workflows/docs.yml` unchanged for future approved use.

## Current state

| Branch | Head | Status |
|---|---|---|
| `main` | published code (`_version.py` = `0.1.0`) | stable, no `mlflow-lens-v*` release tag yet |
| `dev` | integration branch | tracks merged feature work |
| `mlflow-lens-evolution` | this branch | doc polish + apx patterns + version bump to `0.2.0`; **not yet merged** |

No GitHub Releases exist yet. The release workflow
(`.github/workflows/mlflow-lens-release.yml`) will, after approval, fire only on
`mlflow-lens-v*` tag push — merging a branch into `main` doesn't ship
anything. Shipping is always a deliberate tag-and-push step.

## Path to the next release (mlflow-lens-v0.2.0)

The full runbook is in [`mlflow-lens/RELEASING.md`](mlflow-lens/RELEASING.md).
The concrete next steps for this product cycle:

1. Open a PR from `mlflow-lens-evolution` into `dev` (or directly to
   `main` if skipping the staging step). It carries the
   `_version.py` bump from `0.1.0` → `0.2.0` along with the panel
   work, docs site, apx pattern adoption, and the ruff format pass.
2. Land the PR through to `main`.
3. From `main`:

   ```bash
   git checkout main && git pull
   git tag mlflow-lens-v0.2.0
   git push origin mlflow-lens-v0.2.0
   ```

4. After Actions approval, the release workflow runs the parity check (passes — `_version.py`
   is `0.2.0`), builds the wheel + sdist, `twine check`s, smoke-installs
   into a clean venv, and publishes the GitHub Release with the wheel,
   sdist, and `SHA256SUMS` attached.

If the parity check fails because `_version.py` and the tag suffix
don't match, the recovery is: delete the bad tag
(`git push --delete origin mlflow-lens-v0.2.0`), fix the version
file, re-tag.

## In flight

- Tutorial smoke-test in a real Databricks workspace
  (`databricks bundle deploy -t warehouse_only` + `databricks bundle run tutorial_mlops`).
- Owner publication and visual review of the docs site using the `gh-pages`
  static publishing steps above while Actions remains disabled.

## Conventions worth keeping

- One coherent stream of work = one feature branch = one PR. Use
  commits within the PR for logical separation (see the
  `feature/split-mlflow-lens` PR shape).
- `databricks bundle deploy` rebuilds the wheel via the `artifacts`
  block — don't run `uv build` manually before deploying.
- The pre-commit hook (`.githooks/pre-commit`) runs ruff against
  staged Python files. Run `uv run model-landscape-init-hooks` once
  per fresh clone to wire it.
- Don't add Databricks-notebook code to `model_landscape/` or
  `mlflow-lens/src/` — those are pure Python packages that ruff lints
  with local checks. Notebooks (`tutorial/`, `notebooks/`) are excluded from lint
  because of `%run` and implicit globals.
