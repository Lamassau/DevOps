# Lamassau DevOps

Central reusable GitHub Actions for Lamassau repositories.

## What this repo provides

- Parameterized reusable workflows (`workflow_call`) for:
  - additional validation
  - release preview checks
  - PR image builds
  - merged PR publication (no rebuild)
  - release PR preparation (manual or on `main`)
  - Groma apps: build and deploy, the plan on pull requests, promotion between environments, and pull request versioning (see [Groma workflows](#groma-workflows))
- Shared setup composite action:
  - Node + pnpm setup with optional install

## Structure

- `.github/workflows/reusable-release-preview.yml`
- `.github/workflows/reusable-validation.yml`
- `.github/workflows/reusable-pr-image-builds.yml`
- `.github/workflows/reusable-release-publish.yml`
- `.github/workflows/reusable-release-prepare.yml`
- `.github/workflows/reusable-groma-deploy.yml`
- `.github/workflows/reusable-groma-plan.yml`
- `.github/workflows/reusable-groma-promote.yml`
- `.github/workflows/reusable-groma-pr-version.yml`
- `.github/actions/setup-node-pnpm/action.yml`

## Consumer usage

In each app repository, create thin wrappers that call these workflows.

Example:

```yaml
name: PR release preview
on:
  pull_request_target:
    branches: [develop]
    types: [opened, edited, synchronize, reopened, ready_for_review]
permissions:
  contents: read
  pull-requests: write
  issues: write
  statuses: write
jobs:
  preview:
    uses: Lamassau/DevOps/.github/workflows/reusable-release-preview.yml@main
    with:
      base_branch: develop
      release_script_path: .github/release/release.py
      version_file: VERSION
      changelog_file: CHANGELOG.md
```

Manual validation wrapper example:

```yaml
name: Additional validation (manual)
on:
  workflow_dispatch:
permissions:
  contents: read
jobs:
  validate:
    uses: Lamassau/DevOps/.github/workflows/reusable-validation.yml@main
    with:
      commands: |
        pnpm generate:clients && pnpm build:services
        pnpm --dir frontends/earndeal_web typecheck
        pnpm --dir frontends/earndeal_web lint
        pnpm test:services
        pnpm --dir frontends/earndeal_web build
        bash .groma/app-ops/src/test-services.sh
```

## Application migration notes

- Preserve workflow filenames, events, concurrency groups, and existing required status contexts (e.g. `PR build` and `Release preview`).
- `reusable-pr-image-builds.yml` accepts a service matrix, preserving native architecture builds, labels, caches, artifact provenance, and the final status. A custom compiler pipeline can remain in the app.
- `reusable-release-preview.yml` runs the release helper from the trusted base branch only; PR code is never executed by this privileged preview.
- `reusable-release-publish.yml` publishes reviewed, previously built artifacts; no rebuild or new deployment trigger is introduced.
- `reusable-data-mariadb.yml` and `reusable-data-sqlite.yml` run existing app-specific tests using disposable fixtures.
- Secrets remain in caller GitHub environments or repositories; do not use implicit secret inheritance.

## Required caller expectations

- Caller repository contains release helpers and files:
  - `.github/release/release.py`
  - `VERSION`
  - `CHANGELOG.md`
- Caller PR/build policies still belong in the caller repo branch protections.

## Groma workflows

Apps built with [Groma](https://github.com/Lamassau/groma) call these. Each one checks out Groma at a reviewed commit (`groma-ref`), builds it, and runs `groma internal-ci`, which checks that the app's resolved target matches the expected one before doing anything.

| Workflow | Does | Called by |
|---|---|---|
| `reusable-groma-deploy.yml` | Deploys an environment. With `build: true`, it first builds and pushes each service's image to `ghcr.io/OWNER/REPO-SERVICE` and deploys those digests. | The app's `deploy-dev.yml`, on pushes to `develop` |
| `reusable-groma-plan.yml` | Posts on a pull request what merging would change, as one comment updated on each push. With `build: true`, it also lists the services the merge rebuilds. Changes nothing. | The app's `deploy-dev.yml`, on pull requests |
| `reusable-groma-promote.yml` | Promotes the images one environment runs to another. A plan job writes the plan to the run summary; a deploy job waits for the target GitHub environment's reviewers, then deploys exactly those images, bound to the plan. | The app's `promote.yml`, by hand |
| `reusable-groma-pr-version.yml` | Sets `VERSION` and `CHANGELOG.md` from the pull request title. | The app's `pr-version.yml` |

`groma new` writes the callers when the workspace's `apps.yaml` names these workflows:

```yaml
ci:
  deployWorkflow: Lamassau/DevOps/.github/workflows/reusable-groma-deploy.yml@main
  planWorkflow: Lamassau/DevOps/.github/workflows/reusable-groma-plan.yml@main
  promoteWorkflow: Lamassau/DevOps/.github/workflows/reusable-groma-promote.yml@main
  versionWorkflow: Lamassau/DevOps/.github/workflows/reusable-groma-pr-version.yml@main
```

`groma repos apply` keeps the `pr-version.yml` callers in step. Examples are in `examples/caller-workflows/groma-*.yml`.

**Inputs** (all take `groma-ref`, a full 40-character Groma commit, and `groma-repository`, default `Lamassau/groma`):
- deploy and plan: `environment`, `expected-target`, `config-path`, `overlay`, `build`, `services`;
- promote: `from`, `to`, `from-target`, `to-target`, `config-path`;
- pr-version: `base-branch`.

**Secrets:** `SSH_PRIVATE_KEY` and `SSH_KNOWN_HOSTS` (Compose hosts) or `KUBECONFIG`; `GROMA_TOKEN` (below); `BOT_TOKEN` for pr-version; optional `BUILD_SECRETS` for deploy.

### One-time setup

1. **Allow the shared workflows.** Public reusable workflows can be called by apps under other owners if their Actions policy allows them. Keep caller repositories and secrets private. Pin caller workflow references to an approved full commit SHA; update pins in reviewed PRs.
2. **`GROMA_TOKEN`:** Groma's repository is private, and a caller's own `GITHUB_TOKEN` can't read it. Create a fine-grained token with only **Contents: Read** on `Lamassau/groma`, and save it as the organization secret `GROMA_TOKEN`. The callers pass it on, and it is used only to check out the toolkit.
3. **`groma-ref`** (the GitHub variable `GROMA_REF` in the callers) must be a Groma commit whose `internal-ci` matches these workflows. Promotion and the rebuild list need a Groma that has them.
4. **Promotion** also needs the target's `config/<env>.yaml`, the variables `GROMA_STAGING_TARGET` / `GROMA_PRODUCTION_TARGET`, and GitHub environments `staging` and `production` with required reviewers. `SSH_PRIVATE_KEY` must reach the source host as well as the target.

**Changing them:** `groma internal-ci` is the interface between these files and Groma. When Groma changes that command's inputs, change these workflows in the same release.

## Publish this repo

```bash
git init
git add .
git commit -m "feat: add reusable Lamassau DevOps workflows"
git branch -M main
git remote add origin git@github.com:Lamassau/DevOps.git
git push -u origin main
```
