import argparse
import os
import platform
import sys
from pathlib import Path

from . import __version__, local, registry
from .result import Problem, Result, require

HELP = """workcell --version | --help
workcell plan|create --profile PROFILE --name NAME
workcell status|doctor|start|stop --name NAME
workcell destroy --name NAME (--preview | --confirm ID)
Options: --format text|json [--summary-only (JSON only)]
Run at the repository root. For SUMMARY_LIMIT review the full result locally.
"""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Problem("WC_ARGUMENT")


def parse(argv):
    parser = Parser(add_help=False, allow_abbrev=False)
    parser.add_argument("operation", nargs="?", choices=("plan", "create", "status", "doctor",
                                                         "start", "stop", "destroy"))
    for option in ("profile", "name", "confirm"):
        parser.add_argument("--" + option)
    for option in ("preview", "summary-only", "version", "help"):
        parser.add_argument("--" + option, action="store_true")
    parser.add_argument("--format", choices=("json", "text"), default="text")
    a = parser.parse_args(argv)
    flags = [token.split("=")[0] for token in argv if token.startswith("--")]
    require(len(set(flags)) == len(flags) and (not a.summary_only or a.format == "json"), "WC_ARGUMENT")
    require(sum(map(bool, [a.operation, a.version, a.help])) == 1, "WC_ARGUMENT")
    require((local.valid(a.name) if a.operation else a.name is None), "WC_ARGUMENT")
    require((local.valid(a.profile) if a.operation in ("plan", "create") else a.profile is None), "WC_ARGUMENT")
    require(int(a.preview) + int(a.confirm is not None) == int(a.operation == "destroy"), "WC_ARGUMENT")
    require(a.confirm is None or local.valid(a.confirm, "[0-9a-f]{32}"), "WC_ARGUMENT")
    return a


def plan(a, result):
    p, recipe = local.profile(a.profile)
    scope = result.scope
    scope.update(profile=a.profile, requested=["revision", "capacity", *recipe],
                 proposed=["worktree", "private network", *["volume/" + s for s in recipe]])
    if "worker" in recipe and "redis" not in recipe:
        result.add("WC_DEPENDENCY")
    spec = None
    try:
        commit = local.resolve(p["ref"])
        state = local.root("state")
        require(not state.is_relative_to(Path.cwd()) and not Path.cwd().is_relative_to(state))
        scope["commit"] = commit
        scope["completed"].append("revision")
        spec = dict(repo=str(Path.cwd()), profile=p, recipe=recipe, commit=commit)
    except Problem as exc:
        result.add(exc.code)
    try:
        cells = registry.read()
        if spec:
            registry.capacity(cells, a.name, spec)
            scope["completed"].append("capacity")
        elif a.name not in cells and len(cells) >= p["max_cells"]:
            result.add("WC_QUOTA")
    except Problem as exc:
        result.add(exc.code)
    local.images(recipe, result)
    return spec


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    result = Result()
    as_json = "--format=json" in argv or any(t == "--format" and u == "json" for t, u in zip(argv, argv[1:]))
    summary = as_json and "--summary-only" in argv
    interrupted = False
    if sys.stdout is None:
        return 4
    try:
        a = parse(argv)
        result.operation = a.operation or ("help" if a.help else "version")
        if a.help or a.version:
            message = HELP if a.help else "workcell " + __version__ + "\n"
            if not as_json:
                sys.stdout.write(message)
                return 0
            result.scope["message"] = message.strip()
        else:
            require(sys.platform == "linux" and platform.machine() == "x86_64" and
                    (3, 11) <= sys.version_info[:2] <= (3, 14), "WC_HOST")
            spec = plan(a, result) if a.profile else None
            if a.operation != "plan" and not result.findings:
                from .lifecycle import execute
                execute(a, spec, result)
    except Problem as exc:
        result.add(exc.code, exc.service)
    except KeyboardInterrupt:
        interrupted = True
        result.add("WC_INTERRUPTED")
    except Exception:
        result.add("WC_INTERNAL")
    code, output = result.output(as_json, summary)
    try:
        sys.stdout.write(output)
        sys.stdout.flush()
    except (OSError, AttributeError, ValueError):
        if sys.stdout is not None:
            try:
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            except (OSError, ValueError, AttributeError):
                pass
        return 4
    return 130 if interrupted else code
