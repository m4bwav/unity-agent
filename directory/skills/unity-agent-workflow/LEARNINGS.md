# Learnings: unity-agent-workflow

Procedural lessons for [SKILL.md](SKILL.md). Research findings live in [RESEARCH.md](RESEARCH.md); every change is logged in [CHANGELOG.md](CHANGELOG.md); test runs in [TESTS.md](TESTS.md); state in `evergreen.json`. Format and write-time gate: MAINTENANCE.md (LEARNINGS-FORMAT). Retired entries go to LEARNINGS-ARCHIVE.md with a reason.

Write an entry the moment a real signal happens: a user correction, the same error twice, a discovered workaround, an environment fact, a stated preference, a failed test or a failure in use. Check existing entries first (add / update / retire / none). Trigger and Hypothesis are required. Promote after three confirmations; retire when harmful > helpful.

## Active

### L-001 · 2026-09-06 · A repo's "dotnet test works" claim can be false on a given machine
- Trigger: The AGENTS.md of a Unity 6 game project describes `dotnet test` as the fast loop, but on the development machine on 2026-09-06 no .NET SDK was installed and the command failed; the rule's evidence lived on another machine.
- Hypothesis: instruction files record what worked where they were written; toolchain presence is an environment fact, not a repo fact.
- Rule: before promising a verification rung, run the probe (unity-agent-cli) and confirm the tool exists here; report a missing rung instead of skipping silently.
- Evidence: SKILL.md §Step 2 ladder; unity-agent-headless:L-002
- Scope: global
- Status: promoted (C-20260906-1) · helpful 1 · harmful 0 · last_confirmed 2026-09-06

### L-002 · 2026-10-06 · `hand-written-sprite-meta`: a hand-written sliced-sprite .meta must keep every identity Unity stores in it
- Trigger: a settlement game's asset skills (seen 2026-10-06) write sprite-sheet `.meta` files by hand with the Editor closed, for crop growth strips, animal sheets and animated building tiles, and record what made them import cleanly and keep tiles and animations working after a sheet was regenerated.
- Hypothesis: tiles, animation clips and prefabs reference a sprite by the texture's GUID plus the sprite's `internalID` (its fileID), and code that sorts frames by name sees the names in the `.meta`; a regenerated `.meta` with new values breaks every reference silently, and a per-frame tight rect moves a center pivot from frame to frame.
- Rule: start from a neighbour's `.meta` of the same kind. New file: a fresh 32-hex GUID (`python -c "import uuid; print(uuid.uuid4().hex)"`), grepped across the repo for a collision. Multiple-sprite mode (`spriteMode: 2`): rename every sprite in both `internalIDToNameTable` and the `spriteSheet.sprites` list, give them sequential `internalID`s that match the name table and a unique 32-hex `spriteID` each, and give every frame of one animation the same rect size (the union of the frames' bounds) so a center pivot does not bob. Regenerating an existing sheet: change the image only, keep the GUID and every `internalID`. Single-sprite textures expose their sprite as fileID `21300000`. Write LF endings with a trailing newline, then let the Editor import it and prove the import by loading the asset (unity-agent-cli:L-011).
- Evidence: the game's crop, building and animal sprite skills (recorded there as importing cleanly); SKILL.md §Step 3 (.meta rule)
- Scope: global
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-10-06

### L-003 · 2026-10-23 · `setting-sources-isolates-branch-skills`: a headless eval of a branch copy must not also load the installed copy
- Trigger: evaluating this skill from a git worktree on a machine whose user skills folder links the same five skills from the main clone; with plain `--plugin-dir` both copies would load and the model could pick the old one.
- Hypothesis: `claude -p --setting-sources project` skips the user tier, user skills folder included; with `--plugin-dir <worktree>` only the branch's `unity-agent:*` skills load, and without it the baseline arm has no Unity skill at all.
- Rule: run branch evals with `--setting-sources project` (plus `--plugin-dir` in the skill arm) from an empty folder, and check the `init` event's `skills` list once before the batch.
- Evidence: T-20261023-1 (init listed only `unity-agent:unity-agent-*`; the baseline arm listed none)
- Scope: global
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-10-23

### L-004 · 2026-12-21 · `scene-tests-need-parented-and-nested-cases`: a scene builder that passes on flat scenes fails on parented ones
- Trigger: the first version of unity_scene.py passed every check on scenes whose objects were siblings. A separate review with its own scenes then found 15 defects, the worst being that an object with a child was measured together with the child, so each rebuild made the parent smaller.
- Hypothesis: the author's fixtures share the author's assumptions; sizes, materials and overrides only go wrong once objects are parented, nested in prefabs, or set by a variant.
- Rule: test scene and prefab code on a child resting on its parent, a prefab in a prefab, a variant, two objects with one name, a scene that is a single prefab, and a project in the other render pipeline. Have someone who did not write it choose the cases.
- Evidence: T-20261221-1; scripts/UnityAgentScene.cs (`Own`, `ReportInstances`, `Units`)
- Scope: global
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-21

### L-005 · 2026-12-21 · `reading-yaml-misses-spatial-faults`: reading a scene file finds broken references, not objects in the wrong place
- Trigger: asked to list every fault in a scene of 97 objects, the skill without the scene script found 4 of 6 in both runs. It read the YAML and missed the barrel in a wall and two crates in one spot; one run stated there were no duplicates.
- Hypothesis: positions in the file are relative to parents and say nothing about size, so an overlap has to be computed from world bounds or seen in a picture.
- Rule: for "what is wrong in this scene" run `unity_scene.py inspect`, and read the "worth a look" list line by line. On a scene of about ten objects reading the file is just as good.
- Evidence: T-20261221-1 (action-4)
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-21

### L-006 · 2026-12-23 · `name-the-script-in-the-description`: a skill that has the right tool stays closed until its description says so
- Trigger: a new page and a script that lists stale asset fields were in the skill, and four fresh sessions that were asked for exactly that list never opened it, two of them with a description that named the subject. Like two sessions with the old skill they read the code and found 2 to 7 of 14 fields.
- Hypothesis: for a question that looks answerable by reading code the model starts reading; a topic in the description does not change that, the promise of a tool that does the job does.
- Rule: when a skill gains a script, put what it gives into the description in the user's words ("which asset fields do (a script lists them)") and run the question once without naming the skill. Tests whose prompt names the skill say nothing about this.
- Evidence: T-20261223-1 (trigger-8: 0/2 with the topic, 2/2 and 3/3 with the script named; action-8: 14 of 14 fields twice)
- Scope: global
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-23

### L-007 · 2026-12-29 · `no-shell-timeout-around-unity`: a shell time limit ends the script and leaves Unity holding the project
- Trigger: `timeout 170 python unity_scene.py ...` ran out during the first import of a new URP project. Python ended, Unity stayed as a process that could not be ended any more, and its project could not be opened again.
- Hypothesis: the shell ends only the program it started; Unity is a child of that program, and one that is cut off in the middle of an import does not close.
- Rule: give the time limit to the script (`unity_scene.py --timeout`, `unity_headless.ps1 -TimeoutSec`), which ends Unity itself, and run the first import of a new project in the background: it takes minutes.
- Evidence: the session behind C-20261229-1
- Scope: global
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-29
