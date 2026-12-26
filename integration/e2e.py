"""Opt-in acceptance on a dedicated, prepared test host. Only operate on this run's cells."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

from workcell import registry, resources, runtime

CLI = str(Path(sys.executable).with_name("workcell"))
MARK = "HOST_ONLY_" + secrets.token_hex(12)
os.environ["WORKCELL_TEST_SECRET"] = MARK


def run(argv, expected=0, timeout=180):
    proc = subprocess.run(argv, capture_output=True, timeout=timeout)
    assert MARK.encode() not in proc.stdout + proc.stderr
    if proc.returncode != expected:
        detail = proc.stdout.decode() if argv[0] == CLI else "inspect the fixture"
        raise RuntimeError(f"{argv[1]} exited {proc.returncode}: {detail}")
    return proc.stdout


def cli(op, name, *args, expected=0, profile="backend"):
    options = ["--profile", profile] if op in ("plan", "create") else []
    result = json.loads(run([CLI, op, "--name", name, *options, *args, "--format", "json"], expected))
    assert result["operation"] == op
    if expected == 0:
        assert result["verdict"] == "PASS" and result["coverage_complete"]
    return result


def execute(cell, script, *args, service="web"):
    return run(["docker", "exec", cell["containers"][service], "python", "-c", script, *args],
               timeout=20).decode().strip()


def probe(cell, action, value):
    return execute(cell, """
from http.client import HTTPConnection
from service import broker, QUEUE
import sys, json, time
cli = broker()
action, raw = sys.argv[1:]
key = QUEUE + ":hold"

def request(method):
    c = HTTPConnection("127.0.0.1", 8080, timeout=3)
    c.request(method, "/jobs", raw if method == "POST" else None)
    resp = c.getresponse()
    assert resp.status == (202 if method == "POST" else 200)
    return resp.read()

if action in ("submit", "hold"):
    if action == "hold":
        cli.set(key, 1, ex=90)
    cli.set("marker", raw)
    request("POST")
elif action == "release":
    cli.delete(key)
for _ in range(100):
    if action == "hold":
        if cli.exists(QUEUE + ":active"):
            break
    elif json.loads(request("GET")) == [[int(raw), QUEUE]] and cli.get("marker") == raw.encode():
        break
    time.sleep(.1)
else:
    raise RuntimeError("unexpected cross-cell data or missing task")
""", action, str(value))


def inventory(cell):
    raw = json.dumps(runtime.inspect(list(cell["containers"].values())))
    assert MARK not in raw
    assert all(s == "running" for s in runtime.audit(cell).values())
    stats = {}
    for s in cell["containers"]:
        output = execute(cell, """
from pathlib import Path
import json, os
assert os.listdir('/sys/class/net') == ['lo']
assert not Path('/var/run/docker.sock').exists()
assert 'WORKCELL_TEST_SECRET' not in os.environ
assert not Path('/proc/net/route').read_text().strip().splitlines()[1:]
assert os.getuid() != 0
peak = Path('/sys/fs/cgroup/memory.peak')
print(json.dumps([os.readlink('/proc/self/ns/net'), int(peak.read_text()) if peak.exists() else None]))
""", service=s)
        stats[s] = json.loads(output)
    assert len({v[0] for v in stats.values()}) == 1
    secrets_seen = set()
    for path in resources.temporary(cell).iterdir():
        assert path.stat().st_mode & 0o777 == 0o600
        secret = path.read_text()
        assert secret not in raw and secret not in json.dumps(registry.read())
        secrets_seen.add(hashlib.sha256(secret.encode()).digest())
    assert len(secrets_seen) == 2
    return stats, secrets_seen


def remove(name, ident):
    result = cli("destroy", name, "--preview")["scope"]
    assert result["cell_id"] == ident
    assert cli("destroy", name, "--confirm", result["confirmation"])["scope"]["registered"] == "absent"
    assert not run(["docker", "ps", "-aq", "--filter", "label=workcell.id=" + ident]).strip()


def four():
    names = ["accept-" + letter for letter in "abcd"]
    assert not registry.read(), "requires an empty dedicated test registry"

    def start(name):
        return cli("create", name)["scope"]["cell_id"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        before = time.monotonic()
        ids = list(pool.map(start, names))
        elapsed = round(time.monotonic() - before, 3)
        print("four_ready_seconds", elapsed, flush=True)
        assert len(set(ids)) == 4
        cells = [registry.read()[n] for n in names]
        assert cli("create", names[0])["scope"]["cell_id"] == ids[0]
        assert cli("create", "fifth", expected=1)["codes"] == ["WC_QUOTA"]
        stats, creds = zip(*pool.map(inventory, cells))
        assert len({s["web"][0] for s in stats}) == 4
        assert len(set().union(*creds)) == 8
        print("service_peak_bytes", [{k: v[1] for k, v in s.items()} for s in stats], flush=True)
        list(pool.map(probe, cells, ["hold", "submit", "submit", "submit"], range(1, 5)))
        assert cli("stop", names[0], expected=1)["codes"] == ["WC_BUSY"]
        cli("doctor", names[0])
        probe(cells[0], "release", 1)
        list(pool.map(probe, cells, ["verify"] * 4, range(1, 5)))
        print("isolated jobs, rows, broker values, credentials and busy refusal PASS", flush=True)
        source = resources.paths(cells[0])["tree"] / "source"
        original = source.read_bytes()
        source.write_bytes(b"change in cell A")
        cli("stop", names[0])
        assert cli("destroy", names[0], "--preview", expected=1)["codes"] == ["WC_DIRTY"]
        cli("start", names[0])
        probe(cells[0], "verify", 1)
        assert source.read_bytes() == b"change in cell A"
        assert Path("source").read_bytes() == original
        assert (resources.paths(cells[1])["tree"] / "source").read_bytes() == original
        source.write_bytes(original)
        for name in names:
            cli("doctor", name)
        list(pool.map(lambda n: cli("stop", n), names))
        for name, ident in zip(names, ids):
            remove(name, ident)
        print("resume, dirty refusal, clean removal PASS", flush=True)
        assert not registry.read()
        return creds[0]


def rotation(old):
    name = "accept-a"
    ident = cli("create", name)["scope"]["cell_id"]
    cell = registry.read()[name]
    assert inventory(cell)[1].isdisjoint(old)
    probe(cell, "submit", 42)
    cli("stop", name)
    remove(name, ident)
    print("fresh credentials and empty storage after reprovision PASS", flush=True)


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] != ["--disposable"]:
        raise SystemExit("Requires an isolated fixture and --disposable with assertions enabled")
    rotation(four())
