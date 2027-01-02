# Research: unity-agent-workflow

Findings that back [SKILL.md](SKILL.md). Changes they caused are logged in [CHANGELOG.md](CHANGELOG.md); procedural lessons live in [LEARNINGS.md](LEARNINGS.md); test runs in [TESTS.md](TESTS.md); schedule and state in `evergreen.json`. Protocol: MAINTENANCE.md.

Topic: how AI coding agents work safely in Unity projects: verification ladder, YAML and .meta rules, Humble Object testing, agent skill packs for Unity, Unity's AI policies and agent roadmap. Tier `moderate`. Last refresh 2026-09-06; next due 2026-10-06.

## Current understanding

- Practitioner consensus in 2026 (Unity Discussions threads including Unity-MCP maintainers): code-only agent work is the most reliable; generate editor scripts rather than emit `.unity`/`.prefab` YAML (token-hungry, unreliable); UI layout stays fragile; asset-index files and naming conventions help agents.
- Verification: engine-free NUnit projects that link `Assets/**/*.cs` (with a `UnityEngine` stub, or against `UnityEngine.CoreModule.dll`) are a documented mainstream pattern (gamedev.center 2026-03); `dotnet build` on the Unity-generated csproj is a whole-assembly compile check; Unity Test Framework via `unity test` or `-runTests`; live checks via Pipeline `recompile`, `get_console_logs`, `screenshot`, `eval`. Research prototypes (arXiv 2603.07101, 2608.25518, GameDevBench 2602.11103) verify generated Unity code by compile plus scripted replay and state assertions; none is a drop-in harness.
- Skill packs: Unity-Technologies/skills (official, MIT, ~730 stars, 13-14 skills, `npx skills add`), nowsprinting/unity-coding-skills (test-first; Rider MCP dependency; successor to the archived claude-code-settings-for-unity), Nice-Wolf-Studio/unity-claude-skills (35 skills, WHEN/WRONG/RIGHT/GOTCHA), gamedev-skills/awesome-gamedev-agent-skills (67 skills, router), Besty0728/Unity-Skills (in-Editor installer). No Unity entry in github/awesome-copilot; cursor.directory Unity rules are generic C# style.
- Unity roadmap: Unity CLI + Pipeline (July 2026) is the official agent path; `unity mcp` replaces the Assistant MCP; Unity 6.6 defaults Fast Enter Play Mode; Unity 7 preview Dec 2026, release Q1 2027, positioned around agent collaboration; CoreCLR migration (6.7+) may affect bridges.
- Policy: Unity ToS updated 2026-06-30 (automated tools act under the account holder's responsibility); Asset Store allows AI-generated content with disclosure and bans training on Store assets (2025-08-06); Unity AI Guiding Principles page exists. Nothing restricts a hobby project.
- This skill's repo-independent rules were written against the AGENTS.md of a Unity 6 game project (Humble Object, importer-first, .meta handling, save-data risk), which already encodes them.

## Open questions

- Which skill pack, if any, gains real install counts on skills.sh (only Unity-Technologies shows numbers so far).
- Does Unity publish agent-facing guidance (an `llms.txt`, an "AI in Unity" manual page) beyond the CLI skill?

## Search plan

Four tracks; every refresh runs at least one query on each (scope each to the period since the last refresh; add the year). Protocol §4 explains the tracks and how tooling findings are judged.

Subject (the goal and the latest thinking on reaching it):

- `unity.com/blog agents OR "ai agents" editor <month year>`; `unite <year> keynote recap ai`
- `unity.com/legal` and `support.unity.com` "AI" policy pages (diff against the last refresh)

Tooling (skills, plugins, MCP servers, scripts, knowledge graphs built for this subject):

- `path:SKILL.md unity` on GitHub code search sorted by recently updated; `npx skills find unity`; skills.sh unity; github.com/Unity-Technologies/skills commits; nowsprinting/unity-coding-skills releases
- `https://registry.modelcontextprotocol.io/v0/servers?search=unity`; `awesome-copilot unity`; cursor.directory unity

Practice (how others use AI agents on this goal, and everything in between):

- `site:discussions.unity.com "claude code" OR cursor OR codex workflow <year>`; hn.algolia.com `unity "claude code"` by date; r/Unity3D `agent` with a date filter
- `"unity" agent "yaml" prefab scene generate editor script <year>`

Testing (how the job is verified and what checkers exist):

- `site:arxiv.org unity agent verification replay <year>`; `GameDevBench`; `unity humble object dotnet test <year>`
- `unity test framework play mode screenshot diff agent <year>`

Best sources (primary first): unity.com/blog, discussions.unity.com (dated threads), the skill repos on GitHub, arXiv cs.SE. Noisy: Medium (403), YouTube, generic "AI game dev" listicles.

## Findings log

### R-20270102-1 · 2027-01-02 · Subject: what Unity makes of an FBX from Blender
- Summary: question from Spencer Grey, *Mind-Melding Unity and Blender for 3D Game Development* (2021), ch. 6, 7 and 13, whose two recipes for animated doors differ. Measured: 15 small scenes with known world positions, exported from Blender 5.2.1 with up to 9 settings, imported in Unity 6000.6.8f1 as they are, with Bake Axis Conversion and with Preserve Hierarchy; corners compared at rest and at three moments of the clip, and a copy placed at (10, 0, 5) played with and without root motion. Nine of the scenes again in 6000.3.10f1: same results.
- Bake Axis Conversion on a Y-up Blender export: root +90 for -90 on X, Blender's front on -Z (14 of 14 scenes). On Z-up exports: root clear (Forward Y) or turned by 180 on Y (Forward -Y), front on -Z. This page had said to switch it on.
- One top object with a clip: its curves are bound to the prefab root, position, rotation and scale together, also when only one of them changes. The placed copy went to the position in the file, lost its own turn of 90 and its double size. Channels with a single key are dropped.
- Preserve Hierarchy or Apply Root Motion: the copy stays. With a root scale of 100 root motion moved it 100 m for 1 m.
- Magnitude: 0.4. Led to C-20270102-1.

### R-20261230-1 · 2026-12-30 · Subject: what a manager loop, structs and Burst save with many objects
- Summary: question from Richard Fabian, *Data-Oriented Design* (2018), ch. 3, 5, 7, 8 and 12 (C++, consoles; its timings were not used). Measured in Windows Mono release players, `-batchmode -nographics`, vsync off, median of 300 frames, five rounds with the variants taking turns, less the frame of an empty scene. 6000.3.10f1 with 1,000 and 10,000 objects (plain loops to 100,000), then 6000.7.1f1 with 3,000 (loops 3,000 and 30,000) and another seed.
- Own `Update()` with a countdown: 0.071 ms at 1,000, 0.215 at 3,000, 0.720 at 10,000. One loop calling a method on the same components: 0.002, 0.007, 0.022. Over a plain array: 0.001, 0.002, 0.008.
- Moving a Transform: own `Update()` 0.105, 0.324, 1.086; one loop with cached Transforms 0.027, 0.073, 0.270; `IJobParallelForTransform` with Burst 0.054, 0.077, 0.128.
- Plain positions at 10,000, 30,000, 100,000: list of shuffled class objects 0.107, 0.351, 4.062; struct array 0.106, 0.318, 1.086; Burst `IJob` 0.005, 0.014, 0.051.
- Removing 1% per frame at 10,000 and 100,000: `RemoveAt` 0.252 and 26.6, `RemoveAll` 0.110 and 1.44, last item into the gap 0.046 and 0.77. Nearest of 10,000: `OrderBy().First()` 0.237, one pass 0.102.
- Not measured: IL2CPP (module not installed), phones, rendering. Not carried over from the book: its advice against dirty flags and booleans; at these sizes the check costs too little to see.
- Magnitude: 0.3. Led to C-20261230-1.

### R-20261229-1 · 2026-12-29 · Subject: what a custom URP shader needs so that every renderer setting draws it
- Summary: test shaders with one fault each were rendered beside URP/Lit on 6000.3.10f1 (URP 17.3) in Forward, Forward+ and Deferred, with ambient occlusion and with depth priming; the finished starter and three of the faults again on 6000.7.1f1 (URP 17.7). (1) A lit pass that is `UniversalForward` only is not drawn in Deferred, but its shadow is. `UniversalForwardOnly` with `DepthNormalsOnly` is right in all three. (2) Without `_CLUSTER_LIGHT_LOOP` no additional light arrives in Forward+; the older `_FORWARD_PLUS` still works on both versions. (3) Forced depth priming without `DepthOnly` hides the object. (4) An error behind a keyword that is off is not in `ShaderUtil.ShaderHasError`; `ShaderData.Pass.CompileVariant` per keyword finds it. (5) A variable in `UnityPerMaterial` without a line in `Properties` turns SRP batching off, by Unity's own verdict; Ilett (Ch. 9) declares a script-driven value that way. (6) Ilett's depth pass (Ch. 7), which includes URP's own, does not compile beside a shared property block. (7) A full-screen shader that does not compile leaves the picture unchanged, not pink. (8) `Fallback` to URP/Lit gives a shader its shadow, but no depth pass: with forced priming it is not drawn; `UsePass` gives both.
- The books disagree on dynamic branches (Pêcheux Ch. 9: slow; Ilett Ch. 13: nearly free on a uniform); not measured. Their post-processing passes predate Render Graph.
- Track: subject
- Sources: own runs (T-20261229-1); Daniel Ilett, *Building Quality Shaders for Unity* (Apress, 2022), Ch. 3, 7-11, 13; Mina Pêcheux, *Become a Unity Shaders Guru* (Packt, 2023), Ch. 4, 9, 10, 12-14; the URP package source
- Magnitude: 0.4 (a new subject for the skill)
- Applied: C-20261229-1

### R-20261223-1 · 2026-12-23 · Subject: what a ScriptableObject asset still holds at the next Play, the next scene and in the build
- Summary: measured with small scratch projects on 6000.3.10f1, 6000.6.8f1 and 6000.7.1f1, two or three Play sessions in one Editor, with and without domain reload, and in a Windows player. (1) Serialized and unmarked private fields keep their value in both settings; `[NonSerialized]` and `readonly` fields, a `Dictionary`, delegates and classes without `[Serializable]` lose it only by a domain reload. Without one Unity calls none of the asset's `OnEnable`, `OnDisable`, `OnAfterDeserialize` between two sessions. (2) A static `SubsystemRegistration` method, `[OnEnteringPlayMode]` (6.6, class must be partial, UAC0031) and a scene object that clears the asset in `OnApplicationQuit`, `OnDisable` or `OnDestroy` leave it clean in both settings. (3) Loading a scene that does not reference the asset unloads it with its values, in the Editor and in the player; a static reference or `DontUnloadUnusedAsset` keeps it in both, a subscription to an Editor event only in the Editor. The book says that such data survives a scene change (p. 48). (4) A list that no code creates is empty after a domain reload and null in the player. (5) The asset file stays clean until something marks the asset dirty; then the values of the last session are saved, and shipped. (6) The manual says no domain reload is the default since 6.6; a project without saved settings still reloaded in batch mode on 6000.6.8f1, and did not on 6000.7.1f1.
- Scanner, checked against projects judged by hand before it ran (frozen copy each time, faults fixed in between): UnityTechnologies/open-project-1: 31 of 33 fields with run state listed, 8 of 21 `STALE` lines wrong, 9 of 10 listeners that stay. PaddleGameSO: 5 of 6, none wrong, 1 of 1 listener. Boss Room: 3 of 3, 26 wrong lines, all for assets of which only copies are played. An inventory tutorial (two stages): 2 of 2, but called stale although the scene clears them at quit, and 0 of 5 listeners inside a plain class; a gun tutorial with a `Clone()` of its own: 7 wrong lines. A skill tutorial with copies: nothing wrong, nothing stale to find.
- The same on six more projects that were new to the script. Round 5: a Zelda-like tutorial game (9 of 9 fields, 1 of 6 `STALE` lines wrong: the listeners of an event asset, which leave by themselves), a hack-and-slash game with generic pools (5 of 6; the miss is a cache that its getter renews), a fighting game (2 of 2, 2 wrong lines: copies made with `Instantiate(x) as IPower`) and a small inventory (1 of 1). `UNLOAD` had 10 useful lines of 23. Round 6, after those fixes: two more Zelda-like games, 20 of 20 fields, 12 `STALE` lines, two of them for a method that nobody calls; one stale value was called `SCENE`, because a door repeats in `Start` what the asset says. Fixed too, as were a partial class whose second file resets it, scripts in UTF-16, and the asset's own `Awake`, which the script took for a reset (the manual says it does not run at Play; not measured here).
- Track: subject
- Sources: own runs (T-20261223-1); Unity Technologies, *Create modular game architecture in Unity with ScriptableObjects* (Unity 6 edition, 2025); https://docs.unity.com/en-us/engine/6000.6/manual/programming-environment/code-reload-serialization/code-reload/code-reloading-editor/domain-reloading
- Magnitude: 0.6 (the domain-reload rule in SKILL.md was wrong for the default of 6.6 and later)
- Applied: C-20261223-1; answers the open question about Fast Enter Play Mode

### R-20261221-1 · 2026-12-21 · Tooling: what a scripted scene build has to respect in Unity 6.3 and 6.7
- Summary: measured in scratch projects on 6000.3.10f1 and 6000.7.1f1 with URP. (1) URP's material import step removes `_EMISSION` unless `globalIlluminationFlags` says the material glows; 6.7 added `RealtimeDirectEmission` (value 8) and checks that one, so code written for 6.3 loses its glow in 6.7 without a message. (2) A saved scene keeps its object IDs only when objects are found and updated; a builder that recreates them changes every ID. Unchanged rebuilds of three different specs left git clean and pictures 0.0% different. (3) `Shader.subshaderCount` includes the fallback, and URP shaders fall back to URP's own pink error shader, so a check for "has a subshader for this pipeline" must count serialized subshaders. (4) `AssetDatabase.SaveAssets` in an open Editor also writes the user's own unsaved assets; `SaveAssetIfDirty` does not. (5) com.unity.pipeline 1.2.0 works in 6000.7.1f1 and does not compile in 6000.3.10f1.
- Track: tooling
- Sources: own runs (T-20261221-1); Unity Scripting API: MaterialGlobalIlluminationFlags, AssetDatabase.SaveAssetIfDirty, Renderer.forceRenderingOff, PrefabUtility
- Magnitude: 0.5 (a new part of the skill; no existing claim changed)

### R-20261218-1 · 2026-12-18 · Tooling: official skills retire the ui router for create-ui; Pipeline 1.0
- Summary: Unity-Technologies/skills published about 20 skill updates since 2026-11-15 and on 2026-12-17 added `retired-skills.json`: `ui`, `ui-uitk`, `ui-ugui`, `ui-imgui` became `create-ui`; `2d-pixel-perfect`, `audio-setup-mixers`, `localization`, `physics-3d-collision`, `setup-multiplayer-services` and the tilemap skills were renamed too. New: `unity-cli` 1.3.0 says to prefer the CLI over the MCP server when a shell exists; `analyze-profiler-captures`, `build-live-game`, `migrate-birp-to-urp`. com.unity.pipeline is stable at 1.0.1. Forum: AI Assistant category quiet on agent workflow since 2026-11-15. Practice: nothing new. Testing: nothing new.
- Track: tooling, subject
- Sources: https://github.com/Unity-Technologies/skills/blob/main/retired-skills.json, https://github.com/Unity-Technologies/skills/commits/main, https://docs.unity3d.com/Packages/com.unity.pipeline@1.0/changelog/CHANGELOG.html
- Magnitude: 0.4
- Applied: C-20261218-1

### R-20261214-1 · 2026-12-14 · Practice: pixel-art icons in Unity UI keep the world's scale
- Summary: a solo developer building a Unity pixel-art game with Claude Code reports that a player spotted the dragged item icon shrunk smoothly to a size that did not match the world's pixels; shrinking with Point filtering broke the drawings, so the icons were made bigger. Unity's manuals give the mechanics: a Screen Space - Overlay canvas renders "without reference to the scene or a camera" (so the Pixel Perfect Camera does not reach it), Scale With Screen Size scales UI at any factor, Reference Pixels Per Unit equal to a sprite's Pixels Per Unit makes one sprite pixel cover one UI unit, Set Native Size sizes an Image to the texture's pixels, sprite Filter Mode Point is "blocky", Bilinear "blurry", and URP's `PixelPerfectCamera.pixelRatio` is a read-only int. Measured on code-drawn sprites with nearest and bilinear sampling: at the world's scale every art pixel keeps its width; 2.5x gives 2- and 3-pixel columns; a 0.75x shrink with Point drops 4 of 16 rows and columns and 19 of 42 outline pixels (held-out 12x12 key: 3 rows and columns, 11 of 34); bilinear blends 51% to 98% of opaque pixels at every scale. Adopted as section 4 of references/pixel-camera.md; not run in a Unity project.
- Track: practice
- Sources: https://www.reddit.com/r/ClaudeGameDev/comments/1yj8lh0/how_im_building_my_game_with_claude_code_and_my/ ; https://docs.unity3d.com/Packages/com.unity.ugui@2.0/manual/class-Canvas.html ; https://docs.unity3d.com/Packages/com.unity.ugui@2.0/manual/script-CanvasScaler.html ; https://docs.unity3d.com/Packages/com.unity.ugui@2.0/manual/script-Image.html ; https://docs.unity3d.com/6000.4/Documentation/Manual/texture-type-sprite.html ; https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@17.0/api/UnityEngine.Rendering.Universal.PixelPerfectCamera.html
- Magnitude: 0.15 (one new section and a pointer; no existing claim changed)

### R-20261212-1 · 2026-12-12 · Subject: interleaved A/B timing with a GPU cool-down gate
- Summary: a solo developer who built a Unity coastal sandbox with an agent (3,300 commits) times two builds alternately (A, B, A, B) because laptop noise was about 2 ms, and waits for the GPU to cool after it throttled at about 75 C and doubled frame times. Adopted as scripts/perf_ab.py, with a drift term fitted with the gap (written fresh; the post has no code). Stub tests: drift 0.5 ms/run, identical builds, sequential 3.221 ms "B slower", alternating 0.224 ms "no difference".
- Track: practice
- Sources: https://www.reddit.com/comments/1yg4zit/
- Magnitude: 0.2 (one new script and procedure line; no existing claim changed)

### R-20261119-1 · 2026-11-19 · Subject: URP Pixel Perfect Camera settings and the Murder engine's pixel camera
- Summary: Unity's 6000.4 manual lists Asset Pixels Per Unit, Reference Resolution, Crop Frame (None, Pillarbox, Letterbox, Windowbox, Stretch Fill), Grid Snapping (Upscale Render Texture or Pixel Snapping) and Filter Mode for Stretch Fill (Retro AA default, Point). No sub-pixel camera offset is documented; Upscale Render Texture snaps movement to art pixels. So Stretch Fill already has a smoothing filter (Retro AA), which corrects the harvest note that called it point-only. Adopted as a recipe, unverified by a run here: sub-pixel offset with a bleed margin (Murder engine, MIT) and sharp-bilinear sampling (Cole Cecil, 2017).
- Track: subject
- Sources: https://docs.unity3d.com/6000.4/Documentation/Manual/urp/2d-pixelperfect-ref.html ; https://docs.unity.com/en-us/engine/6000.0/manual/unity2d/2d-urp/2d-pixelperfect/configure ; github.com/isadorasophia/murder ; colececil.io/blog/2017/scaling-pixel-art-without-destroying-it
- Magnitude: 0.2 (one new reference; no existing claim changed)

### R-20261118-1 · 2026-11-18 · Subject: Unity e-books on version control (2022) and DOTS (Unity 6 edition)
- Summary: Origin: Unity's free e-books *Version control and project organization best practices* (2022) and *Introduction to the Data-Oriented Technology Stack*, Unity 6 edition (2025). Adopted as book rules, unverified by a run here: scenes, prefabs and atlases show as changed after being opened, so commits list only intended files; Git ignores empty folders and orphans their .meta; Visible Meta Files, an ignore list and LFS at setup. DOTS: Burst jobs retrofit into GameObject projects cheaply while moving to Entities is an invasive rewrite; Entities fit large static worlds, heavy unit counts and predicted netcode; DOTS saves CPU only; jobs are not for I/O; Burst excludes managed objects. Noted, not built: Plastic SCM sections (now Unity Version Control) and the e-book's claims about future GameObject/Entities interop, which date.
- Track: subject
- Sources: the two e-books (local copies); notes in technique-harvest ai-docs/books/2022-abmversioncontrolandprojectorganizationinunity-ebook-final and introduction-to-dots-unity-6-edition
- Magnitude: 0.2 (two bullets; no existing claim changed)
- Applied: C-20261118-1

### R-20261113-3 · 2026-11-13 · Subject: Unity C# style guide e-book (Unity 6 edition)
- Summary: Origin: Unity's free e-book on a C# style guide for clean and scalable game code, Unity 6 edition (2025). Adopted as book rules, unverified by a compile check here: file name matches the MonoBehaviour, one per file, ASCII identifiers (non-ASCII can break command-line tools), `[SerializeField] private` over public fields, static/const/readonly not serialized, UI Toolkit names searched across UXML, USS and C#. `[FormerlySerializedAs]` is the standard UnityEngine.Serialization attribute for keeping data across a field rename. Noted, not built: a root `.editorconfig` would need a tested Unity-specific file before the plugin ships one; analyzer warnings (IDE1006 naming and the like) belong in the rung 2 compile check output; the book's m_/k_/s_ prefixes are an older Unity-internal habit that current .NET analyzer defaults do not expect, so follow the repo rather than impose them.
- Track: subject
- Sources: the e-book (local copy); notes in technique-harvest ai-docs/books/unity6-csharp-style
- Magnitude: 0.2 (two bullets; no existing claim changed)
- Applied: C-20261113-3

### R-20261113-1 · 2026-11-13 · Subject: Unity 6000.3 docs for the performance reference (APIs, markers, counters, flags, tools)
- Summary: Confirmed on docs.unity.com 6000.3 pages (the docs.unity3d.com URLs now redirect there): `ProfilerRecorder.StartNew(ProfilerCategory, string, int capacity = 1, ProfilerRecorderOptions)`, usable in release players; `FrameTimingManager.CaptureFrameTimings` and `GetLatestTimings`, always on in development players, Frame Timing Stats for release; counters reference (GC Allocated In Frame unavailable in release players); markers reference (`WaitForTargetFPS`, `Gfx.WaitForCommands`, `Gfx.WaitForPresentOnGfxThread`, `WaitForJobGroupID`, `BehaviourUpdate`, `FixedBehaviourUpdate`, `PreLateUpdate.ScriptRunBehaviourLateUpdate`, `GC.Alloc`, `Profiler.CollectGlobalStats`; `Gfx.PresentFrame` and `Camera.Render` named in its bound-by text). Not on the markers page, so left out: `Gfx.WaitForGfxCommandsFromMainThread`, `Inl_RenderCameraStack`, `FindMainCamera`, `LateBehaviourUpdate`, `Physics.FixedUpdate`. Trap replacements confirmed: `CompareTag`, `Animator.StringToHash`, `Shader.PropertyToID` with `SetFloat(int, float)`, `Renderer.sharedMaterial` (`material` instantiates), `Transform.SetPositionAndRotation`, `Instantiate(original, position, rotation, parent)`, `UnityEngine.Pool.ObjectPool<T>`, `Physics.OverlapSphereNonAlloc` and `RaycastNonAlloc` (OverlapSphere "Allocates memory"), `RaycastCommand.ScheduleBatch`, `Physics.BakeMesh(EntityId, bool)` (int overload obsolete), `Physics.reuseCollisionCallbacks`, `Physics.SyncTransforms`, the `Camera.main` caching note. The `Physics.autoSyncTransforms` page returned 404, so only its settings key is printed. The Burst and `Mathf` trap was dropped (not checked). Tools: Performance Testing 3.7.0 (`Measure.Frames`, `Measure.Method`, `Measure.ProfilerMarkers`, `[Performance]`); Project Auditor 3.2.0 for 6000.0+, in the Editor from 6.4; the Frame Debugger lists events and gives an SRP Batcher Batch cause; Build Profiles hold Development Build and Deep Profiling; the GPU Resident Drawer page says to turn Static Batching off. Origin of the proposals: Unity's free Unity 6 e-books on profiling and on console and PC optimization.
- Track: subject
- Sources: https://docs.unity.com/en-us/engine/6000.3/manual/unity-editor/command-line-arguments/editor, https://docs.unity.com/en-us/engine/6000.3/script-reference/unity/profiling/profilerrecorder, https://docs.unity.com/en-us/engine/6000.3/script-reference/unity/profiling/profilerrecorder/startnew, https://docs.unity.com/en-us/engine/6000.3/script-reference/unityengine/frametimingmanager, https://docs.unity.com/en-us/engine/6000.3/manual/analysis/profiler/markers, https://docs.unity.com/en-us/engine/6000.3/manual/analysis/profiler/counters-reference, https://docs.unity.com/en-us/engine/6000.3/manual/materials-and-shaders/shaders/shader-troubleshooting/shader-reducing/shader-variants/shader-how-many-variants, https://docs.unity3d.com/Packages/com.unity.test-framework.performance@3.7/manual/taking-measurements.html, https://docs.unity3d.com/Packages/com.unity.project-auditor@3.2/manual/index.html
- Magnitude: 0.4 (new reference; no existing claim changed)
- Applied: C-20261113-2

### R-20261113-2 · 2026-11-13 · Testing: headless capture run on Unity 6000.3.10f1
- Summary: A throwaway empty project (`-batchmode -createProject`, about 50 s) got one MonoBehaviour that starts 14 `ProfilerRecorder`s and writes them, plus `FrameTimingManager` timings, to `Logs/perf-counters.txt` after 150 frames. A batchmode `-executeMethod` run entering Play mode with `-profiler-enable -profiler-log-file` took 19 s and wrote the counters and a 30.3 MB `.raw`. A development Windows player built by `BuildPipeline.BuildPlayer` (24 s) and run with `-batchmode -profiler-enable -profiler-log-file x.raw -profiler-capture-frame-count 100` exited after 2 s with a 2.29 MB `.raw` and the counters. Player: CPU Main Thread Frame Time median 13.4 microseconds, GC Allocated In Frame 0 B, System Used Memory 204 MB, GC Reserved 0.79 MB. Editor Play mode: main thread median 0.142 ms, GC Allocated In Frame 13,656 B every frame, System Used Memory 703 MB. Render-thread, GPU and draw-call counters read 0 in both (batchmode does not render); `Count` reached 28 to 30 samples with capacity 120. The build log had 48 `Compiling shader` blocks with the variant lines quoted in the headless skill.
- Track: testing
- Sources: local run 2026-11-13 on the development machine
- Magnitude: 0.3
- Applied: C-20261113-2, unity-agent-headless C-20261113-1

Newest first. One entry per material finding; a quiet refresh gets one entry saying so. `Track` is subject, tooling, practice, or testing.

### R-20261103-1 · 2026-11-03 · Tooling: official Unity plugin for Claude Code, skills repo at about 29 skills, install counts
- Summary: Unity-Technologies/unity-agent-plugin (`/plugin install unity@unity-agent-plugin`) bundles the official skills (skills only; Editor control via Unity CLI). The skills repo added about 26 skills in four batches (2026-10-22 to 10-30). skills.sh: unity-cli 9.3K, unity-package-management 8.0K, gamedev-skills about 7.5K each, wshobson unity-ecs-patterns 12.3K. Testing: arXiv 2605.07342 (Mage) grades LLM-made Unity scenes on several axes, not a drop-in harness. Subject: no staff announcements on discussions.unity.com since 2026-10-11 (announcements RSS at /c/announcements/9.rss 404s; use /latest.json or the tools-ai tag); no AI-policy change; Unity 7 beta December 2026. Practice: one unconfirmed issue-tracker lead (Claude Code via the AI Gateway).
- Track: tooling, testing, subject
- Sources: https://docs.unity.com/en-us/ai/unity-plugin/claude-code.md, https://github.com/Unity-Technologies/skills/commits/main, https://skills.sh/api/search?q=unity, https://arxiv.org/pdf/2605.07342, https://discussions.unity.com/tag/tools-ai/159558
- Magnitude: 0.45
- Applied: C-20261103-1

### R-20261101-2 · 2026-11-01 · Subject: ML-Agents config and component names for the training checklist
- Summary: Docs (release 23): `Stacked Vectors` on Behavior Parameters; rewards per decision in [-1,1]; `Agent.OnEpisodeBegin()`; `Demonstration Recorder` component; `trainer_type` of `ppo` (default), `sac` or `poca`; `reward_signals` keys `curiosity`, `gail` (with `demo_path`) and `rnd`; `behavioral_cloning` section with `demo_path`; `self_play` with `save_steps`, `swap_steps`, `window`, `play_against_latest_model_ratio`, ELO from a +1/0/-1 final reward; `--num-envs=<n>`; `engine_settings` `time_scale` and `no_graphics`.
- Track: subject
- Sources: https://github.com/Unity-Technologies/ml-agents/blob/release_23/docs/Training-Configuration-File.md, .../Learning-Environment-Design-Agents.md, .../Training-ML-Agents.md
- Magnitude: minor
- Applied: C-20261101-5 (references/game-design.md)
### R-20261101-1 · 2026-11-01 · Subject: AI navigation names for the game-design AI note
- Summary: `NavMeshAgent.SetAreaCost(int areaIndex, float areaCost)` in Unity 6; costs reset to the defaults when the agent is disabled and re-enabled. AI Navigation 2.0 `NavMeshLink` lives in `Unity.AI.Navigation` with `bidirectional` (old `biDirectional` obsolete), `width`, `startPoint`/`endPoint`, `startTransform`/`endTransform`, `costModifier` (old `costOverride` obsolete; negative uses the area cost) and `area`. Design rules from Millington, AI for Games, 3rd ed. (ch. 2, 4, 6, 8, 10, 11), restated in this skill's own words.
- Track: subject
- Sources: https://docs.unity.com/en-us/engine/6000.0/script-reference/unityengine/ai/navmeshagent/setareacost, https://docs.unity3d.com/Packages/com.unity.ai.navigation@2.0/api/Unity.AI.Navigation.NavMeshLink.html; Millington (reading notes kept outside the repository)
- Magnitude: minor
- Applied: C-20261101-2 (references/game-design.md)
### R-20261023-1 · 2026-10-23 · Subject: Cinemachine 3 component names, scripting define symbols, game-design rules for the new reference
- Summary: Cinemachine 3 moved to the `Unity.Cinemachine` namespace and added new component types with clearer names (the docs say they are new types, not renames): `CinemachineCamera` (was `CinemachineVirtualCamera`), `CinemachineFollow` (Transposer), `CinemachinePositionComposer` (Framing Transposer), `CinemachineRotationComposer` (Composer), `CinemachineDeoccluder` (Collider), `CinemachineConfiner2D` and `CinemachineConfiner3D` (Confiner), `CinemachineThirdPersonFollow` (3rdPersonFollow); true renames are only `CinemachineThirdPersonAim` and `CinemachineSequencerCamera` (was BlendListCamera). 3.1.5 is the release listed for Unity 6.2. Custom scripting symbols: a `csc.rsp` in Assets, Player Settings > Other Settings > Script Compilation > Scripting Define Symbols (Apply), or Build Profiles > Build Data > Scripting Defines; `PlayerSettings.SetScriptingDefineSymbols` takes effect after a recompile. `DEVELOPMENT_BUILD` is a built-in symbol for players built with Development Build; `Debug.isDebugBuild` is the runtime check. Design rules from Rogers, *Level Up!* 3rd ed. (Levels 4-13 and 19, Bonus Levels 1-5), restated in this skill's own words; the numbers in them are the book's rules of thumb, marked heuristic. The page's two C# blocks compile against the Unity 6000.6.6f1 Editor's UnityEngine, Physics, NUnit and TestRunner assemblies (C# 9).
- Track: subject
- Sources: https://docs.unity3d.com/Packages/com.unity.cinemachine@3.1/manual/whats-new.html, https://docs.unity3d.com/Packages/com.unity.cinemachine@3.1/manual/CinemachineUpgradeFrom2.html, https://docs.unity3d.com/Manual/com.unity.cinemachine.html, https://docs.unity3d.com/6000.2/Documentation/Manual/custom-scripting-symbols.html, https://docs.unity3d.com/6000.2/Documentation/Manual/scripting-symbol-reference.html; Rogers, *Level Up!* (reading notes kept outside the repository)
- Magnitude: minor (new reference)
- Applied: C-20261023-1 (references/game-design.md, SKILL.md Step 4)
### R-20261017-1 · 2026-10-17 · Subject: importing 3D models into Unity 6.6 (import settings, LOD, texture packing, batching, collision)
- Summary: the unversioned manual is Unity 6.6 (built 2026-10-16). FBX is Unity's import chain; `.blend`, `.ma`, `.max`, `.c4d` import only with the program installed. Model tab: Read/Write off by default, Optimize Mesh Everything by default, Mesh Compression Off to High, Bake Axis Conversion, Generate Lightmap UVs writes `Mesh.uv2` ("UV1"), authored lightmap UVs in 0-1 with margins and no overlaps; a Mesh LOD section (generated at import into the index buffer, at least 256 triangles, about half per level; static batching, particles and VFX Graph draw LOD0; skinned meshes simplified without regard to weights; cross-fade needs the GPU Resident Drawer). LOD Group from `_LOD0.._LODn` names. Rig: Humanoid needs at least 15 bones; Standard 4 bone weights; Optimize Game Objects. Convex MeshColliders are limited to 255 triangles. URP Lit smoothness from the Metallic map alpha by default; HDRP mask map R metallic, G occlusion, B detail mask, A smoothness, sRGB off. Draw calls in URP/HDRP: enable the SRP Batcher and the GPU Resident Drawer, disable per-material GPU Instancing and static batching (incompatible with the GPU Resident Drawer); the Built-in pipeline is deprecated, supported through 6.7 LTS. glTFast 6.14.1 (`com.unity.cloud.gltfast`) is the default `.gltf`/`.glb` importer; its editor import does not yet use the default Lit or Standard materials; two UV sets in its shaders; Draco, KTX2 and meshopt via companion packages. `OnPreprocessModel` with `GetVersion()` for import automation. ProBuilder docs at 6.1.
- Track: subject
- Sources: https://docs.unity3d.com/Manual/3D-formats.html, https://docs.unity3d.com/6000.2/Documentation/Manual/FBXImporter-Model.html, https://docs.unity3d.com/Manual/LightingGiUvs-GeneratingLightmappingUVs.html, https://docs.unity3d.com/Manual/lod/mesh-lod-introduction.html, https://docs.unity3d.com/Manual/lod/mesh-lod-generator.html, https://docs.unity3d.com/6000.2/Documentation/Manual/importing-lod-meshes.html, https://docs.unity3d.com/6000.2/Documentation/Manual/FBXImporter-Rig.html, https://docs.unity3d.com/Manual/ConfiguringtheAvatar.html, https://docs.unity3d.com/Manual/class-MeshCollider.html, https://docs.unity3d.com/Manual/urp/lit-shader.html, https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@17.2/manual/Mask-Map-and-Detail-Map.html, https://docs.unity3d.com/Manual/optimizing-draw-calls-choose-method.html, https://docs.unity3d.com/Manual/urp/gpu-resident-drawer.html, https://docs.unity3d.com/Manual/static-batching.html, https://docs.unity3d.com/Manual/SRPBatcher.html, https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.14/manual/features.html, https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.14/manual/ImportEditor.html, https://docs.unity3d.com/ScriptReference/AssetPostprocessor.OnPreprocessModel.html
- Magnitude: minor (new reference)
- Applied: C-20261017-2 (references/3d-models.md)

### R-20261011-1 · 2026-10-11 · Subject, tooling, practice, testing: ToS agentic-access clauses, Unity 7 alpha, skill-pack adoption, Unity Insight
- Summary: the 2026-06-30 Terms section 17.2 (ff) and (gg) limit AI agents and MCP clients to "Authorized Agentic Access" that Unity runs or designates, revocable; Unity's support account (informal, Reddit) says this covers cloud services, the Asset Store and online APIs, and local Editor use is fine; no official FAQ. Unity 7 public alpha (2026-10-05; preview December, release early 2027): CoreCLR only, code reloads instead of domain reloads, text-serialized assets start with a `%UNITY` format-version directive that older Editors refuse; MSBuild compilation experimental in 6.7. Skill packs: Unity-Technologies/skills `unity-cli` 7,286 installs (about 5.8K on 2026-09-22), 1,063 stars, `unity-pipeline` and 2D skills added 2026-10-08, no outside PRs; gamedev-skills 74 skills, about 3.5K installs each, 1,419 stars; Nice-Wolf 20 skills. Practice: arXiv 2609.27585 "Unity Insight" (a code-and-asset index through `.meta` GUIDs) cut tokens 53% and time 52% on 28 questions (one run each; code unreleased). Testing: GameDevBench is Godot only; no Unity agent benchmark.
- Track: subject, tooling, practice, testing
- Sources: https://roboin.io/article/en/2026/07/02/unity-denies-concerns-over-ban-on-third-party-ai/, https://discussions.unity.com/t/unity-7-0-alpha-is-now-available/1738310, https://unity.com/releases/editor/alpha/7000.0.0a7, https://skills.sh/api/search?q=unity, https://github.com/Unity-Technologies/skills/commits/main, https://arxiv.org/abs/2609.27585, https://arxiv.org/pdf/2609.23142
- Magnitude: 0.35
- Applied: C-20261011-1 (SKILL.md Step 4 pointers and roadmap; Step 5 terms)

### R-20260906-4 · 2026-09-06 · Practice: agent test hygiene from a no-experience Unity project (r/ClaudeAI thread)
- Summary: A widely upvoted r/ClaudeAI post (2026-09-06, "Day 5 of making a cozy game", Unity via Claude Desktop, no dev background) and its comments. The OP's process matches this skill's ladder: small scoped updates, git rollback for every change, a ~150-item check pass after each change with screenshots as evidence, and the human re-checking the screenshots. Two cautions from an experienced commenter were the actionable part: an agent told "add tests" produces tautological tests that catch nothing, and when tests break the agent tends to call them "pre-existing" so red tests accumulate and get ignored. Added as a Step 2 rule. The OP's model mix, costs, and 3D pipeline (Gemini images, Meshy, Blender scripts) are self-reported and not relevant to a verification skill; not recorded.
- Track: practice
- Sources: an r/ClaudeAI post and a reply from an experienced commenter, 2026-09-06 (thread text supplied by the user; not fetched)
- Magnitude: 0.2
- Applied: C-20260906-2

### R-20260906-3 · 2026-09-06 · Verification research and headless-test practice
- Summary: gamedev.center pattern for linking Unity sources into a .NET NUnit project; Unity Discussions on Humble Object; arXiv replay/verification papers and GameDevBench. Applied as the ladder and the "not a drop-in harness" note.
- Track: testing
- Sources: https://gamedev.center/run-unity-tests-faster-dotnet/, https://discussions.unity.com/t/humble-object-pattern-unit-testing-compatibility-vs-integration-test-compatibility/606262, https://arxiv.org/abs/2603.07101, https://arxiv.org/html/2608.25518, https://arxiv.org/html/2602.11103v2
- Magnitude: n/a (initial)
- Applied: C-20260906-1

### R-20260906-2 · 2026-09-06 · Skill packs for Unity agents, ranked
- Summary: Unity-Technologies/skills, nowsprinting/unity-coding-skills (and the archived predecessor), Nice-Wolf-Studio, gamedev-skills, Besty0728, The1Studio. No awesome-copilot Unity entry. Applied as the pointers section.
- Track: tooling
- Sources: https://github.com/Unity-Technologies/skills, https://github.com/nowsprinting/unity-coding-skills, https://github.com/nowsprinting/claude-code-settings-for-unity, https://github.com/Nice-Wolf-Studio/unity-claude-skills, https://github.com/gamedev-skills/awesome-gamedev-agent-skills, https://github.com/Besty0728/Unity-Skills
- Magnitude: n/a (initial)
- Applied: C-20260906-1

### R-20260906-1 · 2026-09-06 · Practitioner consensus, Unity roadmap, and AI policy
- Summary: Unity Discussions threads on CLI/MCP/agent workflows (YAML emission unreliable; editor scripts win); Unite Seoul 2026 recap (6.6 Fast Enter Play Mode default, Unity 7 timeline); ToS 2026-06-30 and Asset Store AI policy.
- Track: practice
- Sources: https://discussions.unity.com/t/cli-mcp-ai-ide-chatgpt-codex-cursor-antigravity-claude-code-windsurf-next-steps-for-unity-workflow-automation/1705679, https://discussions.unity.com/t/i-made-a-reference-doc-to-help-ai-agents-claude-cursor-use-the-unity-cli-mcp/1733846, https://unity.com/blog/unite-seoul-keynote-2026-recap, https://unity.com/legal, https://support.unity.com/hc/en-us/articles/16456407029524
- Magnitude: n/a (initial)
- Applied: C-20260906-1
