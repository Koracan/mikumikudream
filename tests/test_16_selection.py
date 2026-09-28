#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 16（.scratch/gui-motion-editing/issues/16-selection-and-gizmos.md）：选择与骨骼操作器。

票面五条，本文件按**两半**验（理由写在 src/gui/selection.h / gizmo.h / gizmo_session.h 的文件头）：

  ① **拾取**（射线 ∩ 骨骼胶囊 / 包围盒）—— 无头出口 --gizmo-dump；本文件用 Python **独立重算**
     一遍射线（用票 14 的 --viewport-dump 给出的 view/projection 矩阵）与**判定规则**（射线-线段最近
     距离 / slab），逐条对账。命中与未命中都要有，而且**包围盒必须真的承重**（否则"忽略包围体"那条
     反证就是空转）。
  ② **拖拽数学**（平移 / 旋转手柄 × 轴系 × 约束模式）—— 同样独立重算：轴-射线最近点 / 平面交点 /
     平面夹角 / 左乘合成次序。
  ③ **无头 == GUI**（本票的头号验收）—— --gizmo-probe 把同一串 op 用**控件自己的**鼠标处理函数
     （mousePressEvent/Move/Release，同一批 virtual override）跑一遍，再跑一次无头孪生，
     两边逐位比指纹；本文件再拿一个独立的 --gizmo-dump（同一组像素）做第三方对照。
  ④ **写回只走算子**（ADR-0007）—— 唯一的写回点是 gui/edit_seam.h；本文件钉
     「编辑数据变了 ⇒ 只能是算子跑过」这条不变量，并用 $MMDM_EDIT_BYPASS=direct-write 把
     "绕过缝直接改数据"这条路**点亮**（必须红、必须点名）。票 32 的算子（motion_set_key）落地前，
     这条**没有**绿的证据 —— 见票面"阻塞"一节与本文件的 TestWriteBackSeam.test_... 的注释。
  ⑤ 不弄红别人的票：本文件最后一条跑一次 --smoke-test，确认票 13 的键位契约（13/13）没被本票动过。

反证（会失败的路，逐条都有用例）：
  * $MMDM_PICK_IGNORE_BOUNDS=1（判定里丢掉包围盒）⇒ rc=1 + 点名；
  * $MMDM_PICK_NEAREST_BONE=1（恒返回最近骨，连"没命中"也返回）⇒ rc=1 + 点名；
  * $MMDM_GIZMO_FLIP_AXIS=x（手柄轴取反）⇒ rc=1 + 点名；
  * $MMDM_GIZMO_IGNORE_CONSTRAINT=1（忽略约束模式）⇒ rc=1 + 点名；
  * $MMDM_GIZMO_WIDGET_CORRUPT=off-by-one-pixel（**只有控件这一路**像素偏一格）⇒ 无头 vs GUI 当场红；
  * $MMDM_EDIT_BYPASS=direct-write（绕过写回缝直接改 Motion）⇒ 对账用例红 + 点名。
源码级反证（先红 -> 还原 -> 绿，跑法与原始输出在票面与 docs/build/qt-gui.md §15.7）：见 docs。

跳过与红的分界（docs/agents/test-disciplines.md §2，与 tests/test_13_gui_shell.py **同一份定位实现**）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在（干净克隆 / 没装 Qt）⇒ **skip**，理由里给全部候选路径
    与取回命令；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * TDA ミク（.dsh/tda/miku.pmx）缺 ⇒ **红**（第三类资产：需要完整人物模型的用例没有 skip 这条路，
    唯一实现是 tests/ground_truth.py 的 require_miku()）。
"""
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# 两种入口都要能跑（直跑 / python -m unittest tests.test_16_selection）：自己补 sys.path。
# 写法照抄 tests/test_14_viewport.py 与 tests/test_15_timeline.py（同一个坑的同一个补法）。
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402 —— 朴导入必须在 sys.path 补好之后
from ground_truth import require_miku  # noqa: E402 —— 完整人物模型的唯一定位实现（缺了必须红）

TMP = os.path.join(ROOT, "build", "test-tmp", "t16-selection")
MODEL = None   # setUpClass 里由 require_miku() 定下来（缺 ⇒ 红，且带上全部候选与下载地址）
GUI = os.path.join(ROOT, "build", "mmdm_gui.exe")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
DUMP_SCHEMA = "mmdm_gui.gizmo.dump/1"

# 会改变本票判定的环境变量：每个用例都**显式清掉**（不显式清环境时"本机绿"证明不了什么）。
INJECTIONS = ("MMDM_PICK_IGNORE_BOUNDS", "MMDM_PICK_NEAREST_BONE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_EDIT_BYPASS")

# ---- 拾取用的像素（1280x800 的视口 + 票 14 的默认相机）----
PICK_PIXELS = [(640, 400), (640, 300), (640, 200), (640, 500), (600, 150),
               (100, 100), (1180, 700), (640, 780)]
MISS_PIXELS = [(100, 100), (1180, 700), (640, 780)]
# ---- 拖拽脚本（handle:space:constraint:snap:from:to）----
DRAGS = [
    "drag:translate_x:world:axis:0:600,150:700,150",
    "drag:translate_y:world:axis:0:600,150:600,250",
    "drag:translate_z:local:axis:0:600,150:700,220",
    "drag:translate_xy:world:plane:0:600,150:700,220",
    "drag:rotate_z:world:axis:0:600,150:700,150",
    "drag:rotate_view:world:view:0:600,150:660,220",
    "drag:translate_x:world:axis:10:600,150:704,150",
    "drag:translate_x:world:view:0:600,150:700,180",
]

# ★ 票 18（tech lead 裁决）之后：一串拖拽**接着跑**时用的脚本 ★
# 第 1 条拖拽现在只按拖拽量移动骨头（沿 x 拖 100 像素 ⇒ 世界只动 +3.00301218 的 x，不再多带静置偏移），
# 骨头因此整体右移 100 像素 —— 第 2 条若还按 (600,150)，那个像素下面已经没有骨了（实测命中 0 根）。
# 所以第 2 条的按压像素换成**第 1 条把骨挪到哪就从哪里按**：(740,161) = 那条骨拖完之后的世界位置投影
#（用 dump 的 camera 矩阵算的），像素增量保持 100 像素。**判据、容差一个都没动**。
DRAGS_AFTER_A_TRANSLATE = [
    "drag:translate_x:world:axis:0:600,150:700,150",
    "drag:translate_y:world:axis:0:740,161:740,261",
]


# ---------------------------------------------------------------- 环境与定位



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
    """跑既有 CLI（独立生产者：dump_bones）。缺 ⇒ skip（它不是本票的产物）。"""
    timeout = kwargs.pop("timeout", 600)
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("缺 %s（拾取要有'骨骼清单'这个独立生产者）；补：cmd //c \"tools\\build.bat\"" % CLI)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def gizmo_dump(name, ops, extra=(), env=None, viewport="1280x800"):
    path = os.path.join(TMP, name)
    argv = ["--gizmo-dump", path, "--model", MODEL, "--viewport-size", viewport]
    for op in ops:
        argv += ["--gizmo-op", op]
    argv += list(extra)
    proc = run_gui(*argv, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


# ---------------------------------------------------------------- 独立重算用的数学（Python 自己一份）

def sub(a, b): return [a[i] - b[i] for i in range(3)]
def add(a, b): return [a[i] + b[i] for i in range(3)]
def mul(a, s): return [x * s for x in a]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
def norm(a):
    n = math.sqrt(dot(a, a))
    return [x / n for x in a]


def rotate(quat, v):
    """四元数 (x,y,z,w) 旋转向量（与 eval/math.h 的 quat_rotate 同一条公式，独立写一遍）。"""
    x, y, z, w = quat
    q = [x, y, z]
    t = mul(cross(q, v), 2.0)
    return add(v, add(mul(t, w), cross(q, t)))


def conj(quat):
    return [-quat[0], -quat[1], -quat[2], quat[3]]


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz]


def quat_from_axis_angle(axis, angle):
    s = math.sin(angle / 2.0)
    return [axis[0] * s, axis[1] * s, axis[2] * s, math.cos(angle / 2.0)]


def rigid_inverse(m):
    """行主序 4x4 刚体变换的逆（列向量约定）：R^T + -R^T t。"""
    r = [[m[row * 4 + col] for col in range(3)] for row in range(3)]
    t = [m[3], m[7], m[11]]
    out = [0.0] * 16
    for row in range(3):
        for col in range(3):
            out[row * 4 + col] = r[col][row]
        out[row * 4 + 3] = -sum(r[col][row] * t[col] for col in range(3))
    out[15] = 1.0
    return out


def apply_point(m, p):
    return [sum(m[row * 4 + col] * p[col] for col in range(3)) + m[row * 4 + 3] for row in range(3)]


def apply_dir(m, v):
    return [sum(m[row * 4 + col] * v[col] for col in range(3)) for row in range(3)]


def ray_from_pixel(view, projection, width, height, px, py):
    """像素 -> 射线（独立重算：只用投影矩阵自己的项反解，与实现的那条反解互为对照）。"""
    world = rigid_inverse(view)
    ndc_x = 2.0 * px / width - 1.0
    ndc_y = 1.0 - 2.0 * py / height
    p00, p11 = projection[0], projection[5]
    if projection[15] != 0.0:      # 正交（w' = 1）
        origin_cam, dir_cam = [ndc_x / p00, ndc_y / p11, 0.0], [0.0, 0.0, 1.0]
    else:                          # 透视（w' = z）
        origin_cam, dir_cam = [0.0, 0.0, 0.0], [ndc_x / p00, ndc_y / p11, 1.0]
    return apply_point(world, origin_cam), norm(apply_dir(world, dir_cam))


def closest_ray_segment(origin, direction, a, b):
    d1, d2, w0 = direction, sub(b, a), sub(origin, a)
    a1, e1 = dot(d1, d1), dot(d2, d2)
    b1, c1, f1 = dot(d1, d2), dot(d1, w0), dot(d2, w0)
    denom = a1 * e1 - b1 * b1
    if e1 <= 1e-12:
        s, t = 0.0, -c1
    elif abs(denom) > 1e-12 * a1 * e1:
        t = (b1 * f1 - c1 * e1) / denom
        s = (a1 * f1 - b1 * c1) / denom
    else:
        s, t = 0.0, -c1
    if s < 0.0:
        s, t = 0.0, -c1 / a1
    elif s > 1.0:
        s, t = 1.0, (b1 - c1) / a1
    if t < 0.0:
        t = 0.0
        s = min(max((f1 / e1) if e1 > 1e-12 else 0.0, 0.0), 1.0)
    p, q = add(origin, mul(d1, t)), add(a, mul(d2, s))
    return t, math.sqrt(dot(sub(p, q), sub(p, q)))


def ray_aabb(origin, direction, mn, mx):
    t0, t1 = 0.0, 1e30
    for ax in range(3):
        if abs(direction[ax]) <= 1e-12:
            if origin[ax] < mn[ax] or origin[ax] > mx[ax]:
                return None
            continue
        ta = (mn[ax] - origin[ax]) / direction[ax]
        tb = (mx[ax] - origin[ax]) / direction[ax]
        if ta > tb:
            ta, tb = tb, ta
        t0, t1 = max(t0, ta), min(t1, tb)
        if t0 > t1:
            return None
    return t0


def close(a, b, tol=2e-4):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def recon_candidates(origin, direction, candidates):
    """按 dump 出来的几何独立重算每个候选的两条判据（返回 {bone: (t_bone, t_bounds)}）。"""
    out = {}
    for cand in candidates:
        t, dist = closest_ray_segment(origin, direction, cand["head"], cand["tail"])
        t_bone = t if dist <= cand["radius"] else None
        t_bounds = None
        if cand["bounds"] is not None:
            t_bounds = ray_aabb(origin, direction, cand["bounds"]["min"], cand["bounds"]["max"])
        out[cand["bone"]] = (t_bone, t_bounds)
    return out


def decide(candidates, recomputed, drop_bounds=False):
    """判定的独立重算：命中集合 = 两条判据的并集；胜者 = t 最小；t 相等 bone 优先、再按下标小。"""
    best = None
    for cand in candidates:                      # dump 里的顺序就是骨下标升序
        t_bone, t_bounds = recomputed[cand["bone"]]
        if drop_bounds:
            t_bounds = None
        if t_bone is None and t_bounds is None:
            continue
        if t_bone is not None and (t_bounds is None or t_bone <= t_bounds):
            t, source = t_bone, "bone"
        else:
            t, source = t_bounds, "bounds"
        if best is None or t < best["t"] or (t == best["t"] and best["source"] != "bone" and source == "bone"):
            best = {"t": t, "bone": cand["bone"], "name": cand["name"], "source": source}
    return best


def parse_probe_ops(text, who):
    """把探针输出里那一路的 op 行抽成 {index: {...}}（两路同形，只有前缀不同）。"""
    out = {}
    pattern = re.compile(r"gizmo probe %s\s+\| op (\d+) (\w+): (.*)$" % who)
    for line in text.splitlines():
        match = pattern.search(line)
        if not match:
            continue
        index, kind, body = int(match.group(1)), match.group(2), match.group(3)
        entry = {"kind": kind, "body": body, "ok": not line.startswith("[FAIL]")}
        sha = re.search(r"transform_sha256=([0-9a-f]{64})", body)
        entry["sha"] = sha.group(1) if sha else None
        bone = re.search(r"bone #(\d+) '([^']*)'", body)
        entry["bone"] = int(bone.group(1)) if bone else None
        entry["bone_name"] = bone.group(2) if bone else None
        out[index] = entry
    return out


# ---------------------------------------------------------------- ① 拾取

class PickTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()            # 缺 ⇒ 红（第三类资产没有 skip 这条路）
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.dump = gizmo_dump("pick.json", ["pick:%d,%d" % p for p in PICK_PIXELS])
        # 独立生产者：票 14 的 --viewport-dump（相机矩阵 + 语义参数），同一个模型、同一帧、同一尺寸。
        vp_path = os.path.join(TMP, "viewport.json")
        cls.vp_proc = run_gui("--viewport-dump", vp_path, "--model", MODEL,
                              "--viewport-size", "1280x800", "--frame", "0")
        with open(vp_path, encoding="utf-8") as handle:
            cls.vp = json.load(handle)

    def test_dump_is_green_and_schema_is_pinned(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        self.assertEqual(self.dump["schema"], DUMP_SCHEMA)
        self.assertEqual(self.dump["write_back_operator"], "motion_set_key")
        self.assertEqual(len(self.dump["results"]), len(PICK_PIXELS))
        self.assertEqual(self.dump["viewport"]["width"], 1280)
        self.assertEqual(self.dump["viewport"]["height"], 800)

    def test_ray_matches_an_independent_unprojection(self):
        """像素 -> 射线：用**票 14 的** view/projection 矩阵在 Python 里独立反解一遍，逐位对账。"""
        view = self.vp["view"]
        projection = self.vp["projection"]
        worst_o = worst_d = 0.0
        for op in self.dump["results"]:
            origin, direction = ray_from_pixel(view, projection, 1280, 800, op["px"], op["py"])
            worst_o = max(worst_o, max(abs(origin[i] - op["ray"]["origin"][i]) for i in range(3)))
            worst_d = max(worst_d, max(abs(direction[i] - op["ray"]["direction"][i]) for i in range(3)))
        self.assertLess(worst_o, 1e-5, "射线起点与独立反解不符（最大偏差 %g）" % worst_o)
        self.assertLess(worst_d, 1e-5, "射线方向与独立反解不符（最大偏差 %g）" % worst_d)
        # 相机也必须是同一份。票 34 起这一份是**会话相机**（gui/session_camera.h 的唯一实现）：
        # 有相机轨就取该帧、没有才退回默认相机；拾取与视口用的是**同一个函数**。
        # 本用例两路都没给 --motion ⇒ 两边都退回同一份默认相机，所以下面比的是「两半用的是同一台
        # 相机」，而**不是**「默认相机的数值」（票 14 的数值判据在 test_14 里，那里用的是带相机轨的
        # chain-hang.vmd）。票 34 之前这里比的确实是"默认相机"：pick 那半**不消费相机轨**
        # （票 16 的披露第 3 条），所以那时也只能比默认相机。
        self.assertEqual(self.dump["camera"]["eye"], self.vp["camera"]["eye"])
        self.assertEqual(self.dump["camera"]["look_at"], self.vp["camera"]["look_at"])
        # 相机**来源**也要一致（票 34 的字段）：没有相机轨时两边都必须说 "vmd-key-defaults"
        # —— 「没读到相机」不许被说成「读到了默认相机」（票 14 §13.7 的同一条记账）。
        self.assertEqual(self.dump["camera_source"], "vmd-key-defaults")
        self.assertEqual(self.dump["camera_source"], self.vp["camera_source"])
        self.assertFalse(self.dump["camera_from_track"])
        self.assertEqual(self.dump["camera_matrix_sha256"], self.vp["camera_matrix_sha256"],
                         "拾取与视口报的相机矩阵指纹不同 ⇒ 它们不是同一台相机（票 34 第 3 条）")

    def test_every_candidate_and_the_decision_match_an_independent_recomputation(self):
        """判定规则（两条判据的并集 + 最小 t + 平局规则）在 Python 里独立重算一遍。"""
        hits = misses = bounds_winners = 0
        for op in self.dump["results"]:
            origin, direction = op["ray"]["origin"], op["ray"]["direction"]
            recomputed = recon_candidates(origin, direction, op["candidates"])
            # ① 逐候选：两条判据的 t 都必须对得上（命中/未命中也要一致）
            for cand in op["candidates"]:
                t_bone, t_bounds = recomputed[cand["bone"]]
                self.assertEqual(cand["t_bone"] is None, t_bone is None,
                                 "骨 #%d '%s' 的胶囊判据命中与否不一致" % (cand["bone"], cand["name"]))
                self.assertEqual(cand["t_bounds"] is None, t_bounds is None,
                                 "骨 #%d '%s' 的包围盒判据命中与否不一致" % (cand["bone"], cand["name"]))
                if t_bone is not None:
                    self.assertTrue(close(cand["t_bone"], t_bone),
                                    "骨 #%d '%s' 的 t_bone：实现 %.9g vs 独立 %.9g"
                                    % (cand["bone"], cand["name"], cand["t_bone"], t_bone))
                if t_bounds is not None:
                    self.assertTrue(close(cand["t_bounds"], t_bounds),
                                    "骨 #%d '%s' 的 t_bounds：实现 %.9g vs 独立 %.9g"
                                    % (cand["bone"], cand["name"], cand["t_bounds"], t_bounds))
            # ② 判定（胜者 + 走的是哪个判据）也必须对得上
            mine = decide(op["candidates"], recomputed)
            if mine is None:
                self.assertFalse(op["picked"], "独立重算是未命中，实现却返回了骨 #%d" % op["bone"])
                misses += 1
            else:
                self.assertTrue(op["picked"], "独立重算是骨 #%d '%s'，实现却未命中"
                                % (mine["bone"], mine["name"]))
                self.assertEqual(op["bone"], mine["bone"], "胜者不同：实现 #%d vs 独立 #%d"
                                 % (op["bone"], mine["bone"]))
                self.assertEqual(op["source"], mine["source"], "走的判据不同：实现 %s vs 独立 %s"
                                 % (op["source"], mine["source"]))
                self.assertTrue(close(op["t"], mine["t"]), "t 不同：实现 %.9g vs 独立 %.9g" % (op["t"], mine["t"]))
                hits += 1
                if op["source"] == "bounds":
                    bounds_winners += 1
        self.assertGreaterEqual(hits, 3, "真资产上的命中用例太少（票面要求给命中/未命中各若干条）")
        self.assertGreaterEqual(misses, 3, "真资产上的未命中用例太少")
        self.assertGreaterEqual(bounds_winners, 1,
                                "没有任何一条是靠**包围盒**赢的 —— 那'忽略包围体必须红'就是空转")

    def test_bounds_criterion_is_load_bearing(self):
        """至少有一个像素：把包围盒判据拿掉，胜者/判据就变了（票面反证①的分量）。"""
        changed = 0
        for op in self.dump["results"]:
            origin, direction = op["ray"]["origin"], op["ray"]["direction"]
            recomputed = recon_candidates(origin, direction, op["candidates"])
            with_bounds = decide(op["candidates"], recomputed)
            without = decide(op["candidates"], recomputed, drop_bounds=True)
            if (with_bounds or {}) != (without or {}):
                key = lambda d: None if d is None else (d["bone"], d["source"])
                if key(with_bounds) != key(without):
                    changed += 1
        self.assertGreaterEqual(changed, 1,
                                "没有任何像素的判定依赖包围盒 ⇒ 这条判据没有承重（凑数的）")

    def test_only_pickable_bones_are_candidates(self):
        """候选集只含**可拾取**的骨（Bone::visible && user_handleable）—— 用 dump_bones 的骨总数做独立对照。"""
        output = os.path.join(TMP, "bones.jsonl")
        proc = run_cli("dump_bones", "--model", MODEL, "--start", "0", "--end", "0", "--output", output)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(output, encoding="utf-8") as handle:
            total = sum(1 for line in handle if line.strip())
        self.assertEqual(self.dump["results"][0]["candidate_count"], len(self.dump["results"][0]["candidates"]),
                         "candidate_count 与候选数组长度不一致")
        self.assertLess(self.dump["results"][0]["candidate_count"], total,
                        "候选数 == 骨总数：'操作不可 / 不表示'的骨没有被排除（%d 根）" % total)
        for op in self.dump["results"]:
            bones = [cand["bone"] for cand in op["candidates"]]
            self.assertEqual(bones, sorted(bones), "候选集不是按骨下标升序（平局规则依赖它）")
            if op["picked"]:
                self.assertIn(op["bone"], bones, "胜者不在候选集里")

    def test_ignore_bounds_injection_is_caught_and_named(self):
        proc, _ = gizmo_dump("pick-ignore-bounds.json", ["pick:640,300"],
                             env={"MMDM_PICK_IGNORE_BOUNDS": "1"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("MMDM_PICK_IGNORE_BOUNDS", proc.stdout + proc.stderr,
                      "注入被抓住了，但没有点名那个变量")
        self.assertIn("正确判定", proc.stdout + proc.stderr)

    def test_nearest_bone_injection_is_caught_on_a_miss_pixel(self):
        proc, _ = gizmo_dump("pick-nearest.json", ["pick:100,100"],
                             env={"MMDM_PICK_NEAREST_BONE": "1"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        combined = proc.stdout + proc.stderr
        self.assertIn("MMDM_PICK_NEAREST_BONE", combined)
        self.assertIn("未命中", combined, "这条注入要抓的正是'没命中却返回了一根骨'")


# ---------------------------------------------------------------- ② 拖拽数学

class DragMathTest(unittest.TestCase):
    """拖拽的数学：**每一条手柄各起一个新会话**。

    为什么不是"8 条 op 挤在一个会话里"（票 16 时是那样）：票 33 起拖拽**真的落地**了 ——
    release() 走算子把键写进会话那份动作，于是**会话是有状态的**：后一条 op 的 press 看到的是
    前一条编辑**之后**的姿态，"同一个像素还能不能拾取到骨"因此不再有保证。
    要按**同一条基线**（没被编辑过的动作）对账这 8 条手柄的数学，就让每条拖拽各起一个新会话。
    这不是放宽：断言的期望值、容差、逐条独立重算一个字都没改，改的只是"几条 op 共用一个会话"。

    （票 33 的"编辑可见"反过来说明这件事是真的：guizmo/编辑路径确实改了会话的姿态。）
    """

    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        cls.runs = []
        for index, spec in enumerate(DRAGS):
            proc, dump = gizmo_dump("drag-%d.json" % index, [spec])
            cls.runs.append((proc, dump, dump["results"][0] if dump else None))

    def results(self):
        return [result for _proc, _dump, result in self.runs]

    def test_translate_and_rotate_match_an_independent_recomputation(self):
        """每一条拖拽都用 Python 独立重算：轴-射线最近点 / 平面交点 / 平面夹角 / 左乘合成。"""
        for proc, dump, _result in self.runs:
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for proc, dump, op in self.runs:
            self.assertTrue(op["ok"], "op %d 失败：%s" % (op["index"], op["error"]))
            origin0, direction0 = op["ray"]["origin"], op["ray"]["direction"]
            # move 那一帧的射线：用**这一跑自己的**相机（dump 里的 camera）独立反解
            camera = dump["camera"]
            view_matrix, projection = self.view_projection(camera, dump)
            origin1, direction1 = ray_from_pixel(view_matrix, projection, dump["viewport"]["width"],
                                                dump["viewport"]["height"], op["px2"], op["py2"])
            same_as_op = max(abs(origin1[i] - origin0[i]) for i in range(3))
            self.assertLess(same_as_op, 1e-3, "op %d：两次像素的射线起点竟然不同" % op["index"])
            want = self.recompute(op, origin0, direction0, origin1, direction1)
            got = op["transform"]
            # 容差：**相对**的（|值| ~ 12 个单位时约 6e-4）。为什么不是"逐位相同"：
            # 实现里的中间量全是 float32，Python 这一份是 float64，而且两条路各自独立解了
            # "射线 ∩ 轴"这个求交 —— 实测最大相对偏差 2e-5（20 ppm），比 float32 的 eps 大两个量级
            # 是求交本身的敏感度（射线方向差 1e-7 会放大到 1e-4 量级的轴参数），不是口径不同。
            worst = max([abs(want["translate"][i] - got["translate"][i]) for i in range(3)] +
                        [abs(want["rotate"][i] - got["rotate"][i]) for i in range(4)])
            scale = max(1.0, max([abs(v) for v in got["translate"]] + [abs(v) for v in got["rotate"]]))
            self.assertLess(worst, 5e-5 * scale,
                            "op %d (%s/%s/%s) 的变换与独立重算不符（最大偏差 %g，允许 %g）：\n  实现 %s\n  独立 %s"
                            % (op["index"], op["handle"], op["space"], op["constraint"], worst,
                               5e-5 * scale, json.dumps(got, ensure_ascii=False),
                               json.dumps(want, ensure_ascii=False)))
            # 指纹的**自洽**：实现印出来的那份变换字节的 sha256 必须等于它印的指纹
            #（指纹是无头 vs GUI 的通货 —— 它必须真的是"印出来的那 7 个 float32"的 sha256，
            #  而不是从别处算的）。为什么会与"独立重算的值"逐位不同：Python 那一份是 float64，
            #  实现的中间量是 float32；两者在 float32 上落点相同就等价，但**不必**逐位相同，
            #  所以这条只钉"指纹 == 它自己印出来的字节"。
            payload = struct.pack("<7f", *got["translate"], *got["rotate"])
            self.assertEqual(hashlib.sha256(payload).hexdigest(), op["transform_sha256"],
                             "op %d 的 transform_sha256 不是它自己印出来的那份变换的 sha256" % op["index"])

    def view_projection(self, camera, dump):
        """从 dump 里的语义参数重算 view/projection：**独立**于实现（Python 自己一份）。"""
        angle, distance = camera["angle"], camera["distance"]
        # R = Rx*Ry*Rz（与 eval/camera.h 的 quat_from_euler_xyz 同一套构造，独立写一遍）
        def rx(t): return [1, 0, 0, 0, 0, math.cos(t), -math.sin(t), 0, 0, math.sin(t), math.cos(t), 0, 0, 0, 0, 1]
        def ry(t): return [math.cos(t), 0, math.sin(t), 0, 0, 1, 0, 0, -math.sin(t), 0, math.cos(t), 0, 0, 0, 0, 1]
        def rz(t): return [math.cos(t), -math.sin(t), 0, 0, math.sin(t), math.cos(t), 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
        def mm(a, b):
            out = [0.0] * 16
            for r in range(4):
                for c in range(4):
                    out[r * 4 + c] = sum(a[r * 4 + k] * b[k * 4 + c] for k in range(4))
            return out
        rotation = mm(mm(rx(angle[0]), ry(angle[1])), rz(angle[2]))
        world = list(rotation)
        world[3], world[7], world[11] = camera["eye"]
        view = rigid_inverse(world)
        fov = camera["fov_degrees"]
        aspect = dump["viewport"]["aspect"]
        f = 1.0 / math.tan(fov * math.pi / 360.0)
        near, far = 1.25, 500.0
        projection = [0.0] * 16
        projection[0] = f / aspect
        projection[5] = f
        projection[10] = far / (far - near)
        projection[11] = -(near * far) / (far - near)
        projection[14] = 1.0
        return view, projection

    def recompute(self, op, origin0, direction0, origin1, direction1):
        """把一条拖拽的数学独立重算一遍（与本票实现的定义逐条对应）。"""
        drag = op["drag"]
        pivot, basis = drag["pivot"], drag["basis"]
        handle, space, constraint, snap = op["handle"], op["space"], op["constraint"], drag["snap"]
        start = drag["start"]
        forward = drag["view_forward"]
        translate = list(start["translate"])
        rotation = list(start["rotate"])
        rotate_handle = handle.startswith("rotate")
        is_plane_handle = handle in ("translate_yz", "translate_zx", "translate_xy")
        if not rotate_handle:
            if not is_plane_handle:                      # 轴手柄：translate_x/y/z
                letter = handle.split("_")[1]
                axis = rotate(basis, {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1]}[letter])
            else:                                        # 面手柄：它的"轴"是法向
                plane = handle.split("_")[1]
                normal = {"yz": [1, 0, 0], "zx": [0, 1, 0], "xy": [0, 0, 1]}[plane]
                axis = rotate(basis, normal)
            if constraint == "axis":
                u0 = closest_axis_param(origin0, direction0, pivot, axis)
                u1 = closest_axis_param(origin1, direction1, pivot, axis)
                delta = u1 - u0
                if snap > 0.0:
                    delta = round(delta / snap) * snap
                world = mul(axis, delta)
            elif constraint == "plane":
                p0 = plane_hit(origin0, direction0, pivot, axis)
                p1 = plane_hit(origin1, direction1, pivot, axis)
                world = sub(p1, p0)
            else:                                   # view
                if is_plane_handle:
                    p0 = plane_hit(origin0, direction0, pivot, forward)
                    p1 = plane_hit(origin1, direction1, pivot, forward)
                    world = sub(p1, p0)
                else:
                    projected = sub(axis, mul(forward, dot(forward, axis)))
                    projected = norm(projected)
                    u0 = closest_axis_param(origin0, direction0, pivot, projected)
                    u1 = closest_axis_param(origin1, direction1, pivot, projected)
                    delta = u1 - u0
                    if snap > 0.0:
                        delta = round(delta / snap) * snap
                    world = mul(projected, delta)
            local = rotate(conj(basis), world)
            if snap > 0.0 and constraint != "axis":
                local = [round(v / snap) * snap for v in local]
            translate = add(translate, local)
        else:
            # 旋转手柄：rotate_view 与 constraint=view 都用**视线**当轴；否则用规范轴经 basis 旋转。
            axis = norm(forward) if (handle == "rotate_view" or constraint == "view") else \
                norm(rotate(basis, {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1]}[handle.split("_")[1]]))
            v0 = plane_hit(origin0, direction0, pivot, axis)
            v1 = plane_hit(origin1, direction1, pivot, axis)
            r0, r1 = sub(v0, pivot), sub(v1, pivot)
            angle = math.atan2(dot(axis, cross(r0, r1)), dot(r0, r1))
            if snap > 0.0:
                degrees = math.degrees(angle)
                angle = math.radians(round(degrees / snap) * snap)
            local_axis = rotate(conj(basis), axis)
            rotation = quat_mul(quat_from_axis_angle(local_axis, angle), rotation)
            length = math.sqrt(sum(v * v for v in rotation))
            rotation = [v / length for v in rotation]
        return {"translate": translate, "rotate": rotation}

    def test_axis_handle_moves_along_its_axis_only(self):
        """translate_x / world / axis：世界位移必须平行于 +X（把变换反解回世界再判）。"""
        op = self.results()[0]
        drag = op["drag"]
        delta = sub(op["transform"]["translate"], drag["start"]["translate"])
        world = rotate(drag["basis"], delta)          # 局部 -> 世界
        self.assertGreater(abs(world[0]), 1.0, "沿 x 拖了 100 像素，x 位移只有 %.6g" % world[0])
        self.assertLess(abs(world[1]), 1e-4, "x 手柄把 y 也动了：%.6g" % world[1])
        self.assertLess(abs(world[2]), 1e-4, "x 手柄把 z 也动了：%.6g" % world[2])
        # 而且方向要对（不是反的）：像素向右 -> +x
        self.assertGreater(world[0], 0.0, "拖到右边却往 -x 走 —— 手柄轴反了")

    def test_constraint_mode_changes_the_result(self):
        """同一个手柄 + 同一组像素，constraint=axis / view 必须给出**不同**的变换。"""
        axis_op = self.results()[0]
        view_op = self.results()[7]
        self.assertNotEqual(axis_op["transform_sha256"], view_op["transform_sha256"],
                            "constraint 换了结果没变 ⇒ 约束模式被忽略了")
        self.assertNotEqual(axis_op["transform"], view_op["transform"])

    def test_snap_quantizes_the_delta(self):
        op = self.results()[6]
        drag = op["drag"]
        self.assertEqual(drag["snap"], 10.0)
        self.assertTrue(op["snapped"], "snap=10 的拖拽没有报 snapped")
        delta = sub(op["transform"]["translate"], drag["start"]["translate"])
        world = rotate(drag["basis"], delta)
        self.assertLess(abs(abs(world[0]) % 10.0), 1e-3, "吸附后的位移 %.6g 不是 10 的整数倍" % world[0])

    def test_all_handle_kinds_produce_distinct_results(self):
        shas = [o["transform_sha256"] for o in self.results()]
        self.assertEqual(len(set(shas)), len(shas), "有两个 op 给出了同一个变换（手柄/约束没生效？）")

    def test_undefined_combinations_are_refused_by_name(self):
        proc, _ = gizmo_dump("drag-refuse.json", ["drag:translate_xy:world:axis:0:600,150:700,220"])
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("没有定义", proc.stdout + proc.stderr)
        proc, _ = gizmo_dump("drag-refuse2.json", ["drag:rotate_view:world:axis:0:600,150:700,220"])
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("rotate_view", proc.stdout + proc.stderr)

    def test_flip_axis_injection_is_caught_and_named(self):
        proc, _ = gizmo_dump("drag-flip.json", ["drag:translate_x:world:axis:0:600,150:700,150"],
                             env={"MMDM_GIZMO_FLIP_AXIS": "x"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        combined = proc.stdout + proc.stderr
        self.assertIn("MMDM_GIZMO_FLIP_AXIS", combined)
        self.assertIn("期望", combined, "轴反了被抓住了，但没把'实际 vs 期望'写出来")

    def test_ignore_constraint_injection_is_caught_and_named(self):
        proc, _ = gizmo_dump("drag-ignore-constraint.json",
                             ["drag:translate_x:world:view:0:600,150:700,180"],
                             env={"MMDM_GIZMO_IGNORE_CONSTRAINT": "1"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        combined = proc.stdout + proc.stderr
        self.assertIn("MMDM_GIZMO_IGNORE_CONSTRAINT", combined)
        self.assertIn("constraint", combined)


def closest_axis_param(origin, direction, pivot, axis):
    """轴 pivot+u*axis 上离射线最近的点（平行 ⇒ 抛错，与实现一样点名而不是猜）。"""
    w0 = sub(pivot, origin)
    a, b, c = dot(axis, axis), dot(axis, direction), dot(direction, direction)
    d, e = dot(axis, w0), dot(direction, w0)
    denom = a * c - b * b
    if abs(denom) < 1e-6 * a * c:
        raise AssertionError("轴与射线平行（测试脚本挑的像素不好）")
    return (b * e - c * d) / denom


def plane_hit(origin, direction, point, normal):
    denom = dot(normal, direction)
    if abs(denom) < 1e-6:
        raise AssertionError("射线与平面平行（测试脚本挑的像素不好）")
    t = dot(normal, sub(point, origin)) / denom
    if not t > 0.0:
        raise AssertionError("交点在背后（测试脚本挑的像素不好）")
    return add(origin, mul(direction, t))


# ---------------------------------------------------------------- ③ 无头 == GUI（头号验收）

class HeadlessEqualsGuiTest(unittest.TestCase):

    # ★ 票 18（tech lead 裁决：拖拽的平移换算进键空间）之后改过的**像素**，判据一个字没动 ★
    # 为什么动：第 1 条拖拽现在**只**按拖拽量移动骨头（沿 x 拖 100 像素 ⇒ 世界只动了 +3.00301218 的 x，
    # 不再多带一份静置偏移），于是骨头按 100 像素整体右移 —— 老的第 2、3 条按 (600,150) 时，
    # 那个像素下面**已经没有骨了**（实测 "候选 166 根、命中 0 根"）。
    # 新像素 (740,161) 是**第 1 条拖拽之后那根骨自己的世界位置投影回屏幕**的像素
    #（用 dump 的 camera 矩阵 + 骨头的新世界矩阵算出来的，实测 pick 命中的就是同一根骨 #19 '頭'）；
    # 第 3 条的像素增量保持原样（104,74）。
    OPS = ["pick:640,300",
           "drag:translate_x:world:axis:0:600,150:700,150",
           "drag:rotate_z:world:axis:0:740,161:840,161",
           "drag:translate_xy:world:plane:5:740,161:844,235"]

    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        argv = ["--gizmo-probe", "--model", MODEL]
        for op in cls.OPS:
            argv += ["--gizmo-op", op]
        cls.proc = run_gui(*argv)
        cls.text = text_of(cls.proc)

    def test_probe_reports_both_paths_and_they_are_bit_identical(self):
        self.assertEqual(self.proc.returncode, 0, self.text)
        self.assertIn("无头 == GUI", self.text)
        self.assertIn("same=true", self.text)
        widget = parse_probe_ops(self.text, "widget")
        twin = parse_probe_ops(self.text, "twin")
        self.assertEqual(sorted(widget), list(range(len(self.OPS))), "控件这一路的 op 不齐")
        self.assertEqual(sorted(twin), list(range(len(self.OPS))), "无头孪生的 op 不齐")
        for index in widget:
            self.assertEqual(widget[index]["kind"], twin[index]["kind"])
            if widget[index]["kind"] == "drag":
                self.assertIsNotNone(widget[index]["sha"], "op %d（拖拽）没有变换指纹" % index)
                self.assertEqual(widget[index]["sha"], twin[index]["sha"],
                                 "op %d 的 transform 指纹两路不同（无头 != GUI）" % index)
            else:
                self.assertIsNotNone(widget[index]["bone"], "op %d（拾取）没有报命中的骨" % index)
            self.assertEqual(widget[index]["bone"], twin[index]["bone"],
                             "op %d 的命中骨两路不同" % index)
        # 控件这一路真的喂过鼠标事件（不是"零事件也算相同"）
        events = re.search(r"控件这一路喂了 (\d+) 个鼠标事件", self.text)
        self.assertIsNotNone(events, "探针没有报它喂了多少个鼠标事件")
        self.assertGreaterEqual(int(events.group(1)), 2 * len(self.OPS) - 2)

    def test_third_party_dump_with_the_same_pixels_agrees(self):
        """第三方对照：同一个 --gizmo-dump（用探针报出来的视口像素）必须给出同一串指纹。"""
        match = re.search(r"viewport=(\d+)x(\d+)", self.text)
        self.assertIsNotNone(match, "探针没有报视口像素")
        size = "%sx%s" % (match.group(1), match.group(2))
        proc, dump = gizmo_dump("gizmo-third.json", self.OPS, viewport=size)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        twin = parse_probe_ops(self.text, "twin")
        for index, op in enumerate(dump["results"]):
            if op["kind"] != "drag":
                continue
            self.assertEqual(op["transform_sha256"], twin[index]["sha"],
                             "op %d：独立的 --gizmo-dump 与探针的指纹不一致" % index)

    def test_widget_pixel_injection_is_caught_and_named(self):
        """反证：**只有控件这一路**偏一个像素 ⇒ "无头 == GUI" 当场红、并点名哪一位不同。"""
        argv = ["--gizmo-probe", "--model", MODEL]
        for op in self.OPS:
            argv += ["--gizmo-op", op]
        proc = run_gui(*argv, env={"MMDM_GIZMO_WIDGET_CORRUPT": "off-by-one-pixel"})
        text = text_of(proc)
        self.assertEqual(proc.returncode, 1, text)
        self.assertIn("不是**同一个结果", text)
        self.assertIn("transform_sha256", text)


# ---------------------------------------------------------------- ④ 写回只走算子（票 33 起**成绿**）

class WriteBackSeamTest(unittest.TestCase):
    """票面第 4 条：拖拽的结果通过**算子**写回，不直接改数据。

    ★ 票 33 起**成绿** ★：票 32 交付了算子的 invoke 入口（InteractionContext +
    motion_set_key / motion_delete_key，两条入口共用 eval/motion_edit.h 的唯一核心），本簇从
    "阻塞"改成"成绿"。这一簇的改动只有第 4 条那批（算子名 + 现在真的写成功了）；
    其余断言一个字都没放宽。

    这一簇钉四件事：
      ① 写回**只**发生在唯一的缝里（gui/edit_seam.h），走的是**算子的交互入口**；
      ② 不变量：**编辑数据变了 ⇒ 只能是算子成功跑过**（变了却没跑成 = 有人绕过了缝 ⇒ 必须红）；
      ③ 真的改了：算子报 ok、编辑数据摘要变了、而且**产品字节**有 sha256（会话自己按
         eval/vmd_draft.h 的唯一编码器编的；"GUI 写回 == CLI 产物字节"那条**逐位对账**在
         tests/test_33_write_back.py 里由测试自己比两个 sha256）；
      ④ 反证：$MMDM_EDIT_BYPASS=direct-write 绕开算子直接改数据 ⇒ rc=1 + 点名。
    """

    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        # ★ 票 18 之后：两条拖拽接着跑 ⇒ 第 2 条的按压像素跟着第 1 条把骨挪到哪走（见那个常量的注释）★
        cls.proc, cls.dump = gizmo_dump("writeback.json", DRAGS_AFTER_A_TRANSLATE)

    def test_write_back_goes_through_the_operator_and_lands(self):
        """拖拽 -> 唯一的缝 -> 算子（invoke）-> 编辑数据真的变了、且产物字节有指纹。"""
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        # 编辑数据**真的变了**（票 16 时这里是 True：算子不存在，所以拒绝 = 什么都没做）。
        # 变了**不是**"绕过"的证据：下面逐条钉住"变的原因是算子成功跑过"。
        self.assertFalse(self.dump["edit_unchanged"],
                         "拖拽之后编辑数据的只读摘要没变 —— 编辑没落地（要么算子没跑，要么它被拒绝了）")
        self.assertNotEqual(self.dump["edit_before_sha256"], self.dump["edit_after_sha256"])
        for op in self.dump["results"]:
            edit = op["edit"]
            self.assertTrue(edit["attempted"], "op %d 根本没有走写回缝" % op["index"])
            self.assertEqual(edit["operator"], "motion_set_key", "写回的算子名不是钉死的那个")
            self.assertTrue(edit["operator_found"], "算子不在注册表里（票 32 的交付没进来？）")
            # ★ 不变量（票 33 起是「算子**成功跑过**」而不是「注册表里有」）★
            self.assertFalse(edit["wrote_edit"] and not edit["operator_found"],
                             "编辑数据变了、算子却没跑 ⇒ 绕过了唯一的写回缝")
            self.assertFalse(edit["bypassed"])
            # ① 算子真的接受并改了（invoke 入口成功）
            self.assertEqual(edit["status"], "ok", "写回没走到底：" + edit["problem"])
            self.assertTrue(edit["ok"])
            self.assertTrue(edit["wrote_edit"])
            self.assertTrue(edit["changed"])
            # ② "走的是算子"的**算子侧**字据：它自己把交互入口打进了日志（不是本缝自述的）
            self.assertIn("interactive entry", edit["log"],
                          "算子的日志里没有交互入口那一行 —— 这条缝可能走的是 execute（CLI 那条路）")
            # ③ 产品字节：会话按 eval/vmd_draft.h 的唯一编码器编出来的那份（逐位对账在 test_33）
            self.assertGreater(edit["product_bytes"], 0, "写回成功了却没有产物字节")
            self.assertEqual(len(edit["product_sha256"]), 64, "产品字节没有 sha256")
            self.assertEqual(edit["product_error"], "")
            # ④ max_frame 是派生量：编辑之后会话必须重算（票 33 的追加条目；细节在 test_33）
            self.assertTrue(op["range_recomputed"])
            self.assertEqual(op["stale_max_frame_after"], "",
                             "会话重算之后独立判据还在喊陈旧 ⇒ 重算没做对")

    def test_bypass_injection_is_caught_and_named(self):
        """反证：让 GUI 绕过算子**直接改数据** ⇒ 那条对账用例必须红（先红在这里、且点名）。"""
        proc, dump = gizmo_dump("writeback-bypass.json", DRAGS[:1], env={"MMDM_EDIT_BYPASS": "direct-write"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        combined = proc.stdout + proc.stderr
        self.assertIn("MMDM_EDIT_BYPASS", combined)
        self.assertIn("绕过", combined)
        self.assertIsNotNone(dump)
        self.assertTrue(dump["violation"], "dump 里没有记下这条违规")
        op = dump["results"][0]
        self.assertTrue(op["edit"]["bypassed"])
        self.assertTrue(op["edit"]["wrote_edit"])
        self.assertFalse(dump["edit_unchanged"], "绕过的那次竟然没改动编辑数据（注入没生效？）")


# ---------------------------------------------------------------- ⑤ 命令行契约与票 13 的护栏

class GizmoCliContractTest(unittest.TestCase):

    def test_help_lists_the_two_modes_and_the_op_grammar(self):
        proc = run_gui("--gizmo-dump", os.path.join(TMP, "never.json"), "--help")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        text = text_of(proc)
        self.assertIn("--gizmo-dump", text)
        self.assertIn("--gizmo-probe", text)
        self.assertIn("--gizmo-op", text)
        self.assertIn("translate_x", text)

    def test_bad_arguments_are_named_with_a_nonzero_code(self):
        # 没有 --model：跑不起来（rc=1），点名
        proc = run_gui("--gizmo-dump", os.path.join(TMP, "nomodel.json"), "--gizmo-op", "pick:1,1")
        self.assertEqual(proc.returncode, 1, text_of(proc))
        self.assertIn("--model", text_of(proc))
        # 一个 op 都没有：rc=2（参数没给全）
        proc = run_gui("--gizmo-dump", os.path.join(TMP, "noops.json"), "--model", MODEL or "x")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--gizmo-op", text_of(proc))
        # 认不出来的手柄
        proc = run_gui("--gizmo-dump", os.path.join(TMP, "badhandle.json"), "--model", MODEL or "x",
                       "--gizmo-op", "drag:translate_w:world:axis:0:1,1:2,2")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("translate_w", text_of(proc))
        # drag 的段数不对
        proc = run_gui("--gizmo-dump", os.path.join(TMP, "baddrag.json"), "--model", MODEL or "x",
                       "--gizmo-op", "drag:translate_x:world:axis")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("drag", text_of(proc))
        # 未知参数
        proc = run_gui("--gizmo-dump", os.path.join(TMP, "unknown.json"), "--model", MODEL or "x",
                       "--gizmo-fps", "30")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("未知参数", text_of(proc))
        # 与别的模式互斥
        proc = run_gui("--gizmo-probe", "--viewport-dump", os.path.join(TMP, "x.json"))
        self.assertEqual(proc.returncode, 1, text_of(proc))
        self.assertIn("--viewport-dump", text_of(proc))

    def test_smoke_test_contract_is_untouched(self):
        """票 13 的键位契约（13/13 + 四个菜单）没被本票动过 —— key_widgets() 一个字都没加。"""
        proc = run_gui("--smoke-test")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("key widgets=13/13", text)
        self.assertIn("menus=File,Edit,View,Help", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
