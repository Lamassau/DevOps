# Lamassau DevOps

Central reusable GitHub Actions for Lamassau repositories.

## What this repo provides

- Parameterized reusable workflows (`workflow_call`) for:
  - additional validation
  - release preview checks
  - PR image builds
  - merged PR publication (no rebuild)
  - release PR preparation (manual or on `main`)
- Shared setup composite action:
  - Node + pnpm setup with optional install

## Structure

- `.github/workflows/reusable-release-preview.yml`
- `.github/workflows/reusable-validation.yml`
- `.github/workflows/reusable-pr-image-builds.yml`
- `.github/workflows/reusable-release-publish.yml`
- `.github/workflows/reusable-release-prepare.yml`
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

## Required caller expectations

- Caller repository contains release helpers and files:
  - `.github/release/release.py`
  - `VERSION`
  - `CHANGELOG.md`
- Caller PR/build policies still belong in the caller repo branch protections.

## Publish this repo

```bash
git init
git add .
git commit -m "feat: add reusable Lamassau DevOps workflows"
git branch -M main
git remote add origin git@github.com:Lamassau/DevOps.git
git push -u origin main
```
