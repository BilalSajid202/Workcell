# Workcell 1.0.0 candidate verification

**Release decision is pending.** The automated checks below passed within their stated scope. INCOMPLETE marks a release gate with missing evidence. The maintainer and an independent reviewer have yet to sign off on all rows.

Candidate source is commit `7604b4fdf5082dbada7b1c122f362daaf556cdb0`. The tested wheel SHA-256 is `ba0c93ae6fe27643ea576d3f886220e1f30c65ede899069d0be578f6486fdec1`. The final verification commit adds tests and evidence without changing the wheel. The common environment for the rows below is Linux x86-64 running in local Docker Desktop on Windows with WSL2, no external networking, Git 2.56.1 and temporary repositories. The [benchmark record](BENCHMARK.md) details the hardware and live fixtures.

## Installed package checks

Each Linux fixture used its own clean virtual environment, the hash-locked local install, and a copy of tests, tools and release outside the source tree. Imports resolved under the virtual environment's site-packages. Every version passed help, version and the missing-profile summary check. Run the tests with `python -m unittest discover -q` in that copy.

| CPython | Tests passed | Time in seconds |
| --- | ---: | ---: |
| 3.11.18 | 35/35 | 14.395 |
| 3.12.16 | 35/35 | 12.320 |
| 3.13.18 | 35/35 | 15.853 |
| 3.14.11 | 35/35 | 18.332 |

## Requirements and observations

Evidence paths in the table are relative to tests unless stated otherwise. The service double in test_lifecycle.py simulates container state. Git operations, file permissions, state transitions and locking are real. The live database and launcher fixtures are separate checks. All results are automated, with independent review pending.

| ID | Gate | Expected and observed outcome | Evidence |
| --- | --- | --- | --- |
| WC-01 | PASS | Missing image cache entries yielded four findings with one unique code, no pull, no state directory and the same worktree list. Missing Git blobs failed locally. | test_plan.py, test_runtime.py |
| WC-02 | PASS | Eight simultaneous claims shared one identity. Eight more different names filled the remaining three slots and five were refused. A conflicting commit failed. | test_lifecycle.py |
| WC-03 | PASS | Two real worktrees preserved independent edits and the primary checkout. Hooks stayed disabled and untracked credentials stayed out. External filters were refused. | test_lifecycle.py, test_plan.py |
| WC-04 | INCOMPLETE | Four PostgreSQL instances and isolated clients passed the same-port, unique-row and restart tests. Four full Workcell stacks with Redis and Celery queue isolation still require staged images. | ../tools/live_fixture.py, BENCHMARK.md |
| WC-05 | INCOMPLETE | Tests confirmed 0600 credentials, separate values per cell, registry redaction and a clean child environment. Rotation in a real reprovisioned stack remains open. | test_lifecycle.py, test_faults.py |
| WC-06 | INCOMPLETE | A failed probe retried, a simulated timeout named Redis, storage preceded application services and the real launcher passed two-service probes. Live delayed Redis is pending. | test_runtime.py, test_lifecycle.py, ../tools/runner_smoke.py |
| WC-07 | INCOMPLETE | Worktree changes and volume content survived simulated stop/start and failed starts. A live PostgreSQL restart retained a row. Verify the combined path on the prepared Linux host. | test_lifecycle.py, BENCHMARK.md |
| WC-08 | PASS | Dirty trees, sole commits, live-job markers, replaced paths, shared mounts, changed inventories and expired previews blocked deletion in the fixtures. A referenced commit passed preview. | test_cleanup.py, test_runtime.py, test_faults.py |
| WC-09 | INCOMPLETE | Interrupted path, container and start intents retained their identity. Doctor left state intact. An interrupted removal resumed after a fresh preview. Live daemon crashes during each deletion remain untested. | test_faults.py, test_cleanup.py |
| WCQ-01 | INCOMPLETE | A network-disabled trace of all 35 tests passed in 96.922 seconds. No AF_INET or htons matches appeared among 887 trace lines. Production daemon descendants and a full service stack still need tracing. | Trace procedure below |
| WCQ-02 | PASS | The inventory verified and the pinned wheel installed offline on all four Python versions. The examples require operator-staged image IDs. | requirements.lock, SHA256SUMS, installed package checks |
| WCQ-03 | PASS | Invalid types, duplicated keys, links, oversize data, path escapes, shell fragments and invalid arguments failed before allocation. | test_plan.py, test_runtime.py |
| WCQ-04 | PASS | All verdicts and precedence, partial coverage, truncated JSON, missing output, redirected streams and interruptions met the tested contract. | test_plan.py, test_runtime.py, test_adapters.py |
| WCQ-05 | PASS | Restricted output kept seven fields, suppressed stderr and excluded marker text. Generated secrets stayed outside retained JSON state. | test_plan.py, test_lifecycle.py, test_faults.py |
| WCQ-06 | INCOMPLETE | Both static layouts, fixed argv, six verdicts, missing executable and inconsistent or spoofed replies passed the harness. Live offline Claude Code and Codex hosts remain unverified. | test_adapters.py, ../tools/adapter_check.py |
| WCQ-07 | INCOMPLETE | Read-only plans avoided hooks and launchers. A simulated bridge network blocked startup. Live isolated clients saw loopback only. Full end-to-end isolation review remains pending. | test_runtime.py, test_lifecycle.py, BENCHMARK.md |
| WCQ-08 | INCOMPLETE | The measured plan fixture passed the three-second target. Child and lock limits were exercised. Reference hardware and complete four-cell timings remain pending. | BENCHMARK.md, test_plan.py, test_faults.py |

## Trace and release procedure

In the local network-disabled trace image with the source mounted read-only, run the following with Python bytecode writes disabled. The trace is ephemeral. Retain counts, avoid publishing raw subprocess data and review Unix socket activity separately if the fixture changes.

```sh
strace -f -qq -e trace=network -o /tmp/net python -m unittest discover -q
wc -l /tmp/net
grep -E 'AF_INET|htons' /tmp/net
```

The last command should return 1 with no matches. This covers the CLI fixture and its descendants. A local Docker daemon is an independent process.

Before release, stage reviewed PostgreSQL, Redis, worker and web launchers, run both workflows on the target Linux host, complete the incomplete checks above, review licensing and obtain independent sign-off. The example profile and template recipe are installation aids. The template does not supply application binaries. Preserve user data whenever manual reconciliation is necessary.
