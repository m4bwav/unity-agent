"""Build directory/, the Markdown and JSON copy of unity-agent for a plugin directory that takes no scripts.

Run: python dev/build_directory.py           rebuild it
     python dev/build_directory.py --check   name each file of it that is behind

directory_copy.py does the work. Here is what this repository sets for itself.
"""
import sys

from directory_copy import Copy

NOTE = """# unity-agent (directory edition)

Skills and their references only. The PowerShell scripts
(`unity_probe.ps1`, `unity_headless.ps1`), the `PackageInstaller.cs` helper and
the tests live in the full repository: https://github.com/m4bwav/unity-agent.
Where a skill names one of those files, clone that repository and run it from
there; the guidance itself works as is.

"""
DESCRIPTION = (
    "Evergreen skills for driving Unity with AI coding agents: the official Unity CLI and Pipeline package, "
    "headless batchmode and compile checks, MCP bridge selection, agent-safe Unity workflow rules, and UPM "
    "package management. The probe and headless PowerShell scripts are in the GitHub repository."
)

if __name__ == "__main__":
    sys.exit(Copy(NOTE, DESCRIPTION, branch="master").main(sys.argv[1:]))
