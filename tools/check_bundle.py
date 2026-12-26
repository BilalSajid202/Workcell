"""Check a release ZIP without extracting or executing its contents."""
import base64
import csv
from email.parser import BytesParser
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inventory(archive):
    names = archive.namelist()
    require(len(names) == len(set(names)), "Duplicate archive member")
    for name in names:
        path = PurePosixPath(name)
        require(not path.is_absolute() and ".." not in path.parts and "\\" not in name
                and ":" not in name and path.as_posix() == name, "Unsafe archive path")
        require(archive.getinfo(name).external_attr >> 16 == 0o100644, "Unexpected file type")
    return set(names)


def verify(root):
    checksum, name = (root / "bundle/SHA256SUMS").read_text().strip().split("  ")
    require(Path(name).name == name and name.startswith("workcell-"), "Invalid archive name")
    data = (root / "bundle" / name).read_bytes()
    require(sha256(data).hexdigest() == checksum, "Archive checksum mismatch")
    with ZipFile(BytesIO(data)) as media:
        names = inventory(media)
        manifest = "release/SHA256SUMS"
        listed = media.read(manifest).decode().splitlines()
        require(len(names) == len(listed) + 1, "Unexpected inventory size")
        require(set(listed) == {sha256(media.read(key)).hexdigest() + "  " + key
                                for key in names - {manifest}}, "Media checksum mismatch")
        for key in names:
            require(media.read(key) == (root / key).read_bytes(), "Stale media member " + key)
        wheel, = [key for key in names if key.endswith(".whl")]
        package = media.read(wheel)
        license_text = media.read("LICENSE")
        lock = media.read("release/requirements.lock").decode()
    with ZipFile(BytesIO(package)) as archive:
        members = inventory(archive)
        record, = [key for key in members if key.endswith(".dist-info/RECORD")]
        prefix = record.removesuffix("RECORD")
        rows = list(csv.reader(StringIO(archive.read(record).decode())))
        require(len(rows) == len(members) and {row[0] for row in rows} == members, "Incomplete RECORD")
        for key, digest, length in rows:
            if key == record:
                require(not digest and not length, "RECORD must omit its own hash")
                continue
            payload = archive.read(key)
            expected = base64.urlsafe_b64encode(sha256(payload).digest()).rstrip(b"=").decode()
            require(digest == "sha256=" + expected and int(length) == len(payload), "Wheel hash mismatch")
        metadata = BytesParser().parsebytes(archive.read(prefix + "METADATA"))
        version = metadata["Version"]
        require(metadata["License-Expression"] == "MIT" and metadata["License-File"] == "LICENSE"
                and archive.read(prefix + "licenses/LICENSE") == license_text, "MIT license mismatch")
        require(lock == f"workcell=={version} --hash=sha256:{sha256(package).hexdigest()}\n",
                "Incorrect lock file")
        require(not metadata.get_all("Requires-Dist"), "Unexpected third-party dependency")
    print(f"PASS {name} with {len(names)} files and {len(members)} wheel records")


if __name__ == "__main__":
    verify(Path(__file__).resolve().parents[1])
