#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
#   票 06 起：**读数那一条**（viewport_dump 的产物）走命令行那个程序（不链 Qt，一次冷启都不占），
#   留在窗口那一侧的是**像素与这台机器的 RHI**（viewport_render / rhi_probe / --screenshot /
#   --smoke-test）与那几条入口自己的 --help 渲染。
import hashlib
import json
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
#   读一页帮助**先问它成形了没有**（唯一实现住在 tests/api_json_support.py）：短了一截的读数在那一步
#   具名抛出，于是下面那些「帮助里没有这一串」说到的只可能是产品。
from api_json_support import entry_listing_text, entry_page_text, operator_page_text  # noqa: E402

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
TMP = tmp_root.tmp_dir("t14-viewport")

CLI_ENV = "MMDM_CLI_EXE"
FETCH_QT = 'mise run fetch_qt'
BUILD = 'set MMDM_QT_ROOT=<Qt install root> && mise run build'

DUMP_SCHEMA = "mmdm_gui.viewport.dump/1"
ENV_FIELDS = ("env.QT_WIDGETS_RHI_BACKEND=", "env.QT_WIDGETS_RHI=",
              "env.QSG_RHI_PREFER_SOFTWARE_RENDERER=", "env.QT_D3D_ADAPTER_INDEX=",
              "env.QSG_RHI_BACKEND=", "env.QT_RHI_BACKEND=")
BACKEND_ENV_VARS = ("MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",
                    "QSG_RHI_PREFER_SOFTWARE_RENDERER", "QT_D3D_ADAPTER_INDEX",
                    "MMDM_VIEWPORT_CORRUPT_VERTEX")


def cli_exe_candidates():
    explicit = os.environ.get(CLI_ENV)
    candidates = []
    if explicit:
        candidates.append((explicit, "$%s (given explicitly)" % CLI_ENV, True))
    candidates.append((os.path.join(ROOT, "build", "mmdm.exe"),
                       "<tree root>/build/mmdm.exe (the product of mise run build)", False))
    return candidates


def resolve_cli_exe():
    candidates = cli_exe_candidates()
    for path, note, explicit in candidates:
        if os.path.isfile(path):
            return path
        if explicit:
            raise AssertionError(
                "$%s was given explicitly but it is not a file: %s\n"
                "**explicitly given yet pointing nowhere = red** (not a skip).\n%s"
                % (CLI_ENV, path, "\n".join("  %d) %s -> %s" % (i + 1, p, n)
                                           for i, (p, n, _e) in enumerate(candidates))))
    raise unittest.SkipTest(
        "missing %s (the viewport's vertices have to be reconciled against the **existing** CLI exit "
        "dump_bones --vertices, so this case needs it).\n"
        "     candidates looked up (in this order):\n%s\n"
        "     how to fix it: %s  and then %s"
        % (os.path.join(ROOT, "build", "mmdm.exe"),
           "\n".join("       %d) %s -> %s (%s)" % (i + 1, p, "present" if os.path.isfile(p) else "absent", n)
                     for i, (p, n, _e) in enumerate(candidates)), BUILD, FETCH_QT))


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in BACKEND_ENV_VARS:
        env.pop(name, None)
    if platform:
        env["QT_QPA_PLATFORM"] = platform
    else:
        env.pop("QT_QPA_PLATFORM", None)
    for name, value in extra.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def run_cli(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in BACKEND_ENV_VARS:
        env.pop(name, None)
    for name, value in extra.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run([resolve_cli_exe(), *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def dump_json(name, *extra_argv, **kwargs):
    """视口那一批字节的**读数**（**算子面**，一次命令行进程）：它从前是窗口程序的一条内部入口 ——
    换的是启动器，不是判据（同一个名字、同一份声明、同一组具名拒绝，产物一个字节不变）。"""
    path = os.path.join(TMP, name)
    if os.path.exists(path):
        os.remove(path)
    proc = run_cli("viewport_dump", "--output", path, "--model", MODEL, "--motion", MOTION,
                   *extra_argv, **kwargs)
    data = None
    if proc.returncode == 0 and os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, path


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def apply_model_matrix(matrix, point):
    return [sum(matrix[r * 4 + c] * point[c] for c in range(3)) + matrix[r * 4 + 3]
            for r in range(3)]


#: 顶点流每顶点几格（position.xyz normal.xyz color.rgb = 九个 float32，stride 36）。**不**在这里
#: 手写就完了：这份文件按它打包算摘要，所以"产品报的那枚摘要 == 判据自己算的"这句话只有在两处
#: 是同一格时才成立（格式那一格的版本由 dump 自己那句 vertex_format 报出来，判据读的是它）。
VERTEX_CELLS = 9


def vertex_sha256(vertices):
    digest = hashlib.sha256()
    for vertex in vertices:
        if len(vertex) != VERTEX_CELLS:
            raise AssertionError("a vertex has %d cells, not %d: %r" % (len(vertex), VERTEX_CELLS, vertex))
        digest.update(struct.pack("<%df" % len(vertex), *vertex))
    return digest.hexdigest()


def png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError("%s is not a PNG (the first 8 bytes are wrong)" % path)
    return struct.unpack(">II", head[16:24])


class ViewportDataPathTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_dump_has_the_whole_schema_and_two_instances(self):
        proc, data, path = dump_json("schema.json", "--print-vertices", "0")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "the data path exit must be rc=0:\n%s" % blob)
        self.assertIsNotNone(data, "no JSON was parsed (%s):\n%s" % (path, blob))
        self.assertEqual(data["schema"], DUMP_SCHEMA)
        self.assertEqual(data["instance_count"], 2, "the ticket asks for **two** instances each placed on its own")
        self.assertEqual(len(data["instances"]), 2)
        self.assertEqual(len(data["view"]), 16)
        self.assertEqual(len(data["projection"]), 16)
        for key in ("frame", "start_frame", "aspect", "camera_source", "camera", "vertex_format",
                    "vertex_stride_bytes", "identity", "vertex_bytes_sha256"):
            self.assertIn(key, data, "the dump schema is missing the field %s:\n%s" % (key, blob))
        for camera_key in ("frame", "look_at", "angle", "distance", "fov", "perspective", "eye"):
            self.assertIn(camera_key, data["camera"], "the camera semantic parameter %s is missing (the export contract of ticket 04)" % camera_key)
        for index, instance in enumerate(data["instances"]):
            for key in ("index", "name", "transform", "model_matrix", "vertex_count",
                        "triangle_count", "vertices", "vertex_bytes_sha256", "index_bytes_sha256"):
                self.assertIn(key, instance, "instance %d is missing the field %s" % (index, key))
            self.assertEqual(len(instance["model_matrix"]), 16)
            self.assertGreater(instance["vertex_count"], 0)
            self.assertGreater(instance["triangle_count"], 0)
            self.assertEqual(len(instance["vertices"]), instance["vertex_count"],
                             "--print-vertices 0 = print all")
        self.assertIn("identity=", proc.stdout, "the report line has to carry the batch identity:\n%s" % blob)

    def test_dump_vertices_are_the_same_skinning_result_as_dump_bones_vertices(self):
        frame = 5
        proc, data, _path = dump_json("crosscheck.json", "--frame", str(frame), "--start", "0",
                                      "--print-vertices", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        cli_out = os.path.join(TMP, "crosscheck-bones.jsonl")
        cli_vertices = os.path.join(TMP, "crosscheck-vertices.jsonl")
        cli = run_cli("dump_bones", "--model", MODEL, "--motion", MOTION, "--start", "0",
                      "--end", str(frame), "--output", cli_out, "--vertices", cli_vertices)
        self.assertEqual(cli.returncode, 0, "dump_bones has to be green:\n%s" % text_of(cli))
        rows = [json.loads(line) for line in open(cli_vertices, "r", encoding="utf-8") if line.strip()]
        self.assertEqual(len(rows), frame + 1, "one line per frame over start..end")
        last = rows[-1]
        self.assertEqual(last["frame"], frame)
        expected = [v for v in last["v"]]
        actual = [[v[0], v[1], v[2]] for v in data["instances"][0]["vertices"]]
        self.assertEqual(len(actual), len(expected),
                         "the vertex counts disagree: viewport %d, dump_bones %d" % (len(actual), len(expected)))
        worst = 0.0
        for got, want in zip(actual, expected):
            worst = max(worst, max(abs(got[k] - want[k]) for k in range(3)))
        self.assertEqual(worst, 0.0,
                         "the viewport's vertices and dump_bones --vertices are **not** the same skinning "
                         "result (worst deviation %g): is the viewport using another geometry?\n"
                         "viewport instance 0, first 3: %s\ndump_bones, first 3: %s"
                         % (worst, actual[:3], expected[:3]))

    def test_two_instances_are_placed_differently_and_the_printed_matrix_explains_it(self):
        proc, data, _path = dump_json("instances.json", "--print-vertices", "0",
                                      "--instances", "1:t=12,0,0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = data["instances"][0], data["instances"][1]
        self.assertNotEqual(first["transform"], second["transform"],
                            "the transforms of the two instances must differ (the ticket: each placed on its own)")
        self.assertEqual(first["model_matrix"],
                         [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
                         "when instance 0 has the identity transform, model_matrix must be the identity matrix bit for bit")
        p0 = [v[:3] for v in first["vertices"]]
        p1 = [v[:3] for v in second["vertices"]]
        self.assertNotEqual(p0, p1, "the vertices of the two instances must differ (the same PMX placed twice)")
        worst_shift = max(max(abs(f32(a[k] + (12.0 if k == 0 else 0.0)) - b[k]) for k in range(3))
                          for a, b in zip(p0, p1))
        self.assertLessEqual(worst_shift, 1e-6, "instance 1 is not instance 0 shifted by +12 (worst deviation %g)" % worst_shift)
        worst_matrix = max(max(abs(apply_model_matrix(second["model_matrix"], a)[k] - b[k])
                               for k in range(3)) for a, b in zip(p0, p1))
        self.assertLessEqual(worst_matrix, 1e-4,
                             "the printed model_matrix is not the same transform as the vertex data "
                             "(worst deviation %g)" % worst_matrix)

    def test_rotation_instance_is_applied_too(self):
        proc, data, _path = dump_json("instances-rot.json", "--print-vertices", "0",
                                      "--instances", "1:t=6,0,0;r=0,0.7071068,0,0.7071068")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = data["instances"][0], data["instances"][1]
        p0 = [v[:3] for v in first["vertices"]]
        p1 = [v[:3] for v in second["vertices"]]
        worst = max(max(abs(apply_model_matrix(second["model_matrix"], a)[k] - b[k])
                        for k in range(3)) for a, b in zip(p0, p1))
        self.assertLessEqual(worst, 1e-3, "the model_matrix of the rotated instance disagrees with the vertices (worst deviation %g)" % worst)
        self.assertNotEqual([round(v, 3) for v in p0[0]], [round(v, 3) for v in p1[0]],
                            "after a 90 degree turn about Y the vertices must differ clearly")

    def test_the_report_line_carries_the_identity_the_dump_printed(self):
        proc, data, _path = dump_json("identity.json", "--print-vertices", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        for instance in data["instances"]:
            self.assertEqual(vertex_sha256(instance["vertices"]),
                             instance["vertex_bytes_sha256"],
                             "the vertex_bytes_sha256 that instance %d reports is not the batch of bytes it "
                             "dumped (the text is an exact float32 round trip, so this has to be bit for bit "
                             "equal)"
                             % instance["index"])
        self.assertIn("identity=" + data["identity"], proc.stdout,
                      "the identity in the report line has to be exactly the one in the JSON:\n%s" % proc.stdout)

    def test_camera_matrices_match_the_camera_dump_export_path(self):
        width, height = 1280, 800
        proc, data, _path = dump_json("camera.json", "--viewport-size", "%dx%d" % (width, height),
                                      "--print-vertices", "1")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        out = os.path.join(TMP, "camera-dump.jsonl")
        aspect = "%.9g" % (float(width) / float(height))
        cli = run_cli("camera_dump", "--motion", MOTION, "--start", "0", "--end", "0",
                      "--aspect", aspect, "--output", out)
        self.assertEqual(cli.returncode, 0, "camera_dump has to be green:\n%s" % text_of(cli))
        rows = [json.loads(line) for line in open(out, "r", encoding="utf-8") if line.strip()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(data["view"], rows[0]["view"],
                         "the view of the viewport is not the one camera_dump --aspect gives (the single implementation of ticket 04)")
        self.assertEqual(data["projection"], rows[0]["projection"],
                         "the projection of the viewport is not the one camera_dump --aspect gives")
        for key in ("distance", "fov", "perspective"):
            self.assertEqual(data["camera"][key], rows[0][key])
        self.assertEqual([round(v, 6) for v in data["camera"]["look_at"]],
                         [round(v, 6) for v in rows[0]["look_at"]])
        self.assertEqual([round(v, 6) for v in data["camera"]["angle"]],
                         [round(v, 6) for v in rows[0]["angle"]])

    def test_camera_without_keys_is_named_as_the_vmd_key_defaults(self):
        path = os.path.join(TMP, "no-camera.json")
        proc = run_cli("viewport_dump", "--output", path, "--model", MODEL)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data["camera_source"], "vmd-key-defaults")
        self.assertEqual(data["camera"]["distance"], -45)
        self.assertEqual(data["camera"]["fov"], 30)
        self.assertTrue(data["camera"]["perspective"])
        self.assertEqual([round(v, 6) for v in data["camera"]["look_at"]], [0.0, 10.0, 0.0])
        self.assertIn("NOT ONE camera key", blob, "the log has to name this fact:\n%s" % blob)

    def test_viewport_size_changes_the_aspect_and_therefore_the_projection(self):
        _proc, wide, _path = dump_json("aspect-wide.json", "--viewport-size", "1280x800",
                                       "--print-vertices", "1")
        _proc2, tall, _path2 = dump_json("aspect-tall.json", "--viewport-size", "640x480",
                                         "--print-vertices", "1")
        self.assertAlmostEqual(wide["aspect"], 1280.0 / 800.0, places=5)
        self.assertAlmostEqual(tall["aspect"], 640.0 / 480.0, places=5)
        self.assertNotEqual(wide["projection"], tall["projection"],
                            "with a changed aspect ratio the projection matrix must change too (the camera matrix is a rendering detail, the semantic parameters do not change)")
        self.assertEqual([round(v, 6) for v in wide["camera"]["look_at"]],
                         [round(v, 6) for v in tall["camera"]["look_at"]])


class ViewportInjectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_injection_moves_exactly_one_vertex_and_changes_the_digest(self):
        proc_a, clean, _path_a = dump_json("inject-clean.json", "--print-vertices", "0")
        proc_b, dirty, _path_b = dump_json("inject-dirty.json", "--print-vertices", "0",
                                           env={"MMDM_VIEWPORT_CORRUPT_VERTEX": "0:3:100,0,0"})
        self.assertEqual(proc_a.returncode, 0, text_of(proc_a))
        self.assertEqual(proc_b.returncode, 0, text_of(proc_b))
        self.assertIn("MMDM_VIEWPORT_CORRUPT_VERTEX", proc_b.stdout,
                      "the injection is a **test-only deviation** and has to be said out loud in the log:\n%s" % proc_b.stdout)
        #   从前这里比的是 JSON 里的 identity；那一格现在是这一批的**身份**（一个字节都不喂给 sha256），
        #   而一个顶点动了——身份不该跟着动。"这几个字节是什么"要**点名**问：这一条 dump
        #   就是点名的人，它多答一格 batch_sha256（喂进去的就是下面那些顶点字节）。
        self.assertRegex(clean["batch_sha256"], "^[0-9a-f]{64}$", "the named digest is not a sha256: %r" % clean["batch_sha256"])
        self.assertRegex(dirty["batch_sha256"], "^[0-9a-f]{64}$", "the named digest is not a sha256: %r" % dirty["batch_sha256"])
        self.assertNotEqual(clean["batch_sha256"], dirty["batch_sha256"],
                            "after one skinned vertex is changed the named content digest of the whole batch (= the sha256 of the uploaded bytes) must change too")
        self.assertEqual(clean["identity"], dirty["identity"],
                         "the identity of the batch moved after one vertex was perturbed: the identity is not the content\n%s\n%s"
                         % (clean["identity"], dirty["identity"]))
        self.assertEqual(clean["instances"][0]["vertex_count"], dirty["instances"][0]["vertex_count"])
        self.assertEqual(clean["instances"][1], dirty["instances"][1],
                         "the injection must move only the one instance that was named")
        before = clean["instances"][0]["vertices"]
        after = dirty["instances"][0]["vertices"]
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        self.assertEqual(changed, [3], "only one vertex may change (actually %s changed)" % changed)
        self.assertEqual(after[3][0], f32(before[3][0] + 100.0))
        self.assertEqual(after[3][1], before[3][1])
        self.assertEqual(after[3][2], before[3][2])
        for index in range(len(before)):
            if index != 3:
                self.assertEqual(after[index], before[index], "vertex %d must not change" % index)
        self.assertNotEqual(clean["instances"][0]["vertex_bytes_sha256"],
                            dirty["instances"][0]["vertex_bytes_sha256"])
        self.assertEqual(clean["instances"][1]["vertex_bytes_sha256"],
                         dirty["instances"][1]["vertex_bytes_sha256"])

    def test_injection_syntax_error_is_refused_by_name(self):
        for spec, why in (("bogus", "does not contain two"),
                          ("0:x:1,0,0", "non-decimal instance/vertex number"),
                          ("0:1:1,0", "not three comma-separated floating point numbers")):
            path = os.path.join(TMP, "inject-bad.json")
            if os.path.exists(path):
                os.remove(path)
            proc = run_cli("viewport_dump", "--output", path, "--model", MODEL,
                           env={"MMDM_VIEWPORT_CORRUPT_VERTEX": spec})
            blob = text_of(proc)
            self.assertNotEqual(proc.returncode, 0, "a bad injection spec has to turn red: %r\n%s" % (spec, blob))
            self.assertIn("MMDM_VIEWPORT_CORRUPT_VERTEX", blob, blob)
            self.assertIn(spec, blob, "the error has to name the string it received:\n%s" % blob)
            self.assertIn(why, blob, "the error has to say what is wrong with it:\n%s" % blob)

    def test_out_of_range_injection_is_refused_by_name(self):
        path = os.path.join(TMP, "inject-range.json")
        proc = run_cli("viewport_dump", "--output", path, "--model", MODEL,
                       env={"MMDM_VIEWPORT_CORRUPT_VERTEX": "0:999999:1,0,0"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("999999", blob, "out of range has to name that vertex number:\n%s" % blob)
        self.assertIn("out of range", blob, blob)

    def test_bad_instance_spec_is_refused_by_name(self):
        path = os.path.join(TMP, "bad-instances.json")
        proc = run_cli("viewport_dump", "--output", path, "--model", MODEL, "--instances", "1:t=1,2")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("--instances", blob, blob)
        self.assertIn("1:t=1,2", blob, "the error has to name the spec it received:\n%s" % blob)


class ViewportRhiPolicyTest(unittest.TestCase):
    def test_probe_uses_d3d11_and_names_the_adapter(self):
        proc = run_gui("rhi_probe")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "the default backend probe has to be green:\n%s" % blob)
        self.assertIn("backend=D3D11", proc.stdout, "it has to name the actual backend:\n%s" % blob)
        self.assertIn('adapter="', proc.stdout, "it has to print the adapter description (which card am I on):\n%s" % blob)
        for field in ENV_FIELDS:
            self.assertIn(field, proc.stdout, "the report line must echo %s faithfully:\n%s" % (field, blob))

    def test_unavailable_backend_fails_and_names_it(self):
        proc = run_gui("rhi_probe", "--backend", "metal")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0,
                            "asking for a backend this build does not have must **fail**; it may not silently "
                            "fall back to d3d11 and succeed:\n%s" % blob)
        self.assertIn("metal", blob, "it has to name the requested backend:\n%s" % blob)
        self.assertNotIn("[OK]", proc.stdout, "on failure it may not print [OK]:\n%s" % blob)

    def test_software_rasterizer_is_refused_with_the_device_named(self):
        proc = run_gui("rhi_probe", env={"QSG_RHI_PREFER_SOFTWARE_RENDERER": "1"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0,
                            "the software rasterizer has to turn **red** (the ticket: no silent fallback to "
                            "the software rasterizer):\n%s" % blob)
        self.assertIn("QSG_RHI_PREFER_SOFTWARE_RENDERER", blob, "it has to name the variable that turned it on:\n%s" % blob)
        self.assertIn("QSG_RHI_PREFER_SOFTWARE_RENDERER=1", proc.stdout, blob)
        self.assertIn("type=cpu-software", blob,
                      "it has to name that the **device** is a software device (deviceType == CpuDevice):\n%s" % blob)
        self.assertTrue("Basic Render" in blob or "WARP" in blob, blob)
        self.assertNotIn("[OK]", proc.stdout, blob)

    def test_backend_env_coercion_is_refused_by_name(self):
        proc = run_gui("rhi_probe", "--backend", "d3d11", env={"QT_WIDGETS_RHI_BACKEND": "vulkan"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "being led astray by an environment variable must turn **red**:\n%s" % blob)
        self.assertIn("QT_WIDGETS_RHI_BACKEND", blob, "it has to name that variable:\n%s" % blob)
        self.assertIn("vulkan", blob, blob)

    def test_unknown_backend_name_is_a_usage_error(self):
        proc = run_gui("rhi_probe", "--backend", "d3d99")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "an unrecognized backend name is a **usage error** (rc=2):\n%s" % blob)
        self.assertIn("d3d99", blob, blob)
        self.assertIn("d3d11", blob, "the error has to list the accepted names:\n%s" % blob)

    def test_cli_and_env_backend_disagreement_is_refused(self):
        proc = run_gui("rhi_probe", "--backend", "d3d11", env={"MMDM_RHI_BACKEND": "metal"})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "two sources disagreeing must be refused (rc=2):\n%s" % blob)
        self.assertIn("--backend", blob, blob)
        self.assertIn("MMDM_RHI_BACKEND", blob, blob)


class ViewportRenderModeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_offscreen_render_fails_by_name_and_leaves_no_png(self):
        shot = os.path.join(TMP, "must-not-exist.png")
        if os.path.exists(shot):
            os.remove(shot)
        proc = run_gui("viewport_render", "--model", MODEL, "--motion", MOTION,
                       "--shot", shot)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0,
                            "no RHI can be obtained offscreen => it has to fail (no pretending it drew):\n%s"
                            % blob)
        self.assertIn("has no RHI at all", blob, "it has to name that the top-level window has no RHI:\n%s" % blob)
        self.assertFalse(os.path.exists(shot), "on failure it must not leave half a PNG behind")

    def test_the_two_shapes_are_two_entries_and_each_takes_only_its_own(self):
        #   旧形态里这条判决是「两个模式开关不能同时用」。新形态里同一件事由**入口**天然给出：
        #   一条命令行只说得出一个入口，于是问另一个入口专有的参数就是点名拒绝（rc=2）。
        shot = os.path.join(TMP, "probe-shot-must-not-exist.png")
        if os.path.exists(shot):
            os.remove(shot)
        proc = run_gui("rhi_probe", "--shot", shot)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--shot", blob, "the refusal has to name the parameter that belongs to rendering alone:\n%s" % blob)
        self.assertFalse(os.path.exists(shot), "the refused run left a product behind: %s" % shot)

    def test_unknown_viewport_argument_is_a_usage_error(self):
        proc = run_cli("viewport_dump", "--output", os.path.join(TMP, "x.json"), "--model", MODEL,
                       "--viewport-bogus-flag")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--viewport-bogus-flag", blob, blob)

    def test_dump_without_a_model_is_refused(self):
        proc = run_cli("viewport_dump", "--output", os.path.join(TMP, "no-model.json"))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "no model means no geometry: it has to be refused, no empty JSON may be written:\n%s" % blob)
        self.assertIn("--model", blob, blob)

    def test_help_documents_the_viewport_entries(self):
        #   新口径：--help 清单里是**入口**（只有用户自己会敲的那一条可见），每个入口的完整
        #   参数表由 "--help <入口>" 给；旧的三个 flag 拼写不再是入口名。
        proc = run_gui("--help")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        listing = entry_listing_text(proc).split("entries:")[1]
        self.assertIn("viewport_render", listing,
                      "the --help entry listing has no viewport rendering entry:\n%s" % listing)
        for retired in ("viewport_dump", "rhi_probe"):
            self.assertNotIn(retired, listing,
                             "the internal entry %r may not appear in the --help listing (the whole point is "
                             "that it is not listed)" % retired)
        #   那三条读数里只有 viewport_render 与 rhi_probe 还是这个程序的入口；数据路径那条
        #   （viewport_dump）是命令行那个程序的算子 —— 它的参数表在那一边读（这个程序认不出它当入口）。
        for entry, needles in (("viewport_render", ("--shot", "--backend")),
                               ("rhi_probe", ("--backend", "d3d11", "d3d12", "metal", "vulkan",
                                              "opengl", "null"))):
            rendered = run_gui("--help", entry)
            self.assertEqual(rendered.returncode, 0, text_of(rendered))
            page = entry_page_text(rendered, entry)
            for needle in needles:
                self.assertIn(needle, page,
                              "--help %s is missing %s:\n%s" % (entry, needle, page))
        operator = run_cli("--help", "viewport_dump")
        self.assertEqual(operator.returncode, 0, text_of(operator))
        operator_page = operator_page_text(operator, "viewport_dump")
        for needle in ("--output", "--model", "--instances", "--viewport-size", "--backend",
                       "1:t=12,0,0"):
            self.assertIn(needle, operator_page,
                          "the operator's own --help is missing %s:\n%s" % (needle, operator_page))

    def test_shell_contract_is_unchanged_the_smoke_test_is_still_green(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "the smoke test has to be green again:\n%s" % blob)
        self.assertNotIn("[FAIL]", blob)
        self.assertIn("mmdm_viewport", proc.stdout, blob)

    def test_screenshot_interface_still_works(self):
        shot = os.path.join(TMP, "shell.png")
        if os.path.exists(shot):
            os.remove(shot)
        proc = run_gui("--screenshot", shot, "--screenshot-size", "320x200")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[OK] gui screenshot:", proc.stdout, blob)
        self.assertEqual(png_size(shot), (320, 200))


if __name__ == "__main__":
    unittest.main(verbosity=2)
