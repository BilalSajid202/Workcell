"""Deterministic, standard-library-only build. Run from the checkout root."""
import base64
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workcell import __version__ as version
from workcell.result import CATALOG

RELEASE = ROOT / "release"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8", newline="\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build():
    dist = f"workcell-{version}.dist-info"
    files = {p.relative_to(ROOT).as_posix(): p.read_bytes().replace(b"\r\n", b"\n")
             for p in sorted((ROOT / "workcell").glob("*.py"))}
    files[dist + "/METADATA"] = (
        "Metadata-Version: 2.1\nName: workcell\nVersion: " + version +
        "\nRequires-Python: >=3.11,<3.15\nSummary: Offline Linux development cells\n\n"
    ).encode()
    files[dist + "/WHEEL"] = b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    files[dist + "/entry_points.txt"] = b"[console_scripts]\nworkcell = workcell.cli:main\n"
    files[dist + "/NOTICE"] = (RELEASE / "NOTICE.md").read_bytes()
    rows = []
    for key, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        rows.append(f"{key},sha256={digest},{len(data)}\n")
    files[dist + "/RECORD"] = ("".join(rows) + dist + "/RECORD,,\n").encode()
    wheel = ROOT / "wheelhouse" / f"workcell-{version}-py3-none-any.whl"
    wheel.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(wheel, "w") as archive:
        for key, data in sorted(files.items()):
            info = zipfile.ZipInfo(key)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    write(RELEASE / "requirements.lock", f"workcell=={version} --hash=sha256:{sha(wheel.read_bytes())}\n")
    return wheel


def main():
    srs = (ROOT / "Workcell-SRS.md").read_text(encoding="utf8")
    for host, block in zip((".claude", ".agents"), srs.split("```markdown\n")[1:], strict=True):
        write(RELEASE / host / "skills/inspect-workcell/SKILL.md", block.split("```")[0])
    write(RELEASE / ".agents/skills/inspect-workcell/agents/openai.yaml",
          srs.split("```yaml\n")[1].split("```")[0])
    example = json.loads(srs.split("```json\n")[1].split("```")[0])
    write(RELEASE / "examples/profiles/backend.json", json.dumps(example, indent=2) + "\n")
    recipe = {}
    for i, service in enumerate(example["services"], 1):
        recipe[service] = dict(image="sha256:" + str(i) * 64, command=["/opt/cell/start", service],
                               health=["/opt/cell/health", service], memory_mb=512)
    recipe["worker"]["idle"] = ["/opt/cell/drain"]
    write(RELEASE / "examples/recipes/backend-v1.json", json.dumps(recipe, indent=2) + "\n")
    write(RELEASE / "catalog.json", json.dumps({k: dict(disposition=d, explanation=e, check=c)
          for k, (d, e, c) in CATALOG.items()}, sort_keys=True, indent=2) + "\n")
    media = [build(), ROOT / "README.md", ROOT / "Workcell-SRS.md"]
    inventory = RELEASE / "SHA256SUMS"
    media += [p for p in RELEASE.rglob("*") if p.is_file() and p != inventory]
    write(inventory, "".join(f"{sha(p.read_bytes())}  {p.relative_to(ROOT).as_posix()}\n"
                             for p in sorted(media)))


if __name__ == "__main__":
    main()
