# Custom URP shaders: every pass, and why an object is pink, invisible or unlit

Read this before writing or changing a `.shader` file in a URP project, and when an object is pink, missing, black, unlit or
without a shadow. The table and the passes were rendered in Forward, Forward+ and
Deferred on Unity 6000.3, the starter on 6000.7 too (R-20261229-1). Points marked *read* come
from Daniel Ilett, *Building Quality Shaders for Unity* (2022), or Mina Pêcheux, *Become a Unity Shaders Guru* (2023), and were
not run. Both books' `ScriptableRenderPass` code predates Render Graph: do not copy it into Unity 6.

## Work in this order

1. Lit and opaque: copy `scripts/UrpStarter.shader` into the project, rename it, and change `Surface()` (colour, metal,
   smoothness, emission) and `Deform()` (vertex movement). Everything else is there so that each renderer setting draws it.
2. `python <skill>/scripts/unity_scene.py shaders Assets/Shaders` (one file or a folder; Editor closed or open). It compiles
   every pass with each keyword on its own, reads the project's renderers, and names what the shader leaves out. Exit 1 means
   that something is drawn wrong now. About 2 s per shader after Unity has started.
3. Look: put the material in a scene next to the same shape with URP/Lit and run `unity_scene.py shots`. The command proves
   that the shader compiles and has its passes, not that it looks right.

The console alone is not proof. An error behind a keyword that is off (an extra light, a shadow type, alpha clip) stays silent:
`ShaderUtil.ShaderHasError` says no error, and the object breaks when a level turns the keyword on. The command compiles one
keyword at a time, for this machine's graphics API: an error that needs two keywords, or only comes on Metal, Vulkan or a
console, still needs a build there.

## What you see, and what is missing

| symptom | cause |
|---|---|
| pink | compile error; a built-in pipeline shader (`#pragma surface`, `UnityCG.cginc` lighting) in URP; in a player, a variant that was stripped, when Strict Shader Variant Matching is on (*read*) |
| pink on Apple devices only | a geometry stage: Metal has none (*read*). Move the work to the vertex stage or a compute shader |
| not drawn, only its shadow shows | the renderer is Deferred or Deferred+, and the lit pass is `UniversalForward` only |
| not drawn at all | depth priming is on, and there is no `DepthOnly` pass |
| lit by the sun, not by lamps | Forward+ (and by the same rule Deferred+) without `#pragma multi_compile _ _CLUSTER_LIGHT_LOOP` (`_FORWARD_PLUS` before 6.1) |
| no shadow | no `ShadowCaster` pass, and none in the `Fallback` shader |
| shadow keeps the old shape | the vertex movement is only in the lit pass |
| no ambient occlusion, or dark patches | no `DepthNormals` pass; one that writes wrong normals |
| cyan for a moment, in the Editor only | the variant is still compiling (*read*). For a screenshot: `ShaderUtil.allowAsyncCompilation = false` |

## Passes and keywords

- `UniversalForwardOnly` with `DepthNormalsOnly` is drawn right in Forward, Forward+ and Deferred. `UniversalForward` needs a
  `UniversalGBuffer` pass beside it for Deferred. A shader with its own lighting model wants the first pair.
- Depth, shadow and lit passes run the same `Deform()` and the same alpha clip.
- `Fallback "Universal Render Pipeline/Lit"` lends its shadow pass, with the unmoved shape, and nothing else: with depth priming
  the object is still not drawn. `UsePass "Universal Render Pipeline/Lit/DEPTHONLY"` does lend a depth pass.
- Move the normal with the vertex, or the lighting stays that of the flat shape. For a height function, take the slope from two
  nearby samples (*read*).
- Including URP's own `DepthOnlyPass.hlsl` or `ShadowCasterPass.hlsl` drags in its `_BaseMap` declarations and property
  block, which clash with a shared block of your own. Write the few lines, as the starter does.
- `multi_compile` doubles the variants per line and all of them ship; `shader_feature` ships only what a material in the build
  uses, so a keyword that only a script turns on goes missing in the player (*read*). Add `_local` for keywords of one material, and
  `_fragment` when only the pixel stage reads them.

## SRP batching

The command agreed with Unity's own verdict on every shader tried. A shader batches when all passes see one identical
`UnityPerMaterial` block and it holds every property except textures:

- Declare it once, in `HLSLINCLUDE`. Two blocks that differ in one field turn batching off for the shader.
- A value that a script sets per material still needs a line in `Properties` (`[HideInInspector]`): in the block without that
  line, batching is off. A value shared by all materials (`Shader.SetGlobalVector`) stays out of both.
- `MaterialPropertyBlock` takes that renderer out of the batch (*read*); use a material per look instead.

Batching off is a cost, not a fault: it matters with hundreds of objects. Measure with [performance.md](performance.md).

## Cost and transparency (*read*, so measure before acting)

- Transparent objects cost by the pixels they cover, times the layers. Fade by dithering (`clip` against a screen pattern) to
  stay opaque, keep shadows and avoid sorting faults; on tile-based mobile GPUs `clip` has a price of its own.
- The books disagree on `if`: one calls dynamic branches slow, the other nearly free when a uniform decides. A Shader Graph
  Branch node computes both sides. Time it (`scripts/perf_ab.py`).
- `half` for colours and directions on mobile, `float` for positions, texture coordinates and time.

## Full-screen effects

No C# is needed: a shader whose only pass uses `Vert` and `_BlitTexture` from
`Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl` (included after URP's `Core.hlsl`), a material, and a
**Full Screen Pass Renderer Feature** on the renderer asset with Fetch Color Buffer on. A grey filter built this way worked on
6000.3. When nothing changes on screen, run the `shaders` command first: a shader that does not compile is skipped without a
pink screen.
