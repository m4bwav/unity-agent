## [2026-12-22] fix | one shared builder for `directory/`

`directory/` is a copy of this plugin without scripts, for a plugin directory that takes none. Seven plugins build such a copy, each with its own version of the same script.

- The common part is the new `dev/directory_copy.py`, the same file in all seven. `dev/build_directory.py` keeps this repository's note, description and folders. The copy it builds is the same as before.
- This repository is the file's home. `tests/test_directory_copy.py` runs it in a small plugin of its own, and CI runs that test. Taking out each of its 28 rules one at a time fails at least one test.
- `--check` still names every file that is behind. It passes when only research notes, lessons or other upkeep records are.
- The `Entry shape` line in the MCP skill's changelog is whole again. An entry had been put inside it.

The rule for the next session is in AGENTS.md.
