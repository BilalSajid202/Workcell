from pathlib import Path
from unittest.mock import patch

from tests.test_lifecycle import Cells
from workcell import local, registry, resources, runtime


class Cleanup(Cells):
    def setUp(self):
        super().setUp()
        self.cell = self.new()
        self.dirs = resources.paths(self.cell)
        self.assertEqual(self.call("stop")["verdict"], "PASS")
        self.enterContext(patch.object(runtime, "inspect", lambda ids: ids))
        self.enterContext(patch.object(runtime, "validate", lambda c, s, cid: self.states[cid]))
        self.enterContext(patch.object(runtime, "all_ids", lambda: list(self.states)))
        self.inspect.side_effect = self.rm

    def rm(self, op, cid):
        self.assertEqual(op, "rm")
        del self.states[cid]

    def preview(self):
        res = self.call("destroy", "a", "--preview")
        self.assertEqual(res["verdict"], "PASS", res)
        return res["scope"]["confirmation"]

    def confirm(self, token):
        return self.call("destroy", "a", "--confirm", token)

    def test_preview_and_destroy(self):
        token = self.preview()
        self.assertIn("WC_PREVIEW", self.confirm("0" * 32)["codes"])
        with patch("workcell.cleanup.time.time", return_value=self.cell["created"] + 1000):
            self.assertIn("WC_PREVIEW", self.confirm(token)["codes"])
        (self.dirs["postgres"] / "record").write_text("change")
        self.assertIn("WC_PREVIEW", self.confirm(token)["codes"])
        self.assertEqual(self.confirm(self.preview())["verdict"], "PASS")
        self.assertFalse(self.states)
        self.assertFalse(registry.read())
        self.assertFalse(self.dirs["root"].exists())
        self.assertTrue(Path("source").exists())
        self.assertIn("WC_UNKNOWN", self.confirm(token)["codes"])

    def test_dirty(self):
        token = self.preview()
        (self.dirs["tree"] / "source").write_text("changed")
        self.assertIn("WC_DIRTY", self.confirm(token)["codes"])
        self.assertEqual(len(self.states), 4)

    def test_history(self):
        tree = self.dirs["tree"]
        local.git(tree, "commit", "--allow-empty", "-qm", "only here")
        self.assertIn("WC_DIRTY", self.call("destroy", "a", "--preview")["codes"])
        local.git(tree, "branch", "saved")
        self.preview()

    def test_replaced(self):
        token = self.preview()
        original = self.dirs["redis"]
        original.rename(self.base / "retained")
        original.symlink_to(self.repo)
        self.assertIn("WC_OWNER", self.confirm(token)["codes"])
        self.assertTrue(Path("source").exists())

    def test_busy(self):
        (self.dirs["worker"] / ".workcell-active").touch()
        self.assertIn("WC_BUSY", self.call("destroy", "a", "--preview")["codes"])

    def test_interrupted(self):
        def crash(op, cid):
            self.rm(op, cid)
            raise OSError()
        token = self.preview()
        self.inspect.side_effect = crash
        self.assertIn("WC_ORPHAN", self.confirm(token)["codes"])
        self.assertEqual(len(self.states), 3)
        self.assertEqual(self.call("doctor")["verdict"], "ERROR")
        self.inspect.side_effect = self.rm
        self.assertEqual(self.confirm(self.preview())["verdict"], "PASS")

    def test_doctor_excludes_removed_worktree(self):
        from workcell import cleanup
        original = cleanup.record

        def crash(cell, state, intent=None):
            if intent == "remove/path/secrets":
                raise OSError()
            original(cell, state, intent)

        token = self.preview()
        with patch.object(cleanup, "record", crash):
            self.assertIn("WC_ORPHAN", self.confirm(token)["codes"])
        report = self.call("doctor")
        self.assertEqual(report["codes"], ["WC_ORPHAN"])
        self.assertNotIn("tree", report["scope"]["paths"])
        self.assertEqual(report["scope"]["unresolved_count"], 7)

    def test_expired(self):
        with patch("workcell.lifecycle.time.time", return_value=self.cell["expires"] + 1):
            self.assertEqual(self.call("status")["verdict"], "REVIEW")
        self.assertEqual(len(self.states), 4)
