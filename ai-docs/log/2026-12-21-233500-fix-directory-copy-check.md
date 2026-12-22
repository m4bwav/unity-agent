## [2026-12-21] fix | `directory/` stood behind `skills/`; a check compares them now

The copy submitted to the Claude directory still said 1.2.25 while the plugin was at 1.3.0: 28 files were old and two references were missing. `dev/build_directory.py --check` builds the copy in a temporary folder and names each file that differs, and `tests/check_skills.py` runs it, so CI fails when the copy is behind.

The rebuilt copy had a dead link: `performance.md` links to `scripts/perf_ab.py`, which the directory edition leaves out. The builder now points a link to any file it leaves out at the full repository.
