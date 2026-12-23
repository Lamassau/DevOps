"""Exercise release selection, checksum and embedded identity verification offline."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest

INSTALLER = Path(__file__).resolve().parents[1] / '.github/actions/install-groma/install.sh'
REVISION = 'a' * 40

class InstallTest(unittest.TestCase):
    def run_install(self, ref='v2.0.0', tag='v2.0.0', prerelease=False, bad_checksum=False, bad_revision=False, development='true', version=None, config=''):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'bin').mkdir()
            (root / 'assets').mkdir()
            (root / 'gh.json').write_text(json.dumps({'tag_name': tag, 'draft': False, 'prerelease': prerelease}))
            binary = ('#!/bin/sh\nif [ "$1" = version ]; then echo ' + tag.removeprefix('v') + '; else echo ' + ('b' * 40 if bad_revision else REVISION) + '; fi\n').encode()
            archive = root / 'assets/groma-deploy-linux-amd64.tar.gz'
            with tarfile.open(archive, 'w:gz') as tar:
                entry = tarfile.TarInfo('groma-deploy')
                entry.size = len(binary)
                entry.mode = 0o755
                tar.addfile(entry, io.BytesIO(binary))
            checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
            sums = ('0' * 64 if bad_checksum else checksum) + '  ' + archive.name + '\n'
            (root / 'assets/SHA256SUMS').write_text(sums)
            (root / 'bin/uname').write_text('#!/bin/sh\necho x86_64\n')
            (root / 'bin/gh').write_text('''#!/usr/bin/env python3
import json, os, pathlib, shutil, sys
root = pathlib.Path(os.environ['FIXTURE'])
a = sys.argv[1:]
release = json.loads((root/'gh.json').read_text())
if a[0] == 'api':
    endpoint = next(x for x in a if x.startswith('repos/'))
    if '/commits/' in endpoint: print('a' * 40)
    elif '--paginate' in a: print(json.dumps([release]))
    elif '--jq' in a: print(release['tag_name'])
    else: print(json.dumps(release))
elif a[:2] == ['release', 'download']:
    dest = pathlib.Path(a[a.index('--dir')+1])
    names = [a[i+1] for i, x in enumerate(a) if x == '--pattern']
    for name in names: shutil.copy(root/'assets'/name, dest/name)
else: sys.exit(1)
''')
            for p in (root / 'bin').iterdir(): p.chmod(0o755)
            (root / 'groma.yaml').write_text(config)
            installer = INSTALLER
            if version:  # a copy of the action with another default version
                installer = root / 'install.sh'
                shutil.copy(INSTALLER, installer)
                (root / 'groma-version').write_text(version + '\n')
            env = dict(os.environ, FIXTURE=tmp, GROMA_CONFIG=str(root/'groma.yaml'), PATH=str(root/'bin')+os.pathsep+os.environ['PATH'], GROMA_REF=ref, ALLOW_DEVELOPMENT_BUILD=development, EXPECTED_CHECKSUM='', RUNNER_TEMP=tmp, GITHUB_WORKSPACE=tmp, GITHUB_OUTPUT=str(root/'output'))
            result = subprocess.run(['bash', str(installer)], env=env, text=True, capture_output=True)
            return result, (root/'output').read_text() if (root/'output').exists() else ''

    def test_installs_a_stable_release_by_version_or_commit(self):
        for ref in ['v2.0.0', REVISION]:
            for development in ['true', 'false']:
                with self.subTest(ref=ref, development=development):
                    result, output = self.run_install(ref, development=development)
                    self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                    self.assertIn('revision='+REVISION, output)
                    self.assertIn(f'Installed groma-deploy {REVISION}', result.stdout)

    def test_only_dev_installs_a_development_build(self):
        build = dict(ref=REVISION, tag='dev-'+REVISION, prerelease=True)
        result, output = self.run_install(**build)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn('revision='+REVISION, output)
        result, output = self.run_install(**build, development='false')
        self.assertIn('only dev may use a development build', result.stdout)
        self.assertEqual(output, '')

    def test_the_default_version_comes_from_the_action(self):
        result, output = self.run_install(ref='', version='v2.0.0')
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn('revision='+REVISION, output)
        committed = INSTALLER.with_name('groma-version').read_text()
        self.assertTrue(re.fullmatch(r'(v\d+\.\d+\.\d+|[a-f0-9]{40})\n', committed), committed)

    def test_untrusted_releases_and_artifacts_rejected(self):
        for options in [dict(prerelease=True), dict(ref=REVISION, prerelease=True, development='false'), dict(bad_checksum=True),
                        dict(bad_revision=True), dict(ref='dev-'+REVISION), dict(ref='latest'), dict(ref='main')]:
            with self.subTest(options=options):
                result, output = self.run_install(**options)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(output, '')

    def test_reports_the_services_an_app_releases_on_their_own(self):
        _, output = self.run_install(config='release: {services: [web, api]}')
        self.assertIn('services=api,web\n', output)
        _, output = self.run_install(config='name: app')
        self.assertIn('services=\n', output)
        result, _ = self.run_install(config='release: {services: ["web\\nrevision=x"]}')
        self.assertIn('Invalid release.services', result.stdout)

if __name__ == '__main__': unittest.main()
