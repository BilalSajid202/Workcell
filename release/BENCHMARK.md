# Workcell 1.0.0 benchmark

**Both timing budgets passed on the available host.** WCQ-08 remains open on the specified 16 GiB Linux reference machine. The Windows workstation has four physical Intel Core i7-8650U cores, eight logical processors, 17,026,461,696 bytes of OS-visible memory and one 512 GB SSD. Docker Desktop reported eight logical processors but only 8,251,924,480 bytes of Linux guest memory. The measurements below come from that guest. No extrapolation was applied.

## Test environment

The [candidate wheel](ACCEPTANCE.md) at `6032901` ran under CPython 3.12.16 on Linux x86-64 6.18.58.1-microsoft-standard-WSL2. Git 2.39.5 created a one-file local repository at commit `e80af53c2e9ec57ae9621716ad7f1a6d8706a5c1`. The launcher used Docker CLI 20.10.24 and Engine 28.0.4. Registry, worktrees and service data lived on a dedicated SSD-backed ext4 Docker volume. Only credentials used the separate 16 MiB tmpfs volume.

The [staged image](../integration/backend.id) ran PostgreSQL 15.20, Redis 7.0.15, Celery 5.7.0 and a Python HTTP application. Each cell had four containers with a 512 MiB limit each. The benchmark ran disconnected using the installed CLI from the offline ZIP. See the [reproduction procedure](../integration/README.md).

## Four-service planning

Five warm-ups preceded 30 measured process invocations. Every plan checked the real local Docker image cache and Git commit. The nearest-rank p95 was **215.471 ms**, below 3,000 ms. The interpolated p95 was 214.679 ms. Peak child RSS from getrusage was 39,704 KiB. The durations in milliseconds were

```text
215.471 216.767 189.624 179.091 183.975 185.374 183.965 171.624 170.820 185.425
167.878 160.465 173.407 183.470 169.108 170.574 177.702 164.928 171.536 178.954
173.382 213.712 185.934 173.397 165.470 166.237 164.882 159.479 163.940 173.721
```

## Four concurrent cells

Each run began with an empty registry and four simultaneous create processes. Elapsed time included preflight, detached checkout, credential generation, database initialization, 16 container starts and health checks. The timer stopped after the fourth successful create. Cleanup ran separately. The workstation also ran release checks during the session. All observations are retained.

| Run | Seconds to all four ready | 120-second budget |
| --- | ---: | --- |
| End-to-end | 27.697 | PASS |
| Repeat 1 | 24.947 | PASS |
| Repeat 2 | 20.007 | PASS |

The first run sampled cgroup memory.peak after startup. The per-container peaks below are in bytes and can occur at different times.

| Cell | PostgreSQL | Redis | Celery | HTTP |
| --- | ---: | ---: | ---: | ---: |
| A | 128999424 | 27430912 | 67567616 | 48578560 |
| B | 129589248 | 27643904 | 68034560 | 47878144 |
| C | 129093632 | 27344896 | 67993600 | 48476160 |
| D | 128221184 | 27377664 | 67502080 | 47534080 |

The earlier build at `466175e` recorded 353.509 ms plan p95 and startup times of 20.081, 43.397 and 22.502 seconds. That build encountered a later Docker inspection error during recovery testing. After the reconciliation changes all measurements were repeated on the current candidate. The samples are separate.

For reference acceptance, repeat the same commands with four physical cores, 16 GiB visible to Linux, local SSD storage and a preloaded service image. Record all runs, including any failed health checks.
