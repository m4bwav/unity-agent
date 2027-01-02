# Changelog: unity-agent-workflow

Every change to [SKILL.md](SKILL.md) and its companions, newest first, each with the reason. Reasons cite findings in [RESEARCH.md](RESEARCH.md) (`R-`), lessons in [LEARNINGS.md](LEARNINGS.md) (`L-`), and test runs in [TESTS.md](TESTS.md) (`T-`). State in `evergreen.json`. Protocol: MAINTENANCE.md.

Entry shape: `### C-YYYYMMDD-n · date · one-line summary`, then `because:` (IDs or "user request"), `files:` (file and section), and a sentence on what changed. Cite section headings, not line numbers.

### C-20270102-1 · 2027-01-02 · Files from Blender: what goes wrong at the import, and Bake Axis Conversion corrected (1.5.2)
- because: R-20270102-1 (source of the question: Spencer Grey, *Mind-Melding Unity and Blender for 3D Game Development*, 2021)
- files: references/3d-models.md (row Bake Axis Conversion, new section "Files from Blender")

The page advised Bake Axis Conversion for a Blender file whose root is turned. Measured, that leaves the root turned and makes the model face backwards. The new section names the four faults of such files, each with its sign and its remedy.

### C-20261230-1 · 2026-12-30 · What a rewrite for many objects buys, measured (1.5.1)
- because: R-20261230-1 (source of the question: Richard Fabian, *Data-Oriented Design*, 2018)
- files: references/performance.md (step 4 of the procedure, two rows in the trap list, new section "Many objects: what a rewrite buys")

The page named suspects but not their size, and nothing on `Update()` per object. The table says when a manager loop, structs or a Burst job pay, and below which number of objects none of them does.

### C-20261229-1 · 2026-12-29 · Custom URP shaders: shaders.md, UrpStarter.shader and `unity_scene.py shaders` (1.5.0)
- because: R-20261229-1, T-20261229-1, T-20261229-2 (sources: Daniel Ilett, *Building Quality Shaders for Unity*, 2022; Mina Pêcheux, *Become a Unity Shaders Guru*, 2023)
- files: references/shaders.md and scripts/UrpStarter.shader (new), scripts/unity_scene.py and scripts/UnityAgentScene.cs (command `shaders`; an extra path is refused instead of ignored), SKILL.md (description; Step 3 links the page), evals/evals.json (trigger-9, decoy-8, action-9), tests/test_unity_scene.py (repo root)

The skill had nothing on writing a shader. A shader with one lit pass looks finished, and then has no shadow, no lamps in Forward+, or is not drawn at all in Deferred. The command compiles every pass with every keyword, reads the project's renderers and names what the shader leaves out; the starter has it all.

### C-20261223-1 · 2026-12-23 · Values that outlive Play: play-state.md and unity_playstate.py (1.4.0)
- because: R-20261223-1, T-20261223-1, L-006 (source: Unity Technologies, *Create modular game architecture in Unity with ScriptableObjects*, 2025)
- files: references/play-state.md and scripts/unity_playstate.py (new), SKILL.md (description; Step 3, domain reload), references/game-design.md (event channels), evals/evals.json (trigger-7, trigger-8, decoy-7, action-7, action-8), tests/test_unity_playstate.py (repo root)

The skill said that every Play-mode entry clears static state. That is no longer the default since Unity 6.6, and it was never true for the fields of a ScriptableObject asset. The page has the measured table (what the second Play, a scene without the asset and the build find), a class that starts fresh in all of them, and how to prove it. The script lists the asset fields that game code writes and says who resets each one. The description names both, because sessions did not open the skill for such a question.

### C-20261221-1 · 2026-12-21 · Scenes: build, change, picture and inspect them with unity_scene.py (1.3.0)
- because: T-20261221-1, R-20261221-1, L-004, L-005
- files: scripts/unity_scene.py and scripts/UnityAgentScene.cs (new), references/scenes.md (new), SKILL.md (description; Step 3 links the page), evals/evals.json (trigger-5, trigger-6, decoy-5, decoy-6, action-3 to action-6), tests/test_unity_scene.py (repo root)

The skill said to write an editor script for scene work and left the rest to the agent. The script now does it through the Editor API: a JSON spec becomes a scene and stays the same scene when built again, a prefab or material edit reports which copies follow, pictures say which objects can be seen in them, and an inspection finds broken, hidden, doubled and overlapping objects. It uses batch mode or the open Editor, and stops when the open Editor cannot be used safely.

### C-20261218-1 · 2026-12-18 · Official skill list: create-ui replaces the ui router
- because: R-20261218-1
- files: SKILL.md (tooling bullets, Unity-Technologies/skills), RESEARCH.md
- Names `create-ui` and the retired-skills map in place of the `ui` router skills; skill count brought to about 40.

### C-20261214-1 · 2026-12-14 · references/pixel-camera.md: pixel-art icons in the UI keep the world's scale (1.3.0)
- because: R-20261214-1 (https://www.reddit.com/r/ClaudeGameDev/comments/1yj8lh0/)
- files: references/pixel-camera.md (intro, recipe 2 step 4, new section 4), SKILL.md (Step 3, pixel art pointer)

### C-20261212-2 · 2026-12-12 · references/entities.md: quiet Entities bugs and a live check (1.2.25)
- because: book harvest (Daniel Buckley and Pablo Farias, Unity 6 ECS Fundamentals, ch. 2-6)
- files: references/entities.md (new), SKILL.md (DOTS rule links it)

The DOTS rule steered agents away from Entities but said nothing for projects already on it. The new page lists six bugs that compile and fail quietly (discarded transform results, component copies, NaN from normalize, singleton throws, Random seed 0, one-shot spawners), the rendering package, and a three-point live check after a Baker or system change.

### C-20261212-1 · 2026-12-12 · perf_ab.py: alternating A/B timing with a cool-down gate and noise floor
- because: R-20261212-1 (technique harvest rd-coastal-sandbox)
- files: scripts/perf_ab.py (new), references/performance.md (Procedure step 5), tests/test_perf_ab.py (repo root)

Two builds are compared by alternating runs after a GPU temperature gate; a win needs a gap larger than the drift-corrected A-vs-A spread.

### C-20261121-1 · 2026-11-21 · Capture rounds and view stamps
- because: technique harvest, a public r/ClaudeGameDev write-up of a Unity 6 planet renderer driven by Claude Code (render-judged changes, a location line on every screenshot, agent-written motion tools, floating origin with TAA)
- files: SKILL.md Step 2 (after the state-dump recipe); references/capture-round.md (new)

Visual changes get a before/after capture round with difference images; the view-stamp save and restore evals were checked on a live Unity 6.6 Editor (pose and fov round-trip exactly); the floating-origin TAA note is marked unverified.

### C-20261119-2 · 2026-11-19 · Audio cost and silent-sound checks
- because: book harvest round 6 (Lanham, *Game Audio Development with Unity 5.x*, ch. 11), names checked against the Unity 6000.3 Audio Profiler and mixer manual pages
- files: references/performance.md (Import settings to read; new section Audio: cost and silence), SKILL.md (Step 2 pointer)
- Added the .meta enum values for loadType and compressionFormat with two grep flags, a bypass-by-group audio profiling routine, the expensive-effect list and a fixed silent-sound check order. The book's Audio DSP view is DSP CPU in the Simple view now.

### C-20261119-1 · 2026-11-19 · Pixel camera reference
- because: R-20261119-1 (user request: technique harvest of the Murder engine's pixel camera and sharp-bilinear upscale)
- files: references/pixel-camera.md (new), references/3d-models.md (styles table, Pixel-3D row)
- New reference: Pixel Perfect Camera settings checked against the Unity 6000.4 manual, a sub-pixel camera offset recipe with a bleed margin, and a sharp-bilinear HLSL function; the Pixel-3D row links it.

### C-20261118-1 · 2026-11-18 · Commit hygiene and the DOTS decision
- because: R-20261118-1 (user request: book harvest round 21 of Unity's version control e-book (2022) and Introduction to DOTS, Unity 6 edition; book rules, unverified by a run here)
- files: SKILL.md (Step 3: rules that keep a Unity repo safe for agents)
- Two bullets: stage only intended files, revert incidental re-serialization, no empty folders, repo setup checks; and when to suggest Burst jobs, Entities or nothing.

### C-20261113-3 · 2026-11-13 · C# style rules and safe renames
- because: R-20261113-3 (user request: book harvest of Unity's C# style guide e-book, Unity 6 edition; book rules, unverified by a compile run here)
- files: SKILL.md (Step 3: rules that keep a Unity repo safe for agents)
- New C# style bullet (repo conventions first, five hard rules); the serialized-field bullet gains FormerlySerializedAs and the UXML/USS/C# search for UI Toolkit renames.

### C-20261113-2 · 2026-11-13 · Performance reference and the ladder's performance rule
- because: R-20261113-1, R-20261113-2 (user request: book harvest of Unity's Unity 6 profiling and optimization e-books)
- files: references/performance.md (new), SKILL.md (Step 2: the verification ladder)
- New reference with the procedure, the routes to readable numbers, a marker table, code traps with replacement APIs, settings and import keys read from real Unity 6 files, and how the book conflicts were settled; one ladder paragraph links it.

### C-20261113-1 · 2026-11-13 · Look target loop for visual polish
- because: user request (technique harvest 2026-11-13, r/ClaudeGameDev 1xtv7er: approve an edited screenshot as the target, iterate the scene toward it)
- files: SKILL.md (3D models bullet list)
- One bullet: reference shots, image-edit target, one change per pass scored with tw look; where a fitted LUT lands in HDRP and URP.

### C-20261112-1 · 2026-11-12 · State dump + replay fixture recipe in the ladder
- because: user request (technique harvest 2026-11-12, C-20261112-B: a game writes text state rows diffed against a saved expected file)
- files: SKILL.md (Step 2: the verification ladder)
- One recipe line: text state rows at a timestamp plus a saved expected file, diffed in live and replay modes.

### C-20261108-1 · 2026-11-08 · Unity 2022 by Example: systems row, pooling, state classes, typed events, sensors, greybox
- because: user request (everscout book distillation, Cameron, Unity 2022 by Example, 2024)
- files: references/game-design.md (one-pager, Gameplay architecture traps); references/3d-models.md (Kits, texel density and naming)
- One-pager gains a Systems row; architecture traps gain object pooling, state classes past a few states, typed events unsubscribed in OnDisable (no string-keyed bus), and sensor classes; kits gain greyboxing from a top-down sketch.

### C-20261106-1 · 2026-11-06 · Sfxwright, when installed
- because: user request
- files: SKILL.md (sfxwright note)
- Hand sound effects to sfxwright when present and read its sounds.json; this plugin's own steps stay as the fallback.

### C-20261103-1 · 2026-11-03 · Pointed at Unity's official Claude Code plugin; updated the skill list and install counts
- because: R-20261103-1
- files: SKILL.md (Step 5: tooling worth pointing at), RESEARCH.md

### C-20261101-7 · 2026-11-01 · Game design §9: time-outs and run records (1.2.11)
- because: user request (book learnings, Morales, Grokking Deep Reinforcement Learning, ch. 8, 9, 11, 12; owner-approved); EpisodeInterrupted() checked in ML-Agents Agent.cs on develop, 2026-11-01
- files: references/game-design.md (§9)
- Two items: a time limit ends the episode with EpisodeInterrupted() (MaxStep already does), never EndEpisode() with a death penalty; log steps, compute and wall-clock time per run. The several-seeds rule was already there. Reference page only; evals not re-run.

### C-20261101-6 · 2026-11-01 · Game design §9: when training fails, action design (1.2.10)
- because: user request (book learnings, Graesser and Keng, Foundations of Deep Reinforcement Learning, 2019; owner-approved principles 1, 2, 4, 6, 8, 14)
- files: references/game-design.md (§9)
- Two short lists: debugging a failed run (random baseline, entropy curve, view the observations, tiny scene first, default hyperparameters before tuning) and action design (a branch per control, relative moves, coarse discrete first, mirrored actions, fewest actions). Reference page only; evals not re-run.

### C-20261101-5 · 2026-11-01 · Game design §9: ML-Agents training checklist (1.2.9)
- because: user request (book learnings, Lapan, Deep Reinforcement Learning Hands-On, 3rd ed. 2024; owner-approved rows); R-20261101-2
- files: references/game-design.md (new §9)
- Seven short items: distinguishable observations (Stacked Vectors), per-step rewards within -1..1 and the start action in OnEpisodeBegin, many training areas plus --num-envs and a no_graphics, high time_scale build, PPO with several seeds, curiosity or rnd for sparse goals, Demonstration Recorder with behavioral_cloning or gail, self_play snapshots judged by ELO. Reference page only; evals not re-run.

### C-20261101-4 · 2026-11-01 · Game design: NavMeshObstacle carving and scripted off-mesh links (1.2.8)
- because: user request (book learnings, Palacios, Unity 2018 AI Cookbook, ch. 4; owner-approved rows)
- files: references/game-design.md (AI performance and navigation)
- Two rows beside the NavMeshAgent traps: carve only route-blocking obstacles because carving rebuilds tiles, and traverse drops and jumps by hand (`autoTraverseOffMeshLink = false`, `isOnOffMeshLink`, animation, `CompleteOffMeshLink()`) on `NavMeshLink` from com.unity.ai.navigation rather than the legacy OffMeshLink. Reference page only; evals not re-run.

### C-20261101-3 · 2026-11-01 · Game design: NavMeshAgent traps, sight-check order, legacy bake (1.2.7)
- because: user request (book learnings, Cossu, Beginning Game AI with Unity, 2021; owner-approved rows)
- files: references/game-design.md (AI performance and navigation)
- The book's guard code ends a state on exact position equality, moves an enabled agent with Translate, uses the obsolete Stop() and skips SamplePosition; these rows name the fixes. Reference page only; evals not re-run.

### C-20261101-2 · 2026-11-01 · Game design §5: enemy Awareness and States rows, AI performance and navigation
- because: user request (book learnings, Millington, AI for Games, 3rd ed.; owner-approved rows); R-20261101-1
- files: references/game-design.md (§5 enemy card; new subsection AI performance and navigation)
- Adds Awareness and States rows to the enemy card and a note on staggered and layered AI updates, no allocation mid-level, rough path first, NavMesh area costs per agent type, NavMeshLinks, gizmos for hand-placed points and one `System.Random` per subsystem. Unity names checked in the docs. Reference page only; no trigger or description changed, so the evals were not re-run.

### C-20261101-1 · 2026-11-01 · Game design §4: time controls, delta clamp, tuning panel and gameplay traps
- because: user request (book learnings, Gregory, Game Engine Architecture 2e, 2014; owner-approved rows)
- files: references/game-design.md (§4 Test scenes and debug cheats; new subsection Gameplay architecture traps)
- Adds pause, single-step and 0.25x/4x play through `Time.timeScale` with the menu on unscaled time, the `Time.maximumDeltaTime` clamp (checked against the current Unity scripting reference), a runtime tuning panel, and four traps: components over inheritance, Update order, destroyed objects and `?.`, events queued during iteration. Reference page only; no trigger or description changed, so the evals were not re-run.

### C-20261023-1 · 2026-10-23 · Game design before code: references/game-design.md and a new Step 4
- because: user request (book-learnings track 9, after Rogers, *Level Up!*); R-20261023-1; T-20261023-1
- files: references/game-design.md (new), SKILL.md (description; new Step 4; Steps 4 and 5 renumbered 5 and 6; Output), evals/evals.json (trigger-3, trigger-4, decoy-3, decoy-4, action-2), LEARNINGS.md (L-003)
- New page: the one-pager and the feature-fit check, the beat chart and what to read across it, player metrics in one `PlayerMetrics` ScriptableObject, `_Playground` and `_CombatArena` scenes, cheats compiled out (built-in `DEVELOPMENT_BUILD` or a custom symbol in the development build profile), the enemy card, encounter, fairness and boss rules, the Cinemachine 3 component names with the 2.x names they replaced, a camera checklist with a PlayMode test, the attack matrix as data, and a playtest protocol and questionnaire. Step 4 points at it for game features. The description gained game-design trigger words and lost the repo-setup parenthesis to stay under 1,024 characters; all eight trigger and decoy cases were rerun.
### C-20261017-2 · 2026-10-17 · references/3d-models.md: 3D models from the Unity developer's side
- because: user request: each plugin carries 3D modelling knowledge for its topic and points to polywright; R-20261017-1
- files: references/3d-models.md (new), SKILL.md (Step 3, the 3D-models bullet gains one pointer sentence), RESEARCH.md (R-20261017-1)
- New reference page: formats and importers (FBX chain, glTFast 6.14 limits), Model tab settings, Rig and animation, LOD Group naming and Mesh LOD, URP and HDRP texture packing, Unity 6.6 draw-call guidance (SRP Batcher plus GPU Resident Drawer, static batching off), collision, modelling styles, kits and texel density, naming, AssetPostprocessor, import verification; links polywright's contract and its Unity page. Pointer only in SKILL.md; no trigger or description changed, so the evals were not re-run.

### C-20261017-1 · 2026-10-17 · 3D models come from polywright through its asset folder
- because: user request (polywright HANDOFF owed item 6: siblings call polywright through the folder contract)
- files: SKILL.md (Step 3, new bullet after the content-importer bullet)
- One bullet: when polywright is installed, a model that must be made, found, captured or fixed is requested through polywright's asset-folder contract with the `game-unity` target, and the file named in `manifest.json` is imported from `out/`. Pointer only; no trigger or description changed, so the evals were not re-run.

### C-20261011-1 · 2026-10-11 · Agentic-access terms, Unity 7 alpha facts, skill-pack adoption, benchmark wording
- because: R-20261011-1
- files: SKILL.md (Step 4: skill packs, Unity's agentic path, benchmarks; Step 5: terms), RESEARCH.md (one finding)
- Step 5 names the "Authorized Agentic Access" clauses with Unity's informal reading; Step 4 has install counts and the Unity 7 alpha facts.

### C-20261006-1 · 2026-10-06 · Hand-written .meta rules for sliced sprites; rung 4 commands brought up to Pipeline 0.7
- because: L-002 (a settlement game's sprite-sheet workflows); unity-agent-cli:R-20260922-1 (Pipeline 0.7.0-exp.1 removed `get_console_logs`) and unity-agent-cli L-004 (`screenshot` renders the camera only)
- files: SKILL.md (Step 2 ladder, rung 4; Step 3, .meta bullet), LEARNINGS.md (L-002), evergreen.json (counts)
- The .meta bullet now says a replaced asset keeps its .meta and points at L-002 for hand-written sprite sheets; rung 4 names the commands that exist on current Pipeline versions. Out-of-cycle edit; no trigger changed, so the evals were not re-run.

### C-20261003-1 · 2026-10-03 · Skill-pack command pinned to skills 1.7.0
- because: user request (Claude plugin directory submission)
- files: SKILL.md (skill packs)
- The Claude plugin directory wants every package a launcher runs pinned. `npx skills@1.7.0 add` names the current release (`npm view`, 2026-10-03); its help still lists `add <package>`.

### C-20260922-2 · 2026-09-22 · Description trimmed to the Agent Skills 1,024-character limit
- because: agentskills.io/specification (read 2026-09-22: `description` "Must be 1-1024 characters"); caught by the new `tests/check_skills.py`
- files: SKILL.md (frontmatter description, 1,136 to 1,003 characters)
- Same triggers and sibling routing; dropped the Unity-Technologies/skills mention (the body keeps it) and tightened phrasing. Trigger cases not re-run: the trigger phrases are unchanged.

### C-20260922-1 · 2026-09-22 · Privacy scrub before the repository went public
- because: user request (publish the suite as a public repository); three privacy readers (paths and machines, people and working life, private projects)
- files: RESEARCH.md (Current understanding; R-20260906-4 source line), LEARNINGS.md (L-001), CHANGELOG.md (C-20260906-2), evals/evals.json (a decoy prompt and its note), TESTS.md (T-20260906-1 env), evergreen.json (tests env)
- The private game project, the development machine's name and machine history were generalised ("a Unity 6 game project", "the development machine", `dev-machine`); every id kept.

### C-20260906-2 · 2026-09-06 · Added the "no pre-existing red tests, no tautological tests" rule
- because: R-20260906-4
- files: SKILL.md §Step 2
- New rule paragraph before the compile-check rule. Out-of-cycle edit; schedule unchanged (magnitude 0.2). Mirrored into the source game project's AGENTS.md.

### C-20260906-1 · 2026-09-06 · Created as an evergreen unit (pointer mode) with the AGENTS.md snippet
- because: user request; R-20260906-1, R-20260906-2, R-20260906-3
- files: SKILL.md (all sections), references/AGENTS-snippet.md, RESEARCH.md, LEARNINGS.md, TESTS.md, evals/evals.json, evergreen.json
- Initial version. Tier `moderate`, interval 30d. Verification ladder, agent-safety rules for Unity repos, skill-pack pointers, Unity's AI policy summary, and a paste-ready AGENTS.md snippet.
