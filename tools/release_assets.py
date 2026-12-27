"""Offline packaging checks for the separately staged GitHub release assets."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import tarfile
import zipfile

from check_bundle import require, verify

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / ".stage"
OUT = STAGE / "rc"
IMAGE = OUT / "workcell-backend-1.0.0-rc.1-linux-amd64.tar.gz"
SOURCES = OUT / "workcell-library-sources-1.0.0-rc.1.zip"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def audit_image():
    expected = (ROOT / "integration/backend.id").read_text().strip()
    with tarfile.open(IMAGE) as archive:
        def read(key):
            return archive.extractfile(key).read()

        manifest, = json.loads(read("manifest.json"))
        require(manifest["RepoTags"] == ["workcell-backend:1.0.0-rc.1"], "Unexpected image tags")
        config = read(manifest["Config"])
        require("sha256:" + hashlib.sha256(config).hexdigest() == expected, "Image ID mismatch")
        data = json.loads(config)
        require(data["architecture"] == "amd64" and data["os"] == "linux", "Wrong platform")
        cfg = data["config"]
        require(cfg["User"] == "1000" and not cfg.get("Volumes"), "Unexpected runtime configuration")
        require(all(s.split("=")[0] in {"HOME", "PATH", "LANG", "PYTHONDONTWRITEBYTECODE"}
                    for s in cfg["Env"]), "Unexpected image environment")
        members = set()
        for key, diff in zip(manifest["Layers"], data["rootfs"]["diff_ids"], strict=True):
            layer = read(key)
            require("sha256:" + hashlib.sha256(layer).hexdigest() == diff, "Layer hash mismatch")
            with tarfile.open(fileobj=BytesIO(layer)) as fs:
                for m in fs:
                    name = m.name.removeprefix("./")
                    members.add(name)
                    require(not name.startswith(("/", "root/", "home/", "src/", "packages/", "opt/envs/",
                                                 "var/lib/postgresql/data/", "run/workcell/"))
                            and ".." not in name.split("/") and ".git" not in name.split("/")
                            and not name.endswith((".pem", ".key", ".env", "docker.sock", "direct_url.json")),
                            "Unexpected image member " + name)
                    if name in ("opt/cell/service.py", "usr/share/doc/workcell/LICENSE"):
                        target = ROOT / ("integration/service.py" if name.endswith(".py") else "LICENSE")
                        require(fs.extractfile(m).read() == target.read_bytes(), "Changed service or license")
                    if name == "usr/share/doc/workcell/base-packages.json":
                        versions = dict(json.load(fs.extractfile(m)).values())
                        require(versions == json.loads((STAGE / "sources/debian.json").read_bytes()),
                                "Source package versions do not match the image")
        require({"opt/cell/service.py", "usr/share/doc/workcell/LICENSE", "usr/share/doc/workcell/base-packages.json",
                 "usr/local/lib/python3.12/LICENSE.txt", "usr/bin/redis-server",
                 "usr/lib/postgresql/15/bin/postgres"} <= members, "Missing runtime files")
    print("Verified", expected, len(members), "image paths")


def source_bundle():
    base = STAGE / "sources"
    versions = json.loads((base / "debian.json").read_bytes())
    files = {"debian.json", "psycopg-3.3.11.tar.gz"}
    require(digest(base / "psycopg-3.3.11.tar.gz") ==
            "4def5804265c295cf4ceb25687864f9e1dcb10960d2aa3696f00976e8c4583c4", "Psycopg source")
    for pkg in ("audit glibc libcap-ng libxcrypt libgcrypt20 gmp gnutls28 libgpg-error nettle "
                "libidn2 keyutils libnsl systemd libtasn1-6 libunistring util-linux e2fsprogs").split():
        dsc = base / (pkg + "_" + versions[pkg].split(":")[-1] + ".dsc")
        metadata = dsc.read_text(encoding="utf8")
        require(f"\nVersion: {versions[pkg]}\n" in metadata, "Incorrect source version")
        rows = re.findall(r"^ ([0-9a-f]{64}) +(\d+) +(\S+)$", metadata, flags=re.M)
        require(rows, "Missing Debian digests")
        files.add(dsc.name)
        for checksum, size, name in rows:
            p = base / name
            require(p.name == name and not p.is_symlink() and p.stat().st_size == int(size)
                    and digest(p) == checksum, "Source payload mismatch")
            files.add(name)
    with zipfile.ZipFile(SOURCES, "w") as bundle:
        for name in sorted(files):
            bundle.writestr(zipfile.ZipInfo(name), (base / name).read_bytes())
    print("Verified", len(files), "source archive members")


def main():
    verify(ROOT)
    audit_image()
    source_bundle()
    cli = Path("workcell-1.0.0-offline.zip")
    shutil.copyfile(ROOT / "bundle" / cli, OUT / cli)
    shutil.copyfile(ROOT / "release/INSTALL.md", OUT / "INSTALL.md")
    assets = [OUT / cli, IMAGE, OUT / "INSTALL.md", SOURCES]
    (OUT / "SHA256SUMS").write_text("".join(f"{digest(p)}  {p.name}\n" for p in assets),
                                   encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
