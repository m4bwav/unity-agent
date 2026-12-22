"""Build directory/: the Markdown/JSON-only copy of unity-agent submitted to the Claude directory.

The directory accepts only Markdown, text, JSON, YAML and raster images from
non-Verified organizations, so the PowerShell scripts, the C# helper and the
tests stay in the full repository.

Run: python dev/build_directory.py           rebuild directory/
     python dev/build_directory.py --check   name each file of directory/ that is behind; exit 1 when there is one
"""
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "directory"
ALLOWED = {".md", ".txt", ".json", ".yaml", ".yml", ".png", ".jpg", ".jpeg", ".gif", ".webp"}
SKIP_NAMES = {"agents.md", "claude.md", "claude.local.md"}
GITHUB = "https://github.com/m4bwav/unity-agent/blob/master/"
LINK = re.compile(r"\]\((?![a-z]+:|#)([^)\s#]+)")

NOTE = """# unity-agent (directory edition)

Skills and their references only. The PowerShell scripts
(`unity_probe.ps1`, `unity_headless.ps1`), the `PackageInstaller.cs` helper and
the tests live in the full repository: https://github.com/m4bwav/unity-agent.
Where a skill names one of those files, clone that repository and run it from
there; the guidance itself works as is.

"""


def shipped(f: Path) -> bool:
    return f.suffix.lower() in ALLOWED and f.name.lower() not in SKIP_NAMES


def outside_links(text: str, folder: Path) -> str:
    """Point each link to a file that this copy leaves out (a script, AGENTS.md) at the full repository."""
    def fix(m):
        target = (folder / m[1]).resolve()
        if not target.is_file() or (shipped(target) and (ROOT / "skills") in target.parents):
            return m[0]
        return "](" + GITHUB + target.relative_to(ROOT).as_posix()
    return LINK.sub(fix, text)


def copy_tree(src: Path, dst: Path) -> int:
    n = 0
    for f in src.rglob("*"):
        if not f.is_file() or not shipped(f):
            continue
        if f.read_bytes()[:2] == b"#!":
            raise SystemExit(f"shebang file not allowed: {f}")
        if f.stat().st_size > 250_000:
            raise SystemExit(f"too big for the directory: {f}")
        t = dst / f.relative_to(src)
        t.parent.mkdir(parents=True, exist_ok=True)
        if f.suffix.lower() == ".md":
            t.write_bytes(outside_links(f.read_bytes().decode("utf-8"), f.parent).encode("utf-8"))
        else:
            shutil.copy2(f, t)
        n += 1
    return n


def build(out: Path) -> str:
    (out / ".claude-plugin").mkdir(parents=True)
    n = copy_tree(ROOT / "skills", out / "skills")
    meta = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    meta["description"] = (
        "Evergreen skills for driving Unity with AI coding agents: the official Unity CLI and Pipeline "
        "package, headless batchmode and compile checks, MCP bridge selection, agent-safe Unity workflow "
        "rules, and UPM package management. The probe and headless PowerShell scripts are in the GitHub repository."
    )
    (out / ".claude-plugin/plugin.json").write_bytes((json.dumps(meta, indent=2) + "\n").encode("utf-8"))
    shutil.copy2(ROOT / ".claude-plugin/icon.png", out / ".claude-plugin/icon.png")
    shutil.copy2(ROOT / "LICENSE", out / "LICENSE")
    readme = outside_links((ROOT / "README.md").read_text(encoding="utf-8"), ROOT)
    (out / "README.md").write_bytes((NOTE + readme).encode("utf-8"))
    total = sum(1 for p in out.rglob("*") if p.is_file())
    if total > 512:
        raise SystemExit(f"{total} files, over the 512 limit")
    return f"directory/: {total} files ({n} from skills)"


def contents(folder: Path) -> dict:
    """Every file by its relative path. Line endings are made equal: a checkout on Windows may change them."""
    return {p.relative_to(folder).as_posix(): p.read_bytes().replace(b"\r\n", b"\n") for p in folder.rglob("*") if p.is_file()}


def behind() -> list:
    with tempfile.TemporaryDirectory() as tmp:
        build(Path(tmp) / "directory")
        want, have = contents(Path(tmp) / "directory"), contents(OUT)
    return sorted(f for f in want.keys() | have.keys() if want.get(f) != have.get(f))


def main() -> int:
    if sys.argv[1:] == ["--check"]:
        files = behind()
        for f in files:
            print(f"directory/{f} is behind; run python dev/build_directory.py")
        return 1 if files else 0
    if OUT.exists():
        shutil.rmtree(OUT)
    print(build(OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
