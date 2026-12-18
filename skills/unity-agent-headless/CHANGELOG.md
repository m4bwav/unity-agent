# Changelog: unity-agent-headless

Every change to [SKILL.md](SKILL.md) and its companions, newest first, each with the reason. Reasons cite findings in [RESEARCH.md](RESEARCH.md) (`R-`), lessons in [LEARNINGS.md](LEARNINGS.md) (`L-`), and test runs in [TESTS.md](TESTS.md) (`T-`). State in `evergreen.json`. Protocol: MAINTENANCE.md.

Entry shape: `### C-YYYYMMDD-n · date · one-line summary`, then `because:` (IDs or "user request"), `files:` (file and section), and a sentence on what changed. Cite section headings, not line numbers.

### C-20261218-1 · 2026-12-18 · Pipeline 1.0 test run defaults
- because: R-20261218-1
- files: SKILL.md (official CLI note before the batchmode form), RESEARCH.md
- One sentence on 1.0's EditMode default and camelCase result fields.

### C-20261122-1 · 2026-11-22 · Windowed players on a hidden desktop
- because: user request (technique harvest of a game-dev post whose tests ran on a hidden Windows desktop; quirkwright 0.3.0 measured a focus-forcing window never taking the foreground there).
- files: SKILL.md (profiler flags paragraph). Points rendering player runs at `qw.py hidden-run`.

### C-20261120-1 · 2026-11-20 · Point to the official `unity test` CLI before batchmode
- because: R-20261120-1
- files: SKILL.md (Tests from the command line)
- One sentence names `unity test` (owned by unity-agent-cli) as Unity's recommended agent route, keeping batchmode as the fallback.

### C-20261113-1 · 2026-11-13 · Profiler flags, a frame-budget row and the shader variant log check
- because: R-20261113-1 (user request: book harvest of Unity's Unity 6 profiling and optimization e-books)
- files: SKILL.md (Step 1 table; Step 3 flags)
- Step 1 gains "Is it inside the frame budget?"; Step 3 gains the profiler flags (three run here, two docs-only), the rule that a `.raw` file is for people, and the `Compiling shader` variant lines.

### C-20261011-1 · 2026-10-11 · MSBuild-mode projects, UTF as a core package, the MSB3277 warning
- because: R-20261011-1
- files: SKILL.md (the csproj paragraph under the compile check; "Tests from the command line"), RESEARCH.md (one finding, Open questions)
- The compile check says to build the `.slnx` on a 6.7 MSBuild-mode project and to ignore MSB3277 with a new SDK; the UTF line drops the abandoned 2.0. The driver script is unchanged (open question).

### C-20260922-1 · 2026-09-22 · Privacy scrub before the repository went public
- because: user request (publish the suite as a public repository); three privacy readers (paths and machines, people and working life, private projects)
- files: SKILL.md (Hub path example now the default install location), RESEARCH.md (Current understanding; R-20260906-3 sources), LEARNINGS.md (L-001, L-002, L-004), evals/evals.json (three prompts), TESTS.md (T-20260906-1 env), evergreen.json (tests env), scripts/unity_headless.ps1 (example paths)
- The private game project, the development machine's name and machine history were generalised ("a Unity 6 game project", "the development machine", `dev-machine`); every id kept.

### C-20260906-2 · 2026-09-06 · Compile log now carries the build summary; approved-verb function names; action-1 evidence tightened
- because: T-20260906-1, L-004
- files: scripts/unity_headless.ps1 (compile branch), evals/evals.json (action-1)
- `dotnet build` runs at `-v minimal` instead of `-v q -clp:NoSummary`, so a clean build leaves `Build succeeded` in `Logs/agent-compile-*.log` and the JSON `ok` has a quotable line behind it; `Parse-Log`/`Run-Unity` renamed to `Read-UnityLog`/`Invoke-Unity`. The baseline reached the bundled SDK by hand after two minutes, so the case now requires the driver or its log.

### C-20260906-1 · 2026-09-06 · Created as an evergreen unit (pointer mode) with the headless driver
- because: user request; R-20260906-1, R-20260906-2, R-20260906-3; L-001, L-002, L-003
- files: SKILL.md (all sections), scripts/unity_headless.ps1, RESEARCH.md, LEARNINGS.md, TESTS.md, evals/evals.json, evergreen.json
- Initial version. Tier `moderate`, interval 30d. Cheapest-check table, compile check via Unity-generated csproj and the Unity-bundled .NET SDK, batchmode flags and log markers for Unity 6, UTF CLI, Hub CLI fallback with the ELECTRON_RUN_AS_NODE fix. The driver wraps compile/tests/method with lock detection and JSON evidence.
