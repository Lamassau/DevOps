# CI delivery and infrastructure

## Prepare delivery

1. Publish a verified stable Groma release with infrastructure bindings. The installer defaults to v3.0.0. Clear stale GROMA_STABLE_REF overrides or set it to a tested compatible stable release. Use the app-owned dev caller for per-service publication. The classic dev template is for tag-driven builds. Start from an initialized dev stack and a complete GHCR baseline. Set GROMA_AUTO_DEPLOY_DEV=true to deploy after publication on develop. A dev tag remains available for manual deployment. Keep local builds out of the release path.
2. Copy each app's .groma/infrastructure.example.json into the repository variable GROMA_INFRASTRUCTURE after replacing sample hosts and budget. Set GROMA_PRODUCTION_TARGET and optional GROMA_STAGING_TARGET to the matching endpoints. GROMA_DEV_TARGET must match the dev host. Run groma prepare --env production against the same JSON. Install the reported runtime secrets before deploying.
3. Configure GROMA_TOKEN for release downloads, SSH_KNOWN_HOSTS with verified host keys, and GROMA_SOURCE_SSH_KEY or GROMA_SOURCE_KUBECONFIG for read-only source inspection. Supply GROMA_PRODUCTION_PLAN_KEY or GROMA_PRODUCTION_PLAN_KUBECONFIG for target inspection. Use the corresponding STAGING names for staging. Scope write credentials SSH_PRIVATE_KEY or KUBECONFIG to the target GitHub environment. Require reviewers for production and protect main and release tags. Use the staging-approval environment for risky staging plans. Dev may use encrypted GROMA_VAULT_B64 and its unlock secrets directly. Clear legacy vault repository variables when using inline encrypted data.
4. Merge source revisions into main with ancestry preserved. Dispatch Production on main or push a vX.Y.Z release tag. CI promotes dev by default. For staging use an rc- tag or dispatch Staging. Set GROMA_PROMOTE_FROM=staging and update the source credential to promote from staging. No builds run during promotion. Review the exact plan, verify the public endpoints and use the rollback operation on main if needed. Database restores are separate.
5. For Kubernetes keep the database endpoints and replace the target, credentials and expected context. Follow the Groma portable CI guide for native secrets, TLS, volume transfer and rollback. Test staging first.

## Provision DigitalOcean

These workflows are manual and restricted to main. Protect infrastructure-production with reviewers. Use a separate private Spaces state bucket, restricted credentials and a single state writer. Configure DO_REGION, DO_KEY_ID, ADMIN_CIDR (fixed runner egress /32), STATE_BUCKET and BACKUP_BUCKET. Set DO_TOKEN, SPACES_ACCESS_KEY_ID, SPACES_SECRET_ACCESS_KEY, STATE_ACCESS_KEY and STATE_SECRET_KEY as protected secrets. Leave ENABLE_CLUSTER false until the migration and then supply a supported K8S_VERSION.

Run the infrastructure plan, inspect resources and pass its fingerprint to apply. The plan refuses destruction. The module creates networking, app and database hosts, a backup bucket and optionally a cluster. A fixed egress runner or trusted gateway must reach SSH. For private repositories use LAMASSAU_RUNNER_MODE=local with a configured trusted runner if hosted runners lack access. Set GROMA_ADMIN_RUNNER for bootstrap. Configure the app host using Groma host setup, registry access, private DNS and TLS. Supply private Valkey and SMTP endpoints separately. Use a dedicated isolated cache for clients without authentication. The SQL firewall opens only to app hosts and cluster nodes.

## Initialize data and verify recovery

Set PRODUCTION_HOSTS to a JSON map with data and apps hostnames. Pin PRODUCTION_KNOWN_HOSTS and PROVISION_SSH_KEY. Preinitialize an encrypted restic repository and escrow its recovery password separately. RESTIC_ENV is a systemd EnvironmentFile with RESTIC_REPOSITORY, RESTIC_PASSWORD and scoped storage credentials. Supply DATABASE_CONFIG as a secret using the following shape. Replace the placeholder with a unique 32–128 character base64url password matching the app secret. Use the actual private interface and client network. Include all existing databases on each run.

```json
{"address":"10.25.0.5","clients":["10.25.0.6/32"],"databases":{"shop_api":{"engine":"postgres","password":"REPLACE"}}}
```

Use postgres or mariadb. Database and login names match. Run Configure database backups for data during a maintenance window. This restarts SQL, creates missing roles and databases and leaves existing credentials unchanged. Import any existing data separately and confirm schemas and grants before cutover. For apps set SQLITE_FILES to a map of snapshot names to absolute live database files and run the apps option once those files exist. Neither path copies user uploads.

Check the initial backup and monitor groma-backup.timer and groma-backup.service. Nightly backups use logical SQL dumps and SQLite online snapshots. Retention keeps 30 daily and eight weekly snapshots. Schedule restic prune separately. Before launch and regularly afterward, restore a snapshot into an isolated directory, load each dump into an empty test database using pg_restore or mariadb, verify SQLite integrity and run app smoke tests. Record recovery duration and row counts. Never test recovery against the live database.
