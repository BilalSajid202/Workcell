"""Interrupt one transition at a time and inspect the next operator's view."""
import contextlib
import io
import json
import sys
from unittest.mock import patch

from tests.test_lifecycle import Cells
from workcell import cli, local, registry, resources, runtime
from workcell.result import Problem


class Interruptions(Cells):
    def interrupted(self, name):
        args = ["create", "--profile", "backend", "--name", name, "--format", "json"]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(args), 130)
        self.assertIn("WC_INTERRUPTED", json.loads(out.getvalue())["codes"])
        path = local.root("state") / "registry.json"
        before = path.read_bytes()
        self.assertEqual(self.call("doctor", name)["verdict"], "ERROR")
        self.assertEqual(before, path.read_bytes())
        self.assertEqual(self.call("create", name)["verdict"], "ERROR")
        self.assertEqual(before, path.read_bytes())

    def test_each_directory_intent(self):
        real = resources.provision
        self.profile.write_text(json.dumps(self.data | {"max_cells": 16}))
        for key in ["root", "tree", "build", *local.SERVICES, "secrets"]:
            def crash(c, current, target=key):
                if current == target:
                    raise KeyboardInterrupt
                real(c, current)
            with self.subTest(key=key), patch.object(resources, "provision", crash):
                self.interrupted(key)
                self.assertEqual(self.call("stop", key)["verdict"], "PASS")
                self.assertEqual(self.call("destroy", key, "--preview")["verdict"], "PASS")
        self.assertFalse(self.states)

    def test_each_service_intent(self):
        self.profile.write_text(json.dumps(self.data | {"max_cells": 16}))
        for stage in ("create", "start"):
            real = getattr(runtime, stage)
            for service in local.SERVICES:
                def crash(c, s, target=service, original=real):
                    if s == target:
                        raise KeyboardInterrupt
                    return original(c, s)
                with self.subTest(stage=stage, service=service), patch.object(runtime, stage, crash):
                    name = stage + "-" + service
                    self.interrupted(name)
                    self.assertNotIn("running", self.states.values())
                    ids = [cid for c in registry.read().values() for cid in c["containers"].values()]
                    self.assertEqual(sorted(ids), sorted(self.states))

    def test_lock_deadline(self):
        with registry.locked():
            with patch("workcell.registry.time.monotonic", side_effect=[10, 16]):
                with self.assertRaises(Problem) as cm:
                    with registry.locked():
                        self.fail("lock collision")
        self.assertEqual(cm.exception.code, "WC_LOCK")
        with registry.locked() as cells:
            self.assertEqual(cells, {})

    def test_replaced_directory(self):
        cell = self.new()
        old = resources.paths(cell)["postgres"]
        old.rename(self.base / "retained")
        old.mkdir(mode=0o700)
        self.assertIn("WC_OWNER", self.call("stop")["codes"])
        self.assertTrue(all(s == "running" for s in self.states.values()))

    def test_active_drain(self):
        self.new()
        with patch.object(runtime, "idle", side_effect=Problem("WC_BUSY")):
            self.assertIn("WC_BUSY", self.call("stop")["codes"])
        self.assertEqual(registry.read()["a"]["state"], "ready")
        self.assertEqual(self.call("stop")["verdict"], "PASS")

    def test_clean_process_environment(self):
        code, output = local.run([sys.executable, "-c",
                                  "import os;print(os.getenv('SECRET', 'absent'))"])
        self.assertEqual((code, output), (0, b"absent\n"))

    def test_unknown_flags_and_summary(self):
        for extra in (["--summary-only"], ["--profile", "duplicate"], ["--invalid"]):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc = cli.main(["create", "--profile", "backend", "--name", "x", *extra])
            self.assertEqual(rc, 2)
            self.assertNotIn("duplicate", out.getvalue())
        self.assertFalse(local.root("state").exists())
