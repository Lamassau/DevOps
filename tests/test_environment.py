import re
import subprocess
import unittest
from pathlib import Path


class EnvironmentTests(unittest.TestCase):
    workflows = Path(__file__).resolve().parents[1] / ".github/workflows"

    def test_environment_guard(self):
        for op in ("deploy", "promote"):
            text = (self.workflows / f"reusable-groma-{op}.yml").read_text()
            policy = text.split("  policy:\n", 1)[1].split("run: |\n", 1)[1]
            code = re.split(r"^  \w+:$", policy, flags=re.M)[0]
            for target, rules, allowed in [
                ("dev", "[]", True), ("staging", "[]", True),
                ("production", "[]", False), ("prod", "[]", False),
                ("production", '[{"type":"required_reviewers","reviewers":[{}]}]', True),
            ]:
                result = subprocess.run(
                    ["bash", "-c", 'gh() { echo "$FIXTURE"; }\n' + code],
                    env={"TARGET": target, "GITHUB_REPOSITORY": "test/example",
                         "FIXTURE": '{"name":"' + target + '","protection_rules":' + rules + '}'},
                    capture_output=True)
                self.assertEqual(result.returncode == 0, allowed, (op, target, result.stderr))

    def test_delivery(self):
        inventories = []
        for op in ("deploy", "promote"):
            text = (self.workflows / f"reusable-groma-{op}.yml").read_text()
            jobs = text.split("\njobs:\n")[1]
            before, deployment = jobs.split("\n  deploy:\n")
            deploy, rest = re.split(r"\n  (?:rollback|tag):\n", deployment)
            self.assertNotIn("secrets.GROMA_RUNTIME_", before + rest)
            self.assertNotIn("secrets.SSH_PRIVATE_KEY", before)
            self.assertNotIn("toJSON(secrets)", jobs)
            self.assertNotIn("BWS_ACCESS_TOKEN", text)
            self.assertNotIn("GROMA_VAULT_", text)
            self.assertIn("environment: ${{ inputs.", deploy)
            self.assertIn("environment: ${{ inputs.", rest if op == "deploy" else before)
            names = re.findall(r"secrets\.(GROMA_RUNTIME_\w+)", deploy)
            self.assertTrue(names)
            for name in names:
                logical = name.removeprefix("GROMA_RUNTIME_").lower().replace("_", "-")
                self.assertIn(f"'{logical}') && secrets.{name} || ''", deploy)
            inventories.append(names)
        self.assertEqual(*inventories)
