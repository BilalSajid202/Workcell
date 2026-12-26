"""Resource identities are anchored in the trusted state root."""
import os
import secrets
import stat
from pathlib import Path

from . import local
from .registry import services
from .result import Problem, require


def home(cell):
    return local.root("state") / cell["id"]


def temporary(cell):
    base = Path(cell.get("runtime_root", "/dev/shm"))
    if "runtime_root" in cell:
        require(trusted_runtime(base), "WC_OWNER")
    return base / ("workcell-" + cell["id"])


def trusted_runtime(base):
    """Support a private tmpfs shared by the trusted launcher and local daemon."""
    if not (base.is_absolute() and base == base.resolve() and base.is_dir()
            and local.root("state").is_relative_to(base)):
        return False
    info = base.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        return False
    return any(line.split()[4] == os.fsencode(base) and b" - tmpfs " in line
               for line in Path("/proc/self/mountinfo").read_bytes().splitlines())


def paths(cell):
    base = home(cell)
    return {"root": base, "tree": base / "tree", "build": base / "build",
            **{s: base / s for s in services(cell)}, "secrets": temporary(cell)}


def identity(path):
    try:
        st = path.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() and path.resolve() == path,
                "WC_OWNER")
        return [st.st_dev, st.st_ino]
    except (OSError, RuntimeError):
        raise Problem("WC_OWNER") from None


def check_path(cell, key):
    path = paths(cell)[key]
    require(identity(path) == cell["paths"].get(key), "WC_OWNER")
    if key != "tree":
        require(path.stat().st_mode & 0o077 == 0, "WC_OWNER")
    return path


def provision(cell, key):
    path = paths(cell)[key]
    if key == "tree":
        repo = Path(cell["spec"]["repo"])
        local.safe_git(repo)
        require(not os.path.lexists(path), "WC_OWNER")
        local.git(repo, "worktree", "add", "--detach", "--no-checkout", str(path),
                  cell["spec"]["commit"], timeout=30)
        local.safe_git(path)
        local.git(path, "-c", "core.sparseCheckout=false", "read-tree", "--reset", "-u", "HEAD",
                  timeout=30)
        cell["git"] = git_info(cell)
    else:
        path.mkdir(mode=0o700)
        if key == "secrets":
            for service in ("postgres", "redis"):
                if service in services(cell):
                    with open(path / service, "xb", opener=private) as stream:
                        stream.write(secrets.token_hex(32).encode("ascii"))
    cell["paths"][key] = identity(path)


def private(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW, 0o600)


def git_info(cell):
    tree = paths(cell)["tree"]
    repo = Path(cell["spec"]["repo"])
    require((tree / ".git").is_file() and not (tree / ".git").is_symlink(), "WC_OWNER")
    admin = Path(os.fsdecode(local.git(tree, "rev-parse", "--absolute-git-dir")[1].rstrip(b"\n")))
    require(admin.parent == repo / ".git/worktrees" and admin.resolve() == admin, "WC_OWNER")
    pointer = admin / "gitdir"
    require(not pointer.is_symlink() and pointer.stat().st_size < 4096 and
            pointer.read_bytes().rstrip(b"\n") == os.fsencode(tree / ".git"), "WC_OWNER")
    return dict(admin=admin.name, identity=identity(admin), repo=identity(repo / ".git"))


def verify(cell):
    require(set(cell["paths"]) == set(paths(cell)), "WC_OWNER")
    for key in cell["paths"]:
        check_path(cell, key)
    require(cell["git"] == git_info(cell), "WC_OWNER")
    for item in temporary(cell).iterdir():
        st = item.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == os.getuid()
                and st.st_mode & 0o777 == 0o600, "WC_OWNER")
    require({p.name for p in temporary(cell).iterdir()} == set(services(cell)) & {"postgres", "redis"},
            "WC_OWNER")
