"""Exercise all service entry points on isolated loopback with temporary volumes."""
import json
import os
from http.client import HTTPConnection
from pathlib import Path
import secrets
import subprocess
import sys
import time

os.environ.update(WORKCELL_DATABASE="wc_smoke", WORKCELL_QUEUE="wc_smoke")
for name in ("redis", "postgres"):
    path = Path("/tmp") / name
    path.write_text(secrets.token_hex(32))
    path.chmod(0o600)
    os.environ["WORKCELL_" + name.upper() + "_FILE"] = str(path)

commands = [sys.executable, "/opt/cell/service.py"]
processes = []
try:
    for service in ("postgres", "redis", "worker", "web"):
        proc = subprocess.Popen([*commands, "start", service])
        processes.append(proc)
        for _ in range(40):
            if proc.poll() is not None:
                raise RuntimeError(service)
            if subprocess.run([*commands, "health", service], timeout=5, stderr=subprocess.DEVNULL).returncode == 0:
                break
            time.sleep(.25)
        else:
            raise TimeoutError(service)

    def request(method):
        conn = HTTPConnection("127.0.0.1", 8080, timeout=5)
        conn.request(method, "/jobs", "123" if method == "POST" else None)
        response = conn.getresponse()
        return response.status, response.read()

    assert request("POST")[0] == 202
    for _ in range(40):
        if json.loads(request("GET")[1]) == [[123, "wc_smoke"]]:
            break
        time.sleep(.1)
    else:
        raise TimeoutError("task")
    subprocess.run([*commands, "idle", "worker"], check=True, timeout=5)
    assert request("POST")[0] == 409
    print("PASS web -> Redis -> Celery -> PostgreSQL, worker drain and admission gate")
finally:
    for proc in reversed(processes):
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
