import json
import os
from pathlib import Path
import tempfile
import textwrap
import time
import unittest
from unittest.mock import patch
from publish import capacity, ready, LABELS, HOSTS

WORKFLOWS = Path(__file__).resolve().parents[1] / '.github/workflows'
HOSTED = ['ubuntu-24.04']


def execute(name, **values):
    workflow = (WORKFLOWS/name).read_text()
    code = workflow.split("python3 - <<'PY'\n", 1)[1].split('\n          PY', 1)[0]
    with tempfile.NamedTemporaryFile(mode='r') as output:
        with patch.dict(os.environ, dict(values, GITHUB_OUTPUT=output.name), clear=True):
            exec(textwrap.dedent(code), {})
        return {key: json.loads(value) for key, value in
                (line.split('=', 1) for line in output.read().splitlines())}


def pick(mode='auto', trusted='true', mini='', book=''):
    return execute('select-runner.yml', MODE=mode, TRUSTED=trusted, MINI=mini, BOOK=book)


class Pool(unittest.TestCase):
    def test_capacity(self):
        self.assertTrue(capacity(4, 6000, 2, 1, 2))
        for args in [(4, 2000, 1, 0, 2), (4, 5000, 4, 0, 2), (4, 6000, 1, 2, 2), (2, 6000, 1, 1, 2)]:
            self.assertFalse(capacity(*args))

    def test_only_matching_idle(self):
        name = HOSTS['MINI']
        row = dict(name=name, labels=[dict(name=k) for k in LABELS | {name}],
                   status='online', busy=False)
        self.assertTrue(ready(row, name))
        for change in [dict(busy=True),dict(status='offline'),dict(labels=[]),dict(name='other')]:
            self.assertFalse(ready({**row, **change}, name))

    def test_fallback(self):
        now = int(time.time())
        for value in ['', '0', str(now-180), str(now+1000), 'bad']:
            self.assertEqual(pick(mini=value)['runner'], HOSTED)
        self.assertEqual(pick(trusted='false', mini=str(now))['runner'], HOSTED)
        self.assertEqual(pick(mode='github', book=str(now))['runner'], HOSTED)
        with self.assertRaises(SystemExit):
            pick(mode='local')

    def test_matrix(self):
        now = str(int(time.time()))
        for mode, mini, book, expected in [
            ('auto','','',[HOSTED]*3), ('auto',now,'',['MINI',HOSTED,HOSTED]),
            ('auto','',now,['BOOK',HOSTED,HOSTED]), ('auto',now,now,['MINI','BOOK',HOSTED]),
            ('local',now,now,['MINI','BOOK','MINI'])]:
            choice = pick(mode, mini=mini, book=book)
            jobs = execute('reusable-pr-image-builds.yml', COMPONENTS='[1,2,3]', MODE=mode,
                           PRIMARY=json.dumps(choice['runner']), SECONDARY=json.dumps(choice['second']))['matrix']['include']
            self.assertEqual([j['component'] for j in jobs], [1,1,2,2,3,3])
            self.assertEqual([j['target'][-1] for j in jobs[::2]],
                             [HOSTS[x] if x != HOSTED else HOSTED[0] for x in expected])
            self.assertTrue(all(j['target']==['ubuntu-24.04-arm'] for j in jobs[1::2]))


if __name__ == '__main__':
    unittest.main()
