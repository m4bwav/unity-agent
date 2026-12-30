#!/usr/bin/env python3
"""unity_scene.py: build a Unity scene from a spec, change prefabs, take matched pictures, inspect the result.

  python unity_scene.py lint    SPEC.json
  python unity_scene.py build   SPEC.json [--shots DIR]     make the scene match the spec, then inspect it
  python unity_scene.py inspect SCENE     [--shots DIR]     report broken, hidden and overlapping objects
  python unity_scene.py shots   SCENE --shots DIR [--views VIEWS.json]
  python unity_scene.py list    SCENE                       objects, sizes, materials, components
  python unity_scene.py set     EDITS.json [--scene SCENE --shots DIR]   change prefab, material or scene properties
  python unity_scene.py shaders PATH                        compile .shader files, list what each one leaves out
  python unity_scene.py sheet   BEFORE_DIR AFTER_DIR --out SHEET.png     before, after and difference (needs Pillow)

PATH is a shader or a folder (Assets). SCENE and paths inside SPEC and EDITS are project paths (Assets/...). Common options: --project DIR (default: the
current folder), --size WxH, --unity PATH, --timeout SEC, --full (print the whole result, not the summary).

Editor closed: runs it in batch mode with the version the project names. Editor open with the Pipeline package:
runs inside it and puts the user's scenes back. Editor open without it, in Play Mode, or with unsaved changes:
exit 3 and nothing is touched. It never closes an Editor. The Editor script it needs is copied into a temporary
folder under Assets and removed afterwards, and tracked settings files that Unity rewrites on launch are put back.

Exit: 0 done; 1 done, with errors in the inspection or differences in the sheet; 2 bad spec or usage;
3 blocked by an open Editor; 4 Unity failed. Python 3.9+, standard library except for sheet.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = "UnityAgentSceneTmp"
ASMDEF = {"name": TMP, "includePlatforms": ["Editor"], "autoReferenced": False}
VEC = "three numbers"
OBJ = {"name": str, "kind": str, "asset": str, "parent": str, "material": str, "tag": str, "position": VEC,
       "rotation": VEC, "scale": VEC, "size": VEC, "on": str, "beside": dict, "repeat": dict, "light": str,
       "color": str, "shadows": str, "intensity": float, "range": float, "spotAngle": float, "lookAt": VEC,
       "fov": float, "orthoSize": float, "background": str}
KEYS = {
    "spec": {"scene": str, "folder": str, "materials": list, "prefabs": list, "objects": list, "remove": list,
             "environment": dict, "views": list, "notes": str},
    "material": {"name": str, "color": str, "metallic": float, "smoothness": float, "emission": str,
                 "emissionStrength": float, "shader": str},
    "prefab": {"path": str, "objects": list},
    "object": OBJ,
    "beside": {"target": str, "side": str, "gap": float},
    "repeat": {"count": int, "step": VEC, "radius": float, "startAngle": float, "faceCenter": bool},
    "environment": {"ambient": str, "fog": str, "fogDensity": float},
    "view": {"name": str, "position": VEC, "lookAt": VEC, "from": VEC, "frame": list, "fov": float,
             "orthoSize": float, "background": str},
    "edit": {"target": str, "object": str, "component": str, "property": str, "value": None},
}
KINDS = {"cube", "sphere", "capsule", "cylinder", "plane", "quad", "empty", "prefab", "model", "light", "camera"}


class Problem(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


# ---- Spec checks (no Unity needed) ----

def check(kind, d, where, out):
    """Unknown keys and wrong types: Unity's JSON reader drops both without a word."""
    if not isinstance(d, dict):
        out.append(f"{where}: expected an object")
        return False
    known = KEYS[kind]
    for k, v in d.items():
        want = known.get(k, "?")
        if want == "?":
            out.append(f"{where}: unknown key '{k}' (known: {', '.join(known)})")
        elif want == VEC:
            if not (isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v)):
                out.append(f"{where}.{k}: needs {VEC}")
        elif want is float or want is int:
            if isinstance(v, bool) or not isinstance(v, (int, float) if want is float else int):
                out.append(f"{where}.{k}: needs a number")
        elif want is not None and not isinstance(v, want):
            out.append(f"{where}.{k}: needs {want.__name__}")
    return True


def colour(d, keys, where, out):
    for k in keys:
        if d.get(k) and not re.fullmatch(r"#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?", str(d[k])):
            out.append(f"{where}.{k}: colours are #RRGGBB")


def lint_objects(objs, where, mats, out, warn, in_prefab=False):
    seen = set()
    for i, o in enumerate(objs):
        w = f"{where}[{i}]"
        if not check("object", o, w, out):
            continue
        name = str(o.get("name", ""))
        w = f"{where} '{name}'" if name else w
        if not name or "/" in name:
            out.append(f"{w}: needs a name without '/'")
        kind = o.get("kind", "empty")
        if kind not in KINDS:
            out.append(f"{w}: unknown kind '{kind}' (known: {', '.join(sorted(KINDS))})")
        if kind in ("prefab", "model") and not str(o.get("asset", "")).startswith(("Assets/", "Packages/")):
            out.append(f"{w}: kind {kind} needs asset: Assets/...")
        beside = o["beside"] if isinstance(o.get("beside"), dict) else {}
        rep = o["repeat"] if isinstance(o.get("repeat"), dict) else {}
        check("beside", beside, f"{w}.beside", out)
        check("repeat", rep, f"{w}.repeat", out)
        if beside.get("side", "right") not in ("left", "right", "front", "back"):
            out.append(f"{w}.beside.side: left, right, front or back")
        colour(o, ("color", "background"), w, out)
        if o.get("color") and kind != "light":
            out.append(f"{w}: color is for lights; give the object a material")
        if o.get("size") and kind in ("light", "camera", "empty"):
            out.append(f"{w}: size needs a mesh")
        if o.get("size") and o.get("scale"):
            out.append(f"{w}: use size or scale, not both")
        if o.get("light") and str(o["light"]).lower() not in ("directional", "point", "spot"):
            out.append(f"{w}.light: directional, point or spot")
        if o.get("shadows") and str(o["shadows"]).lower() not in ("none", "soft", "hard"):
            out.append(f"{w}.shadows: none, soft or hard")
        m = o.get("material")
        if m and m not in mats and not str(m).startswith(("Assets/", "Packages/")):
            out.append(f"{w}: material '{m}' is not in materials")
        for ref in (o.get("parent"), o.get("on"), beside.get("target")):
            if ref and ref not in seen:
                warn.append(f"{w}: '{ref}' is not listed before it, so it must already be in the "
                            f"{'prefab' if in_prefab else 'scene'}")
        prefix = f"{o['parent']}/" if o.get("parent") else ""
        count = rep.get("count", 0) if isinstance(rep.get("count", 0), int) else 0
        for n in ([f"{name} {k + 1}" for k in range(count)] if count else [name]):
            if prefix + n in seen:
                out.append(f"{w}: the name '{prefix + n}' is used twice")
            seen.add(prefix + n)


def lint_views(views, out):
    names = set()
    for i, v in enumerate(views):
        w = f"views[{i}]"
        if not check("view", v, w, out):
            continue
        n = str(v.get("name", ""))
        if not re.fullmatch(r"[A-Za-z0-9_-]+", n) or n == "main-camera" or n in names:
            out.append(f"{w}: needs its own name of letters, digits, '-' or '_' (main-camera is taken)")
        names.add(n)
        colour(v, ("background",), w, out)
        if v.get("position") and v.get("from"):
            out.append(f"{w}: use position or from, not both")


def lint_spec(s):
    out, warn = [], []
    if not check("spec", s, "spec", out) or out:
        return out, warn
    if not re.fullmatch(r"Assets/.+\.unity", s.get("scene", "")):
        out.append("spec.scene: needs Assets/<path>.unity")
    mats = set()
    for i, m in enumerate(s.get("materials", [])):
        if check("material", m, f"materials[{i}]", out):
            if not m.get("name") or "/" in str(m["name"]):
                out.append(f"materials[{i}]: needs a name without '/'")
            mats.add(m.get("name"))
            colour(m, ("color", "emission"), f"materials[{i}]", out)
    for i, p in enumerate(s.get("prefabs", [])):
        if check("prefab", p, f"prefabs[{i}]", out):
            if not re.fullmatch(r"Assets/.+\.prefab", str(p.get("path", ""))):
                out.append(f"prefabs[{i}].path: needs Assets/<path>.prefab")
            if not p.get("objects"):
                out.append(f"prefabs[{i}]: needs objects; the first one is the root")
            lint_objects(p.get("objects", []), f"prefabs[{i}].objects", mats, out, warn, True)
    if "environment" in s and check("environment", s["environment"], "environment", out):
        colour(s["environment"], ("ambient", "fog"), "environment", out)
    lint_objects(s.get("objects", []), "objects", mats, out, warn)
    lint_views(s.get("views", []), out)
    return out, warn


# ---- Project and Editor ----

def editor_version(project):
    f = project / "ProjectSettings" / "ProjectVersion.txt"
    if not f.is_file():
        raise Problem(2, f"not a Unity project: {project}")
    return re.search(r"m_EditorVersion:\s*(\S+)", f.read_text(encoding="utf-8")).group(1)


def find_editor(version, given):
    if given:
        return given
    roots = {"win32": "C:/Program Files/Unity/Hub/Editor", "darwin": "/Applications/Unity/Hub/Editor"}
    tail = {"win32": "Editor/Unity.exe", "darwin": "Unity.app/Contents/MacOS/Unity"}.get(sys.platform, "Editor/Unity")
    tried = [Path(roots.get(sys.platform, Path.home() / "Unity/Hub/Editor")) / version / tail]
    exe = shutil.which("unity")
    if exe and not tried[0].is_file():
        r = subprocess.run([exe, "editors", "--installed", "--format", "tsv", "--no-header", "--no-banner"],
                           capture_output=True, text=True)
        for line in r.stdout.splitlines():
            cells = line.split("\t")
            if cells[0] == version and len(cells) > 3:
                p = Path(cells[3])
                tried.append(p / "Contents/MacOS/Unity" if p.suffix == ".app" else p)
    for p in tried:
        if p.is_file():
            return str(p)
    raise Problem(4, f"Unity {version} is not installed (looked at {', '.join(map(str, tried))}); pass --unity PATH")


def is_open(project):
    """An Editor holds Temp/UnityLockfile for as long as it has the project open; a crash leaves the file unheld."""
    lock = project / "Temp" / "UnityLockfile"
    if not lock.exists():
        return False
    try:
        with open(lock, "r+b") as f:
            if os.name != "nt":
                import fcntl
                fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except OSError:
        return True


def cli(args, timeout):
    exe = shutil.which("unity")
    if not exe:
        raise Problem(3, "the Editor has this project open and the Unity CLI is not installed: ask the user to close it")
    return subprocess.run([exe, *args, "--no-banner", "--non-interactive"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def git(project, *args):
    try:
        r = subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return r.stdout if r.returncode == 0 else None
    except OSError:
        return None


def changed(project):
    """Changed and untracked files as project paths, or None outside a git repository."""
    out = git(project, "status", "--porcelain", "-uall", "--no-renames", "-z", "--", ".")
    if out is None:
        return None
    top = Path((git(project, "rev-parse", "--show-toplevel") or "").strip())
    return {os.path.relpath(top / e[3:], project).replace(os.sep, "/") for e in out.split("\0") if len(e) > 3}


def launch_files(project):
    """Files Unity rewrites on launch, with their bytes: works without git and keeps edits the user has not committed."""
    found = [project / ".vscode/settings.json", project / "Packages/packages-lock.json", *project.glob("ProjectSettings/*.*")]
    for pattern in ("*RenderPipelineGlobalSettings.asset", "*DefaultVolumeProfile.asset"):
        found += [*project.glob("Assets/" + pattern), *project.glob("Assets/*/" + pattern)]
    return {f.relative_to(project).as_posix(): f.read_bytes() for f in found if f.is_file()}


def put_back(project, saved, wanted=()):
    done = []
    for name, data in saved.items():
        f = project / name
        if name not in wanted and (not f.is_file() or f.read_bytes() != data):
            f.write_bytes(data)
            done.append(name)
    return sorted(done)


def install(project):
    d = project / "Assets" / TMP
    d.mkdir(exist_ok=True)
    shutil.copyfile(HERE / "UnityAgentScene.cs", d / "UnityAgentScene.cs")
    (d / f"{TMP}.asmdef").write_text(json.dumps(ASMDEF), encoding="utf-8")


def uninstall(project):
    shutil.rmtree(project / "Assets" / TMP, ignore_errors=True)
    (project / "Assets" / f"{TMP}.meta").unlink(missing_ok=True)


def compile_errors(text):
    return sorted(set(re.findall(r"[^\r\n]*error CS\d+[^\r\n]*", text)))[:8]


def run_batch(project, request, a):
    exe = find_editor(editor_version(project), a.unity)
    logs = project / "Logs"
    logs.mkdir(exist_ok=True)
    log = logs / f"agent-scene-{time.strftime('%Y%m%d-%H%M%S')}.log"
    cmd = [exe, "-batchmode", "-projectPath", str(project), "-executeMethod", "UnityAgentScene.RunBatch",
           "-agentScene", str(request), "-logFile", str(log)]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=a.timeout)
    except subprocess.TimeoutExpired:
        raise Problem(4, f"Unity was stopped after {a.timeout} s; log: {log}")
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    return log, compile_errors(text), text


def run_live(project, request, a):
    where = ["--project-path", str(project)]

    def evaluate(code, t=120):
        return cli(["command", "script", "eval", "--code", code, "--timeout", str(t), *where], t + 30)

    # Asked before anything is copied in; the Editor script checks again before it opens a scene.
    r = evaluate('if (UnityEditor.EditorApplication.isPlayingOrWillChangePlaymode) return "is in Play Mode"; '
                 'if (UnityEditor.SceneManagement.PrefabStageUtility.GetCurrentPrefabStage() != null) return "has a prefab open"; '
                 'for (int i = 0; i < UnityEngine.SceneManagement.SceneManager.sceneCount; i++) '
                 'if (UnityEngine.SceneManagement.SceneManager.GetSceneAt(i).isDirty) return "has unsaved scene changes"; '
                 'return "ready";', 20)
    if r.returncode != 0:
        raise Problem(3, "the Editor has this project open and does not answer the Unity CLI (no com.unity.pipeline "
                         "package, a dialog is open, or it is busy). Nothing was changed. Ask the user to close it or "
                         f"to allow 'unity pipeline install'. The CLI said: {(r.stderr or r.stdout).strip()[:300]}")
    busy = re.search(r"is in Play Mode|has a prefab open|has unsaved scene changes", r.stdout)
    if busy:
        raise Problem(3, f"the open Editor {busy.group(0)}. Nothing was changed. Ask the user to save or stop first")
    install(project)
    try:
        evaluate("UnityEditor.AssetDatabase.Refresh(); return 1;")
        r = cli(["recompile", str(project), "--format", "json"], 300)
        errors = compile_errors(r.stdout + r.stderr)
        if errors:
            return None, errors, ""
        call = (f'var t = System.Type.GetType("UnityAgentScene, {TMP}"); if (t == null) return "loading"; '
                f'return (string)t.GetMethod("Run").Invoke(null, new object[] {{ "{request.as_posix()}" }});')
        for _ in range(30):   # the reload after the compile takes a moment
            r = evaluate(call, a.timeout)
            if (r.returncode == 0 and "loading" not in r.stdout) or "error CS" in r.stdout + r.stderr:
                break
            time.sleep(2)
        return None, compile_errors(r.stdout + r.stderr), r.stdout + r.stderr
    finally:
        uninstall(project)
        evaluate("UnityEditor.AssetDatabase.Refresh(); return 1;")


def touches(f, project, req, res):
    """Files this run was asked to write: the scene, what it created or updated, and the .meta files that go with them."""
    ours = [x for x in res["created"] + res["updated"] if x.startswith("Assets/")]
    if res["created"] or res["updated"] or res["removed"]:
        ours.append(res["scene"])
    if any(f in (x, x + ".meta") for x in ours if x):
        return True
    if f.endswith(".meta") and any(x.startswith(f[:-5] + "/") for x in ours):
        return True
    return bool(req["outDir"]) and (project / f).resolve().is_relative_to(Path(req["outDir"]))


def drive(project, req, a):
    editor_version(project)
    before = changed(project)
    saved = launch_files(project)
    # Not the project's Temp folder: Unity empties it when it exits.
    work = Path(tempfile.mkdtemp(prefix="unity-scene-"))
    result, request = work / "result.json", work / "request.json"
    req["result"] = result.as_posix()
    request.write_text(json.dumps(req), encoding="utf-8")
    opened = is_open(project)
    try:
        if opened:
            log, errors, text = run_live(project, request, a)
        else:
            install(project)
            try:
                log, errors, text = run_batch(project, request, a)
            finally:
                uninstall(project)
        if not result.exists():
            why = "\n  ".join(errors) or text.strip()[-600:] or "no output"
            raise Problem(4, f"Unity wrote no result{f' (log: {log})' if log else ''}:\n  {why}")
        res = json.loads(result.read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(work, ignore_errors=True)
        back = [] if opened else put_back(project, saved, {e["target"] for e in req.get("edits", [])})
    blocked = [e for e in res["errors"] if e.startswith("BLOCKED")]
    if blocked:
        raise Problem(3, blocked[0][9:] + "; nothing was changed. Ask the user.")
    after = changed(project)
    new = sorted(f for f in (after or set()) - (before or set()) if not touches(f, project, req, res)) \
        if before is not None and after is not None else []
    res["route"] = "open Editor" if opened else "batch mode"
    res["putBack"], res["alsoChanged"] = back, new
    if before is None:
        res["notes"].append("the project is not in git, so other changed files cannot be listed")
    return res


# ---- Output ----

def summary(res):
    out = [f"{res['route']}, Unity {res['unity']}, {res['pipeline']}"]
    out += [f"FAILED: {e}" for e in res["errors"]]
    for key in ("created", "updated", "removed"):
        if res[key]:
            out.append(f"{key} ({len(res[key])}): " + ", ".join(res[key][:60]))
    if res["unchanged"]:
        out.append(f"already as specified: {res['unchanged']}")
    if res["notInSpec"]:
        out.append("in the scene but not in the spec (left alone): " + ", ".join(res["notInSpec"]))
    for e in res["edits"]:
        out.append(f"set {e['target']} {e['object']} {e['property']}: {e['before']} -> {e['after']}")
    for prop in dict.fromkeys(i["property"] for i in res["instances"]):
        rows = [i for i in res["instances"] if i["property"] == prop]
        over = [f"{i['scene']}:{i['object']} = {i['value']}" for i in rows if i["overridden"]]
        out.append(f"instances, {prop}: {len(rows) - len(over)} follow the prefab"
                   + (f", {len(over)} do not: {', '.join(over[:30])}" if over else ""))
    for s in res["shots"]:
        line = f"picture {s['name']}: {s['file']} | sees {len(s['seen'])}"
        for key, label in (("notSeen", "not seen"), ("cutOff", "partly outside")):
            if s[key]:
                more = f" and {len(s[key]) - 8} more" if len(s[key]) > 8 else ""
                line += f" | {label}: {', '.join(s[key][:8])}{more}"
        out.append(line + (" | BLANK" if s["blank"] else ""))
    out += res["shaders"]
    for level, label in (("error", "problems"), ("check", "worth a look")):
        rows = [p for p in res["problems"] if p["level"] == level]
        if rows:
            out.append(f"{label} ({len(rows)}):")
            out += [f"  {p['type']}: {p['object']}: {p['detail']}" for p in rows]
    if res["inspected"] and not res["problems"] and not res["errors"]:
        out.append(("shaders" if res["shaders"] else "inspection") + ": nothing found")
    out += ["note: " + n for n in res["notes"]]
    if res["putBack"]:
        out.append("put back (Unity rewrites these on launch): " + ", ".join(res["putBack"]))
    if res["alsoChanged"]:
        out.append("ALSO CHANGED, not asked for: " + ", ".join(res["alsoChanged"][:30]))
    if res["shots"]:
        out.append("Open the pictures before you report: a clean inspection does not mean it looks right.")
    return "\n".join(out)


def sheet(before, after, out, threshold):
    try:
        from PIL import Image, ImageChops, ImageDraw
    except ImportError:
        raise Problem(2, "sheet needs Pillow: python -m pip install pillow")
    names = sorted({p.name for p in before.glob("*.png")} | {p.name for p in after.glob("*.png")})
    if not names:
        raise Problem(2, f"no pictures in {before} or {after}")
    tw, rows, stats = 480, [], []
    for n in names:
        x, y = (Image.open(d / n).convert("RGB") if (d / n).exists() else None for d in (before, after))
        diff = None
        if not x or not y:
            stats.append({"view": n[:-4], "status": "only " + ("after" if y else "before")})
        elif x.size != y.size:
            stats.append({"view": n[:-4], "status": f"sizes differ: {x.size} and {y.size}"})
        else:
            r, g, b = ImageChops.difference(x, y).split()
            top = ImageChops.lighter(ImageChops.lighter(r, g), b)
            mask = top.point(lambda v: 255 if v > threshold else 0)
            share = mask.histogram()[255] / (x.width * x.height)
            stats.append({"view": n[:-4], "status": "same" if share == 0 else "differs",
                          "changedPercent": round(share * 100, 3), "largestChange": top.getextrema()[1]})
            diff = y.convert("L").point(lambda v: v // 2 + 60).convert("RGB")
            diff.paste((235, 40, 40), mask=mask)
        ref = x or y
        h = round(tw * ref.height / ref.width)
        rows.append((n[:-4], [i.resize((tw, h)) if i else None for i in (x, y, diff)], h))
    page = Image.new("RGB", (tw * 3 + 40, sum(h + 34 for _, _, h in rows) + 10), (24, 26, 30))
    draw, top = ImageDraw.Draw(page), 6
    for name, ims, h in rows:
        for k, (im, label) in enumerate(zip(ims, ("before", "after", "changed in red"))):
            left = 10 + k * (tw + 10)
            draw.text((left, top + 4), f"{name}: {label}", fill=(230, 230, 230))
            if im:
                page.paste(im, (left, top + 22))
        top += h + 34
    out.parent.mkdir(parents=True, exist_ok=True)
    page.save(out)
    print(json.dumps({"sheet": out.as_posix(), "views": stats}, indent=1))
    return 0 if all(s["status"] == "same" for s in stats) else 1


# ---- Commands ----

def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise Problem(2, f"{path}: {e}")


def refuse(problems):
    if problems:
        raise Problem(2, "\n  ".join(["fix these first:"] + problems))


def shots_dir(given, project):
    out = Path(given).resolve()
    if out.is_relative_to(project / "Temp"):
        raise Problem(2, "--shots cannot be in the project's Temp folder: Unity empties it on exit")
    if out.is_relative_to(project / "Assets") and not any(p.endswith("~") for p in out.relative_to(project).parts):
        raise Problem(2, "--shots inside Assets would import every picture: use a folder beside Assets, or one ending in ~")
    return out.as_posix()


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["lint", "build", "inspect", "shots", "list", "set", "shaders", "sheet"])
    ap.add_argument("what")
    ap.add_argument("after", nargs="?")
    ap.add_argument("--project", default=".")
    ap.add_argument("--shots", metavar="DIR")
    ap.add_argument("--views", metavar="JSON")
    ap.add_argument("--scene")
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--unity")
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--out", metavar="PNG")
    ap.add_argument("--threshold", type=int, default=8, help="sheet: channel change that counts (0-255)")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args(argv)
    if a.command == "sheet":
        if not a.after or not a.out:
            raise Problem(2, "sheet needs BEFORE_DIR AFTER_DIR --out SHEET.png")
        return sheet(Path(a.what), Path(a.after), Path(a.out), a.threshold)

    if a.after:
        raise Problem(2, f"{a.command} takes one path; run it again for {a.after}")
    project = Path(a.project).resolve()
    m = re.fullmatch(r"(\d+)x(\d+)", a.size)
    if not m:
        raise Problem(2, "--size is WIDTHxHEIGHT")
    req = {"scene": "", "width": int(m[1]), "height": int(m[2]), "outDir": shots_dir(a.shots, project) if a.shots else ""}
    if a.views:
        v = load(a.views)
        req["views"] = v.get("views", []) if isinstance(v, dict) else v
        bad = []
        lint_views(req["views"], bad)
        refuse(bad)

    if a.command in ("lint", "build"):
        spec = load(a.what)
        bad, warn = lint_spec(spec)
        refuse(bad)
        for w in warn:
            print("note: " + w, file=sys.stderr)
        if a.command == "lint":
            print("spec ok")
            return 0
        req.update(spec=spec, scene=spec["scene"], ops=["build", "inspect"])
    elif a.command == "set":
        edits = load(a.what)
        extra = edits if isinstance(edits, dict) else {}
        edits = extra.get("edits", []) if extra else edits
        bad = [] if edits else ["no edits"]
        bad += [f"unknown key '{k}' (known: folder, materials, edits)" for k in extra if k not in ("folder", "materials", "edits")]
        for i, mat in enumerate(extra.get("materials", [])):
            if check("material", mat, f"materials[{i}]", bad):
                colour(mat, ("color", "emission"), f"materials[{i}]", bad)
        if extra.get("materials") and not str(extra.get("folder", "")).startswith("Assets/"):
            bad.append("materials need folder: Assets/...")
        for i, e in enumerate(edits):
            if check("edit", e, f"edits[{i}]", bad):
                bad += [f"edits[{i}]: needs {k}" for k in ("target", "property", "value") if k not in e]
                if not re.fullmatch(r"Assets/.+\.(prefab|unity|mat|asset)", str(e.get("target", ""))):
                    bad.append(f"edits[{i}].target: a .prefab, .unity, .mat or .asset file under Assets/ (settings of imported "
                               "models and of the project need another route)")
                v = e.get("value")
                e["value"] = str(v).lower() if isinstance(v, bool) else ",".join(map(str, v)) if isinstance(v, list) else str(v)
        refuse(bad)
        if a.shots and not a.scene:
            raise Problem(2, "set --shots needs --scene")
        req.update(spec={"folder": str(extra.get("folder", "")).rstrip("/"), "materials": extra.get("materials", [])},
                   edits=edits, scene=a.scene or "", ops=["set"] + (["inspect"] if a.scene else []))
    elif a.command == "shaders":
        if a.shots or a.views:
            raise Problem(2, "shaders takes no pictures: give an object the shader in a scene, then use shots")
        what = a.what.replace("\\", "/").rstrip("/")
        root = what.split("/")[0]   # Packages/... is a virtual path: only Unity can say whether it exists
        if root != "Packages" and not (root == "Assets" and (project / what).exists()):
            raise Problem(2, f"{a.what}: give a shader or a folder by its project path (Assets/...)")
        req.update(shaders=what, ops=["shaders"])
    else:
        if a.command == "shots" and not a.shots:
            raise Problem(2, "shots needs --shots DIR")
        req.update(scene=a.what, ops=[a.command])
    if a.shots and "shots" not in req["ops"]:
        req["ops"].append("shots")

    res = drive(project, req, a)
    res["inspected"] = "inspect" in req["ops"] or "shaders" in req["ops"]
    if a.full:
        print(json.dumps(res, indent=1))
    elif a.command == "list" and not res["errors"]:
        for o in res["objects"]:
            print(json.dumps({k: v for k, v in o.items() if v not in ("", [])}))
    else:
        print(summary(res))
    if res["errors"]:
        return 4
    return 1 if any(p["level"] == "error" for p in res["problems"]) or any(s["blank"] for s in res["shots"]) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Problem as e:
        print(f"unity_scene: {e}", file=sys.stderr)
        sys.exit(e.code)
