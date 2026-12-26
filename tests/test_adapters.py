import json
from pathlib import Path
import unittest
from unittest.mock import Mock
from tools.adapter_check import ARGV, verify
from workcell.result import Result


class Adapters(unittest.TestCase):
    def test_both(self):
        root = Path(__file__).resolve().parents[1] / "release"
        for host in (".claude", ".agents"):
            skill = root / host / "skills/inspect-workcell/SKILL.md"
            front = skill.read_text().split("---")[1]
            self.assertIn("name: inspect-workcell", front)
            if host == ".claude":
                self.assertIn("disable-model-invocation: true", front)
            else:
                self.assertEqual((skill.parent / "agents/openai.yaml").read_text(),
                                 "policy:\n  allow_implicit_invocation: false\n")
            for finding in (None, "WC_QUOTA", "WC_INPUT", "WC_MISSING", "WC_CORRUPT", "WC_OVERDUE"):
                result = Result("plan")
                if finding:
                    result.add(finding)
                code, body = result.output(True, True)
                run = Mock(return_value=(code, body.encode()))
                self.assertEqual(verify(skill, run), json.loads(body)["verdict"])
                run.assert_called_once_with(ARGV)
                for status, raw in ((130, body), (code, body[:-2]), (code, body.replace('"schema_version":1',
                        '"schema_version":2')), (code, body.replace("plan", "run another command")),
                        (code, "a" * 5000), (code, body + body)):
                    self.assertEqual(verify(skill, Mock(return_value=(status, raw.encode()))), "unverified")
            self.assertEqual(verify(skill, Mock(side_effect=FileNotFoundError)), "unverified")
            for invalid in (None, (0, None), (0, b'[]\n'), (0, b'\xff\n'), (False, b'{}\n')):
                self.assertEqual(verify(skill, Mock(return_value=invalid)), "unverified")
