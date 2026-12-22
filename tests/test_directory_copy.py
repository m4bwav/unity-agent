"""dev/directory_copy.py in a small plugin of its own: what is copied, where links point, and when --check complains.
Standard library only. Run: python tests/test_directory_copy.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DEV = Path(__file__).resolve().parent.parent / "dev"
GITHUB = "https://github.com/someone/tool"
FILES = {
    "LICENSE": "MIT",
    ".claude-plugin/icon.png": "an icon",
    ".claude-plugin/plugin.json": json.dumps({"name": "tool", "version": "1.2.0", "description": "long", "repository": GITHUB,
                                              "hooks": "./hooks.json"}),
    "README.md": "[rules](AGENTS.md) [skill](skills/tool/SKILL.md#use) [licence](LICENSE) [folder](scripts) [skills](skills)\n"
                 "![shot](docs/shot.png) [site](https://example.com) [below](#use) [nothing](gone.md) [other](../outside.md)\n",
    "AGENTS.md": "rules",
    "docs/shot.png": "a picture",
    "scripts/run.py": "print()",
    "skills/tool/SKILL.md": "[more](references/more.md) [run it](../../scripts/run.py) [code](templates/a.mjs) [top](../../README.md)\n",
    "skills/tool/references/more.md": "[old](../OLD.md) [notes](../../../kb/a.md)\n",
    "skills/tool/OLD.md": "left out by name",
    "skills/tool/RESEARCH.md": "a note",
    "skills/tool/templates/a.mjs": "export default 1",
    "kb/a.md": "knowledge",
}
BUILDER = '''from directory_copy import Copy
import sys
sys.exit(Copy("# tool (directory edition)\\n\\n", "short", trees=("skills", "kb"), skip=["OLD.md"], branch="master").main(sys.argv[1:]))
'''


class DirectoryCopy(unittest.TestCase):
    def setUp(self):
        around = Path(tempfile.mkdtemp(prefix="directory-copy-"))
        self.addCleanup(shutil.rmtree, around)
        (around / "outside.md").write_text("another project", encoding="utf-8")
        self.root = around / "tool"
        for name, text in FILES.items():
            self.write(name, text)
        self.write("dev/build_directory.py", BUILDER)
        shutil.copyfile(DEV / "directory_copy.py", self.root / "dev/directory_copy.py")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def read(self, name):
        return (self.root / "directory" / name).read_text(encoding="utf-8")

    def run_it(self, *args):
        done = subprocess.run([sys.executable, str(self.root / "dev/build_directory.py"), *args], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True)
        return done.returncode, done.stdout

    def test_what_is_copied(self):
        self.assertEqual(self.run_it()[0], 0)
        copied = {p.relative_to(self.root / "directory").as_posix() for p in (self.root / "directory").rglob("*") if p.is_file()}
        self.assertEqual(copied, {"LICENSE", "README.md", ".claude-plugin/icon.png", ".claude-plugin/plugin.json", "kb/a.md",
                                  "skills/tool/SKILL.md", "skills/tool/RESEARCH.md", "skills/tool/references/more.md"})
        meta = json.loads(self.read(".claude-plugin/plugin.json"))
        self.assertEqual((meta["version"], meta["description"], "hooks" in meta), ("1.2.0", "short", False))

    def test_links_to_what_is_left_out_point_at_the_repository(self):
        self.run_it()
        readme = self.read("README.md")
        self.assertTrue(readme.startswith("# tool (directory edition)\n\n"))
        for link in ("[rules](%s/blob/master/AGENTS.md)" % GITHUB, "[folder](%s/tree/master/scripts)" % GITHUB,
                     "![shot](%s/raw/master/docs/shot.png)" % GITHUB):
            self.assertIn(link, readme)
        self.assertIn("[run it](%s/blob/master/scripts/run.py)" % GITHUB, self.read("skills/tool/SKILL.md"))
        self.assertIn("[code](%s/blob/master/skills/tool/templates/a.mjs)" % GITHUB, self.read("skills/tool/SKILL.md"))
        self.assertIn("[old](%s/blob/master/skills/tool/OLD.md)" % GITHUB, self.read("skills/tool/references/more.md"))

    def test_the_other_links_stay_as_they_are(self):
        self.run_it()
        for link in ("(skills/tool/SKILL.md#use)", "(LICENSE)", "(skills)", "(https://example.com)", "(#use)", "(gone.md)", "(../outside.md)"):
            self.assertIn(link, self.read("README.md"))
        self.assertIn("[more](references/more.md)", self.read("skills/tool/SKILL.md"))
        self.assertIn("[top](../../README.md)", self.read("skills/tool/SKILL.md"))
        self.assertIn("[notes](../../../kb/a.md)", self.read("skills/tool/references/more.md"))

    def test_check_names_what_is_behind(self):
        self.assertEqual(self.run_it("--check")[0], 1)  # never built
        self.run_it()
        self.assertEqual(self.run_it("--check"), (0, ""))
        self.write("skills/tool/RESEARCH.md", "another note")
        code, said = self.run_it("--check")
        self.assertEqual(code, 0)  # a record of the upkeep alone
        self.assertIn("directory/skills/tool/RESEARCH.md is behind", said)
        self.write("skills/tool/references/new.md", "new")
        (self.root / "kb/a.md").unlink()
        code, said = self.run_it("--check")
        self.assertEqual(code, 1)
        self.assertIn("directory/skills/tool/references/new.md is behind", said)
        self.assertIn("directory/kb/a.md is behind", said)
        self.run_it()
        self.assertEqual(self.run_it("--check"), (0, ""))

    def test_line_ends_are_not_a_difference(self):
        self.run_it()
        path = self.root / "directory/README.md"
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.run_it("--check"), (0, ""))

    def test_files_that_the_directory_refuses(self):
        for data, why in (("#!/bin/sh\n", "a script"), (b"caf\xe9", "not UTF-8"), ("a\0b", "NUL byte"), ("x" * 250001, "too big")):
            self.write("skills/tool/bad.md", data)
            code, said = self.run_it()
            self.assertEqual(code, 1, why)
            self.assertIn(why, said)

    def test_more_files_than_the_directory_takes(self):
        for n in range(512):
            self.write("kb/%d.md" % n, "x")
        code, said = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("over the 512 limit", said)

    def test_a_mistyped_option_builds_nothing(self):
        code, said = self.run_it("--chek")
        self.assertEqual((code, (self.root / "directory").exists()), (1, False))
        self.assertIn("usage: ", said)


if __name__ == "__main__":
    unittest.main()
