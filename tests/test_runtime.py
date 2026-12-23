"""The inventory step asks Groma for the environment's host by app config, not by address."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

RUNTIME = Path(__file__).resolve().parents[1] / '.github/actions/runtime/runtime.py'


class InventoryTest(unittest.TestCase):
    def test_groma_reads_the_host_from_the_app(self):
        spec = importlib.util.spec_from_file_location('runtime', RUNTIME)
        runtime = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runtime)
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / 'toolkit/bin/groma-deploy'
            fake.parent.mkdir(parents=True)
            # Answers with its own arguments and the SSH settings it was given.
            fake.write_text('#!/usr/bin/env python3\nimport json, os, sys\n'
                            'print(json.dumps({"apps": [sys.argv[1:], open(os.environ["GROMA_SSH_CONFIG"]).read()]}))\n')
            fake.chmod(0o755)
            before = os.getcwd()
            os.chdir(tmp)
            self.addCleanup(os.chdir, before)
            with mock.patch.object(runtime, 'ENV', {'APP_ROOT': '/app', 'PATH': os.environ['PATH']}):
                args, ssh = runtime.inventory({'config-path': 'groma.yaml'}, 'dev')
                production, _ = runtime.inventory({}, 'production')
            os.chdir(before)
        self.assertEqual(args, ['apps', '--config', '/app/groma.yaml', '--env', 'dev', '--json'])
        self.assertIn('StrictHostKeyChecking yes', ssh)
        self.assertNotIn('IdentityFile', ssh)
        self.assertEqual(production[-1], '--allow-production')


if __name__ == '__main__':
    unittest.main()
