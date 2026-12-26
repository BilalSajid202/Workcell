"""Bounded local processes and constrained file inputs."""
import json
import os
import re
import selectors
import signal
import stat
import subprocess
import time
from pathlib import Path

from .result import Problem, require

NAME = r"[a-z][a-z0-9-]{0,31}"
DIGEST = r"sha256:[a-f0-9]{64}"
SERVICES = ("postgres", "redis", "worker", "web")
SOCKET = Path("/var/run/docker.sock")


def valid(value, pattern=NAME):
    return isinstance(value, str) and bool(re.fullmatch(pattern, value))


def root(kind):
    base = os.getenv("XDG_" + kind.upper() + "_HOME")
    path = Path(base or Path.home() / (".config" if kind == "config" else ".local/state"))
    path = path / "workcell"
    require(path.is_absolute() and not str(path).startswith("//") and path.resolve() == path)
    if path.exists():
        info = path.stat()
        require(info.st_uid == os.getuid() and not info.st_mode & (0o022 if kind == "config" else 0o077))
    return path


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs))
    return data


def load(path, limit=65536):
    try:
        require(path.resolve() == path)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
            data = stream.read(limit + 1)
        require(len(data) <= limit)
        return json.loads(data.decode("utf8"), object_pairs_hook=unique,
                          parse_constant=lambda _: require(False))
    except FileNotFoundError:
        raise Problem("WC_MISSING") from None
    except (UnicodeError, ValueError, RecursionError, OSError, RuntimeError):
        raise Problem("WC_INPUT") from None


def keys(data, fields):
    return type(data) is dict and set(data) == set(fields.split())


def profile(name):
    require(valid(name))
    cfg = root("config")
    for directory in (cfg / "profiles", cfg / "recipes"):
        if directory.exists():
            info = directory.lstat()
            require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
                    and not info.st_mode & 0o022)
    p = load(cfg / "profiles" / (name + ".json"))
    require(keys(p, "ref services recipe max_cells lease_hours"))
    require(valid(p["ref"], r"[A-Za-z0-9][A-Za-z0-9_./-]{0,199}") and
            all(i not in ("", ".", "..") for i in p["ref"].split("/")))
    require(valid(p["recipe"]))
    for field, cap in (("max_cells", 16), ("lease_hours", 168)):
        require(type(p[field]) is int and 1 <= p[field] <= cap)
    ids = p["services"]
    require(type(ids) is list and ids and all(i in SERVICES for i in ids) and len(ids) == len(set(ids)))
    p["services"] = [s for s in SERVICES if s in ids]
    recipe = load(cfg / "recipes" / (p["recipe"] + ".json"))
    require(type(recipe) is dict and all(s in SERVICES for s in recipe))
    for service, spec in recipe.items():
        require(keys(spec, "image command health memory_mb" + (" idle" if service == "worker" else "")))
        require(valid(spec["image"], DIGEST))
        require(type(spec["memory_mb"]) is int and 16 <= spec["memory_mb"] <= 2048)
        for field in ("command", "health", "idle"):
            if field not in spec:
                continue
            argv = spec[field]
            require(type(argv) is list and 1 <= len(argv) <= 64)
            require(all(valid(v, r"[a-zA-Z0-9_/.=+,:@-]{1,512}") for v in argv))
            require(argv[0].startswith("/") and ".." not in argv[0].split("/"))
    require(all(i in recipe for i in ids))
    require(sum(recipe[i]["memory_mb"] for i in ids) <= 2048)
    return p, {s: recipe[s] for s in p["services"]}


def run(argv, *, cwd=None, timeout=10, env=None, error="WC_RUNTIME", check=True):
    clean = {"PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": "/nonexistent",
             "LC_ALL": "C", **(env or {})}
    deadline = time.monotonic() + timeout
    try:
        proc = subprocess.Popen(argv, cwd=cwd, env=clean, start_new_session=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
    except OSError:
        raise Problem(error) from None
    buf = bytearray()
    try:
        with selectors.DefaultSelector() as poll:
            poll.register(proc.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                require(remaining > 0 and poll.select(remaining), "WC_LIMIT")
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    break
                buf.extend(chunk)
                require(len(buf) <= 4 * 1024 * 1024, "WC_LIMIT")
        status = proc.wait(timeout=max(0, deadline - time.monotonic()))
        if check:
            require(status == 0, error)
        return status, bytes(buf)
    except subprocess.TimeoutExpired:
        raise Problem("WC_LIMIT") from None
    finally:
        if proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
        proc.stdout.close()


def git(path, *args, **kwargs):
    return run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                "-c", "core.untrackedCache=false", "-c", "submodule.recurse=false",
                "-c", "core.pager=cat", "-c", "protocol.allow=never",
                "-c", "core.attributesFile=/dev/null", *args],
               env={"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
                    "GIT_ALLOW_PROTOCOL": "", "GIT_NO_LAZY_FETCH": "1",
                    "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0",
                    "GIT_NO_REPLACE_OBJECTS": "1"},
               cwd=path, error="WC_GIT", **kwargs)


def safe_git(path):
    rc, _ = git(path, "config", "--get-regexp",
                r"^(filter\.|core\.(sshcommand|gitproxy)|remote\..*\.promisor|extensions\.partialclone)",
                check=False)
    require(rc == 1, "WC_FILTER")


def resolve(ref):
    path = Path.cwd()
    require((path / ".git").is_dir() and not (path / ".git").is_symlink(), "WC_GIT")
    safe_git(path)
    require(git(path, "rev-parse", "--show-toplevel")[1].rstrip(b"\n") == os.fsencode(path), "WC_GIT")
    commit = git(path, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")[1].strip()
    require(re.fullmatch(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit), "WC_GIT")
    git(path, "rev-list", "--objects", "--no-object-names", "--missing=error",
        "--no-walk", commit.decode())
    return commit.decode()


def docker(*args, **kwargs):
    require(SOCKET.is_socket(), "WC_RUNNER")
    return run(["docker", "--host", "unix://" + str(SOCKET), *args], **kwargs)


def images(recipe, result):
    try:
        _, engine = docker("info", "--format", "{{.OSType}}", timeout=2, error="WC_RUNNER")
        require(engine.strip() == b"linux", "WC_RUNNER")
        unique_ids = sorted({v["image"] for v in recipe.values()})
        _, raw = docker("image", "inspect", "--format", "{{.Id}}", *unique_ids,
                        timeout=2, check=False)
        found = set(raw.decode("ascii").splitlines())
    except Problem as exc:
        result.add(exc.code)
        return
    for service, spec in recipe.items():
        if spec["image"] not in found:
            result.add("WC_IMAGE_ABSENT", service)
        else:
            result.scope["completed"].append(service)
