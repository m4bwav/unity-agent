"""Build directory/: the Markdown/JSON-only copy of unity-agent submitted to the Claude directory.

The directory accepts only Markdown, text, JSON, YAML and raster images from
non-Verified organizations, so the PowerShell scripts, the C# helper and the
tests stay in the full repository. Run: python dev/build_directory.py
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "directory"
ALLOWED = {".md", ".txt", ".json", ".yaml", ".yml", ".png", ".jpg", ".jpeg", ".gif", ".webp"}
SKIP_NAMES = {"agents.md", "claude.md", "claude.local.md"}

NOTE = """# unity-agent (directory edition)

Skills and their references only. The PowerShell scripts
(`unity_probe.ps1`, `unity_headless.ps1`), the `PackageInstaller.cs` helper and
the tests live in the full repository: https://github.com/m4bwav/unity-agent.
Where a skill names one of those files, clone that repository and run it from
there; the guidance itself works as is.

"""


def copy_tree(src: Path, dst: Path) -> int:
    n = 0
    for f in src.rglob("*"):
        if not f.is_file() or f.suffix.lower() not in ALLOWED or f.name.lower() in SKIP_NAMES:
            continue
        if f.read_bytes()[:2] == b"#!":
            raise SystemExit(f"shebang file not allowed: {f}")
        if f.stat().st_size > 250_000:
            raise SystemExit(f"too big for the directory: {f}")
        t = dst / f.relative_to(src)
        t.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, t)
        n += 1
    return n


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / ".claude-plugin").mkdir(parents=True)
    n = copy_tree(ROOT / "skills", OUT / "skills")
    meta = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    meta["description"] = (
        "Evergreen skills for driving Unity with AI coding agents: the official Unity CLI and Pipeline "
        "package, headless batchmode and compile checks, MCP bridge selection, agent-safe Unity workflow "
        "rules, and UPM package management. The probe and headless PowerShell scripts are in the GitHub repository."
    )
    (OUT / ".claude-plugin/plugin.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    shutil.copy2(ROOT / ".claude-plugin/icon.png", OUT / ".claude-plugin/icon.png")
    shutil.copy2(ROOT / "LICENSE", OUT / "LICENSE")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    readme = readme.replace("(AGENTS.md)", "(https://github.com/m4bwav/unity-agent/blob/master/AGENTS.md)")
    (OUT / "README.md").write_text(NOTE + readme, encoding="utf-8")
    total = sum(1 for p in OUT.rglob("*") if p.is_file())
    if total > 512:
        raise SystemExit(f"{total} files, over the 512 limit")
    print(f"directory/: {total} files ({n} from skills)")


if __name__ == "__main__":
    main()
