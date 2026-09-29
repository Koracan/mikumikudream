#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 34（.scratch/gui-motion-editing/issues/34-session-camera.md）：会话相机。

票面原文要五件事，本文件按**三条出口**验（设计理由写在 `src/gui/session_camera.h` 的文件头）：

  ① **会话相机 == camera_dump --aspect**（**独立生产者**，不是自证）—— 三个出口都查：
     `--timeline-dump`（会话那半）/ `--viewport-dump`（视口那半）/ `--gizmo-dump`（拾取那半）
     在**同一个模型/动作/帧上**的 view/projection 矩阵，与既有 CLI 出口
     `mmdm camera_dump --motion <vmd> --aspect <w/h>` 的同一帧**逐位相同**
     （比较的是 struct.pack("<f") 的字节，不是"差不多"）。
  ② **无相机轨 ⇒ 退回默认相机**：source == "vmd-key-defaults"，且语义参数是**票 14 的默认值**
     —— 期望值由本文件按 nanoem 的相机键默认值（document.c:549-556）**独立写出**：
     look_at=(0,10,0)、angle=(0,0,0)、distance=-45、fov=30、perspective=true、eye=(0,10,-45)。
  ③ **视口 == 拾取**：两边印的相机（语义参数 + 两个矩阵 + 矩阵指纹）逐位相同。
  ④ **跟着帧走**：擦到第 5 帧与第 9 帧 ⇒ 相机不同，且各自 == camera_dump 在那一帧的输出；
     顺序播放到第 9 帧与直接跳第 9 帧 ⇒ 相机逐位相同（两条路走的是同一个 go_to）。
  ⑤ **不许存两份相机**：相机的唯一来源是 `gui/session_camera.h`；帧缓存条目里**没有**相机字段
     ⇒ `--no-frame-cache` 逐位相同，且 `$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one`
     （帧**数据**被换成前一帧 —— 那是票 15 的反证③）时相机**仍然**属于被请求的那一帧。

反证（会失败的路 —— 本文件的用例本身就是判据，源码级"先红 -> 还原 + touch -> 重新构建 -> 绿"
的三次原始输出记在票面 §反证）：
  a. 拾取在动作带相机轨时仍用默认相机 ⇒ `test_picking_with_a_camera_track_is_not_the_default_camera` 红；
  b. 视口与拾取用两台不同的相机 ⇒ `test_viewport_and_picking_camera_matrices_are_bit_identical` 红；
  c. 会话相机忽略帧号（永远第 0 帧）⇒ `test_scrubbing_moves_the_session_camera` 红。
  （反证的改动**必须真的改掉被测的那个数** —— 见 docs/agents/test-disciplines.md 的最后一条。）

跳过与红的分界（docs/agents/test-disciplines.md §2，与 tests/test_13_gui_shell.py **同一份定位实现**）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在（干净克隆 / 没装 Qt）⇒ **skip**，理由里给全部候选
    路径与取回命令；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT / $MMDM_CLI_EXE 却指空 ⇒ **红**；
  * build/mmdm.exe（camera_dump 这个独立生产者）不在 ⇒ **skip**（带候选与重建命令）；
  * ★ 票 52 ★ 真实 MMD 产物改读**库内** assets/mmd-authored/cam-authored.vmd（票 48 零改动入库）
    ⇒ 库内文件缺了是**红**（不是 skip）：它随仓库走，没有「本机没采过」这回事；
    真值现场（.dsh/ground/**）从此与本模块无关。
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
# 两种入口都要能跑（直跑 / python -m unittest tests.test_34_session_camera）：自己补 sys.path。
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402 —— 裸导入必须在 sys.path 补好之后

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
# ★ 票 52：真实 MMD 产物改读**库内**副本（assets/mmd-authored/，票 48 零改动入库）★
# 本模块**不再 import ground_truth**：那份采集现场不是它的依赖了。
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")


def mmd_authored(name):
    """库内的真实 MMD 产物：**缺了就是红**（仓库不完整），不是 skip。"""
    path = os.path.join(AUTHORED, name)
    if not os.path.isfile(path):
        raise AssertionError(
            "库内的真实 MMD 产物不在：%s —— 它随仓库走（assets/mmd-authored/，票 48 入库、票 52 起"
            "消费者读这里，不再读 .dsh/ground/collect2/）。缺了 = 这棵树不完整 ⇒ **红**（不是 skip）。"
            % path)
    return path


MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MODEL_NO_TRACK = os.path.join(FIXTURES, "pendulum-tilt.pmx")
# 有相机轨：相机键在 0/15/30，而且**非默认**（distance=-40、fov=45、6 条插值曲线不全是默认值）
CAM_MOTION = os.path.join(FIXTURES, "camera-only.vmd")
# 无相机轨：一个相机键都没有（票 14 的 vmd_kind=model_motion 变体）
NO_CAM_MOTION = os.path.join(FIXTURES, "pendulum-tilt.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t34-session-camera")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
CLI_ENV = "MMDM_CLI_EXE"
BUILD = 'set MMDM_QT_ROOT=<Qt 安装根> && cmd //c "tools\\build.bat"'

TIMELINE_SCHEMA = "mmdm_gui.timeline.dump/1"
VIEWPORT_SCHEMA = "mmdm_gui.viewport.dump/1"
GIZMO_SCHEMA = "mmdm_gui.gizmo.dump/1"

# 会改变本票判定的环境变量：每个用例都**显式清掉**（不显式清环境时"本机绿"证明不了什么）。
INJECTIONS = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_EDIT_BYPASS", "MMDM_PICK_IGNORE_BOUNDS",
              "MMDM_PICK_NEAREST_BONE", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT",
              "MMDM_GIZMO_WIDGET_CORRUPT")

# 1280x800 ⇒ aspect = 1.6：`--viewport-size` 的默认与 `--camera-aspect` 的默认是同一个数
#（tests 把它显式写出来 —— 三条出口必须说同一个 aspect，比较才有意义）。
ASPECT_TEXT = "1.6"
# camera-only.vmd 的键在 0/15/30；下面这组帧里有两个是**键之间**（非默认贝塞尔曲线插出来的）。
CAM_FRAMES = [0, 5, 15, 22, 30]
# 票 14 的默认相机（nanoem document.c:549-556；**独立写出**，不是从实现里抄的）。
DEFAULT_CAMERA = {"look_at": [0.0, 10.0, 0.0], "angle": [0.0, 0.0, 0.0], "distance": -45.0,
                  "fov": 30.0, "perspective": True, "eye": [0.0, 10.0, -45.0]}


# ---------------------------------------------------------------- 定位与运行


def require_fixture(path):
    """仓库里**已提交**的 fixture：缺了就是环境坏了 ⇒ 红（不是 skip：它不该缺）。"""
    if not os.path.isfile(path):
        raise AssertionError("缺仓库内资产 %s（它在 git 里，缺了只能是这棵树坏了）" % path)
    return path


def resolve_cli_exe():
    """build/mmdm.exe（camera_dump 这个**独立**生产者的宿主）。缺 ⇒ skip；显式指空 ⇒ 红。"""
    explicit = os.environ.get(CLI_ENV)
    candidates = []
    if explicit:
        candidates.append((explicit, "$%s（显式指定）" % CLI_ENV, True))
    candidates.append((CLI, "<树根>/build/mmdm.exe（tools\\build.bat 的产物）", False))
    for path, note, was_explicit in candidates:
        if os.path.isfile(path):
            return path
        if was_explicit:
            raise AssertionError("$%s 显式指定了，但它不是一个文件：%s\n"
                                 "**显式指定却指空 = 红**（不是 skip）。补：%s" % (CLI_ENV, path, BUILD))
    raise unittest.SkipTest(
        "缺 %s（camera_dump 是本票的**独立**生产者：会话相机的矩阵要拿它对照，不许自证）。\n"
        "找过的候选（按查找顺序）：%s；补：%s"
        % (CLI, "; ".join("%s -> %s（不存在）" % (note, path) for path, note, _ in candidates), BUILD))


def run_gui(*argv, **kwargs):
    """跑一次 mmdm_gui：自己把 <Qt>/bin 前置到 PATH（否则被机器上另一份 Qt 遮蔽 ⇒ 假红），
    **显式清掉**所有注入环境变量，platform 默认 offscreen。"""
    timeout = kwargs.pop("timeout", 600)
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()          # 缺 exe / <Qt>/bin ⇒ SkipTest（带全部候选 + 取回命令）
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)                  # 显式清环境：不然"本机绿"证明不了什么
    if platform:
        env["QT_QPA_PLATFORM"] = platform
    else:
        env.pop("QT_QPA_PLATFORM", None)
    for name, value in extra.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def run_cli(*argv, **kwargs):
    """跑既有 CLI（**独立**生产者：camera_dump）。缺 ⇒ skip（它不是本票的产物）。"""
    timeout = kwargs.pop("timeout", 600)
    exe = resolve_cli_exe()
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    return subprocess.run([exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def load_json_text(text):
    """JSON -> Python，**整数也读成 float**（parse_int=float）。

    为什么必须这样：矩阵里的 **-0.0** 会被 json::number 印成 `-0`（%.9g 的合法输出），而 Python 的
    json 把 `-0` 解析成 int 的 0 —— **符号没了**。可是 float32 的 -0.0 与 +0.0 是**两个不同的位模式**
    （0x80000000 vs 0x00000000），票 34 的判据恰恰是"逐位相同"（矩阵指纹就是对这 128 个字节算的 sha256）。
    实测：camera-only.vmd 第 0 帧的 view[3] 就是 -0.0 —— 用默认解析时本文件的指纹重算会给出
    10813a69… 而实现给的是 2bcdd32b…（差的就是这一个符号位）。`parse_int=float` 让 `-0` 变成 -0.0。
    **所有**读 JSON 的地方都走这一个函数：两边的负零必须按同一个规则读，否则会出现假的"逐位不同"。
    """
    return json.loads(text, parse_int=float)


def read_json(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return load_json_text(handle.read())


def timeline_dump(name, *argv, **kwargs):
    """`--timeline-dump`（会话那半）：返回 (proc, json)。"""
    path = os.path.join(TMP, name)
    proc = run_gui("--timeline-dump", path, "--model", kwargs.pop("model", MODEL),
                   "--motion", kwargs.pop("motion", CAM_MOTION), *argv, env=kwargs.pop("env", None))
    return proc, read_json(path)


def viewport_dump(name, *argv, **kwargs):
    """`--viewport-dump`（视口那半）。"""
    path = os.path.join(TMP, name)
    proc = run_gui("--viewport-dump", path, "--model", kwargs.pop("model", MODEL),
                   "--viewport-size", "1280x800", *argv, env=kwargs.pop("env", None))
    return proc, read_json(path)


def gizmo_dump(name, ops, *argv, **kwargs):
    """`--gizmo-dump`（拾取那半）。"""
    path = os.path.join(TMP, name)
    argv2 = ["--gizmo-dump", path, "--model", kwargs.pop("model", MODEL),
             "--viewport-size", "1280x800"]
    for op in ops:
        argv2 += ["--gizmo-op", op]
    argv2 += list(argv)
    proc = run_gui(*argv2, env=kwargs.pop("env", None))
    return proc, read_json(path)


def camera_dump(name, motion, frames, aspect=ASPECT_TEXT):
    """独立生产者：`mmdm camera_dump --motion <vmd> --start 0 --end max --aspect <a>` ⇒ {帧: 行}。"""
    out = os.path.join(TMP, name)
    proc = run_cli("camera_dump", "--motion", motion, "--start", "0", "--end", str(max(frames)),
                   "--aspect", aspect, "--output", out)
    rows = {}
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    row = load_json_text(line)
                    rows[int(row["frame"])] = row
    return proc, rows


# ---------------------------------------------------------------- 独立重算（Python 自己一份）


def packed(values):
    return [struct.pack("<f", float(v)) for v in values]


def camera_fov(camera):
    """视口/时间轴的相机对象里是 fov（= camera_dump 的字段名），拾取那半是 fov_degrees
    （票 16 既有的形状，本票不去动它 —— 改别人的 JSON 字段名不在本期边界内）。"""
    return camera["fov"] if "fov" in camera else camera["fov_degrees"]


def camera_matrix_sha256(view, projection):
    """`session_camera_matrix_sha256()` 的**独立**重算：它印出来的两个矩阵的字节的 sha256。
    （指纹是"视口 == 拾取"的通货，所以它必须真的是那两个矩阵的 sha256 —— 不是自证，是可复算。）"""
    payload = b"".join(packed(view)) + b"".join(packed(projection))
    return hashlib.sha256(payload).hexdigest()


class CameraComparison(unittest.TestCase):
    """三条出口 vs camera_dump 的共用断言（矩阵**逐位**比 + 语义参数比）。"""

    def assert_same_matrix(self, mine, theirs, what, context):
        self.assertEqual(len(mine), 16, "%s 不是 16 个分量（%s）" % (what, context))
        self.assertEqual(len(theirs), 16, "%s 不是 16 个分量（%s）" % (what, context))
        for index, (left, right) in enumerate(zip(mine, theirs)):
            self.assertEqual(struct.pack("<f", float(left)), struct.pack("<f", float(right)),
                             "%s 的第 %d 个分量**不是逐位相同**：%r vs %r（%s）"
                             % (what, index, left, right, context))

    def assert_same_camera(self, mine, theirs, context):
        """mine = 会话相机（`camera` 那个对象），theirs = camera_dump 的一行。"""
        for key in ("frame", "distance", "fov", "perspective"):
            self.assertEqual(mine[key], theirs[key], "%s 的 %s 不同（%s）" % (context, key, key))
        for key in ("look_at", "angle", "eye"):
            self.assertEqual(packed(mine[key]), packed(theirs[key]),
                             "%s 的 %s 不是逐位相同：%r vs %r" % (context, key, mine[key], theirs[key]))
        self.assert_same_matrix(mine["view"], theirs["view"], "%s 的 view" % context, context)
        self.assert_same_matrix(mine["projection"], theirs["projection"], "%s 的 projection" % context, context)


# ---------------------------------------------------------------- ① 会话相机 == camera_dump


class SessionCameraMatchesCameraDump(CameraComparison):
    """① 会话（--timeline-dump）在若干帧上 == 既有 CLI 出口 camera_dump --aspect。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        require_fixture(CAM_MOTION)
        cls.proc, cls.data = timeline_dump("cam-dump.json", "--timeline-scrub",
                                           ",".join(str(f) for f in CAM_FRAMES),
                                           "--camera-aspect", ASPECT_TEXT)
        cls.cli_proc, cls.rows = camera_dump("cam-dump-ref.jsonl", CAM_MOTION, CAM_FRAMES)

    def test_dump_is_green_and_schema_is_pinned(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(self.data["schema"], TIMELINE_SCHEMA)
        self.assertEqual(self.data["camera_keyframes"], 3, "camera-only.vmd 有 3 个相机键")
        self.assertEqual(self.data["camera_track_source"], "motion(%s)" % CAM_MOTION)
        self.assertEqual(struct.pack("<f", self.data["camera_aspect"]),
                         struct.pack("<f", float(ASPECT_TEXT)))
        self.assertEqual([s["frame"] for s in self.data["requests"]], CAM_FRAMES)
        for sample in self.data["requests"]:
            self.assertIn("camera", sample, "请求里少了 camera")
            for key in ("source", "from_track", "frame", "look_at", "angle", "distance", "fov",
                        "perspective", "eye", "aspect", "view", "projection", "matrix_sha256"):
                self.assertIn(key, sample["camera"], "会话相机里少了 %s" % key)
            self.assertEqual(sample["camera"]["source"], "motion(%s)" % CAM_MOTION)
            self.assertTrue(sample["camera"]["from_track"], "有相机轨时 from_track 必须是 true")
            self.assertEqual(sample["camera"]["frame"], sample["frame"],
                             "会话相机的帧号必须就是被请求的那一帧")

    def test_camera_dump_is_green(self):
        self.assertEqual(self.cli_proc.returncode, 0, text_of(self.cli_proc))
        for frame in CAM_FRAMES:
            self.assertIn(frame, self.rows, "camera_dump 少了第 %d 帧" % frame)

    def test_every_frame_matches_the_camera_dump_export_path(self):
        for sample in self.data["requests"]:
            frame = sample["frame"]
            context = "第 %d 帧（--timeline-dump vs camera_dump --aspect %s）" % (frame, ASPECT_TEXT)
            print("[INFO] t34 frame=%d 会话相机 eye=%r distance=%r"
                  % (frame, sample["camera"]["eye"], sample["camera"]["distance"]))
            print("[INFO] t34 frame=%d 会话 view      =%r" % (frame, sample["camera"]["view"]))
            print("[INFO] t34 frame=%d camera_dump view=%r" % (frame, self.rows[frame]["view"]))
            self.assert_same_camera(sample["camera"], self.rows[frame], context)

    def test_the_printed_fingerprint_is_the_sha256_of_the_printed_matrices(self):
        for sample in self.data["requests"]:
            self.assertEqual(sample["camera"]["matrix_sha256"],
                             camera_matrix_sha256(sample["camera"]["view"], sample["camera"]["projection"]),
                             "第 %d 帧的相机矩阵指纹不是它自己印出来的那两个矩阵的 sha256"
                             % sample["frame"])


class RealMmdProductSessionCameraTest(CameraComparison):
    """① 的真实 MMD 产物那一条：`.dsh/ground/collect2/cam-authored.vmd`
    （5 个相机键、文件里是**乱序**的 0,15,7,26,30 —— 票 04 的同一条记账）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        # ★ 票 52：库内副本（assets/mmd-authored/）★ 缺了 ⇒ AssertionError ⇒ **红**（不是 skip）。
        cls.motion = mmd_authored("cam-authored.vmd")
        cls.frames = [0, 5, 15, 26, 30]
        cls.proc, cls.data = timeline_dump("cam-authored.json", "--timeline-scrub",
                                           ",".join(str(f) for f in cls.frames),
                                           "--camera-aspect", ASPECT_TEXT, motion=cls.motion)
        cls.cli_proc, cls.rows = camera_dump("cam-authored-ref.jsonl", cls.motion, cls.frames)

    def test_every_frame_matches_the_camera_dump_export_path(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(self.cli_proc.returncode, 0, text_of(self.cli_proc))
        for sample in self.data["requests"]:
            frame = sample["frame"]
            self.assert_same_camera(sample["camera"], self.rows[frame],
                                    "第 %d 帧（真实 MMD 产物 cam-authored.vmd）" % frame)

    def test_the_camera_actually_moves_between_those_frames(self):
        eyes = packed(self.data["requests"][0]["camera"]["eye"])
        self.assertTrue(any(packed(s["camera"]["eye"]) != eyes for s in self.data["requests"]),
                        "这份真实相机动作的 5 个帧上相机一动不动 ⇒ 那份对照是空转的")


class CameraAspectTest(CameraComparison):
    """① 的第三面：`--camera-aspect` 只进矩阵、不改语义参数（票 04 的硬边界）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        require_fixture(CAM_MOTION)
        cls.wide_proc, cls.wide = timeline_dump("aspect-wide.json", "--timeline-scrub", "15",
                                                "--camera-aspect", ASPECT_TEXT)
        cls.tall_proc, cls.tall = timeline_dump("aspect-tall.json", "--timeline-scrub", "15",
                                                "--camera-aspect", "0.75")
        cls.tall_ref, cls.tall_rows = camera_dump("aspect-tall-ref.jsonl", CAM_MOTION, [0, 15],
                                                  aspect="0.75")

    def test_the_aspect_reaches_the_projection_and_the_reference_path(self):
        self.assertEqual(self.wide_proc.returncode, 0, text_of(self.wide_proc))
        self.assertEqual(self.tall_proc.returncode, 0, text_of(self.tall_proc))
        wide = self.wide["requests"][0]["camera"]
        tall = self.tall["requests"][0]["camera"]
        self.assertEqual(packed(wide["eye"]), packed(tall["eye"]),
                         "换了 aspect，语义参数（eye）不许变（它只属于矩阵）")
        self.assertEqual(packed(wide["look_at"]), packed(tall["look_at"]))
        self.assertNotEqual(packed(wide["projection"]), packed(tall["projection"]),
                            "换了 aspect 投影矩阵必须跟着变 —— 否则这条参数没有承重")
        self.assert_same_matrix(tall["projection"], self.tall_rows[15]["projection"],
                                "aspect=0.75 时的 projection", "(--timeline-dump vs camera_dump)")

    def test_a_bad_aspect_is_refused_by_name(self):
        proc = run_gui("--timeline-dump", os.path.join(TMP, "bad-aspect.json"), "--model", MODEL,
                       "--motion", CAM_MOTION, "--camera-aspect", "0")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--camera-aspect", text_of(proc))
        self.assertIn("> 0", text_of(proc))


# ---------------------------------------------------------------- ② 无相机轨 ⇒ 默认相机


class DefaultCameraFallbackTest(CameraComparison):
    """② 一个相机键都没有 ⇒ 明确断言**退回默认相机**（并把默认值独立写出来对照）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL_NO_TRACK)
        require_fixture(NO_CAM_MOTION)
        # --end 3：pendulum-tilt.vmd 的骨键只在第 0 帧（动作的 max_frame = 0），而本用例要看
        # 「无相机轨时相机不跟着帧走」⇒ 显式把时间轴范围放到第 3 帧（票 15 的 --end 就是干这个的）。
        cls.proc, cls.data = timeline_dump("no-track.json", "--timeline-scrub", "0,3", "--end", "3",
                                           "--camera-aspect", ASPECT_TEXT, model=MODEL_NO_TRACK,
                                           motion=NO_CAM_MOTION)

    def test_the_session_says_there_is_no_camera_track(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(self.data["camera_keyframes"], 0)
        self.assertEqual(self.data["camera_track_source"], "",
                         "没有相机轨时 camera_track_source 必须是空串（它不是「默认相机」）")
        for sample in self.data["requests"]:
            self.assertEqual(sample["camera"]["source"], "vmd-key-defaults")
            self.assertFalse(sample["camera"]["from_track"])
        blob = text_of(self.proc)
        self.assertIn("一个相机键都没有", blob,
                      "退回默认相机这件事必须在日志里说出来（票 14 §13.7 的同一条记账）：\n%s" % blob)

    def test_the_fallback_is_exactly_the_vmd_key_defaults(self):
        for sample in self.data["requests"]:
            camera = sample["camera"]
            for key in ("look_at", "angle", "eye"):
                self.assertEqual(packed(camera[key]), packed(DEFAULT_CAMERA[key]),
                                 "第 %d 帧的默认相机 %s 不是票 14 的默认值：%r vs %r"
                                 % (sample["frame"], key, camera[key], DEFAULT_CAMERA[key]))
            for key in ("distance", "fov", "perspective"):
                self.assertEqual(camera[key], DEFAULT_CAMERA[key],
                                 "第 %d 帧的默认相机 %s 不是票 14 的默认值" % (sample["frame"], key))

    def test_without_a_track_the_camera_does_not_move_with_the_frame(self):
        """默认相机只跟帧号（frame 字段）走 —— 它的参数/矩阵与帧无关。"""
        first, second = self.data["requests"]
        self.assertNotEqual(first["camera"]["frame"], second["camera"]["frame"])
        self.assertEqual(packed(first["camera"]["view"]), packed(second["camera"]["view"]))
        self.assertEqual(packed(first["camera"]["projection"]), packed(second["camera"]["projection"]))
        self.assertEqual(first["camera"]["matrix_sha256"], second["camera"]["matrix_sha256"])


# ---------------------------------------------------------------- ③ 视口 == 拾取


class ViewportEqualsPickingTest(CameraComparison):
    """③ 视口（--viewport-dump）与拾取（--gizmo-dump）用的是**同一台**会话相机。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        require_fixture(CAM_MOTION)
        cls.vp_proc, cls.vp = viewport_dump("vp-track.json", "--motion", CAM_MOTION, "--frame", "15")
        cls.pick_proc, cls.pick = gizmo_dump("pick-track.json", ["pick:640,400"], "--motion",
                                             CAM_MOTION, "--frame", "15")
        cls.ref_proc, cls.rows = camera_dump("vp-pick-ref.jsonl", CAM_MOTION, [0, 15])

    def test_both_dumps_are_green(self):
        self.assertEqual(self.vp_proc.returncode, 0, text_of(self.vp_proc))
        self.assertEqual(self.pick_proc.returncode, 0, text_of(self.pick_proc))
        self.assertEqual(self.vp["schema"], VIEWPORT_SCHEMA)
        self.assertEqual(self.pick["schema"], GIZMO_SCHEMA)
        self.assertEqual(self.vp["camera_source"], "motion(%s)" % CAM_MOTION)
        self.assertEqual(self.pick["camera_source"], "motion(%s)" % CAM_MOTION)
        self.assertTrue(self.vp["camera_from_track"])
        self.assertTrue(self.pick["camera_from_track"])

    def test_viewport_and_picking_camera_matrices_are_bit_identical(self):
        print("[INFO] t34 视口 view = %r" % (self.vp["view"],))
        print("[INFO] t34 拾取 view = %r" % (self.pick["camera"]["view"],))
        self.assert_same_matrix(self.vp["view"], self.pick["camera"]["view"], "view",
                                "视口（--viewport-dump）vs 拾取（--gizmo-dump）")
        self.assert_same_matrix(self.vp["projection"], self.pick["camera"]["projection"], "projection",
                                "视口（--viewport-dump）vs 拾取（--gizmo-dump）")
        for key in ("distance", "perspective"):
            self.assertEqual(self.vp["camera"][key], self.pick["camera"][key], key)
        self.assertEqual(struct.pack("<f", camera_fov(self.vp["camera"])),
                         struct.pack("<f", camera_fov(self.pick["camera"])), "fov")
        for key in ("look_at", "angle", "eye"):
            self.assertEqual(packed(self.vp["camera"][key]), packed(self.pick["camera"][key]), key)

    def test_both_halves_agree_with_the_camera_dump_and_with_each_other(self):
        """两半都拿**同一个**独立生产者（camera_dump）对账 ⇒ 它们不可能是两台相机。"""
        row = self.rows[15]
        for label, camera in (("视口", self.vp["camera"]), ("拾取", self.pick["camera"])):
            for key in ("look_at", "angle", "eye"):
                self.assertEqual(packed(camera[key]), packed(row[key]), "%s 的 %s" % (label, key))
        self.assert_same_matrix(self.vp["projection"], row["projection"], "视口的 projection",
                                "vs camera_dump")
        self.assert_same_matrix(self.pick["camera"]["projection"], row["projection"],
                                "拾取的 projection", "vs camera_dump")
        self.assertEqual(self.vp["camera_matrix_sha256"], self.pick["camera_matrix_sha256"],
                         "视口与拾取报的相机矩阵指纹不同 ⇒ 它们不是同一台相机")
        self.assertEqual(self.vp["camera_matrix_sha256"],
                         camera_matrix_sha256(self.vp["view"], self.vp["projection"]))

    def test_picking_with_a_camera_track_is_not_the_default_camera(self):
        """★ 承重的一条 ★ 动作带相机轨时，拾取**不许**再用 viewport_default_camera。
        （这一条就是反证 a 的判据：把 gizmo 改回默认相机，它当场红。）"""
        row = self.rows[15]
        self.assertNotEqual(packed(self.pick["camera"]["eye"]), packed(DEFAULT_CAMERA["eye"]),
                            "拾取用了默认相机的 eye ⇒ 它没消费动作里的相机轨")
        self.assertNotEqual(self.pick["camera"]["distance"], DEFAULT_CAMERA["distance"],
                            "拾取用了默认相机的 distance（-45）⇒ 它没消费动作里的相机轨")
        self.assertEqual(self.pick["camera"]["distance"], row["distance"])


class ViewportEqualsPickingWithoutTrackTest(CameraComparison):
    """③ 的对照：**没有**相机轨时两半也要一致（都退回同一份默认相机）。"""

    def test_both_halves_fall_back_to_the_same_default_camera(self):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL_NO_TRACK)
        require_fixture(NO_CAM_MOTION)
        # 第 0 帧：pendulum-tilt.vmd 的 max_frame 就是 0（没有相机轨，本条只看两半的相机是否同一台）。
        vp_proc, vp = viewport_dump("vp-notrack.json", "--motion", NO_CAM_MOTION, "--frame", "0",
                                    model=MODEL_NO_TRACK)
        pick_proc, pick = gizmo_dump("pick-notrack.json", ["pick:640,400"], "--motion", NO_CAM_MOTION,
                                     "--frame", "0", model=MODEL_NO_TRACK)
        self.assertEqual(vp_proc.returncode, 0, text_of(vp_proc))
        self.assertEqual(pick_proc.returncode, 0, text_of(pick_proc))
        for label, data in (("视口", vp), ("拾取", pick)):
            self.assertEqual(data["camera_source"], "vmd-key-defaults", label)
            self.assertFalse(data["camera_from_track"], label)
        for key in ("look_at", "angle", "eye"):
            self.assertEqual(packed(vp["camera"][key]), packed(DEFAULT_CAMERA[key]), key)
            self.assertEqual(packed(vp["camera"][key]), packed(pick["camera"][key]), key)
        self.assert_same_matrix(vp["view"], pick["camera"]["view"], "view",
                                "无相机轨时：视口 vs 拾取")
        self.assertEqual(vp["camera_matrix_sha256"], pick["camera_matrix_sha256"])


# ---------------------------------------------------------------- ④ 相机跟着帧走


class CameraFollowsTheFrameTest(CameraComparison):
    """④ 擦到不同帧 ⇒ 相机不同，且各自 == camera_dump 在同一帧的输出。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        require_fixture(CAM_MOTION)
        cls.proc, cls.data = timeline_dump("frames-5-9.json", "--timeline-scrub", "5,9",
                                           "--camera-aspect", ASPECT_TEXT)
        cls.cli_proc, cls.rows = camera_dump("frames-5-9-ref.jsonl", CAM_MOTION, [0, 5, 9, 15])

    def test_scrubbing_moves_the_session_camera(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        five, nine = self.data["requests"]
        self.assertEqual([five["frame"], nine["frame"]], [5, 9])
        print("[INFO] t34 第 5 帧 view = %r" % (five["camera"]["view"],))
        print("[INFO] t34 第 9 帧 view = %r" % (nine["camera"]["view"],))
        self.assertNotEqual(packed(five["camera"]["view"]), packed(nine["camera"]["view"]),
                            "第 5 帧与第 9 帧的相机一模一样 ⇒ 会话相机没有跟着帧走")
        self.assertNotEqual(packed(five["camera"]["eye"]), packed(nine["camera"]["eye"]))
        self.assertNotEqual(five["camera"]["matrix_sha256"], nine["camera"]["matrix_sha256"])
        for sample in (five, nine):
            self.assert_same_camera(sample["camera"], self.rows[sample["frame"]],
                                    "第 %d 帧（擦洗）" % sample["frame"])

    def test_play_and_scrub_give_the_same_camera_at_every_frame(self):
        play_proc, play = timeline_dump("frames-play.json", "--timeline-play", "0-9",
                                        "--camera-aspect", ASPECT_TEXT)
        scrub_proc, scrub = timeline_dump("frames-scrub.json", "--timeline-scrub",
                                          ",".join(str(f) for f in range(10)),
                                          "--camera-aspect", ASPECT_TEXT)
        self.assertEqual(play_proc.returncode, 0, text_of(play_proc))
        self.assertEqual(scrub_proc.returncode, 0, text_of(scrub_proc))
        self.assertEqual([s["kind"] for s in play["requests"]], ["play"] * 10)
        for left, right in zip(play["requests"], scrub["requests"]):
            self.assertEqual(left["frame"], right["frame"])
            self.assertEqual(left["camera"]["source"], right["camera"]["source"])
            self.assertEqual(packed(left["camera"]["view"]), packed(right["camera"]["view"]),
                             "第 %d 帧：播放与擦洗的相机不同" % left["frame"])
            self.assertEqual(left["camera"]["matrix_sha256"], right["camera"]["matrix_sha256"])


# ---------------------------------------------------------------- ⑤ 不许存两份相机（缓存只是加速器）


class NoSecondCameraCopyTest(CameraComparison):
    """⑤ 会话相机不进帧缓存：关掉缓存逐位相同；缓存坏掉时相机照样是对的。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        require_fixture(CAM_MOTION)
        # 0,1,2 是**连续**帧：票 15 的注入（查询键 = 帧号 - 1）在第 1 帧起就会命中前一帧的条目
        #（这正是那条反证要看见的形态）；末位再来一次第 1 帧 ⇒ 正常路径上真有一次**缓存命中**
        #（没有命中，"关掉缓存逐位相同"这条对照就是空转）。
        cls.sequence = "0,1,2,1"
        cls.on_proc, cls.on = timeline_dump("cache-on.json", "--timeline-scrub", cls.sequence,
                                            "--camera-aspect", ASPECT_TEXT)
        cls.off_proc, cls.off = timeline_dump("cache-off.json", "--timeline-scrub", cls.sequence,
                                              "--no-frame-cache", "--camera-aspect", ASPECT_TEXT)
        cls.ref_proc, cls.rows = camera_dump("cache-ref.jsonl", CAM_MOTION, [0, 1, 2])

    def test_cache_off_is_bit_identical_for_the_camera_too(self):
        self.assertEqual(self.on_proc.returncode, 0, text_of(self.on_proc))
        self.assertEqual(self.off_proc.returncode, 0, text_of(self.off_proc))
        self.assertTrue(any(s["cache"] == "hit" for s in self.on["requests"]),
                        "这个序列里必须真有一次缓存命中，否则这条对照是空转：%r"
                        % [s["cache"] for s in self.on["requests"]])
        self.assertEqual([s["cache"] for s in self.off["requests"]], ["off"] * 4)
        self.assertEqual([s["frame"] for s in self.on["requests"]], [0, 1, 2, 1])
        self.assertEqual([s["cache"] for s in self.on["requests"]][-1], "hit",
                         "末尾那次重复的帧必须真的命中缓存：%r" % [s["cache"] for s in self.on["requests"]])
        for left, right in zip(self.on["requests"], self.off["requests"]):
            self.assertEqual(left["camera"]["source"], right["camera"]["source"])
            self.assertEqual(packed(left["camera"]["view"]), packed(right["camera"]["view"]),
                             "第 %d 帧：开缓存与关缓存的相机不同" % left["frame"])
            self.assertEqual(left["camera"]["matrix_sha256"], right["camera"]["matrix_sha256"])

    def test_the_camera_does_not_come_from_the_cache(self):
        """票 15 的反证③（缓存交回**前一帧**的数据）生效时，会话相机**仍然**属于被请求的那一帧
        —— 因为相机是按 (轨道, 帧号) 现算的，缓存条目里根本没有相机。"""
        proc, data = timeline_dump("cache-corrupt.json", "--timeline-scrub", self.sequence,
                                   "--camera-aspect", ASPECT_TEXT,
                                   env={"MMDM_TIMELINE_CACHE_CORRUPT": "off-by-one"})
        self.assertEqual(proc.returncode, 1, "票 15 的缓存守卫必须仍然红：%s" % text_of(proc))
        self.assertTrue(any(s["cache_mismatch"] for s in data["requests"]),
                        "注入没有生效（一条 cache_mismatch 都没有）⇒ 这条对照是空转")
        for sample in data["requests"]:
            self.assert_same_camera(sample["camera"], self.rows[sample["frame"]],
                                    "第 %d 帧（缓存被注入成前一帧时的会话相机）" % sample["frame"])
            self.assertIn("$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one", text_of(proc))

    def test_asking_the_same_frame_twice_gives_the_same_camera(self):
        """同一个帧号被问了两次（第二次走的是缓存）⇒ 相机逐位相同。"""
        first, second = self.on["requests"][1], self.on["requests"][3]
        self.assertEqual(first["frame"], second["frame"])
        self.assertEqual(second["cache"], "hit")
        self.assertEqual(packed(first["camera"]["view"]), packed(second["camera"]["view"]))
        self.assertEqual(packed(first["camera"]["projection"]), packed(second["camera"]["projection"]))
        self.assertEqual(first["camera"]["matrix_sha256"], second["camera"]["matrix_sha256"])


# ---------------------------------------------------------------- 票 13 的键位契约没被弄红


class ShellContractTest(unittest.TestCase):
    """本票动过 src/gui/**：票 13 的冒烟契约（objectName + 13 条）必须仍然绿。"""

    def test_smoke_test_still_reports_the_13_key_widgets(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=13/13", blob)
        self.assertIn("menus=File,Edit,View,Help", blob)


if __name__ == "__main__":
    unittest.main()
