"""Read the active Compose release. Never emit the host inventory or settings."""
import base64
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ENV = os.environ
DIGEST = r"sha256:[0-9a-f]{64}"


def checked(pattern, value):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("Unexpected runtime field")
    return value


def inventory(config, target):
    checked(r"[\w.-]+@[\w.-]+", target)
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        known = folder / "hosts"
        known.write_text(ENV["GROMA_KNOWN_HOSTS"] + "\n")
        options = f"UserKnownHostsFile {known}\nGlobalKnownHostsFile none\nStrictHostKeyChecking yes\nBatchMode yes\n"
        workspace = ENV.get("GROMA_PIPELINE_WORKSPACE")
        host = target.split("@")[1]
        if workspace:
            raw = subprocess.check_output(["yq", "-o=json", ".hosts", workspace + "/apps.yaml"])
            entry = next(v for v in json.loads(raw).values() if v["ssh"] == target)
            if entry.get("address"):
                address = checked(r"[a-zA-Z0-9.:_-]+", entry["address"])
                options += f"HostName {address}\nHostKeyAlias {host}\n"
        if ENV.get("GROMA_SSH_KEY") and subprocess.run(["ssh-add", "-l"], capture_output=True).returncode:
            key = folder / "key"
            key.write_text(ENV["GROMA_SSH_KEY"] + "\n")
            key.chmod(0o600)
            options += f"IdentityFile {key}\nIdentitiesOnly yes\n"
        path = folder / "config"
        path.write_text(options)
        command = ["toolkit/bin/groma-deploy", "apps", "--host", target, "--json"]
        if config.get("to", config.get("environment")) in ("prod", "production"):
            command.append("--allow-production")
        output = subprocess.check_output(command, env=dict(ENV, GROMA_SSH_CONFIG=str(path)), timeout=150)
        return json.loads(output)["apps"]


def latest(repo):
    if not repo.startswith("ghcr.io/"):
        return None
    try:
        output = subprocess.check_output(["docker", "buildx", "imagetools", "inspect", repo + ":latest"],
                                         text=True, stderr=subprocess.DEVNULL, timeout=25)
        return re.search(r"^Digest:\s+(" + DIGEST + r")$", output, re.M)[1]
    except (subprocess.SubprocessError, TypeError, OSError):
        return "unknown"


def snapshot(app, release):
    if not release or app["release"] != release or not app["services"]:
        raise ValueError("Active release does not match successful operation")
    rows = []
    for service in app["services"]:
        repo = checked(r"[a-z0-9_./-]+", service["image"].split("@")[0].split(":")[0])
        expected = service["image"].partition("@")[2]
        current = latest(repo)
        for instance in service["instances"] or [{}]:
            matches = {x.partition("@")[2] for x in instance.get("digests") or []
                       if x.startswith(repo + "@") and re.fullmatch(DIGEST, x.partition("@")[2])}
            digest = expected if expected in matches else next(iter(matches)) if len(matches) == 1 else None
            rows.append(dict(service=service["name"], repo=repo, digest=digest, latest=current,
                             image=instance.get("imageID"), revision=instance.get("revision"),
                             state=instance.get("state", "missing"), health=instance.get("health", "unknown")))
    return dict(release=release, environment=app["environment"], app=app["name"], rows=rows,
                observed=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))


def main():
    config = json.loads(ENV["GROMA_INPUT"])
    env = config.get("to", config.get("environment"))
    target = config.get("to-target", config.get("expected-target"))
    result = json.loads(Path(sys.argv[1]).read_text())
    if ENV["OPERATION"] == "inventory":
        release = result["currentRelease"]
    else:
        if not result["verification"]["ok"]:
            raise ValueError("Deployment verification failed")
        release = result["release"]
    name = ENV["GITHUB_REPOSITORY"].split("/")[1].lower().replace("-", "")
    app = next(a for a in inventory(config, target) if a["name"].replace("-", "") == name and a["environment"] == env)
    record = snapshot(app, release)
    print("IDEAS_RUNTIME_V1 " + base64.b64encode(json.dumps(record, separators=(",", ":")).encode()).decode())
    with open(ENV["GITHUB_STEP_SUMMARY"], "a") as out:
        print(f"### {name} · {env} · {release}\n\nService | Runtime | Health | GHCR latest\n---|---|---|---", file=out)
        for row in record["rows"]:
            digest = row["digest"]
            status = "—" if not row["latest"] else "Unknown" if not digest or row["latest"] == "unknown" else "Match" if digest == row["latest"] else "Drift"
            print(f"{row['service']} | `{(digest or row['image'] or 'missing')[:19]}` | {row['state']} / {row['health']} | {status}", file=out)


if __name__ == "__main__":
    main()
