# Candidate benchmark record

The [acceptance record](ACCEPTANCE.md) identifies the candidate and its wheel. The following measurements are diagnostic. The four-core, 16 GiB SSD release benchmark remains open.

## Four-service planning

The fixture in tools/benchmark.py at 7604b4f ran on Linux 6.18.58.1-microsoft-standard-WSL2, x86-64, Git 2.56.1, Python 3.12.16, Docker Desktop with eight logical CPUs and 8,251,924,480 bytes of memory. Disk type was unverified. It uses a one-file Git commit, the CLI entry point in process, a fresh registry location and a simulated local Docker image cache. It excludes interpreter startup and Docker latency.

Five warm-ups preceded 30 measurements. The nearest-rank p95 was **12.92 ms**. Peak Python process memory was 23,504 KiB. The raw times below are in milliseconds.

```text
12.21 12.10 11.43 11.51 12.47 11.52 11.79 12.02 11.88 12.11
11.46 11.68 12.09 11.71 11.86 12.37 11.66 11.36 12.92 12.94
11.89 11.82 11.56 12.19 11.43 11.98 12.91 11.49 11.44 12.57
```

## Docker transport and storage

The opt-in tools/live_fixture.py at 7604b4f ran on the same Docker engine through Windows Python 3.12.10. Each run started four fresh PostgreSQL 16 Alpine containers concurrently with 512 MiB per instance, disabled external networking, private anonymous data volumes and the same internal port 5432. Elapsed time includes database readiness and insertion. Verification checked the unique row, private loopback clients, absence of the Docker socket and persistence on restart of the first database. All three runs completed and the harness removed its temporary resources.

| Run | Seconds to four databases | Checks |
| --- | ---: | --- |
| 1 | 17.516 | PASS |
| 2 | 8.484 | PASS |
| 3 | 9.422 | PASS |

The database image was `sha256:f67ed0fd71923a18e1e67a6a1a3592056b3b85616fdff9c8dc17ef2ea0ebc729`. The client image was `sha256:12ac3d9505bf9f341417bbd1483585202bc0b3d8bb83376b71c6e8362b8fcfe8`. This isolated transport fixture uses trust authentication and bypasses Workcell provisioning. Peak service memory was unmeasured.

Separately, tools/runner_smoke.py exercised the production create arguments, inspection, startup, probes, stop and two resumes using that Python image with sleep and true commands in two containers. It substitutes the Windows Docker transport, test UID and temporary mount locations. No service secrets or repository files are used.

## Remaining measurements

Measure cold CLI planning with the actual Docker cache, 30 runs after five warm-ups, on the reference hardware. Repeat four complete Workcell cell starts three times with the prepared four-service recipe and collect peak memory and elapsed time. No full-stack 120-second result is claimed. Check concurrent writes through the service clients and verify that queues and database rows remain private.
