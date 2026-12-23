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

Everything a deploy needs to know about the app is in the app: `groma.yaml` and `config/ENV.yaml`.
The Groma version is not: `groma-version` in the [`install-groma`](../../.github/actions/install-groma)
action sets it for every app.

A dev tag or manual rollback uses the credentials of the app's `dev` GitHub Environment. The
workflows need the repository secret `GROMA_TOKEN` to download Groma while its repository is private.
