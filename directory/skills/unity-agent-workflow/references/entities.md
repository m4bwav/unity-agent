# Working in a project that already uses Entities

Read this only when the project has `com.unity.entities` in `Packages/manifest.json`. For a GameObject project the DOTS rule in SKILL.md still holds: Burst jobs first, no Entities rewrite.

Source: Daniel Buckley and Pablo Farias, Unity 6 ECS Fundamentals (Entities 1.x era; recheck API names against the installed package version).

## Bugs that compile and fail quietly
- `LocalTransform.Translate`, `.WithScale`, `.RotateY` and friends return a new value; assign it back (`t = t.Translate(d)`) or nothing moves (ch. 4).
- `EntityManager.GetComponentData` returns a copy; a change needs `SetComponentData` (or a `RefRW` in an `IJobEntity` / `SystemAPI.Query`) (ch. 3).
- `math.normalize` of a zero vector gives NaN and the entity disappears from view; use `math.normalizesafe` for directions that can be zero (ch. 5).
- `SystemAPI.GetSingleton<T>` throws when zero or several entities match. Guard the system with `state.RequireForUpdate<T>()` in `OnCreate`, or use `TryGetSingleton` where the entity can be missing (for example with domain reload off) (ch. 4, 6).
- `Unity.Mathematics.Random` needs a nonzero seed: seed 0 asserts with safety checks on and gives broken output in a build. `UnityEngine.Random` cannot be called from Burst code; seed from a nonzero value outside Burst (not from the book; checked against the Mathematics docs).
- A one-shot system (spawner) disables itself with `state.Enabled = false`; count the spawned entities instead of trusting the order of calls (the book reports a doubled spawn here; its explanation is doubtful) (ch. 5).

## Packages
- Entities draws nothing on its own: rendering needs `com.unity.entities.graphics` (ch. 2).
- Samples that read `Input.GetAxisRaw` fail when Active Input Handling is set to the Input System only; check Player Settings before reusing old samples (unverified in the book).

## Live check after a Baker or system change
Run in Play mode through the eval recipe (unity-agent-cli) or the Entities windows and confirm:
1. each singleton component type matches exactly one entity;
2. the spawned count equals the authored amount;
3. disabling the system in Window > Entities > Systems stops what it drives.
The book's "tens of thousands of entities" figure has no hardware or frame times: profile on the target machine instead of citing it.
