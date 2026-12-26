# Workcell 1.0.0 benchmark

**Both timing budgets passed on the available host.** WCQ-08 remains open on the specified 16 GiB Linux reference machine. The Windows workstation has four physical Intel Core i7-8650U cores, eight logical processors, 17,026,461,696 bytes of OS-visible memory and one 512 GB SSD. Docker Desktop reported eight logical processors but only 8,251,924,480 bytes of Linux guest memory. The measurements below come from that guest. No extrapolation was applied.

## Test environment

The [candidate wheel](ACCEPTANCE.md) at `466175e` ran under CPython 3.12.16 on Linux x86-64 6.18.58.1-microsoft-standard-WSL2. Git 2.39.5 created a one-file local repository at commit `e80af53c2e9ec57ae9621716ad7f1a6d8706a5c1`. The launcher used Docker CLI 20.10.24 and Engine 28.0.4. Registry, worktrees and service data lived on a dedicated SSD-backed local Docker volume. Only credentials used the separate 16 MiB tmpfs volume.

The [staged image](../integration/backend.id) ran PostgreSQL 15.20, Redis 7.0.15, Celery 5.7.0 and a Python HTTP application. Each cell had four containers with a 512 MiB limit each. The benchmark ran disconnected using the installed CLI from the offline ZIP. See the [reproduction procedure](../integration/README.md).

## Four-service planning

Five warm-ups preceded 30 measured process invocations. Every plan checked the real local Docker image cache and Git commit. The nearest-rank p95 was **353.509 ms**, below 3,000 ms. The interpolated p95 was 331.190 ms. Peak child RSS from getrusage was 39,624 KiB. The durations in milliseconds were

```text
288.068 303.912 250.462 288.522 242.540 283.120 292.682 233.526 234.318 211.572
222.970 259.084 237.872 356.538 254.262 188.964 198.788 353.509 259.712 241.781
199.672 193.431 197.058 182.332 184.439 190.487 180.799 176.570 171.974 228.253
```

## Four concurrent cells

Each run began with an empty registry and four simultaneous create processes. Elapsed time included preflight, detached checkout, credential generation, database initialization, 16 container starts and health checks. The timer stopped after the fourth successful create. Cleanup ran separately. The workstation also ran release checks during the session. All observations are retained.

| Run | Seconds to all four ready | 120-second budget |
| --- | ---: | --- |
| End-to-end | 20.081 | PASS |
| Repeat 1 | 43.397 | PASS |
| Repeat 2 | 22.502 | PASS |

The first run sampled cgroup memory.peak after startup. The per-container peaks below are in bytes and can occur at different times.

| Cell | PostgreSQL | Redis | Celery | HTTP |
| --- | ---: | ---: | ---: | ---: |
| A | 127336448 | 27316224 | 72040448 | 48250880 |
| B | 127025152 | 27459584 | 69984256 | 47620096 |
| C | 166862848 | 33533952 | 72024064 | 48001024 |
| D | 128466944 | 26992640 | 69541888 | 47996928 |

For reference acceptance, repeat the same commands with four physical cores, 16 GiB visible to Linux, local SSD storage and a preloaded service image. Record all runs, including any failed health checks.
