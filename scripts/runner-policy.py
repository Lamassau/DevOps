"""Apply the DevOps runner policy to the current fleet's Linux workflow layouts."""
from pathlib import Path
import re
import sys

LOCAL = """github.event.repository.private == true && github.event_name != 'pull_request_target' && (!github.event.pull_request || github.event.pull_request.head.repo.full_name == github.repository) && (vars.LAMASSAU_RUNNER_MODE == 'local' || (github.event_name == 'pull_request' && contains(github.event.pull_request.labels.*.name, 'lamassau-runners')))"""
POOL = """fromJSON('["self-hosted","linux","x64","lamassau-gaa"]')"""
LABEL_EVENT = "github.event_name != 'pull_request' || (github.event.action != 'labeled' && github.event.action != 'unlabeled') || github.event.label.name == 'lamassau-runners'"

def route(match):
    value = match[1]
    if 'Windows' in value or not ('lamassau-gaa' in value or value in ('ubuntu-latest','ubuntu-24.04')):
        return match[0]
    hosted = 'ubuntu-24.04' if 'ubuntu-24.04' in value or 'ubuntu-latest' not in value else 'ubuntu-latest'
    expr = f"{LOCAL} && {POOL} || '{hosted}'"
    if 'matrix.arch' in value:
        expr = f"matrix.arch == 'arm64' && 'ubuntu-24.04-arm' || ({expr})"
    if 'matrix.platformsText' in value:
        expr = f"contains(matrix.platformsText, 'arm64') && 'ubuntu-24.04' || ({expr})"
    if "needs.validate.outputs.registry" in value:
        expr = expr.replace("contains(matrix.platformsText, 'arm64')", "(needs.validate.outputs.registry == 'true' || contains(matrix.platformsText, 'arm64'))")
    return '    runs-on: ${{ '+expr+' }}'

def guard(match):
    body = match[0]
    condition = re.search(r'^    if: (.+)$',body,re.M)
    if condition:
        old = condition[1].removeprefix('${{').removesuffix('}}').strip()
        return body[:condition.start()]+"    if: ${{ ("+LABEL_EVENT+") && ("+old+") }}"+body[condition.end():]
    return body.replace('\n','\n    if: ${{ '+LABEL_EVENT+' }}\n',1)

def apply(text):
    text = re.sub(r'(Lamassau/DevOps/\.github/workflows/[\w.-]+@)(?:[0-9a-f]{40}|v0\.1\.1)\b',r'\g<1>v1',text)
    text = re.sub(r'^    runs-on: (.+)$',route,text,flags=re.M)
    text = text.replace('label the PR "self-hosted"', 'label the PR "lamassau-runners"')
    if '\n  pull_request:\n' not in text or LABEL_EVENT in text or 'anukur-ue583' in text:
        return text
    if '\n    types: [' in text:
        text = re.sub(r'(?m)^(    types: \[.*)\]$',r'\1, labeled, unlabeled]',text,count=1)
    elif '\n    types:\n' in text:
        text = text.replace('\n    types:\n','\n    types:\n      - labeled\n      - unlabeled\n',1)
    else:
        text = text.replace('\n  pull_request:\n','\n  pull_request:\n    types: [opened, synchronize, reopened, labeled, unlabeled]\n',1)
    # Unrelated label changes must not cancel the actual PR build.
    head, jobs = text.split('\njobs:\n',1)
    head = re.sub(r'^  group: (.+)$',lambda m:m[0]+"${{ ("+LABEL_EVENT+") && '-active' || '-ignored' }}",head,flags=re.M)
    jobs = re.sub(r'^  [\w-]+:\n(?:^    .*\n|^\n)*',guard,jobs,flags=re.M)
    return head+'\njobs:\n'+jobs

if __name__ == '__main__':
    for arg in sys.argv[1:]:
        p = Path(arg)
        before = p.read_text()
        after = apply(before)
        if after!=before:
            p.write_text(after)
