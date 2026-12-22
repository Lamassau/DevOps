"""Plan from the last complete publication and commit only verified releases."""
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOTS = {
    "twtri": {"api": "Backends/api", "web": "frontends/web"},
    "earn-deal": {"activities-service": "backends/activities_service", "family-service": "backends/family_service",
                  "identity-service": "backends/identity_service", "rewards-service": "backends/rewards_service",
                  "ai-service": "workers/ai_worker", "earndeal-web": "frontends/earndeal_web"},
    "ezmenu": {**{n+"-service": "backends/"+n+"_service" for n in ("identity","restaurant","commerce","ezmeal")},
               **{n+"-web": "frontends/"+n+"_web" for n in ("ezmenu","operator","storefront")}},
    "ezplates": {"ezplates": "."},
    "futbalio": {**{n.replace("_","-"): "backends/"+n for n in
                   ("identity_service","football_service","feud_service","ingestion_worker")},
                 "futbalio-web": "frontends/futbalio_web"},
    "notslyapp": {"web": "."},
    "snotra": {"api": "api", "ui": "ui"},
}


def affected(app, path):
    roots = ROOTS[app]
    if path.startswith(("docs/", ".github/", "test/", "tests/", "config/", "infra/")) or (
            "/" not in path and (path.endswith((".md", ".code-workspace")) or path in
            ("VERSION", "versions.yaml", "LICENSE", "groma.catalog.json", "toolchain.json"))):
        return set()
    for name, root in roots.items():
        if path.startswith(root+"/"):
            return {name}
    if app == "twtri":
        return {"api"}
    if app == "snotra":
        return {"ui"} if path.startswith("examples/") else {"api"} if path.startswith(("setup/", ".groma/")) else set(roots)
    if app == "earn-deal" and path.startswith("backends/shared/"):
        return set(roots)
    if path.startswith(("backends/", "workers/")):
        return {n for n,r in roots.items() if r.startswith(("backends/", "workers/"))}
    if path.startswith("frontends/"):
        return {n for n,r in roots.items() if r.startswith("frontends/")}
    if path.startswith(("storage/database/", "services/mysql/")):
        return set()
    return set(roots)


def bump(version, rank):
    parts = list(map(int, version.split(".")))
    parts[rank] += 1
    return ".".join(map(str, parts[:rank+1]+[0]*(2-rank)))


def severity(message):
    if re.search(r"^\w+(?:\([^)]*\))?!:|^BREAKING[ -]CHANGE:", message, re.M):
        return 0
    return 1 if re.search(r"^feat(?:\([^)]*\))?:", message, re.M) else 2


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def git(*args):
    return run("git", *args)


def plan(app, state, sha, matrix):
    if set(ROOTS[app]) != set(state["services"]) or set(ROOTS[app]) != {m["service"] for m in matrix}:
        raise ValueError("Review changed application service inventory")
    base = state["source"]
    git("merge-base", "--is-ancestor", base, sha)
    changes = {}
    for commit in git("rev-list","--first-parent",base+".."+sha).splitlines():
        message = git("show","-s","--format=%B",commit)
        files = git("diff","--no-renames","--name-only","-z",commit+"^1",commit).split("\0")
        for name in set().union(*(affected(app,p) for p in files if p)):
            changes.setdefault(name, []).append((severity(message),commit))
    changed = []
    for row in matrix:
        name = row["service"]
        if name in changes:
            version = bump(state["services"][name]["version"], min(changes[name])[0])
            changed.append(dict(row, version=version))
    return changed, changes


def render(folder, state, changes, repo, date):
    def save(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value+"\n")
    def prepend(path, title, entry):
        previous = path.read_text().split("\n",1)[1].strip() if path.exists() else ""
        save(path, f"# {title}\n\n{entry}\n\n{previous}".strip())
    save(folder/"versions.yaml", json.dumps(state, indent=2, sort_keys=True))
    save(folder/"VERSION", state["version"])
    rows = [f"## {state['version']} · {date}", "", "Service | Previous | Version | Change | Source", "---|---|---|---|---"]
    for name,item in sorted(state["services"].items()):
        root = folder/"services"/name
        version, sha = item["version"], item["revision"]
        prev = (root/"VERSION").read_text().strip() if (root/"VERSION").exists() else "—"
        status = "Baseline" if prev == "—" else "Updated" if name in changes else "Unchanged"
        link = f"[{sha[:12]}](https://github.com/{repo}/commit/{sha})"
        rows.append(f"[{name}](services/{name}/CHANGELOG.md) | {prev} | {version} | {status} | {link}")
        if status == "Unchanged":
            continue
        save(root/"VERSION", version)
        notes = []
        for _,commit in changes.get(name, []):
            title = git("show","-s","--format=%s",commit).replace("<","&lt;").replace("@","@&#8203;")
            notes.append(f"- [{commit[:9]}](https://github.com/{repo}/commit/{commit}) {title}")
        prepend(root/"CHANGELOG.md", name, f"## {version} · {date}\n\n{link} · `{item['digest']}`\n\n"+"\n".join(notes))
    prepend(folder/"CHANGELOG.md", "Service releases", "\n".join(rows))


def digest(ref):
    output = run("docker","buildx","imagetools","inspect",ref)
    return re.search(r"^Digest:\s+(sha256:[a-f0-9]{64})$",output,re.M)[1]


def alias(image, tag, value):
    ref = image+":"+tag
    run("docker","buildx","imagetools","create","--prefer-index=false","--tag",ref,image+"@"+value)
    if digest(ref) != value:
        raise RuntimeError("Manifest digest changed for "+ref)


def main():
    repo, sha = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"]
    app = repo.lower().split("/")[1]
    branch = "origin/service-releases"
    state = json.loads(git("show",branch+":versions.yaml"))
    matrix = json.loads(os.environ["MATRIX"])
    selected, changes = plan(app,state,sha,matrix)
    if sys.argv[1] == "plan":
        with open(os.environ["GITHUB_OUTPUT"],"a") as out:
            print("selected="+json.dumps(selected,separators=(",",":")),file=out)
        return
    if selected != json.loads(os.environ["SELECTED"]):
        raise ValueError("Plan changed since build")
    if state["source"] == sha:
        return
    if changes:
        state["version"] = bump(state["version"],min(min(v)[0] for v in changes.values()))
    state["source"] = sha
    for row in selected:
        name = row["service"]
        image = "ghcr.io/"+repo.lower()+"-"+name
        state["services"][name] = dict(version=row["version"], revision=sha, digest=digest(image+":"+sha))
    if git("ls-remote","origin","refs/heads/develop").split()[0] != sha:
        raise ValueError("Superseded by a newer source commit")
    for name,item in state["services"].items():
        image = "ghcr.io/"+repo.lower()+"-"+name
        value = item["digest"]
        if digest(image+":"+item["revision"]) != value:
            raise ValueError("Unexpected source digest for "+name)
    tags = []
    for name,item in state["services"].items():
        image = "ghcr.io/"+repo.lower()+"-"+name
        version = "v"+item["version"]
        if name in changes or not state.get("published"):
            for tag in (version,version+"-dev."+os.environ["GITHUB_RUN_NUMBER"],"sha-"+item["revision"],"dev","latest"):
                alias(image,tag,item["digest"])
            tags.append(item["revision"]+":refs/tags/"+name+"/"+version)
        if name not in changes:
            alias(image,sha,item["digest"])
    folder = Path("../ledger")
    git("worktree","add","--detach",str(folder),branch)
    state["published"] = True
    for name,item in state["services"].items():
        if name in changes:
            path = folder/"images"/name/(item["digest"][7:]+".json")
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(item)+"\n")
    if changes:
        render(folder,state,changes,repo,datetime.date.today().isoformat())
    else:
        (folder/"versions.yaml").write_text(json.dumps(state,indent=2,sort_keys=True)+"\n")
    git("-C",str(folder),"add",".")
    git("-C",str(folder),"-c","user.name=github-actions[bot]","-c","user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit","-m","Record verified images for "+sha)
    git("push","--atomic","origin",git("-C",str(folder),"rev-parse","HEAD")+":refs/heads/service-releases",*tags)


if __name__ == "__main__":
    main()
