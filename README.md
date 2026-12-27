# Workcell

[MIT License](LICENSE) · [Offline bundle](bundle/workcell-1.0.0-offline.zip) · [Bundle checksum](bundle/SHA256SUMS)

Download the [GitHub prerelease](https://github.com/BilalSajid202/Workcell/releases/tag/v1.0.0-rc.1) for the separate Linux backend image, library sources and combined checksums. Follow [INSTALL.md](release/INSTALL.md) to verify, load and exercise the complete stack.

Workcell creates local development cells from a pinned Git commit. Each cell gets a detached worktree, private service storage and one loopback-only Docker network namespace. The [SRS](Workcell-SRS.md) defines the acceptance criteria. This is a release candidate pending verification on a prepared Linux workstation.

## Prepare the host

Use a single-user Linux x86-64 workstation with CPython 3.11–3.14, pip, Git, a local Docker Engine at /var/run/docker.sock, the Docker CLI, and /dev/shm. Use a trusted non-root account with access to the daemon. Keep the default local daemon configuration with no remote contexts, plugins, automatic restarts or user namespace remapping. Use local filesystems supporting flock and atomic rename. Keep the repository, XDG configuration and XDG state outside one another. Run from the primary checkout root. The repository configuration, recipe, images and operator account must be trusted. Workcell does not defend against malicious code or simultaneous manual changes by the same user.

Verify the archive against a trusted copy of the bundle checksum, then extract it into an empty directory. Check the inventory against a separately trusted copy. In a new virtual environment, from the media root, run

```sh
sha256sum -c release/SHA256SUMS
python -m pip --isolated install --no-index --find-links ./wheelhouse --require-hashes -r ./release/requirements.lock
workcell --version
workcell --help
```

Keep the previous environment and a consistent backup of state, worktrees, Git metadata and volumes for rollback. Upgrade in a separate environment. The CLI refuses unknown registry schemas. See [notices](release/NOTICE.md).

## Stage a recipe

Copy the examples under [release/examples](release/examples) into an owner-controlled `$XDG_CONFIG_HOME/workcell` (default `~/.config/workcell`) without replacing existing files. The backend recipe pins the tested [Redis, Celery, PostgreSQL and HTTP reference image](integration/README.md). Stage that image locally or generate a recipe for your own reviewed build using its full local SHA-256 image ID. No service image or project dependency is bundled. Run the exact scripts inside those images under the host numeric UID and GID. Use executable argument arrays, no shell syntax. Each memory limit is in MiB and the sum may not exceed 2048. Use a new recipe name for changes.

| Input | Contract |
| --- | --- |
| command | Foreground launcher on a read-only image with /tmp writable. Bind only loopback. Never publish ports or mount the daemon socket. |
| health | Local probe returning zero only when ready. Each service has 30 seconds. Bound the probe internally too. |
| idle | Worker drain command that stops taking new jobs and returns zero only when idle. Maintain a .workcell-active file at the root of any busy volume until all jobs finish. |
| storage | PostgreSQL uses /var/lib/postgresql/data. Redis, worker and web use separate /data mounts. Web and worker share /workspace and /build within the cell. Avoid additional image VOLUME declarations. |
| credentials | Read WORKCELL_POSTGRES_FILE and WORKCELL_REDIS_FILE under /run/workcell. Use WORKCELL_DATABASE and WORKCELL_QUEUE for the database and queue. Do not log credentials. Provision initial credentials in the reviewed launchers. |

The first selected service in postgres, redis, worker, web order owns the network namespace. Worker requires Redis. Run clients inside that namespace through the trusted runner. Never depend on access from the host network.

## Review and operate

```sh
workcell plan --profile backend --name feature-a
workcell plan --profile backend --name feature-a --format json --summary-only
workcell create --profile backend --name feature-a
workcell status --name feature-a
workcell doctor --name feature-a
workcell stop --name feature-a
workcell start --name feature-a
workcell stop --name feature-a
workcell destroy --name feature-a --preview
workcell destroy --name feature-a --confirm PREVIEW_ID
```

Back up persistent data before confirming destruction. Substitute the returned 32-character confirmation within five minutes. Check paths, handles, registered state, observed state and last startup health separately. Status and doctor never invoke health scripts. Expired cells remain available for review. Accept only exit 0 for the exact operation requested. See the [finding catalog](release/catalog.json) and SRS for codes and coverage. A successful plan only covers preflight.

## Recover

1. Stop editing the affected cell. Keep a private backup of `$XDG_STATE_HOME/workcell` (default `~/.local/state/workcell`), its primary Git directory and any persistent data. Never publish the registry or secrets. Run doctor and compare the journal intent, immutable ID, local Docker labels, bind paths and Git worktree metadata. Use the cell ID to locate its directory under the state root.
2. Retry start for an intact failed cell with stopped containers. For an interrupted create, use stop after validating retained handles. For an interrupted removal, request a new preview. A path or container created before its acknowledgement requires manual review. Never delete by name alone or force worktree cleanup. Save ignored files and reference detached commits on a branch before retrying. Resolve shared mounts and active jobs first.
3. Secrets reside in /dev/shm/workcell-ID and survive service stop. A host reboot can erase them. If credentials or ownership evidence are lost, keep the volumes offline and use the operator's database recovery procedure. Restore a consistent trusted backup or reprovision a new cell and import verified data. Avoid editing registry checksums or guessing resource ownership.

## Optional skills and verification

Copy the hidden directories from release/.claude/skills/inspect-workcell or release/.agents/skills/inspect-workcell into the corresponding trusted repository skill location only when absent. Invoke explicitly with /inspect-workcell or $inspect-workcell. Use the CLI directly unless the host is independently verified offline. Neither adapter needs installation for CLI operation.

The release check uses real host binaries and a scripted loopback endpoint. It tests skill selection, exact arguments, the CLI response and refusal when approval is missing. It performs no inference. Never enable networking or import account credentials to run it. The tested Codex process disables plugins because default plugin discovery attempted DNS. Claude Code receives a one-run allowance for the exact plan only in the approved test cases. No persistent agent settings are changed.

To reproduce, use a disposable Linux container with only loopback, no Docker socket, Git, strace, Python 3.12, both staged agent binaries, an empty home and a writable /home/dev/codex. Put the virtual environment's bin directory on PATH. In a one-commit test repository copy both packaged skill directories and stage the example configuration under ~/.config/workcell. Run these commands with MEDIA set to the absolute directory of the extracted bundle.

```sh
set -e
for host in claude codex; do
  python "$MEDIA/tools/host_check.py" "$host" real
  python "$MEDIA/tools/host_check.py" "$host" cache
done
python "$MEDIA/tools/host_check.py" claude deny
```

The real case expects WC_RUNNER because the fixture lacks the daemon socket. The cache case substitutes the preflight Docker inspection only. The deny case expects zero CLI invocations. Host tests are separate from the service launcher and never run in a cell.

Run `python -m unittest discover -v` on Linux. Build deterministic media with `python tools/bundle.py`. Unit tests use disposable Git repositories and controlled runner fixtures. The [live acceptance harness](integration/README.md) exercises the installed wheel with real services. See the [acceptance record](release/ACCEPTANCE.md) and [benchmark](release/BENCHMARK.md) for the measured scope.
