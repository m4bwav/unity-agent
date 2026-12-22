# Scenes: build, change, picture, inspect

Back to [SKILL.md](../SKILL.md). For work whose result is a scene, a prefab or a material: lay out a scene from a description, change a prefab everywhere it is used, find what is broken in a scene, or show what a scene looks like.

`scripts/unity_scene.py` does the Unity side through the Editor API. Run it from the project folder (or pass `--project DIR`):

```
python <skill>/scripts/unity_scene.py build   SPEC.json --shots Shots/after      make the scene match the spec, picture and inspect it
python <skill>/scripts/unity_scene.py inspect Assets/Scenes/X.unity --shots DIR  broken, hidden, overlapping, doubled objects
python <skill>/scripts/unity_scene.py list    Assets/Scenes/X.unity              path, position, size, materials, components per object
python <skill>/scripts/unity_scene.py set     EDITS.json --scene SCENE --shots DIR   change a prefab, material or scene object
python <skill>/scripts/unity_scene.py shots   SCENE --shots DIR --views VIEWS.json
python <skill>/scripts/unity_scene.py sheet   Shots/before Shots/after --out Shots/sheet.png   (needs Pillow)
```

A run takes about 30 to 70 seconds with the Editor closed (measured on scenes of 11 to 100 objects), so put the pictures and the inspection in the same call as the change.

## Which Editor route it takes

It looks at the project's lock file. Editor closed: batch mode with the project's own Unity version. Editor open with the Pipeline package: it runs inside that Editor and reopens the user's scenes afterwards. **Exit 3** means the open Editor cannot be used (no Pipeline package, Play Mode, unsaved changes, a prefab being edited). Then tell the user what it said and wait. Do not close their Editor, do not delete the lock file, and do not edit the YAML instead.

It leaves no helper files behind. In batch mode it also puts back the settings files that Unity rewrites on every launch, as they were before the run. Read the `ALSO CHANGED` line if it appears (it needs git).

## Build from a spec

Keep the spec in the repo (for example `SceneSpecs/Camp.json`): it is the source, and the scene is its output. Building again changes only what differs, so an unchanged spec leaves the scene file untouched, IDs included. Objects the spec does not name are left alone and listed; take one out by naming it under `remove`. Do the same, in a build of its own, to turn a prefab's root or an empty object into another kind.

```json
{
 "scene": "Assets/Scenes/Camp.unity",
 "materials": [{"name": "Grass", "color": "#4F6B3A", "smoothness": 0.1},
               {"name": "Fire", "color": "#FF7A1E", "emission": "#FF6A10", "emissionStrength": 1.5}],
 "prefabs": [{"path": "Assets/Prefabs/Log.prefab", "objects": [
     {"name": "Log"},
     {"name": "Trunk", "kind": "cylinder", "size": [0.4, 1.4, 0.4], "rotation": [0, 0, 90], "position": [0, 0.2, 0], "material": "Assets/Materials/Bark.mat"}]}],
 "environment": {"ambient": "#4A4660"},
 "objects": [
  {"name": "Sun", "kind": "light", "light": "directional", "color": "#FFB070", "intensity": 0.8, "rotation": [14, -50, 0]},
  {"name": "Main Camera", "kind": "camera", "tag": "MainCamera", "position": [7, 5, -9], "lookAt": [0, 0.5, 0], "fov": 50},
  {"name": "Ground", "kind": "cube", "size": [20, 0.2, 20], "position": [0, -0.1, 0], "material": "Grass"},
  {"name": "Tent", "kind": "prefab", "asset": "Assets/Prefabs/Tent.prefab", "position": [-5, 0, 5], "on": "Ground"},
  {"name": "Crate", "kind": "cube", "size": [0.8, 0.8, 0.8], "on": "Ground", "beside": {"target": "Tent", "side": "right", "gap": 0.3}},
  {"name": "Log", "kind": "prefab", "asset": "Assets/Prefabs/Log.prefab", "on": "Ground", "position": [0, 0, 0],
   "repeat": {"count": 4, "radius": 2, "faceCenter": true}}
 ],
 "views": [{"name": "fire", "frame": ["Log 1", "Log 2", "Log 3", "Log 4"], "from": [0.5, 0.7, -1]}]
}
```

- `kind`: cube, sphere, capsule, cylinder, plane, quad, empty, prefab, model (both with `asset`), light, camera.
- Materials take `color`, `metallic`, `smoothness`, `emission`, `emissionStrength` (above about 2, orange turns yellow) and `shader` (default: the render pipeline's own lit shader).
- `size` is metres along the object's own axes, whatever the mesh measures; `scale` is Unity's scale. `position` is relative to `parent` (a path such as `Houses/House 1`).
- `on` rests the object on top of another one's box. `beside` puts it next to one: left is -x, right +x, front -z, back +z. For slopes and terrain, set `position` yourself.
- `repeat` makes `Log 1` to `Log 4`, in a line (`step`) or a ring (`radius`, `startAngle`, `faceCenter`).
- Lights: `light` (directional, point, spot), `color`, `intensity`, `range`, `spotAngle`, `shadows`, `lookAt`. Cameras: `fov` or `orthoSize`, `background`, `lookAt`.
- Views: `position` with `lookAt`, or `from` (a direction) with `frame` (names to fit in the picture; default everything).
- Misspelt keys are refused before Unity starts; `lint SPEC.json` runs only that check.

A tent that is one cube is a placeholder. Give things people should recognise several parts in a prefab, or use the project's own models and prefabs. What the spec cannot say (particles, terrain, volumes, custom components) goes in the project's own editor script or in the prefab; then use `inspect` and `shots` on the result as usual.

## Change a prefab or material

`EDITS.json` names serialized properties. `*1.5` multiplies the current number:

```json
{"folder": "Assets/Materials", "materials": [{"name": "CrateDark", "color": "#4A2E17"}],
 "edits": [
  {"target": "Assets/Prefabs/Crate.prefab", "component": "Transform", "property": "m_LocalScale.y", "value": "*1.5"},
  {"target": "Assets/Prefabs/Crate.prefab", "component": "MeshRenderer", "property": "m_Materials.Array.data[0]", "value": "Assets/Materials/CrateDark.mat"}]}
```

`object` is the path inside the prefab (leave it out for the root). `target` can also be a scene, a `.mat` file (property `_BaseColor` in URP) or another `.asset` file under `Assets/`. A wrong property name is answered with the list of real ones.

Check these in the reply, and tell the user:

- **Copies that do not follow.** They, or a variant or outer prefab between, set the property themselves. Name them; changing them is the user's decision.
- **Who else uses a material.** Editing a shared material recolours everything that has it. To change one prefab only, make a new material as above.
- **Sinking.** An object whose pivot is its centre grows into the floor as well as upwards. If the object is a child inside the prefab, raise the child there. If it is the prefab's root, every instance has to move, which is a scene change: do it when the request implies standing on the ground, and say so.
- **Extra lines in a scene's diff.** Saving a scene also writes fields its scripts gained since the last save. They are harmless, but say where they come from.

## Pictures and inspection

Take pictures before the change into one folder and after it into another, from the same views, then make the sheet and open it. The scene's own camera is always one of the views. The automatic `overview` and `top` views, and views with `frame`, fit themselves to the objects, so they shift when sizes change: for a comparison give `--views` with a fixed `position` and `lookAt`. Next to each picture the reply says which objects are visible in it, which are not, and which are partly outside; that comes from rendering with and without each object, not from guessing by position.

`inspect` reports as problems: missing scripts, references, prefabs and materials; shaders that draw pink; objects enclosed in another one; exact doubles; zero scale. Under "worth a look" come overlaps, objects no view can see, and a scene without camera or light. A fault inside a prefab is listed once, with the prefab's path and the number of instances. Read the second list line by line and judge it: a hill sunk into the terrain is fine, a barrel in a wall is a fault to report. Things inside a closed building count as hidden there. A prefab instance is one object, except a prefab that holds most of the scene, which is looked into.

What it cannot tell you: whether the scene looks good, empty fields that should be filled, UI Toolkit panels and overlay canvases (use `capture game_view --source screen` in Play Mode, unity-agent-cli), or anything that only happens at runtime. Open the pictures yourself before you report. How it should look is the user's decision: show them the sheet.

## Traps when you write your own editor script

- Save images outside the project's `Temp` folder (Unity empties it on exit) and outside `Assets` (each would be imported). `Logs/` or `Shots/` are fine.
- `-nographics` renders nothing. Leave it out when pictures are wanted.
- Set `ShaderUtil.allowAsyncCompilation = false`, render every view twice and keep the second. The first frame of a session can show placeholder shaders or one object's material on everything.
- A glowing URP material from a script needs the `_EMISSION` keyword, the colour and `globalIlluminationFlags`. Unity 6.7 added `RealtimeDirectEmission`; without that flag URP removes the keyword at the next import and says nothing. Create the asset first, then set these.
- A builder that starts from an empty scene and deletes and recreates its assets gives every object a new ID each time, so each rebuild is a full diff and references from other files break. Find by name and update instead.
- Values in a `MaterialPropertyBlock` are not saved with the scene. Put them in a material.
- A new worktree imports everything on first launch. Copying the `Library` folder from another checkout of the same project saves most of that.
