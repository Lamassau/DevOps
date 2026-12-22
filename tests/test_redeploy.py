import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path


class Redeploy(unittest.TestCase):
    def test_central_tag(self):
        path = Path(__file__).resolve().parents[1] / '.github/workflows/reusable-groma-deploy.yml'
        code = path.read_text().split('id: mode\n')[1].split('run: |\n')[1].split('      - name:')[0]
        sha = 'a' * 40
        for suffix, valid in [('-123-1', True), ('-123-1-full', True), ('-123-1-db', False), ('-123-2', True), ('', True),
                              ('-invalid', False), ('-123-1-extra', False)]:
            with self.subTest(suffix=suffix), tempfile.NamedTemporaryFile() as output:
                result = subprocess.run(['bash', '-c', textwrap.dedent(code)], env={
                    **os.environ, 'GITHUB_REPOSITORY': 'lnyousif/ezPlates',
                    'GITHUB_SHA': sha, 'GITHUB_REF_NAME': 'dev-latest-' + sha + suffix,
                    'GITHUB_OUTPUT': output.name})
                self.assertEqual(result.returncode == 0, valid)
                if valid:
                    self.assertEqual(output.read(), b'registry=true\nreuse=true\n')
