"""Checks of unity_playstate.py on small made-up projects: python tests/test_unity_playstate.py (standard library, Python 3.9+)."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "unity-agent-workflow"
sys.path.insert(0, str(SKILL / "scripts"))
import unity_playstate as ps  # noqa: E402

HEAD = "using System;\nusing System.Collections.Generic;\nusing UnityEngine;\n"
SETTINGS = "EditorSettings:\n  m_EnterPlayModeOptionsEnabled: %d\n  m_EnterPlayModeOptions: %d\n"


def guid(name):
    return "".join(f"{ord(c):02x}" for c in name)[:32].ljust(32, "0")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.setting(1, 1)

    def setting(self, enabled, options):
        self.file("ProjectSettings/EditorSettings.asset", SETTINGS % (enabled, options))

    def file(self, path, text, uses=()):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text + "".join(f"  ref: {{fileID: 1, guid: {guid(u)}, type: 3}}\n" for u in uses), encoding="utf-8")
        if path.startswith("Assets/"):
            Path(str(f) + ".meta").write_text(f"fileFormatVersion: 2\nguid: {guid(f.name)}\n", encoding="utf-8")

    def cs(self, name, body, asset=True, folder="Assets/Game"):
        self.file(f"{folder}/{name}.cs", HEAD + body)
        if asset:
            self.file(f"Assets/Data/{name}.asset", "MonoBehaviour:\n", [name + ".cs"])

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = ps.main([str(self.root), *args])
        return code, out.getvalue()

    def states(self):
        """{"Class.field": state under the project's setting}"""
        _, out = self.run_it("--json")
        self.data = json.loads(out)
        return {f"{r['class']}.{r['field']}": r["state"] for r in self.data["fields"]}


class WhatSurvives(Base):
    ASSET = """public class Run : ScriptableObject
{
    public int shown;
    [SerializeField] int typed = 3;
    int hidden;
    [NonSerialized] int marked;
    public int Auto { get; private set; }
    readonly List<int> list = new List<int>();
    void OnEnable() { %s }
    public void Hit() { shown++; typed -= 1; hidden += 1; marked++; Auto++; list.Add(1); }
}"""
    ALL = {"Run.shown", "Run.typed", "Run.hidden", "Run.marked", "Run.Auto", "Run.list"}

    def test_the_measured_table(self):
        # rows 1 to 3 of references/play-state.md; "" is no reset, the other text is a reset in OnEnable
        reset = "shown = 0; typed = 3; hidden = 0; marked = 0; Auto = 0; list.Clear();"
        for on_enable, options, stale in (("", 0, {"Run.shown", "Run.typed", "Run.hidden", "Run.Auto"}), ("", 1, self.ALL),
                                          (reset, 0, set()), (reset, 1, self.ALL)):
            with self.subTest(on_enable=on_enable, options=options):
                self.setting(1, options)
                self.cs("Run", self.ASSET % on_enable)
                states = self.states()
                self.assertEqual(set(states), self.ALL)
                self.assertEqual({k for k, v in states.items() if v == "STALE"}, stale)

    def test_what_a_domain_reload_loses_all_the_same(self):
        self.cs("Run", """public delegate void Heard(int n);
public class Loose { public int n; }
[Serializable] public class Kept { public int n; }
public class Run : ScriptableObject
{
    Loose loose = new Loose(); Kept kept = new Kept(); List<int> list = new List<int>(); Dictionary<int, int> byId = new Dictionary<int, int>(); Heard heard;
    public void Hit() { loose.n++; kept.n++; list.Add(1); byId[1] = 2; heard += n => { }; }
}""")
        for options, stale in ((0, {"Run.kept", "Run.list"}), (1, {"Run.kept", "Run.list", "Run.loose", "Run.byId"})):
            self.setting(1, options)
            self.assertEqual({k for k, v in self.states().items() if v == "STALE"}, stale)

    def test_the_code_on_the_reference_page_starts_fresh_and_is_held(self):
        code = re.search(r"```csharp\n(.*?)```", (SKILL / "references/play-state.md").read_text(encoding="utf-8"), re.S).group(1)
        code = code[:code.rindex("}")] + "    public void Hit() { score += 5; health -= 1; }\n}\n"
        for options in (0, 1):
            self.setting(1, options)
            self.cs("RunState", code)
            self.assertEqual(self.states(), {"RunState.score": "FRESH", "RunState.health": "FRESH"})
            self.assertTrue(all(r["held"] for r in self.data["fields"]))

    def test_every_reset_that_runs_before_the_first_awake_counts(self):
        body = """public partial class Run : ScriptableObject
{
    [NonSerialized] int score; static int current; %s
    public void Hit() { %s score++; }
    void Clear() { score = 0; }
    %s
}"""
        find = "foreach (var r in Resources.FindObjectsOfTypeAll<Run>()) r.Clear();"
        for name, extra, hit, reset, want in (
                ("subsystem", "", "", "[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]\n    static void New() { %s }" % find, "FRESH"),
                ("direct", "", "", "[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]\n    static void New() { foreach (var r in all) r.score = 0; }", "FRESH"),
                ("arrow", "", "", "[OnEnteringPlayMode] static void New() => All(r => r.Clear());", "FRESH"),
                ("run number", "[NonSerialized] int mine;", "if (mine != current) { mine = current; Clear(); }",
                 "[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]\n    static void New() { current++; }", "FRESH"),
                ("too late", "", "", "[RuntimeInitializeOnLoadMethod]\n    static void New() { %s }" % find, "STALE"),
                ("after the scene", "", "", "[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]\n    static void New() { %s }" % find, "STALE")):
            with self.subTest(name):
                self.cs("Run", body % (extra, hit, reset))
                self.assertEqual(self.states()["Run.score"], want)

    def test_an_editor_hook_resets_too(self):
        self.cs("Run", """public class Run : ScriptableObject
{
    [NonSerialized] int score;
    public void Hit() { score++; }
#if UNITY_EDITOR
    void OnEnable() { UnityEditor.EditorApplication.playModeStateChanged += OnPlay; }
    void OnPlay(UnityEditor.PlayModeStateChange s) { score = 0; }
#endif
}""")
        self.assertEqual(self.states(), {"Run.score": "FRESH"})
        self.assertFalse(self.data["fields"][0]["held"])              # the hook holds the asset in the Editor only

    def test_a_hook_in_an_editor_folder_resets_the_classes_it_names(self):
        for name in ("Run", "Other"):
            self.cs(name, "public class %s : ScriptableObject { [NonSerialized] int score; public void Hit() { score++; } public void Clear() { score = 0; } }" % name)
        self.cs("ClearOnExit", """[InitializeOnLoad] static class ClearOnExit
{
    static ClearOnExit() { EditorApplication.playModeStateChanged += Changed; }
    static void Changed(PlayModeStateChange s) { foreach (var g in AssetDatabase.FindAssets("t:Run")) { Run r = Load(g); r.Clear(); } }
}""", asset=False, folder="Assets/Tools/Editor")
        self.assertEqual(self.states(), {"Run.score": "FRESH", "Other.score": "STALE"})


class WhoWrites(Base):
    def test_a_write_through_a_variable_and_the_scene_that_resets_it(self):
        self.cs("Stats", "public class Stats : ScriptableObject { public int hp; public int gold; public Inner deep; public int calm; }\n"
                         "[Serializable] public class Inner { public int x; }")
        self.cs("Player", """public class Player : MonoBehaviour
{
    [SerializeField] Stats stats;
    void Start() { Begin(); }
    void Begin() { stats.hp = 100; }
    void OnHit(Stats other) { stats.hp -= 5; other.gold += 1; stats.deep.x = 4; if (stats.calm == 3 || stats.calm >= 2) return; }
}""", asset=False)
        self.assertEqual(self.states(), {"Stats.hp": "SCENE", "Stats.gold": "STALE", "Stats.deep": "STALE"})
        self.assertEqual(self.data["fields"][0]["scene"], ["Player.Start"])

    def test_a_copy_is_not_the_asset(self):
        self.cs("Stats", "public class Stats : ScriptableObject { public int hp; }")
        self.cs("Enemy", "public class Enemy : MonoBehaviour { public Stats original; Stats mine; void Awake() { mine = Instantiate(original); } void Hit() { mine.hp--; } }", asset=False)
        self.assertEqual(self.states(), {})

    def test_assets_that_only_serve_as_a_pattern_for_copies(self):
        self.cs("Move", "public abstract class Move : ScriptableObject { [NonSerialized] float started; public GameObject effect; public void Begin() { started = 1; } }", asset=False)
        self.cs("Jump", "public class Jump : Move { bool done; public void Go() { done = true; } }")
        for text, copied in (("ObjectPool<Move> pool; void Start() { pool = new ObjectPool<Move>(createFunc: () => Object.Instantiate(Find(3))); }", True),
                             ("public Move pattern; Move mine; void Start() { mine = Instantiate(pattern); } void Update() { mine.Begin(); }", True),
                             ("Move Make(int i) { return Instantiate(list[i]); }", True), ("void Start() { var m = Instantiate<Move>(list[0]); }", True),
                             ("public Move pattern; void Start() { Instantiate(pattern.effect); }", False),
                             ("void Start() { Move m = ScriptableObject.CreateInstance<Jump>(); }", False)):
            with self.subTest(text):
                self.cs("Player", "public class Player : MonoBehaviour { %s }" % text, asset=False)
                self.assertEqual(self.states(), dict.fromkeys(("Move.started", "Jump.done"), "COPIED" if copied else "STALE"))
                code, out = self.run_it()
                self.assertEqual((code, "makes copies of Jump, Move (2 fields" in out), (0, True) if copied else (1, False), out)

    def test_an_asset_that_clones_itself(self):
        body = "public class Gun : ScriptableObject { public int ammo; public void Shoot() { ammo--; } public %s { var g = %s; g.ammo = ammo; return g; } }"
        for head, make, state in (("object Clone()", "CreateInstance<Gun>()", "COPIED"), ("Gun Copy()", "(Gun)ScriptableObject.CreateInstance(GetType())", "COPIED"),
                                  ("Gun Copy()", "CreateInstance(typeof(Gun)) as Gun", "COPIED"), ("Gun Other()", "CreateInstance<Knife>()", "STALE"),
                                  ("static Gun Make(int ammo)", "CreateInstance<Gun>()", "STALE")):      # a factory says nothing about the asset
            with self.subTest(head + make):
                self.cs("Gun", body % (head, make))
                self.assertEqual(self.states(), {"Gun.ammo": state})

    def test_a_scene_object_that_clears_the_asset_when_it_ends(self):
        self.cs("Bag", """[Serializable] public class Slot { public int amount; public void Clear() { amount = 0; } public void Add(int n) { amount += n; } }
[Serializable] public class Slots { public Slot[] all = new Slot[4]; public Slot first; public void Clear() { foreach (var s in all) s.Clear(); } }
public class Bag : ScriptableObject
{
    public Slots slots;
    public Slot[] All => slots.all;
    public void Take(int i) { All[i].Add(1); }
    [ContextMenu("Clear")]
    public void Clear() { slots.Clear(); }
}""")
        for body, state in (("OnApplicationQuit() { bag.Clear(); }", "SCENE"), ("OnApplicationQuit() { bag.slots.Clear(); }", "SCENE"),
                            ("OnDestroy() { bag.Clear(); }", "SCENE"), ("OnDestroy() { bag.slots.first.Clear(); }", "STALE"), ("OnClick() { bag.Clear(); }", "STALE")):
            with self.subTest(body):
                self.cs("Player", "public class Player : MonoBehaviour { public Bag bag; void %s }" % body, asset=False)
                self.assertEqual(self.states(), {"Bag.slots": state})
        self.assertIn("Bag.cs:12 Clear", self.run_it()[1])             # and not "ContextMenu", the attribute in front of it

    def test_every_run_prints_the_same(self):
        self.cs("Run", "public class Run : ScriptableObject { public event Action Changed; public int n; public void Begin() { n = 0; Changed(); } public void Hit() { n++; } }")
        for x in "ABC":
            self.cs(x, "public class %s : MonoBehaviour { public Run a, b; public Run c; void Awake() { c.Begin(); } void Start() { a.Begin(); a.Changed += Go; b.Changed += Go; c.Changed += Go; } void Go() { } }" % x, asset=False)
        out = {subprocess.run([sys.executable, str(SKILL / "scripts/unity_playstate.py"), str(self.root)], capture_output=True, text=True,
                              env={**os.environ, "PYTHONHASHSEED": str(seed)}).stdout for seed in (1, 2, 3)}
        self.assertEqual(len(out), 1, out)
        self.assertIn("reset by A.Awake, B.Awake, C.Awake", out.pop())

    def test_a_list_that_a_getter_hands_out(self):
        self.cs("Bag", "public class Bag : ScriptableObject { [SerializeField] List<int> items; List<int> own; public List<int> Items => items; "
                       "List<int> Own { get { return own; } } public void Hit() { Own.Add(1); } }")
        self.assertEqual(self.states(), {"Bag.own": "STALE"})
        self.cs("Shop", "public class Shop : MonoBehaviour { public Bag bag; void Buy() { bag.Items.Add(3); } }", asset=False)
        self.assertEqual(self.states(), {"Bag.own": "STALE", "Bag.items": "STALE"})

    def test_type_names_that_look_like_something_else(self):
        self.cs("Board", """public interface IListen { }
public class Action : ScriptableObject { public int id; }
public class Board : ScriptableObject
{
    public List<IListen> listeners = new List<IListen>(); public Action current;
    public void Join(IListen x, Action a) { listeners.Add(x); current = a; }
}""")
        self.setting(1, 0)
        self.assertEqual(self.states(), {"Board.listeners": "FRESH", "Board.current": "STALE"})     # Unity does not keep a list of an interface

    def test_text_that_is_no_game_code(self):
        self.cs("Stats", """public class Stats : ScriptableObject
{
    public int hp; public string note = "hp = 3; hp++";
    // hp = 4;
    /* hp += 1; */
#if UNITY_EDITOR
    public void Tool() { hp = 5; }
#else
    public void Build() { }
#endif
    void OnValidate() { hp = Mathf.Max(0, hp); }
}""")
        self.cs("StatsEditor", "public class StatsEditor { void Fix(Stats s) { s.hp = 1; } }", asset=False, folder="Assets/Editor")
        self.cs("Check", "public class Check { void Fix(Stats s) { s.hp = 1; } }", asset=False, folder="Assets/Tools")
        self.file("Assets/Tools/Tools.asmdef", '{"name": "Tools", "includePlatforms": ["Editor"]}')
        self.assertEqual(self.states(), {})

    def test_the_part_after_else_is_game_code(self):
        body = "public class Stats : ScriptableObject\n{\n    public int hp;\n#if %s\n    public void A() { }\n#else\n    public void A() { hp++; }\n#endif\n}"
        self.cs("Stats", body % "UNITY_EDITOR")
        self.assertEqual(self.states(), {"Stats.hp": "STALE"})
        self.cs("Stats", body % "!UNITY_EDITOR")                       # here it is Editor code
        self.assertEqual(self.states(), {})

    def test_values_inside_a_plain_class(self):
        self.cs("Bag", """[Serializable] public class Stack { public int amount; int last; public void Use() { last = 1; amount--; } public int Look() { return last; } }
[Serializable] public class Data { public string place; public List<int> ids = new List<int>(); public void Load(string json) { JsonUtility.FromJsonOverwrite(json, this); } }
public class Bag : ScriptableObject
{
    public Channel moved; public Data data = new Data();
    public Stack[] used, looped, taken, only;
    void OnEnable() { moved.Raised += OnMoved; }
    void OnDisable() { moved.Raised -= OnMoved; }
    void OnMoved() { data.place = "here"; data.ids.Clear(); }
    public void Read(string json) { data.Load(json); }
    public void Play(int i)
    {
        used[i].Use(); only[i].Look();
        foreach (var s in looped) s.amount--;
        Stack t = taken[i]; t.amount += 2;
    }
}""")
        self.cs("Channel", "public class Channel : ScriptableObject { public event Action Raised; public void Raise() { Raised?.Invoke(); } }")
        self.assertEqual(self.states(), {"Bag.data": "STALE", "Bag.used": "STALE", "Bag.looped": "STALE", "Bag.taken": "STALE"})
        self.assertEqual(self.data["listeners"], [])
        self.cs("Boot", "public class Boot : MonoBehaviour { public Bag bag; void Awake() { bag.Read(File.ReadAllText(path)); } }", asset=False)
        self.assertEqual(self.states()["Bag.data"], "SCENE")

    def test_a_scene_that_loads_the_asset_from_json(self):
        self.cs("Prefs", "public class Prefs : ScriptableObject { public float volume; public void Louder() { volume += 1; } }")
        self.cs("Boot", "public class Boot : MonoBehaviour { public Prefs prefs; void Awake() { JsonUtility.FromJsonOverwrite(text, prefs); } }", asset=False)
        self.assertEqual(self.states(), {"Prefs.volume": "SCENE"})

    def test_a_call_into_another_asset_is_no_write(self):
        self.cs("Bag", "public class Bag : ScriptableObject { public List<int> items; public void Add(int i) { items.Add(i); } public void Clear() { items.Clear(); } }")
        self.cs("Save", "public class Save : ScriptableObject { public Bag bag; public IBox box; public void Load() { bag.Clear(); bag.Add(1); box.Add(2); } }\npublic interface IBox { void Add(int i); }")
        self.assertEqual(self.states(), {"Bag.items": "STALE"})

    def test_a_method_that_only_editor_code_calls(self):
        self.cs("Quest", "public class Quest : ScriptableObject { [SerializeField] int id; public void SetId(int i) { id = i; } }")
        self.assertEqual(self.states(), {"Quest.id": "STALE"})         # nobody calls it yet: judged, it may just be new
        self.cs("QuestWindow", "public class QuestWindow { void Make(Quest q) { q.SetId(3); } }", asset=False, folder="Assets/Editor")
        self.assertEqual(self.states(), {})
        self.file("Assets/Menu.prefab", "Button:\n  m_OnClick:\n  - m_MethodName: SetId\n")
        self.assertEqual(self.states(), {"Quest.id": "STALE"})

    def test_a_cache_is_no_run_state_but_a_late_list_is(self):
        self.cs("Table", """public class Table : ScriptableObject
{
    public int[] rows; int[] sums; string[] names; Dictionary<int, int> byId; List<int> seen;
    public int Sum(int i) { sums ??= new int[9]; sums[i] = i; return sums[i]; }
    public string Name() { if (names == null) { names = new string[2]; } return names[0]; }
    void OnEnable() { Build(); }
    void Build() { byId = new Dictionary<int, int>(); byId.Add(1, 2); }
    public void See(int i) { seen ??= new List<int>(); seen.Add(i); }
}""")
        self.assertEqual(self.states(), {"Table.seen": "STALE"})

    def test_a_setter_counts_only_when_somebody_uses_it(self):
        body = "public class Level : ScriptableObject { [SerializeField] int _size; public int Size { get { return _size; } set { _size = value; } } }"
        self.cs("Level", body)
        self.assertEqual(self.states(), {})
        for text, used in (("public Level level; void Update() { level.Size = 4; }", True),
                           ("public Level[] all; void Update() { foreach (var x in all) x.Size = 4; all[0].Size = 5; }", True),
                           ("public Level level; public Camera cam; void Update() { cam.Size = level.Size; }", False),
                           ("public Level level; Level mine; void Update() { mine = Instantiate(level); mine.Size = 4; }", False)):
            with self.subTest(text):
                self.cs("Grow", "public class Grow : MonoBehaviour { %s }" % text, asset=False)
                self.assertEqual(self.states(), {"Level._size": "STALE"} if used else {})

    def test_a_generic_base_class_is_judged_with_the_assets_of_its_children(self):
        self.cs("RuntimeSet", "public abstract class RuntimeSet<T> : ScriptableObject { public List<T> Items = new List<T>(); public void Add(T t) { Items.Add(t); } }", asset=False)
        self.cs("EnemySet", "public class EnemySet : RuntimeSet<GameObject> { }")
        self.assertEqual(self.states(), {"RuntimeSet.Items": "STALE"})
        self.assertEqual(self.data["fields"][0]["assets"], ["Assets/Data/EnemySet.asset"])

    def test_members_that_join_and_leave_by_themselves(self):
        own = "public class Signal : ScriptableObject { public List<Ear> ears = new List<Ear>(); public void Register(Ear e) { if (!ears.Contains(e)) ears.Add(e); } " \
              "public void DeRegister(Ear e) { ears.Remove(e); } }"
        ear = "public class Ear : MonoBehaviour { public Signal signal; void OnEnable () { signal.Register (this); } void %s () { signal.DeRegister (%s); } }"
        self.cs("Signal", own)
        for method, item, state in (("OnDisable", "this", "SCENE"), ("OnDestroy", "this", "SCENE"), ("Mute", "this", "STALE"), ("OnDisable", "other", "STALE")):
            self.cs("Ear", ear % (method, item), asset=False)
            self.assertEqual(self.states(), {"Signal.ears": state}, (method, item))
        self.cs("Ear", ear % ("OnDisable", "this"), asset=False)
        self.cs("Spy", "public class Spy : MonoBehaviour { public Signal signal; public Ear ear; void Start() { signal.Register(ear); } }", asset=False)
        self.assertEqual(self.states(), {"Signal.ears": "STALE"})     # one that stays is enough

    def test_members_of_a_generic_set_and_of_a_bare_list(self):
        self.cs("RuntimeSet", "public abstract class RuntimeSet<T> : ScriptableObject { public List<T> Items = new List<T>(); public void Add(T t) { Items.Add(t); } "
                              "public void Remove(T t) { if (Items.Contains(t)) Items.Remove(t); } }", asset=False)
        self.cs("ThingSet", "public class ThingSet : RuntimeSet<Thing> { }")
        self.cs("Thing", "public class Thing : MonoBehaviour { public ThingSet set; void OnEnable() { set.Add(this); } void OnDisable() { set.Remove(this); } }", asset=False)
        self.cs("Bag", "public class Bag : ScriptableObject { public List<GameObject> all = new List<GameObject>(); }")
        self.cs("Coin", "public class Coin : MonoBehaviour { public Bag bag; void Start() { bag.all.Add(gameObject); } void OnDestroy() { bag.all.Remove(gameObject); } }", asset=False)
        self.assertEqual(self.states(), {"RuntimeSet.Items": "SCENE", "Bag.all": "SCENE"})
        self.file("Assets/Menu.unity", "Scene\n")
        self.file("Assets/Level.unity", "Scene\n", ["ThingSet.asset", "Bag.asset"])
        self.file("ProjectSettings/EditorBuildSettings.asset", "".join(f"  - enabled: 1\n    path: Assets/{s}.unity\n" for s in ("Menu", "Level")))
        self.states()
        self.assertEqual(self.data["scenes"], {})                     # nothing is lost when a set without members is unloaded

    def test_a_start_that_repeats_the_value_is_no_reset(self):
        self.cs("Flag", "public class Flag : ScriptableObject { public bool on; }")
        door = "public class Door : MonoBehaviour { public Flag flag; bool open; void Start() { %s } void Open() { open = true; flag.on = open; } void OnMouseDown() { Open(); } }"
        for start, state in (("open = flag.on; if (open) { Open(); }", "STALE"), ("if (flag.on) Open();", "STALE"), ("Open();", "SCENE"),
                             ("if (!flag.on) flag.on = true;", "STALE"), ("flag.on = false; if (flag.on) Open();", "SCENE")):
            self.cs("Door", door % start, asset=False)
            self.assertEqual(self.states(), {"Flag.on": state}, start)

    def test_copies_made_through_an_interface(self):
        self.file("Assets/Game/IPower.cs", "public interface IPower : IThing { void Go(); }\npublic interface IThing { }\n")
        self.cs("Power", "public abstract class Power : ScriptableObject { protected int last; }", asset=False)
        self.cs("Boost", "public class Boost : Power, IPower { public void Go() { last = 3; } }")
        self.cs("User", "public class User : MonoBehaviour { public ScriptableObject power; IPower mine; void Awake() { mine = Instantiate(power) as IPower; } void Update() { mine.Go(); } }", asset=False)
        self.assertEqual(self.states(), {"Power.last": "COPIED"})
        self.cs("Dash", "public class Dash : Power { public void Go() { last = 4; } }")
        self.assertEqual(self.states(), {"Power.last": "STALE"})      # nobody copies this one
        (self.root / "Assets/Game/Dash.cs").unlink()
        self.cs("Gun", "public class Gun : MonoBehaviour, IPower { public void Go() { } }", asset=False)
        self.assertEqual(self.states(), {"Power.last": "STALE"})      # a component can be an IPower as well

    def test_the_awake_of_an_asset_is_no_reset(self):
        self.setting(0, 0)
        self.cs("User", "public class User : MonoBehaviour { public Score s; void Update() { s.points++; } }", asset=False)
        for method, state in (("Awake", "STALE"), ("OnDestroy", "STALE"), ("OnEnable", "FRESH"), ("OnDisable", "FRESH")):
            self.cs("Score", "public class Score : ScriptableObject { public int points; void %s() { points = 0; } }" % method)
            self.assertEqual(self.states(), {"Score.points": state}, method)

    def test_a_class_in_two_files(self):
        self.setting(0, 0)
        self.cs("Score", "public partial class Score : ScriptableObject { public int points; }")
        self.cs("Score.Reset", "public partial class Score { void OnEnable() { points = 0; } }", asset=False)
        self.cs("User", "public class User : MonoBehaviour { public Score s; void Update() { s.points++; } }", asset=False)
        self.assertEqual(self.states(), {"Score.points": "FRESH"})

    def test_a_script_in_utf_16(self):
        self.cs("Score", "public class Score : ScriptableObject { public int points; public void Up() { points++; } }")
        for encoding in ("utf-16", "utf-8-sig"):
            f = self.root / "Assets/Game/Score.cs"
            f.write_bytes(ps.read(f).encode(encoding))
            self.assertEqual(self.states(), {"Score.points": "STALE"}, encoding)

    def test_two_classes_of_one_name_are_kept_apart(self):
        clean = "namespace A { public class Run : ScriptableObject { [NonSerialized] int n; public void Hit() { n++; } %s } }"
        start = "[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)] static void New() { foreach (var r in all) r.n = 0; }"
        self.cs("Run", clean % start, folder="Assets/A")
        self.file("Assets/B/Run.cs", HEAD + (clean % "").replace("namespace A", "namespace B"))
        self.states()
        self.assertEqual({r["file"]: r["state"] for r in self.data["fields"]}, {"Assets/A/Run.cs": "FRESH", "Assets/B/Run.cs": "STALE"})


class Around(Base):
    def test_listeners_that_stay(self):
        self.cs("Channel", "public class Channel : ScriptableObject { public event Action Raised; public UnityEngine.Events.UnityEvent Done; public void Raise() { Raised?.Invoke(); } }")
        self.cs("Good", "public class Good : MonoBehaviour { public Channel c; void OnEnable() { c.Raised += Go; } void OnDisable() { c.Raised -= Go; } void Go() { } }", asset=False)
        self.cs("Bad", "public class Bad : MonoBehaviour { public Channel c; void OnEnable() { c.Raised += Go; c.Raised += () => Go(); c.Done.AddListener(Go); } void Go() { } }", asset=False)
        self.assertEqual(self.states(), {})
        self.assertEqual([(x["in"], x["event"], x["handler"]) for x in self.data["listeners"]],
                         [("Bad.OnEnable", "Channel.Raised", "Go"), ("Bad.OnEnable", "Channel.Raised", "a lambda (it cannot leave)"),
                          ("Bad.OnEnable", "Channel.Done", "Go")])

    def test_listeners_of_a_delegate_type_of_the_project_and_of_another_object(self):
        self.cs("Channel", "public delegate int Asked(int n);\npublic class Channel : ScriptableObject { public Asked OnAsked; public int Ask(int n) { return OnAsked(n); } }")
        self.cs("Shop", "public class Shop : MonoBehaviour { public Channel c; public Till till; void OnEnable() { c.OnAsked += till.Count; c.OnAsked += Go; } "
                        "void OnDisable() { c.OnAsked -= till.Count; } int Go(int n) { return n; } }", asset=False)
        self.assertEqual(self.states(), {})
        self.assertEqual([x["handler"] for x in self.data["listeners"]], ["Go"])

    def test_listeners_inside_a_plain_class_of_the_asset(self):
        self.cs("Bag", "[Serializable] public class Slot { public int amount; [NonSerialized] public Action changed; }\n[Serializable] public class Slots { public Slot[] all; }\n"
                       "public class Bag : ScriptableObject { [SerializeField] Slots slots; public Slot[] All => slots.all; public Slot last; }")
        self.cs("View", "public class View : MonoBehaviour { public Bag bag; void OnEnable() { bag.All[0].changed += Draw; bag.last.changed += Draw; } "
                        "void OnDisable() { bag.last.changed -= Draw; } void Draw() { } }", asset=False)
        self.states()
        self.assertEqual([(x["in"], x["event"], x["leaves"]) for x in self.data["listeners"]], [("View.OnEnable", "Bag.slots: changed", "never leaves")])

    def test_an_asset_that_joins_in_play_and_leaves_in_ondisable(self):
        self.cs("Channel", "public class Channel : ScriptableObject { public event Action Raised; public void Raise() { Raised?.Invoke(); } }")
        body = "public class Quests : ScriptableObject { public Channel c; %s() { c.Raised += Go; } void OnDisable() { c.Raised -= Go; } void Go() { } }"
        self.cs("Quests", body % "void OnEnable")                      # no session calls either of them: joined once
        self.states()
        self.assertEqual(self.data["listeners"], [])
        self.cs("Quests", body % "public void StartGame")              # joined again in every session
        self.states()
        self.assertEqual([x["leaves"][:24] for x in self.data["listeners"]], ["leaves only in OnDisable"])
        self.assertIn("Quests.StartGame joins Channel.Raised and leaves only in OnDisable", self.run_it()[1])

    def scenes(self, *names):
        self.file("ProjectSettings/EditorBuildSettings.asset", "EditorBuildSettings:\n  m_Scenes:\n"
                  + "".join(f"  - enabled: 1\n    path: Assets/{n}.unity\n    guid: {guid(n + '.unity')}\n" for n in names))

    def test_a_scene_that_does_not_reference_the_asset(self):
        run = "public class Run : ScriptableObject { [NonSerialized] int n; %s public void Hit() { n++; } }"
        self.cs("Run", run % "")
        self.file("Assets/Player.prefab", "MonoBehaviour:\n", ["Run.asset"])
        self.file("Assets/Level.unity", "Scene:\n", ["Player.prefab"])  # through the prefab
        self.file("Assets/Loading.unity", "Scene:\n")
        self.scenes("Level", "Loading")
        self.states()
        self.assertEqual(self.data["scenes"], {"Assets/Data/Run.asset": ["Loading"]})
        self.assertIn("UNLOAD Assets/Data/Run.asset  not referenced by Loading", self.run_it()[1])
        self.scenes("Loading")                                        # no build scene has it: loaded some other way, nothing to say
        self.states()
        self.assertEqual(self.data["scenes"], {})
        self.scenes("Level", "Loading")
        for hold in ("static Run current;", "static readonly List<Run> all = new List<Run>();", "void OnEnable() { hideFlags = HideFlags.DontUnloadUnusedAsset; }"):
            with self.subTest(hold):
                self.cs("Run", run % hold)
                self.states()
                self.assertEqual(self.data["scenes"], {})

    def test_the_setting_is_read_from_the_project(self):
        self.cs("Run", "public class Run : ScriptableObject { [NonSerialized] int n; public void Hit() { n++; } }")
        for enabled, options, code, text in ((1, 1, 1, "Play setting: no domain reload"), (1, 3, 1, "Play setting: no domain reload"),
                                             (1, 0, 0, "Play setting: domain reload"), (1, 2, 0, "Play setting: domain reload"), (0, 1, 0, "Play setting: domain reload")):
            with self.subTest((enabled, options)):
                self.setting(enabled, options)
                got, out = self.run_it()
                self.assertEqual((got, text in out), (code, True), out)
        (self.root / "ProjectSettings/EditorSettings.asset").unlink()
        for version, code, text in ((None, 1, "not in the project settings"), ("6000.6.8f1", 1, "not in the project settings"), ("6000.10.1f1", 1, "not in the project settings"),
                                    ("6000.3.10f1", 0, "Play setting: domain reload"), ("2019.2.0f1", 0, "Play setting: domain reload")):
            with self.subTest(version):                               # before 6.6 a project that says nothing reloads
                if version:
                    self.file("ProjectSettings/ProjectVersion.txt", f"m_EditorVersion: {version}\n")
                got, out = self.run_it()
                self.assertEqual((got, text in out), (code, True), out)

    def test_classes_without_an_asset_are_counted_and_not_judged(self):
        self.cs("Run", "public class Run : ScriptableObject { public int n; public void Hit() { n++; } }")
        self.cs("Made", "public class Made : ScriptableObject { public int m; public void Hit() { m++; } }", asset=False)
        code, out = self.run_it()
        self.assertEqual(code, 1)
        self.assertNotIn("Made.m", out)
        self.assertIn("1 more in classes without an asset", out)
        (self.root / "Assets/Data/Run.asset").unlink()                # a package: no assets at all, so the classes are judged
        self.assertIn("Made.m", self.run_it()[1])

    def test_nothing_to_read(self):
        self.assertEqual(self.run_it()[0], 2)
        self.assertEqual(ps.main([str(self.root / "missing")]), 2)


if __name__ == "__main__":
    unittest.main()
