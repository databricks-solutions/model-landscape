# Supply-Chain Security Assessment: GitHub Actions Re-enablement

| | |
|---|---|
| **Repository** | https://github.com/databricks-solutions/model-landscape (public) |
| **Branch** | `ci/hardened-gha` (draft PR into default branch `dev`; no PR from this branch was open at time of analysis) |
| **Commit** | `2e0a7e7f64a5063311a084f4dd5a49c522b1051d` |
| **Date** | 2026-12-18 |
| **Prompt** | Isaac supply-chain analysis prompt V2 (go/hardened-gha) |
| **Analyst** | Claude (via Claude Code) |

Method: static read of the checkout at the target commit, plus read-only GitHub API GET calls for repo settings and SHA verification. Nothing from the repository was executed, installed, or built. No PyPI or npm metadata was queried.

Link conventions: target-commit links use `2e0a7e7f64a5063311a084f4dd5a49c522b1051d`. Links marked "dev" point at the current default-branch head `2de0c3a72c4576065d48ce1e28781f579ce80818`, the pre-hardening state this PR replaces.

### Changes since previous run (de0c448)

- `codeql.yml`: CodeQL now runs a matrix `[python, actions]`, so workflow files are scanned. The job name is now `CodeQL Analysis (${{ matrix.language }})`, which produces two check names, `CodeQL Analysis (python)` and `CodeQL Analysis (actions)`. Any required-check configuration must use these names.
- `dependabot.yml`: the `pip` entry for `/` is removed. The `uv` entry is kept. The commit comment says the `uv` ecosystem updates the root `requirements.txt`. Git history supports this: Dependabot `uv` PRs 97e3187 and d6d5245 changed both `uv.lock` and `requirements.txt`. The removed `pip` entry was the path that produced PRs 9904f05 and 46a4f31, which changed `requirements.txt` only.
- `CODEOWNERS`: `/.githooks/` added (line 19).
- `.github/ci/README.md`: added. It documents regeneration of the hash-locked files and states that Dependabot does not update the three tool files. This partly addresses Finding 7.
- No change to `ci.yml`, `dependency-audit.yml`, `mlflow-lens-release.yml`, `uv.lock`, `pyproject.toml`, or `requirements.txt` (confirmed by `git diff de0c448 2e0a7e7`).
- Re-checked repo settings (read-only API): unchanged. Actions disabled by org; default workflow token `write`; SHA pinning not required; fork-PR approval `first_time_contributors`; `dev` has no required status checks and `require_code_owner_reviews: false`; `enforce_admins: false`; no rulesets; 0 repo secrets, 0 Dependabot secrets, 0 runners.
- New evidence for Finding 8: the committed root `requirements.txt` is out of sync with `uv.lock` at this commit (6 of 80 pinned names differ; see Finding 8).
- Verification detail: `github/codeql-action` tag `v4.39.7` is an annotated tag (tag object `faf3e3d1…`) that dereferences to commit `536ab0cf…`. The pinned SHA is the commit, so the pin is valid.

---

## 1. Executive Summary

**Overall posture: LOW for the target commit. HIGH for the current `dev` branch, which this PR replaces.**

**Core question: is it safe to re-enable GitHub Actions, and what is needed to do it?**

Yes, for the three merge-check workflows at this commit (`ci.yml`, `codeql.yml`, `dependency-audit.yml`). They are built the way a public repo should build them: `pull_request` (not `pull_request_target`), read-only token scopes, no secrets, no self-hosted runners, every action pinned to a full SHA, every CI install hash-locked, `persist-credentials: false` on all checkouts, and the publish workflow disabled. The CodeQL matrix now also scans the workflow files.

Re-enabling against the current `dev` branch is **not** safe. `dev` still has the older workflow set: tag-pinned actions, an unpinned `pip-audit` install, and a tag-triggered release job with `contents: write` that runs a third-party action. The order matters:

1. Merge this PR, or keep Actions off until it merges.
2. Make CI gate merges before or at enablement. `dev` has no required status checks and does not enforce CODEOWNERS on `.github/`. Required checks must use the current job names, including `CodeQL Analysis (python)` and `CodeQL Analysis (actions)`.
3. Apply the repo and org settings in Recommendations: default token to read-only, fork-PR approval for all outside contributors, enforced SHA pinning, and a verified org allowlist for actions.
4. Keep `mlflow-lens-release.yml` disabled until its separate release review is complete.
5. Bring `requirements.txt` back in line with `uv.lock` and add it to the lockfile-sync check (Finding 8).

**Can the repo pull or execute attacker-controlled code inside a trusted CI environment?** Only in a limited sense. Fork PRs execute attacker-controlled code (the PR's own tests, scripts, and build backends, plus locked PyPI packages) on GitHub-hosted runners. That environment has no secrets (repo secrets 0, Dependabot secrets 0, runners 0), a read-only `GITHUB_TOKEN`, and no self-hosted or `pull_request_target` path into a privileged context. No internal trust boundary is reached beyond the ephemeral runner VM and its network egress. This holds only while no secrets are added, which is the main thing to guard.

**Top urgent items**

1. Do not enable Actions on `dev` before this PR merges. The current `dev` workflows use mutable tags and a third-party release action with `contents: write` (Findings 1 and 2).
2. Branch protection on `dev` has no required status checks and `require_code_owner_reviews: false`, so CI and CODEOWNERS review of `.github/` are advisory today (Finding 3).
3. Repo default `GITHUB_TOKEN` permission is `write` (Finding 4). Every workflow here declares its own `permissions:` block, so this is latent, but it should be `read`.
4. `sha_pinning_required` is `false` (Finding 5). All 19 current action references are SHA-pinned, but nothing enforces that for future edits.
5. The committed root `requirements.txt` already differs from `uv.lock` (Finding 8). This PR does not change runtime dependencies. The drift is pre-existing and nothing in CI checks it.

---

## 2. Findings Table

Sorted by severity. "Resolved in target" means the issue exists on `dev` today and is fixed by this commit.

| # | Finding | Severity | Category | Affected File(s) | Remediation |
|---|---|---|---|---|---|
| 1 | `dev` workflows (pre-PR) use mutable tag refs for first- and third-party actions (`actions/checkout@v7`, `actions/upload-artifact@v7`, `actions/download-artifact@v8`, `github/codeql-action/*@v3`, `astral-sh/setup-uv@v7`), install unpinned tools at run time (`uv pip install pip-audit`, `uvx twine check`), and run on a weekly cron. Resolved in target: all 19 refs are SHA-pinned and tools are hash-locked. Still a blocker if Actions is enabled on `dev` before merge. | HIGH (pre-merge state; resolved in target) | Action Pinning / Dependency Pinning | dev: [`dependency-audit.yml#L24`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/dependency-audit.yml#L24), [`#L39`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/dependency-audit.yml#L39), [`#L42`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/dependency-audit.yml#L42), [`mlflow-lens-release.yml#L55`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L55), [`ci.yml#L21`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/ci.yml#L21) | Merge this PR. Do not enable Actions on `dev` before the merge. After merge, confirm no `@v` tag refs remain (`grep -rn "uses:" .github/workflows`). |
| 2 | `dev` release path (pre-PR): a tag push matching `mlflow-lens-v*` triggers a job with `contents: write` that runs third-party `softprops/action-gh-release@v3` at a mutable tag. There is no GitHub Environment and no tag ruleset (`/rulesets` returns `[]`, `/tags/protection` returns 404). Resolved in target: the release is `workflow_dispatch`-only and both jobs are `if: false`. | HIGH (pre-merge state; resolved in target) | Release Pipeline | dev: [`mlflow-lens-release.yml#L5-L7`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L5-L7), [`#L84`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L84), [`#L99`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L99); target: [`mlflow-lens-release.yml#L11`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L11), [`#L25`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L25), [`#L98`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L98) | Keep the release disabled until its review. If re-enabled: add a protected GitHub Environment with required reviewers, add a tag ruleset for `mlflow-lens-v*`, use a SHA-pinned or first-party release method, and add build provenance. |
| 3 | Branch protection on `dev` does not gate merges. No required status checks (API 404 "Required status checks not enabled"). `require_code_owner_reviews: false`, so the CODEOWNERS rules for `/.github/` are not enforced. `enforce_admins: false`. One approving review is enough to change workflow files. | MEDIUM | Other (governance) | [`CODEOWNERS#L11-L13`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/CODEOWNERS#L11-L13); repo settings (API: `branches/dev/protection`) | Add required checks: `Root app tests and lint`, `mlflow-lens tests`, `Docs check`, `Hash-locked requirements match uv.lock`, `Package smoke test`, `pip-audit`, `CodeQL Analysis (python)`, `CodeQL Analysis (actions)`. Set `require_code_owner_reviews: true`. Set `enforce_admins: true` if admin bypass is not needed. Consider a ruleset that blocks direct pushes to `dev`. |
| 4 | Repo default `GITHUB_TOKEN` permission is `write` (`default_workflow_permissions: write`). All workflows override this with explicit `permissions:` blocks, so the effective scope is read-only. The default still applies to any future workflow that omits the block. | LOW | Workflow Permissions | [`ci.yml#L12-L13`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L12-L13), [`codeql.yml#L14`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/codeql.yml#L14), [`dependency-audit.yml#L19-L20`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/dependency-audit.yml#L19-L20) | Settings > Actions > General > Workflow permissions: select "Read repository contents and packages permissions". Requires repo admin. |
| 5 | `sha_pinning_required: false` at repo level. Today all 19 `uses:` refs are full-SHA pinned and verified against their tags, but nothing enforces it for future edits. | LOW | Action Pinning | All workflow files; repo setting `actions/permissions` | Enable "Require actions to be pinned to a full-length commit SHA". The Dependabot `github-actions` ecosystem (already configured) keeps the pins current. |
| 6 | Fork-PR approval policy is `first_time_contributors`. Repeat fork contributors get workflows without approval. Exposure is limited (read-only token, no secrets), so the risk is compute and egress abuse. | LOW | Workflow Triggers | repo setting `actions/permissions/fork-pr-contributor-approval` | Set to `all_outside_collaborators`. |
| 7 | Tool pins under `.github/ci/` are outside Dependabot and outside the lockfile-sync check. Examples: `uv==0.13.5`, `pip-audit==2.10.1`, `setuptools==84.2.1`. Partly addressed: `.github/ci/README.md` documents the regeneration steps and states that Dependabot does not update these files. It is still manual, and `lockfile-sync` fails on Dependabot `uv` PRs until someone re-runs the exports. | LOW (partly addressed) | Dependency Pinning | [`.github/ci/README.md#L14-L20`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/README.md#L14-L20), [`.github/ci/uv-requirements.txt#L3`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/uv-requirements.txt#L3), [`.github/ci/audit-requirements.txt#L328`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/audit-requirements.txt#L328), [`.github/ci/build-requirements.txt#L7`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/build-requirements.txt#L7), [`ci.yml#L128-L133`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L128-L133) | Keep the README procedure. Make `lockfile-sync` a required check so drift is caught. Schedule a periodic bump of the three tool pins, since they are not in Dependabot. |
| 8 | Root `requirements.txt` (Databricks App runtime pins) is out of sync with `uv.lock` at this commit. Six of 80 pinned names differ: `google-auth` 2.63.5 vs lock 2.63.3, `idna` 3.22 vs 3.21, `protobuf` 7.37.0 vs 7.36.2, `psycopg` 3.3.10 vs 3.3.9, `psycopg-binary` 3.3.10 vs 3.3.9, `python-dateutil` 3.0.0 vs 2.9.0.post0. The `python-dateutil` drift came from the `pip`-ecosystem Dependabot PR #69 (commit 46a4f31, which touched only `requirements.txt`) and PR 9904f05. This PR does not change it, and it is not caught by any CI job. The file has no hashes (`--no-hashes`). Rated LOW: the pins are exact and the drift is pre-existing, but the deployed app can run versions CI never tested. | LOW (pre-existing; not changed by this PR) | Dependency Pinning | [`requirements.txt#L2`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/requirements.txt#L2), [`requirements.txt#L68`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/requirements.txt#L68), [`uv.lock`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/uv.lock) | Regenerate with the header command in `requirements.txt` (`uv export --no-hashes --no-emit-project --no-emit-workspace --no-annotate --no-dev --frozen --package model-landscape`) and commit the result. Add that export to the `git diff --exit-code` step in `ci.yml` (L131-L133) so drift fails CI. Consider `--generate-hashes` if the Apps install path accepts hashes. |
| 9 | `pyspark` (sdist only, hash-locked to one sha256) is built from source with `--no-build-isolation` in three CI jobs. This runs upstream `setup.py` on the runner. No secrets are present, so impact is limited to the runner. | LOW (residual) | Dependency Pinning / Runner | [`ci.yml#L45`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L45), [`#L75`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L75), [`#L99`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L99); lock: [`requirements-ci.txt#L1476-L1478`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/requirements-ci.txt#L1476-L1478) | Accept and document (the README already notes it). Keep the hash. Re-evaluate when pyspark ships wheels. |
| 10 | `mlflow-lens-release.yml` latent gaps for when it is re-enabled. The `build` version check runs only on tag refs ([`#L55`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L55)). `release` has no tag guard and no GitHub Environment. `workflow_dispatch` can be started from any branch by any writer. No build provenance or attestation is produced. `SHA256SUMS` is generated in the same job as the upload ([`#L113`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L113)). Inert today. | LOW (latent; disabled) | Release Pipeline | [`mlflow-lens-release.yml#L97-L102`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L97-L102) | Re-enablement checklist in Appendix G. |
| 11 | `dependency-audit.yml` runs only when dependency files change (PR path filter). The weekly schedule was removed, so new advisories against already-locked versions are not re-checked on a schedule. GitHub Dependabot alerts are enabled (vulnerability-alerts: 204), which partly covers this. | LOW | Other | [`dependency-audit.yml#L9-L16`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/dependency-audit.yml#L9-L16) | Re-add a weekly `schedule` trigger (dev had one). |
| 12 | Fork-PR and default-token posture verified as safe at this commit: no `pull_request_target`, no `workflow_run`, no `issue_comment`, no secrets referenced, no `${{ github.event.* }}` in any `run:` block. Recorded so the re-enable decision has the evidence. | INFO | Workflow Triggers | [`ci.yml#L6`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L6) | None. Keep these properties; see Section 5. |
| 13 | CodeQL now scans both `python` and `actions` (matrix). This closes the gap from the previous run, where workflow files were not scanned. Repo default CodeQL setup is `not-configured`, so there is no duplicate-category conflict. | INFO (resolved in this commit) | Other | [`codeql.yml#L28-L32`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/codeql.yml#L28-L32), [`#L42`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/codeql.yml#L42) | Update required-check names to `CodeQL Analysis (python)` and `CodeQL Analysis (actions)`. If default setup is ever enabled, remove this workflow to avoid duplicate SARIF categories. |
| 14 | Org-level Actions policy could not be read (HTTP 403, needs org admin). Repo reports `enabled: false` with "disabled by the organization". The allowlist that will apply on re-enable is unverified. | INFO | Other | repo API: `actions/permissions` | Before enabling, confirm the org policy is "Allow select actions" limited to `actions/*` and `github/codeql-action/*`, with SHA pinning. |
| 15 | `scripts/check_mlflow.py` runs `uv run --isolated --no-project --refresh-package ...`, which fetches unpinned latest packages from PyPI. It is local-only and not called from CI. | INFO | Dependency Pinning | [`scripts/check_mlflow.py#L57-L81`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/scripts/check_mlflow.py#L57-L81); invoked from [`scripts/check.sh#L38`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/scripts/check.sh#L38) | Keep out of CI, or pin before wiring it in. |
| 16 | Developer-machine execution path (outside CI). `model-landscape-init-hooks` sets `core.hooksPath` to the in-repo `.githooks/`. `pre-commit` runs `uv run --frozen`, which can build the project's own backend on environment sync. `/.githooks/` is now in CODEOWNERS (line 19), but CODEOWNERS is not enforced (Finding 3). `model_landscape/_dev.py` is covered only by the default `*` owner rule. | INFO (partly addressed) | Other | [`model_landscape/_dev.py#L35`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/model_landscape/_dev.py#L35), [`.githooks/pre-commit`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.githooks/pre-commit), [`CODEOWNERS#L19`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/CODEOWNERS#L19) | Enforce CODEOWNERS (Finding 3). Optionally add `/model_landscape/_dev.py`. |
| 17 | Runner image floats: `ubuntu-latest` on 9 jobs (7 active, 2 disabled). GitHub-managed; not pinned to a version. | INFO | Runner Security | [`ci.yml#L26`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L26) and other `runs-on` lines | Accept. Use `ubuntu-24.04` if reproducibility of the runner image matters. |
| 18 | Databricks-side tooling is outside GitHub Actions. `databricks.yml` builds wheels with an unpinned `uv build`. `resources/tests_job.yml` runs the test suite on serverless compute. Neither is part of this CI surface. | INFO | Other | [`databricks.yml#L10-L12`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/databricks.yml#L10-L12), [`resources/tests_job.yml#L16-L18`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/resources/tests_job.yml#L16-L18) | Out of scope for GitHub Actions re-enablement. Review separately if the bundle is deployed from CI later. |

Counts: 0 CRITICAL, 2 HIGH (both are pre-merge `dev` state, resolved in target), 1 MEDIUM, 8 LOW, 7 INFO. Finding 12 is a positive verification and Finding 13 is now resolved; both are recorded as INFO.

---

## 3. Attack Paths

**Path A: Fork PR runs attacker code on CI (target commit)**

| | |
|---|---|
| **Entry point** | Attacker opens a PR from a fork. First-time contributors need approval (`first_time_contributors`, Finding 6). Workflow files run from the PR merge commit. |
| **Execution context** | GitHub-hosted `ubuntu-latest` runner. `GITHUB_TOKEN` is read-only for fork PRs and scoped to `contents: read` by each workflow. No secrets are passed to fork PRs, and repo secrets are 0. |
| **Blast radius** | Runner VM and outbound network. Minutes of runner time. Read access to the public repo, which is already public. Nothing to push, publish, or modify. |
| **Detection** | Actions run logs. Approval gate for first-time contributors. If the attacker only burns CI minutes, no control catches it. |

**Path B: Workflow tampering through a same-repo PR (target commit)**

| | |
|---|---|
| **Entry point** | A writer, or an attacker holding a writer account, pushes a branch that edits `.github/workflows/ci.yml` (for example, adds a `secrets.*` reference or a `pull_request_target` trigger). |
| **Execution context** | `pull_request` on a same-repo branch. Explicit `permissions: contents: read` applies. No secrets exist yet. |
| **Blast radius** | Today: none beyond read access. Becomes significant if secrets or environments are added later, because the change would reach them without an independent check. |
| **Detection** | One approving review is required. CODEOWNERS is not enforced (Finding 3), and admins can bypass (`enforce_admins: false`). |

**Path C: Malicious upstream release of a locked dependency (target commit)**

| | |
|---|---|
| **Entry point** | A compromised or malicious PyPI release. A new version reaches the repo only through a lockfile change, which goes through a PR and dependency-audit (PR path filter). |
| **Execution context** | CI jobs install hash-locked wheels (`--require-hashes --only-binary=:all:`). Substitution of an already-locked version fails on hash mismatch. New versions are held back 7 days by Dependabot cooldown and by `--exclude-newer <7 days ago>` in the compile commands. |
| **Blast radius** | CI runner only, since no secrets are present. Can read the checkout and use the network. |
| **Detection** | Hash locks, the 7-day cooldown, the pip-audit PR check, and Dependabot alerts. No scheduled re-audit (Finding 11). |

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
| **Execution context** | Jobs with default token scope on `dev`. The `dev` `ci.yml` declares no secrets, so the token scope is whatever the workflow sets. |
| **Blast radius** | Any step in the affected job. Reaches the checkout and anything the job can write. |
| **Detection** | None. Resolved in target (Finding 1). |

---

## 4. Recommendations

**Critical (do first)**

1. Do not enable GitHub Actions on `dev` until this PR is merged. The current `dev` workflows contain Path D and Path E (Findings 1 and 2).
2. Before or at enablement, make the CI checks gate merges. Add required status checks on `dev` for `Root app tests and lint`, `mlflow-lens tests`, `Docs check`, `Hash-locked requirements match uv.lock`, `Package smoke test`, `pip-audit`, `CodeQL Analysis (python)`, and `CodeQL Analysis (actions)`. Set `require_code_owner_reviews: true` (Finding 3).

**High (do soon)**

3. Set Workflow permissions to read-only at repo level (Finding 4).
4. Set fork-PR approval to `all_outside_collaborators` (Finding 6).
5. Enable "Require actions to be pinned to a full-length commit SHA" (Finding 5).
6. Verify the org Actions allowlist is "Allow select actions" limited to `actions/*` and `github/codeql-action/*`, with SHA pinning (Finding 14).
7. Add a tag ruleset for `mlflow-lens-v*` now, even though the release workflow is disabled. This keeps Path D closed when the release is re-enabled.
8. Regenerate root `requirements.txt` from `uv.lock` and add that export to the lockfile-sync diff in `ci.yml` (Finding 8).

**Medium (plan for)**

9. Schedule a periodic bump of the three tool pins in `.github/ci/` (they are outside Dependabot). Make lockfile-sync a required check (Finding 7).
10. Re-add a weekly `schedule` to `dependency-audit.yml` (Finding 11).
11. Decide on the `pyspark` sdist build: accept and document (already in the README), or find a wheel source (Finding 9).
12. Enforce CODEOWNERS (Finding 3 covers this), which also gives `/.githooks/` real review (Finding 16).

---

## 5. What the Repo Does Well

| Control | Evidence | Keep / emulate |
|---|---|---|
| Event trigger: `pull_request`, not `pull_request_target`. No `workflow_run` or `issue_comment` triggers in any workflow. | [`ci.yml#L6`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L6), [`codeql.yml#L7`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/codeql.yml#L7), [`dependency-audit.yml#L10`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/dependency-audit.yml#L10) | Keep. Emulate. |
| Least-privilege tokens: `contents: read` at workflow level; CodeQL uses `permissions: {}` at top level with job-scoped grants. | [`ci.yml#L12-L13`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L12-L13), [`codeql.yml#L14`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/codeql.yml#L14) | Keep. |
| Full-SHA pinning on all 19 action references, with version comments. Verified: `checkout v7.0.1` = `3d3c42e5…`, `setup-python v7.1.0` = `6d4fd22b…`, `codeql-action v4.39.7` = `536ab0cf…` (annotated tag dereferences to this commit), `upload-artifact v7.0.2` = `cf430e03…`, `download-artifact v8.0.2` = `9000827c…`. | Appendix B | Keep. Emulate. |
| `persist-credentials: false` on all 8 checkouts, so no git credentials are left on disk. | [`ci.yml#L32`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L32) and the other checkouts | Keep. Emulate. |
| Hash-locked installs everywhere. `--require-hashes --only-binary=:all:` in every CI install. Hashes present on all 115 CI packages, 94 runtime packages, and the tool pins. The lock is exported from `uv.lock`, and lockfile-sync fails if the export drifts. | [`ci.yml#L44-L45`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L44-L45), [`ci.yml#L128-L133`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L128-L133) | Keep. Emulate. |
| `uv.lock` sources are PyPI only. No git, URL, or local-path dependencies. | `uv.lock`: 115 registry packages, all with sha256; 2 workspace editables | Keep. |
| No secrets, no self-hosted runners, no environments with secrets, no OIDC or long-lived credentials. | Repo API: secrets 0, Dependabot secrets 0, runners 0, cache usage 0 bytes | Keep, and keep it that way until gating is in place. |
| CI is merge-check only: "Nothing here publishes, deploys, uses secrets, or writes to the GitHub API." | [`ci.yml#L3-L4`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L3-L4) | Keep. |
| Release workflow disabled twice over (`workflow_dispatch` only, and `if: false` on both jobs), with a clear comment on why. | [`mlflow-lens-release.yml#L3-L9`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L3-L9), [`#L25`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L25), [`#L98`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L98) | Keep until release review. |
| No script injection. Untrusted context values are not interpolated in `run:` blocks. The release job passes values through `env:`. CodeQL matrix values are constants. | [`mlflow-lens-release.yml#L117-L123`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L117-L123) | Keep. |
| Timeouts on every job (10 to 30 minutes). Concurrency groups on every workflow. | `timeout-minutes` on all jobs; `concurrency:` in all four files | Keep. |
| Dependabot for `uv` and `github-actions`, with a 7-day cooldown and grouped minor/patch updates. The `uv` entry also updates the root `requirements.txt` (PRs 97e3187 and d6d5245 changed both files). | [`dependabot.yml#L13-L14`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/dependabot.yml#L13-L14) | Keep. Emulate. |
| Documented procedure for regenerating the hash-locked CI files. | [`.github/ci/README.md`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/README.md) | Keep. Emulate. |
| Hash-locked CI tooling with `--exclude-newer` on compile, and `--no-deps` on installs so the resolver never runs in CI. | Header comments in `.github/ci/*.txt`; [`ci.yml#L44`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L44) | Keep. |
| Dependency audit runs against the hash-locked CI file with `--disable-pip --require-hashes`, so it audits exactly what is installed. | [`dependency-audit.yml#L50`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/dependency-audit.yml#L50) | Keep. |
| CODEOWNERS covers `/.github/`, `/.github/ci/`, `/.github/workflows/`, `uv.lock`, the manifests, and now `/.githooks/`. | [`CODEOWNERS#L8-L19`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/CODEOWNERS#L8-L19) | Keep. Enforce it (Finding 3). |
| Branch protection on `dev`: `dismiss_stale_reviews: true`, force-push and deletion blocked. | API: `branches/dev/protection` | Keep. Add required checks (Finding 3). |
| Security features on: Dependabot alerts (204), Dependabot security updates (enabled), private vulnerability reporting (enabled). | API: `vulnerability-alerts`, `automated-security-fixes`, `private-vulnerability-reporting` | Keep. |
| Fork-PR workflows cannot approve PR reviews (`can_approve_pull_request_reviews: false`). | API: `actions/permissions/workflow` | Keep. |

---

## Appendix A: Workflow Trigger Detail

**A.1 Triggers per workflow (target commit)**

| Workflow | File | Triggers | Who can invoke | Reachable by fork PR? | PR code checked out? | Token | Status |
|---|---|---|---|---|---|---|---|
| ci | [`ci.yml`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml) | `pull_request` (L6), `push` branches `dev`, `main` (L7-L8), `workflow_dispatch` (L9) | Any user who can open a PR (fork PRs subject to approval policy); writers for push and dispatch | Yes | Yes, PR merge commit (default `actions/checkout` ref) | `contents: read` (L12-L13); fork PR token read-only | Active after enablement |
| codeql | [`codeql.yml`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/codeql.yml) | `pull_request` branches `main`, `dev` (L7-L8), `push` (L9-L10), `workflow_dispatch` (L11). Matrix job: `python`, `actions` (L30-L32). | Same as above | Yes. SARIF upload fails for fork PRs (read-only token). | Yes | `permissions: {}` top level (L14); job `contents: read`, `security-events: write` (L25-L27) | Active after enablement |
| dependency-audit | [`dependency-audit.yml`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/dependency-audit.yml) | `pull_request` with paths (L10-L15), `workflow_dispatch` (L16) | Same as above, only when listed paths change | Yes, if the PR changes `pyproject.toml`, `mlflow-lens/pyproject.toml`, `uv.lock`, or `.github/ci/**` | Yes | `contents: read` (L19-L20) | Active after enablement |
| mlflow-lens-release | [`mlflow-lens-release.yml`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml) | `workflow_dispatch` only (L11) | Writers, from any branch | No | Yes, if dispatched | `contents: read` (L14-L15); publish job `contents: write` (L101-L102) | Disabled (`if: false` at L25, L98) |

**A.2 Triggers that are not present.** `pull_request_target`, `workflow_run`, `issue_comment`, `issues`, `pull_request_review`, `schedule`, and tag-push triggers are all absent at the target commit. The `dev` branch has `schedule` and tag-push triggers (see Findings 1 and 2).

**A.3 Dangerous pattern checks**

| Check | Result |
|---|---|
| `pull_request_target` anywhere | None |
| `actions/checkout` with PR head ref in a privileged trigger | None (no privileged triggers) |
| `workflow_run` chaining | None |
| `${{ github.event.* }}` interpolated in `run:` | None. Only `github.ref`, `github.repository`, `github.ref_name`, `github.token`, `matrix.language` (constants), and `needs.build.outputs.version`, used in `concurrency:`, `name:`, `languages:`, `category:`, or `env:`. |
| Secrets referenced (`secrets.*`) | None |
| `id-token: write` | None |
| Artifact or cache sharing across trust levels | No caches used. Artifacts only in disabled release build job. |
| Self-hosted or custom runner labels | None |

**A.4 Permissions model.** Workflow-level permissions are declared in all four files. Job-level grants exist only for `codeql` (`security-events: write`) and the disabled release `release` job (`contents: write`). Repo default is `write` (Finding 4).

---

## Appendix B: GitHub Actions Pinning Inventory

**B.1 Every `uses:` reference (target commit)**

Total references: 19. Pinned to full SHA: 19. Unpinned: 0. Publishers outside `actions/*` and `github/*`: 0.

| Workflow file | Line | Action reference | Pinned to SHA? | Version comment | Publisher | Verified (read-only API) |
|---|---|---|---|---|---|---|
| ci.yml | L30 | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` | Yes | v7.0.1 | GitHub (actions) | Tag `v7.0.1` resolves to this SHA |
| ci.yml | L35 | `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | Yes | v7.1.0 | GitHub (actions) | Tag `v7.1.0` resolves to this SHA |
| ci.yml | L63 | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` | Yes | v7.0.1 | GitHub (actions) | Same as L30 |
| ci.yml | L68 | `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | Yes | v7.1.0 | GitHub (actions) | Same as L35 |
| ci.yml | L87 | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` | Yes | v7.0.1 | GitHub (actions) | Same as L30 |
| ci.yml | L92 | `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | Yes | v7.1.0 | GitHub (actions) | Same as L35 |
| ci.yml | L114 | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` | Yes | v7.0.1 | GitHub (actions) | Same as L30 |
| ci.yml | L119 | `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | Yes | v7.1.0 | GitHub (actions) | Same as L35 |
| ci.yml | L141 | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` | Yes | v7.0.1 | GitHub (actions) | Same as L30 |
| ci.yml | L146 | `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | Yes | v7.1.0 | GitHub (actions) | Same as L35 |
| codeql.yml | L35 | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` | Yes | v7.0.1 | GitHub (actions) | Same as L30 |
| codeql.yml | L40 | `github/codeql-action/init@536ab0cf61cdc964bbc218ac93b5274e7c297b2c` | Yes | v4.39.7 | GitHub (github) | Tag `v4.39.7` (annotated) dereferences to this commit |
| codeql.yml | L46 | `github/codeql-action/analyze@536ab0cf61cdc964bbc218ac93b5274e7c297b2c` | Yes | v4.39.7 | GitHub (github) | Same as L40 |
| dependency-audit.yml | L33 | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` | Yes | v7.0.1 | GitHub (actions) | Same as L30 |
| dependency-audit.yml | L38 | `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | Yes | v7.1.0 | GitHub (actions) | Same as L35 |
| mlflow-lens-release.yml | L32 | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` | Yes | v7.0.1 | GitHub (actions) | Same as L30 (job disabled) |
| mlflow-lens-release.yml | L37 | `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | Yes | v7.1.0 | GitHub (actions) | Same as L35 (job disabled) |
| mlflow-lens-release.yml | L87 | `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9` | Yes | v7.0.2 | GitHub (actions) | Tag `v7.0.2` resolves to this SHA (job disabled) |
| mlflow-lens-release.yml | L105 | `actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333` | Yes | v8.0.2 | GitHub (actions) | Tag `v8.0.2` resolves to this SHA (job disabled) |

Counts by action: `actions/checkout` 8, `actions/setup-python` 7, `github/codeql-action/*` 2, `actions/upload-artifact` 1, `actions/download-artifact` 1. Total 19.

**B.2 Composite actions.** None. There is no `.github/actions/` directory.

**B.3 Reusable workflows.** None.

**B.4 Current `dev` branch (pre-PR), for comparison.** `dev` uses tag refs: `actions/checkout@v7` (4 jobs in `ci.yml`, plus `codeql`, `dependency-audit`, and `release`), `actions/upload-artifact@v7`, `actions/download-artifact@v8`, `github/codeql-action/init@v3` and `analyze@v3`, `astral-sh/setup-uv@v7` (third-party publisher, 6 uses), and `softprops/action-gh-release@v3` (third-party publisher, with `contents: write`). Evidence: the `dev` workflows at commit [`2de0c3a`](https://github.com/databricks-solutions/model-landscape/tree/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows).

---

## Appendix C: Dependency Pinning Detail

| Manifest / lock | Ecosystem | Pinning | Entries | Hashes | Used by CI? | Risk |
|---|---|---|---|---|---|---|
| [`uv.lock`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/uv.lock) | Python (uv) | Exact, resolved | 117 `[[package]]` blocks: 115 PyPI registry, 2 workspace editables | All 115 registry packages have sha256 | Indirectly (exported by `uv export --frozen` in lockfile-sync, `ci.yml#L131-L133`) | LOW |
| [`.github/ci/requirements-ci.txt`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/requirements-ci.txt) | Python (pip) | Exact `==` | 115 packages | 1829 `--hash` lines. Every package hashed. `pyspark` has one hash (sdist) at L1476-L1478. | Yes, `--require-hashes` in 3 jobs | LOW (pyspark residual, Finding 9) |
| [`.github/ci/requirements-runtime.txt`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/requirements-runtime.txt) | Python (pip) | Exact `==` | 94 packages | 1555 `--hash` lines. Every package hashed. | Yes, in package-smoke (`ci.yml#L160`) | LOW |
| [`.github/ci/build-requirements.txt`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/build-requirements.txt) (from [`.in`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/build-requirements.in)) | Python (pip) | Exact (`setuptools==84.2.1`; `wheel` unpinned in `.in`, pinned in `.txt`) | 3 packages (`packaging`, `setuptools`, `wheel`) | All hashed | Yes | LOW |
| [`.github/ci/uv-requirements.txt`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/uv-requirements.txt) | Python (pip) | Exact `uv==0.13.5` | 1 | Hashed | Yes, `ci.yml#L126` | LOW (maintenance, Finding 7) |
| [`.github/ci/audit-requirements.txt`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/ci/audit-requirements.txt) | Python (pip) | Exact `pip-audit==2.10.1` | 29 | 380 hash lines, all hashed | Yes, `dependency-audit.yml#L45` | LOW (maintenance, Finding 7) |
| [`requirements.txt`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/requirements.txt) (root, Databricks App runtime) | Python (pip) | Exact `==` | 94 lines, 80 unique names | None (`--no-hashes`, L2). Six names differ from `uv.lock` (Finding 8). | No. Not checked by any CI job. | LOW (Finding 8) |
| [`pyproject.toml`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/pyproject.toml) (root) | Python (setuptools) | Floors and ranges, e.g. `databricks-sdk>=0.81,<1.0` (L14-L25). `constraint-dependencies` for numba and llvmlite (L78). | Runtime 10 deps; `dev` extra 6 | N/A | Installed with `--no-deps --no-build-isolation -e .` (`ci.yml#L46`) | INFO (lock governs) |
| [`mlflow-lens/pyproject.toml`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/mlflow-lens/pyproject.toml) | Python (setuptools) | Floor-only by design (L30-L34) | 5 runtime deps | N/A | Installed with `--no-deps` (`ci.yml#L46`) | INFO (intentional) |
| No `package.json`, `yarn.lock`, `package-lock.json`, `pom.xml`, Gradle files, `go.sum`, `Cargo.lock`, `Gemfile.lock` | Other | N/A | 0 | N/A | N/A | N/A |

**Install-time code execution.** `pyspark` sdist runs upstream `setup.py` (Finding 9). Local editable packages run their setuptools backend from the PR checkout (`ci.yml#L46`), which is expected for PR CI.

**Dependabot coverage.** `uv` covers `uv.lock`, `mlflow-lens/pyproject.toml`, and the root `requirements.txt` (uv-ecosystem PRs changed it alongside `uv.lock`). `github-actions` covers the workflows. The `pip` entry for `/` was removed in this commit. The `.github/ci/*.txt` files are not covered (Finding 7).

**Root `requirements.txt` vs `uv.lock` (checked at this commit, read-only text comparison).** Six names differ: `google-auth` (2.63.5 vs 2.63.3), `idna` (3.22 vs 3.21), `protobuf` (7.37.0 vs 7.36.2), `psycopg` (3.3.10 vs 3.3.9), `psycopg-binary` (3.3.10 vs 3.3.9), `python-dateutil` (3.0.0 vs 2.9.0.post0). Commit history: 9904f05 and 46a4f31 (`pip`-path Dependabot PRs) touched only `requirements.txt`. 97e3187 and d6d5245 (`uv`-path PRs) touched both files and `uv.lock`.

---

## Appendix D: Docker Pinning

No Dockerfiles exist in the repository. No workflow uses `container:` or a Docker `image:`. Docker Hub and GHCR are not used.

---

## Appendix E: Shell Scripts and `curl | bash`

No `curl`, `wget`, or `| sh` patterns in any workflow at the target commit. No direct binary downloads in CI.

| Remote fetch in CI or CI-adjacent code | Where | Integrity check | Risk |
|---|---|---|---|
| `pip install` from PyPI, `--require-hashes` | `ci.yml#L44-L46`, `#L74-L76`, `#L98-L100`, `#L126`, `#L152`, `#L160`; `dependency-audit.yml#L45` | sha256 per file | LOW |
| `pip-audit` queries the PyPI JSON vulnerability API | `dependency-audit.yml#L7-L8`, `#L50` | HTTPS only | INFO (external service) |
| `actions/setup-python` fetches CPython through the action | `ci.yml#L35`, `#L68`, `#L92`, `#L119`, `#L146` | Managed by the action, pinned to SHA | LOW |
| `actions/checkout` and `codeql-action` download from GitHub | All workflows | Pinned to SHA | LOW |
| `gh release create` to GitHub Releases | `mlflow-lens-release.yml#L135` (disabled) | `--verify-tag` only | LOW (disabled) |
| `scripts/check_mlflow.py` unpinned PyPI fetch | `scripts/check_mlflow.py#L57-L81` (local only) | None | INFO |
| Current `dev` only: `uv pip install pip-audit` (unpinned), `uvx twine check` (unpinned), `uv python install 3.12` | dev: `dependency-audit.yml#L39`, `mlflow-lens-release.yml#L55`, `ci.yml#L33` | None | HIGH (pre-merge, Finding 1) |

---

## Appendix F: Runner Security

| Workflow | Job | `runs-on` | Runner type | Reachable by fork PR? | Notes |
|---|---|---|---|---|---|
| ci | root-tests ([L26](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L26)) | `ubuntu-latest` | GitHub-hosted | Yes | Lint, format, tests |
| ci | mlflow-lens-tests ([L59](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L59)) | `ubuntu-latest` | GitHub-hosted | Yes | Tests |
| ci | docs ([L83](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L83)) | `ubuntu-latest` | GitHub-hosted | Yes | Runs `scripts/build_api_docs.py --check` from PR code |
| ci | lockfile-sync ([L110](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L110)) | `ubuntu-latest` | GitHub-hosted | Yes | uv export and diff (does not cover root `requirements.txt`) |
| ci | package-smoke ([L137](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/ci.yml#L137)) | `ubuntu-latest` | GitHub-hosted | Yes | Wheel build and smoke import |
| codeql | analyze, matrix `python` and `actions` ([L23](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/codeql.yml#L23)) | `ubuntu-latest` | GitHub-hosted | Yes | SARIF upload fails for fork PRs |
| dependency-audit | audit ([L29](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/dependency-audit.yml#L29)) | `ubuntu-latest` | GitHub-hosted | Yes, on listed paths | pip-audit |
| mlflow-lens-release | build ([L26](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L26)) | `ubuntu-latest` | GitHub-hosted | No | Disabled (`if: false`) |
| mlflow-lens-release | release ([L99](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml#L99)) | `ubuntu-latest` | GitHub-hosted | No | Disabled (`if: false`) |

Self-hosted runners: none. Repo runners API: 0. Trust boundary: each job runs on a fresh GitHub-hosted VM. Fork-PR code and PR-author code share the VM with no secrets. Outbound network is unrestricted on hosted runners.

---

## Appendix G: Release Pipeline Detail

**G.1 Publishing pathways**

| Pathway | Target commit | Current `dev` (pre-PR) | Notes |
|---|---|---|---|
| PyPI | None | None | No PyPI publish workflow or token. |
| npm | None | None | No npm in repo. |
| Docker Hub, GHCR | None | None | No Dockerfiles. |
| GitHub Releases (mlflow-lens) | [`mlflow-lens-release.yml`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/.github/workflows/mlflow-lens-release.yml), disabled | Tag-triggered, `contents: write`, third-party `softprops/action-gh-release@v3` ([dev L99](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows/mlflow-lens-release.yml#L99)) | Target: `workflow_dispatch` plus `if: false`. |
| Databricks bundle (wheel deploy) | Not in GitHub Actions | Not in GitHub Actions | [`databricks.yml#L5-L13`](https://github.com/databricks-solutions/model-landscape/blob/2e0a7e7f64a5063311a084f4dd5a49c522b1051d/databricks.yml#L5-L13) (`uv build`, unpinned). Deployed by a person with the Databricks CLI, not by CI. |

**G.2 Secrets and credentials inventory**

| Item | Count / state | Source |
|---|---|---|
| Repo Actions secrets | 0 | API `actions/secrets` |
| Dependabot secrets | 0 | API `dependabot/secrets` |
| Org Actions secrets | Unknown (HTTP 403, needs org admin) | API `orgs/.../actions/secrets` |
| Environments | `github-pages` only (branch policy: custom) | API `environments` |
| Self-hosted runners | 0 | API `actions/runners` |
| `id-token: write` (OIDC) | None | Grep of `.github/workflows` |
| Long-lived tokens in repo | None found (grep for common token patterns: no matches) | Local grep |
| Build provenance or attestations | None | Not present in workflows |

**G.3 Credential handling.** No secrets are referenced anywhere in the workflows. `persist-credentials: false` on all 8 checkouts. The release job's only credential is the job-scoped `GITHUB_TOKEN`, granted `contents: write` (disabled).

**G.4 Disabled but risky: `mlflow-lens-release.yml`.** Re-enablement checklist before anyone removes `if: false`:

1. Create a GitHub Environment (for example `release`) with required reviewers and deployment branch/tag restrictions. Set `environment: release` on the `release` job.
2. Add a tag ruleset that restricts `mlflow-lens-v*` tag creation to release managers.
3. Add an `if: startsWith(github.ref, 'refs/tags/mlflow-lens-v')` guard to the `release` job. The `build` job's version check is already tag-gated (L55), but `release` is not.
4. Use `gh release create` or a SHA-pinned publisher. Do not use `softprops/action-gh-release` at a tag.
5. Add build provenance (`actions/attest-build-provenance`, SHA-pinned) and consider attaching it to the release.
6. Move `SHA256SUMS` generation and upload into a job that does not hold the publish token, or sign it.
7. Restore the trigger on tag push. The comment at L5-L9 says the original triggers come back with the release review, together with the hardened runner group. That group is not referenced in the file yet.
8. Decide whether `pull_request` (dev L7) should return. It was used for build validation and should keep `contents: read` only.

**G.5 Evidence files.** The pre-PR `dev` workflows are at [`2de0c3a/.github/workflows`](https://github.com/databricks-solutions/model-landscape/tree/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/workflows) and [`2de0c3a/.github/dependabot.yml`](https://github.com/databricks-solutions/model-landscape/blob/2de0c3a72c4576065d48ce1e28781f579ce80818/.github/dependabot.yml).

---

## Verification limits

- Nothing was run. Static reads only, plus GET requests to the GitHub API. The root `requirements.txt` vs `uv.lock` comparison was a plain text parse of the two files, not an execution of repo code.
- The org-level Actions policy and org secrets could not be read (HTTP 403).
- The lockfile-sync equality between `uv.lock` and the `.github/ci/*.txt` exports was not executed. It is asserted by the workflow, not verified here.
- Hashes were checked for presence, not validated against PyPI. No PyPI metadata was queried.
- Action SHAs were verified to exist and to match their tags via the GitHub API. Their contents were not reviewed.
- Dependabot's behavior was inferred from commit history (which files each Dependabot PR touched), not from Dependabot's configuration reference.
- No PR from `ci/hardened-gha` to `dev` was open when checked (the head-filtered API query returned zero PRs).
