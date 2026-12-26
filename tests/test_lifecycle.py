from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from workcell import lifecycle, local, registry, resources, runtime
from workcell.result import Problem
from tests.test_plan import Fixture


class Cells(Fixture):
    def setUp(self):
        super().setUp()
        self.states = {}
        self.order = []
        self.enterContext(patch.object(resources, "temporary", lambda c: self.base / c["id"]))
        self.enterContext(patch.object(runtime, "create", self.create))
        self.enterContext(patch.object(runtime, "start", self.start))
        self.enterContext(patch.object(runtime, "stop", self.stop))
        self.enterContext(patch.object(runtime, "observe", self.observe))
        self.enterContext(patch.object(runtime, "audit", self.observe))
        self.enterContext(patch.object(runtime, "idle"))

    def create(self, c, s):
        cid = c["id"] + str(local.SERVICES.index(s)) * 32
        self.states[cid] = "created"
        return cid

    def observe(self, c):
        return {s: self.states[cid] for s, cid in c["containers"].items()}

    def start(self, c, s):
        self.order.append(s)
        self.states[c["containers"][s]] = "running"

    def stop(self, c, s):
        self.states[c["containers"][s]] = "exited"

    def new(self, name="a"):
        result = self.call("create", name)
        self.assertEqual(result["verdict"], "PASS", result)
        return registry.read()[name]


class Lifecycle(Cells):
    def test_resume_rechecks_sharing(self):
        self.new()
        self.call("stop")
        with patch.object(runtime, "audit", side_effect=Problem("WC_BUSY")):
            self.assertEqual(self.call("start")["codes"], ["WC_BUSY"])
        self.assertEqual(self.order, list(local.SERVICES))
        self.assertEqual(registry.read()["a"]["state"], "stopped")

    def test_failed_registry_publish_preserves_last_record(self):
        self.new()
        before = registry.read()
        files = set(local.root("state").iterdir())
        with patch("workcell.registry.os.replace", side_effect=OSError("fixture failure")):
            with self.assertRaises(OSError):
                registry.save({})
        self.assertEqual(before, registry.read())
        self.assertEqual(files, set(local.root("state").iterdir()))

    def test_busy_worker_survives_failed_web(self):
        def fail_web(cell, service):
            if service == "web":
                raise Problem("WC_UNHEALTHY", service)
            self.start(cell, service)

        with patch.object(runtime, "start", fail_web), patch.object(
                runtime, "idle", side_effect=Problem("WC_BUSY")):
            self.assertEqual(self.call("create")["codes"], ["WC_UNHEALTHY"])
        cell = registry.read()["a"]
        self.assertEqual(cell["state"], "failed")
        self.assertEqual(self.observe(cell), dict(postgres="running", redis="running",
                                                worker="running", web="exited"))
        self.assertEqual(self.call("stop")["verdict"], "PASS")
        self.assertEqual(self.call("destroy", "a", "--preview")["verdict"], "PASS")

    def test_separate_resume(self):
        Path(".env").write_text("SECRET_MARKER")
        hook = Path(".git/hooks/post-checkout")
        hook.write_text("#!/bin/sh\ntouch MARK\n")
        hook.chmod(0o755)
        a, b = self.new(), self.new("b")
        self.assertEqual(self.order, list(local.SERVICES) * 2)
        self.assertEqual(a["id"], self.new()["id"])
        p, q = resources.paths(a), resources.paths(b)
        self.assertFalse((p["tree"] / ".env").exists())
        self.assertFalse((p["tree"] / "MARK").exists())
        (p["tree"] / "source").write_text("dirty")
        (p["postgres"] / "row").write_text("unique")
        self.assertFalse((q["postgres"] / "row").exists())
        self.assertEqual((q["tree"] / "source").read_text(), "original")
        self.assertEqual(Path("source").read_text(), "original")
        secret = p["secrets"] / "postgres"
        self.assertEqual(secret.stat().st_mode & 0o777, 0o600)
        self.assertNotEqual(secret.read_bytes(), (q["secrets"] / "postgres").read_bytes())
        self.assertNotIn(secret.read_text(), (local.root("state") / "registry.json").read_text())
        for op in ("stop", "start", "status", "doctor"):
            self.assertEqual(self.call(op)["verdict"], "PASS")
        self.assertEqual((p["tree"] / "source").read_text(), "dirty")
        self.assertEqual((p["postgres"] / "row").read_text(), "unique")

    def test_race(self):
        p, recipe = local.profile("backend")
        spec = dict(profile=p, recipe=recipe, repo=str(self.repo), commit=local.resolve("HEAD"))

        def claim(name):
            try:
                return lifecycle.reserve(name, "backend", spec)[0]["id"]
            except Problem as exc:
                return exc.code

        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(len(set(pool.map(claim, ["a"] * 8))), 1)
            results = list(pool.map(claim, "bcdefghi"))
        self.assertEqual(results.count("WC_QUOTA"), 5)
        self.assertEqual(len(registry.read()), 4)
        with self.assertRaises(Problem) as cm:
            lifecycle.reserve("a", "backend", spec | {"commit": "different"})
        self.assertEqual(cm.exception.code, "WC_CONFLICT")

    def test_failure_preserves_state(self):
        cell = self.new()
        self.call("stop")
        with patch.object(runtime, "start", side_effect=Problem("WC_UNHEALTHY", "redis")):
            result = self.call("start")
        self.assertEqual(result["codes"], ["WC_UNHEALTHY"])
        self.assertEqual(result["scope"]["registered"], "failed")
        self.assertTrue(resources.paths(cell)["tree"].exists())
        self.assertEqual(self.call("start")["verdict"], "PASS")

    def test_state_integrity(self):
        self.new()
        path = local.root("state") / "registry.json"
        path.write_text('{"schema":2}')
        self.assertEqual(self.call("create", "b")["codes"], ["WC_CORRUPT"])
        self.assertEqual(path.read_text(), '{"schema":2}')

    def test_interrupted_provision(self):
        real = resources.provision
        def fail(cell, key):
            if key == "tree":
                raise Problem("WC_GIT")
            real(cell, key)
        with patch.object(resources, "provision", fail):
            self.assertEqual(self.call("create")["verdict"], "INCOMPLETE")
        cell = registry.read()["a"]
        self.assertEqual(self.call("doctor")["verdict"], "ERROR")
        tree = resources.paths(cell)["tree"]
        tree.mkdir()
        self.assertIn("WC_OWNER", self.call("stop")["codes"])
        tree.rmdir()
        self.assertEqual(self.call("stop")["verdict"], "PASS")
        self.assertEqual(self.call("destroy", "a", "--preview")["verdict"], "PASS")
