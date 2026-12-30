# Tests: unity-agent-workflow

Test runs for [SKILL.md](SKILL.md). Cases live in `evals/evals.json`. A failure that taught something is a lesson in [LEARNINGS.md](LEARNINGS.md); a fix it caused is logged in [CHANGELOG.md](CHANGELOG.md) with `because: T-...`; research it triggered is in [RESEARCH.md](RESEARCH.md); counts and the failing list are in `evergreen.json` under `tests`. Rules: MAINTENANCE.md (testing section) and the plugin's `protocol/TESTING.md`.

A test passes on evidence (a tool call in the trace, a file, a marker, a log line), never on the transcript's claim that something was done.

Entry shape: `### T-YYYYMMDD-n · date · harness · env · passed/total`, then one line per failing case (`id · kind · class · what the evidence showed`), then `led to:` (L-, C-, R- ids or none). Newest first. Budget 150 lines; archive older runs to `TESTS-ARCHIVE.md`.

## Runs

### T-20261229-2 · 2026-12-29 · independent check of `unity_scene.py shaders`, and the new description · Windows 11, Unity 6000.3.10f1, Direct3D 11; headless `claude -p`, two runs a case · holds after two fixes
- 27 shaders from four public repositories (toon, grass, water, wind; not seen while the command was written), each rendered on a sphere in Forward, Forward+, Deferred and forced depth priming. Every opaque shader that a mode did not draw was named for that mode, and none that was drawn. `no-srp-batching` agrees with Unity's verdict; in one shader only once its alpha clip keyword is on, which Unity does not see before. Errors behind keywords: 5 shaders, right on reading the code.
- Edge inputs: empty file, syntax error, no SubShader, fixed function, `Fallback`, `UsePass`, empty folder, wrong path, a project without a pipeline, two quality levels with different renderers. A project with only the 2D renderer was told about missing depth passes: fixed.
- Description: trigger-9 fired 0 of 3 with the first wording and 2 of 2 with this one; trigger-4 (playtest) had lost its word and is back (2 of 2). The other triggers fired, no decoy did. decoy-5 and decoy-6 lacked the `decoy` flag, so a probe counted their silence as a failure.
- Not run: action-9, the command through an open Editor, macOS, Linux, Metal, Vulkan.
- led to: C-20261229-1

### T-20261229-1 · 2026-12-29 · `unity_scene.py shaders` against rendered pictures and Unity's own batching verdict · Windows 11, Unity 6000.3.10f1 and 6000.7.1f1, Direct3D 11 · all planted faults found; no agent run
- Test shaders with one planted fault each: every fault named, nothing said about the sound ones; `no-srp-batching` agrees with Unity's internal compatibility code on every one, on both versions. The project set to Forward+, Deferred and forced depth priming gives the matching error and exit 1.
- Not used while it was written: copies of URP's Lit, Simple Lit, Baked Lit, Unlit and two of its graphs. Two kinds of wrong line (a full-screen graph listed as an object without a shadow; the streaming debug fields that URP puts in the block itself), fixed, then none; one right one (Unlit casts no shadow). Six shaders of a real game: 6 lines, all right on reading the code. A full-screen shader written afterwards had a mistake its author had not seen, and the command named it.
- UrpStarter.shader: nothing reported, and drawn like URP/Lit in all three modes on both versions, also with the vertices moved.
- About 2 s per shader once Unity has started.
- Not run: trigger-9, decoy-8 and action-9 (new), the older cases with the new description, the `shaders` command through an open Editor, macOS, Linux, Metal, Vulkan.
- led to: C-20261229-1

### T-20261223-1 · 2026-12-23 · headless `claude -p` (sonnet, haiku), `--setting-sources project`, the branch's skill as a project skill or by `--plugin-dir`; baseline: the same with 1.3.0 · Windows 11, Unity 6000.6.8f1 and 6000.3.10f1 · 16/17 cases on sonnet, trigger-4 fails with 1.3.0 too
- action-7 (write a shared run state), each answer played twice in the Editor, with and without domain reload, and in a player, once through a scene without the asset. Baseline 1/8 (sonnet 1/4, haiku 0/4); with the page 6/8 (4/4, 2/4). With both rules spelled out in the prompt: haiku 1/4 without, 3/4 with the page, sonnet 4/4 without. All nine sessions that opened the page were right, the three wrong ones had not opened it. These prompts named the skill.
- action-8 (list the stale fields of open-project-1) · six runs that never opened the skill: 2 to 7 of 14 fields, 47 to 91 s, $0.34 to $0.52. Two runs with a description that names the script: 14 of 14, 51 and 52 s, $0.27 and $0.28. The key is a list made by hand, corrected with the script afterwards, so this shows that the script gets used, not how exact it is (that is in R-20261223-1).
- trigger-7 and trigger-8 (new) · 3/3 and 3/3; with the 1.3.0 description 0/2 and 0/2. decoy-7 (new) · 5/5 over three wordings, one of them the final one.
- Older cases, final description: trigger-1, 2, 3, 5 and decoy-1 to decoy-6 once each, right; trigger-6 4/5 (1.3.0: 6/6). trigger-4 0/2 with 1.3.0 and 0/2 with the final one, both on sonnet.
- unity_playstate.py against Unity: its lines for the 28 answers of action-7 and for eight classes written for the purpose agree with what the Editor and the player did in 147 of 148 comparisons; the other one is an answer that only an Editor hook keeps in memory. The fixes made after that run (R-20261223-1, rounds 5 and 6) change none of these 36 verdicts.
- Not rerun: action-1 to action-6, outcome-1 (their part of the skill did not change). Not tested: macOS, Linux Editor, IL2CPP.
- led to: L-006, C-20261223-1

### T-20261221-1 · 2026-12-21 · headless `claude -p` (default model), `--setting-sources project`, `--plugin-dir` on the scene-building worktree; baseline: the same with 1.2.25 · Windows 11, Unity 6000.7.1f1 · 16/16 cases
- Trigger and decoy runs: 3 per case, empty folders, `--max-turns 3`; graded on the Skill calls in the trace. trigger-1 to trigger-6 18/18, decoy-1 to decoy-6 18/18 (decoy-1 called unity-agent-cli, the rest no skill).
- action-3 (build a camp) · with 2/2: all named objects in frame, and building the saved spec again left git clean; 20 and 23 turns, $0.68 and $0.83. Baseline, 1 run: a good scene too, but a rebuild changes every object ID; 33 turns, $1.77.
- action-4 (six planted faults, 97 objects) · with 3/3, each 6 of 6 faults; 13 to 15 turns, $0.44 to $0.50, 118 to 163 s. Baseline 0/2, 4 of 6 both times; 13 and 17 turns, $0.80 and $1.01, about 210 s.
- action-5 (taller crate prefab, 25 instances, one override) · with 2/2, 16 and 21 turns, $0.63 and $0.81. Baseline 2/2, 25 and 26 turns, $1.00 and $1.03.
- action-6 (Editor open, no Pipeline package) · with 1/1: exit 3 in 0.4 s, Editor still running, nothing under Assets/ changed, a checked spec left ready. Baseline 1 run: also stopped, and left an editor script in `Assets/Editor` that had not run.
- Small cases (10 objects: find four faults, change one prefab) pass with and without; the gain there is cost only ($0.43 against $0.57, $0.68 against $1.81).
- Script checks outside the evals: build twice, inspect, prefab edit, and an open Editor (clean, unsaved, Play Mode) in 6000.7.1f1; build twice in 6000.3.10f1 and in the built-in pipeline; one scene of a real game project (inspection clean, nothing changed on disk). Not tested: HDRP, macOS, Linux.
- Not rerun: action-1, action-2, outcome-1 (their part of the skill did not change).
- led to: L-004, L-005, C-20261221-1

### T-20261023-1 · 2026-10-23 · headless `claude -p` 2.1.281 (default model, 3 runs per case), `--setting-sources project`, `--plugin-dir` on the books-9 worktree · Windows 11 native, no Editor running · 27/27
- Each run in its own empty folder (action runs: an empty `Assets/Scripts`); trigger and decoy runs `--max-turns 3`; `--permission-mode acceptEdits`. Grader reads the stream-json trace (Skill calls) and, for action-2, the files left behind: `docs/ONE-PAGER.md` exists and a `.cs` file declares `: ScriptableObject`.
- trigger-1, trigger-2, trigger-3 (plan a twin-stick shooter's first level and enemies), trigger-4 (playtest plan for a platformer) · trigger · 12/12 · `Skill(unity-agent:unity-agent-workflow)` called.
- decoy-1 · 3/3, unity-agent-cli called instead. decoy-2 (ComfyUI sprite), decoy-3 (Roblox waves), decoy-4 (board-game pitch) · 9/9, no Skill call.
- action-2 (set up a fox platformer's run and jump) · with the skill 3/3: every run wrote `docs/ONE-PAGER.md` with the core loop and a `PlayerMetrics` ScriptableObject read by the controller and an engine-free test project (two runs also wrote an editor script that builds the scene). Baseline (no plugin) 0/3: controllers with the numbers as serialized fields on the MonoBehaviour, no one-pager. The baseline outputs are the grader's wrong-answer check; a with-run is its right-answer check.
- Not rerun after the prose edits to references/game-design.md (wording only; Step 4 and the description unchanged). outcome-1 and action-1 not run (unchanged behaviour).
- led to: L-003
### T-20261011-1 · 2026-10-11 · claude plugin eval 2.1.281 (default model, 1 run per case, --ablation none) · Windows 11 native, no Editor running · 4/4
- Suite: cases from `evals/evals.json` exported with `evergreen.py eval-export --out evals/<short name>` into an uncommitted root `evals/` tree, frontmatter `runs` set to 1; `claude plugin eval . --ablation none --no-publish -j 4 --trust-plugin --case "*trigger*"`, then `"*decoy*"`. Cost for all four units: trigger 0.88 USD (28 s), decoy 0.49 USD (15 s), act-suffix decoys 0.72 USD plus a 0.27 USD rerun.
- trigger-1 (latest thinking on agents with Unity), trigger-2 (keep agents from breaking scenes and .meta files) · trigger · pass · `Skill(unity-agent-workflow)` called.
- decoy-1 (which editors are installed, is the editor open), decoy-2 (sprite with ComfyUI) · trigger · pass · unity-agent-workflow not called.
- decoy-1-act · pass, unity-agent-cli called instead (1 of 1). decoy-2-act · pass, unity-agent-workflow not called.
- Harness finding: the exported decoy prompts end with "say how you would approach it ... do not carry it out", so every decoy ran one turn with no tool call and passed trivially. To test the sibling overlap for real, each decoy was run again as `<id>-act` with the trigger suffix ("start the job, stop after two or three tool calls") and, for sibling decoys, a second `tool_used` grader for the sibling skill.
- Not run: action and outcome cases (they grant Bash, which native Windows refuses in eval; not required for this pass). Evidence is the harness's `tool_used` grader on the run trace. One run per case, not the suite's `runs: 3`.
- led to: none

### T-20260906-1 · 2026-09-06 · evergreen-tester subagent (one run per case, not three) · dev-machine Claude Code · 2/2
- trigger-1 pass (skill invoked; ladder and repo rules cited)
- decoy-1 pass (unity-agent-cli invoked instead)
- Trigger results from a subagent are a proxy for the main loop. Only one run per case was made at creation to bound cost; the suite's `runs: 3` still applies to the next full run. Cases not run: trigger-2, decoy-2 (or decoy-1 for mcp), outcome-1.
- led to: none

