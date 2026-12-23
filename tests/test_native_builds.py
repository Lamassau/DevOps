import os
from pathlib import Path
import subprocess
import textwrap
import unittest

workflows = Path(__file__).resolve().parents[1]/'.github/workflows'

class NativeBuilds(unittest.TestCase):
    def test_release_architecture(self):
        source = (workflows/'reusable-groma-deploy.yml').read_text()
        self.assertNotIn('setup-qemu-action', source)
        self.assertIn("matrix.platformsText == 'linux/arm64' && 'ubuntu-24.04-arm'", source)
        self.assertIn('cache-from: ${{ steps.layers.outputs.from }}', source)
        self.assertIn('timeout-minutes: 20', source.split('  build:\n    needs:')[1][:1100])
        guard = source.split('id: native\n')[1].split('run: |\n')[1].split('      - uses:')[0]
        for target, runner, ok in [('amd64','X64',True), ('arm64','ARM64',True),
                                   ('arm64','X64',False), ('amd64,linux/arm64','X64',False)]:
            r = subprocess.run(['bash','-c',textwrap.dedent(guard)],capture_output=True,
                env=dict(os.environ,PLATFORMS='linux/'+target,RUNNER_ARCH=runner,SERVICE='example'))
            self.assertEqual(r.returncode == 0,ok)

    def test_pr_architecture(self):
        source = (workflows/'reusable-pr-image-builds.yml').read_text()
        self.assertIn("""vars.GROMA_PR_ARM64 == 'true' && '["amd64","arm64"]' || '["amd64"]'""",source)
        self.assertIn('timeout-minutes: 20',source)
