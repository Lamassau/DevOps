# Local-first Linux builds

The GitHub runner already executes one job at a time per registration. Multiple repository registrations on one machine share CPU and memory. This installer advertises capacity for private repositories only. It never sends a GitHub CLI credential to a workflow.

## Install

Run as the runner owner from this checkout, on the corresponding Fedora hosts. The local GitHub CLI needs repository admin access to inspect runner status and add a missing name label, plus write access to Actions variables. Requires Python 3, Bash, jq and user systemd.

```bash
bash runners/install.sh MINI 2
bash runners/install.sh BOOK 2
```

Use only the command matching the host. BOOK backs up the known broken hook as wait-for-slot.sh.before-local-first and atomically installs the Bash entry point. Its worker leases expire when the worker process exits. The default is two concurrent workers across repositories. MINI keeps its existing Podman isolation and builds.slice limits. Its two-worker admission threshold is advisory. Neither machine starts extra registrations.

Check results with `systemctl --user status agawam-capacity.timer` and `journalctl --user -u agawam-capacity.service -n 30`. Reinstall after registering additional repositories. Do not use on machines running untrusted code with access to the host's GitHub CLI credentials.

## Routing

Every two minutes each host uses the runner API and writes the current Unix time to its own repository variable (AGAWAM_MINI or AGAWAM_BOOK) for an idle, online runner with the required labels. Busy, overloaded or offline runners get zero. Host admission requires at least 3 GiB available memory, one-minute load below 90% of available CPUs, and fewer workers than the lower of the configured limit and one worker per two CPUs (minimum one). Availability expires after three minutes. This is a snapshot, not a reservation. Two workflows can select the same runner and queue, and GitHub cannot move an already assigned job to another pool.

Use the AGAWAM_MODE repository variable to select a policy.

- auto (default) assigns one AMD64 image per available host and sends overflow to standard GitHub Linux. Missing heartbeats use GitHub-hosted runners.
- github sends all jobs using the selector to GitHub.
- local queues trusted AMD64 image work across the available hosts. It fails if no local host is available.

ARM64 images still use GitHub ARM runners. Routing and result checks can consume included Linux minutes even in local mode. Keep a blocking zero-dollar Actions budget on each billing account. This workflow does not read billing balances, change budgets or retry failed builds. Public, fork and Dependabot PRs stay hosted.

Stop publishing with `systemctl --user disable --now agawam-capacity.timer`. Existing signals expire automatically. Set AGAWAM_MODE to github for immediate hosted routing on new runs.

Run `python3 runners/test_pool.py` to test the actual inline routing code without GitHub credentials.
