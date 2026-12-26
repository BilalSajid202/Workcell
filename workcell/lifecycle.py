"""Serialize one cell at a time. Never hold the user registry across a process call."""
import os
import secrets
import time
from pathlib import Path

from . import registry, resources, runtime
from .registry import record, services
from .result import Problem, require


def reserve(name, profile, spec):
    with registry.locked() as cells:
        existing = registry.capacity(cells, name, spec)
        if existing:
            return existing, False
        now = int(time.time())
        cell = dict(id=secrets.token_hex(16), name=name, owner=os.getuid(), spec=spec,
                    profile=profile, created=now, expires=now + spec["profile"]["lease_hours"] * 3600,
                    state="reserving", intent="allocate", paths={}, containers={}, health={})
        runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
        if runtime_dir and resources.trusted_runtime(Path(runtime_dir)):
            cell["runtime_root"] = runtime_dir
        cells[name] = cell
        registry.save(cells)
        return cell, True


def launch(cell, fresh):
    started = []
    stage = "provisioning" if fresh else "starting"
    try:
        if fresh:
            for key in resources.paths(cell):
                record(cell, stage, "allocate/" + key)
                resources.provision(cell, key)
        resources.verify(cell)
        for service in services(cell):
            if fresh:
                record(cell, stage, "create/" + service)
                cell["containers"][service] = runtime.create(cell, service)
            if service == "worker":
                cell["worker_pending"] = True
            record(cell, stage, "start/" + service)
            started.append(service)
            runtime.start(cell, service)
            cell["health"][service] = "passed"
        require(all(state == "running" for state in runtime.observe(cell).values()), "WC_UNHEALTHY")
        record(cell, "ready")
    except BaseException as exc:
        if isinstance(exc, Problem) and exc.service:
            cell["health"][exc.service] = "failed"
        for service in reversed(started):
            try:
                if service == "worker" and runtime.observe(cell).get("worker") == "running":
                    runtime.idle(cell)
                    cell["worker_pending"] = False
                runtime.stop(cell, service)
            except Exception:
                # Preserve broker and storage if the worker could not be drained.
                if service == "worker":
                    break
        record(cell, "failed", cell["intent"])
        raise


def halt(cell):
    require(cell["state"] in ("ready", "failed", "reserving", "provisioning", "starting", "stopping"),
            "WC_STATE")
    observed = runtime.audit(cell)
    if set(cell["paths"]) == set(resources.paths(cell)):
        resources.verify(cell)
    else:
        # A killed create may have recorded only a prefix. Never adopt a path
        # found between the allocation intent and its durable acknowledgement.
        from .cleanup import inventory
        inventory(cell)
    if observed.get("worker") == "running":
        runtime.idle(cell)
        cell["worker_pending"] = False
    try:
        for service in reversed(services(cell)):
            if service in observed:
                record(cell, "stopping", "stop/" + service)
                runtime.stop(cell, service)
        require("running" not in runtime.observe(cell).values(), "WC_BUSY")
        record(cell, "stopped")
    except BaseException:
        record(cell, "failed", cell["intent"])
        raise


def describe(cell, result):
    result.scope.update(profile=cell["profile"], cell_id=cell["id"], registered=cell["state"],
                        age_seconds=max(0, int(time.time()) - cell["created"]),
                        lease_expiry=cell["expires"], paths=sorted(cell["paths"]),
                        containers=cell["containers"], last_health=cell["health"],
                        intent=cell["intent"])
    if time.time() >= cell["expires"]:
        result.add("WC_OVERDUE")


def review(cell, result):
    describe(cell, result)
    try:
        if cell["state"] in ("removing", "orphaned"):
            from .cleanup import inventory, reconcile
            reconcile(cell)
            retained = inventory(cell)
            result.scope.update(paths=sorted(cell["paths"]), observed=retained["states"],
                                unresolved_count=max(1, len(cell["paths"]) + len(cell["containers"])),
                                recovery="Verify the remaining inventory and request a fresh destroy preview")
            result.add("WC_ORPHAN")
            return
        observed = runtime.audit(cell)
        result.scope["observed"] = observed
        resources.verify(cell)
    except Problem as exc:
        result.scope.update(unresolved_count=max(1, len(cell["paths"]) + len(cell["containers"])),
                            recovery="Preserve resources and compare Git metadata, mounts and labels")
        if exc.code not in ("WC_ORPHAN", "WC_RUNNER") and cell["state"] not in ("ready", "stopped"):
            result.add("WC_ORPHAN")
        raise
    if cell["state"] == "ready":
        if set(observed) != set(services(cell)) or set(observed.values()) != {"running"}:
            result.add("WC_UNHEALTHY")
    elif cell["state"] != "stopped" or "running" in observed.values():
        result.add("WC_ORPHAN")
        result.scope.update(unresolved_count=max(1, len(observed)),
                            recovery="Verify ownership, then stop or retry start. Preserve ambiguous resources")


def execute(a, spec, result):
    if a.operation in ("status", "doctor"):
        cell = registry.read().get(a.name)
        require(cell, "WC_UNKNOWN")
        review(cell, result)
        return
    with registry.locked(a.name):
        if a.operation == "create":
            cell, fresh = reserve(a.name, a.profile, spec)
            if not fresh:
                review(cell, result)
                return
            try:
                launch(cell, True)
            finally:
                describe(cell, result)
            return
        cell = registry.read().get(a.name)
        require(cell, "WC_UNKNOWN")
        require(cell["spec"]["repo"] == str(Path.cwd()), "WC_OWNER")
        if a.operation == "destroy":
            from .cleanup import destroy
            destroy(cell, a, result)
            return
        try:
            if a.operation == "start":
                require(cell["state"] in ("stopped", "failed"), "WC_STATE")
                require(set(cell["containers"]) == set(services(cell)), "WC_STATE")
                require("running" not in runtime.audit(cell).values(), "WC_BUSY")
                cell.pop("preview", None)
                cell["health"] = {}
                launch(cell, False)
            else:
                halt(cell)
        finally:
            describe(cell, result)
