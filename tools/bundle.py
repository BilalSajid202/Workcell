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
from integration.recipe import recipe

RELEASE = ROOT / "release"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8", newline="\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def archive(path, files):
    path.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(path, "w") as output:
        for key, data in sorted(files.items()):
            info = zipfile.ZipInfo(key)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            output.writestr(info, data)


def build():
    dist = f"workcell-{version}.dist-info"
    modules = ("__init__", "__main__", "cleanup", "cli", "lifecycle", "local", "registry",
               "resources", "result", "runtime")
    files = {f"workcell/{name}.py": (ROOT / "workcell" / (name + ".py")).read_bytes().replace(b"\r\n", b"\n")
             for name in modules}
    files[dist + "/METADATA"] = (
        "Metadata-Version: 2.4\nName: workcell\nVersion: " + version +
        "\nLicense-Expression: MIT\nLicense-File: LICENSE" +
        "\nRequires-Python: >=3.11,<3.15\nSummary: Offline Linux development cells\n\n"
    ).encode()
    files[dist + "/WHEEL"] = b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    files[dist + "/entry_points.txt"] = b"[console_scripts]\nworkcell = workcell.cli:main\n"
    files[dist + "/NOTICE"] = (RELEASE / "NOTICE.md").read_bytes()
    files[dist + "/licenses/LICENSE"] = (ROOT / "LICENSE").read_bytes()
    rows = []
    for key, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        rows.append(f"{key},sha256={digest},{len(data)}\n")
    files[dist + "/RECORD"] = ("".join(rows) + dist + "/RECORD,,\n").encode()
    wheel = ROOT / "wheelhouse" / f"workcell-{version}-py3-none-any.whl"
    archive(wheel, files)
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
    backend = (ROOT / "integration/backend.id").read_text(encoding="ascii").strip()
    write(RELEASE / "examples/recipes/backend-v1.json", json.dumps(recipe(backend), indent=2) + "\n")
    write(RELEASE / "catalog.json", json.dumps({k: dict(disposition=d, explanation=e, check=c)
          for k, (d, e, c) in CATALOG.items()}, sort_keys=True, indent=2) + "\n")
    # An explicit inventory prevents local test data from entering release media.
    media = [build(), ROOT / "README.md", ROOT / "Workcell-SRS.md", ROOT / "LICENSE"]
    media += [ROOT / "tools" / name for name in ("adapter_check.py", "host_check.py")]
    media += [ROOT / "integration" / name for name in (
        ".dockerignore", "backend.id", "Dockerfile", "README.md", "SHA256SUMS",
        "e2e.py", "recipe.py", "service.py", "smoke.py", "trace.py", "verify.py", "runtime_fs.py", "LICENSE")]
    media += [RELEASE / name for name in (
        "ACCEPTANCE.md", "BENCHMARK.md", "NOTICE.md", "INSTALL.md", "catalog.json", "requirements.lock",
        "examples/profiles/backend.json", "examples/recipes/backend-v1.json",
        ".agents/skills/inspect-workcell/SKILL.md", ".agents/skills/inspect-workcell/agents/openai.yaml",
        ".claude/skills/inspect-workcell/SKILL.md")]
    inventory = RELEASE / "SHA256SUMS"
    files = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in media}
    write(inventory, "".join(f"{sha(files[name])}  {name}\n" for name in sorted(files)))
    files["release/SHA256SUMS"] = inventory.read_bytes()
    bundle = ROOT / "bundle" / f"workcell-{version}-offline.zip"
    archive(bundle, files)
    write(bundle.parent / "SHA256SUMS", f"{sha(bundle.read_bytes())}  {bundle.name}\n")


if __name__ == "__main__":
    main()
