# Install Workcell 1.0.0 RC 1 offline

This GitHub prerelease targets a trusted, single-user Linux x86-64 workstation. The CLI reports 1.0.0. The reference services run as UID 1000, GID 1000. Prepare a matching non-root account, Python 3.11–3.14 with venv and pip, Git, a local Docker Engine and CLI, and access to /var/run/docker.sock and /dev/shm. Keep the repository, configuration and state on separate local paths. Docker Desktop on Windows needs a separate Linux launcher. Run the following in Bash on the prepared Linux host.

## 1. Check the media

Transfer the following assets from the same GitHub release into a new directory. Keep the file names unchanged. The source archive contains library source distributions and is not required at runtime. Download it for the full checksum command below.

- workcell-1.0.0-offline.zip
- workcell-backend-1.0.0-rc.1-linux-amd64.tar.gz
- workcell-library-sources-1.0.0-rc.1.zip
- INSTALL.md
- SHA256SUMS

Check SHA256SUMS against a separately trusted copy. Start in the download directory with networking disabled. Use a new directory and virtual environment for this candidate.

```bash
set -eu
sha256sum -c SHA256SUMS
test "$(uname -sm)" = "Linux x86_64"
test "$(id -u):$(id -g)" = "1000:1000"
mkdir workcell-rc1
python3 -m zipfile -e workcell-1.0.0-offline.zip workcell-rc1
cd workcell-rc1
sha256sum -c release/SHA256SUMS
```

## 2. Load the pinned Linux image and install the CLI

The archive has a versioned local tag. Preserve any existing image with that tag before loading. Do not run a pull or build on the disconnected host.

```bash
docker image load --input ../workcell-backend-1.0.0-rc.1-linux-amd64.tar.gz
test "$(docker image inspect --format '{{.Id}}' workcell-backend:1.0.0-rc.1)" = "$(cat integration/backend.id)"
python3 -m venv .venv
source .venv/bin/activate
python -m pip --isolated install --no-index --find-links ./wheelhouse --require-hashes -r ./release/requirements.lock
workcell --version
workcell --help
```

## 3. Stage a new profile

The example uses a private PostgreSQL database, Redis, Celery worker and HTTP service in each cell. It demonstrates job delivery. Supply a separate reviewed application recipe to run your own application.

```bash
cfg="${XDG_CONFIG_HOME:-$HOME/.config}/workcell"
test ! -e "$cfg/profiles/backend.json"
test ! -e "$cfg/recipes/backend-v1.json"
umask 077
mkdir -p "$cfg/profiles" "$cfg/recipes"
cp -n release/examples/profiles/backend.json "$cfg/profiles/"
cp -n release/examples/recipes/backend-v1.json "$cfg/recipes/"
```

If either file exists, stop and compare the existing configuration. Do not overwrite it. Use a new profile and recipe name for a changed specification.

## 4. Exercise a disposable cell

Create a new local Git fixture. Plan first and proceed only if the requested operation exits 0. The reference service has no published host port. The test client below runs within the cell.

```bash
fixture="$(mktemp -d)"
cd "$fixture"
git init -q
printf 'original\n' > source
git add source
git -c user.name=Fixture -c user.email=fixture@example.invalid commit -qm fixture
workcell plan --profile backend --name feature-a
workcell create --profile backend --name feature-a
workcell doctor --name feature-a
web="$(workcell status --name feature-a --format json | python -c 'import json,sys; print(json.load(sys.stdin)["scope"]["containers"]["web"])')"
docker exec -i "$web" python - <<'PY'
from http.client import HTTPConnection
import json, time
def call(method):
    client = HTTPConnection("127.0.0.1", 8080, timeout=5)
    client.request(method, "/jobs", "123" if method == "POST" else None)
    response = client.getresponse()
    assert response.status == (202 if method == "POST" else 200)
    return response.read()
call("POST")
for attempt in range(50):
    if any(row[0] == 123 for row in json.loads(call("GET"))):
        print("PASS - job 123 stored")
        break
    time.sleep(0.2)
else:
    raise SystemExit("Job did not arrive")
PY
workcell stop --name feature-a
workcell start --name feature-a
workcell doctor --name feature-a
workcell stop --name feature-a
workcell destroy --name feature-a --preview
```

Review the immutable identity and resources, then run `workcell destroy --name feature-a --confirm PREVIEW_ID` with the returned token within five minutes. This deletes the test data. Never confirm destruction of an unfamiliar cell. Follow README.md for recovery and the optional explicit skills. The acceptance report and benchmark record in release/ describe the remaining certification gates.
