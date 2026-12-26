"""Opt-in smoke test of the production Docker argument builder on a local daemon."""
import os
from pathlib import Path
import secrets
import sys
import tempfile
import subprocess
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workcell import local, runtime
from tools.live_fixture import docker, local_id


def transport(*args, timeout=20, check=True):
    proc = subprocess.run(["docker", *args], capture_output=True, timeout=timeout)
    if check and proc.returncode:
        raise RuntimeError("Docker command failed: " + args[0])
    return proc.returncode, proc.stdout


def main(base):
    image = local_id("python:3.12-alpine")
    order = ["redis", "web"]
    services = {s: dict(command=["/bin/sleep", "180"], health=["/bin/true"],
                        image=image, memory_mb=128) for s in order}
    cell = dict(id=secrets.token_hex(16), containers={},
                spec=dict(profile=dict(services=order), recipe=services))
    dirs = {key: base / key for key in ["redis", "web", "build", "secrets", "tree", "root"]}
    for path in dirs.values():
        path.mkdir()
    with patch.object(runtime, "paths", return_value=dirs), patch.object(local, "docker", transport), \
            patch.object(os, "getuid", create=True, return_value=1000), \
            patch.object(os, "getgid", create=True, return_value=1000):
        try:
            for service in order:
                cell["containers"][service] = runtime.create(cell, service)
                runtime.start(cell, service)
            assert set(runtime.observe(cell).values()) == {"running"}
            for _ in range(2):
                for s in reversed(order):
                    runtime.stop(cell, s)
                assert set(runtime.observe(cell).values()) == {"exited"}
                for s in order:
                    runtime.start(cell, s)
            print("PASS two services, private network, startup probes and two resumes")
        finally:
            for cid in reversed(list(cell["containers"].values())):
                obj = runtime.inspect([cid])[0]
                if obj["Config"]["Labels"]["workcell.id"] == cell["id"]:
                    docker("rm", "-fv", cid)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
        main(Path(tmp))
