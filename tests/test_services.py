import contextlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("services",Path(__file__).resolve().parents[1]/".github/actions/services/services.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class Releases(unittest.TestCase):
    def test_ownership(self):
        folders = {"api": "backends/api", "worker": "workers/jobs", "web": "frontends/web", "admin": "frontends/admin"}
        cases = {"backends/api/src/a.ts": {"api"}, "workers/jobs/run.ts": {"worker"}, "frontends/web/page.tsx": {"web"},
                 "backends/shared/a.ts": {"api", "worker"}, "frontends/shared.ts": {"web", "admin"},
                 "package.json": set(folders), "storage/database/seed.sql": set(),
                 "CHANGELOG.md": set(), ".github/workflows/deploy-dev.yml": set()}
        for path, services in cases.items():
            with self.subTest(path=path):
                self.assertEqual(s.affected(folders, {}, path), services)

    def test_shared_paths(self):
        folders = {"api": "api", "web": "web"}
        shared = {"": ["api"], "examples/": ["web"], "examples/data/": ["api", "web"]}
        cases = {"db/001.sql": {"api"}, "examples/a.md": {"web"}, "examples/data/a.json": {"api", "web"},
                 "web/page.tsx": {"web"}, "docs/a.md": set()}
        for path, services in cases.items():
            with self.subTest(path=path):
                self.assertEqual(s.affected(folders, shared, path), services)

    def test_load_app(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
            Path("groma.yaml").write_text("services:\n  db: {configDir: db}\n  web: {configDir: src/}\nrelease: {services: [web]}\n")
            self.assertEqual(s.load_app(), ({"web": "src"}, {}))
            Path(".github").mkdir()
            s.SHARED_PATHS.write_text('{"setup/": ["web"]}')
            self.assertEqual(s.load_app(), ({"web": "src"}, {"setup/": ["web"]}))
            s.SHARED_PATHS.write_text('{"setup/": ["db"]}')
            with self.assertRaisesRegex(ValueError, "unknown services: db"):
                s.load_app()

    def test_semver(self):
        for message, expected in [("feat(web)!: x","2.0.0"),("feat: x","1.3.0"),("fix: x","1.2.4"),
                                  ("change\nBREAKING CHANGE: remove endpoint","2.0.0")]:
            self.assertEqual(s.bump("1.2.3",s.severity(message)),expected)
