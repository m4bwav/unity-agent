#!/usr/bin/env python3
# Written for this skill from its own measurements (RESEARCH.md, R-20261223-1).
"""unity_playstate.py: which values in ScriptableObject assets does the game change, and does the next Play start fresh?

  python unity_playstate.py [PROJECT] [--all] [--json]

Reads the C# and the asset files as text; starts no Unity and changes nothing. For every field of a ScriptableObject
class that runtime code writes it says who resets it, judged for the project's own Play setting:

  STALE  nothing resets it: the next Play finds the value of the last one
  SCENE  a scene object resets it when it starts or ends: right for a run that lasts one scene, wrong for a longer one;
         also a list whose members take themselves out as their scene ends (a runtime set, the listeners of an event asset)
  COPIED the project makes copies of such assets: fine as long as the game changes only the copies
  FRESH  reset when a session starts (shown with --all)

It also lists listeners that never leave an asset's event, and assets with such values that some build scenes do not
reference: loading one of those unloads the asset and its values, unless something still points to it.

It reads text, not types. A write through a longer path (Game.Instance.Config.value = 1) is missed, a reset inside
#if UNITY_EDITOR does not count, and STALE says nothing about how much a value matters. Read the line before you change
it. Static fields are the job of Unity's own analyzer (references/play-state.md).
Exit: 0 nothing stale; 1 something is; 2 no C# there. Python 3.9+, standard library.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

SKIP = {"tests", "test", "library", "temp", "obj", "logs", "node_modules"}
ROOTS = {"ScriptableObject", "SerializedScriptableObject"}
ASSET = {"OnEnable", "Awake", "OnDisable", "OnDestroy", "OnAfterDeserialize", "OnBeforeSerialize"}
EDITOR = {"OnValidate", "Reset"}                                      # the Editor calls these, not the game
END = {"OnDisable", "OnDestroy", "OnApplicationQuit"}
SCENE = {"Awake", "OnEnable", "Start"} | END
EVENT = re.compile(r"(?:\w+\.)*(?:Action|Func|UnityAction|EventHandler|UnityEvent)\b")
PLAIN = re.compile(r"(?:\w+\.)*(?:Dictionary|HashSet|SortedSet|SortedDictionary|Queue|Stack|LinkedList|Coroutine|Task|IEnumerator|I[A-Z]\w+)\b")
GROW = (r"(?:Add|AddRange|Remove|RemoveAt|RemoveAll|RemoveRange|Insert|Push|Pop|Enqueue|Dequeue|TryAdd|TryPop|TryDequeue|UnionWith|"
        r"ExceptWith|Sort|Reverse)")
CLASS = re.compile(r"\b(?:class|struct|record)\s+(\w+)\s*(?:<[^>{]*>)?\s*(?::\s*([^{]+?))?\s*(?:\bwhere\b[^{]*)?\{")
NAMED = re.compile(r"\binterface\s+(\w+)|\b(delegate)\s+[^;(){}=]*?(\w+)\s*(?:<[^<>;()]*>)?\s*\(")
FACE = re.compile(r"\binterface\s+(\w+)\s*(?:<[^>{]*>)?\s*(?::\s*([^{]+?))?\s*(?:\bwhere\b[^{]*)?\{")
LOAD = r"\bFromJsonOverwrite\s*\([^;]*,\s*%s\s*\)"                      # JsonUtility writes every serialized field of its target
FIELD = re.compile(r"((?:\[[^\]]*\]\s*)*)((?:(?:public|private|protected|internal|static|readonly|const|volatile|new|event|virtual|override|"
                   r"abstract|sealed|unsafe)\s+)*)([A-Za-z_][\w.]*(?:<[^;={}()]*>)?(?:\[[,\s]*\])*\??)\s+(\w+(?:\s*(?:=[^;,{}()]*)?,\s*\w+)*)\s*"
                   r"(=(?!=|>)[^;]*;|;|\{\s*(?:\[[^\]]*\]\s*)?(?:(?:private|protected|internal)\s+)?get\s*;[^}]*\})", re.S)
NO_TYPE = {"return", "using", "namespace", "class", "struct", "enum", "interface", "delegate", "new", "throw", "where", "get", "set", "yield",
           "goto", "else", "case", "record", "await"}
SESSION = re.compile(r"\[[^\]]*\b(?:RuntimeInitializeOnLoadMethod(?:Attribute)?\s*\([^)]*\b(?:SubsystemRegistration|AfterAssembliesLoaded|"
                     r"BeforeSplashScreen|BeforeSceneLoad)\b|On(?:Entering|Exiting)PlayMode\b)")
HOOK = re.compile(r"\bplayModeStateChanged\s*\+=\s*(?:new\s+[\w.]+\s*\(\s*)?(?:\w+\.)*(\w+)")
COPY = re.compile(r"\b(\w+)\s*=\s*(?:\([\w.<>]+\)\s*)?(?:\w+\.)*(?:Instantiate|CreateInstance)\b")
GETTER = re.compile(r"\{?\s*(?:get\s*(?:=>|\{\s*return\b)\s*)?(?:return\s+)?(?:ref\s+)?(?:this\.)?(\w+)((?:\s*\.\s*\w+)*)\s*(?:[;}]|$)")


def strip(text):
    """Comments and strings become spaces, so every offset and line stays."""
    return re.sub(r"//[^\n]*|/\*.*?\*/|\$?@\$?\"(?:[^\"]|\"\")*\"|\$?\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])'",
                  lambda m: re.sub(r"[^\n]", " ", m.group()), text, flags=re.S)


def without_editor(text):
    """The text as the game sees it: #if UNITY_EDITOR parts become spaces, and so does what follows #if !UNITY_EDITOR ... #else."""
    out, stack = [], []                                               # (this part is hidden, its #else is hidden)
    for line in text.split("\n"):
        word = re.match(r"\s*#\s*(if|elif|else|endif)\b(.*)", line)
        if word:
            kind, cond = word.groups()
            only = bool(re.search(r"(?<!!)\bUNITY_EDITOR\b", cond)) and "||" not in cond
            if kind == "if":
                stack.append((only, bool(re.fullmatch(r"\s*!\s*UNITY_EDITOR\s*(?://.*)?", cond))))
            elif stack and kind == "endif":
                stack.pop()
            elif stack:
                stack[-1] = (stack[-1][1] or only, stack[-1][1])
        out.append(" " * len(line) if word or any(hidden for hidden, _ in stack) else line)
    return "\n".join(out)


def end_of(text, i):
    """Offset of the brace that closes the one at i."""
    depth = 0
    for m in re.compile(r"[{}]").finditer(text, i):
        depth += 1 if m.group() == "{" else -1
        if not depth:
            return m.start()
    return len(text)


def called(body):
    """Names a body calls or assigns to (a property's setter is a method here)."""
    return set(re.findall(r"\b(\w+)\s*(?:<[^<>;()]*>)?\s*\(", body)) | set(re.findall(r"\b(\w+)\s*=(?!=|>)", body))


def bare(typ):
    """The name of a type without its path, its arguments and its brackets."""
    return re.sub(r"[<\[?].*", "", typ, flags=re.S).split(".")[-1].strip()


def members(text, a, b):
    """Fields and methods of the class body between the braces at a and b. A method is (name, private, start, end).

    Also the names of property setters, and of overrides: a base class outside the project may call those."""
    flat, methods, fields, setters, overrides, i = [], [], [], set(), set(), a + 1
    while True:
        k = text.find("{", i, b)
        if k < 0:
            break
        j = end_of(text, k)
        flat.append(text[i:k])
        head = re.sub(r"^\s*(?:\[[^\]]*\]\s*)+", "", re.split(r"[;{}]", text[max(a + 1, k - 500):k])[-1])           # without its attributes
        call = re.search(r"(\w+)\s*(?:<[^<>]*>)?\s*\([^{}]*\)\s*(?:where\b[^{]*|:\s*(?:base|this)\s*\([^{}]*\)\s*)?$", head, re.S)
        name = call or re.search(r"(\w+)\s*$", head)
        if re.match(r"\{\s*(?:\[[^\]]*\]\s*)?(?:(?:private|protected|internal)\s+)?(?:get|set|init)\s*;", text[k:j + 1]):
            flat.append(text[k:j + 1])                                # an automatic property is a field
        else:
            if name and not re.search(r"=\s*(?:new\b[^{]*)?$", head):
                methods.append((name.group(1), not re.search(r"\b(?:public|internal|protected|override)\b", head), k, j))
                setters |= set() if call else {name.group(1)}
                overrides |= {name.group(1)} if re.search(r"\boverride\b", head) else set()
            flat.append("}" + " " * (j - k))
        i = j + 1
    flat = "".join(flat) + text[i:b]
    arrow = re.compile(r"(\w+)\s*(?:<[^<>;]*>)?\s*(?:\([^(){}]*\)\s*)?=>([^;]*);")
    for m in arrow.finditer(flat):
        head = re.split(r"[;}]", flat[max(0, m.start() - 300):m.start()])[-1]
        methods.append((m.group(1), not re.search(r"\b(?:public|internal|protected|override)\b", head), a + 1 + m.start(2), a + 1 + m.end(2)))
        overrides |= {m.group(1)} if re.search(r"\boverride\b", head) else set()
    for m in FIELD.finditer(arrow.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), flat)):
        attrs, mods, typ, names, tail = m.groups()
        if typ in NO_TYPE or {"static", "const"} & set(mods.split()):
            continue
        at = m.start(4)
        for part in names.split(","):
            word = re.search(r"\w+", part)
            fields.append({"name": word.group(), "type": typ, "attrs": attrs, "mods": mods.split(), "property": tail[0] == "{", "at": a + 1 + at + word.start()})
            at += len(part) + 1
    return fields, methods, setters, overrides


def writes(body, path, own=None, before=r"(?<![\w.])(?:this\.|base\.)?"):
    """(offset, how) of each write: set (assigned, cleared or loaded), once (filled when empty), slot (one element) or change.

    own is Project.own of the field: None for a number, a list of numbers or anything else that is no class of the project."""
    p, one = before + path, own and own["one"]                        # one: the object itself, so its Add and Clear are its own methods
    for m in re.finditer(p + r"\s*(?:=(?!=|>)|\?\?=" + ("" if one else r"|\.\s*Clear\s*\(") + ")", body):
        guard = re.search(r"\bif\s*\(\s*(?:!\s*)?(?:this\.)?" + path + r"\s*(?:==\s*null)?\s*\)\s*\{?\s*$", body[:m.start()])
        yield m.start(), "once" if guard or m.group().endswith("??=") else "set"
    for m in re.finditer(p + r"\s*\[[^\]]*\]\s*=(?!=|>)", body):
        yield m.start(), "slot"
    for m in re.finditer(p + r"(?:\s*\[[^\]]*\])?\s*(?:[-+*/%&|^]=|<<=|>>=|\+\+|--)|(?:\+\+|--)\s*(?:this\.)?" + path + r"\b"
                         + ("" if one else "|" + p + r"\s*\.\s*" + GROW + r"\s*\("), body):
        yield m.start(), "change"
    if own and own["plain"]:                                          # a value inside a plain class of the project: data.stats.hp -= 5
        names = [p + r"(?:\s*\[[^\]]*\])?"]
        for m in re.finditer(r"\bforeach\s*\(\s*[\w.<>\[\]]+\s+(\w+)\s+in\s+" + p + r"\b|\b(\w+)\s*=\s*" + p
                             + r"\s*(?:\[[^\]]*\]|\.\s*(?:Find|First|FirstOrDefault|Last|Single|SingleOrDefault|ElementAt)\s*\()", body):
            names.append(r"(?<![\w.])" + (m.group(1) or m.group(2)))  # an element under a name of its own
        for x in names:
            for m in re.finditer(x + r"(?:\s*\.\s*\w+)+\s*(?:=(?!=|>)|[-+*/%&|^]=|\+\+|--|\.\s*(?:Clear|" + GROW + r")\s*\()", body):
                yield m.start(), "change"
            for m in re.finditer(x + r"((?:\s*\.\s*\w+)*)\s*\.\s*(\w+)\s*\(", body):
                if m.group(2) in own["load"] | own["change"]:
                    whole = one and not m.group(1) and (m.group(2) in own["load"] or re.match("Clear|Reset", m.group(2)))
                    yield m.start(), "set" if whole else "change"


class Project:
    def __init__(self, root):
        self.root, self.full, self.run, self.words, self.classes, self.memo, self.types, self.hooks = root, {}, {}, {}, [], {}, {}, []
        tops = [d for d in (root / "Assets", root / "Packages") if d.is_dir()] or [root]
        editor, tools = {f.parent for t in tops for f in t.rglob("*.asmdef") if re.search(r'"includePlatforms"\s*:\s*\[\s*"Editor"\s*\]', read(f))}, set()
        for f in sorted(p for t in tops for p in t.rglob("*.cs")):
            folders = [p.lower() for p in f.relative_to(root).parts[:-1]]
            if "editor" in folders or editor & set(f.parents):
                text = strip(read(f))
                tools |= set(re.findall(r"\.\s*(\w+)\s*\(", text))
                self.hooks += [text] if HOOK.search(text) or SESSION.search(text) else []
                continue
            if any(p in SKIP or p[-1] == "~" or p[0] == "." for p in folders):
                continue
            full = self.full[f] = strip(read(f))
            run = self.run[f] = without_editor(full)
            tools |= {n for x, y in zip(full.split("\n"), run.split("\n")) if x != y for n in re.findall(r"\.\s*(\w+)\s*\(", x)}
            self.words[f] = set(re.findall(r"\w+", full))
            for m in CLASS.finditer(run):
                a, b = m.end() - 1, end_of(run, m.end() - 1)
                bases = {re.sub(r"<.*", "", x, flags=re.S).strip().split(".")[-1] for x in re.split(r",(?![^<]*>)", m.group(2) or "")}
                fields, methods, setters, overrides = members(run, a, b)
                head = re.split(r"[;{}]", run[max(0, m.start() - 500):m.start()])[-1]
                self.classes.append({"name": m.group(1), "bases": bases, "file": f, "a": a, "b": b, "fields": fields, "methods": methods, "setters": setters,
                                     "overrides": overrides, "partial": "partial" in head, "marked": "Serializable" in head})
        for c in (c for c in self.classes if c["partial"]):           # only one part of a partial class has to name the bases
            c["bases"] = set().union(*[k["bases"] for k in self.classes if k["partial"] and k["name"] == c["name"]])
        self.faces = {i: set(re.findall(r"\w+", re.sub(r"<[^{]*>", "", b))) for t in self.run.values() for i, b in FACE.findall(t)}
        named = [x for t in self.run.values() for x in NAMED.findall(t)]
        delegates, interfaces = {d for _, word, d in named if word}, {i for i, _, _ in named if i}
        self.tools = tools.difference(*[re.findall(r"\w+", self.run[c["file"]][a:b]) for c in self.classes for _, _, a, b in c["methods"]])
        names, more = set(ROOTS), ROOTS
        while more:
            more = {c["name"] for c in self.classes if c["bases"] & names} - names
            names |= more
        self.objects = [c for c in self.classes if c["name"] in names and c["bases"] & names]
        self.others = [c for c in self.classes if c not in self.objects]
        known = {c["name"] for c in self.classes}
        foreign = {c["name"] for c in self.classes if any(b and b not in known and not re.match(r"I[A-Z]", b) for b in c["bases"])}
        while True:
            more = {c["name"] for c in self.classes if c["bases"] & foreign} - foreign
            if not more:
                break
            foreign |= more
        self.plain = known - foreign                                  # classes that are part of the asset that has them in a field
        self.known = known | interfaces
        loose = self.plain - {c["name"] for c in self.classes if c["marked"]}
        for f in (f for c in self.classes for f in c["fields"]):      # what does Unity keep: in the file, over a domain reload only, or not at all?
            own, inner = bare(f["type"]) in self.known, self.inner(f)
            f["event"] = "event" in f["mods"] or bare(f["type"]) in delegates or not own and bool(EVENT.match(f["type"]))
            if "NonSerialized" in f["attrs"] or "readonly" in f["mods"] or f["event"] or not own and PLAIN.match(f["type"]):
                f["kind"] = "not serialized"
            elif "SerializeReference" in f["attrs"]:
                f["kind"] = "serialized"
            elif inner in loose or inner not in known and re.match(r"I[A-Z]\w", inner):
                f["kind"] = "not serialized"                          # a class without [Serializable], an interface
            else:                                                     # a domain reload carries an unmarked field over all the same, a property too
                f["kind"] = "serialized" if "SerializeField" in f["attrs"] or "public" in f["mods"] and not f["property"] else "unmarked"
        self.scene_calls = [(c, *self.from_scene(c)) for c in self.others]

    def inner(self, f):
        """The project's class that a field holds, alone or as the element of a list; else the last word of its type."""
        return bare(f["type"]) if bare(f["type"]) in self.known else (re.findall(r"\w+", f["type"]) or [""])[-1]

    def own(self, f):
        """How to read a write into a field that holds an object of the project; None for all others."""
        name = self.inner(f)
        if name not in self.known:
            return None
        change, load = self.changers(name) if name in self.plain else (set(), set())
        return {"one": bare(f["type"]) == name and "[" not in f["type"], "plain": name in self.plain, "change": change, "load": load}

    def changers(self, name):
        """Methods that change the values of a plain class, and those that load it whole from JSON."""
        if name not in self.memo:
            self.memo[name] = change, load = set(), set()
            for c in (c for c in self.classes if c["name"] == name):
                bodies = [(n, self.run[c["file"]][a:b]) for n, _, a, b in c["methods"] if n != name]
                load |= {n for n, t in bodies if re.search(LOAD % "this", t)}
                for f in c["fields"]:
                    own = self.own(f)
                    change |= {n for n, t in bodies if any(how != "once" for _, how in writes(t, f["name"], own))} | (own["change"] if own else set())
                while True:
                    more = {n for n, t in bodies if called(t) & change} - change
                    if not more:
                        break
                    change |= more
        return self.memo[name]

    def from_scene(self, c):
        """Methods of a scene class that Awake, OnEnable, Start and their opposites reach, and every name those call."""
        run, own = self.run[c["file"]], defaultdict(set)
        for n, _, a, b in c["methods"]:
            own[n] |= called(run[a:b])
        seen, todo = {}, [(n, n) for n in sorted(SCENE & set(own))]
        while todo:
            n, first = todo.pop()
            if n in own and n not in seen:
                seen[n] = first
                todo += [(x, first) for x in sorted(own[n])]
        return seen, {x: seen[n] for n in seen for x in own[n]}

    def line(self, f, at):
        return self.full[f].count("\n", 0, at) + 1

    def where(self, f, at):
        """Class and method around an offset."""
        around = [c for c in self.classes if c["file"] == f and c["a"] <= at <= c["b"]]
        c = max(around, key=lambda c: c["a"]) if around else None
        return (c, next((n for n, _, a, b in c["methods"] if a <= at <= b), "?")) if c else (None, "?")

    def kin(self, c):
        """Names of the class and those derived from it, the classes that share its fields, and the scripts that know it.

        Two classes of one name (in different namespaces) are kept apart, unless they are parts of one partial class."""
        up, down = {c["name"]}, {c["name"]}
        for _ in range(9):
            up |= {b for k in self.objects if k["name"] in up for b in k["bases"]} & {k["name"] for k in self.objects}
            down |= {k["name"] for k in self.objects if k["bases"] & down}
        twins = [k for k in self.objects if k["name"] == c["name"] and k is not c and not (k["partial"] and c["partial"])]
        mine = [k for k in self.objects if k["name"] in up | down and k not in twins]
        other = {k["file"] for k in twins} - {k["file"] for k in mine}
        return up, down, mine, [f for f, w in self.words.items() if w & down and f not in other]

    def shared(self, names):
        """The interfaces of these classes, with those behind them."""
        seen, todo = set(), set(names)
        while todo:
            n = todo.pop()
            seen.add(n)
            todo |= self.faces.get(n, set()).union(*[c["bases"] for c in self.classes if c["name"] == n]) - seen
        return seen & set(self.faces)

    def copied(self, up):
        """Where the project makes copies of an asset of the class: "file:line" of an Instantiate that takes or gives one, or of its own Clone()."""
        name = r"(?:\w+\.)*(?:" + "|".join(sorted(up)) + r")"
        clone = re.compile(r"\bCreateInstance\s*(?:<\s*" + name + r"\s*>|\(\s*(?:typeof\s*\(\s*" + name + r"\s*\)|(?:this\.)?GetType\b))")
        for c in (c for c in self.objects if c["name"] in up):
            t = self.run[c["file"]]
            for _, _, a, b in c["methods"]:
                m = clone.search(t, a, b)
                if m and not re.search(r"\bstatic\b", re.split(r"[;{}]", t[max(0, a - 300):a])[-1]):
                    return f"{self.rel(c['file'])}:{self.line(c['file'], m.start())}"
        up = up | self.shared(up) - self.shared(c["name"] for c in self.others)      # Instantiate(power) as IPower, unless a component is an IPower too
        name = r"(?:\w+\.)*(?:" + "|".join(sorted(up)) + r")"
        for g, t in self.run.items():
            if "Instantiate" in self.words[g] and up & self.words[g]:
                mine = set(re.findall(r"\b" + name + r"\s+(\w+)\s*(?=[;=,)]|in\b)", t))
                for m in re.finditer(r"\bInstantiate\s*(<[^<>;()]*>)?\s*\(\s*(?:this\.)?(\w*)\s*([,)]?)", t):
                    head = re.split(r"[;{}]", t[max(0, m.start() - 600):m.start()])[-1]
                    v = re.search(r"\b(\w+)\s*=\s*(?:\([\w.]+\)\s*)?(?:\w+\.)*$", head)
                    n = self.where(g, m.start())[1] if re.search(r"\breturn\b", head) else None
                    if (m.group(3) and m.group(2) in mine or v and v.group(1) in mine or re.search("<" + name + ">", (m.group(1) or "") + head)
                            or re.search(r"\(" + name + r"\)\s*(?:\w+\.)*$", head)
                            or re.match(r"[^;{}]*\)\s*as\s+" + name + r"\b", t[m.start(2):m.start(2) + 400]) or n and re.search(r"\b" + name + r"\s+" + n + r"\s*\(", t)):
                        return f"{self.rel(g)}:{self.line(g, m.start())}"
        return None

    def may_be(self, v, t, down):
        """May v be an object of these classes in this text? Not when it is declared as something else, here or in another class, or holds a copy."""
        def types(text):
            return set(re.findall(r"([A-Za-z_]\w*)\s*(?:<[^<>;]*>)?(?:\[\])?\s+" + v + r"\s*(?=[;=,){&|]|in\b)", text)) - NO_TYPE - {"var", "in", "out", "ref"}

        if v not in self.types:
            self.types[v] = set().union(*[types(self.run[g]) for g, w in self.words.items() if v in w])
        found = types(t) or self.types[v]
        return (bool(found & down) or not found and v not in self.known - down) and v not in COPY.findall(t)

    def assigned(self, name, down, home):
        """Does the game assign to this property of these classes?"""
        for g, t in self.run.items():
            if name in self.words[g]:
                for m in re.finditer(r"(?:(\w+|[\])])\s*(\.)\s*)?\b" + name + r"\s*(?:=(?!=|>)|[-+*/%&|^]=|\+\+|--)", t):
                    v = m.group(1)
                    if g in home if not v or v in ("this", "base") else v in "])" or self.may_be(v, t, down):
                        return True
        return False

    def repeats(self, k, first, n, w, path):
        """Does the start method write only what the asset already says (on = door.open; if (on) Open();)? That resets nothing."""
        t, seen = self.run[k["file"]], []
        for name, _, a, b in k["methods"]:
            if name == first:
                for at in [w] if n == first else [a + m.start() for m in re.finditer(r"\b" + n + r"\s*\(", t[a:b])]:
                    test = re.search(r"\bif\s*\(([^;{}]*)\)\s*(?:\{[^{}]*)?$", t[a:at])
                    copies = set(re.findall(r"\b(\w+)\s*=\s*(?:this\.)?" + path, t[a:at]))
                    seen.append(bool(test and (re.search(path, test.group(1)) or copies & set(re.findall(r"\w+", test.group(1))))))
        return bool(seen) and all(seen)

    def members(self, hits, names, body, mine, about, down, reach):
        """{"Thing.OnDisable"} when every object that joins this list takes itself out as its scene ends: a runtime set, an event's listeners."""
        verb = re.compile(r"(?:\w+\s*\.\s*)*?(?:" + "|".join(names) + r")\s*\.\s*(\w+)\s*\(\s*([^();]*?)\s*\)")
        ways, joined, left = {"Add": set(), "Remove": set()}, set(), {}
        starts = {id(k): seen for k, seen, _ in self.scene_calls}

        def note(way, k, n, item):
            if way == "Add":
                joined.add((k["name"], item))
            elif starts.get(id(k), {}).get(n) in END:
                left[k["name"], item] = f"{k['name']}.{starts[id(k)][n]}"

        for (g, w), (how, _, quiet) in hits.items():
            if quiet or how in ("set", "once"):
                continue
            m, (k, n) = verb.match(self.run[g], w), self.where(g, w)
            if not m or not k or m.group(1) not in ways:
                return set()                                          # something else changes it
            if k in mine:
                ways[m.group(1)] |= {x for x in body if n in reach([x])}
            else:
                note(m.group(1), k, n, m.group(2))
        for way, own in ways.items():
            call = re.compile(r"(\w+|[\])])\s*\??\s*\.\s*(?:" + "|".join(sorted(own)) + r")\s*\(\s*([^();]*?)\s*\)")
            for g in about if own else ():
                for m in call.finditer(self.run[g]):
                    k, n = self.where(g, m.start())
                    if k and k not in mine and (m.group(1) in "])" or self.may_be(m.group(1), self.run[g], down)):
                        note(way, k, n, m.group(2))
        return {left[x] for x in joined} if joined and joined <= set(left) else set()

    def session(self, files, down):
        """The bodies that run before the first Awake of a session: attributes, and Editor hooks for a press of Play or its end."""
        for f, t in [(f, self.full[f]) for f in files] + [(None, t) for t in self.hooks if down & set(re.findall(r"\w+", t))]:
            starts = [m.end() for m in SESSION.finditer(t)]
            for h in HOOK.finditer(t):
                starts += [m.end() for m in re.finditer(r"\bvoid\s+" + h.group(1) + r"\s*\(", t)]
            for s in starts:
                k = min([x for x in (t.find("{", s), t.find("=>", s)) if x >= 0], default=len(t))
                yield f, t[k:end_of(t, k) if t[k:k + 1] == "{" else t.find(";", k)]

    def scan(self):
        rows, loose = [], []
        for c in self.objects:
            up, down, mine, about = self.kin(c)
            body, setters, handed_out, parts, copied = defaultdict(list), set(), defaultdict(set), defaultdict(set), False
            for k in mine:
                setters |= k["setters"]
                for n, private, a, b in k["methods"]:
                    body[n].append((private, self.run[k["file"]][a:b]))
                    getter = GETTER.match(body[n][-1][1])
                    if getter:                                        # public List<Item> Items => items;   public Slot[] Slots => bag.slots;
                        (parts if getter.group(2) else handed_out)[getter.group(1)].add(n)

            def reach(names):
                seen, todo = set(), set(names) & set(body)
                while todo:
                    n = todo.pop()
                    seen.add(n)
                    todo |= {x for _, t in body[n] for x in called(t)} & set(body) - seen
                return seen

            quiet = ASSET | EDITOR | {k["name"] for k in mine}         # what only the asset's own start-up runs is no run state
            handed = {n for bs in body.values() for _, t in bs for n in re.findall(r"\b(\w+)\b(?!\s*\()", t)}
            while True:                                               # a method that is handed over as a listener runs later
                more = {n for n, bs in body.items() if n not in quiet | handed and all(p for p, _ in bs)
                        and {x for x, xs in body.items() for _, t in xs if n in called(t)} <= quiet}
                if not more:
                    break
                quiet |= more
            starts = list(self.session(about, down))
            session, at_home = [t for _, t in starts], [t for f, t in starts if f in {k["file"] for k in mine}]
            by_session = reach(set().union(*[called(t) for t in session]) if session else ())
            by_asset = reach(ASSET - {"Awake", "OnDestroy"})           # Unity calls those two when an asset is loaded or removed, not at Play
            stamps = set().union(*[re.findall(r"\b(\w+)\s*(?:=(?!=|>)|\+=|\+\+)|\+\+\s*(\w+)", t) for t in session]) if session else ()
            stamps = {x for pair in stamps for x in pair if x}         # "if (myRun != currentRun) reset": the session counts currentRun up
            by_stamp = reach(n for n, bs in body.items() if n not in by_session and any(stamps & set(re.findall(r"\w+", t)) for _, t in bs))
            by_scene = defaultdict(set)                               # method of the asset -> scene methods that reach it
            for k, _, calls in self.scene_calls:
                t = self.run[k["file"]]
                for x in set(calls) & set(body) if k["file"] in about else ():
                    who = {m.group(1) for m in re.compile(r"(\w+|[\])])\s*\??\s*\.\s*" + x + r"\b").finditer(t, k["a"], k["b"])}
                    if any(v in "])" or self.may_be(v, t, down) for v in who):
                        for n in reach([x]):
                            by_scene[n].add(f"{k['name']}.{calls[x]}")
            home, kept = {k["file"] for k in mine}, set().union(*[k["overrides"] for k in mine]) | self.index()[3]
            unused = {n for n in body if (not self.assigned(n, down, home) if n in setters else n in self.tools - kept)}      # or only Editor code calls it
            loads = {n for n, bs in body.items() if any(re.search(LOAD % "this", t) for _, t in bs)}
            seen_as = {}                                              # file -> variables of this type, copies left out
            for g in about:
                t = self.run[g]
                seen_as[g] = set(re.findall(r"\b(?:" + "|".join(down) + r")\s+(\w+)\s*(?=[;=,)]|in\b)", t)) - set(COPY.findall(t))
            for f in c["fields"]:
                hits, own = {}, self.own(f)
                called_as = [f["name"], *sorted((handed_out[f["name"]] | (parts[f["name"]] if own and own["plain"] else set())) - {f["name"]})]
                inside = set() if f["event"] or not (own and own["plain"]) else self.signals(self.inner(f))
                for k in mine:
                    if k["name"] in down:
                        for n, _, a, b in k["methods"]:
                            for w, how in (x for name in called_as for x in writes(self.run[k["file"]][a:b], name, own)):
                                hits[k["file"], a + w] = (how, n, n in quiet or n in unused)
                saved = f["kind"] != "not serialized"
                sets = {n for how, n, _ in hits.values() if how == "set"} | (loads if saved else set())
                scene_sets = set().union(*[by_scene[n] for n in sets & set(by_scene)])
                for g, names in seen_as.items():
                    t = self.run[g]
                    for v in names:
                        found = [x for name in called_as if name in self.words[g] for x in writes(t, v + r"\s*\.\s*" + name, own, r"\b")]
                        found += [(m.start(), "load") for m in re.finditer(LOAD % v, t)] if saved else []
                        for w, how in found:
                            k, n = self.where(g, w)
                            if (g, w) in hits or f["event"] and how == "change":
                                continue
                            if how != "load":                         # loading alone is no reason to list a value
                                hits[g, w] = (how, f"{k['name'] if k else '?'}.{n}", False)
                            first = next((s for x, s, _ in self.scene_calls if x is k), {}).get(n)
                            if how in ("set", "load") and first and not self.repeats(k, first, n, w, r"\b" + v + r"\s*\.\s*(?:" + "|".join(called_as) + r")\b"):
                                scene_sets.add(f"{k['name']}.{first}")
                    if f["event"] and f["name"] in self.words[g]:
                        loose += self.listeners(f"{c['name']}.{f['name']}", r"\s*\.\s*" + f["name"], g, names)
                    for e in sorted(inside & self.words[g]):          # bag.Slots[i].changed += Redraw
                        step = r"(?:\s*\[[^\]]*\])?"
                        path = r"\s*\.\s*(?:" + "|".join(called_as) + r")\b" + step + r"(?:\s*\.\s*\w+" + step + r")*?\s*\.\s*" + e
                        loose += self.listeners(f"{c['name']}.{f['name']}: {e}", path, g, names)
                members = set() if f["event"] else self.members(hits, called_as, body, mine, about, down, reach)
                cached = {n for how, n, _ in hits.values() if how == "once"}
                if f["event"] or not [n for how, n, q in hits.values() if not q and how != "once" and not (how == "slot" and n in cached)]:
                    continue                                          # nothing, or a cache that is filled once
                zero = f["name"] + r"\s*(?:=(?!=)|\.\s*Clear\b)"
                direct = bool(sets & by_session) or any(re.search(r"\.\s*" + zero, t) for t in session) or any(re.search(r"\b" + zero, t) for t in at_home)
                fresh = {"no domain reload": direct or bool(sets & by_stamp),
                         "domain reload": direct or f["kind"] == "not serialized" or bool(sets & by_asset)}
                if copied is False:                                   # a base class without an asset of its own: every child has to be copied
                    heirs = [self.copied(self.kin(k)[0]) for k in mine if k["name"] in down - {c["name"]} and self.assets_of([k])]
                    copied = self.copied(up) or (heirs[0] if heirs and all(heirs) and not self.assets_of([c]) else None)
                rows.append({"class": c["name"], "field": f["name"], "type": f["type"], "kind": f["kind"], "file": self.rel(c["file"]),
                             "line": self.line(c["file"], f["at"]), "fresh": fresh, "scene": sorted(scene_sets | members), "members": bool(members), "copied": copied,
                             "assets": self.assets_of([k for k in mine if k["name"] in down]), "held": self.held(mine, about),
                             "writes": sorted({f"{self.rel(g)}:{self.line(g, w)} {n}" for (g, w), (_, n, q) in hits.items() if not q})})
        return rows, loose

    def signals(self, name, seen=()):
        """Names of the delegate fields in a plain class and in the plain classes that it holds."""
        fields = [f for c in self.classes if c["name"] == name and name in self.plain and name not in seen for f in c["fields"]]
        return {f["name"] for f in fields if f["event"]}.union(*[self.signals(self.inner(f), (*seen, name)) for f in fields if not f["event"]])

    def listeners(self, event, way, g, names):
        """Handlers that join an event of the asset and never leave it in the same file. way is the pattern from the variable to the event.

        Also another asset that joins in a method of the game and leaves in OnDisable: without a domain reload Unity does not call that."""
        t = self.run[g]
        for v in sorted(names):
            path = r"\b" + v + way + r"\s*"
            for m in re.finditer(path + r"(?:\+=|\.\s*AddListener\s*\()\s*([^;]{1,200})", t):
                handler = re.match(r"(?:new\s+[\w.]+\s*\(\s*)?(?:this\.)?((?:\w+\.)*\w+)\s*\)*\s*$", m.group(1))
                off = [self.where(g, x.start())[1] for x in re.finditer(path + r"(?:-=|\.\s*RemoveListener\s*\()\s*(?:new\s+[\w.]+\s*\(\s*)?(?:this\.)?"
                                                                        + re.escape(handler.group(1)) + r"\b", t)] if handler else []
                k, n = self.where(g, m.start())
                late = off and k in self.objects and n not in ASSET and set(off) <= {"OnDisable", "OnDestroy"}
                if not off or late:
                    yield {"event": event, "file": self.rel(g), "line": self.line(g, m.start()), "in": f"{k['name'] if k else '?'}.{n}",
                           "leaves": f"leaves only in {off[0]}, which no session without a domain reload calls" if late else "never leaves",
                           "handler": handler.group(1) if handler else "a lambda (it cannot leave)"}

    def rel(self, f):
        return f.relative_to(self.root).as_posix()

    def index(self):
        """guid -> path for every file with a .meta, the guids each text asset names, and the methods that events in the Inspector call."""
        if not hasattr(self, "_index"):
            tops = [d for d in (self.root / "Assets", self.root / "Packages") if d.is_dir()] or [self.root]
            ids, uses, wired = {}, {}, set()
            for f in (p for t in tops for p in t.rglob("*") if p.is_file()):
                if f.suffix == ".meta":
                    m = re.search(r"^guid: (\w{32})", read(f), re.M)
                    if m:
                        ids[m.group(1)] = f.with_suffix("")
                elif f.suffix in (".asset", ".prefab", ".unity") and f.stat().st_size < 30_000_000:
                    text = read(f)
                    uses[f] = set(re.findall(r"guid: (\w{32})", text))
                    wired |= set(re.findall(r"m_MethodName: (?:set_)?(\w+)", text))
            self._index = ids, uses, {p: g for g, p in ids.items()}, wired
        return self._index

    def assets_of(self, classes):
        _, uses, guid, _ = self.index()
        scripts = {guid.get(c["file"]) for c in classes} - {None}
        return sorted(self.rel(f) for f, ids in uses.items() if f.suffix == ".asset" and ids & scripts)

    def scenes_without(self, asset):
        """Build scenes that do not reach the asset through any chain of references."""
        ids, uses, guid, _ = self.index()
        settings = self.root / "ProjectSettings/EditorBuildSettings.asset"
        listed = re.findall(r"enabled: 1\s*\n\s*path: (.+)", read(settings)) if settings.exists() else []
        want, out = guid.get(self.root / asset), []
        for s in (self.root / p.strip() for p in listed):
            seen, todo = set(), [s]
            while todo:
                f = todo.pop()
                if f not in seen:
                    seen.add(f)
                    todo += [ids[g] for g in uses.get(f, ()) if g in ids]
            if self.root / asset not in seen:
                out.append(s.stem)
        return out if want and len(out) < len(listed) else []

    def held(self, mine, about):
        """Does a static field, or a flag, keep the asset in memory between scenes?"""
        static = re.compile(r"\bstatic\b[^;=(){}]*\b(?:" + "|".join(k["name"] for k in mine) + r")\b[^;(){}]*[;=]")
        return any(static.search(self.run[f]) for f in about) or any("DontUnloadUnusedAsset" in self.words[k["file"]] for k in mine)

    def setting(self):
        """What the project's own files say; None when they leave it to a Unity that no longer reloads by default."""
        t, v = [read(f) if f.exists() else "" for f in (self.root / "ProjectSettings" / n for n in ("EditorSettings.asset", "ProjectVersion.txt"))]
        on, opt = re.search(r"m_EnterPlayModeOptionsEnabled: (\d)", t), re.search(r"m_EnterPlayModeOptions: (\d+)", t)
        if on and opt:
            return "no domain reload" if on.group(1) == "1" and int(opt.group(1)) & 1 else "domain reload"
        unity = re.search(r"m_EditorVersion: (\d+)\.(\d+)", v)
        return "domain reload" if unity and (int(unity.group(1)), int(unity.group(2))) < (6000, 6) else None


def read(f):
    raw = f.read_bytes()
    text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def some(names, n):
    return ", ".join(names[:n]) + (f" and {len(names) - n} more" if len(names) > n else "")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project", nargs="?", default=".")
    ap.add_argument("--all", action="store_true", help="also list what starts fresh")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.project).resolve()
    p = Project(root) if root.is_dir() else None
    if not p or not p.full:
        print(f"no C# files under {root}", file=sys.stderr)
        return 2
    setting = p.setting()
    judged = setting or "no domain reload"
    rows, loose = p.scan()
    for r in rows:
        r["state"] = "FRESH" if r["fresh"][judged] else "COPIED" if r["copied"] else "SCENE" if r["scene"] else "STALE"
    library = not any(r["assets"] for r in rows)                      # a package has no assets of its own: judge the classes
    here = [r for r in rows if r["assets"] or library]
    lost = {a: s for r in here if not (r["held"] or r["copied"] or r["members"]) for a in r["assets"] for s in [p.scenes_without(a)] if s}
    stale = [r for r in here if r["state"] == "STALE"]
    if args.json:
        print(json.dumps({"setting": setting, "judged": judged, "fields": rows, "listeners": loose, "scenes": lost}, indent=1))
        return 1 if stale else 0
    print(f"{root.name}: {len(p.full)} runtime scripts, {len(p.objects)} ScriptableObject classes, {len(rows)} fields written while playing")
    print(f"Play setting: {setting or 'not in the project settings'}" + ("" if setting else "; judged as no domain reload, the default since Unity 6.6"))
    for state in ("STALE", "SCENE", "FRESH")[:3 if args.all else 2]:
        for r in (r for r in here if r["state"] == state):
            print(f"{state}  {r['file']}:{r['line']}  {r['class']}.{r['field']} ({r['type']}, {r['kind']}; {len(r['assets'])} assets)"
                  f"  written at {some(r['writes'], 3)}{'; reset by ' + some(r['scene'], 3) if state == 'SCENE' else ''}")
    for place in sorted({r["copied"] for r in here if r["state"] == "COPIED"}):
        part = [r for r in here if r["state"] == "COPIED" and r["copied"] == place]
        print(f"COPIED {place}  makes copies of {some(sorted({r['class'] for r in part}), 3)}"
              f" ({len(part)} fields written while playing): fine as long as the game changes only the copies")
    for x in loose:
        print(f"STAYS  {x['file']}:{x['line']}  {x['in']} joins {x['event']} and {x['leaves']}: {x['handler']}")
    for a, s in sorted(lost.items()):
        print(f"UNLOAD {a}  not referenced by {some(s, 6)}: loading one of them alone ends the run")
    other = "domain reload" if judged == "no domain reload" else "no domain reload"
    print(f"{len(stale)} stale, {sum(r['state'] == 'SCENE' for r in here)} reset by a scene, {sum(r['state'] == 'FRESH' for r in here)} fresh"
          f"{', ' + str(sum(r['state'] == 'COPIED' for r in here)) + ' on assets that get copied' if any(r['state'] == 'COPIED' for r in here) else ''}; "
          f"with {other}: {sum(not (r['fresh'][other] or r['scene'] or r['copied']) for r in here)} stale"
          + (f"; {len(rows) - len(here)} more in classes without an asset (instances made at runtime)" if len(rows) > len(here) else ""))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
