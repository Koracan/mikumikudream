#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 14（.scratch/gui-motion-editing/issues/14-viewport.md）：视口的两半。

票面要四件事，本文件按**两半**验（理由写在 src/gui/viewport_scene.h / viewport.h 的开头）：

  ① **数据路径**（相机语义参数→矩阵、实例变换、蒙皮顶点缓冲）—— 无头可验：
     `mmdm_gui --viewport-dump <file.json>` 把「它实际会拿去上传的那份数据」写成 JSON。
     这里断言的是数据本身：
       * 顶点**就是**求值器蒙皮的结果（与既有 CLI 出口 `mmdm dump_bones --vertices` **逐顶点
         相同**；那条路走的是同一个 SkeletonEvaluator::skin ⇒ 仓库里只有一套蒙皮实现）；
       * 两个实例各自摆位：实例 1 = 实例 0 加它的平移，而且 dump 出来的 model_matrix 作用到实例 0
         的顶点上**等于**实例 1 的顶点（打印的矩阵就是数据背后那个矩阵）；
       * 相机矩阵来自票 04 的**唯一**一份函数：与既有 CLI 出口 `mmdm camera_dump --aspect`
         在同一个相机动作、同一帧上**逐位相同**；
       * 相机来源是**说出来的**（camera_source + WARN），一个键都没有时不许装作"读到默认相机"。
  ② **渲染路径**（QRhiWidget + D3D11 断言）—— offscreen 下拿不到 RHI（Qt 的
     QBackingStoreRhiSupport::create() 要求平台插件有 RhiBasedRendering 能力），所以：
       * 后端判定的**无头**版本走 `--rhi-probe`（与视口共用同一份 validate_rhi）；
       * 真窗口那条路（--viewport-render / --viewport-shot）是**手工验收**：命令与原始输出记在
         票面 Comments 与 docs/build/qt-gui.md §13（本机有桌面会话，真窗口 rc=0 + 适配器名字）。
     本文件只钉**能无头跑**的那些：探针的绿、以及三种"必须红"（后端不可用 / 软件光栅 / 环境变量
     把后端带偏）—— 每一条都点名，且绝不许悄悄改用别的后端成功。

反证（会失败的路）：
  * `--rhi metal`（本构建的 Qt 没有 Metal）⇒ rc≠0 且点名 metal，绝不改用 d3d11 成功；
  * `QSG_RHI_PREFER_SOFTWARE_RENDERER=1` ⇒ rc≠0 且**点名软件设备**
    （DXGI_ADAPTER_FLAG_SOFTWARE ⇒ QRhiDriverInfo::CpuDevice，adapter 名 = Microsoft Basic Render Driver）；
  * `QT_WIDGETS_RHI_BACKEND=vulkan` 与请求不一致 ⇒ rc≠0 且点名那个变量；
  * `MMDM_VIEWPORT_CORRUPT_VERTEX` 注入一个蒙皮顶点 ⇒ dump 的**顶点值 + 指纹**跟着变
    （证明它用的就是那份蒙皮结果、不是另一套几何）；注入语法写错/越界 ⇒ 点名报错（不许静默忽略）；
  * offscreen 下 `--viewport-render` ⇒ rc≠0 且点名"一个 RHI 都没建起来"，且**不留半个 PNG**。

跳过与红的分界（docs/agents/test-disciplines.md §2，与 tests/test_13_gui_shell.py **同一份定位实现**）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在（干净克隆 / 没装 Qt）⇒ **skip**，理由里给全部候选
    路径与取回命令；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**（路径写错必须当场看得见）；
  * 需要 build/mmdm.exe 的那条交叉验证：它不在 ⇒ **skip**（带候选与重建命令）。
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# 两种入口都要能跑：直跑（python tests/test_14_viewport.py）时 tests/ 本来就在 sys.path 上，
# 但 python -m unittest tests.test_14_viewport（从树根跑）不是 —— 自己补一手。
# 写法照抄 tests/test_02_discipline_docs.py 与 tests/test_29_tda_miku_full_character.py（同一个坑的同一个补法）。
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 定位（exe / <Qt>/bin / skip-vs-红 的判据）**只有一份**：票 13 的实现。这里只借它定位，
# 不复制第二份（复制出来必然漂）；下面的 run_gui() 是自己的一份，因为本票还要控制平台与额外环境变量。
from test_13_gui_shell import gui_environment, text_of  # noqa: E402 —— 裸导入必须在 sys.path 补好之后

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t14-viewport")

CLI_ENV = "MMDM_CLI_EXE"
FETCH_QT = 'cmd //c "tools\\fetch_qt.bat"'
BUILD = 'set MMDM_QT_ROOT=<Qt 安装根> && cmd //c "tools\\build.bat"'

# 报告 schema（钉**存在性**，不钉值 —— 值依赖机器：适配器名、命令耗时、顶点数随资产变）。
DUMP_SCHEMA = "mmdm_gui.viewport.dump/1"
# 报告里**必须**有的环境变量回显字段（"我没被带偏"这句话要有字据）。
ENV_FIELDS = ("env.QT_WIDGETS_RHI_BACKEND=", "env.QT_WIDGETS_RHI=",
              "env.QSG_RHI_PREFER_SOFTWARE_RENDERER=", "env.QT_D3D_ADAPTER_INDEX=",
              "env.QSG_RHI_BACKEND=", "env.QT_RHI_BACKEND=")
# 会影响视口那条路的环境变量：每个用例都**显式清掉**，免得外部环境把结果带偏
# （不显式清环境时，"本机绿"证明不了什么）。
BACKEND_ENV_VARS = ("MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",
                    "QSG_RHI_PREFER_SOFTWARE_RENDERER", "QT_D3D_ADAPTER_INDEX",
                    "MMDM_VIEWPORT_CORRUPT_VERTEX")


def cli_exe_candidates():
    explicit = os.environ.get(CLI_ENV)
    candidates = []
    if explicit:
        candidates.append((explicit, "$%s（显式指定）" % CLI_ENV, True))
    candidates.append((os.path.join(ROOT, "build", "mmdm.exe"),
                       "<树根>/build/mmdm.exe（tools\\build.bat 的产物）", False))
    return candidates


def resolve_cli_exe():
    """build/mmdm.exe（交叉验证的**独立**生产者）。缺 ⇒ skip（带候选 + 重建命令）；显式指空 ⇒ 红。"""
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
    """跑一次 mmdm_gui：自己把 <Qt>/bin 前置到 PATH（否则被机器上另一份 Qt 遮蔽 ⇒ 假红），
    **显式清掉**所有会影响视口后端/注入的环境变量，再按 platform= 设 QT_QPA_PLATFORM。"""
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
    """跑一次 mmdm.exe（**独立**的生产者：dump_bones 的顶点流 / camera_dump 的矩阵）。"""
    timeout = kwargs.pop("timeout", 600)
    if kwargs:
        raise TypeError("run_cli 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    return subprocess.run([resolve_cli_exe(), *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def dump_json(name, *extra_argv, **kwargs):
    """跑 --viewport-dump，返回 (proc, 解析好的 JSON 或 None, 路径)。"""
    path = os.path.join(TMP, name)
    if os.path.exists(path):
        os.remove(path)
    proc = run_gui("--viewport-dump", path, "--model", MODEL, "--motion", MOTION,
                   *extra_argv, **kwargs)
    data = None
    if proc.returncode == 0 and os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, path


def f32(value):
    """把 Python float 走一遍 float32（实例变换与顶点都是 float32 算的）。"""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def apply_model_matrix(matrix, point):
    """列向量约定（eval/math.h：平移在最后一列）—— 与 mat4_transform_point 同义。"""
    return [sum(matrix[r * 4 + c] * point[c] for c in range(3)) + matrix[r * 4 + 3]
            for r in range(3)]


def vertex_sha256(vertices):
    """顶点流（交错 float32 x6）的 sha256 —— 与实现的 sha256_floats() 同一批字节。"""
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
    """① 数据路径：无头可验的那一半。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_dump_has_the_whole_schema_and_two_instances(self):
        proc, data, path = dump_json("schema.json", "--viewport-print-vertices", "0")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "数据路径出口必须 rc=0：\n%s" % blob)
        self.assertIsNotNone(data, "没有解析到 JSON（%s）：\n%s" % (path, blob))
        self.assertEqual(data["schema"], DUMP_SCHEMA)
        self.assertEqual(data["instance_count"], 2, "票面要求**两个**实例各自摆位")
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
                             "--viewport-print-vertices 0 = 全打")
        self.assertIn("fingerprint=", proc.stdout, "报告行里必须有指纹：\n%s" % blob)

    def test_dump_vertices_are_the_same_skinning_result_as_dump_bones_vertices(self):
        """**只有一个蒙皮实现**的判据：视口的顶点与既有 CLI 出口（dump_bones --vertices）
        在同一个模型/动作/帧上**逐顶点相同**（同一批 %.9g 文本 ⇒ 同一批 float32）。"""
        frame = 5
        proc, data, _path = dump_json("crosscheck.json", "--frame", str(frame), "--start", "0",
                                      "--viewport-print-vertices", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        cli_out = os.path.join(TMP, "crosscheck-bones.jsonl")
        cli_vertices = os.path.join(TMP, "crosscheck-vertices.jsonl")
        cli = run_cli("dump_bones", "--model", MODEL, "--motion", MOTION, "--start", "0",
                      "--end", str(frame), "--output", cli_out, "--vertices", cli_vertices)
        self.assertEqual(cli.returncode, 0, "dump_bones 必须绿：\n%s" % text_of(cli))
        rows = [json.loads(line) for line in open(cli_vertices, "r", encoding="utf-8") if line.strip()]
        self.assertEqual(len(rows), frame + 1, "start..end 每帧一行")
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
        proc, data, _path = dump_json("instances.json", "--viewport-print-vertices", "0",
                                      "--instances", "1:t=12,0,0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = data["instances"][0], data["instances"][1]
        self.assertNotEqual(first["transform"], second["transform"],
                            "两个实例的变换必须不同（票面：各自摆位）")
        self.assertEqual(first["model_matrix"],
                         [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
                         "实例 0 是单位变换时 model_matrix 必须**逐位**是单位阵")
        p0 = [v[:3] for v in first["vertices"]]
        p1 = [v[:3] for v in second["vertices"]]
        self.assertNotEqual(p0, p1, "两个实例的顶点必须不同（同一个 PMX 两处摆放）")
        # (a) 平移实例：逐分量 = 实例 0 + T（float32 里算）
        worst_shift = max(max(abs(f32(a[k] + (12.0 if k == 0 else 0.0)) - b[k]) for k in range(3))
                          for a, b in zip(p0, p1))
        self.assertLessEqual(worst_shift, 1e-6, "实例 1 不是实例 0 平移 +12（最大偏差 %g）" % worst_shift)
        # (b) dump 出来的 model_matrix 作用到实例 0 的顶点 = 实例 1 的顶点（≤ float32 舍入）
        worst_matrix = max(max(abs(apply_model_matrix(second["model_matrix"], a)[k] - b[k])
                               for k in range(3)) for a, b in zip(p0, p1))
        self.assertLessEqual(worst_matrix, 1e-4,
                             "打印的 model_matrix 与顶点数据不是同一个变换（最大偏差 %g）" % worst_matrix)

    def test_rotation_instance_is_applied_too(self):
        """也走一遍**旋转**（不只是平移）：model_matrix 仍能解释顶点。"""
        proc, data, _path = dump_json("instances-rot.json", "--viewport-print-vertices", "0",
                                      "--instances", "1:t=6,0,0;r=0,0.7071068,0,0.7071068")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = data["instances"][0], data["instances"][1]
        p0 = [v[:3] for v in first["vertices"]]
        p1 = [v[:3] for v in second["vertices"]]
        worst = max(max(abs(apply_model_matrix(second["model_matrix"], a)[k] - b[k])
                        for k in range(3)) for a, b in zip(p0, p1))
        self.assertLessEqual(worst, 1e-3, "旋转实例的 model_matrix 与顶点不一致（最大偏差 %g）" % worst)
        self.assertNotEqual([round(v, 3) for v in p0[0]], [round(v, 3) for v in p1[0]],
                            "绕 Y 转 90° 之后顶点应当明显不同")

    def test_fingerprint_is_the_sha256_of_the_dumped_vertex_bytes(self):
        proc, data, _path = dump_json("fingerprint.json", "--viewport-print-vertices", "0")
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
        """相机矩阵来自票 04 的**唯一**一份函数：与既有 CLI 出口 camera_dump --aspect 逐位相同。"""
        width, height = 1280, 800
        proc, data, _path = dump_json("camera.json", "--viewport-size", "%dx%d" % (width, height),
                                      "--viewport-print-vertices", "1")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        out = os.path.join(TMP, "camera-dump.jsonl")
        aspect = "%.9g" % (float(width) / float(height))
        cli = run_cli("camera_dump", "--motion", MOTION, "--start", "0", "--end", "0",
                      "--aspect", aspect, "--output", out)
        self.assertEqual(cli.returncode, 0, "camera_dump 必须绿：\n%s" % text_of(cli))
        rows = [json.loads(line) for line in open(out, "r", encoding="utf-8") if line.strip()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(data["view"], rows[0]["view"],
                         "视口的 view 不是 camera_dump --aspect 给的那一份（票 04 的唯一实现）")
        self.assertEqual(data["projection"], rows[0]["projection"],
                         "视口的 projection 不是 camera_dump --aspect 给的那一份")
        for key in ("distance", "fov", "perspective"):
            self.assertEqual(data["camera"][key], rows[0][key])
        self.assertEqual([round(v, 6) for v in data["camera"]["look_at"]],
                         [round(v, 6) for v in rows[0]["look_at"]])
        self.assertEqual([round(v, 6) for v in data["camera"]["angle"]],
                         [round(v, 6) for v in rows[0]["angle"]])

    def test_camera_without_keys_is_named_as_the_vmd_key_defaults(self):
        """一个相机键都没有时：不许静默当成"读到了默认相机" —— camera_source 与 WARN 都要说。"""
        path = os.path.join(TMP, "no-camera.json")
        proc = run_gui("--viewport-dump", path, "--model", MODEL)   # 不给 --motion
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data["camera_source"], "vmd-key-defaults")
        self.assertEqual(data["camera"]["distance"], -45)
        self.assertEqual(data["camera"]["fov"], 30)
        self.assertTrue(data["camera"]["perspective"])
        self.assertEqual([round(v, 6) for v in data["camera"]["look_at"]], [0.0, 10.0, 0.0])
        self.assertIn("一个相机键都没有", blob, "必须在日志里点名这件事：\n%s" % blob)

    def test_viewport_size_changes_the_aspect_and_therefore_the_projection(self):
        _proc, wide, _path = dump_json("aspect-wide.json", "--viewport-size", "1280x800",
                                       "--viewport-print-vertices", "1")
        _proc2, tall, _path2 = dump_json("aspect-tall.json", "--viewport-size", "640x480",
                                         "--viewport-print-vertices", "1")
        self.assertAlmostEqual(wide["aspect"], 1280.0 / 800.0, places=5)
        self.assertAlmostEqual(tall["aspect"], 640.0 / 480.0, places=5)
        self.assertNotEqual(wide["projection"], tall["projection"],
                            "换了宽高比，投影矩阵必须跟着变（相机矩阵是渲染细节，语义参数不变）")
        self.assertEqual([round(v, 6) for v in wide["camera"]["look_at"]],
                         [round(v, 6) for v in tall["camera"]["look_at"]])


class ViewportInjectionTest(unittest.TestCase):
    """② 反证：把**一个蒙皮顶点**改掉 ⇒ 视口的数据源必须跟着变（证明它不是在用另一套几何）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_injection_moves_exactly_one_vertex_and_changes_the_fingerprint(self):
        proc_a, clean, _path_a = dump_json("inject-clean.json", "--viewport-print-vertices", "0")
        proc_b, dirty, _path_b = dump_json("inject-dirty.json", "--viewport-print-vertices", "0",
                                           env={"MMDM_VIEWPORT_CORRUPT_VERTEX": "0:3:100,0,0"})
        self.assertEqual(proc_a.returncode, 0, text_of(proc_a))
        self.assertEqual(proc_b.returncode, 0, text_of(proc_b))
        self.assertIn("MMDM_VIEWPORT_CORRUPT_VERTEX", proc_b.stdout,
                      "注入是**测试用的偏离**，必须在日志里说出来：\n%s" % proc_b.stdout)
        self.assertNotEqual(clean["fingerprint"], dirty["fingerprint"],
                            "改了一个蒙皮顶点，指纹（= 上传字节的 sha256）必须跟着变")
        # 顶点数不变、别的实例一字不变
        self.assertEqual(clean["instances"][0]["vertex_count"], dirty["instances"][0]["vertex_count"])
        self.assertEqual(clean["instances"][1], dirty["instances"][1],
                         "注入只该动被点名的那一个实例")
        # 被点名的那个顶点：x += 100（float32），其余分量与其余顶点逐位不变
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
        for spec, why in (("bogus", "找不到两个"),
                          ("0:x:1,0,0", "不是十进制整数"),
                          ("0:1:1,0", "不是三个逗号分开的浮点数")):
            path = os.path.join(TMP, "inject-bad.json")
            if os.path.exists(path):
                os.remove(path)
            proc = run_gui("--viewport-dump", path, "--model", MODEL,
                           env={"MMDM_VIEWPORT_CORRUPT_VERTEX": spec})
            blob = text_of(proc)
            self.assertNotEqual(proc.returncode, 0, "坏注入规格必须红：%r\n%s" % (spec, blob))
            self.assertIn("MMDM_VIEWPORT_CORRUPT_VERTEX", blob, blob)
            self.assertIn(spec, blob, "报错必须点名拿到的那个字符串：\n%s" % blob)
            self.assertIn(why, blob, "报错必须说清坏在哪：\n%s" % blob)

    def test_out_of_range_injection_is_refused_by_name(self):
        path = os.path.join(TMP, "inject-range.json")
        proc = run_gui("--viewport-dump", path, "--model", MODEL,
                       env={"MMDM_VIEWPORT_CORRUPT_VERTEX": "0:999999:1,0,0"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("999999", blob, "越界必须点名那个顶点号：\n%s" % blob)
        self.assertIn("越界", blob, blob)

    def test_bad_instance_spec_is_refused_by_name(self):
        path = os.path.join(TMP, "bad-instances.json")
        proc = run_gui("--viewport-dump", path, "--model", MODEL, "--instances", "1:t=1,2")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("--instances", blob, blob)
        self.assertIn("1:t=1,2", blob, "报错必须点名拿到的规格：\n%s" % blob)


class ViewportRhiPolicyTest(unittest.TestCase):
    """③ 后端判定：无头探针 + 三种"必须红"（后端不可用 / 软件光栅 / 环境变量带偏）。"""

    def test_probe_uses_d3d11_and_names_the_adapter(self):
        proc = run_gui("--rhi-probe")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "默认后端探针必须绿：\n%s" % blob)
        self.assertIn("backend=D3D11", proc.stdout, "必须点名实际后端：\n%s" % blob)
        self.assertIn('adapter="', proc.stdout, "必须打出适配器描述（我用的是哪块卡）：\n%s" % blob)
        for field in ENV_FIELDS:
            self.assertIn(field, proc.stdout, "报告行必须如实回显 %s：\n%s" % (field, blob))

    def test_unavailable_backend_fails_and_names_it(self):
        proc = run_gui("--rhi-probe", "--rhi", "metal")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0,
                            "请求一个本构建不存在的后端必须**失败**，不许悄悄改用 d3d11 成功：\n%s" % blob)
        self.assertIn("metal", blob, "必须点名请求的那个后端：\n%s" % blob)
        self.assertNotIn("[OK]", proc.stdout, "失败时不许打 [OK]：\n%s" % blob)

    def test_software_rasterizer_is_refused_with_the_device_named(self):
        proc = run_gui("--rhi-probe", env={"QSG_RHI_PREFER_SOFTWARE_RENDERER": "1"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0,
                            "软件光栅必须**红**（票面：不许静默退回软件光栅）：\n%s" % blob)
        self.assertIn("QSG_RHI_PREFER_SOFTWARE_RENDERER", blob, "必须点名把它打开的那个变量：\n%s" % blob)
        self.assertIn("QSG_RHI_PREFER_SOFTWARE_RENDERER=1", proc.stdout, blob)
        # 设备级判据：WARP/Basic Render Driver 是 DXGI_ADAPTER_FLAG_SOFTWARE ⇒ QRhiDriverInfo::CpuDevice
        self.assertIn("type=cpu-software", blob,
                      "必须点名**设备**是软件设备（deviceType == CpuDevice）：\n%s" % blob)
        self.assertTrue("Basic Render" in blob or "WARP" in blob, blob)
        self.assertNotIn("[OK]", proc.stdout, blob)

    def test_backend_env_coercion_is_refused_by_name(self):
        proc = run_gui("--rhi-probe", "--rhi", "d3d11", env={"QT_WIDGETS_RHI_BACKEND": "vulkan"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "被环境变量带偏必须**红**：\n%s" % blob)
        self.assertIn("QT_WIDGETS_RHI_BACKEND", blob, "必须点名那个变量：\n%s" % blob)
        self.assertIn("vulkan", blob, blob)

    def test_unknown_backend_name_is_a_usage_error(self):
        proc = run_gui("--rhi-probe", "--rhi", "d3d99")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "认不出的后端名是**用法错**（rc=2）：\n%s" % blob)
        self.assertIn("d3d99", blob, blob)
        self.assertIn("d3d11", blob, "报错必须列出接受的名字：\n%s" % blob)

    def test_cli_and_env_backend_disagreement_is_refused(self):
        proc = run_gui("--rhi-probe", "--rhi", "d3d11", env={"MMDM_RHI_BACKEND": "metal"})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "两个来源不一致必须拒绝（rc=2）：\n%s" % blob)
        self.assertIn("--rhi", blob, blob)
        self.assertIn("MMDM_RHI_BACKEND", blob, blob)


class ViewportRenderModeTest(unittest.TestCase):
    """④ 渲染模式：能无头验的只有"没有 RHI 时必须失败、且不留半个产物"。
    （真窗口的 D3D11 断言是手工验收：命令与原始输出在票面 Comments 与 docs/build/qt-gui.md §13。）"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_offscreen_render_fails_by_name_and_leaves_no_png(self):
        shot = os.path.join(TMP, "must-not-exist.png")
        if os.path.exists(shot):
            os.remove(shot)
        proc = run_gui("--viewport-render", "--model", MODEL, "--motion", MOTION,
                       "--viewport-shot", shot)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0,
                            "offscreen 下拿不到 RHI ⇒ 必须失败（不许假装画过了）：\n%s" % blob)
        self.assertIn("根本没有 RHI", blob, "必须点名顶层窗口没有 RHI：\n%s" % blob)
        self.assertFalse(os.path.exists(shot), "失败时不许留下半个 PNG")

    def test_probe_and_render_modes_are_mutually_exclusive(self):
        proc = run_gui("--viewport-render", "--rhi-probe", "--model", MODEL)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("--rhi-probe", blob, blob)
        self.assertIn("不能同时用", blob, blob)

    def test_unknown_viewport_argument_is_a_usage_error(self):
        proc = run_gui("--viewport-dump", os.path.join(TMP, "x.json"), "--model", MODEL,
                       "--viewport-bogus-flag")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--viewport-bogus-flag", blob, blob)

    def test_dump_without_a_model_is_refused(self):
        proc = run_gui("--viewport-dump", os.path.join(TMP, "no-model.json"))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "没有模型就没有几何：必须红，不许写空 JSON：\n%s" % blob)
        self.assertIn("--model", blob, blob)

    def test_help_documents_the_viewport_modes(self):
        proc = run_gui("--help")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        for needle in ("--viewport-dump", "--viewport-render", "--viewport-shot", "--rhi-probe",
                       "--rhi <name>", "--instances", "--viewport-size",
                       "MMDM_VIEWPORT_CORRUPT_VERTEX", "1:t=12,0,0"):
            self.assertIn(needle, proc.stdout, "--help 里缺 %s：\n%s" % (needle, proc.stdout))

    def test_shell_contract_is_unchanged_the_smoke_test_is_still_green(self):
        """票 13 的契约：视口换成 QRhiWidget 之后，控件树/objectName/冒烟**一个字都没变**。"""
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "冒烟必须还是绿的：\n%s" % blob)
        self.assertNotIn("[FAIL]", blob)
        self.assertIn("mmdm_viewport", proc.stdout, blob)

    def test_screenshot_interface_still_works(self):
        """票 28 的接口在本票之后仍然成立（本票动了 shell.cpp 的视口控件）。"""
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
