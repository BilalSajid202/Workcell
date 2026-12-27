# Workcell 1.0.0 benchmark

**Both timing budgets passed on the available host.** WCQ-08 remains open on the specified 16 GiB Linux reference machine. The Windows workstation has four physical Intel Core i7-8650U cores, eight logical processors, 17,026,461,696 bytes of OS-visible memory and one 512 GB SSD. Docker Desktop reported eight logical processors but only 8,251,924,480 bytes of Linux guest memory. The measurements below come from that guest. No extrapolation was applied.

## Test environment

The [candidate wheel](ACCEPTANCE.md) at `d6cd0d7` ran under CPython 3.12.16 on Linux x86-64 6.18.58.1-microsoft-standard-WSL2. Git 2.39.5 created a one-file local repository at commit `fdd8a911b0f3e913842fec8ee32b8b32cf3d2d0c`. The launcher used Docker CLI 20.10.24 and Engine 28.0.4. Registry, worktrees and service data lived on a dedicated SSD-backed ext4 Docker volume. Only credentials used the separate 16 MiB tmpfs volume.

The [staged image](../integration/backend.id) ran PostgreSQL 15.20, Redis 7.0.15, Celery 5.7.0 and a Python HTTP application. Each cell had four containers with a 512 MiB limit each. The benchmark ran disconnected using the installed CLI from the offline ZIP. See the [reproduction procedure](../integration/README.md).

## Four-service planning

Five warm-ups preceded 30 measured process invocations. Every plan checked the real local Docker image cache and Git commit. The nearest-rank p95 was **178.656 ms**, below 3,000 ms. The interpolated p95 was 177.657 ms. Peak child RSS from getrusage was 39,892 KiB. The durations in milliseconds were

```text
126.702 122.461 151.419 138.050 133.333 130.175 129.260 136.616 146.807 132.734
148.105 148.316 138.943 138.478 135.782 166.867 258.278 130.169 119.916 121.974
121.036 120.703 117.353 148.576 178.656 167.232 148.597 159.853 172.266 176.436
```

## Four concurrent cells

Each run began with an empty registry and four simultaneous create processes. Elapsed time included preflight, detached checkout, credential generation, database initialization, 16 container starts and health checks. The timer stopped after the fourth successful create. Cleanup ran separately. The workstation also ran release checks during the session. All observations are retained.

| Run | Seconds to all four ready | 120-second budget |
| --- | ---: | --- |
| End-to-end | 25.716 | PASS |
| Repeat 1 | 30.255 | PASS |
| Repeat 2 | 26.752 | PASS |

The first run sampled cgroup memory.peak after startup. The per-container peaks below are in bytes and can occur at different times.

| Cell | PostgreSQL | Redis | Celery | HTTP |
| --- | ---: | ---: | ---: | ---: |
| A | 126713856 | 46845952 | 101789696 | 65392640 |
| B | 128544768 | 46014464 | 101961728 | 65425408 |
| C | 126517248 | 46759936 | 101744640 | 65732608 |
| D | 127090688 | 46829568 | 102318080 | 65081344 |

The previous development image at `6032901` recorded 215.471 ms plan p95 and startup times of 27.697, 24.947 and 20.007 seconds. The table above uses the standalone runtime image reloaded from the release archive.

The earlier build at `466175e` recorded 353.509 ms plan p95 and startup times of 20.081, 43.397 and 22.502 seconds. That build encountered a later Docker inspection error during recovery testing. After the reconciliation changes all measurements were repeated on the current candidate. The samples are separate.

For reference acceptance, repeat the same commands with four physical cores, 16 GiB visible to Linux, local SSD storage and a preloaded service image. Record all runs, including any failed health checks.
