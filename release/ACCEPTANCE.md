# Workcell 1.0.0 release candidate

**Engineering review complete. Hold general release** until the reference hardware run and independent maintainer and reviewer sign-off. The real Claude Code and Codex executables passed the disconnected adapter tests under the conditions below.

The candidate at `d6cd0d7ad8e98cb4f6e921da840aedd9723007b7` has wheel SHA-256 `b4f5862941faa6bfded3c303ac5970b888d21f919f156e03b6dfdc9fe3959b91`. The final evidence update leaves this wheel unchanged. Codex performed the engineering review and automated verification. Independent sign-off remains pending. [Reproduction steps](../integration/README.md) and [the benchmark record](BENCHMARK.md) identify the fixtures and hardware.

## Offline installation

Each network-disabled Linux x86-64 fixture installed the wheel into a clean virtual environment with --isolated, --no-index, --require-hashes and the local wheelhouse. A copy of the tests, tools and release files ran outside the source checkout. Each import resolved under the environment's site-packages. The test repositories used Git 2.56.1. These tests include controlled service doubles. The separate installed CLI tests below used a real daemon and services.

| CPython | Tests passed | Elapsed seconds |
| --- | ---: | ---: |
| 3.11.18 | 43/43 | 22.446 |
| 3.12.16 | 43/43 | 24.997 |
| 3.13.18 | 43/43 | 20.599 |
| 3.14.11 | 43/43 | 22.758 |

The [offline installation guide](INSTALL.md) ran from a fresh download directory on a network-disabled Linux launcher as UID and GID 1000. All four external file checksums and the internal inventory matched. The compressed Docker archive restored image `sha256:f25170b8c9b13ab8bf2dce815ae72ee1aa68a0f39a9dd3d6ccdb92e28f9218b6` after the local release image was removed. The four Bash blocks installed the CLI, staged a profile, created a disposable Git fixture, delivered job 123 through Redis and Celery to PostgreSQL and checked health after restart. Confirming the reviewed preview left no registered cell, service container or extra worktree.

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
| WCQ-06 | PASS in tested scope | Both official CLIs loaded the explicit skill and executed the approved plan once per allowed test. The fixture covered all six verdicts, mismatched exits, malformed data, missing executable and spoofed instructions. | test_adapters.py, ../tools/adapter_check.py, ../tools/host_check.py |
| WCQ-07 | PASS in tested environment | Read-only commands avoided hooks and startup. The simulated bridge was refused. The real service containers ran as non-root with only loopback, no external route and no Docker socket. | test_runtime.py, e2e.py |
| WCQ-08 | INCOMPLETE | The available host met the plan, startup, health and lock budgets. The four-core, 16 GiB, SSD reference environment was unavailable. | BENCHMARK.md, test_faults.py |

## Agent host verification

The host tests on the preceding build used the same CLI code and skills. A comparison against the wheel at `c5bb104` found changes only to NOTICE and RECORD. The test used the packaged skills in a disposable Git checkout, Claude Code 2.1.358 and Codex CLI 0.180.0 on Linux x86-64. Neither agent had access to the daemon socket, outside network, account credentials or a hosted model. A local scripted endpoint sent a single tool request only after receiving the expanded skill instructions. An external exec trace verified argv and invocation count. The harness checked the returned seven-field summary and expected response.

| Invocation | Installed CLI, no runner | Simulated preloaded cache | Approval withheld |
| --- | --- | --- | --- |
| Claude Code /inspect-workcell | INCOMPLETE, WC_RUNNER | PASS | Unverified, no command executed |
| Codex $inspect-workcell | INCOMPLETE, WC_RUNNER | PASS | Outside fixture scope |

The first Codex runs attempted two DNS connections which the network namespace blocked. Disabling analytics and update checks alone was insufficient. Disabling optional plugins for the process removed both attempts. All five accepted traces recorded zero non-loopback IP connects or port 53 connects. Claude Code received only an exact-command process allowance in its two permitted cases. The host settings and network policy were unchanged. This verifies skill discovery, invocation and result transport. Scripted responses do not establish the behavior or offline status of an independently selected inference model.

## Review findings and disposition

| Finding | Resolution and verification |
| --- | --- |
| Resume previously checked only the owned containers. | It now checks for shared mounts and networks before starting. A foreign consumer prevents any service start. |
| Concurrent Docker inventory changes could interrupt cleanup. | One earlier live preview returned WC_RUNTIME with one directory retained. A fresh preview safely finished it. The precise cause was not captured. Tests now exercise disappearance during inspection, persistent errors and ownership conflicts. A changed inventory permits up to three full inspections. Stable errors and ownership violations stop immediately. |
| Doctor could report intentional removals as changed ownership. | Reconciliation now counts and lists retained handles only. All twelve live interruption points produced the expected orphan finding and allowed a new preview. |
| A failed registry replacement could leave temporary state files. | The failed transaction now removes its own temporary file and preserves the last durable record. |
| Release media lacked a license and automatically included additional local files. | The repository, ZIP and wheel include the MIT license. The builder uses explicit module and media lists. The archive audit checks the lock, inventory, license and every wheel RECORD entry. The product still has no third-party Python runtime dependency. |
| The original backend included development tools and test layers. | The runtime image now starts from scratch and includes the selected service files and library notices. The first thin image missed Celery command modules. Restoring them fixed worker startup. The reloaded archive passed the full four-cell test and all twelve cleanup interruptions. The release includes a separate library source archive. |
| Malformed adapter input could raise a type error. | The reference consumer rejects missing, non-byte and non-object results as unverified. The host harness tests exact argument identity and one-shot execution. |

No public schema or exit mapping changed. The supported workload boundary remains a trusted Linux launcher with offline, loopback-only containers. The controller can keep state on a private same-path volume separate from credential tmpfs. The release gate still requires independent review of that exemption, the cleanup and recovery checks and the test results before approval.

## Evidence limits

The previous development image used PostgreSQL 15.20, Redis 7.0.15, Celery 5.7.0 and the included HTTP job handler. Its earlier smoke trace counted 377 calls with 38 IP destinations, all loopback. That build's installed CLI read-only plan trace counted 41 calls and its delayed Redis and cleanup trace counted 652 calls. Neither CLI trace contained an IP destination. Payloads were excluded and raw traces were discarded. No external telemetry or host agent was required for the CLI. Ruff 0.17.8 checks F, E9, B006, B008 and B023 passed across the package, tools, integration scripts and tests.

The recovery harness interrupts the CLI without power-cycling the machine or terminating the shared Docker daemon. The launcher used a private ext4 data volume and a separate tmpfs for credentials. Persistent host reboot recovery, deployment-specific recipes and hostile code are outside this test claim. Review the isolation and destruction controls, dependency notices and open gates before signing the release.
