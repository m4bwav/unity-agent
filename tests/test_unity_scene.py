"""Checks of unity_scene.py that need no Unity: python tests/test_unity_scene.py (standard library, Python 3.9+)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "unity-agent-workflow"
sys.path.insert(0, str(SKILL / "scripts"))
import unity_scene as us  # noqa: E402


def spec(**kw):
    return {"scene": "Assets/Scenes/A.unity", "objects": [{"name": "Floor", "kind": "cube", "size": [1, 1, 1]}], **kw}


def result(**kw):
    base = {k: [] for k in ("errors", "notes", "created", "updated", "removed", "notInSpec", "edits", "instances",
                            "objects", "shots", "problems", "shaders", "putBack", "alsoChanged")}
    return {**base, "route": "batch mode", "unity": "x", "pipeline": "y", "unchanged": 0, "inspected": True, "scene": "", **kw}


class Lint(unittest.TestCase):
    def bad(self, s, text):
        out, _ = us.lint_spec(s)
        self.assertTrue(any(text in p for p in out), f"{text!r} not in {out}")

    def test_good(self):
        self.assertEqual(us.lint_spec(spec()), ([], []))

    def test_reference_example_is_valid(self):
        text = (SKILL / "references" / "scenes.md").read_text(encoding="utf-8")
        blocks = [json.loads(b.split("```")[0]) for b in text.split("```json\n")[1:]]
        self.assertEqual(us.lint_spec(blocks[0])[0], [])
        self.assertEqual(set(blocks[1]), {"folder", "materials", "edits"})

    def test_typo_is_refused(self):
        self.bad(spec(objects=[{"name": "A", "kind": "cube", "postion": [0, 0, 0]}]), "unknown key 'postion'")

    def test_bad_values(self):
        self.bad(spec(objects=[{"name": "A", "position": [0, 0]}]), "three numbers")
        self.bad(spec(objects=[{"name": "A", "kind": "box"}]), "unknown kind")
        self.bad(spec(objects=[{"name": "A", "kind": "cube", "material": "Nope"}]), "not in materials")
        self.bad(spec(objects=[{"name": "A", "kind": "prefab"}]), "needs asset")
        self.bad(spec(objects=[{"name": "A", "kind": "cube", "size": [1, 1, 1], "scale": [1, 1, 1]}]), "not both")
        self.bad(spec(materials=[{"name": "M", "color": "red"}]), "#RRGGBB")
        self.bad(spec(scene="Scenes/A.unity"), "spec.scene")
        self.bad(spec(views=[{"name": "main-camera"}]), "main-camera")

    def test_names(self):
        self.bad(spec(objects=[{"name": "A"}, {"name": "A"}]), "used twice")
        self.bad(spec(objects=[{"name": "Log", "repeat": {"count": 2}}, {"name": "Log 2"}]), "used twice")
        self.assertEqual(us.lint_spec(spec(objects=[{"name": "A"}, {"name": "B"}, {"name": "C", "parent": "A"}, {"name": "C", "parent": "B"}]))[0], [])

    def test_order_is_a_note(self):
        out, warn = us.lint_spec(spec(objects=[{"name": "A", "kind": "cube", "on": "Floor"}]))
        self.assertEqual(out, [])
        self.assertIn("'Floor' is not listed before it", warn[0])


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def test_shots_folder(self):
        for bad in ("Temp/x", "Assets/x"):
            with self.assertRaises(us.Problem):
                us.shots_dir(self.p / bad, self.p)
        for ok in ("Shots", "Assets/Shots~"):
            self.assertTrue(us.shots_dir(self.p / ok, self.p).endswith(ok))

    def test_stale_lock_is_not_an_open_editor(self):
        self.assertFalse(us.is_open(self.p))
        (self.p / "Temp").mkdir()
        (self.p / "Temp" / "UnityLockfile").write_bytes(b"")
        self.assertFalse(us.is_open(self.p))

    def test_install_leaves_nothing(self):
        (self.p / "Assets").mkdir()
        us.install(self.p)
        (self.p / "Assets" / (us.TMP + ".meta")).write_text("x")
        self.assertTrue((self.p / "Assets" / us.TMP / "UnityAgentScene.cs").is_file())
        us.uninstall(self.p)
        self.assertEqual(os.listdir(self.p / "Assets"), [])

    def test_put_back_keeps_the_users_own_edits(self):
        for f, text in (("ProjectSettings/A.asset", "one"), ("ProjectSettings/B.asset", "uncommitted"), ("Assets/Mine.txt", "one")):
            (self.p / f).parent.mkdir(exist_ok=True)
            (self.p / f).write_text(text)
        saved = us.launch_files(self.p)
        (self.p / "ProjectSettings/A.asset").write_text("rewritten by Unity")
        (self.p / "Assets/Mine.txt").write_text("two")
        self.assertEqual(us.put_back(self.p, saved), ["ProjectSettings/A.asset"])
        self.assertEqual((self.p / "ProjectSettings/A.asset").read_text(), "one")
        self.assertEqual((self.p / "ProjectSettings/B.asset").read_text(), "uncommitted")
        self.assertEqual((self.p / "Assets/Mine.txt").read_text(), "two")

    def test_set_refuses_targets_it_cannot_keep(self):
        (self.p / "ProjectSettings").mkdir()
        edits = self.p / "e.json"
        for target in ("ProjectSettings/TimeManager.asset", "Assets/Tri.obj"):
            edits.write_text(json.dumps([{"target": target, "property": "x", "value": 1}]))
            with self.assertRaises(us.Problem) as e:
                us.main(["set", str(edits), "--project", str(self.p)])
            self.assertEqual(e.exception.code, 2)

    def test_shaders_refuses_what_it_would_not_check(self):
        (self.p / "Assets/Shaders").mkdir(parents=True)
        for argv in (["Assets/Gone.shader"], ["C:/x/A.shader"], ["Assets/Shaders", "Assets"], ["Assets/Shaders", "--shots", "Shots"]):
            with self.assertRaises(us.Problem) as e:
                us.main(["shaders", *argv, "--project", str(self.p)])
            self.assertEqual(e.exception.code, 2, argv)

    def test_shaders_request(self):
        (self.p / "Assets/Shaders").mkdir(parents=True)
        real, seen = us.drive, []
        us.drive = lambda project, req, a: seen.append(req) or result(shaders=["Assets/Shaders/A.shader: A, 4 pass(es)"])
        self.addCleanup(setattr, us, "drive", real)
        for path, sent in (("Assets\\Shaders/", "Assets/Shaders"), ("Packages/com.x/A.shader", "Packages/com.x/A.shader")):
            self.assertEqual(us.main(["shaders", path, "--project", str(self.p)]), 0)
            self.assertEqual((seen[-1]["shaders"], seen[-1]["ops"]), (sent, ["shaders"]))

    def test_touches(self):
        res = result(created=["Assets/New/M.mat", "Tent"], scene="Assets/S.unity")
        req = {"outDir": (self.p / "Shots").as_posix()}
        for f in ("Assets/New/M.mat", "Assets/New/M.mat.meta", "Assets/New.meta", "Assets/S.unity", "Shots/a.png"):
            self.assertTrue(us.touches(f, self.p, req, res), f)
        for f in ("Assets/Other.mat", "Assets/Other.meta", "ProjectSettings/A.asset"):
            self.assertFalse(us.touches(f, self.p, req, res), f)

    def test_sheet(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        for d, c in (("a", 10), ("b", 200)):
            (self.p / d).mkdir()
            Image.new("RGB", (64, 36), (c, 10, 10)).save(self.p / d / "v.png")
        out = self.p / "sheet.png"
        self.assertEqual(us.sheet(self.p / "a", self.p / "b", out, 8), 1)
        self.assertEqual(us.sheet(self.p / "a", self.p / "a", out, 8), 0)
        self.assertTrue(out.is_file())


class Summary(unittest.TestCase):
    def test_overrides_and_side_effects_are_named(self):
        rows = [{"scene": "S", "object": o, "property": "p", "value": "1", "overridden": v} for o, v in (("A", False), ("B", True))]
        text = us.summary(result(instances=rows, alsoChanged=["Assets/X"]))
        self.assertIn("1 follow the prefab, 1 do not: S:B = 1", text)
        self.assertIn("ALSO CHANGED, not asked for: Assets/X", text)

    def test_failure_is_not_called_clean(self):
        self.assertNotIn("nothing found", us.summary(result(errors=["boom"])))
        self.assertIn("nothing found", us.summary(result()))
        self.assertIn("shaders: nothing found", us.summary(result(shaders=["A.shader: A, 4 pass(es)"])))


if __name__ == "__main__":
    unittest.main()
