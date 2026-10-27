#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是5 条英文句子断言（例如「got --op twice」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
第四刀（票 08）：删掉的四条是 —— 八种 handle 互不相同的元前提、入口 help 的参数表与算子文法（措辞与拼法）、一个旧拼法的旗标已不被接受（旧物已删）、以及 smoke 契约（test_60 留着同一条）。重新立 help 的条件：参数表变成机器消费的出口。
票 15a 削过：删了 4 句判词（两处 "correct verdict"、"is NOT the same result"、算子日志里的 "interactive entry"）；退出码、注入变量名、transform_sha256 与写回那一组格仍在判。重新立的条件：写回路径以一格写明它走的是哪个入口。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from ground_truth import require_miku  # noqa: E402
from not_judged import NotJudged  # noqa: E402
from api_json_support import entry_page_text, operator_page_text  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t16-selection")
MODEL = None
GUI = os.path.join(ROOT, "build", "mmdm_gui.exe")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
DUMP_SCHEMA = "mmdm_gui.gizmo.dump/2"

INJECTIONS = ("MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_EDIT_BYPASS",
              "MMDM_OPERATOR_SILENT_ANSWER", "MMDM_OPERATOR_ANSWER_FAULT")

PICK_PIXELS = [(640, 400), (640, 300), (640, 200), (640, 500), (600, 150),
               (100, 100), (1180, 700), (640, 780)]
MISS_PIXELS = [(100, 100), (1180, 700), (640, 780)]
#   每一串的按下像素是产品自己画出来的一个标记：腰パーツ親那个关节落在 (640, 343) 上（它的标记圆心就
#   在那里；它自己写下的"可被移动"位为真，所以平移这一门手势对它成立），于是这一串手势拾到的始终是同一根骨，
#   与手势的几何无关。
DRAGS = [
    "drag:translate_x:world:axis:0:640,343:700,300",
    "drag:translate_y:world:axis:0:640,343:640,400",
    "drag:translate_z:local:axis:0:640,343:700,370",
    "drag:translate_xy:world:plane:0:640,343:700,370",
    "drag:rotate_z:world:axis:0:640,343:700,300",
    "drag:rotate_view:world:view:0:640,343:660,370",
    "drag:translate_x:world:axis:10:640,343:704,300",
    "drag:translate_x:world:view:0:640,343:700,330",
]

DRAGS_AFTER_A_TRANSLATE = [
    "drag:translate_x:world:axis:0:640,343:700,300",
]


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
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
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def run_cli(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing (the picking needs the 'bone list' independent producer); add it with: mise run build" % CLI)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def gizmo_dump(name, ops, extra=(), env=None, viewport="1280x800"):
    path = os.path.join(TMP, name)
    if os.path.exists(path):
        os.remove(path)
    argv = ["gizmo_dump", "--output", path, "--model", MODEL, "--viewport-size", viewport]
    for op in ops:
        argv += ["--op", op]
    argv += list(extra)
    proc = run_cli(*argv, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def reasons_of(data):
    out = []
    for cell in ("error", "violation"):
        text = (data.get(cell) or "").strip()
        if text and text not in out:
            out.append(text)
    for result in data.get("results") or []:
        for cell in ("error", "violation"):
            text = (result.get(cell) or "").strip()
            if text and text not in out:
                out.append(text)
    return "\n".join(out)


def the_answer(proc, data, what):
    """答案读产品 --output 那份报告：stdout 只是抄写，而抄写可能整段没到，收掉进程与一次判定否在这头都是 rc=1 加两路零字节"""
    if data is not None:
        return proc.returncode, reasons_of(data)
    if proc.stdout or proc.stderr:
        raise AssertionError(
            "%s: this run printed an answer but wrote none of the report it names, so its answer cannot be"
            " read back (rc=%r): %s" % (what, proc.returncode, (proc.stdout + proc.stderr)[:400]))
    raise NotJudged(
        "%s: nothing of this run's answer arrived (rc=%r, stdout and stderr both empty), so there is no"
        " verdict to read here. The product writes its report before it prints anything, so an empty answer"
        " means the child was cut short, not that it judged anything"
        % (what, proc.returncode))


def sub(a, b): return [a[i] - b[i] for i in range(3)]
def add(a, b): return [a[i] + b[i] for i in range(3)]
def mul(a, s): return [x * s for x in a]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
def norm(a):
    n = math.sqrt(dot(a, a))
    return [x / n for x in a]


def rotate(quat, v):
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
    world = rigid_inverse(view)
    ndc_x = 2.0 * px / width - 1.0
    ndc_y = 1.0 - 2.0 * py / height
    p00, p11 = projection[0], projection[5]
    if projection[15] != 0.0:
        origin_cam, dir_cam = [ndc_x / p00, ndc_y / p11, 0.0], [0.0, 0.0, 1.0]
    else:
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


def close(a, b, tol=2e-4):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def decide(candidates, recomputed, drop_bounds=False):
    best = None
    for cand in candidates:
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


class PickTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.dump = gizmo_dump("pick.json", ["pick:%d,%d" % p for p in PICK_PIXELS])
        vp_path = os.path.join(TMP, "viewport.json")
        cls.vp_proc = run_cli("viewport_dump", "--output", vp_path, "--model", MODEL,
                              "--viewport-size", "1280x800", "--frame", "0")
        with open(vp_path, encoding="utf-8") as handle:
            cls.vp = json.load(handle)

    def test_ray_matches_an_independent_unprojection(self):
        view = self.vp["view"]
        projection = self.vp["projection"]
        worst_o = worst_d = 0.0
        for op in self.dump["results"]:
            origin, direction = ray_from_pixel(view, projection, 1280, 800, op["px"], op["py"])
            worst_o = max(worst_o, max(abs(origin[i] - op["ray"]["origin"][i]) for i in range(3)))
            worst_d = max(worst_d, max(abs(direction[i] - op["ray"]["direction"][i]) for i in range(3)))
        self.assertLess(worst_o, 1e-5, "the ray origin does not match the independent back-solve (worst deviation %g)" % worst_o)
        self.assertLess(worst_d, 1e-5, "the ray direction does not match the independent back-solve (worst deviation %g)" % worst_d)
        self.assertEqual(self.dump["camera"]["eye"], self.vp["camera"]["eye"])
        self.assertEqual(self.dump["camera"]["look_at"], self.vp["camera"]["look_at"])
        self.assertEqual(self.dump["camera_source"], "vmd-key-defaults")
        self.assertEqual(self.dump["camera_source"], self.vp["camera_source"])
        self.assertFalse(self.dump["camera_from_track"])
        self.assertEqual(self.dump["camera_matrix_sha256"], self.vp["camera_matrix_sha256"],
                         "the camera matrix digests reported by picking and by the viewport differ => they are not the same camera (ticket 34 item 3)")

    def test_ignore_marker_injection_is_caught_and_named(self):
        #   (640, 300) 在标记的圆里、但不在圆心上：把形状丢掉（只留圆心）就会从"命中"翻成"没命中"。
        proc, dump = gizmo_dump("pick-ignore-marker.json", ["pick:640,343"],
                                env={"MMDM_PICK_IGNORE_MARKER": "1"})
        code, named = the_answer(proc, dump, "the pick with $MMDM_PICK_IGNORE_MARKER=1")
        self.assertEqual(code, 1, named)
        self.assertIn("MMDM_PICK_IGNORE_MARKER", named,
                      "the injection was caught but the answer does not name that variable: " + named)

    def test_nearest_bone_injection_is_caught_and_named(self):
        #   (100, 100) 一个标记都不在：正确判法是"没命中"，而注入恒返回最近的那一根骨。
        proc, dump = gizmo_dump("pick-nearest-bone.json", ["pick:100,100"],
                                env={"MMDM_PICK_NEAREST_BONE": "1"})
        code, named = the_answer(proc, dump, "the pick with $MMDM_PICK_NEAREST_BONE=1")
        self.assertEqual(code, 1, named)
        self.assertIn("MMDM_PICK_NEAREST_BONE", named,
                      "the injection was caught but the answer does not name that variable: " + named)


class DragMathTest(unittest.TestCase):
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

    def view_projection(self, camera, dump):
        angle, distance = camera["angle"], camera["distance"]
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
            if not is_plane_handle:
                letter = handle.split("_")[1]
                axis = rotate(basis, {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1]}[letter])
            else:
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
            else:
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

    def test_snap_quantizes_the_delta(self):
        op = self.results()[6]
        drag = op["drag"]
        self.assertEqual(drag["snap"], 10.0)
        self.assertTrue(op["snapped"], "the snap=10 drag did not report snapped")
        delta = sub(op["transform"]["translate"], drag["start"]["translate"])
        world = rotate(drag["basis"], delta)
        self.assertLess(abs(abs(world[0]) % 10.0), 1e-3, "the displacement after the snap %.6g is not a whole multiple of 10" % world[0])

    def test_flip_axis_injection_is_caught_and_named(self):
        proc, dump = gizmo_dump("drag-flip.json", ["drag:translate_x:world:axis:0:640,343:700,300"],
                                env={"MMDM_GIZMO_FLIP_AXIS": "x"})
        code, combined = the_answer(proc, dump, "the drag with $MMDM_GIZMO_FLIP_AXIS=x")
        self.assertEqual(code, 1, combined)
        self.assertIn("MMDM_GIZMO_FLIP_AXIS", combined,
                      "the reversed axis was caught but the answer does not name the seam it was opened by: "
                      + combined)
        self.assertIn("expected", combined, "the reversed axis was caught but it did not write out actual vs expected")


def closest_axis_param(origin, direction, pivot, axis):
    w0 = sub(pivot, origin)
    a, b, c = dot(axis, axis), dot(axis, direction), dot(direction, direction)
    d, e = dot(axis, w0), dot(direction, w0)
    denom = a * c - b * b
    if abs(denom) < 1e-6 * a * c:
        raise AssertionError("the axis is parallel to the ray (the pixel the test script picked is a bad one)")
    return (b * e - c * d) / denom


def plane_hit(origin, direction, point, normal):
    denom = dot(normal, direction)
    if abs(denom) < 1e-6:
        raise AssertionError("the ray is parallel to the plane (the pixel the test script picked is a bad one)")
    t = dot(normal, sub(point, origin)) / denom
    if not t > 0.0:
        raise AssertionError("the intersection point is behind (the pixel the test script picked is a bad one)")
    return add(origin, mul(direction, t))


def a_picked_pivot():
    """那根骨的枢轴投影：这一串像素从产品自己的读数读出来（拾取与手柄都说它落在哪一像素上）。"""
    proc, dump = gizmo_dump("pivot.json", ["pick:640,343", "hit:rotate:640,343"])
    if dump is None or not dump["results"][-1]["ok"]:
        raise AssertionError("the pivot probe was refused:\n%s" % text_of(proc))
    pivot = dump["results"][-1]["handle_hit"]["pivot_screen"]
    return int(round(float(pivot[0]))), int(round(float(pivot[1])))


class HeadlessEqualsGuiTest(unittest.TestCase):
    #   物理骨不再可拾取（那条规则变了）：这串像素里的两根骨各由产品自己的枢轴投影给坐标。
    OPS = None

    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        px, py = a_picked_pivot()
        #   每两次拖拽之间丢掉候选姿态：按下去拾到的是"这一帧的标记"，而一条候选会把它们挪走，于是同一个
        #   像素在第二条手势里落到另一根骨上（那一根未必能平移）。
        cls.OPS = ["pick:640,343",
                   "drag:translate_x:world:axis:0:640,343:700,300",
                   "cancel",
                   "drag:rotate_z:world:axis:0:%d,%d:%d,%d" % (px, py, px + 100, py),
                   "cancel",
                   "drag:translate_xy:world:plane:5:%d,%d:%d,%d" % (px, py, px + 104, py + 74)]
        argv = ["gizmo_probe", "--model", MODEL]
        for op in cls.OPS:
            argv += ["--op", op]
        cls.proc = run_gui(*argv)
        cls.text = text_of(cls.proc)

    def test_third_party_dump_with_the_same_pixels_agrees(self):
        match = re.search(r"viewport=(\d+)x(\d+)", self.text)
        self.assertIsNotNone(match, "the probe did not report the viewport pixels")
        size = "%sx%s" % (match.group(1), match.group(2))
        proc, dump = gizmo_dump("gizmo-third.json", self.OPS, viewport=size)
        code, named = the_answer(proc, dump, "the third-party dump")
        self.assertEqual(code, 0, named)
        twin = parse_probe_ops(self.text, "twin")
        for index, op in enumerate(dump["results"]):
            if op["kind"] != "drag":
                continue
            self.assertEqual(op["transform_sha256"], twin[index]["sha"],
                             "op %d: the independent gizmo_dump and the digests disagree" % index)

    def test_widget_pixel_injection_is_caught_and_named(self):
        argv = ["gizmo_probe", "--model", MODEL]
        for op in self.OPS:
            argv += ["--op", op]
        proc = run_gui(*argv, env={"MMDM_GIZMO_WIDGET_CORRUPT": "off-by-one-pixel"})
        text = text_of(proc)
        self.assertEqual(proc.returncode, 1, text)
        self.assertIn("transform_sha256", text)


def keypose_after(the_ops, frame=0, name="drags"):
    """一次手势 = 拖 + 回车：先跑一遍拿到那一串像素拾到的骨头名，再把 keypose:<骨>:<帧> 接在它后面。"""
    first, first_dump = gizmo_dump(name + "-first.json", the_ops)
    if first_dump is None:
        raise AssertionError("the first run did not land in the JSON: %s" % text_of(first))
    bone = ""
    for op in first_dump["results"]:
        if op.get("bone_name"):
            bone = op["bone_name"]
            break
    if not bone:
        raise AssertionError("not one op of the first run picked a bone: %r" % (first_dump["results"],))
    return gizmo_dump(name + "-confirmed.json", list(the_ops) + ["keypose:%s:%d" % (bone, frame)])


class WriteBackSeamTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        #   第二串拖拽的按下像素从产品自己算出来的那根骨枢轴读回来：第一串把它挪走了，写死一个像素
        #   在标记拾取之后就跟不上（这正是这次拾取规则改动的射程）。
        first, first_dump = gizmo_dump("writeback-first.json", list(DRAGS_AFTER_A_TRANSLATE))
        if first_dump is None:
            raise AssertionError("the first drag did not land in the JSON: %s" % text_of(first))
        bone = first_dump["results"][0].get("bone", -1)
        probe, probe_dump = gizmo_dump("writeback-pixel.json", ["select:%d" % bone, "hit:translate:0,0"])
        if probe_dump is None or not probe_dump["results"][-1]["ok"]:
            raise AssertionError("the pivot probe was refused: %s" % text_of(probe))
        px, py = [int(round(value)) for value in probe_dump["results"][-1]["handle_hit"]["pivot_screen"]]
        cls.ops = list(DRAGS_AFTER_A_TRANSLATE) + [
            "cancel",
            "drag:translate_y:world:axis:0:%d,%d:%d,%d" % (px, py, px, py + 100)]
        cls.proc, cls.dump = keypose_after(cls.ops, name="writeback")
        cls.written = len(cls.ops)

    def test_write_back_goes_through_the_operator_and_lands(self):
        code, named = the_answer(self.proc, self.dump, "the write-back drags")
        self.assertEqual(code, 0, named)
        self.assertFalse(self.dump["edit_unchanged"],
                         "after the Return the read-only digest of the edit data did not change -- the edit did not land (either the operator never ran or it was refused)")
        self.assertNotEqual(self.dump["edit_before_sha256"], self.dump["edit_after_sha256"])
        for op in self.dump["results"][:self.written]:
            self.assertFalse(op["edit"]["attempted"],
                             "op %d is a release that reached the write-back seam: a release only ends the drag"
                             % op["index"])
            self.assertEqual(op["undo_depth"], 0, "op %d put something on the undo stack" % op["index"])
        touched = 0
        for op in self.dump["results"][self.written:]:
            edit = op["edit"]
            self.assertTrue(edit["attempted"], "op %d does not go through the write-back seam at all" % op["index"])
            self.assertEqual(edit["operator"], "motion_set_key", "the name of the operator that wrote back is not the pinned one")
            self.assertTrue(edit["operator_found"], "the operator is not in the registry (did the ticket 32 delivery not get in?)")
            self.assertFalse(edit["wrote_edit"] and not edit["operator_found"],
                             "the edit data changed but the operator never ran => the only write-back seam was bypassed")
            self.assertFalse(edit["bypassed"])
            self.assertEqual(edit["status"], "ok", "the write-back did not run to the end: " + edit["problem"])
            self.assertTrue(edit["ok"])
            self.assertTrue(edit["wrote_edit"])
            self.assertTrue(edit["changed"])
            self.assertGreater(edit["product_bytes"], 0, "the write-back succeeded but there are no product bytes")
            self.assertEqual(len(edit["product_sha256"]), 64, "the product bytes have no sha256")
            self.assertEqual(edit["product_error"], "")
            self.assertTrue(op["range_recomputed"])
            self.assertEqual(op["stale_max_frame_after"], "",
                             "after the session recompute the independent criterion still shouts stale => the recompute is wrong")
            touched += 1
        self.assertEqual(touched, 1, "the Return wrote %d time(s) in one gesture" % touched)

    def test_bypass_injection_is_caught_and_named(self):
        drag = DRAGS[:1]
        first, first_dump = gizmo_dump("writeback-bypass-first.json", drag)
        bone = (first_dump["results"][0].get("bone_name") or "") if first_dump else ""
        self.assertTrue(bone, "the drag picked no bone name: %s" % text_of(first))
        proc, dump = gizmo_dump("writeback-bypass.json", drag + ["keypose:%s:0" % bone],
                                env={"MMDM_EDIT_BYPASS": "direct-write"})
        code, combined = the_answer(proc, dump, "the drag with $MMDM_EDIT_BYPASS=direct-write")
        self.assertEqual(code, 1, combined)
        self.assertIn("MMDM_EDIT_BYPASS", combined)
        self.assertIn("BYPASS", combined)
        self.assertTrue(dump["violation"], "the dump does not record this violation")
        self.assertFalse(dump["results"][0]["edit"]["attempted"],
                         "the release of the drag reached the write-back seam")
        op = dump["results"][1]
        self.assertTrue(op["edit"]["bypassed"])
        self.assertTrue(op["edit"]["wrote_edit"])
        self.assertFalse(dump["edit_unchanged"], "the bypassing run did not even change the edit data (did the injection not take?)")


GIZMO_ENTRIES = ("gizmo_dump", "gizmo_probe", "gizmo_window")
OPERATOR = "gizmo_dump"
REPEAT_SAID = re.compile(r"repeat this parameter|give this parameter again")
GIZMO_OPS = ("pick:640,343", "select:3", "hit:translate:640,343",
             "drag:translate_x:world:axis:0:640,343:700,300",
             "grab:rotate:world:axis:0:723,489:723,589", "scrub:0",
             "keypose:\u652d\u70b9:0", "setkey:\u652d\u70b9:0:0,0,0:0,0,0,1", "delkey:\u652d\u70b9:0",
             "undo", "redo")
MOUSE_ONLY_ENTRIES = ("gizmo_probe", "gizmo_window")
DATA_PATH_OPS = ("scrub:0", "setkey:\u652d\u70b9:0:0,0,0:0,0,0,1", "delkey:\u652d\u70b9:0",
                 "keypose:\u652d\u70b9:0", "undo", "redo")
NO_SUCH_MODEL = "no-such-model.pmx"
SYNTAX_MARK = "(syntax: "
SYNTAX_TAIL = "); nothing was done"


def entry_help(name):
    proc = run_cli("--help", name) if name == OPERATOR else run_gui("--help", name)
    if name == OPERATOR:
        return proc, operator_page_text(proc, name)
    return proc, entry_page_text(proc, name)


def op_grammar_row(help_text):
    for line in help_text.split("\n"):
        if line.startswith("  --op "):
            return line
    raise AssertionError("the parameter table of the entry has no --op line: %s" % help_text[:1200])


def syntax_bytes():
    proc = run_cli("gizmo_dump", "--output", os.path.join(TMP, "grammar.json"),
                   "--model", NO_SUCH_MODEL, "--op", "no-such-op:1")
    if proc.returncode != 2:
        raise AssertionError("this command did not take the refusal path (rc=%d): %s" % (proc.returncode, text_of(proc)))
    blob = (proc.stderr or "") + (proc.stdout or "")
    start = blob.index(SYNTAX_MARK) + len(SYNTAX_MARK)
    stop = blob.index(SYNTAX_TAIL, start)
    return blob[start:stop]


def set_problems(wanted, got, what):
    problems = []
    if sorted(set(wanted) - set(got)):
        problems.append("%s: should be there and is not: %s" % (what, sorted(set(wanted) - set(got))))
    if sorted(set(got) - set(wanted)):
        problems.append("%s: extra: %s" % (what, sorted(set(got) - set(wanted))))
    return problems


class GizmoEntryHelpTest(unittest.TestCase):

    def test_the_syntax_bytes_come_from_one_definition(self):
        syntax = syntax_bytes()
        self.assertTrue(syntax.startswith("pick:") and "undo redo" in syntax,
                        "the stretch of grammar read out of the command output does not look like grammar: %r" % syntax[:200])
        for name in GIZMO_ENTRIES:
            with self.subTest(entry=name):
                _proc, text = entry_help(name)
                row = op_grammar_row(text)
                self.assertTrue(row.endswith(syntax),
                                "the --op line of %r does not end with the grammar bytes the command prints: %r"
                                % (name, row[-160:]))

    def test_a_second_hand_written_copy_of_the_syntax_is_red(self):
        syntax = syntax_bytes()
        _proc, text = entry_help("gizmo_dump")
        row = op_grammar_row(text)
        self.assertTrue(row.endswith(syntax),
                        "the control group (the help ends with exactly that byte string) is already red => this criterion has no discriminating power")
        drifted = row[:-len(syntax)] + syntax.replace("undo redo", "undo")
        self.assertNotEqual(drifted, row, "this replacement changed nothing => the counter-evidence spins on nothing")
        self.assertFalse(drifted.endswith(syntax),
                         "the tail of the help and the one the command surface prints are no longer verbatim identical, yet the same criterion is still green => it spins on nothing")


class GizmoEntryRefusalTest(unittest.TestCase):

    def bad_arguments_are_named_with_a_nonzero_code(self):
        proc = run_cli("gizmo_dump", "--output", os.path.join(TMP, "nomodel.json"), "--op", "pick:1,1")
        self.assertEqual(proc.returncode, 1, text_of(proc))
        self.assertIn("--model", text_of(proc))
        proc = run_cli("gizmo_dump", "--output", os.path.join(TMP, "noops.json"), "--model", MODEL or "x")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--op", text_of(proc))
        proc = run_cli("gizmo_dump", "--output", os.path.join(TMP, "badhandle.json"),
                       "--model", MODEL or "x", "--op", "drag:translate_w:world:axis:0:1,1:2,2")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("translate_w", text_of(proc))
        proc = run_cli("gizmo_dump", "--output", os.path.join(TMP, "baddrag.json"),
                       "--model", MODEL or "x", "--op", "drag:translate_x:world:axis")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("drag", text_of(proc))
        proc = run_cli("gizmo_dump", "--output", os.path.join(TMP, "unknown.json"),
                       "--model", MODEL or "x", "--gizmo-fps", "30")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--gizmo-fps", text_of(proc))
        self.assertEqual(proc.stdout, "", "a refusal means nothing happened: stdout must not carry half a screen of things")
        proc = run_gui("gizmo_probe", "--viewport-dump", os.path.join(TMP, "x.json"))
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--viewport-dump", text_of(proc))

    def test_bad_arguments_are_named_with_a_nonzero_code(self):
        self.bad_arguments_are_named_with_a_nonzero_code()
