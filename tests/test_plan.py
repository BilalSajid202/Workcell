import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workcell import cli, local
from workcell.result import EXITS, Result, Problem


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.enterContext(contextlib.chdir(self.base))
        self.enterContext(patch.dict(os.environ, XDG_CONFIG_HOME=str(self.base / "cfg"),
                                     XDG_STATE_HOME=str(self.base / "state"), SECRET="SECRET_MARKER"))
        self.repo = self.base / "repo"
        self.repo.mkdir()
        os.chdir(self.repo)
        self.git("init", "-q")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "user.name", "Fixture")
        Path("source").write_text("original")
        self.git("add", "source")
        self.git("commit", "-qm", "base")
        self.cfg = local.root("config")
        for d in ("profiles", "recipes"):
            (self.cfg / d).mkdir(parents=True)
        self.profile = self.cfg / "profiles/backend.json"
        self.data = dict(ref="HEAD", services=list(local.SERVICES), recipe="backend-v1", max_cells=4, lease_hours=8)
        self.profile.write_text(json.dumps(self.data))
        self.image = "sha256:" + "1" * 64
        recipe = {s: dict(image=self.image, memory_mb=512, command=["/app"], health=["/probe"])
                  for s in local.SERVICES}
        recipe["worker"]["idle"] = ["/idle"]
        (self.cfg / "recipes/backend-v1.json").write_text(json.dumps(recipe))
        self.inspect = self.enterContext(patch("workcell.local.docker", return_value=(0, self.image.encode())))
        self.inspect.side_effect = lambda op, *args, **kwargs: ((0, b"linux") if op == "info"
                                                               else self.inspect.return_value)

    def git(self, *args):
        return local.git(Path.cwd(), *args)[1]

    def call(self, op="plan", name="a", *extra, summary=False):
        argv = [op, "--name", name, "--format", "json", *extra]
        if op in ("plan", "create"):
            argv += ["--profile", "backend"]
        if summary:
            argv.append("--summary-only")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(argv)
        self.assertEqual(err.getvalue(), "")
        self.assertNotIn("SECRET_MARKER", out.getvalue())
        obj = json.loads(out.getvalue())
        self.assertEqual(code, EXITS[obj["verdict"]], obj)
        return obj


class Plan(Fixture):
    def test_read_only(self):
        before = self.git("worktree", "list", "--porcelain")
        self.assertEqual(self.call()["verdict"], "PASS")
        self.inspect.return_value = (1, b"")
        obj = self.call(summary=True)
        self.assertEqual(len(obj), 7)
        self.assertEqual(obj["codes"], ["WC_IMAGE_ABSENT"])
        self.assertEqual(obj["finding_count"], 4)
        self.assertEqual(before, self.git("worktree", "list", "--porcelain"))
        self.assertFalse(local.root("state").exists())
        self.assertTrue(all(c.args[0] in ("info", "image") for c in self.inspect.call_args_list))

    def test_untrusted(self):
        for raw in (b'{"ref":1,"ref":2}', b'{', b'1' * 65537, b'\xff',
                    *(json.dumps(self.data | bad).encode() for bad in (
                        {"services": ["bad"]}, {"max_cells": True}, {"ref": "x;touch MARK"},
                        {"ref": "https://example.invalid"}, {"extra": 1}, {"recipe": "../escape"}))):
            self.profile.write_bytes(raw)
            self.assertEqual(self.call()["verdict"], "INVALID")
        self.profile.unlink()
        self.assertEqual(self.call()["verdict"], "INCOMPLETE")
        self.profile.symlink_to(self.repo / "source")
        self.assertEqual(self.call()["verdict"], "INVALID")
        self.assertFalse(self.inspect.called)

    def test_mixed(self):
        self.profile.write_text(json.dumps(self.data | {"services": ["worker"]}))
        self.inspect.return_value = (1, b"")
        obj = self.call()
        self.assertEqual(obj["verdict"], "FAIL")
        self.assertFalse(obj["coverage_complete"])

    def test_hooks(self):
        self.git("config", "filter.bad.smudge", "touch MARK")
        self.assertIn("WC_FILTER", self.call()["codes"])
        self.assertFalse(Path("MARK").exists())

    def test_limits(self):
        with self.assertRaises(Problem) as cm:
            local.run(["sleep", "10"], timeout=.05)
        self.assertEqual(cm.exception.code, "WC_LIMIT")

    def test_precedence(self):
        result = Result("plan")
        for code, verdict in zip([None, "WC_OVERDUE", "WC_MISSING", "WC_QUOTA", "WC_INPUT", "WC_CORRUPT"],
                                 ["PASS", "REVIEW", "INCOMPLETE", "FAIL", "INVALID", "ERROR"]):
            if code:
                result.add(code)
            for fmt in (True, False):
                self.assertEqual(result.output(fmt, False)[0], EXITS[verdict])
