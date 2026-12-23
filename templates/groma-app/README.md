# Groma app workflow templates

The CI workflows every Groma app gets. `groma new` writes them into a new app, and
`groma workflows --apply`, run in an app's folder, updates them there. A change here
reaches an app the next time someone runs that command in it.

Each `NAME.yml` here becomes `.github/workflows/NAME.yml` in the app. A workflow file in
an app that Groma wrote (it starts with `# Managed by Groma`) and that has no template
here any more is removed, so deleting a template retires it everywhere. A file someone
edited by hand (without that first line) is left alone unless `--force` is given.

Groma fills in these placeholders for each app:

| Placeholder | Becomes |
|---|---|
| `__GROMA_DEV_TARGET__` | The app's dev host, `user@host`, from `host.ssh` in its `groma.yaml` |
| `__GROMA_APP__` | The app's `name` in `groma.yaml` |

Every file must start with `# Managed by Groma`, so Groma can tell its files from hand-written ones.

The app defines its services in `groma.yaml` and its environment differences in `config/ENV.yaml`. Portable callers supply GROMA_INFRASTRUCTURE from GitHub variables. The [installer](../../.github/actions/install-groma) defaults to the pinned stable release. GROMA_STABLE_REF can select another compatible stable version.

The dev template is tag-driven. Preserve any app-owned dev caller that publishes only changed services. Staging and Production accept manual promote or rollback on main. Production promotes from dev unless GROMA_PROMOTE_FROM selects staging. See [CI delivery and infrastructure](../../infrastructure/README.md) for the expected targets, credentials and rollout order.

A dev tag or manual rollback uses the credentials of the app's `dev` GitHub Environment. The
workflows need the repository secret `GROMA_TOKEN` to download Groma while its repository is private.
