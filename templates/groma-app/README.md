# Groma app workflow templates

The CI workflows every Groma app gets. `groma new` writes them into a new app, and
`groma workspace ci --apply` writes them into every app in the workspace's `apps.yaml`,
so a change here reaches every app on the next run. The workspace names this folder:

```yaml
ci:
  templates: Lamassau/DevOps/templates/groma-app@v0.1.1
```

Each `NAME.yml` here becomes `.github/workflows/NAME.yml` in the app. A workflow file in
an app that Groma wrote (it starts with `# Managed by Groma`) and that has no template
here any more is removed, so deleting a template retires it everywhere. A file someone
edited by hand (without that first line) is left alone unless `--force` is given.

Groma fills in these placeholders for each app:

| Placeholder | Becomes |
|---|---|
| `__GROMA_DEV_TARGET__` | The app's dev host, `user@host`, from `apps.yaml` (`apps.<app>.environments.dev` → `hosts.<name>.ssh`) |
| `__GROMA_APP__` | The app's name in `apps.yaml` |

Every file must start with `# Managed by Groma`, so Groma can tell its files from hand-written ones.

For a private workspace, set the caller repository variable
`GROMA_WORKSPACE_REPOSITORY` to `owner/repo` and its `IDEAS_SYNC_TOKEN`
secret to a token with Contents: read on that workspace. Set
`GROMA_WORKSPACE_REF` only if it differs from `main`. Pull requests check
the deployment contract without SSH. A dev tag or manual rollback uses the
deployment credentials from the caller's `dev` GitHub Environment.

The current templates generate deployment callers. Existing app-specific PR and release checks can keep using their own workflows.

All environments default to stable Groma `v2.0.0`. `GROMA_DEV_REF`,
`GROMA_STAGING_REF`, `GROMA_PRODUCTION_REF` or the common `GROMA_REF`
can select another published stable release. Development snapshots are rejected.
Every deployment validates its release
checksum, and multi-job deployments preserve that checksum across the run.
Public Groma downloads use GitHub's built-in token. Private Groma downloads use
the optional read-only repository secret `GROMA_TOKEN`.
