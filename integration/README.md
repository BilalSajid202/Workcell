# PostgreSQL, Redis, Celery and web reference stack

This optional backend demonstrates the complete data path with real services. The CLI stays dependency-free. Workcell never builds or pulls images. Each of the four containers runs a different entry point from one reviewed image. The image uses a local TCP namespace, no external services, SCRAM authentication for PostgreSQL and an authenticated, append-only Redis store.

## Stage the image

For normal use, follow [the offline installation guide](../release/INSTALL.md). The [sample recipe](../release/examples/recipes/backend-v1.json) pins the release image by [full ID](backend.id). The runtime-only image and library source distribution are separate GitHub release assets. The scratch image excludes the build environments, package cache and Docker client. The trace helper runs in a separately prepared tracing environment.

To reproduce the image, stage these inputs on a separate preparation machine.

- Provide a local Debian 12 Linux x86-64 base with CPython 3.12 at /usr/local/bin/python, pip, PostgreSQL 15 server binaries under /usr/lib/postgresql/15/bin, and a user with UID and GID 1000. The test base also contained Git and strace. It was locally tagged deployproof-dev:3.12 with ID `sha256:f593324dfa50813394cc32c937be541dbf1150d7407ca70122e85ec8225cb911`. Use a reviewed equivalent via the BASE build argument if necessary.
- Stage exactly the Debian packages and Python wheels in [SHA256SUMS](SHA256SUMS) under integration/.stage, preserving the listed relative paths. Use an empty staging directory and verify the manifest against a trusted copy. Obtain packages from approved local media. The Docker CLI package is used only for the optional Linux test controller.
- Keep normal operator credentials, repository contents and runtime state outside the build context. Build offline from the repository root.

```sh
(cd integration/.stage && sha256sum -c ../SHA256SUMS)
docker build --pull=false --network=none --target backend -t workcell-backend:candidate integration
export BACKEND="$(docker image inspect --format '{{.Id}}' workcell-backend:candidate)"
python integration/recipe.py "$BACKEND"
```

Different builds can have different IDs. Review the generated recipe and stage it in a new trusted profile directory. Run this example as UID and GID 1000. Other accounts require adapting the runtime user in runtime_fs.py and the Dockerfile for initdb. The image launchers require all four services for the web example. Do not add project-specific libraries to the CLI wheel.

## Behavior and recovery

Inside the web container, POST an unsigned integer of up to nine digits to `http://127.0.0.1:8080/jobs`. GET the same path for the sorted marker and queue pairs. The sample limits requests to a single integer and is for development fixtures. The site has no host port. The worker uses the per-cell queue, acknowledges late and records unique markers transactionally. The producer atomically registers outstanding tasks before publishing. Drain refuses pending work and closes admission before a successful stop. The worker opens admission again on startup.

An ambiguous publish or failed task leaves a pending ID and blocks automatic destruction. Check worker status and reconcile the task against the database and broker before manual recovery. Preserve the data and the corresponding credential files. An operator must review a lost worker or missing secret. A clean stop retains database files, Redis AOF, the checkout and credentials. Recreating the cell generates a new ID and credentials.

## Run the acceptance checks

Use a dedicated local Linux test account with the installed Workcell wheel in an active virtual environment, an empty registry, a trusted Docker daemon and the staged BACKEND image ID. Run only against disposable resources. From the repository root, create an isolated one-file Git fixture using the following commands. They require the shell to stop on failure.

```sh
set -eu
src="$PWD"
test -n "$BACKEND"
scratch="$(mktemp -d)"
export XDG_CONFIG_HOME="$scratch/config" XDG_STATE_HOME="$scratch/state"
mkdir -p "$scratch/repo" "$XDG_CONFIG_HOME/workcell/profiles" "$XDG_CONFIG_HOME/workcell/recipes"
cp release/examples/profiles/backend.json "$XDG_CONFIG_HOME/workcell/profiles/"
python integration/recipe.py "$BACKEND" > "$XDG_CONFIG_HOME/workcell/recipes/backend-v1.json"
cd "$scratch/repo"
git init -q
printf 'original\n' > source
git add source
git -c user.name=Workcell -c user.email=fixture@example.invalid commit -qm fixture
python "$src/integration/e2e.py" --disposable
python "$src/integration/verify.py" plans four four delayed recover
```

The first run creates four concurrent cells, submits a held task, tests refusal, checks every namespace, validates storage and performs a rebuild. The second records 30 plan timings after five warmups, repeats four-cell startup twice, delays Redis beyond the health budget and interrupts real removals at every journal boundary. Failed assertions preserve the fixture for review. Inspect doctor and use fresh previews before cleanup. The helper trace.py takes an executable and its arguments and reports destination counts using strace. It suppresses payloads and removes its temporary trace.

The Windows development host ran these Linux checks from a separate trusted Docker controller built with the launcher target. Only the controller used the daemon socket. It ran without a network under UID 1000. Mount a dedicated 0700 tmpfs volume at its own absolute daemon path for XDG_RUNTIME_DIR. Use a separate 0700 local volume mounted at its own absolute daemon path for XDG_STATE_HOME. The latter holds the registry, worktrees and service data. The shared-mount check recognizes only the kernel-identified controller's matching private parent volumes. Other consumers still block deletion and resume. Keep the controller alive until all cells are removed because its temporary credential volume disappears on exit. Prefer a native Linux host for persistent use.
