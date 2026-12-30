// Editor side of unity_scene.py: builds a scene from a spec, sets prefab and object properties,
// renders fixed views and inspects the result. The driver copies this file into a temporary folder
// under Assets, runs it in batch mode or in the open Editor, and deletes it afterwards.
// Unity 6000.0 and newer. No package references: URP is reached by reflection.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;

public static class UnityAgentScene
{
    // ---- Request and result (JsonUtility: no dictionaries, absent keys keep these defaults) ----

    [Serializable] public class Request
    {
        public string[] ops = new string[0];      // build, set, list, inspect, shots, shaders
        public string scene = "", shaders = "";
        public string result = "";
        public string outDir = "";
        public int width = 1280, height = 720;
        public Spec spec = new Spec();
        public Edit[] edits = new Edit[0];
        public View[] views = new View[0];
    }

    [Serializable] public class Spec
    {
        public string scene = "", folder = "";
        public Mat[] materials = new Mat[0];
        public Prefab[] prefabs = new Prefab[0];
        public Obj[] objects = new Obj[0];
        public string[] remove = new string[0];
        public Env environment = new Env();
        public View[] views = new View[0];
    }

    [Serializable] public class Mat
    {
        public string name = "", color = "", emission = "", shader = "";
        public float metallic = -1, smoothness = -1, emissionStrength = 1;
    }

    [Serializable] public class Prefab { public string path = ""; public Obj[] objects = new Obj[0]; }

    [Serializable] public class Env
    {
        public string ambient = "", fog = "";
        public float fogDensity = 0.01f;
    }

    [Serializable] public class Obj
    {
        public string name = "", kind = "empty", asset = "", parent = "", material = "", tag = "";
        public float[] position = new float[0], rotation = new float[0], scale = new float[0], size = new float[0];
        public string on = "";
        public Beside beside = new Beside();
        public Repeat repeat = new Repeat();
        public string light = "", color = "", shadows = "";
        public float intensity = -1, range = -1, spotAngle = -1;
        public float[] lookAt = new float[0];
        public float fov = -1, orthoSize = -1;
        public string background = "";
    }

    [Serializable] public class Beside { public string target = "", side = "right"; public float gap = 0; }

    [Serializable] public class Repeat
    {
        public int count = 0;
        public float[] step = new float[0];
        public float radius = 0, startAngle = 0;
        public bool faceCenter = false;
    }

    [Serializable] public class View
    {
        public string name = "", background = "";
        public float[] position = new float[0], lookAt = new float[0], from = new float[0];
        public string[] frame = new string[0];
        public float fov = 40, orthoSize = -1;
    }

    [Serializable] public class Edit
    {
        public string target = "", @object = "", component = "", property = "", value = "";
    }

    [Serializable] public class Result
    {
        public bool ok = true;
        public string unity = "", pipeline = "", scene = "";
        public List<string> errors = new List<string>(), notes = new List<string>();
        public List<string> created = new List<string>(), updated = new List<string>();
        public List<string> removed = new List<string>(), notInSpec = new List<string>();
        public int unchanged;
        public List<EditDone> edits = new List<EditDone>();
        public List<Instance> instances = new List<Instance>();
        public List<Row> objects = new List<Row>();
        public List<Shot> shots = new List<Shot>();
        public List<Problem> problems = new List<Problem>();
        public List<string> shaders = new List<string>();
    }

    [Serializable] public class EditDone { public string target = "", @object = "", property = "", before = "", after = ""; }
    [Serializable] public class Instance { public string scene = "", @object = "", property = "", value = ""; public bool overridden; }
    [Serializable] public class Row
    {
        public string path = "", prefab = "";
        public bool active;
        public Vector3 position, rotation, size;
        public List<string> components = new List<string>(), materials = new List<string>();
    }
    [Serializable] public class Shot
    {
        public string name = "", file = "";
        public Vector3 position, rotation;
        public float fov, orthoSize;
        public bool blank;
        public List<string> seen = new List<string>(), notSeen = new List<string>(), cutOff = new List<string>();
    }
    [Serializable] public class Problem { public string level = "", type = "", @object = "", detail = ""; }

    static Result R;
    static bool sceneChanged, building;

    // ---- Entry points ----

    /// Batch mode: -executeMethod UnityAgentScene.RunBatch -agentScene request.json
    public static void RunBatch()
    {
        var args = Environment.GetCommandLineArgs();
        int i = Array.IndexOf(args, "-agentScene");
        int code = 1;
        try { code = i >= 0 && Run(args[i + 1]) == "ok" ? 0 : 1; }
        catch (Exception e) { Debug.LogException(e); }
        EditorApplication.Exit(code);
    }

    /// Open Editor: called through the Pipeline package's eval. Returns "ok" or "failed".
    public static string Run(string requestPath)
    {
        var req = JsonUtility.FromJson<Request>(File.ReadAllText(requestPath));
        R = new Result { unity = Application.unityVersion, pipeline = PipelineName() };
        sceneChanged = building = false;
        SceneSetup[] setup = null;
        bool async = ShaderUtil.allowAsyncCompilation;
        try
        {
            if (!Application.isBatchMode) setup = GuardOpenEditor();
            ShaderUtil.allowAsyncCompilation = false;
            Execute(req);
        }
        catch (Exception e)
        {
            R.errors.Add(e is InvalidOperationException ? e.Message : e.ToString());
            if (building)
            {
                R.created.RemoveAll(x => !x.StartsWith("Assets/")); R.updated.RemoveAll(x => !x.StartsWith("Assets/")); R.removed.Clear();
                R.notes.Add("the scene itself was not saved");
            }
        }
        finally
        {
            ShaderUtil.allowAsyncCompilation = async;
            if (setup != null && setup.Length > 0 && setup.All(s => !string.IsNullOrEmpty(s.path)))
                EditorSceneManager.RestoreSceneManagerSetup(setup);
            else if (setup != null) R.notes.Add("the Editor had an unsaved, empty scene open; " + R.scene + " is open now");
        }
        R.ok = R.errors.Count == 0;
        File.WriteAllText(req.result, JsonUtility.ToJson(R, true));
        return R.ok ? "ok" : "failed";
    }

    static SceneSetup[] GuardOpenEditor()
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode) throw Stop("BLOCKED: the Editor is in Play Mode");
        if (PrefabStageUtility.GetCurrentPrefabStage() != null) throw Stop("BLOCKED: a prefab is open for editing");
        for (int i = 0; i < SceneManager.sceneCount; i++)
            if (SceneManager.GetSceneAt(i).isDirty)
                throw Stop("BLOCKED: the open scene '" + SceneManager.GetSceneAt(i).name + "' has unsaved changes");
        return EditorSceneManager.GetSceneManagerSetup();
    }

    static void Execute(Request q)
    {
        string scene = q.scene;
        if (q.ops.Contains("shaders")) { CheckShaders(q.shaders); return; }
        if (q.ops.Contains("build")) { Build(q.spec); scene = q.spec.scene; }
        if (q.ops.Contains("set"))
        {
            if (q.spec.materials.Length > 0) EnsureFolder(q.spec.folder);
            foreach (var m in q.spec.materials) EnsureMaterial(m, q.spec.folder + "/" + m.name + ".mat");
            ApplyEdits(q.edits);
        }
        if (scene != "" && q.ops.Any(o => o == "list" || o == "inspect" || o == "shots")) Open(scene);
        R.scene = scene;
        if (q.ops.Contains("list")) ListObjects(SceneManager.GetActiveScene().GetRootGameObjects());
        if (q.ops.Contains("shots") || q.ops.Contains("inspect"))
        {
            if (SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null)
                throw Stop("no graphics device: do not pass -nographics when pictures are wanted");
            var views = q.views.Length > 0 ? q.views : q.spec.views;
            var units = Units();
            var shots = Shoot(units, views.ToList(), q);
            if (q.ops.Contains("shots")) R.shots = shots;
            if (q.ops.Contains("inspect")) Inspect(units, shots);
        }
    }

    static void Open(string path)
    {
        if (SceneManager.sceneCount == 1 && SceneManager.GetActiveScene().path == path) return;
        if (!File.Exists(path)) throw Stop("no such scene: " + path);
        EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
    }

    static InvalidOperationException Stop(string m) => new InvalidOperationException(m);

    // ---- Shaders: compile what the project will use, and say what each one leaves out ----

    static void CheckShaders(string what)
    {
        var paths = AssetDatabase.IsValidFolder(what)
            ? AssetDatabase.FindAssets("t:Shader", new[] { what }).Select(AssetDatabase.GUIDToAssetPath).Distinct().OrderBy(x => x, StringComparer.Ordinal).ToArray()
            : new[] { what };
        if (paths.Length == 0) throw Stop("no shader under " + what);
        StartPipeline();
        var renderers = Renderers();
        foreach (var path in paths)
        {
            var s = AssetDatabase.LoadAssetAtPath<Shader>(path);
            if (s == null) throw Stop("no shader at " + path);
            CheckShader(s, path, renderers);
        }
    }

    /// Until the pipeline has drawn once, Unity picks every shader's fallback, and URP's own Lit reads as one pink pass.
    static void StartPipeline()
    {
        if (GraphicsSettings.currentRenderPipeline == null) return;
        if (SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null) throw Stop("no graphics device: do not pass -nographics when shaders are checked");
        var go = new GameObject("UnityAgentShaderCheck") { hideFlags = HideFlags.HideAndDontSave };
        var rt = RenderTexture.GetTemporary(16, 16, 24);
        try { var cam = go.AddComponent<Camera>(); cam.enabled = false; cam.cullingMask = 0; cam.targetTexture = rt; cam.Render(); cam.targetTexture = null; }
        finally { Object.DestroyImmediate(go); RenderTexture.ReleaseTemporary(rt); }
    }

    class Renderer_ { public string name; public bool deferred, clustered, primed, normals; }

    /// Every renderer the project can switch to. Read through SerializedObject, so the file compiles without URP.
    static List<Renderer_> Renderers()
    {
        var pipes = new List<RenderPipelineAsset> { GraphicsSettings.defaultRenderPipeline };
        for (int i = 0; i < QualitySettings.names.Length; i++) pipes.Add(QualitySettings.GetRenderPipelineAssetAt(i));
        var found = new Dictionary<Object, Renderer_>();
        foreach (var pipe in pipes.Where(p => p != null).Distinct())
        {
            var list = new SerializedObject(pipe).FindProperty("m_RendererDataList");
            for (int i = 0; list != null && i < list.arraySize; i++)
            {
                var data = list.GetArrayElementAtIndex(i).objectReferenceValue;
                if (data == null || found.ContainsKey(data)) continue;
                var so = new SerializedObject(data);
                var mode = so.FindProperty("m_RenderingMode"); var prime = so.FindProperty("m_DepthPrimingMode"); var extra = so.FindProperty("m_RendererFeatures");
                if (mode == null) continue;   // the 2D renderer
                var r = new Renderer_ { name = data.name, deferred = mode.intValue == 1 || mode.intValue == 3, clustered = mode.intValue >= 2 };
                r.primed = !r.deferred && prime != null && prime.intValue > 0;
                for (int k = 0; extra != null && k < extra.arraySize; k++)
                {
                    var f = extra.GetArrayElementAtIndex(k).objectReferenceValue;
                    var on = f == null ? null : new SerializedObject(f).FindProperty("m_Active");
                    r.normals |= f != null && f.GetType().Name == "ScreenSpaceAmbientOcclusion" && (on == null || on.boolValue);
                }
                found[data] = r;
            }
        }
        return found.Values.ToList();
    }

    static void CheckShader(Shader s, string path, List<Renderer_> renderers)
    {
        var errors = new Dictionary<string, List<string>>();   // message -> where it was met
        void Fault(string where, IEnumerable<ShaderMessage> ms)
        {
            foreach (var m in ms.Where(m => m.severity == UnityEditor.Rendering.ShaderCompilerMessageSeverity.Error))
            {
                int cut = m.file.Replace('\\', '/').IndexOf("/PackageCache/");
                string key = (m.file == "" || m.file == path ? "line " : (cut >= 0 ? "Packages/" + m.file.Substring(cut + 14) : m.file) + ":") + m.line + " " + m.message;
                if (!errors.TryGetValue(key, out var at)) errors[key] = at = new List<string>();
                if (!at.Contains(where)) at.Add(where);
            }
        }

        var pipe = GraphicsSettings.currentRenderPipeline;
        var data = ShaderUtil.GetShaderData(s);
        var sub = data.ActiveSubshader;
        int subIndex = data.ActiveSubshaderIndex;
        bool graph = !path.EndsWith(".shader", StringComparison.OrdinalIgnoreCase), broken = ShaderUtil.ShaderHasError(s);
        var modes = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var buffers = new List<(string pass, int size, Dictionary<string, int> at)>();   // only the fields that variant uses
        var outside = new SortedSet<string>();
        var props = new HashSet<string>();
        for (int i = 0; i < s.GetPropertyCount(); i++)
            props.Add(s.GetPropertyName(i) + (s.GetPropertyType(i) == ShaderPropertyType.Texture ? "_ST" : ""));
        bool? mesh = null;   // no vertex stage compiled: not known
        bool lights = false, clusterKeyword = false;
        int passes = sub == null ? 0 : sub.PassCount;
        for (int i = 0; i < passes; i++)
        {
            var pass = sub.GetPass(i);
            if (pass.IsGrabPass) continue;
            string mode = pass.FindTagValue(new ShaderTagId("LightMode")).name, name = pass.Name != "" ? pass.Name : "pass " + i;
            modes.Add(mode);
            var id = new PassIdentifier((uint)subIndex, (uint)i);
            foreach (UnityEditor.Rendering.ShaderType type in Enum.GetValues(typeof(UnityEditor.Rendering.ShaderType)))
            {
                if (type == UnityEditor.Rendering.ShaderType.RayTracing || !pass.HasShaderStage(type)) continue;
                var keys = ShaderUtil.GetPassKeywords(s, id, type).Where(k => k.type != ShaderKeywordType.BuiltinDefault).Select(k => k.name).Distinct().ToList();
                if (mode.StartsWith("UniversalForward"))
                {
                    lights |= keys.Contains("_ADDITIONAL_LIGHTS");
                    clusterKeyword |= keys.Contains("_CLUSTER_LIGHT_LOOP") || keys.Contains("_FORWARD_PLUS");
                }
                // One keyword at a time: an error behind a keyword that is off does not show in the console. A graph's code is generated.
                foreach (var key in new[] { "" }.Concat(graph ? new List<string>() : keys))
                {
                    var made = pass.CompileVariant(type, key == "" ? new string[0] : new[] { key }, Compiler(), EditorUserBuildSettings.activeBuildTarget);
                    Fault(name + (key == "" ? "" : " with " + key), made.Messages);
                    broken |= !made.Success;
                    if (!made.Success) continue;
                    if (type == UnityEditor.Rendering.ShaderType.Vertex) mesh = mesh != false && made.Attributes.Contains(VertexAttribute.Position);   // a full-screen pass has none
                    foreach (var b in made.ConstantBuffers)
                        if (b.Name == "UnityPerMaterial")
                            buffers.Add((name, b.Size, b.Fields.ToDictionary(f => f.Name, f => f.Index)));
                        else outside.UnionWith(b.Fields.Select(f => f.Name).Where(props.Contains));
                }
            }
        }
        if (broken && errors.Count == 0) Fault("import", ShaderUtil.GetShaderMessages(s));
        foreach (var e in errors)
        {
            var always = e.Value.Where(w => !w.Contains(" with ")).ToList();   // fails with every keyword: name the pass once
            Add("error", "compile", path, e.Key + " (" + string.Join(", ", always.Count > 0 ? always : e.Value.Take(4)) + ")");
        }
        if (broken && errors.Count == 0) Add("error", "compile", path, "does not compile, and Unity gives no message");
        string pink = errors.Count > 0 ? "" : Pink(s);
        if (pink != "") Add("error", "broken-shader", path, pink);

        if (pipe != null && pink == "")
        {
            var clash = (from a in buffers from b in buffers where a.size != b.size || a.at.Any(f => b.at.TryGetValue(f.Key, out int k) && k != f.Value) select (a, b)).FirstOrDefault();
            var loose = buffers.SelectMany(b => b.at.Keys).Distinct().Where(f => !props.Contains(f) && !Regex.IsMatch(f, "^unity_|_(TexelSize|HDR|MipInfo)$")).OrderBy(f => f, StringComparer.Ordinal).ToList();
            if (loose.Count > 0)
                Add("check", "no-srp-batching", path, "in UnityPerMaterial but not in Properties: " + string.Join(", ", loose.Take(6)) + "; add them there ([HideInInspector] when only a script sets them)");
            if (outside.Count > 0)
                Add("check", "no-srp-batching", path, "outside CBUFFER_START(UnityPerMaterial): " + string.Join(", ", outside.Take(6)) + "; each object is then set up on its own");
            else if (clash.a.pass != null)
                Add("check", "no-srp-batching", path, "UnityPerMaterial differs between " + clash.a.pass + " (" + clash.a.size + " bytes) and " + clash.b.pass + " (" + clash.b.size + " bytes): declare it once, in HLSLINCLUDE");
        }
        if (pipe != null && pipe.GetType().Name.StartsWith("Universal") && pink == "" && mesh == true && s.renderQueue <= 2500 && !modes.Contains("Universal2D"))
        {
            if (FallbackCasts(s)) modes.Add("ShadowCaster");
            CheckPasses(path, modes, renderers, lights && !clusterKeyword);
        }
        else if (pipe != null && lights && !clusterKeyword && renderers.Any(r => r.clustered)) CheckPasses(path, null, renderers, true);

        R.shaders.Add(path + ": " + s.name + ", " + passes + " pass(es)");
    }

    /// Unity takes a missing shadow pass from the Fallback shader. It takes no other pass from there.
    static bool FallbackCasts(Shader s)
    {
        for (int hop = 0; hop < 8 && s != null; hop++)
        {
            s = Shader.Find(new SerializedObject(s).FindProperty("m_ParsedForm.m_FallbackName")?.stringValue ?? "");
            var sub = s == null ? null : ShaderUtil.GetShaderData(s).ActiveSubshader;
            for (int i = 0; sub != null && i < sub.PassCount; i++)
                if (string.Equals(sub.GetPass(i).FindTagValue(new ShaderTagId("LightMode")).name, "ShadowCaster", StringComparison.OrdinalIgnoreCase)) return true;
        }
        return false;
    }

    /// What an opaque shader loses in URP for each pass it does not have (modes null: only the light keyword).
    static void CheckPasses(string path, HashSet<string> modes, List<Renderer_> renderers, bool noCluster)
    {
        string Names(IEnumerable<Renderer_> r) => string.Join(", ", r.Select(x => x.name));
        var clustered = renderers.Where(r => r.clustered).ToList();
        if (noCluster && clustered.Count > 0)
            Add("error", "no-point-lights", path, "the forward pass has no '#pragma multi_compile _ _CLUSTER_LIGHT_LOOP' (_FORWARD_PLUS before Unity 6.1), and renderer " + Names(clustered) + " is Forward+ or Deferred+: only the main light reaches it");
        if (modes == null) return;
        bool depth = modes.Contains("DepthOnly"), normals = modes.Contains("DepthNormals") || modes.Contains("DepthNormalsOnly");
        var deferred = renderers.Where(r => r.deferred).ToList(); var primed = renderers.Where(r => r.primed).ToList(); var occluded = renderers.Where(r => r.normals).ToList();
        if (deferred.Count > 0 && modes.Contains("UniversalForward") && !modes.Contains("UniversalForwardOnly") && !modes.Contains("UniversalGBuffer"))
            Add("error", "not-drawn", path, "renderer " + Names(deferred) + " is deferred, and the shader has neither a UniversalForwardOnly nor a UniversalGBuffer pass: at most its shadow shows");
        if (!depth && primed.Count > 0) Add("error", "not-drawn", path, "renderer " + Names(primed) + " uses depth priming, and the shader has no DepthOnly pass: it is not drawn while priming is on");
        var gone = new List<string>();
        if (!modes.Contains("ShadowCaster")) gone.Add("ShadowCaster (casts no shadow)");
        if (!depth) gone.Add("DepthOnly (effects that read the depth texture may look through it)");
        if (!normals) gone.Add("DepthNormals (no ambient occlusion" + (occluded.Count > 0 ? ", which renderer " + Names(occluded) + " has on" : "") + ")");
        if (gone.Count > 0) Add("check", "missing-pass", path, "opaque, without " + string.Join(", ", gone));
    }

    static UnityEditor.Rendering.ShaderCompilerPlatform Compiler()
    {
        switch (SystemInfo.graphicsDeviceType)
        {
            case GraphicsDeviceType.Metal: return UnityEditor.Rendering.ShaderCompilerPlatform.Metal;
            case GraphicsDeviceType.Vulkan: return UnityEditor.Rendering.ShaderCompilerPlatform.Vulkan;
            case GraphicsDeviceType.OpenGLCore: return UnityEditor.Rendering.ShaderCompilerPlatform.OpenGLCore;
            default: return UnityEditor.Rendering.ShaderCompilerPlatform.D3D;
        }
    }

    // ---- Build: make the scene match the spec, touching only what differs ----

    static readonly Dictionary<string, Material> mats = new Dictionary<string, Material>();

    static void Build(Spec s)
    {
        mats.Clear();
        building = true;
        string folder = s.folder != "" ? s.folder.TrimEnd('/') : Path.ChangeExtension(s.scene, null).Replace('\\', '/');
        if (s.materials.Length > 0) EnsureFolder(folder);
        foreach (var m in s.materials) mats[m.name] = EnsureMaterial(m, folder + "/" + m.name + ".mat");
        foreach (var p in s.prefabs) EnsurePrefab(p);

        if (File.Exists(s.scene)) Open(s.scene);
        else
        {
            EnsureFolder(Path.GetDirectoryName(s.scene).Replace('\\', '/'));
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            sceneChanged = true;
        }
        var scene = SceneManager.GetActiveScene();
        Environment_(s.environment);
        foreach (var path in s.remove)
        {
            var go = Find(path, null);
            if (go == null) continue;
            Object.DestroyImmediate(go);
            R.removed.Add(path); sceneChanged = true;
        }
        var named = new HashSet<GameObject>();
        foreach (var o in Expand(s.objects)) named.Add(Ensure(o, null));
        foreach (var root in scene.GetRootGameObjects()) Unnamed(root, named, null);
        if (sceneChanged)
        {
            EditorSceneManager.MarkSceneDirty(scene);
            if (!EditorSceneManager.SaveScene(scene, s.scene)) throw Stop("could not save " + s.scene);
        }
        building = false;
    }

    // Lists what the spec does not name, below named objects too. The inside of a prefab instance belongs to its prefab.
    static void Unnamed(GameObject go, HashSet<GameObject> named, GameObject prefabRoot)
    {
        if (go != prefabRoot && !named.Contains(go))
        {
            if (PrefabUtility.IsPartOfPrefabInstance(go) && !PrefabUtility.IsOutermostPrefabInstanceRoot(go) && !PrefabUtility.IsAddedGameObjectOverride(go)) return;
            if (R.notInSpec.Count < 50) R.notInSpec.Add((prefabRoot != null ? prefabRoot.name + ".prefab:" : "") + PathOf(go, prefabRoot));
            return;
        }
        foreach (Transform c in go.transform) Unnamed(c.gameObject, named, prefabRoot);
    }

    static void EnsureFolder(string path)
    {
        if (path == "" || AssetDatabase.IsValidFolder(path)) return;
        string parent = Path.GetDirectoryName(path).Replace('\\', '/');
        EnsureFolder(parent);
        AssetDatabase.CreateFolder(parent, Path.GetFileName(path));
    }

    static Material EnsureMaterial(Mat m, string path)
    {
        var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
        bool made = mat == null;
        if (made)
        {
            var srp = GraphicsSettings.currentRenderPipeline;
            var shader = m.shader != "" ? Shader.Find(m.shader) : srp != null ? srp.defaultShader : Shader.Find("Standard");
            if (shader == null) throw Stop("material " + m.name + ": shader not found: " + m.shader);
            mat = new Material(shader) { name = m.name };
            // Create the asset first: URP's import step clears _EMISSION on a new material, so keywords
            // set before this line are lost without a message.
            AssetDatabase.CreateAsset(mat, path);
        }
        bool ch = false;
        if (!made && m.shader != "" && mat.shader.name != m.shader)
        {
            mat.shader = Shader.Find(m.shader) ?? throw Stop("material " + m.name + ": shader not found: " + m.shader);
            ch = true;
        }
        if (m.color != "") foreach (var p in new[] { "_BaseColor", "_Color" }) ch |= SetColor(mat, p, Col(m.color));
        if (m.metallic >= 0) ch |= SetFloat(mat, "_Metallic", m.metallic);
        if (m.smoothness >= 0) { ch |= SetFloat(mat, "_Smoothness", m.smoothness); ch |= SetFloat(mat, "_Glossiness", m.smoothness); }
        if (m.emission != "")
        {
            var c = Col(m.emission).linear * m.emissionStrength; c.a = 1;
            ch |= SetColor(mat, "_EmissionColor", c);
            if (!mat.IsKeywordEnabled("_EMISSION")) { mat.EnableKeyword("_EMISSION"); ch = true; }
            // URP keeps _EMISSION only while the flags say the material glows; otherwise its next import clears the
            // keyword without a message. 1 is realtime indirect, 4 is "treat as black"; Unity 6.7 added
            // RealtimeDirectEmission and looks at that one.
            int gi = (int)mat.globalIlluminationFlags, want = (gi & ~4) | 1;
            if (Enum.TryParse("RealtimeDirectEmission", out MaterialGlobalIlluminationFlags direct)) want |= (int)direct;
            if (gi != want) { mat.globalIlluminationFlags = (MaterialGlobalIlluminationFlags)want; ch = true; }
        }
        if (made || ch)
        {
            EditorUtility.SetDirty(mat);
            AssetDatabase.SaveAssetIfDirty(mat);   // never SaveAssets: in an open Editor that writes the user's own unsaved work
            (made ? R.created : R.updated).Add(path);
        }
        else R.unchanged++;
        return mat;
    }

    static bool SetColor(Material m, string p, Color c)
    {
        if (!m.HasProperty(p) || Near(m.GetColor(p), c)) return false;
        m.SetColor(p, c); return true;
    }

    static bool SetFloat(Material m, string p, float v)
    {
        if (!m.HasProperty(p) || Mathf.Abs(m.GetFloat(p) - v) < 1e-4f) return false;
        m.SetFloat(p, v); return true;
    }

    static void EnsurePrefab(Prefab p)
    {
        if (p.objects.Length == 0) throw Stop("prefab " + p.path + " has no objects");
        EnsureFolder(Path.GetDirectoryName(p.path).Replace('\\', '/'));
        bool exists = File.Exists(p.path), before = sceneChanged;
        int un = R.unchanged; var cr = R.created.ToList(); var up = R.updated.ToList();
        sceneChanged = false;
        GameObject root = exists ? PrefabUtility.LoadPrefabContents(p.path) : null;
        Scene temp = default;
        try
        {
            if (!exists)
            {
                temp = EditorSceneManager.NewPreviewScene();
                root = Create(p.objects[0]);
                SceneManager.MoveGameObjectToScene(root, temp);
            }
            p.objects[0].name = root.name = Path.GetFileNameWithoutExtension(p.path);
            if (!SameKind(root, p.objects[0]))
                throw Stop(p.path + ": the root is no longer a " + p.objects[0].kind + ". A root cannot be swapped without breaking its instances; put the shape in a child");
            var list = Expand(p.objects);
            Apply(root, list[0], root, !exists);
            var named = new HashSet<GameObject>();
            for (int i = 1; i < list.Count; i++) named.Add(Ensure(list[i], root));
            Unnamed(root, named, root);
            if (!exists || sceneChanged) PrefabUtility.SaveAsPrefabAsset(root, p.path);
        }
        finally
        {
            if (exists) PrefabUtility.UnloadPrefabContents(root);
            else { if (root != null) Object.DestroyImmediate(root); EditorSceneManager.ClosePreviewScene(temp); }
        }
        R.created = cr; R.updated = up; R.unchanged = un;   // the prefab counts as one thing
        if (!exists) R.created.Add(p.path); else if (sceneChanged) R.updated.Add(p.path); else R.unchanged++;
        sceneChanged = before;
    }

    static void Environment_(Env e)
    {
        if (e.ambient != "" && (RenderSettings.ambientMode != AmbientMode.Flat || !Near(RenderSettings.ambientLight, Col(e.ambient))))
        { RenderSettings.ambientMode = AmbientMode.Flat; RenderSettings.ambientLight = Col(e.ambient); sceneChanged = true; }
        if (e.fog != "" && (!RenderSettings.fog || !Near(RenderSettings.fogColor, Col(e.fog)) || Mathf.Abs(RenderSettings.fogDensity - e.fogDensity) > 1e-5f))
        {
            RenderSettings.fog = true; RenderSettings.fogMode = FogMode.ExponentialSquared;
            RenderSettings.fogColor = Col(e.fog); RenderSettings.fogDensity = e.fogDensity; sceneChanged = true;
        }
    }

    // One entry per real object: "Log" with repeat.count 4 becomes "Log 1" to "Log 4".
    static List<Obj> Expand(Obj[] objects)
    {
        var all = new List<Obj>();
        foreach (var o in objects)
        {
            if (o.repeat.count <= 0) { all.Add(o); continue; }
            for (int i = 0; i < o.repeat.count; i++)
            {
                var c = JsonUtility.FromJson<Obj>(JsonUtility.ToJson(o));
                c.name = o.name + " " + (i + 1);
                c.repeat = new Repeat();
                Vector3 p = V(o.position, Vector3.zero), r = V(o.rotation, Vector3.zero);
                if (o.repeat.radius > 0)
                {
                    float a = o.repeat.startAngle + 360f * i / o.repeat.count;
                    p += Quaternion.Euler(0, a, 0) * Vector3.forward * o.repeat.radius;
                    if (o.repeat.faceCenter) r.y += a + 180;
                }
                else p += V(o.repeat.step, Vector3.right) * i;
                c.position = new[] { p.x, p.y, p.z };
                c.rotation = new[] { r.x, r.y, r.z };
                all.Add(c);
            }
        }
        return all;
    }

    static GameObject Ensure(Obj o, GameObject prefabRoot)
    {
        GameObject parent = prefabRoot;
        if (o.parent != "") parent = Find(o.parent, prefabRoot) ?? throw Stop(o.name + ": parent not found: " + o.parent);
        string path = parent != null && parent != prefabRoot ? PathOf(parent, prefabRoot) + "/" + o.name : o.name;
        var go = Find(path, prefabRoot, true);
        bool made = go == null, replaced = false;
        int index = -1;
        if (!made && !SameKind(go, o))
        {
            if (go.transform.childCount > 0 && !PrefabUtility.IsAnyPrefabInstanceRoot(go))
                throw Stop(path + " exists with another kind and has children; rename it or list it under remove");
            index = go.transform.GetSiblingIndex();
            Object.DestroyImmediate(go);
            made = replaced = true;
        }
        if (made)
        {
            go = Create(o);
            if (prefabRoot != null) SceneManager.MoveGameObjectToScene(go, prefabRoot.scene);
            if (parent != null) go.transform.SetParent(parent.transform, false);
            if (index >= 0) go.transform.SetSiblingIndex(index);
            sceneChanged = true;
        }
        bool changed = Apply(go, o, prefabRoot, made);
        if (replaced) R.updated.Add(path + " (replaced: another kind)");
        else if (made) R.created.Add(path);
        else if (changed) R.updated.Add(path);
        else R.unchanged++;
        return go;
    }

    static bool IsPrimitive(string kind, out PrimitiveType t) => Enum.TryParse(kind, true, out t);

    static GameObject Create(Obj o)
    {
        GameObject go;
        if (o.kind == "prefab" || o.kind == "model")
        {
            var asset = AssetDatabase.LoadAssetAtPath<GameObject>(o.asset) ?? throw Stop(o.name + ": no prefab or model at " + o.asset);
            go = (GameObject)PrefabUtility.InstantiatePrefab(asset);
        }
        else if (IsPrimitive(o.kind, out var t)) go = GameObject.CreatePrimitive(t);
        else if (o.kind == "light") go = new GameObject("", typeof(Light));
        else if (o.kind == "camera") go = new GameObject("", typeof(Camera));
        else if (o.kind == "empty") go = new GameObject();
        else throw Stop(o.name + ": unknown kind " + o.kind);
        go.name = o.name;
        return go;
    }

    static bool SameKind(GameObject go, Obj o)
    {
        if (o.kind == "prefab" || o.kind == "model")
            return PrefabUtility.GetPrefabAssetPathOfNearestInstanceRoot(go) == o.asset;
        if (IsPrimitive(o.kind, out var t))
        {
            var f = go.GetComponent<MeshFilter>();
            return f != null && f.sharedMesh != null && f.sharedMesh.name == t.ToString();
        }
        if (o.kind == "light") return go.GetComponent<Light>() != null;
        if (o.kind == "camera") return go.GetComponent<Camera>() != null;
        if (go.GetComponent<Renderer>() != null && !PrefabUtility.IsPartOfPrefabInstance(go))
            R.notes.Add(o.name + " is 'empty' in the spec but the existing object has a renderer; it was left as it is. To replace it, build once with it under remove");
        return true;
    }

    // Sets every property the spec names; returns whether anything differed.
    static bool Apply(GameObject go, Obj o, GameObject prefabRoot, bool made)
    {
        bool ch = made;
        var t = go.transform;
        // Work out the final placement first, then compare it with where the object was.
        Vector3 p0 = t.localPosition, s0 = t.localScale; var r0 = t.localRotation;
        if (o.rotation.Length == 3) t.localRotation = Quaternion.Euler(V(o.rotation, Vector3.zero));
        if (o.lookAt.Length == 3 && o.position.Length == 3 && o.kind != "light" && o.kind != "camera")
            R.notes.Add(o.name + ": lookAt is only read on lights and cameras");
        if (o.scale.Length > 0) t.localScale = V(o.scale, Vector3.one);
        if (o.size.Length > 0) SetSize(go, V(o.size, Vector3.one), o.name);
        if (o.position.Length == 3) t.localPosition = V(o.position, Vector3.zero);
        if (o.beside.target != "") PlaceBeside(go, o, prefabRoot);
        if (o.on != "")
        {
            var under = Find(o.on, prefabRoot) ?? throw Stop(o.name + ": 'on' object not found: " + o.on);
            if (!Bounds_(under, out var ub, go)) throw Stop(o.on + " has nothing visible to stand on");
            float low = Bounds_(go, out var gb) ? gb.min.y - t.position.y : 0;
            var w = t.position; w.y = ub.max.y - low; t.position = w;
        }
        if ((o.kind == "light" || o.kind == "camera") && o.lookAt.Length == 3)
        {
            var d = V(o.lookAt, Vector3.zero) - t.position;
            if (d.sqrMagnitude > 1e-6f) Look(t, d);
        }
        if ((t.localPosition - p0).sqrMagnitude > 1e-8f || (t.localScale - s0).sqrMagnitude > 1e-8f || Quaternion.Angle(t.localRotation, r0) > 0.02f) ch = true;
        else { t.localPosition = p0; t.localRotation = r0; t.localScale = s0; }   // no rounding noise in the file
        if (o.tag != "" && !UnityEditorInternal.InternalEditorUtility.tags.Contains(o.tag))
            throw Stop(o.name + ": the project has no tag '" + o.tag + "'; it has " + string.Join(", ", UnityEditorInternal.InternalEditorUtility.tags));
        if (o.tag != "" && go.tag != o.tag) { go.tag = o.tag; ch = true; }
        if (o.material != "")
        {
            var mat = FindMaterial(o.material);
            foreach (var r in Own(go))
            {
                if (r.sharedMaterials.Length > 0 && r.sharedMaterials.All(m => m == mat)) continue;
                r.sharedMaterials = Enumerable.Repeat(mat, Mathf.Max(1, r.sharedMaterials.Length)).ToArray();
                ch = true;
            }
        }
        if (o.kind == "light") ch |= ApplyLight(go.GetComponent<Light>(), o, made);
        if (o.kind == "camera") ch |= ApplyCamera(go.GetComponent<Camera>(), o);
        if (ch) { sceneChanged = true; EditorUtility.SetDirty(go); }
        return ch;
    }

    static Material FindMaterial(string name)
    {
        if (mats.TryGetValue(name, out var m)) return m;
        return AssetDatabase.LoadAssetAtPath<Material>(name) ?? throw Stop("material not in the spec and not an asset path: " + name);
    }

    // size is metres along the object's own axes, whatever the mesh's native size is.
    static void SetSize(GameObject go, Vector3 size, string name)
    {
        var t = go.transform;
        Vector3 pos = t.position, was = t.localScale; var rot = t.rotation;
        t.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
        t.localScale = Vector3.one;
        bool any = Bounds_(go, out var b);
        t.localScale = was;
        t.SetPositionAndRotation(pos, rot);
        if (!any) throw Stop(name + ": size needs something with a mesh; use scale");
        var s = new Vector3(Div(size.x, b.size.x), Div(size.y, b.size.y), Div(size.z, b.size.z));
        t.localScale = s;
    }

    static float Div(float want, float have) => have < 1e-5f ? 1 : want / have;

    static void PlaceBeside(GameObject go, Obj o, GameObject prefabRoot)
    {
        var other = Find(o.beside.target, prefabRoot) ?? throw Stop(o.name + ": 'beside' object not found: " + o.beside.target);
        if (!Bounds_(other, out var ob, go) || !Bounds_(go, out var gb)) throw Stop(o.name + ": 'beside' needs two visible objects");
        var p = go.transform.position;
        var off = gb.center - p;
        switch (o.beside.side)
        {
            case "right": p.x = ob.max.x + o.beside.gap + gb.extents.x - off.x; break;
            case "left": p.x = ob.min.x - o.beside.gap - gb.extents.x - off.x; break;
            case "back": p.z = ob.max.z + o.beside.gap + gb.extents.z - off.z; break;
            case "front": p.z = ob.min.z - o.beside.gap - gb.extents.z - off.z; break;
            default: throw Stop(o.name + ": beside.side must be left, right, front or back");
        }
        if (o.position.Length != 3)   // line the other axis up with the neighbour
        {
            if (o.beside.side == "left" || o.beside.side == "right") p.z = ob.center.z - off.z; else p.x = ob.center.x - off.x;
        }
        go.transform.position = p;
    }

    static bool ApplyLight(Light l, Obj o, bool made)
    {
        bool ch = false;
        var type = o.light == "" ? l.type : (LightType)Enum.Parse(typeof(LightType), o.light, true);
        if (l.type != type) { l.type = type; ch = true; }
        if (o.color != "" && !Near(l.color, Col(o.color))) { l.color = Col(o.color); ch = true; }
        if (o.intensity >= 0 && Mathf.Abs(l.intensity - o.intensity) > 1e-4f) { l.intensity = o.intensity; ch = true; }
        if (o.range >= 0 && Mathf.Abs(l.range - o.range) > 1e-4f) { l.range = o.range; ch = true; }
        if (o.spotAngle >= 0 && Mathf.Abs(l.spotAngle - o.spotAngle) > 1e-3f) { l.spotAngle = o.spotAngle; ch = true; }
        string sh = o.shadows == "" && made ? (type == LightType.Directional ? "soft" : "none") : o.shadows;
        if (sh != "")
        {
            var want = (LightShadows)Enum.Parse(typeof(LightShadows), sh, true);
            if (l.shadows != want) { l.shadows = want; ch = true; }
        }
        return ch;
    }

    static bool ApplyCamera(Camera c, Obj o)
    {
        bool ch = false;
        if (o.fov > 0 && Mathf.Abs(c.fieldOfView - o.fov) > 1e-3f) { c.fieldOfView = o.fov; ch = true; }
        if (o.orthoSize > 0 && (!c.orthographic || Mathf.Abs(c.orthographicSize - o.orthoSize) > 1e-4f))
        { c.orthographic = true; c.orthographicSize = o.orthoSize; ch = true; }
        if (o.background != "" && (c.clearFlags != CameraClearFlags.SolidColor || !Near(c.backgroundColor, Col(o.background))))
        { c.clearFlags = CameraClearFlags.SolidColor; c.backgroundColor = Col(o.background); ch = true; }
        return ch;
    }

    // ---- Set: change serialized properties on a prefab asset or a scene object ----

    static void ApplyEdits(Edit[] edits)
    {
        foreach (var group in edits.GroupBy(e => e.target))
        {
            string target = group.Key;
            if (target.EndsWith(".prefab"))
            {
                var root = PrefabUtility.LoadPrefabContents(target);
                try
                {
                    bool ch = false;
                    foreach (var e in group)
                        ch |= SetProperty(e.@object == "" || e.@object == root.name ? root : Find(e.@object, root), e);
                    if (ch) { PrefabUtility.SaveAsPrefabAsset(root, target); R.updated.Add(target); }
                }
                finally { PrefabUtility.UnloadPrefabContents(root); }
            }
            else if (target.EndsWith(".unity"))
            {
                Open(target);
                bool ch = false;
                foreach (var e in group) ch |= SetProperty(Find(e.@object, null), e);
                if (ch) { EditorSceneManager.SaveScene(SceneManager.GetActiveScene()); R.updated.Add(target); }
            }
            else
            {
                var asset = AssetDatabase.LoadMainAssetAtPath(target) ?? throw Stop("no asset at " + target);
                bool ch = false;
                foreach (var e in group) ch |= SetOn(asset, e);
                if (ch) { EditorUtility.SetDirty(asset); AssetDatabase.SaveAssetIfDirty(asset); R.updated.Add(target); }
            }
        }
        foreach (var e in edits.Where(e => e.target.EndsWith(".prefab"))) ReportInstances(e);
        foreach (var mat in R.updated.Where(p => p.EndsWith(".mat")).Distinct().ToList()) ReportUsers(mat);
    }

    static bool SetProperty(GameObject go, Edit e)
    {
        if (go == null) throw Stop("no object '" + e.@object + "' in " + e.target);
        Object on = go;
        if (e.component != "" && e.component != "GameObject")
        {
            on = go.GetComponents<Component>().FirstOrDefault(c => c != null && c.GetType().Name == e.component);
            if (on == null) throw Stop(e.component + " not on " + go.name + "; it has " +
                string.Join(", ", go.GetComponents<Component>().Where(c => c != null).Select(c => c.GetType().Name)));
        }
        return SetOn(on, e);
    }

    static bool SetOn(Object on, Edit e)
    {
        if (on is Material mat)
        {
            if (!mat.HasProperty(e.property)) throw Stop(e.target + " has no shader property " + e.property);
            bool col = mat.HasColor(e.property);
            string was = col ? "#" + ColorUtility.ToHtmlStringRGBA(mat.GetColor(e.property)) : Num(mat.GetFloat(e.property));
            bool c = col ? SetColor(mat, e.property, Col(e.value)) : SetFloat(mat, e.property, Scaled(e.value, mat.GetFloat(e.property)));
            string now = col ? "#" + ColorUtility.ToHtmlStringRGBA(mat.GetColor(e.property)) : Num(mat.GetFloat(e.property));
            if (c) EditorUtility.SetDirty(mat);
            R.edits.Add(new EditDone { target = e.target, property = e.property, before = was, after = now });
            return c;
        }
        var so = new SerializedObject(on);
        var p = so.FindProperty(e.property);
        if (p == null)
        {
            var names = new List<string>(); var it = so.GetIterator();
            if (it.NextVisible(true)) do names.Add(it.propertyPath); while (it.NextVisible(false));
            throw Stop(e.property + " is not a property of " + on.GetType().Name + "; it has " + string.Join(", ", names));
        }
        string before = Read(p);
        Write(p, e.value);
        bool ch = so.ApplyModifiedPropertiesWithoutUndo();
        so.Update();
        R.edits.Add(new EditDone { target = e.target, @object = e.@object, property = e.property, before = before, after = Read(so.FindProperty(e.property)) });
        return ch;
    }

    static float Scaled(string v, float now) => v.StartsWith("*") ? now * F(v.Substring(1)) : F(v);

    static void Write(SerializedProperty p, string v)
    {
        switch (p.propertyType)
        {
            case SerializedPropertyType.Float: p.floatValue = Scaled(v, p.floatValue); break;
            case SerializedPropertyType.Integer: p.longValue = v.StartsWith("*") ? (long)Mathf.Round(Scaled(v, p.longValue)) : long.Parse(v, CultureInfo.InvariantCulture); break;
            case SerializedPropertyType.Boolean: p.boolValue = bool.Parse(v); break;
            case SerializedPropertyType.String: p.stringValue = v; break;
            case SerializedPropertyType.Color: p.colorValue = Col(v); break;
            case SerializedPropertyType.Vector2: { var a = v.Split(',').Select(F).ToArray(); p.vector2Value = new Vector2(a[0], a[1]); break; }
            case SerializedPropertyType.Vector3: { var a = v.Split(',').Select(F).ToArray(); p.vector3Value = new Vector3(a[0], a[1], a[2]); break; }
            case SerializedPropertyType.Enum:
                int i = Array.IndexOf(p.enumNames, v);
                if (i < 0) throw Stop(p.propertyPath + " takes one of " + string.Join(", ", p.enumNames));
                p.enumValueIndex = i; break;
            case SerializedPropertyType.ObjectReference:
                if (v == "") { p.objectReferenceValue = null; break; }
                var main = AssetDatabase.LoadMainAssetAtPath(v) ?? throw Stop("no asset at " + v);
                // The field wants one type: the file's main asset, a part of it (the sprite of a texture) or a component.
                var tries = new List<Object> { main };
                tries.AddRange(AssetDatabase.LoadAllAssetsAtPath(v).Where(x => x != null && x != main));
                var old = p.objectReferenceValue;
                foreach (var x in tries) { p.objectReferenceValue = x; if (p.objectReferenceValue == x) return; }
                p.objectReferenceValue = old;
                throw Stop(p.propertyPath + " (" + p.type + ") cannot hold anything in " + v + ", which is a " + main.GetType().Name);
            default: throw Stop(p.propertyPath + " is a " + p.propertyType + "; set one of its fields, such as " + p.propertyPath + ".x");
        }
    }

    static string Read(SerializedProperty p)
    {
        switch (p.propertyType)
        {
            case SerializedPropertyType.Float: return Num(p.floatValue);
            case SerializedPropertyType.Integer: return p.longValue.ToString(CultureInfo.InvariantCulture);
            case SerializedPropertyType.Boolean: return p.boolValue ? "true" : "false";
            case SerializedPropertyType.String: return p.stringValue;
            case SerializedPropertyType.Color: return "#" + ColorUtility.ToHtmlStringRGBA(p.colorValue);
            case SerializedPropertyType.Vector2: return p.vector2Value.ToString("F4");
            case SerializedPropertyType.Vector3: return p.vector3Value.ToString("F4");
            case SerializedPropertyType.Enum: return p.enumValueIndex >= 0 ? p.enumNames[p.enumValueIndex] : p.intValue.ToString();
            case SerializedPropertyType.ObjectReference: return p.objectReferenceValue == null ? "none" : p.objectReferenceValue.name;
            default: return p.propertyType.ToString();
        }
    }

    // A material is often shared: name everything a change to it reaches.
    static void ReportUsers(string path)
    {
        var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
        var users = new List<string>();
        foreach (var guid in AssetDatabase.FindAssets("t:Prefab t:Scene", new[] { "Assets" }))
        {
            string at = AssetDatabase.GUIDToAssetPath(guid);
            if (!AssetDatabase.GetDependencies(at, false).Contains(path)) continue;
            if (at.EndsWith(".prefab")) { users.Add(at); continue; }
            Open(at);
            foreach (var root in SceneManager.GetActiveScene().GetRootGameObjects())
                foreach (var r in root.GetComponentsInChildren<Renderer>(true))
                    if (r.sharedMaterials.Contains(mat) && !PrefabUtility.IsPartOfPrefabInstance(r))
                        users.Add(at + ":" + PathOf(r.gameObject, null));
        }
        R.notes.Add(path + " is used by " + (users.Count == 0 ? "nothing in Assets" : string.Join(", ", users.Take(30))) +
            (users.Count > 1 ? ". All of them changed; to change only one, give it its own material" : ""));
    }

    // Every scene and prefab that uses this prefab: what each copy has now, and which do not follow. The value is
    // compared, not only the override mark, because a nested prefab or a variant can override it on the way.
    static void ReportInstances(Edit e)
    {
        var asset = AssetDatabase.LoadAssetAtPath<GameObject>(e.target);
        var part = e.@object == "" || e.@object == asset.name ? asset : Find(e.@object, asset);
        Object edited = Pick(part, e.component);
        string want = Read(new SerializedObject(edited).FindProperty(e.property));
        foreach (var guid in AssetDatabase.FindAssets("t:Scene t:Prefab", new[] { "Assets" }))
        {
            string path = AssetDatabase.GUIDToAssetPath(guid);
            if (path == e.target || !AssetDatabase.GetDependencies(path, true).Contains(e.target)) continue;
            bool scene = path.EndsWith(".unity");
            if (scene) Open(path);
            var roots = scene ? SceneManager.GetActiveScene().GetRootGameObjects() : new[] { AssetDatabase.LoadAssetAtPath<GameObject>(path) };
            foreach (var root in roots)
                foreach (var t in root.GetComponentsInChildren<Transform>(true))
                {
                    var on = Pick(t.gameObject, e.component);
                    if (on == null || PrefabUtility.GetCorrespondingObjectFromSourceAtPath(on, e.target) != edited) continue;
                    var p = new SerializedObject(on).FindProperty(e.property);
                    if (p == null) continue;
                    string has = Read(p);
                    R.instances.Add(new Instance { scene = path, @object = PathOf(t.gameObject, null), property = e.property, value = has, overridden = has != want || p.prefabOverride });
                }
        }
        if (R.instances.All(i => i.property != e.property)) R.notes.Add("no scene or prefab in Assets uses " + e.target);
    }

    static Object Pick(GameObject go, string component) => component == "" || component == "GameObject" ? go
        : (Object)go.GetComponents<Component>().FirstOrDefault(c => c != null && c.GetType().Name == component);

    // ---- List ----

    static void ListObjects(GameObject[] roots)
    {
        foreach (var root in roots)
            foreach (var t in root.GetComponentsInChildren<Transform>(true))
            {
                if (R.objects.Count >= 2000) { R.notes.Add("list stopped at 2000 objects"); return; }
                var go = t.gameObject;
                var row = new Row { path = PathOf(go, null), active = go.activeInHierarchy, position = t.position, rotation = t.eulerAngles };
                if (PrefabUtility.IsAnyPrefabInstanceRoot(go)) row.prefab = PrefabUtility.GetPrefabAssetPathOfNearestInstanceRoot(go);
                if (Bounds_(go, out var b)) row.size = b.size;
                foreach (var c in go.GetComponents<Component>()) if (!(c is Transform)) row.components.Add(c == null ? "(missing script)" : c.GetType().Name);
                var r = go.GetComponent<Renderer>();
                if (r != null) row.materials = r.sharedMaterials.Select(m => m == null ? "(none)" : m.name).ToList();
                R.objects.Add(row);
            }
    }

    // ---- Snapshots ----

    // What a person would call one object: a prefab instance, or a single object with a renderer.
    class Unit { public string name; public GameObject go; public List<Renderer> rs = new List<Renderer>(); public Bounds b; }

    static List<Unit> Units()
    {
        var all = new List<Renderer>(); var lower = new HashSet<Renderer>();
        foreach (var root in SceneManager.GetActiveScene().GetRootGameObjects())
        {
            all.AddRange(root.GetComponentsInChildren<Renderer>(false).Where(r => r.enabled));
            foreach (var g in root.GetComponentsInChildren<LODGroup>(false))
            {
                var lods = g.GetLODs();
                for (int i = 1; i < lods.Length; i++) lower.UnionWith(lods[i].renderers.Where(r => r != null && !lods[0].renderers.Contains(r)));
            }
        }
        all.RemoveAll(lower.Contains);
        // A prefab instance is one object, unless it is a whole level: then look inside it.
        var size = new Dictionary<GameObject, int>();
        foreach (var r in all)
        {
            var o = PrefabUtility.GetOutermostPrefabInstanceRoot(r.gameObject);
            if (o != null) { size.TryGetValue(o, out int n); size[o] = n + 1; }
        }
        var map = new Dictionary<GameObject, Unit>();
        foreach (var r in all)
        {
            var go = PrefabUtility.GetOutermostPrefabInstanceRoot(r.gameObject);
            if (go != null && (size[go] >= 30 || size[go] > 3 && size[go] * 2 > all.Count))
            {
                var level = go;
                go = null;
                for (var t = r.transform; t != null && t.gameObject != level; t = t.parent)
                    if (PrefabUtility.IsAnyPrefabInstanceRoot(t.gameObject)) go = t.gameObject;
            }
            if (go == null) go = r.gameObject;
            if (!map.TryGetValue(go, out var u)) map[go] = u = new Unit { go = go, name = PathOf(go, null), b = r.bounds };
            u.rs.Add(r); u.b.Encapsulate(r.bounds);
        }
        var units = map.Values.ToList();
        foreach (var same in units.GroupBy(u => u.name).Where(g => g.Count() > 1).ToList())
        {
            int i = 0;
            foreach (var u in same) u.name += " [" + ++i + "]";
            R.notes.Add(i + " objects are called " + same.Key + "; they are numbered here in hierarchy order");
        }
        return units;
    }

    static List<Shot> Shoot(List<Unit> units, List<View> views, Request q)
    {
        var shots = new List<Shot>();
        if (units.Count == 0) { R.notes.Add("nothing with a renderer in the scene, so no pictures"); return shots; }
        if (views.Count == 0)
        {
            views.Add(new View { name = "overview", from = new[] { -0.6f, 0.6f, -1f } });
            views.Add(new View { name = "top", from = new[] { 0f, 1f, 0f } });
        }
        var main = Camera.main;
        if (main == null)
        {
            main = SceneManager.GetActiveScene().GetRootGameObjects().SelectMany(g => g.GetComponentsInChildren<Camera>()).FirstOrDefault(c => c.isActiveAndEnabled);
            if (main != null) R.notes.Add("no camera has the MainCamera tag; the main-camera picture uses " + PathOf(main.gameObject, null));
        }
        bool save = q.ops.Contains("shots");
        if (save) Directory.CreateDirectory(q.outDir);
        DynamicGI.UpdateEnvironment();
        var go = new GameObject("UnityAgentSceneCamera") { hideFlags = HideFlags.HideAndDontSave };
        var cam = go.AddComponent<Camera>();
        cam.enabled = false;
        try
        {
            if (main != null) Shot_(cam, new View { name = "main-camera" }, main, units, q, save, shots);
            foreach (var v in views) Shot_(cam, v, null, units, q, save, shots);
        }
        finally { Object.DestroyImmediate(go); }
        return shots;
    }

    static void Shot_(Camera cam, View v, Camera copy, List<Unit> units, Request q, bool save, List<Shot> shots)
    {
        cam.ResetAspect();
        float aspect = (float)q.width / q.height;
        if (copy != null)
        {
            cam.CopyFrom(copy); cam.enabled = false; cam.targetTexture = null; cam.rect = new Rect(0, 0, 1, 1);
            cam.transform.SetPositionAndRotation(copy.transform.position, copy.transform.rotation);
        }
        else
        {
            cam.orthographic = v.orthoSize > 0;
            if (cam.orthographic) cam.orthographicSize = v.orthoSize; else cam.fieldOfView = v.fov;
            cam.nearClipPlane = 0.05f; cam.cullingMask = ~0;
            cam.clearFlags = v.background == "" && RenderSettings.skybox != null ? CameraClearFlags.Skybox : CameraClearFlags.SolidColor;
            cam.backgroundColor = v.background != "" ? Col(v.background) : new Color(0.32f, 0.36f, 0.42f);
            Aim(cam, v, units, aspect);
        }
        cam.aspect = aspect;
        var shot = new Shot
        {
            name = v.name, position = cam.transform.position, rotation = cam.transform.eulerAngles,
            fov = cam.orthographic ? 0 : cam.fieldOfView, orthoSize = cam.orthographic ? cam.orthographicSize : 0
        };
        if (save)
        {
            Quality(cam, true);
            var full = Render(cam, q.width, q.height, 4);
            shot.blank = Blank(full);
            shot.file = Path.Combine(q.outDir, v.name + ".png").Replace('\\', '/');
            var tex = new Texture2D(q.width, q.height, TextureFormat.RGBA32, false);
            tex.SetPixels32(full); File.WriteAllBytes(shot.file, tex.EncodeToPNG());
            Object.DestroyImmediate(tex);
        }
        Visibility(cam, units, shot);
        shots.Add(shot);
    }

    static void Aim(Camera cam, View v, List<Unit> units, float aspect)
    {
        var t = cam.transform;
        if (v.position.Length == 3)
        {
            t.position = V(v.position, Vector3.zero);
            Vector3 at;
            if (v.lookAt.Length == 3) at = V(v.lookAt, Vector3.zero);
            else at = Framed(v, units).center;
            Look(t, at - t.position);
            cam.farClipPlane = Mathf.Max(1000, Framed(new View(), units).size.magnitude * 3);
            return;
        }
        var b = Framed(v, units);
        var dir = v.from.Length == 3 ? V(v.from, Vector3.up).normalized : new Vector3(-0.6f, 0.6f, -1f).normalized;
        Look(t, -dir);
        // Fit the eight corners of the box in both directions, with a small margin.
        float need = 0, half = 0, tanV = Mathf.Tan(cam.fieldOfView * 0.5f * Mathf.Deg2Rad), tanH = tanV * aspect;
        foreach (var c in Corners(b))
        {
            var l = Quaternion.Inverse(t.rotation) * (c - b.center);
            need = Mathf.Max(need, Mathf.Max(Mathf.Abs(l.x) / tanH, Mathf.Abs(l.y) / tanV) - l.z);
            half = Mathf.Max(half, Mathf.Abs(l.y), Mathf.Abs(l.x) / aspect);
        }
        float dist = cam.orthographic ? b.extents.magnitude + 5 : need * 1.06f + 0.05f;
        if (cam.orthographic) cam.orthographicSize = Mathf.Max(v.orthoSize, half * 1.06f);
        t.position = b.center + dir * dist;
        cam.farClipPlane = dist + b.size.magnitude * 2 + 100;
    }

    static void Look(Transform t, Vector3 d) =>
        t.rotation = Quaternion.LookRotation(d, Mathf.Abs(d.normalized.y) > 0.999f ? Vector3.forward : Vector3.up);

    static Bounds Framed(View v, List<Unit> units)
    {
        var pick = units;
        if (v.frame.Length > 0)
        {
            pick = new List<Unit>();
            foreach (var n in v.frame)
            {
                var hit = units.Where(u => u.name == n || u.name.StartsWith(n + "/") || u.go.name == n).ToList();
                if (hit.Count == 0) throw Stop("view " + v.name + ": nothing visible is called " + n);
                pick.AddRange(hit);
            }
        }
        var b = pick[0].b;
        foreach (var u in pick) b.Encapsulate(u.b);
        return b;
    }

    static Color32[] Render(Camera cam, int w, int h, int msaa)
    {
        var rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { antiAliasing = msaa };
        var tex = new Texture2D(w, h, TextureFormat.RGBA32, false);
        var was = RenderTexture.active;
        try
        {
            cam.targetTexture = rt;
            cam.Render();
            if (msaa > 1) cam.Render();   // the first frame can miss light and shadow setup
            RenderTexture.active = rt;
            tex.ReadPixels(new Rect(0, 0, w, h), 0, 0);
            var px = tex.GetPixels32();
            for (int i = 0; i < px.Length; i++) px[i].a = 255;
            return px;
        }
        finally
        {
            cam.targetTexture = null; RenderTexture.active = was;
            Object.DestroyImmediate(tex); rt.Release(); Object.DestroyImmediate(rt);
        }
    }

    static bool Blank(Color32[] px)
    {
        var n = new Dictionary<int, int>(); int top = 0;
        foreach (var p in px) { int k = p.r << 16 | p.g << 8 | p.b; n.TryGetValue(k, out int c); n[k] = ++c; if (c > top) top = c; }
        return top > px.Length * 0.998f;
    }

    // URP: switch shadows and post-processing on the temporary camera, so that hiding one object
    // changes only the pixels that object covers.
    static void Quality(Camera cam, bool on)
    {
        var type = Type.GetType("UnityEngine.Rendering.Universal.UniversalAdditionalCameraData, Unity.RenderPipelines.Universal.Runtime");
        if (type == null) return;
        var data = cam.GetComponent(type) ?? cam.gameObject.AddComponent(type);
        type.GetProperty("renderShadows")?.SetValue(data, on);
        type.GetProperty("renderPostProcessing")?.SetValue(data, on);
    }

    // Counts the pixels each object covers by rendering with and without it. forceRenderingOff is a
    // runtime flag that is never saved, so the scene stays clean.
    static void Visibility(Camera cam, List<Unit> units, Shot shot)
    {
        const int limit = 300, w = 640; int h = Mathf.RoundToInt(w / cam.aspect);
        if (units.Count > limit && !R.notes.Any(n => n.StartsWith("visibility")))
            R.notes.Add("visibility checked for the first " + limit + " of " + units.Count + " objects");
        Quality(cam, false);
        var quality = QualitySettings.shadows;
        if (GraphicsSettings.currentRenderPipeline == null) QualitySettings.shadows = ShadowQuality.Disable;
        try
        {
            var full = Render(cam, w, h, 1);
            var again = Render(cam, w, h, 1);   // anything that moves by itself is not evidence
            var planes = GeometryUtility.CalculateFrustumPlanes(cam);
            foreach (var u in units.Take(limit))
            {
                int hit = 0;
                if (GeometryUtility.TestPlanesAABB(planes, u.b))
                {
                    var was = u.rs.Select(r => r.forceRenderingOff).ToArray();
                    foreach (var r in u.rs) r.forceRenderingOff = true;
                    var without = Render(cam, w, h, 1);
                    for (int i = 0; i < u.rs.Count; i++) u.rs[i].forceRenderingOff = was[i];
                    for (int i = 0; i < full.Length; i++)
                        if (Same(full[i], again[i]) && !Same(full[i], without[i])) hit++;
                }
                if (hit < 2) { shot.notSeen.Add(u.name); continue; }
                shot.seen.Add(u.name);
                foreach (var c in Corners(u.b))
                {
                    var p = cam.WorldToViewportPoint(c);
                    if (p.z > 0 && p.x >= -0.001f && p.x <= 1.001f && p.y >= -0.001f && p.y <= 1.001f) continue;
                    shot.cutOff.Add(u.name); break;
                }
            }
        }
        finally { if (GraphicsSettings.currentRenderPipeline == null) QualitySettings.shadows = quality; }
    }

    static bool Same(Color32 a, Color32 b) => a.r == b.r && a.g == b.g && a.b == b.b;

    // ---- Inspection ----

    static void Add(string level, string type, string obj, string detail) =>
        R.problems.Add(new Problem { level = level, type = type, @object = obj, detail = detail });

    // A fault that sits in a prefab asset shows up in every instance: report it once, in the prefab where it starts.
    static void AddFrom(string type, Object on, string path, string detail, Func<Object, bool> faulty)
    {
        var at = on;
        for (var s = PrefabUtility.GetCorrespondingObjectFromSource(on); s != null && faulty(s); s = PrefabUtility.GetCorrespondingObjectFromSource(s)) at = s;
        if (at == on) { Add("error", type, path, detail); return; }
        string asset = AssetDatabase.GetAssetPath(at) + ":" + PathOf(at is Component c ? c.gameObject : (GameObject)at, null);
        const string mark = "instances here: ";
        var seen = R.problems.FirstOrDefault(p => p.type == type && p.@object == asset && p.detail.StartsWith(detail + " ("));
        if (seen == null) { Add("error", type, asset, detail + " (in the prefab; " + mark + "1, first " + path + ")"); return; }
        int i = seen.detail.IndexOf(mark) + mark.Length, end = seen.detail.IndexOf(',', i);
        seen.detail = seen.detail.Substring(0, i) + (int.Parse(seen.detail.Substring(i, end - i)) + 1) + seen.detail.Substring(end);
    }

    static void Inspect(List<Unit> units, List<Shot> shots)
    {
        int cams = 0, lights = 0, listeners = 0;
        foreach (var root in SceneManager.GetActiveScene().GetRootGameObjects())
            foreach (var t in root.GetComponentsInChildren<Transform>(true))
            {
                var go = t.gameObject; string path = PathOf(go, null);
                int missing = GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(go);
                if (missing > 0)
                    AddFrom("missing-script", go, path, missing + " component(s) whose script no longer exists",
                        s => GameObjectUtility.GetMonoBehavioursWithMissingScriptCount((GameObject)s) == missing);
                if (PrefabUtility.IsPrefabAssetMissing(go)) Add("error", "missing-prefab", path, "its prefab asset no longer exists");
                var sc = t.localScale;
                if (sc.x == 0 || sc.y == 0 || sc.z == 0) Add("error", "zero-scale", path, "scale " + sc.ToString("F3"));
                foreach (var c in go.GetComponents<Component>())
                {
                    if (c == null) continue;
                    if (c is Behaviour b && b.isActiveAndEnabled)
                    {
                        if (c is Camera) cams++;
                        if (c is Light) lights++;
                        if (c is AudioListener) listeners++;
                    }
                    MissingReferences(c, path);
                    if (c is Renderer r) CheckMaterials(r, path);
                }
            }
        if (cams == 0) Add("check", "no-camera", "", "no active camera: the Game view shows nothing");
        if (lights == 0) Add("check", "no-light", "", "no active light");
        if (listeners > 1) Add("check", "audio-listeners", "", listeners + " active AudioListeners");
        var twins = Doubles(units);
        Unseen(units.Where(u => !twins.Contains(u)).ToList(), units, shots);
        Overlaps(units, twins);
    }

    static void MissingReferences(Component c, string path)
    {
        var p = new SerializedObject(c).GetIterator();
        while (p.Next(true))
        {
            if (p.propertyType != SerializedPropertyType.ObjectReference || p.objectReferenceValue != null || !HasId(p)) continue;
            if (p.propertyPath == "m_Script") continue;
            string at = p.propertyPath;
            AddFrom("missing-reference", c, path, c.GetType().Name + "." + at + " points at something that no longer exists", s =>
            {
                var q = new SerializedObject(s).FindProperty(at);
                return q != null && q.propertyType == SerializedPropertyType.ObjectReference && q.objectReferenceValue == null && HasId(q);
            });
        }
    }

    static bool HasId(SerializedProperty p)
    {
#if UNITY_6000_4_OR_NEWER
        return p.objectReferenceEntityIdValue != EntityId.None;
#else
        return p.objectReferenceInstanceIDValue != 0;
#endif
    }

    static void CheckMaterials(Renderer r, string path)
    {
        var ms = r.sharedMaterials;
        var slots = new SerializedObject(r).FindProperty("m_Materials");
        for (int i = 0; i < ms.Length; i++)
        {
            int k = i; var m = ms[i];
            Func<Object, bool> same = s => { var o = ((Renderer)s).sharedMaterials; return k < o.Length && o[k] == m; };
            if (m == null)
            {
                if (slots == null || i >= slots.arraySize || !HasId(slots.GetArrayElementAtIndex(i)))   // else it is a missing-reference
                    AddFrom("no-material", r, path, "material slot " + i + " is empty: it draws pink or not at all", same);
                continue;
            }
            string why = Pink(m.shader);
            if (why != "") AddFrom("broken-shader", r, path, m.name + " " + why, same);
        }
    }

    static string Pink(Shader s)
    {
        if (s == null || s.name == "Hidden/InternalErrorShader" || ShaderUtil.ShaderHasError(s) || !s.isSupported)
            return "uses a shader that is missing, does not compile or does not run here";
        var pipe = GraphicsSettings.currentRenderPipeline;
        ShaderTagId forPipe = new ShaderTagId("RenderPipeline"), mode = new ShaderTagId("LightMode");
        if (pipe == null)
        {
            // Serialized: subshaderCount also counts the fallback, and URP falls back to its own pink error shader.
            var data = ShaderUtil.GetShaderData(s);
            for (int i = 0; i < data.SerializedSubshaderCount; i++) if (data.GetSerializedSubshader(i).FindTagValue(forPipe).name == "") return "";
            return "uses " + s.name + ", which is for a scriptable render pipeline and draws pink in the built-in one";
        }
        if (!pipe.GetType().Name.StartsWith("Universal"))
            return s.name.StartsWith("Standard") || s.name.StartsWith("Legacy Shaders/") ? "uses the built-in shader " + s.name + ", which draws pink in this render pipeline" : "";
        // URP draws passes without a LightMode or with its own ones; a shader that only has the built-in ones is pink.
        bool old = false;
        for (int i = 0; i < s.subshaderCount; i++)
            for (int p = 0; p < s.GetPassCountInSubshader(i); p++)
            {
                string l = s.FindPassTagValue(i, p, mode).name;
                if (l == "" || l == "SRPDefaultUnlit" || l.StartsWith("Universal")) return "";
                old |= l.ToUpperInvariant() == "FORWARDBASE" || l.ToUpperInvariant() == "PREPASSBASE" || l.ToUpperInvariant().StartsWith("VERTEX") || l.ToUpperInvariant() == "ALWAYS";
            }
        return old ? "uses the built-in shader " + s.name + ", which draws pink in this render pipeline" : "";
    }

    static void Unseen(List<Unit> ask, List<Unit> units, List<Shot> shots)
    {
        if (shots.Count == 0) return;
        foreach (var u in ask)
        {
            if (!shots.All(s => s.notSeen.Contains(u.name))) continue;
            if (u.rs.Any(r => r.sharedMaterials.Any(m => m == null || Pink(m.shader) != ""))) continue;   // already reported; pink on pink cannot be told apart
            var host = units.Where(o => o != u && Inside(u, o)).OrderBy(o => o.b.size.sqrMagnitude).FirstOrDefault();
            // A view from inside the host means the host is a room, and a flat host has no inside to be stuck in.
            bool room = host != null && (shots.Any(s => host.b.Contains(s.position)) || Mathf.Min(host.b.size.x, host.b.size.y, host.b.size.z) < 0.01f);
            Add(host != null && !room ? "error" : "check", "hidden", u.name, host != null
                ? "not visible in any view, and completely inside " + host.name + " at " + u.go.transform.position.ToString("F2")
                : "not visible in any of the " + shots.Count + " views, at " + u.go.transform.position.ToString("F2"));
        }
    }

    // Oriented boxes: each renderer's own mesh box, so a turned object is not judged by its larger world box.
    struct Box { public Vector3 c; public Vector3[] ax; public Vector3 e; }

    static Box BoxOf(Renderer r)
    {
        var l = r.localBounds; var t = r.transform; var s = t.lossyScale;
        return new Box
        {
            c = t.TransformPoint(l.center), ax = new[] { t.right, t.up, t.forward },
            e = new Vector3(Mathf.Abs(l.extents.x * s.x), Mathf.Abs(l.extents.y * s.y), Mathf.Abs(l.extents.z * s.z))
        };
    }

    static bool Inside(Unit a, Unit b) => a.rs.All(ra => b.rs.Any(rb =>
    {
        Box x = BoxOf(ra), y = BoxOf(rb);
        for (int i = 0; i < 8; i++)
        {
            var d = x.c - y.c;
            for (int k = 0; k < 3; k++) d += x.ax[k] * (x.e[k] * ((i >> k & 1) == 0 ? -1 : 1));
            for (int k = 0; k < 3; k++) if (Mathf.Abs(Vector3.Dot(d, y.ax[k])) > y.e[k] + 0.001f) return false;
        }
        return true;
    }));

    // Separating axis test; returns how deep the two boxes are in each other (0 when apart).
    static float Depth(Box a, Box b)
    {
        var axes = new List<Vector3>(a.ax); axes.AddRange(b.ax);
        foreach (var x in a.ax) foreach (var y in b.ax) { var c = Vector3.Cross(x, y); if (c.sqrMagnitude > 1e-6f) axes.Add(c.normalized); }
        float min = float.MaxValue; var d = b.c - a.c;
        foreach (var n in axes)
        {
            float ra = 0, rb = 0;
            for (int k = 0; k < 3; k++) { ra += a.e[k] * Mathf.Abs(Vector3.Dot(a.ax[k], n)); rb += b.e[k] * Mathf.Abs(Vector3.Dot(b.ax[k], n)); }
            float gap = ra + rb - Mathf.Abs(Vector3.Dot(d, n));
            if (gap <= 0) return 0;
            min = Mathf.Min(min, gap);
        }
        return min;
    }

    static void Overlaps(List<Unit> units, HashSet<Unit> twins)
    {
        var found = new List<(float depth, string a, string b)>();
        units = units.OrderBy(u => u.b.min.x).ToList();
        for (int i = 0; i < units.Count; i++)
            for (int j = i + 1; j < units.Count && units[j].b.min.x <= units[i].b.max.x; j++)
            {
                Unit a = units[i], b = units[j];
                if (twins.Contains(a) && twins.Contains(b)) continue;
                if (R.problems.Any(p => p.type == "hidden" && p.level == "error" && (p.@object == a.name || p.@object == b.name))) continue;
                if (!a.b.Intersects(b.b) || a.go.transform.IsChildOf(b.go.transform) || b.go.transform.IsChildOf(a.go.transform)) continue;
                float depth = 0;
                foreach (var ra in a.rs) foreach (var rb in b.rs) depth = Mathf.Max(depth, Depth(BoxOf(ra), BoxOf(rb)));
                float small = Mathf.Min(Least(a.b.size), Least(b.b.size));
                if (depth > Mathf.Max(0.02f, small * 0.05f)) found.Add(a.b.size.sqrMagnitude <= b.b.size.sqrMagnitude ? (depth, a.name, b.name) : (depth, b.name, a.name));
            }
        foreach (var f in found.OrderByDescending(f => f.depth).Take(40))
            Add("check", "overlap", f.a, "its box is " + f.depth.ToString("F2", CultureInfo.InvariantCulture) + " m into " + f.b);
        if (found.Count > 40) R.notes.Add((found.Count - 40) + " smaller overlaps not listed");
    }

    static float Least(Vector3 v) => Mathf.Min(v.x, Mathf.Min(v.y, v.z));

    // What a renderer draws and how it is turned: two quads back to back, or two sprites in one place, are not doubles.
    static string Look_(Renderer r)
    {
        var what = r is SpriteRenderer sr ? (Object)sr.sprite : r is SkinnedMeshRenderer sk ? sk.sharedMesh
            : r.TryGetComponent(out MeshFilter f) ? f.sharedMesh : null;
        return (what == null ? r.name : what.name + AssetDatabase.GetAssetPath(what)) + (r.transform.forward + r.transform.up * 3).ToString("F2");
    }

    static HashSet<Unit> Doubles(List<Unit> units)
    {
        var twins = new HashSet<Unit>();
        foreach (var g in units.GroupBy(u => u.b.center.ToString("F3") + u.b.size.ToString("F3") + string.Join("|", u.rs.Select(Look_))).Where(g => g.Count() > 1))
        {
            twins.UnionWith(g);
            Add("error", "duplicate", string.Join(" and ", g.Select(u => u.name)), "the same mesh in the same place, " + g.Count() + " times");
        }
        return twins;
    }

    // ---- Helpers ----

    static string PipelineName()
    {
        var p = GraphicsSettings.currentRenderPipeline;
        return p == null ? "built-in" : p.GetType().Name;
    }

    static GameObject Find(string path, GameObject prefabRoot, bool partOnly = false)
    {
        var parts = path.Split('/');
        IEnumerable<Transform> level;
        if (prefabRoot != null)
        {
            if (!partOnly && parts[0] == prefabRoot.name && prefabRoot.transform.Find(parts[0]) == null) { if (parts.Length == 1) return prefabRoot; parts = parts.Skip(1).ToArray(); }
            level = prefabRoot.transform.Cast<Transform>();
        }
        else level = SceneManager.GetActiveScene().GetRootGameObjects().Select(g => g.transform);
        Transform hit = null;
        foreach (var part in parts)
        {
            var hits = level.Where(t => t.name == part).ToList();
            if (hits.Count == 0) return null;
            if (hits.Count > 1) throw Stop(hits.Count + " objects are called " + path + "; give them different names first");
            hit = hits[0]; level = hit.Cast<Transform>();
        }
        return hit.gameObject;
    }

    static string PathOf(GameObject go, GameObject stop)
    {
        string p = go.name;
        for (var t = go.transform.parent; t != null && (stop == null || t.gameObject != stop); t = t.parent) p = t.name + "/" + p;
        return p;
    }

    // The renderers that make up the object itself. A lamp parented to a table is not part of the table's size,
    // and painting the table does not paint the lamp. An empty object stands for everything in it.
    static IEnumerable<Renderer> Own(GameObject go, GameObject without = null)
    {
        IEnumerable<Renderer> all = go.GetComponentsInChildren<Renderer>(true)
            .Where(r => !(r is ParticleSystemRenderer) && !(r is TrailRenderer));
        if (without != null && without != go) all = all.Where(r => !r.transform.IsChildOf(without.transform));
        if (PrefabUtility.IsAnyPrefabInstanceRoot(go)) return all.Where(r => !Added(r.transform, go.transform)).ToList();
        var own = go.GetComponent<Renderer>();
        return own != null ? new List<Renderer> { own } : all.ToList();
    }

    static bool Added(Transform t, Transform root)
    {
        for (; t != null && t != root; t = t.parent) if (PrefabUtility.IsAddedGameObjectOverride(t.gameObject)) return true;
        return false;
    }

    static bool Bounds_(GameObject go, out Bounds b, GameObject without = null)
    {
        b = default; bool any = false;
        foreach (var r in Own(go, without))
        {
            if (any) b.Encapsulate(r.bounds); else { b = r.bounds; any = true; }
        }
        return any;
    }

    static IEnumerable<Vector3> Corners(Bounds b)
    {
        for (int i = 0; i < 8; i++)
            yield return b.center + Vector3.Scale(b.extents, new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1));
    }

    static Vector3 V(float[] a, Vector3 d) => a != null && a.Length == 3 ? new Vector3(a[0], a[1], a[2]) : d;
    static float F(string s) => float.Parse(s.Trim(), CultureInfo.InvariantCulture);
    static string Num(float f) => f.ToString("0.####", CultureInfo.InvariantCulture);
    static Color Col(string s) => ColorUtility.TryParseHtmlString(s, out var c) ? c : throw Stop("not a colour: " + s + " (use #RRGGBB)");
    static bool Near(Color a, Color b) => Mathf.Abs(a.r - b.r) + Mathf.Abs(a.g - b.g) + Mathf.Abs(a.b - b.b) + Mathf.Abs(a.a - b.a) < 0.002f;
}
