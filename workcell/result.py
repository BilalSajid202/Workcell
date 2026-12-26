"""Public messages are selected by identifier, never by exception text."""
import json
from . import __version__

EXITS = dict(PASS=0, FAIL=1, INVALID=2, INCOMPLETE=3, ERROR=4, REVIEW=5)
ORDER = ("ERROR", "INVALID", "FAIL", "INCOMPLETE", "REVIEW", "PASS")
CATALOG = {
    "WC_ARGUMENT": ("INVALID", "Invalid arguments", "See workcell --help"),
    "WC_INPUT": ("INVALID", "Invalid local input", "Check the profile, recipe and trusted paths"),
    "WC_MISSING": ("INCOMPLETE", "Required input is absent", "Stage the local profile and recipe"),
    "WC_HOST": ("INCOMPLETE", "Unsupported host", "Use Linux x86-64 with Python 3.11 to 3.14"),
    "WC_GIT": ("INCOMPLETE", "Local Git objects unavailable", "Check the repository and stage the revision"),
    "WC_FILTER": ("FAIL", "Unsafe checkout configuration", "Remove external filters or helpers"),
    "WC_RUNNER": ("INCOMPLETE", "Local runner unavailable", "Check Docker and the local Unix socket"),
    "WC_IMAGE_ABSENT": ("INCOMPLETE", "Pinned image unavailable", "Stage the exact local image"),
    "WC_DEPENDENCY": ("FAIL", "Missing dependency", "Include Redis for the worker"),
    "WC_QUOTA": ("FAIL", "Cell capacity exhausted", "Review existing cells"),
    "WC_CONFLICT": ("FAIL", "Name already reserved", "Use the original specification or another name"),
    "WC_UNKNOWN": ("FAIL", "Cell is absent", "Check the name"),
    "WC_STATE": ("FAIL", "Invalid transition", "Inspect status and doctor"),
    "WC_LOCK": ("INCOMPLETE", "Registry busy", "Retry after the current transition"),
    "WC_LIMIT": ("INCOMPLETE", "Child limit reached", "Inspect local resource limits and retry"),
    "WC_CORRUPT": ("ERROR", "State is unreadable or unsupported", "Preserve state and check the backup"),
    "WC_INTERNAL": ("ERROR", "Operation interrupted by an infrastructure error", "Run doctor before retrying"),
    "WC_RUNTIME": ("ERROR", "Runtime operation failed", "Inspect the local runtime and run doctor"),
    "WC_ISOLATION": ("FAIL", "Execution boundary unverified", "Review the trusted runner and mounts"),
    "WC_OWNER": ("FAIL", "Resource ownership changed", "Preserve resources and verify identity"),
    "WC_UNHEALTHY": ("FAIL", "Health check failed", "Review the service locally"),
    "WC_OVERDUE": ("REVIEW", "Lease expired", "Review continued use"),
    "WC_ORPHAN": ("ERROR", "Unresolved resources", "Preserve resources and reconcile manually"),
    "WC_DIRTY": ("FAIL", "Source tree or history needs preservation", "Save changes and reference commits"),
    "WC_BUSY": ("FAIL", "Active jobs or shared resources", "Drain jobs and release shared resources"),
    "WC_PREVIEW": ("FAIL", "Confirmation absent, stale or changed", "Review a fresh destroy preview"),
    "WC_INTERRUPTED": ("ERROR", "Operator interruption", "Run doctor"),
    "SUMMARY_LIMIT": ("INCOMPLETE", "Summary exceeds the limit", "Review full output locally"),
}


class Problem(Exception):
    def __init__(self, code, service=None):
        self.code, self.service = code, service
        super().__init__(code)


def require(condition, code="WC_INPUT"):
    if not condition:
        raise Problem(code)


class Result:
    def __init__(self, operation="cli"):
        self.operation = operation
        self.findings = []
        self.scope = dict(version=__version__, profile=None, requested=[], completed=[],
                          skipped=[], unavailable=[])

    def add(self, code, service=None):
        disposition, explanation, check = CATALOG[code]
        item = dict(code=code, disposition=disposition, explanation=explanation, check=check)
        if service:
            item["service"] = service
        self.findings.append(item)
        if disposition in ("INCOMPLETE", "ERROR", "INVALID"):
            self.scope["unavailable"].append(service or code)

    def output(self, as_json, summary):
        items = sorted(self.findings, key=lambda f: (f["code"], f.get("service", "")))
        verdict = min(["PASS"] + [f["disposition"] for f in items], key=ORDER.index)
        s = self.scope
        s["skipped"] = sorted(set(s["requested"]) - set(s["completed"]))
        complete = not (s["skipped"] or s["unavailable"])
        if not complete and verdict in ("PASS", "REVIEW"):
            self.add("WC_LIMIT")
            return self.output(as_json, summary)
        obj = dict(schema_version=1, product="workcell", operation=self.operation,
                   verdict=verdict, coverage_complete=complete,
                   codes=sorted({f["code"] for f in items}), finding_count=len(items))
        if summary and len(json.dumps(obj)) >= 4096:
            obj.update(verdict="INCOMPLETE", coverage_complete=False, codes=["SUMMARY_LIMIT"])
        if not summary:
            obj.update(findings=items, scope=s)
        if as_json:
            body = json.dumps(obj, separators=(",", ":"), allow_nan=False)
        else:
            lines = [f"workcell {self.operation} {verdict}"]
            for f in items:
                label = f.get("service", "")
                lines.append(f"{f['code']} {label} {f['explanation']}. {f['check']}.")
            lines.extend(f"{k} = {json.dumps(v)}" for k, v in s.items())
            body = "\n".join(lines)
        return EXITS[obj["verdict"]], body + "\n"
