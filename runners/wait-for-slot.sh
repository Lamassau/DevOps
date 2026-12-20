#!/usr/bin/env bash
# GitHub invokes .sh hooks with Bash. Track the worker, not the short-lived hook.
set -euo pipefail
exec /usr/bin/python3 - "$PPID" <<'PY'
import fcntl, os, time
from pathlib import Path
import sys

def process(pid):
    data = Path(f'/proc/{pid}/stat').read_text()
    fields = data[data.rindex(')')+2:].split()
    return data[data.index('(')+1:data.rindex(')')], int(fields[1]), fields[19]

pid = int(sys.argv[1])
while pid > 1:
    name, parent, start = process(pid)
    if name == 'Runner.Worker':
        break
    pid = parent
else:
    sys.exit('No Runner.Worker ancestor. Check the runner service.')

limit = int(os.environ.get('AGAWAM_MAX_JOBS', '2'))
if not 1 <= limit <= 32:
    sys.exit('Invalid AGAWAM_MAX_JOBS')
root = Path.home()/'.local/state/agawam-slots'
root.mkdir(mode=0o700, parents=True, exist_ok=True)
deadline = time.monotonic() + 1800
while time.monotonic() < deadline:
    with (root/'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for slot in root.glob('*.slot'):
            try:
                holder, birth = slot.read_text().split()
                if process(int(holder))[2] == birth:
                    continue
            except (FileNotFoundError, ProcessLookupError, ValueError):
                pass
            slot.unlink(missing_ok=True)
        if len(list(root.glob('*.slot'))) < limit:
            (root/f'{pid}.slot').write_text(f'{pid} {start}')
            print(f'Acquired a local slot for worker {pid} (limit {limit})')
            sys.exit(0)
    time.sleep(2)
sys.exit('Timed out waiting for a local slot')
PY
