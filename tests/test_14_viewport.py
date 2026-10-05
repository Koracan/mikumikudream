#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t14-viewport")

CLI_ENV = "MMDM_CLI_EXE"
FETCH_QT = 'mise run fetch_qt'
BUILD = 'set MMDM_QT_ROOT=<Qt 安装根> && mise run build'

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
        candidates.append((explicit, "$%s（显式指定）" % CLI_ENV, True))
    candidates.append((os.path.join(ROOT, "build", "mmdm.exe"),
                       "<树根>/build/mmdm.exe（mise run build 的产物）", False))
    return candidates


def resolve_cli_exe():
    candidates = cli_exe_candidates()
    for path, note, explicit in candidates:
        if os.path.isfile(path):
            return path
        if explicit:
            raise AssertionError(
                "$%s 显式指定了，但它不是一个文件：%s\n**显式指定却指空 = 红**（不是 skip）。\n%s"
                % (CLI_ENV, path, "\n".join("  %d) %s -> %s" % (i + 1, p, n)
                                           for i, (p, n, _e) in enumerate(candidates))))
    raise unittest.SkipTest(
        "缺 %s（视口的顶点必须与**既有** CLI 出口 dump_bones --vertices 对账，所以这条用例要它）。\n"
        "     找过的候选（按顺序）：\n%s\n"
        "     怎么补：%s  然后 %s"
        % (os.path.join(ROOT, "build", "mmdm.exe"),
           "\n".join("       %d) %s -> %s（%s）" % (i + 1, p, "存在" if os.path.isfile(p) else "不存在", n)
                     for i, (p, n, _e) in enumerate(candidates)), BUILD, FETCH_QT))


def run_gui(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 600)
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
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
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def run_cli(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 600)
    if kwargs:
        raise TypeError("run_cli 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    return subprocess.run([resolve_cli_exe(), *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def dump_json(name, *extra_argv, **kwargs):
    path = os.path.join(TMP, name)
    if os.path.exists(path):
        os.remove(path)
    proc = run_gui("viewport_dump", "--output", path, "--model", MODEL, "--motion", MOTION,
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


def vertex_sha256(vertices):
    digest = hashlib.sha256()
    for vertex in vertices:
        digest.update(struct.pack("<6f", *vertex))
    return digest.hexdigest()


def png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError("%s 不是 PNG（前 8 字节不对）" % path)
    return struct.unpack(">II", head[16:24])


class ViewportDataPathTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_dump_has_the_whole_schema_and_two_instances(self):
        proc, data, path = dump_json("schema.json", "--print-vertices", "0")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "数据路径出口必须 rc=0：\n%s" % blob)
        self.assertIsNotNone(data, "没有解析到 JSON（%s）：\n%s" % (path, blob))
        self.assertEqual(data["schema"], DUMP_SCHEMA)
        self.assertEqual(data["instance_count"], 2, "the ticket asks for **two** instances each placed on its own")
        self.assertEqual(len(data["instances"]), 2)
        self.assertEqual(len(data["view"]), 16)
        self.assertEqual(len(data["projection"]), 16)
        for key in ("frame", "start_frame", "aspect", "camera_source", "camera", "vertex_format",
                    "vertex_stride_bytes", "fingerprint", "vertex_bytes_sha256"):
            self.assertIn(key, data, "dump 的 schema 缺字段 %s：\n%s" % (key, blob))
        for camera_key in ("frame", "look_at", "angle", "distance", "fov", "perspective", "eye"):
            self.assertIn(camera_key, data["camera"], "相机语义参数缺 %s（票 04 的导出契约）" % camera_key)
        for index, instance in enumerate(data["instances"]):
            for key in ("index", "name", "transform", "model_matrix", "vertex_count",
                        "triangle_count", "vertices", "vertex_bytes_sha256", "index_bytes_sha256"):
                self.assertIn(key, instance, "实例 %d 缺字段 %s" % (index, key))
            self.assertEqual(len(instance["model_matrix"]), 16)
            self.assertGreater(instance["vertex_count"], 0)
            self.assertGreater(instance["triangle_count"], 0)
            self.assertEqual(len(instance["vertices"]), instance["vertex_count"],
                             "--print-vertices 0 = print all")
        self.assertIn("fingerprint=", proc.stdout, "报告行里必须有指纹：\n%s" % blob)

    def test_dump_vertices_are_the_same_skinning_result_as_dump_bones_vertices(self):
        frame = 5
        proc, data, _path = dump_json("crosscheck.json", "--frame", str(frame), "--start", "0",
                                      "--print-vertices", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        cli_out = os.path.join(TMP, "crosscheck-bones.jsonl")
        cli_vertices = os.path.join(TMP, "crosscheck-vertices.jsonl")
        cli = run_cli("dump_bones", "--model", MODEL, "--motion", MOTION, "--start", "0",
                      "--end", str(frame), "--output", cli_out, "--vertices", cli_vertices)
        self.assertEqual(cli.returncode, 0, "dump_bones 必须绿：\n%s" % text_of(cli))
        rows = [json.loads(line) for line in open(cli_vertices, "r", encoding="utf-8") if line.strip()]
        self.assertEqual(len(rows), frame + 1, "one line per frame over start..end")
        last = rows[-1]
        self.assertEqual(last["frame"], frame)
        expected = [v for v in last["v"]]
        actual = [[v[0], v[1], v[2]] for v in data["instances"][0]["vertices"]]
        self.assertEqual(len(actual), len(expected),
                         "顶点数不一致：视口 %d、dump_bones %d" % (len(actual), len(expected)))
        worst = 0.0
        for got, want in zip(actual, expected):
            worst = max(worst, max(abs(got[k] - want[k]) for k in range(3)))
        self.assertEqual(worst, 0.0,
                         "视口的顶点与 dump_bones --vertices **不是**同一份蒙皮结果（最大偏差 %g）："
                         "视口在用另一套几何？\n视口实例0 前 3 个：%s\ndump_bones 前 3 个：%s"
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
        self.assertLessEqual(worst_shift, 1e-6, "实例 1 不是实例 0 平移 +12（最大偏差 %g）" % worst_shift)
        worst_matrix = max(max(abs(apply_model_matrix(second["model_matrix"], a)[k] - b[k])
                               for k in range(3)) for a, b in zip(p0, p1))
        self.assertLessEqual(worst_matrix, 1e-4,
                             "打印的 model_matrix 与顶点数据不是同一个变换（最大偏差 %g）" % worst_matrix)

    def test_rotation_instance_is_applied_too(self):
        proc, data, _path = dump_json("instances-rot.json", "--print-vertices", "0",
                                      "--instances", "1:t=6,0,0;r=0,0.7071068,0,0.7071068")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = data["instances"][0], data["instances"][1]
        p0 = [v[:3] for v in first["vertices"]]
        p1 = [v[:3] for v in second["vertices"]]
        worst = max(max(abs(apply_model_matrix(second["model_matrix"], a)[k] - b[k])
                        for k in range(3)) for a, b in zip(p0, p1))
        self.assertLessEqual(worst, 1e-3, "旋转实例的 model_matrix 与顶点不一致（最大偏差 %g）" % worst)
        self.assertNotEqual([round(v, 3) for v in p0[0]], [round(v, 3) for v in p1[0]],
                            "after a 90 degree turn about Y the vertices must differ clearly")

    def test_fingerprint_is_the_sha256_of_the_dumped_vertex_bytes(self):
        proc, data, _path = dump_json("fingerprint.json", "--print-vertices", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        for instance in data["instances"]:
            self.assertEqual(vertex_sha256(instance["vertices"]),
                             instance["vertex_bytes_sha256"],
                             "实例 %d 报的 vertex_bytes_sha256 不是它 dump 出来的那批字节"
                             "（文本是 float32 的精确往返，所以这里必须逐位相同）"
                             % instance["index"])
        self.assertIn("fingerprint=" + data["fingerprint"], proc.stdout,
                      "报告行里的 fingerprint 必须就是 JSON 里那个：\n%s" % proc.stdout)

    def test_camera_matrices_match_the_camera_dump_export_path(self):
        width, height = 1280, 800
        proc, data, _path = dump_json("camera.json", "--viewport-size", "%dx%d" % (width, height),
                                      "--print-vertices", "1")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        out = os.path.join(TMP, "camera-dump.jsonl")
        aspect = "%.9g" % (float(width) / float(height))
        cli = run_cli("camera_dump", "--motion", MOTION, "--start", "0", "--end", "0",
                      "--aspect", aspect, "--output", out)
        self.assertEqual(cli.returncode, 0, "camera_dump 必须绿：\n%s" % text_of(cli))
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
        proc = run_gui("viewport_dump", "--output", path, "--model", MODEL)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data["camera_source"], "vmd-key-defaults")
        self.assertEqual(data["camera"]["distance"], -45)
        self.assertEqual(data["camera"]["fov"], 30)
        self.assertTrue(data["camera"]["perspective"])
        self.assertEqual([round(v, 6) for v in data["camera"]["look_at"]], [0.0, 10.0, 0.0])
        self.assertIn("NOT ONE camera key", blob, "必须在日志里点名这件事：\n%s" % blob)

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

    def test_injection_moves_exactly_one_vertex_and_changes_the_fingerprint(self):
        proc_a, clean, _path_a = dump_json("inject-clean.json", "--print-vertices", "0")
        proc_b, dirty, _path_b = dump_json("inject-dirty.json", "--print-vertices", "0",
                                           env={"MMDM_VIEWPORT_CORRUPT_VERTEX": "0:3:100,0,0"})
        self.assertEqual(proc_a.returncode, 0, text_of(proc_a))
        self.assertEqual(proc_b.returncode, 0, text_of(proc_b))
        self.assertIn("MMDM_VIEWPORT_CORRUPT_VERTEX", proc_b.stdout,
                      "注入是**测试用的偏离**，必须在日志里说出来：\n%s" % proc_b.stdout)
        self.assertNotEqual(clean["fingerprint"], dirty["fingerprint"],
                            "after one skinned vertex is changed the fingerprint (= the sha256 of the uploaded bytes) must change too")
        self.assertEqual(clean["instances"][0]["vertex_count"], dirty["instances"][0]["vertex_count"])
        self.assertEqual(clean["instances"][1], dirty["instances"][1],
                         "the injection must move only the one instance that was named")
        before = clean["instances"][0]["vertices"]
        after = dirty["instances"][0]["vertices"]
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        self.assertEqual(changed, [3], "只该有一个顶点变（实际变了 %s）" % changed)
        self.assertEqual(after[3][0], f32(before[3][0] + 100.0))
        self.assertEqual(after[3][1], before[3][1])
        self.assertEqual(after[3][2], before[3][2])
        for index in range(len(before)):
            if index != 3:
                self.assertEqual(after[index], before[index], "顶点 %d 不该变" % index)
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
            proc = run_gui("viewport_dump", "--output", path, "--model", MODEL,
                           env={"MMDM_VIEWPORT_CORRUPT_VERTEX": spec})
            blob = text_of(proc)
            self.assertNotEqual(proc.returncode, 0, "坏注入规格必须红：%r\n%s" % (spec, blob))
            self.assertIn("MMDM_VIEWPORT_CORRUPT_VERTEX", blob, blob)
            self.assertIn(spec, blob, "报错必须点名拿到的那个字符串：\n%s" % blob)
            self.assertIn(why, blob, "报错必须说清坏在哪：\n%s" % blob)

    def test_out_of_range_injection_is_refused_by_name(self):
        path = os.path.join(TMP, "inject-range.json")
        proc = run_gui("viewport_dump", "--output", path, "--model", MODEL,
                       env={"MMDM_VIEWPORT_CORRUPT_VERTEX": "0:999999:1,0,0"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("999999", blob, "越界必须点名那个顶点号：\n%s" % blob)
        self.assertIn("out of range", blob, blob)

    def test_bad_instance_spec_is_refused_by_name(self):
        path = os.path.join(TMP, "bad-instances.json")
        proc = run_gui("viewport_dump", "--output", path, "--model", MODEL, "--instances", "1:t=1,2")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("--instances", blob, blob)
        self.assertIn("1:t=1,2", blob, "报错必须点名拿到的规格：\n%s" % blob)


class ViewportRhiPolicyTest(unittest.TestCase):
    def test_probe_uses_d3d11_and_names_the_adapter(self):
        proc = run_gui("rhi_probe")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "默认后端探针必须绿：\n%s" % blob)
        self.assertIn("backend=D3D11", proc.stdout, "必须点名实际后端：\n%s" % blob)
        self.assertIn('adapter="', proc.stdout, "必须打出适配器描述（我用的是哪块卡）：\n%s" % blob)
        for field in ENV_FIELDS:
            self.assertIn(field, proc.stdout, "报告行必须如实回显 %s：\n%s" % (field, blob))

    def test_unavailable_backend_fails_and_names_it(self):
        proc = run_gui("rhi_probe", "--backend", "metal")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0,
                            "请求一个本构建不存在的后端必须**失败**，不许悄悄改用 d3d11 成功：\n%s" % blob)
        self.assertIn("metal", blob, "必须点名请求的那个后端：\n%s" % blob)
        self.assertNotIn("[OK]", proc.stdout, "失败时不许打 [OK]：\n%s" % blob)

    def test_software_rasterizer_is_refused_with_the_device_named(self):
        proc = run_gui("rhi_probe", env={"QSG_RHI_PREFER_SOFTWARE_RENDERER": "1"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0,
                            "软件光栅必须**红**（票面：不许静默退回软件光栅）：\n%s" % blob)
        self.assertIn("QSG_RHI_PREFER_SOFTWARE_RENDERER", blob, "必须点名把它打开的那个变量：\n%s" % blob)
        self.assertIn("QSG_RHI_PREFER_SOFTWARE_RENDERER=1", proc.stdout, blob)
        self.assertIn("type=cpu-software", blob,
                      "必须点名**设备**是软件设备（deviceType == CpuDevice）：\n%s" % blob)
        self.assertTrue("Basic Render" in blob or "WARP" in blob, blob)
        self.assertNotIn("[OK]", proc.stdout, blob)

    def test_backend_env_coercion_is_refused_by_name(self):
        proc = run_gui("rhi_probe", "--backend", "d3d11", env={"QT_WIDGETS_RHI_BACKEND": "vulkan"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "被环境变量带偏必须**红**：\n%s" % blob)
        self.assertIn("QT_WIDGETS_RHI_BACKEND", blob, "必须点名那个变量：\n%s" % blob)
        self.assertIn("vulkan", blob, blob)

    def test_unknown_backend_name_is_a_usage_error(self):
        proc = run_gui("rhi_probe", "--backend", "d3d99")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "认不出的后端名是**用法错**（rc=2）：\n%s" % blob)
        self.assertIn("d3d99", blob, blob)
        self.assertIn("d3d11", blob, "报错必须列出接受的名字：\n%s" % blob)

    def test_cli_and_env_backend_disagreement_is_refused(self):
        proc = run_gui("rhi_probe", "--backend", "d3d11", env={"MMDM_RHI_BACKEND": "metal"})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "两个来源不一致必须拒绝（rc=2）：\n%s" % blob)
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
                            "offscreen 下拿不到 RHI ⇒ 必须失败（不许假装画过了）：\n%s" % blob)
        self.assertIn("has no RHI at all", blob, "必须点名顶层窗口没有 RHI：\n%s" % blob)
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
        self.assertIn("--shot", blob, "拒绝要点名那个只属于渲染的参数：\n%s" % blob)
        self.assertFalse(os.path.exists(shot), "被拒绝的那一次留下了产物：%s" % shot)

    def test_unknown_viewport_argument_is_a_usage_error(self):
        proc = run_gui("viewport_dump", "--output", os.path.join(TMP, "x.json"), "--model", MODEL,
                       "--viewport-bogus-flag")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--viewport-bogus-flag", blob, blob)

    def test_dump_without_a_model_is_refused(self):
        proc = run_gui("viewport_dump", "--output", os.path.join(TMP, "no-model.json"))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "没有模型就没有几何：必须拒绝，不许写空 JSON：\n%s" % blob)
        self.assertIn("--model", blob, blob)

    def test_help_documents_the_viewport_entries(self):
        #   新口径：--help 清单里是**入口**（只有用户自己会敲的那一条可见），每个入口的完整
        #   参数表由 "--help <入口>" 给；旧的三个 flag 拼写不再是入口名。
        proc = run_gui("--help")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        listing = proc.stdout.split("entries:")[1]
        self.assertIn("viewport_render", listing,
                      "--help 的入口清单里没有视口渲染那一条：\n%s" % listing)
        for retired in ("viewport_dump", "rhi_probe"):
            self.assertNotIn(retired, listing,
                             "内部入口 %r 不许出现在 --help 的清单里（唯一的语义就是不进清单）" % retired)
        for entry, needles in (("viewport_dump", ("--output", "--model", "--instances",
                                                  "--viewport-size", "--backend", "1:t=12,0,0")),
                               ("viewport_render", ("--shot", "--backend")),
                               ("rhi_probe", ("--backend", "d3d11", "d3d12", "metal", "vulkan",
                                              "opengl", "null"))):
            rendered = run_gui("--help", entry)
            self.assertEqual(rendered.returncode, 0, text_of(rendered))
            for needle in needles:
                self.assertIn(needle, rendered.stdout,
                              "--help %s 里缺 %s：\n%s" % (entry, needle, rendered.stdout))

    def test_shell_contract_is_unchanged_the_smoke_test_is_still_green(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "冒烟必须还是绿的：\n%s" % blob)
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
