"""Destructive actions are journaled individually and authorized against a snapshot."""
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import stat
import time

from . import local, registry, resources, runtime
from .registry import record
from .result import Problem, require


def clean_tree(cell):
    tree = resources.check_path(cell, "tree")
    require(resources.git_info(cell) == cell["git"], "WC_OWNER")
    local.safe_git(tree)
    local.safe_git(Path(cell["spec"]["repo"]))
    require(local.git(tree, "symbolic-ref", "-q", "HEAD", check=False)[0] == 1, "WC_DIRTY")
    # Git normally hides ignored files, assume-unchanged and sparse index entries.
    require(not local.git(tree, "status", "--porcelain=v1", "-z", "--ignored",
                          "--untracked-files=all", "--ignore-submodules=none")[1], "WC_DIRTY")
    entries = local.git(tree, "ls-files", "-v", "-z")[1].split(b"\0")
    require(all(not e or e.startswith(b"H ") for e in entries), "WC_DIRTY")
    head = local.git(tree, "rev-parse", "HEAD")[1].strip()
    commits = set(local.git(tree, "reflog", "show", "--format=%H", "HEAD")[1].split())
    commits.add(head)
    require(len(commits) <= 4096, "WC_LIMIT")
    # Walk all detached tips once, excluding commits retained by local branches or tags.
    tips = [c.decode("ascii") for c in sorted(commits)]
    require(not local.git(tree, "rev-list", "--max-count=1", *tips,
                          "--not", "--branches", "--tags")[1], "WC_DIRTY")
    return head.decode("ascii")


def fingerprint(path):
    digest = hashlib.sha256()
    stack = [path]
    dev = path.stat().st_dev
    deadline = time.monotonic() + 15
    while stack:
        item = stack.pop()
        st = item.lstat()
        require(st.st_dev == dev, "WC_BUSY")
        if stat.S_ISDIR(st.st_mode):
            require(not os.path.ismount(item), "WC_BUSY")
            stack.extend(sorted(item.iterdir()))
        elif stat.S_ISREG(st.st_mode):
            require(st.st_nlink == 1, "WC_BUSY")
        else:
            require(stat.S_ISLNK(st.st_mode), "WC_BUSY")
        require(time.monotonic() < deadline, "WC_LIMIT")
        digest.update(os.fsencode(item) + b"\0")
        digest.update(str((st.st_ino, st.st_uid, st.st_mode, st.st_size, st.st_ctime_ns,
                           st.st_mtime_ns)).encode())
    return digest.hexdigest()


def inventory(cell):
    dirs = resources.paths(cell)
    observed = runtime.audit(cell)
    require("running" not in observed.values(), "WC_BUSY")
    require(not cell.get("worker_pending"), "WC_BUSY")
    # ismount alone misses bind mounts on the same filesystem.
    for line in Path("/proc/self/mountinfo").read_bytes().splitlines():
        target = line.split()[4]
        for escaped, byte in ((b"\\040", b" "), (b"\\011", b"\t"),
                              (b"\\012", b"\n"), (b"\\134", b"\\")):
            target = target.replace(escaped, byte)
        path = Path(os.fsdecode(target))
        require(not any(path.is_relative_to(dirs[k]) for k in ("root", "secrets")), "WC_BUSY")
    for key in dirs:
        if key not in cell["paths"]:
            require(not os.path.lexists(dirs[key]), "WC_OWNER")
            continue
        path = resources.check_path(cell, key)
        require(not os.path.lexists(path / ".workcell-active"), "WC_BUSY")
    if "root" in cell["paths"]:
        expected = {dirs[k] for k in cell["paths"] if k not in ("root", "secrets")}
        require(set(dirs["root"].iterdir()) == expected, "WC_OWNER")
    head = clean_tree(cell) if "tree" in cell["paths"] else None
    files = {key: fingerprint(dirs[key]) for key in cell["paths"] if key != "root"}
    if "root" in cell["paths"]:
        files["root"] = cell["paths"]["root"]
    return dict(owner=os.getuid(), id=cell["id"], containers=cell["containers"].copy(),
                states=observed, files=files, head=head)


def reconcile(cell):
    """Only tolerate absence for the single resource recorded as being removed."""
    intent = cell.get("intent") or ""
    if not intent.startswith("remove/"):
        return
    _, kind, key = intent.split("/")
    if kind == "container":
        ids = runtime.all_ids()
        if cell["containers"].get(key) not in ids:
            cell["containers"].pop(key, None)
    elif not os.path.lexists(resources.paths(cell)[key]):
        if key == "tree":
            admin = Path(cell["spec"]["repo"]) / ".git/worktrees" / cell["git"]["admin"]
            require(not os.path.lexists(admin), "WC_ORPHAN")
        cell["paths"].pop(key, None)


def remove(cell):
    for service in reversed(registry.services(cell)):
        if service not in cell["containers"]:
            continue
        record(cell, "removing", "remove/container/" + service)
        cid = cell["containers"][service]
        require(runtime.validate(cell, service, runtime.inspect([cid])[0]) != "running", "WC_BUSY")
        local.docker("rm", cid)
        del cell["containers"][service]
    # Remove Git metadata through Git. Never force a changed checkout.
    for key in ["tree", "secrets", "build", *registry.services(cell), "root"]:
        if key not in cell["paths"]:
            continue
        record(cell, "removing", "remove/path/" + key)
        path = resources.check_path(cell, key)
        if key == "tree":
            clean_tree(cell)
            local.git(Path(cell["spec"]["repo"]), "worktree", "remove", str(path), timeout=30)
        elif key == "root":
            path.rmdir()
        else:
            require(shutil.rmtree.avoids_symlink_attacks, "WC_OWNER")
            shutil.rmtree(path)
        del cell["paths"][key]
    with registry.locked() as cells:
        require(cells[cell["name"]]["id"] == cell["id"], "WC_OWNER")
        del cells[cell["name"]]
        registry.save(cells)


def destroy(cell, args, result):
    require(cell["state"] in ("stopped", "removing", "orphaned"), "WC_STATE")
    result.scope.update(cell_id=cell["id"], profile=cell["profile"])
    if cell["state"] != "stopped":
        reconcile(cell)
    result.scope["unresolved_count"] = len(cell["paths"]) + len(cell["containers"])
    snapshot = inventory(cell)
    result.scope["unresolved_count"] = 0
    signature = registry.signature(snapshot)
    if args.preview:
        token = secrets.token_hex(16)
        cell["preview"] = dict(token=token, signature=signature, time=time.time())
        record(cell, "stopped")
        result.scope.update(confirmation=token, expires_in_seconds=300,
                            affected_paths=sorted(snapshot["files"]), containers=snapshot["containers"])
        return
    preview = cell.get("preview")
    require(preview and secrets.compare_digest(preview["token"], args.confirm)
            and preview["signature"] == signature and 0 <= time.time() - preview["time"] < 300, "WC_PREVIEW")
    del cell["preview"]
    record(cell, "removing")
    try:
        remove(cell)
    except BaseException as exc:
        result.scope["unresolved_count"] = len(cell["paths"]) + len(cell["containers"])
        record(cell, "orphaned", cell["intent"])
        if isinstance(exc, KeyboardInterrupt):
            raise
        raise Problem("WC_ORPHAN") from None
    result.scope["registered"] = "absent"
