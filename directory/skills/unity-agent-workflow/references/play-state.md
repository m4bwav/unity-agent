# State that outlives Play: ScriptableObject assets, statics, listeners

Read this before writing a class that keeps runtime values in a ScriptableObject asset or a static field, and when the
second Play, the second level or only the built game starts with wrong values. Origin: Unity Technologies, *Create
modular game architecture in Unity with ScriptableObjects* (Unity 6 edition, 2025), which shares state through such
assets and leaves the reset to the reader. Everything below was measured (R-20261223-1).

## What session 2 finds

`ProjectSettings/EditorSettings.asset` says what a press of Play does. With `m_EnterPlayModeOptionsEnabled: 1`,
`m_EnterPlayModeOptions` is 0 for domain and scene reload, 1 for no domain reload, 2 for no scene reload, 3 for neither;
with 0 both reload. No domain reload is the default since Unity 6.6, and the CoreCLR runtime that Unity moves to has no
domain to reload. Read the file, do not infer it from the version, and write code that is right under both.

| written in session 1 | domain reload | no domain reload |
|---|---|---|
| serialized field of an asset | old value | old value |
| private field without an attribute, automatic property, private field inside a `[Serializable]` class | old value: Unity carries it over the reload | old value |
| `[NonSerialized]` or `readonly` field, `Dictionary`, class without `[Serializable]` | default | old value |
| the same, reset in the asset's `OnEnable`, `OnDisable` or `OnAfterDeserialize` | reset | old value: none of them is called |
| any field, reset by a `SubsystemRegistration` method | reset | reset |
| any field, cleared by a scene object in `OnApplicationQuit`, `OnDisable` or `OnDestroy` | reset | reset, if that object was in the last scene |
| a listener that never left an event of the asset, or of a plain class inside it | gone | called, with its object destroyed |

- The asset file keeps the designer's values only until something marks the asset dirty: the next save then writes the
  values of the last session, and the next build ships them.
- A scene that does not reference the asset (a loading screen, a menu) unloads it, in the Editor and in the built game.
  The next level loads it again with its start values: the run is lost. A static field that points at the asset keeps it.
  A subscription to an Editor event keeps it too, but only in the Editor, so the fault shows first in the build.
- A private list that no code creates is an empty list after a domain reload, but null without one and in the built game.
- `Start` and `OnApplicationQuit` are never called on an asset. Its `Awake` runs when it is created or loaded, not at Play
  ([manual](https://docs.unity.com/en-us/engine/6000.6/script-reference/unityengine/scriptableobject/awake)), so it is no place for a reset.

## The shape that holds

```csharp
public class RunState : ScriptableObject
{
    [SerializeField] int startHealth = 100;      // the designer's: never written at runtime
    [NonSerialized] int score, health;           // the run's: always marked
    public event Action Changed;

    static readonly List<RunState> loaded = new List<RunState>();   // also keeps the asset between scenes

    void OnEnable() { if (!loaded.Contains(this)) loaded.Add(this); NewRun(); }
    void OnDisable() { loaded.Remove(this); }    // a destroyed copy

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
    static void NewSession() { foreach (var s in loaded) s.NewRun(); }

    void NewRun() { score = 0; health = startHealth; Changed = null; }
}
```

- Leave the argument out and the method runs after the first scene's `Awake`, and wipes what was set there.
- From Unity 6.6 `[OnEnteringPlayMode]` on a static method does the same; its class must be `partial` (error UAC0031).
- An asset that nothing writes to at runtime needs none of this. Prefer that, or give each user its own copy
  (`Instantiate(asset)`).
- Say in the answer when a run starts and what it survives. The task often does not mention it.

## Find them in a project

`python scripts/unity_playstate.py PROJECT` (in this skill's folder; Python 3.9+) starts no Unity and changes nothing. It
lists every ScriptableObject field that game code writes, judged for the project's own Play setting:

| line | meaning | what to do |
|---|---|---|
| `STALE` | nothing resets the field | read the write; a value that belongs to a run gets the shape above |
| `SCENE` | a scene object resets it when it starts or ends | in `Start` right for a run of one scene, wrong for a longer one; at quit right while that object is in the last scene; a list whose members leave in `OnDisable` is fine |
| `COPIED` | the project makes copies of such assets | check that the game never changes the original |
| `STAYS` | joins an event of an asset and never leaves | leave in `OnDisable`; a lambda cannot leave |
| `UNLOAD` | a build scene does not reference an asset with such values | keep a reference to it, or the run somewhere else; no matter for a value that each scene sets itself |

It reads text, not types, so a line is a question, not a verdict. On twelve projects judged by hand first it listed 78 of 82
such fields. Of the 22 `STALE` lines in the last two rounds 17 were right, two named a method that nobody calls, and the
causes of the other three are fixed.

## Static fields and events

From Unity 6.6 mark them `[AutoStaticsCleanup]` or `[NoAutoStaticsCleanup]` (`Unity.Scripting.LifecycleManagement`, the
class `partial`). The analyzer that finds the unmarked ones is off by default: `<assembly>.globalconfig` beside the asmdef
with `build_property.UnityEnableAutoStaticsCleanupAnalysis = true` gives warnings UAL0010 to UAL0014. It looks at static
members only, never at the fields of an asset. Before 6.6 reset them in a `SubsystemRegistration` method.

## Prove it

Two Play sessions in one Editor with no script change between them: a recompile reloads the domain and hides the fault.
Change every value in the last scene before you stop, because an earlier scene change may already have wiped them. Read
them in `Awake` of session 2. Then go once through a scene that does not reference the asset, and once in a built player.
