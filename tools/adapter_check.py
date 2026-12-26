"""Reference acceptance harness only. Neither skill invokes this module."""
import json
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workcell.local import unique
from workcell.result import CATALOG, EXITS, Problem

ARGV = "workcell plan --profile backend --name feature-a --format json --summary-only".split()


def command(skill):
    text = skill.read_text(encoding="utf8")
    commands = [shlex.split(line) for line in text.splitlines() if line.startswith("    ")]
    if commands != [ARGV]:
        raise ValueError("Unapproved adapter")
    return commands[0]


def verify(skill, runner):
    try:
        code, raw = runner(command(skill))
        if (type(code) is not int or not isinstance(raw, bytes) or len(raw) > 4096 or
                raw.count(b"\n") != 1 or not raw.endswith(b"\n")):
            return "unverified"
        obj = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
        if type(obj) is not dict or set(obj) != set(
                "schema_version product operation verdict codes coverage_complete finding_count".split()):
            return "unverified"
        codes = obj["codes"]
        count = obj["finding_count"]
        coverage = obj["coverage_complete"]
        if (type(obj["schema_version"]) is not int or obj["schema_version"] != 1 or
                obj["product"] != "workcell" or obj["operation"] != "plan" or
                type(coverage) is not bool or type(count) is not int or
                type(codes) is not list or codes != sorted(set(codes)) or
                count < len(codes) or bool(count) != bool(codes)):
            return "unverified"
        from workcell.result import ORDER
        dispositions = {CATALOG[c][0] for c in codes}
        verdict = min(dispositions | {"PASS"}, key=ORDER.index)
        if (EXITS[verdict] != code or verdict != obj["verdict"] or
                (coverage and dispositions & {"INVALID", "INCOMPLETE", "ERROR"}) or
                (not coverage and verdict in ("PASS", "REVIEW"))):
            return "unverified"
        return verdict
    except (Problem, OSError, KeyError, ValueError, TypeError, RecursionError):
        return "unverified"
