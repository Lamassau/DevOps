import runpy
import unittest
from pathlib import Path

root = Path(__file__).resolve().parents[1]
policy = runpy.run_path(str(root / 'scripts/runner-policy.py'))

class RunnerPolicyTest(unittest.TestCase):
    def test_templates_and_workflows(self):
        for path in [*root.glob('.github/workflows/reusable-*.yml'),
                     *root.glob('templates/groma-app/*.yml'), *root.glob('examples/caller-workflows/*.yml')]:
            text = path.read_text()
            self.assertEqual(policy['apply'](text), text, path)
            for line in text.splitlines():
                if 'runs-on:' in line:
                    self.assertIn(policy['LOCAL'], line, path)
                    self.assertIn(policy['POOL'], line, path)
                    self.assertIn("|| 'ubuntu-", line, path)
                if 'uses: Lamassau/DevOps/.github/workflows/' in line:
                    if 'templates/groma-app' in str(path) and 'reusable-groma-plan' not in line:
                        self.assertRegex(line, r'@[a-f0-9]{40}$', path)
                    else:
                        self.assertTrue(line.endswith('@v1'), path)

    def test_preserve_triggers_and_job_conditions(self):
        source = """on:
  pull_request:
    types: [opened, synchronize]
jobs:
  test:
    if: always()
    runs-on: [self-hosted, linux, x64, lamassau-gaa]
"""
        result = policy['apply'](source)
        self.assertIn('types: [opened, synchronize, labeled, unlabeled]', result)
        self.assertIn('&& (always())', result)
        self.assertEqual(result, policy['apply'](result))

    def test_architecture(self):
        text = (root / '.github/workflows/reusable-pr-image-builds.yml').read_text()
        self.assertIn("matrix.arch == 'arm64' && 'ubuntu-24.04-arm' || (", text)
        self.assertIn('head.repo.full_name == github.repository', text)
