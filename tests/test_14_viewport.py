#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是3 条英文句子断言（例如「NOT ONE camera key」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
行数与键集合这一族（票 05 补判）：数出来的东西留在原样 —— 这里的「恰好 N 行」判的是「读数少了一条」这件坏法，行数多了不是合法改动会做的事；把字面量换成地板的做法试过，是放宽，已退回。
票 10 削过：删了4 条与别的模块重复（smoke / 截图 / 帮助参数表 / 相机矩阵对 camera_dump）与 1 条只判报告行带身份；视口入口的 schema、两个实例的摆放、相机、注入与三族拒绝仍然各一条。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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
from test_14_sdef_real_spherical_deform import read_pmx_vertices  # noqa: E402
from api_json_support import entry_listing_text, entry_page_text, operator_page_text  # noqa: E402

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
TMP = tmp_root.tmp_dir("t14-viewport")

CLI_ENV = "MMDM_CLI_EXE"
FETCH_QT = 'mise run fetch_qt'
BUILD = 'set MMDM_QT_ROOT=<Qt install root> && mise run build'

DUMP_SCHEMA = "mmdm_gui.viewport.dump/2"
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


# 顶点流每顶点八个 float32（position/normal/uv，stride 32）；格式版本由 dump 的 vertex_format 报出
VERTEX_CELLS = 8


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

    def test_the_dumped_vertices_are_the_assets_own_rest_mesh(self):
        """改形的理由（本票）：原来这一臂判"视口交出的顶点与 dump_bones --vertices 是同一次蒙皮的结果"——
        那时顶点流是装配在 CPU 上蒙好的那一份。装配不再交出蒙好的顶点流之后，那一半成了资产的静置网格
        （模型空间、不随帧变），于是同一句话落在两处：dump 的每个顶点位置等于判据自己从 PMX 字节里读出的
        该顶点原点（逐位），而且它在另一帧上与这一帧一模一样。不是弱化：原来判"这两个数是同一份几何"，
        现在判"它就是资产自己写下的那 24 个数"，并且换帧不动；蒙出来的结果归两个渲染器（票面把它交给
        像素那一臂）。"""
        frame = 5
        proc, data, _path = dump_json("crosscheck.json", "--frame", str(frame), "--start", "0",
                                      "--print-vertices", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        expected = [list(v["position"]) for v in read_pmx_vertices(MODEL)]
        actual = [[v[0], v[1], v[2]] for v in data["instances"][0]["vertices"]]
        self.assertEqual(len(actual), len(expected),
                         "the vertex counts disagree: viewport %d, the asset %d" % (len(actual), len(expected)))
        worst = 0.0
        for got, want in zip(actual, expected):
            worst = max(worst, max(abs(got[k] - want[k]) for k in range(3)))
        #   读数里的数是 %.9g 印出来的，同一个 float32 读回来会差最后一位：1e-7 是"同一个 float32"的界。
        self.assertLessEqual(worst, 1e-7,
                         "the viewport's still vertices and the asset's own origins are not the same numbers"
                         " (worst deviation %g): is the viewport using another geometry?\n"
                         "viewport instance 0, first 3: %s\nasset, first 3: %s"
                         % (worst, actual[:3], expected[:3]))
        _other, later, _path2 = dump_json("crosscheck-later.json", "--frame", "20", "--start", "0",
                                          "--print-vertices", "0")
        self.assertEqual([[v[0], v[1], v[2]] for v in later["instances"][0]["vertices"]], actual,
                         "the still vertices moved between frame %d and frame 20: that half belongs to the asset"
                         % frame)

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
        #   改形（本票）：两个实例从前各交一份"已经摆好"的顶点流，现在它们共享资产的同一个静置网格，
        #   摆放只活在 model_matrix 里。于是同一个事实换成两处：两边的顶点流逐字节相同（真的共享），
        #   而 model_matrix 就是那一份摆放（判据自己按 +12 平移算出来，逐位比）。
        p0 = [v[:3] for v in first["vertices"]]
        p1 = [v[:3] for v in second["vertices"]]
        self.assertEqual(p0, p1, "the two instances of the same PMX do not carry the same still vertices")
        expected = [1, 0, 0, 12.0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
        worst_matrix = max(abs(f32(second["model_matrix"][i]) - expected[i]) for i in range(16))
        self.assertLessEqual(worst_matrix, 1e-6,
                             "the printed model_matrix of the instance placed at +12 is not that translation"
                             " (worst deviation %g): %s" % (worst_matrix, second["model_matrix"]))
        worst_shift = max(max(abs(apply_model_matrix(second["model_matrix"], a)[k] - (a[k] + (12.0 if k == 0 else 0.0)))
                              for k in range(3)) for a in p0)
        self.assertLessEqual(worst_shift, 1e-4,
                             "the printed model_matrix does not place the shared still mesh at +12 (worst"
                             " deviation %g)" % worst_shift)

    def test_rotation_instance_is_applied_too(self):
        proc, data, _path = dump_json("instances-rot.json", "--print-vertices", "0",
                                      "--instances", "1:t=6,0,0;r=0,0.7071068,0,0.7071068")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = data["instances"][0], data["instances"][1]
        #   改形（本票）：转角落在 model_matrix 上，顶点流还是那一份共享的静置网格；判据自己按那个四元数
        #   算出 3x3，再要求矩阵的前三行就是它（+6 的平移同样逐位比）。
        p0 = [v[:3] for v in first["vertices"]]
        p1 = [v[:3] for v in second["vertices"]]
        self.assertEqual(p0, p1, "the rotated instance does not carry the same still vertices as the first one")
        x, y, z, w = 0.0, 0.7071068, 0.0, 0.7071068
        rotation = [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
                    2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                    2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]
        matrix = second["model_matrix"]
        worst = max(abs(f32(matrix[r * 4 + c]) - rotation[r * 3 + c]) for r in range(3) for c in range(3))
        self.assertLessEqual(worst, 1e-6, "the model_matrix of the rotated instance is not that 90 degree turn"
                                          " about Y (worst deviation %g): %s" % (worst, matrix))
        worst_shift = max(abs(f32(matrix[r * 4 + 3]) - (6.0 if r == 0 else 0.0)) for r in range(3))
        self.assertLessEqual(worst_shift, 1e-6, "the rotated instance is not placed at +6 (worst deviation %g)"
                                                % worst_shift)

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
        self.assertFalse(os.path.exists(shot), "on failure it must not leave half a PNG behind")

    def test_the_two_shapes_are_two_entries_and_each_takes_only_its_own(self):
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

if __name__ == "__main__":
    unittest.main(verbosity=2)
