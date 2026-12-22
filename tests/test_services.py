import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("services",Path(__file__).resolve().parents[1]/".github/actions/services/services.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class Releases(unittest.TestCase):
    def test_ownership(self):
        self.assertEqual(sum(map(len,s.ROOTS.values())),24)
        for app, services in s.ROOTS.items():
            self.assertFalse(s.affected(app,"CHANGELOG.md"))
            self.assertFalse(s.affected(app,".github/workflows/deploy-dev.yml"))
            for name, root in services.items():
                self.assertEqual(s.affected(app,root+"/src/app.ts"),{name})
                self.assertNotIn(name,("mysql","db","cache"))
        self.assertEqual(s.affected("ezmenu","backends/shared/src/a.ts"),
                         {"identity-service","commerce-service","restaurant-service","ezmeal-service"})
        self.assertEqual(s.affected("earn-deal","backends/shared/load-secrets.mjs"),set(s.ROOTS["earn-deal"]))
        self.assertEqual(s.affected("earn-deal","frontends/earndeal_web/src/page.tsx"),{"earndeal-web"})
        self.assertEqual(s.affected("twtri","db/migrations/002.sql"),{"api"})

    def test_semver(self):
        for message, expected in [("feat(web)!: x","2.0.0"),("feat: x","1.3.0"),("fix: x","1.2.4"),
                                  ("change\nBREAKING CHANGE: remove endpoint","2.0.0")]:
            self.assertEqual(s.bump("1.2.3",s.severity(message)),expected)
