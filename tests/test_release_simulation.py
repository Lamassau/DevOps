"""Exercise the complete release planner with a fake registry and no builds."""
import contextlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from test_services import s


class Simulation(unittest.TestCase):
    def test_baseline_then_frontend_change(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
            def git(*args):
                return s.git("-c","user.name=CI","-c","user.email=test@example.invalid",*args)
            git("init","--bare","remote")
            git("init","-b","develop","app")
            with contextlib.chdir("app"):
                git("remote","add","origin","../remote")
                web=Path("frontends/web/a.js")
                web.parent.mkdir(parents=True)
                web.write_text("1")
                Path("groma.yaml").write_text("services:\n  api: {configDir: api}\n  web: {configDir: frontends/web}\nrelease: {services: [web, api]}\n")
                git("add",".")
                git("commit","-m","feat: baseline")
                base=git("rev-parse","HEAD")
                git("worktree","add","--detach","../baseline")
                old="sha256:"+"1"*64
                new="sha256:"+"2"*64
                repo="example/app"
                state=dict(source=base,version="1.0.0",published=True,services={
                    n:dict(revision=base,version="1.0.0",digest=old) for n in ("api","web")})
                s.render(Path("../baseline"),state,{},repo,"2026-01-01")
                git("-C","../baseline","add",".")
                git("-C","../baseline","commit","-m","baseline")
                git("-C","../baseline","push","origin","HEAD:refs/heads/service-releases")
                web.write_text("2")
                git("commit","-am","feat(web): revise home")
                git("push","origin","develop")
                head=git("rev-parse","HEAD")
                matrix=[dict(service=n) for n in ("api","web")]
                selected,changes=s.plan(state,head,matrix)
                self.assertEqual(selected,[dict(service="web",version="1.1.0")])
                env=dict(GITHUB_REPOSITORY=repo,GITHUB_SHA=head,MATRIX=json.dumps(matrix),SELECTED=json.dumps(selected),GITHUB_RUN_NUMBER="7")
                with mock.patch.dict(os.environ,env), mock.patch.object(s.sys,"argv",["services","publish"]), \
                     mock.patch.object(s,"alias") as tag, mock.patch.object(s,"digest",side_effect=lambda ref: new if ref.endswith(head) else old):
                    s.main()
                tag.assert_any_call("ghcr.io/example/app-web","v1.1.0",new)
                tag.assert_any_call("ghcr.io/example/app-api",head,old)
                self.assertNotIn(mock.call("ghcr.io/example/app-api","latest",old),tag.call_args_list)
                record=json.loads(git("show","origin/service-releases:versions.yaml"))
                self.assertEqual(record["services"]["api"],state["services"]["api"])
                self.assertEqual(record["services"]["web"]["revision"],head)
                self.assertEqual(git("ls-remote","origin","refs/tags/web/v1.1.0").split()[0],head)
                self.assertIn("Unchanged",git("show","origin/service-releases:CHANGELOG.md"))
                self.assertEqual(s.plan(record,head,matrix),([],{}))
