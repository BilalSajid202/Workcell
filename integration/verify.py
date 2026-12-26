"""Additional release checks for the disposable Linux fixture."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import resource
import statistics
import sys
import time

from e2e import cli, remove, run
from recipe import recipe
from workcell import local, registry


def profile(name, selected, delay=None):
    cfg = local.root("config")
    images = recipe(os.environ["BACKEND"])
    if delay:
        images["redis"]["command"].append(str(delay))
    data = dict(ref="HEAD", recipe=name, services=selected, max_cells=4, lease_hours=1)
    for folder, obj in (("recipes", images), ("profiles", data)):
        with (cfg / folder / (name + ".json")).open("x") as f:
            json.dump(obj, f)


def delayed():
    profile("delayed", ["redis", "worker"], delay=45)
    t0 = time.monotonic()
    failed = cli("create", "delayed", profile="delayed", expected=1)
    assert failed["codes"] == ["WC_UNHEALTHY"]
    assert failed["findings"][0]["service"] == "redis"
    assert failed["scope"]["registered"] == "failed"
    assert set(failed["scope"]["containers"]) == {"redis"}
    print("delayed Redis PASS, total operation seconds", round(time.monotonic() - t0, 3), flush=True)
    cli("stop", "delayed")
    remove("delayed", failed["scope"]["cell_id"])


def die_after(kind, token):
    # End the CLI process immediately after a real owned resource disappears.
    from workcell import cleanup, cli as entrypoint
    actual = cleanup.record
    save = registry.save

    def save_or_exit(cells):
        if kind == "path/root" and "recover" not in cells:
            os._exit(71)
        save(cells)

    def record(cell, state, intent=None):
        prev = cell["intent"]
        if prev == "remove/" + kind:
            os._exit(71)
        actual(cell, state, intent)

    cleanup.record = record
    registry.save = save_or_exit
    raise SystemExit(entrypoint.main(["destroy", "--name", "recover", "--confirm", token]))


def recover():
    name = "recover"
    ident = cli("create", name)["scope"]["cell_id"]
    cli("stop", name)
    for kind in ("container/web", "container/worker", "container/redis", "container/postgres",
                 "path/tree", "path/secrets", "path/build", "path/postgres", "path/redis", "path/worker",
                 "path/web", "path/root"):
        token = cli("destroy", name, "--preview")["scope"]["confirmation"]
        run([sys.executable, __file__, "--interrupt", kind, token], expected=71)
        before = registry.read()
        assert before[name]["state"] == "removing"
        assert before[name]["intent"] == "remove/" + kind
        report = cli("doctor", name, expected=4)
        assert report["codes"] == ["WC_ORPHAN"] and before == registry.read()
        assert kind.split("/")[1] not in report["scope"][
            "paths" if kind.startswith("path/") else "containers"]
        assert report["scope"]["unresolved_count"] > 0
        print("reconciled", kind, flush=True)
    remove(name, ident)
    assert not registry.read()


def benchmark():
    timings = []
    for index in range(35):
        t0 = time.monotonic()
        cli("plan", "cold")
        if index >= 5:
            timings.append(round((time.monotonic() - t0) * 1000, 3))
    p95 = statistics.quantiles(timings, n=100, method="inclusive")[94]
    print(json.dumps(dict(plan_ms=timings, interpolated_p95_ms=round(p95, 3),
                          nearest_rank_p95_ms=sorted(timings)[28],
                          peak_child_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)), flush=True)
    assert sorted(timings)[28] <= 3000


def timed_four():
    names = ["bench-" + s for s in "abcd"]
    with ThreadPoolExecutor(4) as pool:
        start = time.monotonic()
        cells = list(pool.map(lambda name: cli("create", name)["scope"], names))
        elapsed = time.monotonic() - start
        print("four_ready_seconds", round(elapsed, 3), flush=True)
        assert all(c["registered"] == "ready" and len(c["last_health"]) == 4 for c in cells)
        list(pool.map(lambda name: cli("stop", name), names))
        for name, cell in zip(names, cells):
            remove(name, cell["cell_id"])
        assert elapsed <= 120


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    if sys.argv[1] == "--interrupt":
        die_after(*sys.argv[2:])
    assert not registry.read(), "requires a dedicated empty test registry"
    for action in sys.argv[1:]:
        {"plans": benchmark, "four": timed_four, "delayed": delayed, "recover": recover}[action]()
        assert not registry.read()
