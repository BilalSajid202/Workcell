"""Trusted local Docker CLI adapter. No image tags, published ports or host environment."""
import json
import os
from pathlib import Path
import time

from . import local
from .registry import services
from .resources import paths
from .result import Problem, require


def label(cell):
    return "workcell.id=" + cell["id"]


def name(cell, service):
    return "wc-" + cell["id"] + "-" + service


def network(cell, service):
    anchor = services(cell)[0]
    return "none" if anchor == service else "container:" + cell["containers"][anchor]


def mounts(cell, service):
    dirs = paths(cell)
    data = "/var/lib/postgresql/data" if service == "postgres" else "/data"
    items = {data: (dirs[service], True), "/run/workcell": (dirs["secrets"], False)}
    if service in ("worker", "web"):
        items.update({"/workspace": (dirs["tree"], True), "/build": (dirs["build"], True)})
    return items


def create(cell, service):
    spec = cell["spec"]["recipe"][service]
    cmd, ident = spec["command"], cell["id"]
    args = ["create", "--pull=never", "--name", name(cell, service),
            "--label", label(cell), "--label", "workcell.service=" + service,
            "--network", network(cell, service), "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--init", "--read-only", "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m", "--no-healthcheck",
            "--log-driver=none", "--memory", str(spec["memory_mb"]) + "m",
            "--pids-limit", "256", "--user", f"{os.getuid()}:{os.getgid()}",
            "--env", "WORKCELL_DATABASE=wc_" + ident, "--env", "WORKCELL_QUEUE=wc_" + ident]
    for key in ("postgres", "redis"):
        if key in services(cell):
            args.extend(["--env", f"WORKCELL_{key.upper()}_FILE=/run/workcell/{key}"])
    for dst, (src, writable) in mounts(cell, service).items():
        require("," not in str(src) and '"' not in str(src), "WC_INPUT")
        args.extend(["--mount", f"type=bind,src={src},dst={dst}" + ("" if writable else ",readonly")])
    _, out = local.docker(*args, "--entrypoint", cmd[0], spec["image"], *cmd[1:], timeout=20)
    cid = out.decode("ascii").strip()
    require(local.valid(cid, "[a-f0-9]{64}"), "WC_RUNTIME")
    return cid


def inspect(ids):
    if not ids:
        return []
    _, raw = local.docker("container", "inspect", *ids)
    records = json.loads(raw)
    require([r["Id"] for r in records] == list(ids), "WC_OWNER")
    return records


def validate(cell, service, obj):
    cfg, host = obj["Config"], obj["HostConfig"]
    labels = cfg["Labels"]
    spec = cell["spec"]["recipe"][service]
    require(obj["Id"] == cell["containers"][service] and obj["Name"] == "/" + name(cell, service)
            and labels.get("workcell.id") == cell["id"] and labels.get("workcell.service") == service
            and obj["Image"] == spec["image"], "WC_OWNER")
    actual = {m["Destination"]: (m["Source"], m["RW"]) for m in obj["Mounts"] if m["Type"] != "tmpfs"}
    expected = {d: (str(p), rw) for d, (p, rw) in mounts(cell, service).items()}
    require(actual == expected and all(m["Type"] in ("bind", "tmpfs") for m in obj["Mounts"]), "WC_OWNER")
    require(host["NetworkMode"] == network(cell, service) and not host["PortBindings"]
            and not host["PublishAllPorts"] and not host["Privileged"] and host["ReadonlyRootfs"]
            and not host["CapAdd"] and "ALL" in host["CapDrop"]
            and host["Memory"] == spec["memory_mb"] * 1048576
            and not (set(obj["NetworkSettings"]["Networks"] or {}) - {"none"}), "WC_ISOLATION")
    status = obj["State"]["Status"]
    require(status in ("running", "created", "exited"), "WC_RUNTIME")
    return status


def observe(cell):
    handles = cell["containers"]
    return {s: validate(cell, s, obj) for s, obj in zip(handles, inspect(list(handles.values())))}


def all_ids():
    raw = local.docker("ps", "-aq", "--no-trunc")[1]
    ids = raw.decode("ascii").splitlines()
    require(all(local.valid(i, "[a-f0-9]{64}") for i in ids), "WC_RUNTIME")
    return ids


def launcher_id():
    """Identify only our own Docker mount namespace, never a user-supplied ID."""
    for line in Path("/proc/self/mountinfo").read_text(errors="replace").splitlines():
        fields = line.split()
        if fields[4] != "/etc/hostname":
            continue
        source = Path(fields[3])
        candidate = source.parent.name
        if (source.name == "hostname" and source.parent.parent.name == "containers"
                and local.valid(candidate, "[0-9a-f]{64}") and os.uname().nodename == candidate[:12]):
            return candidate
    return None


def controller_volume(cell, mount, source):
    """Recognize only the controller's private, same-path volume roots."""
    if mount.get("Type") != "volume" or mount.get("Destination") != str(source):
        return False
    if str(source) == cell.get("runtime_root"):
        return True  # paths() already verified the tmpfs and its owner
    if source != local.root("state").parent or not os.path.ismount(source):
        return False
    info = source.stat()
    return info.st_uid == os.getuid() and not info.st_mode & 0o077


def audit(cell):
    # A short-lived container may exit between ps and inspect. Retry the whole
    # snapshot only on proven inventory churn, never on an ownership violation.
    ids = set(all_ids())
    for _ in range(3):
        try:
            observed = audit_snapshot(cell, ids)
        except Problem as exc:
            if exc.code != "WC_RUNTIME":
                raise
            current = set(all_ids())
            if current == ids:
                raise
        else:
            current = set(all_ids())
            if current == ids:
                return observed
        ids = current
    raise Problem("WC_RUNTIME")


def audit_snapshot(cell, ids):
    ours = set(cell["containers"].values())
    require(ours.issubset(ids), "WC_ORPHAN")
    other = sorted(ids - ours)
    roots = (paths(cell)["root"], paths(cell)["secrets"])
    launcher = launcher_id()
    for offset in range(0, len(other), 50):
        batch = other[offset:offset + 50]
        fmt = ('{{json (index .Config.Labels "workcell.id")}} '
               '{{json .HostConfig.NetworkMode}} {{json .Mounts}}')
        raw = local.docker("container", "inspect", "--format", fmt, *batch)[1]
        rows = raw.splitlines()
        require(len(rows) == len(batch), "WC_RUNTIME")
        for cid, row in zip(batch, rows):
            tag, mode, mounts = row.split(b" ", 2)
            require(json.loads(tag) != cell["id"], "WC_ORPHAN")
            shared = json.loads(mode).removeprefix("container:")
            require(shared not in ours and shared not in {name(cell, s) for s in cell["containers"]},
                    "WC_BUSY")
            for mount in json.loads(mounts) or []:
                if not mount.get("Source"):
                    continue
                src = Path(mount["Source"]).resolve()
                if cid == launcher and controller_volume(cell, mount, src):
                    continue
                require(all(not src.is_relative_to(p) and not p.is_relative_to(src) for p in roots),
                        "WC_BUSY")
    return observe(cell)


def wait(cell, service):
    deadline = time.monotonic() + 30
    cmd = cell["spec"]["recipe"][service]["health"]
    while time.monotonic() < deadline:
        try:
            status, _ = local.docker("exec", cell["containers"][service], *cmd,
                                     timeout=max(.001, deadline - time.monotonic()), check=False)
        except Problem as exc:
            if exc.code != "WC_LIMIT":
                raise
            break
        if status == 0:
            return
        time.sleep(max(0, min(.25, deadline - time.monotonic())))
    raise Problem("WC_UNHEALTHY", service)


def idle(cell):
    if "worker" in cell["containers"]:
        probe = cell["spec"]["recipe"]["worker"]["idle"]
        rc, _ = local.docker("exec", cell["containers"]["worker"], *probe, check=False)
        require(rc == 0, "WC_BUSY")


def start(cell, service):
    cid = cell["containers"][service]
    require(validate(cell, service, inspect([cid])[0]) != "running", "WC_STATE")
    local.docker("start", cid, timeout=20)
    wait(cell, service)


def stop(cell, service):
    cid = cell["containers"][service]
    if validate(cell, service, inspect([cid])[0]) == "running":
        local.docker("stop", "--time", "10", cid, timeout=20)
