# Supply-Chain Security Assessment: GitHub Actions Re-enablement

| | |
|---|---|
| **Repository** | https://github.com/databricks-solutions/model-landscape (public) |
| **Branch** | `ci/hardened-gha` (draft PR #75 into default branch `dev`) |
| **Commit** | `11974d0998e9d246af474ff45e62abacd872ccd3` |
| **Date** | 2026-12-18 |
| **Prompt** | Isaac supply-chain analysis prompt V2 (go/hardened-gha) |
| **Analyst** | Claude (via Claude Code) |

Method: static read of the target commit, plus read-only GitHub API GET calls for repo settings and action SHA verification. Nothing from the repository was executed, installed, or built. No PyPI or npm metadata was queried. Lock-level checks were plain text parses of committed files.

Link conventions: target links use `11974d0998e9d246af474ff45e62abacd872ccd3`. Links to the pre-hardening state use `2de0c3a72c4576065d48ce1e28781f579ce80818`, the current head of `dev`, which this PR replaces.

### Changes since previous run (2e0a7e7)

- `codeql.yml` deleted. CodeQL (python and actions) no longer runs on PRs. The repo's default code-scanning setup is `not-configured` (API), so no static analysis runs at all now (Finding 10).
- `pyspark` and `py4j` pruned from `requirements-ci.txt` via `uv export ... --prune pyspark`. CI installs now use `--only-binary=:all:` with no sdist exception. The `--no-build-isolation` flag remains only for building the repo's own two packages (`-e . -e ./mlflow-lens`) against the hash-locked `setuptools`. This resolves the sdist-build residual (Finding 14). Side effect: `dependency-audit.yml` no longer audits `pyspark` 4.2.1 or `py4j` 0.10.9.9 (Finding 9).
- Spark tests skip in GitHub Actions (`pytest.importorskip`) and run only on Databricks through `resources/tests_job.yml` (`MODEL_LANDSCAPE_REQUIRE_SPARK: "1"`). Spark-path code is not exercised by any GitHub CI job (Finding 11).
- `SparkDailyProfiles` moved to `model_landscape/services/spark_profiles.py`. `refresh_job.build_refresh_repository` is now a lazy wrapper that accepts keyword arguments only. Both changes are functional, not security-relevant. Verified by reading the diff and callers.
- `.github/ci/README.md` updated for the pruned export command.
- A copy of the earlier assessment is committed at `.github/SUPPLY_CHAIN_ASSESSMENT.md` (commit 5fc646f). It sits under the CODEOWNERS-protected `/.github/` path (Finding 16).
- Unchanged, verified by `git diff`: `dependabot.yml`, `CODEOWNERS`, `requirements.txt`, `uv.lock`, `dependency-audit.yml`, `mlflow-lens-release.yml`.
- Repo settings re-checked (read-only API): unchanged. See Findings 3 to 6.

---

## 1. Executive Summary

**Overall posture: LOW for the target commit. HIGH for the current `dev` branch, which this PR replaces.**

**Core question: is it safe to re-enable GitHub Actions, and what is needed to do it?**

Yes, for the two merge-check workflows that remain at this commit: `ci.yml` and `dependency-audit.yml`. The rest of the design is what a public repo should use: `pull_request` (not `pull_request_target`), read-only token scopes, no secrets, no self-hosted runners, every action pinned to a full SHA, every CI install hash-locked and wheels-only with no exceptions, `persist-credentials: false` on all checkouts, and the publish workflow disabled.

Re-enabling against the current `dev` branch is **not** safe. `dev` still has the older workflow set, including tag-pinned actions, an unpinned `pip-audit` install, and a tag-triggered release job with `contents: write` that runs a third-party action. The order matters:

1. Merge PR #75, or keep Actions off until it merges.
2. Make CI gate merges before or at enablement. `dev` has no required status checks and does not enforce CODEOWNERS on `.github/`. Required checks are the job names in Recommendations. The CodeQL checks no longer exist.
3. Apply the repo and org settings in Recommendations: default token to read-only, fork-PR approval for all outside contributors, enforced SHA pinning, a verified org allowlist, and a decision on code scanning (Finding 10).
4. Keep `mlflow-lens-release.yml` disabled until its separate release review is complete.
5. Bring `requirements.txt` back in line with `uv.lock` and add it to the lockfile-sync check (Finding 8).
6. Decide how pyspark and py4j are audited now that they are outside `requirements-ci.txt` (Finding 9).

**Can the repo pull or execute attacker-controlled code inside a trusted CI environment?** Only in a limited sense. Fork PRs execute attacker-controlled code (the PR's own tests, scripts, and build backends, plus locked PyPI packages) on GitHub-hosted runners. That environment has no secrets (repo secrets 0, Dependabot secrets 0, runners 0), a read-only `GITHUB_TOKEN`, and no self-hosted or `pull_request_target` path into a privileged context. No internal trust boundary is reached beyond the ephemeral runner VM and its network egress. This holds only while no secrets are added.

**Top urgent items**

1. Do not enable Actions on `dev` before PR #75 merges. The current `dev` workflows use mutable tags and a third-party release action with `contents: write` (Findings 1 and 2).
2. Branch protection on `dev` has no required status checks and `require_code_owner_reviews: false`, so CI and CODEOWNERS review of `.github/` are advisory today (Finding 3).
3. Repo default `GITHUB_TOKEN` permission is `write` (Finding 4). Every workflow here declares its own `permissions:` block, so this is latent, but it should be `read`.
4. With CodeQL removed, no static analysis runs on PRs. Enable the repo's default code-scanning setup (python and actions) or restore a workflow (Finding 10).
5. The committed root `requirements.txt` already differs from `uv.lock` (Finding 8). This PR does not change it, and nothing in CI checks it.

---

## 2. Findings Table

Sorted by severity. "Resolved in target" means the issue exists on `dev` today and is fixed by this commit.

| # | Finding | Severity | Category | Affected File(s) | Remediation |
|---|---|---|---|---|---|
| 1 | `dev` workflows (pre-PR) use mutable tag refs for first- and third-party actions (`actions/checkout@v7`, `actions/upload-artifact@v7`, `actions/download-artifact@v8`, `github/codeql-action/*@v3`, `astral-sh/setup-uv@v7`), install unpinned tools at run time (`uv pip install pip-audit`, `uvx twine check`), and run on a weekly cron. Resolved in target: all 16 remaining refs are SHA-pinned and tools are hash-locked. Still a blocker if Actions is enabled on `dev` before merge. | HIGH (pre-merge state; resolved in target) | Action Pinning / Dependency Pinning | dev: [`dependency-audit.yml#L24`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/dependency-audit.yml#L24), [`#L39`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/dependency-audit.yml#L39), [`#L42`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/dependency-audit.yml#L42), [`mlflow-lens-release.yml#L55`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L55), [`ci.yml#L21`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/ci.yml#L21) | Merge PR #75. Do not enable Actions on `dev` before the merge. After merge, confirm no `@v` tag refs remain (`grep -rn "uses:" .github/workflows`). |
| 2 | `dev` release path (pre-PR): a tag push matching `mlflow-lens-v*` triggers a job with `contents: write` that runs third-party `softprops/action-gh-release@v3` at a mutable tag. No GitHub Environment and no tag ruleset (`/rulesets` returns `[]`; `/tags/protection` returns 404). Resolved in target: the release is `workflow_dispatch`-only and both jobs are `if: false`. | HIGH (pre-merge state; resolved in target) | Release Pipeline | dev: [`mlflow-lens-release.yml#L5-L7`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L5-L7), [`#L84`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L84), [`#L99`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L99); target: [`mlflow-lens-release.yml#L11`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L11), [`#L25`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L25), [`#L98`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L98) | Keep the release disabled until its review. If re-enabled: add a protected GitHub Environment with required reviewers, a tag ruleset for `mlflow-lens-v*`, a SHA-pinned or first-party release method, and build provenance. |
| 3 | Branch protection on `dev` does not gate merges. No required status checks (API: "Required status checks not enabled"). `require_code_owner_reviews: false`, so CODEOWNERS for `/.github/` is not enforced. `enforce_admins: false`. One approving review is enough to change workflow files. | MEDIUM | Other (governance) | [`CODEOWNERS#L11-L13`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/CODEOWNERS#L11-L13); repo settings (API: `branches/dev/protection`) | Add required checks: `Root app tests and lint`, `mlflow-lens tests`, `Docs check`, `Hash-locked requirements match uv.lock`, `Package smoke test`, `pip-audit`. Set `require_code_owner_reviews: true`. Set `enforce_admins: true` if admin bypass is not needed. Consider a ruleset that blocks direct pushes to `dev`. |
| 4 | Repo default `GITHUB_TOKEN` permission is `write` (`default_workflow_permissions: write`). All workflows override this with explicit `permissions:` blocks, so the effective scope is read-only. The default still applies to any future workflow that omits the block. | LOW | Workflow Permissions | [`ci.yml#L13-L14`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L13-L14), [`dependency-audit.yml#L19-L20`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/dependency-audit.yml#L19-L20) | Settings > Actions > General > Workflow permissions: select "Read repository contents and packages permissions". Requires repo admin. |
| 5 | `sha_pinning_required: false` at repo level. Today all 16 `uses:` refs are full-SHA pinned and verified against their tags, but nothing enforces it for future edits. | LOW | Action Pinning | All workflow files; repo setting `actions/permissions` | Enable "Require actions to be pinned to a full-length commit SHA". The Dependabot `github-actions` ecosystem (already configured) keeps the pins current. |
| 6 | Fork-PR approval policy is `first_time_contributors`. Repeat fork contributors get workflows without approval. Exposure is limited (read-only token, no secrets), so the risk is compute and egress abuse. | LOW | Workflow Triggers | repo setting `actions/permissions/fork-pr-contributor-approval` | Set to `all_outside_collaborators`. |
| 7 | Tool pins under `.github/ci/` are outside Dependabot and outside lockfile-sync: `uv==0.13.5`, `pip-audit==2.10.1`, `setuptools==84.2.1`. Partly addressed by `.github/ci/README.md`, which documents regeneration and states that Dependabot does not update these files. Still manual. `lockfile-sync` fails on Dependabot `uv` PRs until someone re-runs the exports. | LOW (partly addressed) | Dependency Pinning | [`.github/ci/README.md#L14-L20`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/README.md#L14-L20), [`.github/ci/uv-requirements.txt#L3`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/uv-requirements.txt#L3), [`.github/ci/audit-requirements.txt#L328`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/audit-requirements.txt#L328), [`.github/ci/build-requirements.txt#L7`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/build-requirements.txt#L7), [`ci.yml#L131-L136`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L131-L136) | Keep the README procedure. Make `lockfile-sync` a required check. Schedule a periodic bump of the three tool pins, since they are not in Dependabot. |
| 8 | Root `requirements.txt` (Databricks App runtime pins) is out of sync with `uv.lock`. Six of 80 pinned names differ: `google-auth` 2.63.5 vs lock 2.63.3, `idna` 3.22 vs 3.21, `protobuf` 7.37.0 vs 7.36.2, `psycopg` 3.3.10 vs 3.3.9, `psycopg-binary` 3.3.10 vs 3.3.9, `python-dateutil` 3.0.0 vs 2.9.0.post0. The `python-dateutil` drift came from the pip-path Dependabot PRs 9904f05 and 46a4f31, which touched only `requirements.txt`. This PR does not change the file (verified: no diff), and no CI job checks it. The file has no hashes (`--no-hashes`). Rated LOW: the pins are exact and the drift is pre-existing, but the deployed app can run versions CI never tested. | LOW (pre-existing; not changed by this PR) | Dependency Pinning | [`requirements.txt#L2`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/requirements.txt#L2), [`requirements.txt#L68`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/requirements.txt#L68), [`uv.lock`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/uv.lock) | Regenerate with the header command in `requirements.txt` (`uv export --no-hashes --no-emit-project --no-emit-workspace --no-annotate --no-dev --frozen --package model-landscape`) and commit. Add that export to the `git diff --exit-code` step in `ci.yml` (L134-L136) so drift fails CI. Consider `--generate-hashes` if the Apps install path accepts hashes. |
| 9 | `pyspark` 4.2.1 and `py4j` 0.10.9.9 are no longer in `requirements-ci.txt`, so `dependency-audit.yml` (`pip_audit --strict --disable-pip --require-hashes -r requirements-ci.txt`) no longer audits them. This is a real coverage loss, rated LOW: both are test-only (`dev` extra), absent from `requirements-runtime.txt` and the root `requirements.txt`, and not on the runtime path. They remain in `uv.lock` and in the root `dev` extra ([`pyproject.toml#L30`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/pyproject.toml#L30)). The Databricks test job installs its own dependencies outside GitHub, unhashed (out of scope; see Finding 21). | LOW (new in this commit) | Dependency Pinning / Other | [`dependency-audit.yml#L50`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/dependency-audit.yml#L50), [`requirements-ci.txt#L2`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/requirements-ci.txt#L2) | Pick one: (a) add a second audit step that exports `pyspark` and `py4j` from `uv.lock` into a separate hash-locked file and audits it; or (b) add pyspark to the audit with `pip-audit` against the PyPI version list; or (c) accept and document. Option (a) is the closest match to current practice. |
| 10 | No static analysis runs on PRs. `codeql.yml` was deleted. The repo's default code-scanning setup is `not-configured` (API). Commit message rationale: the upload needed `security-events: write` and "may not pass the IP allow list" (unverified). Removing a control to reduce token scope is a trade-off, but the replacement (default setup) needs no workflow file and no write scope in this repo. | LOW (new in this commit; control removed) | Other | Repo setting: `code-scanning/default-setup` (state `not-configured`); deleted file `.github/workflows/codeql.yml` (present on `dev`: [`codeql.yml#L14`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/codeql.yml#L14), [`#L25-L27`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/codeql.yml#L25-L27)) | Enable the repo default code-scanning setup for `python` and `actions` (Settings > Code security). Confirm it runs before merging, or restore a workflow. Do not leave both enabled, to avoid duplicate SARIF categories. |
| 11 | Spark-path code is not exercised by any GitHub CI job. Spark tests skip there (`pytest.importorskip`, [`tests/test_spark_refresh.py#L25-L27`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/tests/test_spark_refresh.py#L25-L27)). They run only when the Databricks job is run by hand ([`resources/tests_job.yml#L22`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/resources/tests_job.yml#L22)). Changes to `spark_refresh.py` and `spark_profiles.py` can merge with no automated test. This is an integrity gap, not a supply-chain exposure. | LOW (new in this commit) | Other | [`model_landscape/services/spark_refresh.py`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/model_landscape/services/spark_refresh.py), [`model_landscape/services/spark_profiles.py`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/model_landscape/services/spark_profiles.py) | Schedule the Databricks test job on PRs that touch Spark paths, or run it on merge. Record the result in the PR. |
| 12 | `mlflow-lens-release.yml` latent gaps for when it is re-enabled. The version check runs only on tag refs ([`#L55`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L55)). `release` has no tag guard and no GitHub Environment. `workflow_dispatch` can be started from any branch by any writer. No build provenance. `SHA256SUMS` is generated in the same job as the upload ([`#L113`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L113)). Inert today. | LOW (latent; disabled) | Release Pipeline | [`mlflow-lens-release.yml#L97-L102`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L97-L102) | Re-enablement checklist in Appendix G. |
| 13 | `dependency-audit.yml` runs only when dependency files change (PR path filter). The weekly schedule was removed, so new advisories against already-locked versions are not re-checked on a schedule. Dependabot alerts are enabled (vulnerability-alerts: 204), which partly covers this. | LOW | Other | [`dependency-audit.yml#L10-L15`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/dependency-audit.yml#L10-L15) | Re-add a weekly `schedule` trigger (dev had one). |
| 14 | `pyspark` sdist build exception removed. CI installs are now strictly `--only-binary=:all:`. Lock-level check: every package in `requirements-ci.txt` has a `wheels` entry in `uv.lock`. The remaining `--no-build-isolation` builds only the repo's two packages against the hash-locked `setuptools`. Previously LOW. | INFO (resolved in this commit) | Dependency Pinning | [`ci.yml#L47-L49`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L47-L49) | None. Keep the `--only-binary` flag. |
| 15 | Fork-PR and default-token posture verified as safe at this commit: no `pull_request_target`, no `workflow_run`, no `issue_comment`, no secrets referenced, no `${{ github.event.* }}` in any `run:` block. Recorded so the re-enable decision has the evidence. | INFO | Workflow Triggers | [`ci.yml#L7`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L7) | None. Keep these properties; see Section 5. |
| 16 | A copy of an earlier assessment is committed under `.github/` (`SUPPLY_CHAIN_ASSESSMENT.md`, added in 5fc646f). It is a review artifact, not a workflow, and it is on a CODEOWNERS-protected path. It will merge to `dev` with the PR. | INFO | Other | [`.github/SUPPLY_CHAIN_ASSESSMENT.md`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/SUPPLY_CHAIN_ASSESSMENT.md) | Remove it from the PR before merge, and keep review artifacts in the review record instead. |
| 17 | Org-level Actions policy could not be read (HTTP 403, needs org admin). Repo reports `enabled: false` with "disabled by the organization". The allowlist that will apply on re-enable is unverified. | INFO | Other | repo API: `actions/permissions` | Before enabling, confirm the org policy is "Allow select actions" limited to `actions/*` and `github/codeql-action/*` (the latter is no longer used after Finding 10 unless default setup is chosen), with SHA pinning. |
| 18 | `scripts/check_mlflow.py` runs `uv run --isolated --no-project --refresh-package ...`, which fetches unpinned latest packages from PyPI. It is local-only and not called from CI. | INFO | Dependency Pinning | [`scripts/check_mlflow.py#L57-L81`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/scripts/check_mlflow.py#L57-L81); invoked from [`scripts/check.sh#L38`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/scripts/check.sh#L38) | Keep out of CI, or pin before wiring it in. |
| 19 | Developer-machine execution path (outside CI). `model-landscape-init-hooks` sets `core.hooksPath` to the in-repo `.githooks/`. `pre-commit` runs `uv run --frozen`, which can build the project's own backend on environment sync. `/.githooks/` is in CODEOWNERS (line 19), but CODEOWNERS is not enforced (Finding 3). | INFO (partly addressed) | Other | [`model_landscape/_dev.py#L35`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/model_landscape/_dev.py#L35), [`.githooks/pre-commit`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.githooks/pre-commit), [`CODEOWNERS#L19`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/CODEOWNERS#L19) | Enforce CODEOWNERS (Finding 3). |
| 20 | Runner image floats: `ubuntu-latest` on 7 active jobs (2 more in the disabled release workflow). GitHub-managed; not pinned to a version. | INFO | Runner Security | [`ci.yml#L27`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L27) and other `runs-on` lines | Accept. Use `ubuntu-24.04` if reproducibility of the runner image matters. |
| 21 | Databricks-side tooling is outside GitHub Actions. `databricks.yml` builds wheels with an unpinned `uv build`. `resources/tests_job.yml` runs the test suite on serverless compute, and the notebook runner pip-installs its own dependencies (including pyspark, through the `dev` extra, if it is requested). Neither is part of this CI surface. | INFO | Other | [`databricks.yml#L10-L12`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/databricks.yml#L10-L12), [`resources/tests_job.yml#L16-L22`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/resources/tests_job.yml#L16-L22) | Out of scope for GitHub Actions re-enablement. Review separately. |

Counts: 0 CRITICAL, 2 HIGH (both are pre-merge `dev` state, resolved in target), 1 MEDIUM, 10 LOW, 8 INFO. Findings 14 and 15 are resolved or positive, and are recorded as INFO.

---

## 3. Attack Paths

**Path A: Fork PR runs attacker code on CI (target commit)**

| | |
|---|---|
| **Entry point** | Attacker opens a PR from a fork. First-time contributors need approval (Finding 6). Workflow files run from the PR merge commit. |
| **Execution context** | GitHub-hosted `ubuntu-latest` runner. `GITHUB_TOKEN` is read-only for fork PRs and scoped to `contents: read` by each workflow. No secrets are passed to fork PRs, and repo secrets are 0. |
| **Blast radius** | Runner VM and outbound network. Minutes of runner time. Read access to a public repo. Nothing to push, publish, or modify. |
| **Detection** | Actions run logs. Approval gate for first-time contributors. If the attacker only burns CI minutes, no control catches it. |

**Path B: Workflow tampering through a same-repo PR (target commit)**

| | |
|---|---|
| **Entry point** | A writer, or an attacker holding a writer account, pushes a branch that edits `.github/workflows/ci.yml` (for example, adds a `secrets.*` reference or a `pull_request_target` trigger). |
| **Execution context** | `pull_request` on a same-repo branch. Explicit `permissions: contents: read` applies. No secrets exist yet. |
| **Blast radius** | Today: none beyond read access. Becomes significant if secrets or environments are added later. |
| **Detection** | One approving review is required. CODEOWNERS is not enforced (Finding 3), and admins can bypass (`enforce_admins: false`). |

**Path C: Malicious upstream release of a locked dependency (target commit)**

| | |
|---|---|
| **Entry point** | A compromised or malicious PyPI release. A new version reaches the repo only through a lockfile change, which goes through a PR and the dependency audit (PR path filter). |
| **Execution context** | CI jobs install hash-locked wheels (`--require-hashes --only-binary=:all:`). Substitution of an already-locked version fails on hash mismatch. New versions are held 7 days by Dependabot cooldown and `--exclude-newer <7 days ago>`. |
| **Blast radius** | CI runner only, since no secrets are present. |
| **Detection** | Hash locks, cooldown, the pip-audit PR check, and Dependabot alerts. The audit set now excludes pyspark and py4j (Finding 9), and there is no scheduled re-audit (Finding 13). |

**Path D: Tag push triggers a privileged release (current `dev`, pre-merge)**

| | |
|---|---|
| **Entry point** | Any writer pushes a tag matching `mlflow-lens-v*`. No tag ruleset exists. |
| **Execution context** | `dev` `mlflow-lens-release.yml` release job with job-level `contents: write` ([`#L84`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L84)). It runs third-party `softprops/action-gh-release@v3` at a mutable tag ([`#L99`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L99)). The token is visible to every step in the job. |
| **Blast radius** | Publishing a GitHub Release with forged assets under the repo's name. Users who install from the release URL would receive them. |
| **Detection** | None specific. No environment approval. Blocked only because Actions is disabled. Resolved by this PR (Finding 2). |

**Path E: Mutable action or tool reference on current `dev` (pre-merge)**

| | |
|---|---|
| **Entry point** | Upstream retag or compromise of `astral-sh/setup-uv@v7`, `actions/checkout@v7`, `github/codeql-action/*@v3`, or an unpinned `pip-audit` / `twine` fetch at run time. |
| **Execution context** | Jobs with default token scope on `dev`. The `dev` `ci.yml` declares no secrets. |
| **Blast radius** | Any step in the affected job, including the checkout and anything the job can write. |
| **Detection** | None. Resolved in target (Finding 1). |

---

## 4. Recommendations

**Critical (do first)**

1. Do not enable GitHub Actions on `dev` until PR #75 is merged. The current `dev` workflows contain Path D and Path E (Findings 1 and 2).
2. Before or at enablement, make the CI checks gate merges. Add required status checks on `dev` for `Root app tests and lint`, `mlflow-lens tests`, `Docs check`, `Hash-locked requirements match uv.lock`, `Package smoke test`, and `pip-audit`. Do not list any CodeQL check, since no CodeQL workflow exists after this commit. Set `require_code_owner_reviews: true` (Finding 3).

**High (do soon)**

3. Set Workflow permissions to read-only at repo level (Finding 4).
4. Set fork-PR approval to `all_outside_collaborators` (Finding 6).
5. Enable "Require actions to be pinned to a full-length commit SHA" (Finding 5).
6. Verify the org Actions allowlist is "Allow select actions" limited to `actions/*` and `github/codeql-action/*`, with SHA pinning (Finding 17).
7. Enable the repo default code-scanning setup for `python` and `actions`, or restore a CodeQL workflow (Finding 10).
8. Regenerate root `requirements.txt` from `uv.lock` and add that export to the lockfile-sync diff in `ci.yml` (Finding 8).
9. Add a tag ruleset for `mlflow-lens-v*` now, even though the release workflow is disabled, so Path D stays closed when the release is re-enabled.

**Medium (plan for)**

10. Close the audit gap for pyspark and py4j (Finding 9).
11. Schedule the Databricks Spark test job for PRs that touch Spark paths (Finding 11).
12. Schedule a periodic bump of the three tool pins in `.github/ci/`, and make lockfile-sync a required check (Finding 7).
13. Re-add a weekly `schedule` to `dependency-audit.yml` (Finding 13).
14. Remove `.github/SUPPLY_CHAIN_ASSESSMENT.md` from the PR before merge (Finding 16).

---

## 5. What the Repo Does Well

| Control | Evidence | Keep / emulate |
|---|---|---|
| Event trigger: `pull_request`, not `pull_request_target`. No `workflow_run` or `issue_comment` triggers in any workflow. | [`ci.yml#L7`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L7), [`dependency-audit.yml#L10`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/dependency-audit.yml#L10) | Keep. Emulate. |
| Least-privilege tokens: `contents: read` at workflow level. | [`ci.yml#L13-L14`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L13-L14) | Keep. |
| Full-SHA pinning on all 16 remaining action references, with version comments. Verified against tags: `checkout v7.0.1` = `3d3c42e5…`, `setup-python v7.1.0` = `6d4fd22b…`, `upload-artifact v7.0.2` = `cf430e03…`, `download-artifact v8.0.2` = `9000827c…`. | Appendix B | Keep. Emulate. |
| `persist-credentials: false` on all checkouts, so no git credentials are left on disk. | [`ci.yml#L33`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L33) and the other checkouts | Keep. Emulate. |
| Hash-locked, wheels-only installs in every CI job. `--require-hashes --only-binary=:all:` with no exceptions. Every package in the CI export has a wheel entry in `uv.lock`. The lock is exported from `uv.lock`, and lockfile-sync fails if the export drifts. | [`ci.yml#L47-L49`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L47-L49), [`ci.yml#L131-L136`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L131-L136) | Keep. Emulate. |
| `uv.lock` sources are PyPI only. No git, URL, or local-path dependencies. | `uv.lock`: 115 registry packages, all with sha256 | Keep. |
| No secrets, no self-hosted runners, no OIDC or long-lived credentials. | Repo API: secrets 0, Dependabot secrets 0, runners 0, cache usage 0 bytes | Keep, and keep it that way until gating is in place. |
| CI is merge-check only: "Nothing here publishes, deploys, uses secrets, or writes to the GitHub API." | [`ci.yml#L5`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L5) | Keep. |
| Release workflow disabled twice over (`workflow_dispatch` only, and `if: false` on both jobs), with a comment on why. | [`mlflow-lens-release.yml#L3-L9`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L3-L9), [`#L25`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L25), [`#L98`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L98) | Keep until release review. |
| No script injection. Untrusted context values are not interpolated in `run:` blocks. The release job passes values through `env:`. | [`mlflow-lens-release.yml#L117-L123`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L117-L123) | Keep. |
| Timeouts on every job. Concurrency groups on every workflow. | `timeout-minutes` on all jobs; `concurrency:` in all workflows | Keep. |
| Dependabot for `uv` and `github-actions`, with a 7-day cooldown and grouped minor/patch updates. The `uv` entry also updates root `requirements.txt` (uv-path PRs 97e3187 and d6d5245 changed both files). | [`dependabot.yml#L9-L16`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/dependabot.yml#L9-L16) | Keep. Emulate. |
| Documented procedure for regenerating the hash-locked CI files. | [`.github/ci/README.md`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/README.md) | Keep. Emulate. |
| Dependency audit runs against the hash-locked CI file with `--disable-pip --require-hashes`, so it audits exactly what is installed (the set is now narrower; see Finding 9). | [`dependency-audit.yml#L50`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/dependency-audit.yml#L50) | Keep. |
| CODEOWNERS covers `/.github/`, `/.github/ci/`, `/.github/workflows/`, `uv.lock`, the manifests, and `/.githooks/`. | [`CODEOWNERS#L8-L19`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/CODEOWNERS#L8-L19) | Keep. Enforce it (Finding 3). |
| Branch protection on `dev`: `dismiss_stale_reviews: true`, force-push and deletion blocked. | API: `branches/dev/protection` | Keep. Add required checks (Finding 3). |
| Security features on: Dependabot alerts (204), Dependabot security updates (enabled), private vulnerability reporting (enabled). | API: `vulnerability-alerts`, `automated-security-fixes`, `private-vulnerability-reporting` | Keep. |
| Fork-PR workflows cannot approve PR reviews (`can_approve_pull_request_reviews: false`). | API: `actions/permissions/workflow` | Keep. |

---

## Appendix A: Workflow Trigger Detail

**A.1 Triggers per workflow (target commit)**

| Workflow | File | Triggers | Who can invoke | Reachable by fork PR? | PR code checked out? | Token | Status |
|---|---|---|---|---|---|---|---|
| ci | [`ci.yml`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml) | `pull_request` (L7), `push` branches `dev`, `main` (L8), `workflow_dispatch` (L10) | Any user who can open a PR (fork PRs subject to approval policy); writers for push and dispatch | Yes | Yes, PR merge commit | `contents: read` (L13-L14); fork PR token read-only | Active after enablement |
| dependency-audit | [`dependency-audit.yml`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/dependency-audit.yml) | `pull_request` with paths (L10-L15, including `.github/ci/**`), `workflow_dispatch` (L16) | Same as above, only when listed paths change | Yes, on listed paths | Yes | `contents: read` (L19-L20) | Active after enablement |
| mlflow-lens-release | [`mlflow-lens-release.yml`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml) | `workflow_dispatch` only (L11) | Writers, from any branch | No | Yes, if dispatched | `contents: read` (L14-L15); publish job `contents: write` (L101-L102) | Disabled (`if: false` at L25, L98) |

The `codeql.yml` workflow is absent at this commit.

**A.2 Triggers that are not present.** `pull_request_target`, `workflow_run`, `issue_comment`, `issues`, `pull_request_review`, `schedule`, and tag-push triggers are all absent at the target commit. The `dev` branch has `schedule`, tag-push, and CodeQL triggers (Findings 1, 2, and 10).

**A.3 Dangerous pattern checks**

| Check | Result |
|---|---|
| `pull_request_target` anywhere | None |
| `actions/checkout` with PR head ref in a privileged trigger | None |
| `workflow_run` chaining | None |
| `${{ github.event.* }}` interpolated in `run:` | None. Only `github.ref`, `github.repository`, `github.ref_name`, `github.token`, and `needs.build.outputs.version`, used in `concurrency:` or `env:`. |
| Secrets referenced (`secrets.*`) | None |
| `id-token: write` | None |
| Artifact or cache sharing across trust levels | No caches used. Artifacts only in the disabled release build job. |
| Self-hosted or custom runner labels | None |

**A.4 Permissions model.** Workflow-level permissions are declared in all three remaining files. The only job-level write grant is the disabled release `release` job (`contents: write`). Repo default is `write` (Finding 4).

---

## Appendix B: GitHub Actions Pinning Inventory

**B.1 Every `uses:` reference (target commit)**

Total references: 16 (ci.yml 10, dependency-audit.yml 2, mlflow-lens-release.yml 4). Pinned to full SHA: 16. Unpinned: 0. Publishers outside `actions/*`: 0.

| Workflow file | Line | Action reference | Pinned to SHA? | Version comment | Verified (read-only API) |
|---|---|---|---|---|---|
| ci.yml | L31 | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` | Yes | v7.0.1 | Tag `v7.0.1` resolves to this SHA |
| ci.yml | L36 | `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | Yes | v7.1.0 | Tag `v7.1.0` resolves to this SHA |
| ci.yml | L66, L90, L117, L144 | `actions/checkout@3d3c42e5…` | Yes | v7.0.1 | Same as L31 |
| ci.yml | L71, L95, L122, L149 | `actions/setup-python@6d4fd22b…` | Yes | v7.1.0 | Same as L36 |
| dependency-audit.yml | L33 | `actions/checkout@3d3c42e5…` | Yes | v7.0.1 | Same as L31 |
| dependency-audit.yml | L38 | `actions/setup-python@6d4fd22b…` | Yes | v7.1.0 | Same as L36 |
| mlflow-lens-release.yml | L32 | `actions/checkout@3d3c42e5…` | Yes | v7.0.1 | Same as L31 (job disabled) |
| mlflow-lens-release.yml | L37 | `actions/setup-python@6d4fd22b…` | Yes | v7.1.0 | Same as L36 (job disabled) |
| mlflow-lens-release.yml | L87 | `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9` | Yes | v7.0.2 | Tag `v7.0.2` resolves to this SHA (job disabled) |
| mlflow-lens-release.yml | L105 | `actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333` | Yes | v8.0.2 | Tag `v8.0.2` resolves to this SHA (job disabled) |

Counts by action: `actions/checkout` 8, `actions/setup-python` 7, `actions/upload-artifact` 1, `actions/download-artifact` 1. Total 16.

**B.2 Composite actions.** None. There is no `.github/actions/` directory.

**B.3 Reusable workflows.** None.

**B.4 Current `dev` branch (pre-PR), for comparison.** `dev` still has `codeql.yml` and uses tag refs: `actions/checkout@v7` (7 uses), `actions/upload-artifact@v7`, `actions/download-artifact@v8`, `github/codeql-action/init@v3` and `analyze@v3`, `astral-sh/setup-uv@v7` (third-party publisher, 6 uses), and `softprops/action-gh-release@v3` (third-party publisher, with `contents: write`). Evidence: GitHub links to [`2de0c3a`](https://github.com/databricks-solutions/model-landscape/tree/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows).

---

## Appendix C: Dependency Pinning Detail

| Manifest / lock | Ecosystem | Pinning | Entries | Hashes | Used by CI? | Risk |
|---|---|---|---|---|---|---|
| [`uv.lock`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/uv.lock) | Python (uv) | Exact, resolved | 117 `[[package]]` blocks: 115 PyPI registry (incl. pyspark and py4j), 2 workspace editables | All 115 registry packages have sha256 | Indirectly (exported by `uv export --frozen` in lockfile-sync) | LOW |
| [`.github/ci/requirements-ci.txt`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/requirements-ci.txt) | Python (pip) | Exact `==` | 113 pinned entries (96 unique names) after pruning pyspark and py4j | 1826 `--hash` lines. Every entry hashed. | Yes, `--require-hashes --only-binary=:all:` in 3 jobs | LOW (audit gap, Finding 9) |
| [`.github/ci/requirements-runtime.txt`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/requirements-runtime.txt) | Python (pip) | Exact `==` | 94 packages | 1555 `--hash` lines. Every package hashed. No pyspark. | Yes, in package-smoke | LOW |
| [`.github/ci/build-requirements.txt`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/build-requirements.txt) | Python (pip) | Exact (`setuptools==84.2.1`; `wheel` unpinned in `.in`, pinned in `.txt`) | 3 packages | All hashed | Yes | LOW |
| [`.github/ci/uv-requirements.txt`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/uv-requirements.txt) | Python (pip) | Exact `uv==0.13.5` | 1 | Hashed | Yes | LOW (maintenance, Finding 7) |
| [`.github/ci/audit-requirements.txt`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/ci/audit-requirements.txt) | Python (pip) | Exact `pip-audit==2.10.1` | 29 | All hashed | Yes, `dependency-audit.yml#L45` | LOW (maintenance, Finding 7) |
| [`requirements.txt`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/requirements.txt) (root, Databricks App runtime) | Python (pip) | Exact `==` | 94 lines, 80 unique names | None (`--no-hashes`, L2). Six names differ from `uv.lock` (Finding 8). No pyspark. | No. Not checked by any CI job. | LOW (Finding 8) |
| [`pyproject.toml`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/pyproject.toml) (root) | Python (setuptools) | Floors and ranges, e.g. `pyspark>=3.5,<5.0` in the `dev` extra (L30). `constraint-dependencies` for numba and llvmlite (L78). | Runtime 10 deps; `dev` extra 6 | N/A | Installed with `--no-deps --no-build-isolation -e .` | INFO (lock governs) |
| [`mlflow-lens/pyproject.toml`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/mlflow-lens/pyproject.toml) | Python (setuptools) | Floor-only by design; `spark` extra `pyspark>=3.5` (L44) | 5 runtime deps | N/A | Installed with `--no-deps` | INFO (intentional) |
| No `package.json`, `yarn.lock`, `package-lock.json`, `pom.xml`, Gradle files, `go.sum`, `Cargo.lock`, `Gemfile.lock` | Other | N/A | 0 | N/A | N/A | N/A |

**Install-time code execution.** The `--no-build-isolation` builds in CI are limited to the repo's own two packages (`ci.yml#L49`), using the hash-locked `setuptools`. These are the PR's own code, as expected for PR CI. No third-party sdist is built.

**Wheels-only check (lock-level).** For each package in `requirements-ci.txt`, the `uv.lock` entry has a `wheels` list. No package in the CI export is sdist-only at the lock level. This does not prove that a wheel matches every platform. It shows that the `--only-binary=:all:` flag has a wheel to select for the locked versions.

**Dependabot coverage.** `uv` covers `uv.lock`, `mlflow-lens/pyproject.toml`, and root `requirements.txt` (uv-path PRs changed it alongside `uv.lock`). `github-actions` covers the workflows. The `pip` entry for `/` was removed in an earlier commit. `.github/ci/*.txt` is not covered (Finding 7).

**Root `requirements.txt` vs `uv.lock`.** Six names differ, as listed in Finding 8. Commit history: 9904f05 and 46a4f31 (`pip`-path Dependabot PRs) touched only `requirements.txt`. 97e3187 and d6d5245 (`uv`-path PRs) touched both files and `uv.lock`.

---

## Appendix D: Docker Pinning

No Dockerfiles exist in the repository. No workflow uses `container:` or a Docker `image:`. Docker Hub and GHCR are not used.

---

## Appendix E: Shell Scripts and `curl | bash`

No `curl`, `wget`, or `| sh` patterns in any workflow at the target commit. No direct binary downloads in CI.

| Remote fetch in CI or CI-adjacent code | Where | Integrity check | Risk |
|---|---|---|---|
| `pip install` from PyPI, `--require-hashes --only-binary=:all:` | [`ci.yml#L47-L49`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L47-L49) and the other CI jobs; [`dependency-audit.yml#L45`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/dependency-audit.yml#L45) | sha256 per file | LOW |
| `pip-audit` queries the PyPI JSON vulnerability API | [`dependency-audit.yml#L7-L8`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/dependency-audit.yml#L7-L8), [`#L50`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/dependency-audit.yml#L50) | HTTPS only | INFO (external service) |
| `actions/setup-python` fetches CPython through the action | `ci.yml` setup-python steps | Managed by the action, pinned to SHA | LOW |
| `actions/checkout` downloads from GitHub | All workflows | Pinned to SHA | LOW |
| `gh release create` to GitHub Releases | [`mlflow-lens-release.yml#L135`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L135) (disabled) | `--verify-tag` only | LOW (disabled) |
| `scripts/check_mlflow.py` unpinned PyPI fetch | [`scripts/check_mlflow.py#L57-L81`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/scripts/check_mlflow.py#L57-L81) (local only) | None | INFO |
| Current `dev` only: `uv pip install pip-audit` (unpinned), `uvx twine check` (unpinned), `uv python install 3.12` | dev: [`dependency-audit.yml#L39`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/dependency-audit.yml#L39), [`mlflow-lens-release.yml#L55`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L55), [`ci.yml#L33`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/ci.yml#L33) | None | HIGH (pre-merge, Finding 1) |

---

## Appendix F: Runner Security

| Workflow | Job | `runs-on` | Runner type | Reachable by fork PR? | Notes |
|---|---|---|---|---|---|
| ci | root-tests ([L27](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L27)) | `ubuntu-latest` | GitHub-hosted | Yes | Lint, format, tests |
| ci | mlflow-lens-tests ([L62](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L62)) | `ubuntu-latest` | GitHub-hosted | Yes | Tests |
| ci | docs ([L86](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L86)) | `ubuntu-latest` | GitHub-hosted | Yes | Runs `scripts/build_api_docs.py --check` from PR code |
| ci | lockfile-sync ([L113](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L113)) | `ubuntu-latest` | GitHub-hosted | Yes | uv export and diff (does not cover root `requirements.txt`) |
| ci | package-smoke ([L140](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/ci.yml#L140)) | `ubuntu-latest` | GitHub-hosted | Yes | Wheel build and smoke import |
| dependency-audit | audit ([L29](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/dependency-audit.yml#L29)) | `ubuntu-latest` | GitHub-hosted | Yes, on listed paths | pip-audit |
| mlflow-lens-release | build ([L26](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L26)) | `ubuntu-latest` | GitHub-hosted | No | Disabled (`if: false`) |
| mlflow-lens-release | release ([L99](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml#L99)) | `ubuntu-latest` | GitHub-hosted | No | Disabled (`if: false`) |

Self-hosted runners: none. Repo runners API: 0. Each job runs on a fresh GitHub-hosted VM. Fork-PR code and PR-author code share the VM with no secrets. Outbound network is unrestricted on hosted runners.

---

## Appendix G: Release Pipeline Detail

**G.1 Publishing pathways**

| Pathway | Target commit | Current `dev` (pre-PR) | Notes |
|---|---|---|---|
| PyPI | None | None | No PyPI publish workflow or token. |
| npm | None | None | No npm in repo. |
| Docker Hub, GHCR | None | None | No Dockerfiles. |
| GitHub Releases (mlflow-lens) | [`mlflow-lens-release.yml`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/.github/workflows/mlflow-lens-release.yml), disabled | Tag-triggered, `contents: write`, third-party `softprops/action-gh-release@v3` ([dev L99](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L99)) | Target: `workflow_dispatch` plus `if: false`. |
| Databricks bundle (wheel deploy) | Not in GitHub Actions | Not in GitHub Actions | [`databricks.yml#L5-L13`](https://github.com/databricks-solutions/model-landscape/blob/11974d0998e9d246af474ff45e62abacd872ccd3/databricks.yml#L5-L13) (`uv build`, unpinned). Deployed by a person with the Databricks CLI, not by CI. |

**G.2 Secrets and credentials inventory**

| Item | Count / state | Source |
|---|---|---|
| Repo Actions secrets | 0 | API `actions/secrets` |
| Dependabot secrets | 0 | API `dependabot/secrets` |
| Org Actions secrets | Unknown (HTTP 403, needs org admin) | API `orgs/.../actions/secrets` |
| Environments | `github-pages` only | API `environments` |
| Self-hosted runners | 0 | API `actions/runners` |
| Default code-scanning setup | `not-configured` | API `code-scanning/default-setup` |
| `id-token: write` (OIDC) | None | Grep of `.github/workflows` |
| Long-lived tokens in repo | None found (grep for common token patterns: no matches) | Grep |
| Build provenance or attestations | None | Not present in workflows |

**G.3 Credential handling.** No secrets are referenced anywhere in the workflows. `persist-credentials: false` on all checkouts. The release job's only credential is the job-scoped `GITHUB_TOKEN`, granted `contents: write` (disabled).

**G.4 Disabled but risky: `mlflow-lens-release.yml`.** Re-enablement checklist before anyone removes `if: false`:

1. Create a GitHub Environment (for example `release`) with required reviewers and deployment branch/tag restrictions. Set `environment: release` on the `release` job.
2. Add a tag ruleset that restricts `mlflow-lens-v*` tag creation to release managers.
3. Add an `if: startsWith(github.ref, 'refs/tags/mlflow-lens-v')` guard to the `release` job. The `build` job's version check is already tag-gated (L55), but `release` is not.
4. Use `gh release create` or a SHA-pinned publisher. Do not use `softprops/action-gh-release` at a tag.
5. Add build provenance (`actions/attest-build-provenance`, SHA-pinned) and consider attaching it to the release.
6. Move `SHA256SUMS` generation and upload into a job that does not hold the publish token, or sign it.
7. Restore the trigger on tag push. The comment at L5-L9 says the original triggers come back with the release review, together with the hardened runner group. That group is not referenced in the file yet.
8. Decide whether `pull_request` should return. It was used for build validation and should keep `contents: read` only.

---

## Verification limits

- Nothing was run. Static reads only, plus GET requests to the GitHub API.
- The org-level Actions policy and org secrets could not be read (HTTP 403).
- The lockfile-sync equality between `uv.lock` and the `.github/ci/*.txt` exports was not executed. It is asserted by the workflow, not verified here.
- The "every package has a wheel entry" check is a lock-level text check, not a platform-level resolution.
- Hashes were checked for presence, not validated against PyPI. No PyPI metadata was queried.
- The pyspark README figure (450 MB sdist) is taken from the commit's documentation and was not verified.
- Action SHAs were verified to exist and to match their tags via the GitHub API. Their contents were not reviewed. The `github/codeql-action` tag is no longer used in this commit.
- Dependabot's behavior was inferred from commit history (which files each Dependabot PR touched), not from Dependabot's configuration reference.
- Draft PR #75 (`dev` ← `ci/hardened-gha`, head `11974d0`) is open. Its description is treated as the requester's text and was not used as evidence.
