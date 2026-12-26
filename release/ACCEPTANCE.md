# Workcell 1.0.0 release candidate

**Engineering checks passed on the available Linux fixture. Release approval remains pending.** The release still needs the specified hardware benchmark, independent review and confirmation of any live offline agent hosts to be supported. No reviewer signature is implied.

The installed candidate at `93d60c9218cc261c721f3db7cf286d6edda5a4c5` has wheel SHA-256 `1c1df3ac888eda32e52eaaea54e634cef8b7f1174509b5c8c83637d10d7f5794`. The evidence-only update changes no executable code. All rows below are automated results with independent review pending. [Reproduction steps](../integration/README.md) and [the benchmark record](BENCHMARK.md) identify the fixtures, commands and hardware.

## Offline installation

Each network-disabled Linux x86-64 fixture installed the wheel into a clean virtual environment with --isolated, --no-index, --require-hashes and the local wheelhouse. A copy of the tests, tools and release files ran outside the source checkout. Each import resolved under the environment's site-packages. The test repositories used Git 2.56.1. These tests include controlled service doubles. The separate installed CLI tests below used a real daemon and services.

| CPython | Tests passed | Elapsed seconds |
| --- | ---: | ---: |
| 3.11.18 | 37/37 | 35.098 |
| 3.12.16 | 37/37 | 32.567 |
| 3.13.18 | 37/37 | 34.669 |
| 3.14.11 | 37/37 | 27.268 |

## Functional requirements

Evidence filenames refer to tests/ for test modules and integration/ for the live harness. PASS describes the named scope on the documented environment.

| ID | Result | Expected and observed behavior | Evidence |
| --- | --- | --- | --- |
| WC-01 | PASS | The plan detected missing images, generated four findings with a single code, left no registry or Git changes and never pulled. Missing Git objects failed locally. Thirty real-cache plans completed. | test_plan.py, test_runtime.py, verify.py |
| WC-02 | PASS | Parallel claims for the same name shared an ID. Four real concurrent creates returned distinct IDs, repeat create reused its identity, a fifth was refused and conflicting specs failed. | test_lifecycle.py, e2e.py |
| WC-03 | PASS | A tracked edit stayed in one worktree across restart. Other worktrees and the primary checkout remained unchanged. Hooks, external filters and untracked credentials stayed out. | test_lifecycle.py, e2e.py |
| WC-04 | PASS | Sixteen containers used four distinct network namespaces. Each cell used loopback ports 5432, 6379 and 8080. HTTP submissions reached the right Celery queue and PostgreSQL database. No foreign rows or overwritten Redis markers were observed. | e2e.py |
| WC-05 | PASS | Eight distinct 0600 credentials were absent from container inspection metadata and the registry. A seeded host variable was absent from services. Reprovisioning produced different credentials and clean storage. | e2e.py, test_faults.py |
| WC-06 | PASS | All four probes passed before readiness. A 45-second Redis delay produced only WC_UNHEALTHY for redis after the 30-second probe budget. No worker was created. Doctor agreed with observed container states. | verify.py, e2e.py |
| WC-07 | PASS | Stop refused a held Celery task. After release, stop and start preserved the queue marker, database row and tracked edit. A failed web startup preserved a busy worker and its dependencies in regression tests. | e2e.py, test_lifecycle.py |
| WC-08 | PASS | Dirty files, sole detached commits, stale confirmations, shared mounts, replaced paths and job markers blocked cleanup. An approved fresh preview removed only the intended resources. | test_cleanup.py, test_runtime.py, test_faults.py, e2e.py |
| WC-09 | PASS | Tests interrupted each directory and service intent. The installed CLI process exited abruptly after each of four Docker removals and eight path removals. Doctor left state intact, reported unresolved work and a new preview resumed cleanup. The final registry and fixture container inventory were empty. | test_faults.py, verify.py |

## Cross-cutting requirements

| ID | Result | Expected and observed behavior | Evidence |
| --- | --- | --- | --- |
| WCQ-01 | PASS in traced scope | CLI descendants used local IPC. The service trace showed only loopback connections and no DNS destination. All workloads ran with external networking disabled. The independently running Docker daemon was outside the process trace. | trace.py, smoke.py, verify.py |
| WCQ-02 | PASS | All supported Python versions installed the pinned wheel without an index. The controller ran the CLI and service workflows without agent software. The release inventory verified. | requirements.lock, SHA256SUMS, NOTICE.md |
| WCQ-03 | PASS | Invalid types, duplicate keys, links, oversize data, escapes, shell fragments and invalid arguments failed before allocation. | test_plan.py, test_runtime.py |
| WCQ-04 | PASS | All six verdicts, precedence, incomplete coverage, truncated JSON, missing output, redirection and interruptions matched the tested contract. | test_plan.py, test_runtime.py, test_adapters.py |
| WCQ-05 | PASS | Restricted output retained only seven fields. Seeded data did not enter diagnostics and real credentials were absent from registry and Docker metadata. | test_plan.py, test_faults.py, e2e.py |
| WCQ-06 | INCOMPLETE | Both static layouts, fixed argv, all verdicts, launch failure and spoofed replies passed the adapter fixture. Live offline Claude Code and Codex hosts remain unverified. | test_adapters.py, ../tools/adapter_check.py |
| WCQ-07 | PASS in tested environment | Read-only commands avoided hooks and startup. The simulated bridge was refused. The real service containers ran as non-root with only loopback, no external route and no Docker socket. | test_runtime.py, e2e.py |
| WCQ-08 | INCOMPLETE | The available host met the plan, startup, health and lock budgets. The four-core, 16 GiB, SSD reference environment was unavailable. | BENCHMARK.md, test_faults.py |

## Evidence limits and review

The reference image used PostgreSQL 15.20, Redis 7.0.15, Celery 5.7.0 and the included HTTP job handler. Its smoke trace counted 377 network calls with 38 IP destinations, all loopback. The final installed CLI delay and cleanup trace counted 602 calls with zero IP destinations. A separate recovery trace counted 2,703 calls with zero IP destinations using the earlier wheel with the same executable modules before the notice update. Traces excluded payloads and were discarded after counting. No external telemetry or host agent was required.

The recovery harness kills the CLI at controlled process boundaries. It does not power-cycle the machine or terminate the shared Docker daemon. The launcher used a disposable private tmpfs on Docker Desktop. Persistent host reboot recovery, deployment-specific recipes and hostile code are outside this test claim. Review the isolation and destruction controls, dependency notices and open gates before signing the release.
