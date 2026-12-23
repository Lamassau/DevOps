# Lamassau DevOps

See [CI delivery and infrastructure](infrastructure/README.md) for app-owned environments, optional staging, backups and the Kubernetes migration.

Central reusable GitHub Actions for Lamassau repositories.

The `v1` workflow tag tracks compatible releases, starting with `v1.0.0`.
One file, [`groma-version`](.github/actions/install-groma/groma-version), sets the
Groma version every app deploys with. The installer verifies the release's archive
checksum and embedded revision. Only dev accepts a development build of Groma.

Who does what:

| Repository | Owns |
|---|---|
| Each app | What runs and where: `groma.yaml`, `config/ENV.yaml` and small workflow files that call this repository |
| Lamassau/groma | Reading `groma.yaml`, running the app locally, and the `groma-deploy` program used here |
| Lamassau/DevOps (here) | Building, publishing, deploying, promoting and rolling back in CI |

## Runner selection

GitHub hosts Linux jobs by default. On a private, same-repository pull request,
add the **lamassau-runners** label to start another run using the
`self-hosted`, `linux`, `x64`, `lamassau-gaa` pool. Removing it starts a
fresh run under the default policy. Forks, public projects and
`pull_request_target` stay hosted. Native ARM64 and multi-platform builds
requiring emulation use GitHub infrastructure. Windows jobs retain their own pool.

For the enrolled repositories, change the **LAMASSAU_RUNNER_MODE** Actions
variable in Lamassau/DevOps to **local** when included minutes run out.
Set it back to **hosted** to restore the default. This is a manual switch.
The runner host mirrors the value to private callers every five minutes.
Wait for synchronization before starting a new run. In-flight jobs do not move.
If the sync host is offline, the last mirrored setting remains in effect.

GitHub evaluates runner access and variables in the caller. Register the pool
on each personal repository or grant an organization runner group access to
the callers. A runner registered on DevOps alone cannot serve these callers.
Only grant repository write access to people trusted to run code on the host.

For one-time onboarding, run `python3 scripts/sync-runner-mode.py REPOS --labels`
from an authenticated admin host. REPOS is a local file with one owner/repo
per line. Run the same command without the label flag on a five-minute timer.
Keep credentials and the private repository list off this public repository.
Use the templates for trigger wiring. For existing fleet layouts the helper
`scripts/runner-policy.py` updates the supplied workflow paths in place.
Review the diff before publishing. Inline application jobs need their own
runner expression because GitHub evaluates it before any step can execute.

The workflow tag is a trust boundary. Review changes before moving `v1` to
a new compatible release. Versioned release tags should stay fixed. The
Groma binary version and image digests are independent of the workflow tag.

## What this repo provides

- Parameterized reusable workflows (`workflow_call`) for:
  - PR image builds
  - release PR preparation (manual or on `main`)
  - Groma apps: build and deploy, the plan on pull requests, and promotion between environments (see [Groma workflows](#groma-workflows))

## Structure

- `.github/workflows/reusable-pr-image-builds.yml`
- `.github/workflows/reusable-release-prepare.yml`
- `.github/workflows/reusable-groma-deploy.yml`
- `.github/workflows/reusable-groma-plan.yml`
- `.github/workflows/reusable-groma-promote.yml`
- `.github/actions/install-groma/action.yml`

## Consumer usage

In each app repository, create thin wrappers that call these workflows.

See [`examples/caller-workflows/`](examples/caller-workflows).

## Application migration notes

- Preserve workflow filenames, events, concurrency groups, and existing required status contexts (e.g. `PR build` and `Release preview`).
- `reusable-pr-image-builds.yml` accepts a service matrix, preserving native architecture builds, labels, GHCR provenance, and the final status. A custom compiler pipeline can remain in the app.
- Secrets remain in caller GitHub environments or repositories; do not use implicit secret inheritance.

## Required caller expectations

- Caller repository contains release helpers and files:
  - `.github/release/release.py`
  - `VERSION`
  - `CHANGELOG.md`
- Caller PR/build policies still belong in the caller repo branch protections.

## Provider-aware remote deployment

Everything about where and how an app runs is in the app's own repository: `groma.yaml` and `config/ENV.yaml`. The deploy job is bound to the caller's GitHub Environment. Store all credentials in the private caller repository or environment, never this public repository.

- Repository secret `GROMA_TOKEN`: Contents: read on the private Groma repository, whose releases these workflows install.
- Reaching a Compose host: `host.address`, `host.hostKey` and `host.sshKey` in the app's `groma.yaml` are enough when the key is in the vault. Without them, set the environment secrets `SSH_KNOWN_HOSTS` and `SSH_PRIVATE_KEY`. A Kubernetes target needs `KUBECONFIG`.
- KeePassXC: set environment variables `GROMA_VAULT_REPOSITORY`, `GROMA_VAULT_REF`, `GROMA_VAULT_FILE` and environment secret `GROMA_VAULT_TOKEN`; alternatively provide the encrypted database via `GROMA_VAULT_B64` if it fits GitHub's secret size limit. Supply `GROMA_VAULT_PASSWORD`, or base64-encoded password file `GROMA_VAULT_PASSWORD_FILE_B64`, and optionally a key file `GROMA_VAULT_KEY_FILE_B64`. A key-only database can omit the password. Keep key files separate from the encrypted database.
- Bitwarden: set environment secret `BWS_ACCESS_TOKEN`, and environment variables `BWS_VERSION` and `BWS_SHA256` for the reviewed official Linux CLI release ZIP (see [Bitwarden CLI](https://bitwarden.com/help/secrets-manager-cli/)). The downloaded binary is digest-verified before use.
- The provider-aware CI contract resolves and provisions only after verifying the reviewed Compose target and storage plan. The vault files are private temporary files, not artifacts. Production requires the environment approval policy and pinned images; ordinary builds and PR workflows do not receive remote vault credentials.

Groma apps deploy only from CI; `groma deploy` and `groma rollback` refuse to run on a laptop. The same Groma provider settings still accept a locally accessible vault for `groma up`.

## Groma workflows

Apps built with [Groma](https://github.com/Lamassau/groma) call these. Each one installs the `groma-deploy` program from a Groma release, verifies its SHA-256 checksum and embedded revision, and runs `groma-deploy internal-ci`, which checks that the app's resolved target matches the expected one before doing anything.

**Deployments run in CI.** Per-service callers publish changed images on develop. Set `GROMA_AUTO_DEPLOY_DEV=true` to verify the complete commit against GHCR and deploy it after publication. The default leaves dev running its last deployment.

For a release without a local push, select **Production** in Actions, choose main and select **promote**. The plan uses dev by default. To introduce staging, run **Staging** first and then set `GROMA_PROMOTE_FROM=staging` with matching source credentials. Release commits and image revisions must be on main. Review the plan before approving production. See the [rollout guide](infrastructure/README.md) for the complete setup.

The following tag triggers remain available.

| Tag | On a commit of | Does | GHCR tags added |
|---|---|---|---|
| `dev-*` (such as `dev-42`) | `develop` | Reuses published images for per-service apps. Classic apps build and deploy | the commit SHA, `dev`, the git tag |
| `rc-*` (such as `rc-1.4.0`) | `main` | Promotes the images dev runs to staging, with no rebuild | `staging`, the git tag |
| `v*.*.*` (such as `v1.4.0`) | `main` | Promotes dev or the configured staging release to production, after the `production` environment's reviewers approve | `production`, the git tag |

A tag on a commit that is not on its branch fails the run. Promotion also checks that each promoted image was built from a commit on `main` (the `org.opencontainers.image.revision` label the deploy workflow sets), so code that only reached `develop` can't reach staging. Apps that release each service on its own build on `develop` instead of on the tag; see [Per-service dev releases](#per-service-dev-releases). To deploy:

```sh
git tag dev-42 && git push origin dev-42      # on a develop commit
git tag rc-1.4.0 && git push origin rc-1.4.0  # on main, after develop is merged
git tag v1.4.0 && git push origin v1.4.0      # on main, after verifying the selected source
```

To go back, open the environment's workflow in the app's Actions tab (**Dev**, **Staging** or **Production**) and click **Run workflow**. Select **rollback** in Staging or Production. Dev rolls back on manual runs. This restores the release that environment ran before its current one (the application release, never database contents). Production waits for its reviewers.

**Risky changes** are a plan that removes a service or changes storage (a volume renamed, moved or resized). Groma refuses them unless told they are expected:

| Environment | A risky plan |
|---|---|
| dev | Deploys without asking (`allow-risky: true` in `deploy-dev.yml`) |
| staging | Waits for a reviewer on the GitHub environment `staging-approval`; without reviewers there, it fails and says so |
| production | Waits for the `production` reviewers, as every production deploy does; they see the risky plan in the plan job's summary |

Protected services (`protectedServices` in `groma.yaml`) stay out of reach in production either way.

| Workflow | Does | Called by |
|---|---|---|
| `reusable-groma-deploy.yml` | Deploys an environment. With `build: true`, it first builds and pushes each service's image to `ghcr.io/OWNER/REPO-SERVICE` (tagged with the commit, `image-tags` and the git tag) and deploys those digests. `require-branch` refuses a commit that is not on that branch. With `rollback: true` it instead puts back the release the environment ran before its current one (the application release, never database contents). | The app's `deploy-dev.yml` (on `dev-*` tags; Run workflow by hand rolls dev back), and the rollback of `deploy-staging.yml` and `deploy-production.yml` |
| `reusable-groma-plan.yml` | Posts on a pull request what merging would change, as one comment updated on each push. With `build: true`, it also lists the services the merge rebuilds. Changes nothing. | The app's `deploy-dev.yml`, on pull requests |
| `reusable-groma-promote.yml` | Promotes the images one environment runs to another. A plan job writes the plan to the run summary; a deploy job waits for the target GitHub environment's reviewers, then deploys exactly those images, bound to the plan. A last job adds `image-tags` and the git tag to those images in GHCR. | The app's `deploy-staging.yml` (`rc-*` tags) and `deploy-production.yml` (`v*.*.*` tags) |

Each app calls them from small workflow files whose templates are in [`templates/groma-app/`](templates/groma-app/README.md): `deploy-dev.yml`, `deploy-staging.yml` and `deploy-production.yml`. `groma new` writes them into a new app, and `groma workflows --apply` updates them in the app you run it in. **To change what every app runs, change a template here**, merge it, then run that command in each app. Deleting a template removes that file from the app too.

**Inputs** (all take an optional `groma-ref`; see [Groma version](#one-time-setup)):
- deploy and plan: `environment`, `expected-target`, `config-path`, `overlay`, `build`, `services`; deploy also takes `require-branch`, `image-tags`, `allow-risky` and `rollback`;
- promote: `from`, `to`, `from-target`, `to-target`, `config-path`, `require-branch`, `image-tags`;

**Secrets:** `GROMA_TOKEN`; `SSH_PRIVATE_KEY` and `SSH_KNOWN_HOSTS` when `groma.yaml` doesn't name the host key and SSH key, or `KUBECONFIG`; the vault secrets above; optional `BUILD_SECRETS` for deploy.

### One-time setup

1. **Allow the shared workflows.** Public reusable workflows can be called by apps under other owners if their Actions policy allows them. Keep caller repositories and secrets private. Use the reviewed `@v1` tag for shared workflows, or an exact version tag to freeze updates.
2. **Groma access:** set `GROMA_TOKEN` with Contents: read on the Groma repository.
3. **Groma version:** the installer defaults to [`groma-version`](.github/actions/install-groma/groma-version). It holds a stable version (`vX.Y.Z`) or a commit of Groma's `develop` branch. Only dev accepts a development build; staging and production need a stable release. Portable callers can override the installer with `GROMA_STABLE_REF`. Verify or clear older overrides when upgrading. All jobs of a run install the same revision and check the same archive checksum.
4. **Promotion** defaults to dev as the source. Set GROMA_PROMOTE_FROM=staging to add the optional staging step. Only configure staging targets and approvals if used. Promotion also needs the target's `config/<env>.yaml`, the variables `GROMA_STAGING_TARGET` / `GROMA_PRODUCTION_TARGET`, and GitHub environments `staging`, `staging-approval` and `production`; `production` and `staging-approval` must have required reviewers. Use separate source and target credentials as described in the [rollout guide](infrastructure/README.md).
5. **Tags:** protect the `dev-*`, `rc-*` and `v*.*.*` tag patterns (Settings → Rules → Rulesets → Tag targets) so only people allowed to deploy can push them.

**Changing them:** `groma-deploy internal-ci` is the interface between these files and Groma. When Groma changes that command's inputs, change these workflows in the same release.

**Moving to a newer Groma:** put the version or commit in `groma-version`. The workflows pin `install-groma` and `runtime` to a commit of this repository. After changing either action (`groma-version` included), commit it first, then update the pins in a second commit, and merge without squashing so the pinned commit stays.

### Build-time configuration contract

The deployment workflow validates the selected environment before it changes anything.

Numbered dev/stage environments select the same environment-family vault by
default but use distinct `apps/<app>/<environment>/...` entries. When `host.sshKey` in the app's
`groma.yaml` names a key in the vault, the deploy step loads it into an isolated
SSH agent. Pull requests never get the vault, so for such an app the plan
workflow checks the configuration and doesn't read the host. Enki is optional; `ENKI_URL` and
`ENKI_OVERRIDES` are optional environment variables and its scoped credentials
can be read from the environment vault.

A service that needs a locally compiled base image may declare a single
`linux/amd64` platform and include `scripts/groma-build/<service>.sh` in its
repository. The build job runs the script before registry login and uses the
native Docker builder to consume the base image. Other services keep their
standard multi-platform Buildx builds.

### Per-service dev releases

An app that lists its services in `groma.yaml` releases each one on its own. No app is named in this repository:

```yaml
release:
  services: [web, api]
```

Add it only once the app runs in dev and has a `service-releases` branch with a `versions.yaml`: these deploys update services that are already running. For dev, building and deploying are then two separate steps:

1. **A push to `develop` builds and doesn't deploy.** The workflow compares the commit with the app's last recorded release (`versions.yaml` on the app's `service-releases` branch) and builds only the services that changed. It returns them in its `selected` output. A service owns its `configDir` folder; a file outside those folders counts for the services that share it. A job in the app's own workflow then runs the `services` action with `operation: publish`. That job tags every service's image with the commit, moves `latest` and records the release.
2. **A `dev-*` tag deploys and doesn't build.** For every service, the image tagged with the commit must be the same one as `latest`. The deploy passes those exact digests to Groma, and a mismatch stops it. So tag the newest published `develop` commit, after its publish job has finished.

When the default for shared files is wrong, the app says which services use them in `.github/service-paths.json`. The longest matching prefix wins, and `""` matches every remaining file:

```json
{"examples/": ["web"], "setup/": ["api"]}
```

Some dev tags do something else. `SHA` is the full SHA of the tagged commit:

| Tag | Does |
|---|---|
| `dev-latest-SHA`, `dev-latest-SHA-N-N`, `dev-reuse-SHA` | The same as any `dev-*` tag. The numbers allow the same commit to be deployed again. |
| `dev-publish-latest-SHA` | Points `latest` at the existing `dev-groma-SHORTSHA` images (the first 12 characters of the SHA). It neither builds nor deploys. Each service must already have an image tagged with the full SHA. |
| `dev-inventory-SHA-N` | Reports what is running. It changes nothing. |

- **To redeploy,** push a new `dev-*` tag on the same commit, or rerun the `deploy / deploy` job of its last run. The Dev workflow's **Run workflow** button rolls back instead.
- **Only dev works this way.** Promotion and rollback are the same as for every other app.

### Native image builds

Specify one platform in each Groma build definition, normally `platforms: [linux/amd64]`. PR checks default to AMD64. Set the app repository variable `GROMA_PR_ARM64=true` to also test on native ARM64. For an ARM64 release target, set the service platform to linux/arm64 and verify the target hosts and any native preparation hooks support it. Promotion reuses the resulting digest. The workflow does not combine architectures or run emulation.

Build jobs have a 20-minute limit. Hosted Buildx backend jobs import and export intermediate layers using the GitHub Actions cache shared by build context and architecture. Cache misses rebuild normally. Native base-image hooks use the local Docker builder.
