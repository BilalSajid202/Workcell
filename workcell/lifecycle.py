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
                runtime.stop(cell, service)
            except Exception:
                pass  # doctor compares the retained handles against the runtime
        record(cell, "failed", cell["intent"])
        raise


def halt(cell):
    require(cell["state"] in ("ready", "failed"), "WC_STATE")
    resources.verify(cell)
    observed = runtime.observe(cell)
    if observed.get("worker") == "running":
        runtime.idle(cell)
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
    observed = runtime.observe(cell)
    result.scope["observed"] = observed
    resources.verify(cell)
    if cell["state"] == "ready":
        if set(observed) != set(services(cell)) or set(observed.values()) != {"running"}:
            result.add("WC_UNHEALTHY")
    elif cell["state"] != "stopped" or "running" in observed.values():
        result.add("WC_ORPHAN")
        result.scope.update(unresolved_count=max(1, len(observed)), recovery="Inspect the retained journal")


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
                require("running" not in runtime.observe(cell).values(), "WC_BUSY")
                cell["health"] = {}
                launch(cell, False)
            else:
                halt(cell)
        finally:
            describe(cell, result)
