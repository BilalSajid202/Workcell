"""One atomic snapshot per transition. Read-only clients never create the directory."""
import hashlib
import json
import os
import time
from contextlib import contextmanager

from .local import load, root, valid, keys
from .result import Problem, require


def signature(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read():
    path = root("state") / "registry.json"
    if not os.path.lexists(path):
        return {}
    try:
        data = load(path, 4 * 1024 * 1024)
        require(keys(data, "schema cells checksum") and type(data["schema"]) is int and data["schema"] == 1)
        cells = data["cells"]
        require(isinstance(cells, dict) and data["checksum"] == signature(cells))
        for name, c in cells.items():
            require(valid(name) and valid(c["id"], "[0-9a-f]{32}") and c["owner"] == os.getuid())
            require(c["name"] == name and c["state"] in
                    ("reserving", "provisioning", "starting", "ready", "stopping", "stopped",
                     "failed", "removing", "orphaned"))
        return cells
    except (Problem, TypeError, KeyError, ValueError):
        raise Problem("WC_CORRUPT") from None


def capacity(cells, name, spec):
    if name in cells:
        require(cells[name]["spec"] == spec, "WC_CONFLICT")
        return cells[name]
    require(len(cells) < spec["profile"]["max_cells"], "WC_QUOTA")


@contextmanager
def locked(name=None):
    import fcntl
    state = root("state")
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    if name is not None:
        require(valid(name))
        fd = os.open(root("state") / (name + ".lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    else:
        fd = os.open(root("state"), os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        deadline = time.monotonic() + 5
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                require(time.monotonic() < deadline, "WC_LOCK")
                time.sleep(0.025)
        yield None if name else read()
    finally:
        os.close(fd)


def save(cells):
    import tempfile
    state = root("state")
    record = dict(schema=1, cells=cells, checksum=signature(cells))
    data = json.dumps(record, sort_keys=True).encode("ascii")
    require(len(data) <= 4 * 1024 * 1024, "WC_LIMIT")
    pending = tempfile.NamedTemporaryFile(dir=state, delete=False)
    try:
        with pending:
            pending.write(data)
            pending.flush()
            os.fsync(pending.fileno())
        os.replace(pending.name, state / "registry.json")
    except BaseException:
        try:
            os.unlink(pending.name)
        except FileNotFoundError:
            pass
        raise
    fd = os.open(state, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def record(cell, state, intent=None):
    with locked() as cells:
        require(cells.get(cell["name"], {}).get("id") == cell["id"], "WC_OWNER")
        cell.update(state=state, intent=intent)
        cells[cell["name"]] = cell
        save(cells)


def services(cell):
    return cell["spec"]["profile"]["services"]
