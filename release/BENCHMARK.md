# Live backend benchmark

The [candidate](ACCEPTANCE.md) used the installed wheel, Git 2.39.5, CPython 3.12.16, Linux x86-64 6.18.58.1-microsoft-standard-WSL2, Docker CLI 20.10.24 and Docker Desktop Engine 28.0.4. The engine reported eight logical CPUs and 8,251,924,480 bytes of memory. The trusted controller used a private 1 GiB tmpfs test volume. The performance gates passed on this fixture. The required four-core, 16 GiB, SSD host remains unverified.

The fixture revision was `93d60c9` with the one-file Git commit `d4520587ceacefb2714708fe2a133e6d1f1c8d85` and [pinned service image](../integration/backend.id). It ran PostgreSQL 15.20, Redis 7.0.15, Celery 5.7.0 and an HTTP application in four containers per cell. No image pull or published port was used.

## Four-service planning

The harness invoked the installed executable as a new process for every plan and inspected the local Docker cache. After five warmups, the nearest-rank p95 of 30 measurements was **315.328 ms**, below the 3,000 ms budget. Peak child RSS reported by getrusage was 42,112 KiB. The raw durations in milliseconds were

```text
273.098 315.328 305.338 254.307 185.176 187.266 165.904 169.189 167.914 172.609
159.359 162.297 203.071 206.007 265.419 196.104 259.705 233.049 255.334 250.678
233.524 190.662 184.468 254.414 324.338 268.046 220.716 204.769 193.888 165.496
```

## Concurrent startup

Each run used an empty test registry and four concurrent create processes. The timer included preflight, detached checkouts, generation of private credentials, database initialization, creation of all sixteen containers and successful health probes. Each container had a 512 MiB limit for a total budget of 2 GiB per cell. Cleanup and subsequent data-path tests were outside the measured startup interval.

| Run | Seconds to four ready cells | 120-second limit |
| --- | ---: | --- |
| End-to-end fixture | 21.675 | PASS |
| Repeat 1 | 18.048 | PASS |
| Repeat 2 | 19.353 | PASS |

The first run recorded cgroup memory.peak after startup. The numbers are per-container high-water marks in bytes. They are not simultaneous samples.

| Cell | PostgreSQL | Redis | Worker | Web |
| --- | ---: | ---: | ---: | ---: |
| A | 125874176 | 26857472 | 67932160 | 47767552 |
| B | 112406528 | 27209728 | 68104192 | 48025600 |
| C | 118599680 | 27250688 | 67289088 | 47894528 |
| D | 111206400 | 27287552 | 68243456 | 47964160 |

The earlier integration build with the same Python modules and different distribution notice recorded 31.457, 15.646 and 15.348 seconds. Its plan p95 was 505.193 ms. These runs were excluded from the candidate sample. Use [the reproduction procedure](../integration/README.md) to repeat the measurements on reference hardware.
