"""Assemble an allowlisted Debian amd64 service root during the offline build."""
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path("/service-root")


def command(*args):
    return subprocess.check_output(args, text=True, timeout=60)


def copy(src, dest=None):
    src = Path(src)
    target = ROOT / (dest or src).relative_to("/")
    target.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, target, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", "site-packages", "ensurepip", "idlelib", "tkinter",
            "psycopg_binary*", "direct_url.json", "test", "tests", "_tkinter*",
            "readline*.so", "_curses*.so", "_test*.so", "_dbm*.so", "_gdbm*.so"))
    else:
        shutil.copy2(src, target)


def libraries():
    candidates = ["/usr/local/bin/python", "/usr/bin/redis-server", "/bin/sh", "/usr/bin/locale",
                  "/sbin/ldconfig", "/usr/lib/x86_64-linux-gnu/libpq.so.5"]
    pg = "/usr/lib/postgresql/15/"
    candidates += [pg + part for part in ("bin/postgres", "bin/initdb", "bin/pg_ctl",
                                          "lib/plpgsql.so", "lib/dict_snowball.so")]
    for name in candidates:
        copy(name)
    extensions = list(ROOT.rglob("*.so"))
    binaries = [p for p in candidates if p != "/sbin/ldconfig"]
    binaries += ["/" + str(p.relative_to(ROOT)) for p in extensions]
    deps = set()
    for line in command("ldd", *binaries).splitlines():
        if "not found" in line:
            raise RuntimeError(line)
        match = re.search(r"(/[^ ]+) \(0x", line)
        if match:
            deps.add(match.group(1))
    for src in sorted(deps):
        if not (ROOT / src[1:]).exists():
            copy(src)
    command("/sbin/ldconfig", "-r", str(ROOT))


def main():
    ROOT.mkdir()
    for path in ("/opt/cell", "/usr/local/lib/python3.12", "/usr/share/postgresql/15",
                 "/usr/share/zoneinfo", "/usr/share/common-licenses", "/etc/nsswitch.conf"):
        copy(path)
    libraries()
    for path in ("tmp", "data", "build", "workspace", "var/lib/postgresql/data", "run/workcell"):
        (ROOT / path).mkdir(parents=True, exist_ok=True)
    (ROOT / "tmp").chmod(0o1777)
    (ROOT / "etc/passwd").write_text("dev:x:1000:1000:Workcell:/tmp:/bin/sh\n")
    (ROOT / "etc/group").write_text("dev:x:1000:\n")
    (ROOT / "etc/localtime").symlink_to("/usr/share/zoneinfo/UTC")
    sources = {}
    # Match the packaged files against Debian's installed-file lists, including
    # merged-/usr aliases. The Redis packages were extracted with dpkg-deb.
    def canonical(path):
        return path.removeprefix("/usr") if path.startswith(("/usr/lib/", "/usr/bin/", "/usr/sbin/")) else path

    used = {canonical("/" + str(p.relative_to(ROOT))) for p in ROOT.rglob("*") if p.is_file()}
    used.update(["/bin/dash", "/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2"])
    packages = set()
    for listing in Path("/var/lib/dpkg/info").glob("*.list"):
        if any(canonical(p) in used for p in listing.read_text().splitlines()):
            packages.add(listing.stem.split(":")[0])
    fields = "\t".join("$" + "{" + key + "}" for key in ("Package", "source:Package", "source:Version"))
    for row in command("dpkg-query", "-W", "-f=" + fields + "\n").splitlines():
        name, source, version = row.split("\t")
        if name in packages:
            sources[name] = [source, version]
    for deb in Path("/packages/debs").glob("*.deb"):
        name = command("dpkg-deb", "-f", deb, "Package").strip()
        source = command("dpkg-deb", "-f", deb, "Source").strip() or name
        sources[name] = [source.split()[0], command("dpkg-deb", "-f", deb, "Version").strip()]
    for name in sources:
        notice = Path("/usr/share/doc") / name / "copyright"
        if notice.is_file():
            copy(notice)
    doc = ROOT / "usr/share/doc/workcell"
    doc.mkdir()
    (doc / "base-packages.json").write_text(json.dumps(sources, sort_keys=True, indent=2) + "\n")
    copy("/LICENSE", Path("/usr/share/doc/workcell/LICENSE"))


if __name__ == "__main__":
    main()
