"""Mirror the DevOps switch into an explicit local list of private callers."""
import argparse
import re
import subprocess
from pathlib import Path

def gh(*args):
    return subprocess.check_output(['gh',*args],text=True).strip()

def sync(path, labels):
    key = 'LAMASSAU_RUNNER_MODE'
    mode = gh('variable','get',key,'-R','Lamassau/DevOps')
    if mode not in ('hosted','local'):
        raise ValueError('Expected hosted or local')
    failures = []
    for repo in path.read_text().splitlines():
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
            raise ValueError('Invalid repository')
        try:
            if gh('api',f'repos/{repo}','--jq','.private') != 'true':
                print('Skipping public repository',repo)
                continue
            if labels:
                gh('label','create','lamassau-runners','--repo',repo,'--color','28699B','--description','Use the local lamassau-gaa pool for eligible PR jobs','--force')
            old = gh('api',f'repos/{repo}/actions/variables?per_page=100','--paginate','--jq',f'.variables[] | select(.name=="{key}") | .value')
            if old!=mode:
                gh('variable','set',key,'--body',mode,'-R',repo)
            if gh('variable','get',key,'-R',repo)!=mode:
                raise RuntimeError('Mode verification failed')
            print(repo,mode,flush=True)
        except (subprocess.CalledProcessError,RuntimeError):
            failures.append(repo)
    if failures:
        raise SystemExit('Failed to sync '+', '.join(failures))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('repositories',type=Path)
    parser.add_argument('--labels',action='store_true')
    args=parser.parse_args()
    sync(args.repositories,args.labels)
