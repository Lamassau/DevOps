"""Publish a short-lived, non-secret availability signal from one Fedora host."""
import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path

HOSTS = {'MINI': 'MacMini-Fedora-Agawam', 'BOOK': 'Macbook-Fedora-Agawam'}
LABELS = {'linux', 'x64', 'self-hosted', 'lamassau-gaa'}


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True, timeout=15).strip()


def capacity(cpu, available_mb, load, active, limit):
    slots = min(limit, max(1, cpu // 2))
    return active < slots and available_mb >= 3072 and load < cpu * .90


def ready(runner, name):
    labels = {item['name'].lower() for item in runner['labels']}
    return (runner['name'] == name and runner['status'] == 'online'
            and runner['busy'] is False and LABELS | {name.lower()} <= labels)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('host', choices=HOSTS)
    p.add_argument('repos', type=Path)
    p.add_argument('--limit', type=int, default=2)
    p.add_argument('--apply', action='store_true')
    args = p.parse_args()
    repos = sorted(set(args.repos.read_text().splitlines()))
    if not repos or not all(re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+', r) for r in repos):
        p.error('Supply one owner/repository per line')
    mem = int(re.search(r'MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text())[1]) // 1024
    workers = subprocess.check_output(['ps','-e','-o','comm='], text=True).splitlines().count('Runner.Worker')
    room = capacity(len(os.sched_getaffinity(0)), mem, os.getloadavg()[0], workers, args.limit)
    failures = []
    for repo in repos:
        try:
            snapshot = int(time.time())
            runners = json.loads(gh('api', 'repos/'+repo+'/actions/runners?per_page=100'))['runners']
            available = room and any(ready(r, HOSTS[args.host]) for r in runners)
            print(repo, 'available' if available else 'unavailable', flush=True)
            if args.apply:
                gh('variable', 'set', 'AGAWAM_'+args.host, '--repo', repo,
                   '--body', str(snapshot) if available else '0')
        except (subprocess.SubprocessError, ValueError, KeyError, OSError):
            failures.append(repo)
    if failures:
        raise SystemExit('Check runner read and variable write permissions for '+', '.join(failures))


if __name__ == '__main__':
    main()
