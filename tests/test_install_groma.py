"""Exercise release selection, checksum and embedded identity verification offline."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

INSTALLER = Path(__file__).resolve().parents[1] / '.github/actions/install-groma/install.sh'
REVISION = 'a' * 40

class InstallTest(unittest.TestCase):
    def run_install(self, ref='v2.0.0', prerelease=False, bad_checksum=False, bad_revision=False, allow_latest='true', programs=('groma',), config=''):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'bin').mkdir()
            (root / 'assets').mkdir()
            (root / 'gh.json').write_text(json.dumps({'tag_name': 'v2.0.0', 'draft': False, 'prerelease': prerelease}))
            binary = ('#!/bin/sh\nif [ "$1" = version ]; then echo 2.0.0; else echo ' + ('b' * 40 if bad_revision else REVISION) + '; fi\n').encode()
            sums = ''
            for program in programs:
                archive = root / f'assets/{program}-linux-amd64.tar.gz'
                with tarfile.open(archive, 'w:gz') as tar:
                    entry = tarfile.TarInfo(program)
                    entry.size = len(binary)
                    entry.mode = 0o755
                    tar.addfile(entry, io.BytesIO(binary))
                checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
                sums += ('0' * 64 if bad_checksum else checksum) + '  ' + archive.name + '\n'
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
            env = dict(os.environ, FIXTURE=tmp, GROMA_CONFIG=str(root/'groma.yaml'), PATH=str(root/'bin')+os.pathsep+os.environ['PATH'], GROMA_REPOSITORY='Lamassau/groma', GROMA_REF=ref, ALLOW_LATEST=allow_latest, EXPECTED_CHECKSUM='', RUNNER_TEMP=tmp, GITHUB_WORKSPACE=tmp, GITHUB_OUTPUT=str(root/'output'))
            result = subprocess.run(['bash', str(INSTALLER)], env=env, text=True, capture_output=True)
            installed = root / 'toolkit/bin'
            self.installed = sorted(p.name for p in installed.iterdir()) if installed.exists() else []
            return result, (root/'output').read_text() if (root/'output').exists() else ''

    def test_stable_tag_revision_and_latest(self):
        for ref in ['v2.0.0', REVISION, 'latest']:
            with self.subTest(ref=ref):
                result, output = self.run_install(ref)
                self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                self.assertIn('revision='+REVISION, output)

    def test_installs_groma_deploy_and_falls_back_to_groma(self):
        for programs, used in [(('groma', 'groma-deploy'), 'groma-deploy'), (('groma',), 'groma')]:
            with self.subTest(programs=programs):
                result, _ = self.run_install(programs=programs)
                self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                self.assertIn(f'Installed {used} {REVISION}', result.stdout)
                self.assertEqual(self.installed, ['groma-deploy'])

    def test_untrusted_releases_and_artifacts_rejected(self):
        for options in [dict(prerelease=True), dict(ref=REVISION, prerelease=True), dict(bad_checksum=True), dict(bad_checksum=True, programs=('groma', 'groma-deploy')), dict(bad_revision=True), dict(ref='dev-'+REVISION), dict(ref='latest', allow_latest='false')]:
            with self.subTest(options=options):
                result, output = self.run_install(**options)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(output, '')

    def test_release_services_use_only_the_reviewed_build(self):
        # The fixture serves a stable release, so the reviewed prerelease is refused.
        result, output = self.run_install(config='release: {services: [web, api]}')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(output, '')
        _, output = self.run_install(config='name: app')
        self.assertIn('services=\n', output)
        result, _ = self.run_install(config='release: {services: ["web\\nrevision=x"]}')
        self.assertIn('Invalid release.services', result.stdout)

if __name__ == '__main__': unittest.main()
