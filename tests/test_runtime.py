import contextlib
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

from tests.test_plan import Fixture
from workcell import cli, local, resources, runtime
from workcell.result import Problem


class Runner(Fixture):
    def test_audit_retries_changed_snapshot_only(self):
        with patch.object(runtime, "all_ids", side_effect=[["old"], ["current"], ["current"]]), \
                patch.object(runtime, "audit_snapshot", side_effect=[Problem("WC_RUNTIME"), {}]) as check:
            self.assertEqual(runtime.audit(self.cell), {})
            self.assertEqual(check.call_args.args[1], {"current"})
        with patch.object(runtime, "all_ids", return_value=["same"]), \
                patch.object(runtime, "audit_snapshot", side_effect=Problem("WC_RUNTIME")) as check:
            with self.assertRaises(Problem):
                runtime.audit(self.cell)
            self.assertEqual(check.call_count, 1)

    def test_audit_never_accepts_unstable_or_shared_snapshot(self):
        with patch.object(runtime, "all_ids", side_effect=[[], ["a"], ["b"], ["c"]]), \
                patch.object(runtime, "audit_snapshot", return_value={}) as check:
            with self.assertRaises(Problem) as cm:
                runtime.audit(self.cell)
            self.assertEqual(cm.exception.code, "WC_RUNTIME")
            self.assertEqual(check.call_count, 3)
        with patch.object(runtime, "all_ids", side_effect=[[], ["a"]]), \
                patch.object(runtime, "audit_snapshot", side_effect=Problem("WC_BUSY")) as check:
            with self.assertRaises(Problem) as cm:
                runtime.audit(self.cell)
            self.assertEqual(cm.exception.code, "WC_BUSY")
            self.assertEqual(check.call_count, 1)

    def setUp(self):
        super().setUp()
        profile, recipe = local.profile("backend")
        self.cell = dict(id="a" * 32, containers={"postgres": "b" * 64, "redis": "c" * 64},
                         spec=dict(profile=profile, recipe=recipe))
        self.pg = self.cell["containers"]["postgres"]

    def test_flags(self):
        self.inspect.return_value = (0, self.pg.encode())
        for s in local.SERVICES:
            runtime.create(self.cell, s)
            args = self.inspect.call_args.args
            self.assertIn("--pull=never", args)
            self.assertNotIn("SECRET_MARKER", str(args))
            self.assertNotIn("docker.sock", str(args))
            self.assertEqual(args[args.index("--network") + 1],
                             "none" if s == "postgres" else "container:" + self.pg)

    def test_refuse_egress(self):
        obj = dict(Config=dict(Labels={"workcell.id": self.cell["id"], "workcell.service": "postgres"}),
                   Id=self.pg, Name="/" + runtime.name(self.cell, "postgres"),
                   Image=self.image, HostConfig=dict(NetworkMode="bridge"),
                   Mounts=[dict(Type="bind", Source=str(p), Destination=d, RW=rw)
                           for d, (p, rw) in runtime.mounts(self.cell, "postgres").items()])
        with patch.object(runtime, "inspect", return_value=[obj]), self.assertRaises(Problem) as exc:
            runtime.start(self.cell, "postgres")
        self.assertEqual(exc.exception.code, "WC_ISOLATION")
        self.assertFalse(self.inspect.called)

    def test_runner_missing(self):
        self.inspect.side_effect = Problem("WC_RUNNER")
        self.assertEqual(self.call("create")["verdict"], "INCOMPLETE")
        self.assertFalse(local.root("state").exists())

    def test_delayed(self):
        self.inspect.side_effect = [(1, b""), (0, b"")]
        runtime.wait(self.cell, "redis")
        self.assertEqual(self.inspect.call_count, 2)
        self.inspect.side_effect = Problem("WC_LIMIT")
        with self.assertRaises(Problem) as exc:
            runtime.wait(self.cell, "redis")
        self.assertEqual((exc.exception.code, exc.exception.service), ("WC_UNHEALTHY", "redis"))

    def test_shared_mount(self):
        ids = [*self.cell["containers"].values(), "d" * 64]
        mounts = [{"Source": str(resources.home(self.cell) / "postgres")}]
        self.inspect.side_effect = [(0, "\n".join(ids).encode()),
                                    (0, b'"" "none" ' + json.dumps(mounts).encode())]
        with self.assertRaises(Problem) as cm:
            runtime.audit(self.cell)
        self.assertEqual(cm.exception.code, "WC_BUSY")

    def test_interrupt(self):
        self.inspect.side_effect = KeyboardInterrupt
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main("plan --name a --profile backend --format json --summary-only".split()), 130)
        self.assertFalse(json.loads(out.getvalue())["coverage_complete"])

    def test_foreign_controller_volume(self):
        base = local.root("state").parent
        self.cell["runtime_root"] = str(base)
        mounts = [{"Source": str(base), "Destination": str(base), "Type": "volume"}]
        row = b'"" "none" ' + json.dumps(mounts).encode()
        ids = [*self.cell["containers"].values(), "d" * 64, "e" * 64]
        self.inspect.side_effect = [(0, "\n".join(ids).encode()), (0, row + b"\n" + row)]
        with patch.object(resources, "trusted_runtime", return_value=True), \
                patch.object(runtime, "launcher_id", return_value="d" * 64), self.assertRaises(Problem) as cm:
            runtime.audit(self.cell)
        self.assertEqual(cm.exception.code, "WC_BUSY")

    def test_missing_output(self):
        with patch.object(sys, "stdout", None):
            self.assertEqual(cli.main(["--version", "--format", "json"]), 4)

    def test_git_missing_blob(self):
        blob = self.git("rev-parse", "HEAD:source").decode().strip()
        (Path(".git/objects") / blob[:2] / blob[2:]).unlink()
        self.assertIn("WC_GIT", self.call()["codes"])

    def test_controller_volume_requires_exact_private_mount(self):
        base = local.root("state").parent
        base.mkdir(mode=0o700)
        mount = {"Source": str(base), "Destination": str(base), "Type": "volume"}
        self.assertFalse(runtime.controller_volume(self.cell, mount, base))
        with patch("os.path.ismount", return_value=True):
            self.assertTrue(runtime.controller_volume(self.cell, mount, base))
            self.assertFalse(runtime.controller_volume(self.cell, mount | {"Type": "bind"}, base))
            self.assertFalse(runtime.controller_volume(self.cell, mount | {"Destination": "/tmp"}, base))
            base.chmod(0o755)
            self.assertFalse(runtime.controller_volume(self.cell, mount, base))

    def test_args(self):
        for name in ("../escape", "x;exit", "x\x1b", "", "x" * 33):
            obj = self.call(name=name, summary=True)
            self.assertEqual(obj["verdict"], "INVALID")
            self.assertNotIn("\x1b", str(obj))
        self.assertFalse(self.inspect.called)
