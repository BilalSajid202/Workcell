"""Offline control-plane benchmark. Uses real Git and the test cache adapter."""
import json
import math
import platform
import resource
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.test_plan import Fixture

fixture = Fixture()
try:
    fixture.setUp()
    runs = []
    for i in range(35):
        before = time.monotonic()
        result = fixture.call()
        elapsed = time.monotonic() - before
        if result["verdict"] != "PASS":
            raise RuntimeError("Plan failed")
        if i >= 5:
            runs.append(round(elapsed * 1000, 2))
    print(json.dumps(dict(python=platform.python_version(), kernel=platform.release(),
                          p95_ms=sorted(runs)[math.ceil(.95 * len(runs)) - 1],
                          peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          elapsed_ms=runs)))
finally:
    fixture.doCleanups()
