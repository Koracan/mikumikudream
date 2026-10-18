#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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
#   读一页帮助**先问它成形了没有**（唯一实现住在 tests/api_json_support.py）：短了一截的读数在那一步
#   具名抛出（这一格记「这一次判不了」），于是下面那些「帮助里少了某一串字节」说到的只可能是产品。
from api_json_support import entry_page_text, operator_page_text  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t16-selection")
MODEL = None
GUI = os.path.join(ROOT, "build", "mmdm_gui.exe")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
DUMP_SCHEMA = "mmdm_gui.gizmo.dump/1"

INJECTIONS = ("MMDM_PICK_IGNORE_BOUNDS", "MMDM_PICK_NEAREST_BONE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_EDIT_BYPASS",
              "MMDM_OPERATOR_SILENT_ANSWER", "MMDM_OPERATOR_ANSWER_FAULT")

PICK_PIXELS = [(640, 400), (640, 300), (640, 200), (640, 500), (600, 150),
               (100, 100), (1180, 700), (640, 780)]
MISS_PIXELS = [(100, 100), (1180, 700), (640, 780)]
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

DRAGS_AFTER_A_TRANSLATE = [
    "drag:translate_x:world:axis:0:600,150:700,150",
    "drag:translate_y:world:axis:0:740,161:740,261",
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
    #   这一跑**自己**那份答案的落点：跑之前那个名字上什么都不许有 —— 于是"跑完之后它在"这件事
    #   只能由这一跑写下来。上一趟留下的同名报告不许被当成这一次的答案（同一个理由：报告是判据
    #   读的那一份事实，它得能说清自己是谁写的）。
    if os.path.exists(path):
        os.remove(path)
    argv = ["gizmo_dump", "--output", path, "--model", MODEL, "--viewport-size", viewport]
    for op in ops:
        argv += ["--op", op]
    argv += list(extra)
    #   票 05：手柄那条读数是 mmdm.exe 的算子面（换的是启动器，不是判据）。
    proc = run_cli(*argv, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def reasons_of(data):
    """报告里**产品自己写下的理由**：顶层与每条 op 的 error / violation（去重、保序）。"""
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
    """这一次调用**产品自报的答案**：(退出码, 报告里的理由)。

    为什么读报告而不是 stdout + stderr（票 01）：产品把"这一跑判成了什么、为什么"写进它自己点名的
    那份报告（--output），stdout 只是同一件事的另一份抄写；而抄写是这一跑唯一会**整段没到**的那条
    通道。一份没送到的抄写与"产品什么都没说"在管子这一头逐格相同：子进程被收掉（内核给 1）与一次
    判定否（产品给 1）都是 rc=1、两路零字节（实测：0.06 s 时收掉同一颗 exe、同一条请求，得到
    rc=1、stdout 0 字符、stderr 0 字符、0.072 s）。把"没读到"当成"产品否了"就是那次负载红的来源。

    报告写在印答案之前，所以三格分得开：
      * 报告在        ⇒ 这一跑真的答了：理由从报告里读，退出码照旧是产品给的那个；
      * 报告不在、两路都空 ⇒ **这一趟没有答案**（NotJudged：既不是绿，也不是产品红）；
      * 报告不在、可是产品说了话 ⇒ 它的话没落地（答案不自洽）—— 那是产品红。
    """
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
        #   视口那一批字节的读数走命令行那个程序的算子面（票 06 起；它不链 Qt，不占窗口冷启）。
        cls.vp_proc = run_cli("viewport_dump", "--output", vp_path, "--model", MODEL,
                              "--viewport-size", "1280x800", "--frame", "0")
        with open(vp_path, encoding="utf-8") as handle:
            cls.vp = json.load(handle)

    def test_dump_is_green_and_schema_is_pinned(self):
        code, named = the_answer(self.proc, self.dump, "the pick dump")
        self.assertEqual(code, 0, named)
        self.assertEqual(self.dump["schema"], DUMP_SCHEMA)
        self.assertEqual(self.dump["write_back_operator"], "motion_set_key")
        self.assertEqual(len(self.dump["results"]), len(PICK_PIXELS))
        self.assertEqual(self.dump["viewport"]["width"], 1280)
        self.assertEqual(self.dump["viewport"]["height"], 800)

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

    def test_every_candidate_and_the_decision_match_an_independent_recomputation(self):
        hits = misses = bounds_winners = 0
        for op in self.dump["results"]:
            origin, direction = op["ray"]["origin"], op["ray"]["direction"]
            recomputed = recon_candidates(origin, direction, op["candidates"])
            for cand in op["candidates"]:
                t_bone, t_bounds = recomputed[cand["bone"]]
                self.assertEqual(cand["t_bone"] is None, t_bone is None,
                                 "bone #%d '%s': the capsule criterion and the hit verdict disagree" % (cand["bone"], cand["name"]))
                self.assertEqual(cand["t_bounds"] is None, t_bounds is None,
                                 "bone #%d '%s': the bounding box criterion and the hit verdict disagree" % (cand["bone"], cand["name"]))
                if t_bone is not None:
                    self.assertTrue(close(cand["t_bone"], t_bone),
                                    "bone #%d '%s': t_bone: the implementation gives %.9g, the independent back-solve %.9g"
                                    % (cand["bone"], cand["name"], cand["t_bone"], t_bone))
                if t_bounds is not None:
                    self.assertTrue(close(cand["t_bounds"], t_bounds),
                                    "bone #%d '%s': t_bounds: the implementation gives %.9g, the independent back-solve %.9g"
                                    % (cand["bone"], cand["name"], cand["t_bounds"], t_bounds))
            mine = decide(op["candidates"], recomputed)
            if mine is None:
                self.assertFalse(op["picked"], "the independent back-solve says no hit, the implementation returned bone #%d" % op["bone"])
                misses += 1
            else:
                self.assertTrue(op["picked"], "the independent back-solve says bone #%d '%s', the implementation says no hit"
                                % (mine["bone"], mine["name"]))
                self.assertEqual(op["bone"], mine["bone"], "the winner differs: the implementation #%d vs the independent #%d"
                                 % (op["bone"], mine["bone"]))
                self.assertEqual(op["source"], mine["source"], "a different criterion was taken: the implementation %s vs the independent %s"
                                 % (op["source"], mine["source"]))
                self.assertTrue(close(op["t"], mine["t"]), "t differs: the implementation %.9g vs the independent %.9g" % (op["t"], mine["t"]))
                hits += 1
                if op["source"] == "bounds":
                    bounds_winners += 1
        self.assertGreaterEqual(hits, 3, "too few hit cases on the real asset (the ticket asks for several hits and several misses)")
        self.assertGreaterEqual(misses, 3, "too few miss cases on the real asset")
        self.assertGreaterEqual(bounds_winners, 1,
                                "not one of them wins by **bounding box** -- so ignore-the-bounding-box-must-go-red is spinning on nothing")

    def test_bounds_criterion_is_load_bearing(self):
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
                                "no pixel decision depends on the bounding box => this criterion carries no weight (it is filler)")

    def test_only_pickable_bones_are_candidates(self):
        output = os.path.join(TMP, "bones.jsonl")
        proc = run_cli("dump_bones", "--model", MODEL, "--start", "0", "--end", "0", "--output", output)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(output, encoding="utf-8") as handle:
            total = sum(1 for line in handle if line.strip())
        self.assertEqual(self.dump["results"][0]["candidate_count"], len(self.dump["results"][0]["candidates"]),
                         "candidate_count disagrees with the length of the candidate array")
        self.assertLess(self.dump["results"][0]["candidate_count"], total,
                        "candidate count == bone count: the bones that are neither operable nor displayable were not "
                        "excluded (%d bones)" % total)
        for op in self.dump["results"]:
            bones = [cand["bone"] for cand in op["candidates"]]
            self.assertEqual(bones, sorted(bones), "the candidate set is not sorted by ascending bone index (the tie rule depends on it)")
            if op["picked"]:
                self.assertIn(op["bone"], bones, "the winner is not in the candidate set")

    def test_ignore_bounds_injection_is_caught_and_named(self):
        proc, dump = gizmo_dump("pick-ignore-bounds.json", ["pick:640,300"],
                                env={"MMDM_PICK_IGNORE_BOUNDS": "1"})
        code, named = the_answer(proc, dump, "the pick with $MMDM_PICK_IGNORE_BOUNDS=1")
        self.assertEqual(code, 1, named)
        self.assertIn("MMDM_PICK_IGNORE_BOUNDS", named,
                      "the injection was caught but the answer does not name that variable: " + named)
        self.assertIn("correct verdict", named)

    def test_nearest_bone_injection_is_caught_on_a_miss_pixel(self):
        proc, dump = gizmo_dump("pick-nearest.json", ["pick:100,100"],
                                env={"MMDM_PICK_NEAREST_BONE": "1"})
        code, combined = the_answer(proc, dump, "the pick on a miss pixel with $MMDM_PICK_NEAREST_BONE=1")
        self.assertEqual(code, 1, combined)
        self.assertIn("MMDM_PICK_NEAREST_BONE", combined)
        self.assertIn("miss", combined, "what this injection has to catch is a bone being returned on a miss")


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

    def test_translate_and_rotate_match_an_independent_recomputation(self):
        for proc, dump, _result in self.runs:
            code, named = the_answer(proc, dump, "a drag of the table")
            self.assertEqual(code, 0, named)
        for proc, dump, op in self.runs:
            self.assertTrue(op["ok"], "op %d failed: %s" % (op["index"], op["error"]))
            origin0, direction0 = op["ray"]["origin"], op["ray"]["direction"]
            camera = dump["camera"]
            view_matrix, projection = self.view_projection(camera, dump)
            origin1, direction1 = ray_from_pixel(view_matrix, projection, dump["viewport"]["width"],
                                                dump["viewport"]["height"], op["px2"], op["py2"])
            same_as_op = max(abs(origin1[i] - origin0[i]) for i in range(3))
            self.assertLess(same_as_op, 1e-3, "op %d: the ray origins of two pixels are different, which cannot be" % op["index"])
            want = self.recompute(op, origin0, direction0, origin1, direction1)
            got = op["transform"]
            worst = max([abs(want["translate"][i] - got["translate"][i]) for i in range(3)] +
                        [abs(want["rotate"][i] - got["rotate"][i]) for i in range(4)])
            scale = max(1.0, max([abs(v) for v in got["translate"]] + [abs(v) for v in got["rotate"]]))
            self.assertLess(worst, 5e-5 * scale,
                            "op %d (%s/%s/%s): the transform does not match the independent recomputation (worst "
                            "deviation %g, allowed %g): \n   implementation %s \n   independent %s"
                            % (op["index"], op["handle"], op["space"], op["constraint"], worst,
                               5e-5 * scale, json.dumps(got, ensure_ascii=False),
                               json.dumps(want, ensure_ascii=False)))
            payload = struct.pack("<7f", *got["translate"], *got["rotate"])
            self.assertEqual(hashlib.sha256(payload).hexdigest(), op["transform_sha256"],
                             "the transform_sha256 of op %d is not the sha256 of the transform it printed itself" % op["index"])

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

    def test_axis_handle_moves_along_its_axis_only(self):
        op = self.results()[0]
        drag = op["drag"]
        delta = sub(op["transform"]["translate"], drag["start"]["translate"])
        world = rotate(drag["basis"], delta)
        self.assertGreater(abs(world[0]), 1.0, "dragged 100 pixels along x, the x displacement is only %.6g" % world[0])
        self.assertLess(abs(world[1]), 1e-4, "the x handle moved y as well: %.6g" % world[1])
        self.assertLess(abs(world[2]), 1e-4, "the x handle moved z as well: %.6g" % world[2])
        self.assertGreater(world[0], 0.0, "dragging to the right went towards -x -- the gizmo axis is reversed")

    def test_constraint_mode_changes_the_result(self):
        axis_op = self.results()[0]
        view_op = self.results()[7]
        self.assertNotEqual(axis_op["transform_sha256"], view_op["transform_sha256"],
                            "changing the constraint did not change the result => the constraint mode is ignored")
        self.assertNotEqual(axis_op["transform"], view_op["transform"])

    def test_snap_quantizes_the_delta(self):
        op = self.results()[6]
        drag = op["drag"]
        self.assertEqual(drag["snap"], 10.0)
        self.assertTrue(op["snapped"], "the snap=10 drag did not report snapped")
        delta = sub(op["transform"]["translate"], drag["start"]["translate"])
        world = rotate(drag["basis"], delta)
        self.assertLess(abs(abs(world[0]) % 10.0), 1e-3, "the displacement after the snap %.6g is not a whole multiple of 10" % world[0])

    def test_all_handle_kinds_produce_distinct_results(self):
        shas = [o["transform_sha256"] for o in self.results()]
        self.assertEqual(len(set(shas)), len(shas), "two ops gave the same transform (did the gizmo/constraint take?)")

    def test_undefined_combinations_are_refused_by_name(self):
        proc, dump = gizmo_dump("drag-refuse.json", ["drag:translate_xy:world:axis:0:600,150:700,220"])
        code, named = the_answer(proc, dump, "the plane handle under constraint=axis")
        self.assertEqual(code, 1, named)
        self.assertIn("is undefined", named)
        proc, dump = gizmo_dump("drag-refuse2.json", ["drag:rotate_view:world:axis:0:600,150:700,220"])
        code, named = the_answer(proc, dump, "rotate_view under constraint=axis")
        self.assertEqual(code, 1, named)
        self.assertIn("rotate_view", named)

    def test_flip_axis_injection_is_caught_and_named(self):
        proc, dump = gizmo_dump("drag-flip.json", ["drag:translate_x:world:axis:0:600,150:700,150"],
                                env={"MMDM_GIZMO_FLIP_AXIS": "x"})
        code, combined = the_answer(proc, dump, "the drag with $MMDM_GIZMO_FLIP_AXIS=x")
        self.assertEqual(code, 1, combined)
        self.assertIn("MMDM_GIZMO_FLIP_AXIS", combined,
                      "the reversed axis was caught but the answer does not name the seam it was opened by: "
                      + combined)
        self.assertIn("expected", combined, "the reversed axis was caught but it did not write out actual vs expected")

    def test_ignore_constraint_injection_is_caught_and_named(self):
        proc, dump = gizmo_dump("drag-ignore-constraint.json",
                                ["drag:translate_x:world:view:0:600,150:700,180"],
                                env={"MMDM_GIZMO_IGNORE_CONSTRAINT": "1"})
        code, combined = the_answer(proc, dump, "the drag with $MMDM_GIZMO_IGNORE_CONSTRAINT=1")
        self.assertEqual(code, 1, combined)
        self.assertIn("MMDM_GIZMO_IGNORE_CONSTRAINT", combined,
                      "the ignored constraint was caught but the answer does not name the seam it was opened"
                      " by: " + combined)
        self.assertIn("constraint", combined)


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


class HeadlessEqualsGuiTest(unittest.TestCase):
    OPS = ["pick:640,300",
           "drag:translate_x:world:axis:0:600,150:700,150",
           "drag:rotate_z:world:axis:0:740,161:840,161",
           "drag:translate_xy:world:plane:5:740,161:844,235"]

    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        argv = ["gizmo_probe", "--model", MODEL]
        for op in cls.OPS:
            argv += ["--op", op]
        cls.proc = run_gui(*argv)
        cls.text = text_of(cls.proc)

    def test_probe_reports_both_paths_and_they_are_bit_identical(self):
        self.assertEqual(self.proc.returncode, 0, self.text)
        self.assertIn("headless == GUI", self.text)
        self.assertIn("same=true", self.text)
        widget = parse_probe_ops(self.text, "widget")
        twin = parse_probe_ops(self.text, "twin")
        self.assertEqual(sorted(widget), list(range(len(self.OPS))), "the ops of the widget path are not complete")
        self.assertEqual(sorted(twin), list(range(len(self.OPS))), "the ops of the headless twin are not complete")
        for index in widget:
            self.assertEqual(widget[index]["kind"], twin[index]["kind"])
            if widget[index]["kind"] == "drag":
                self.assertIsNotNone(widget[index]["sha"], "op %d (the drag) reports no transform digest" % index)
                self.assertEqual(widget[index]["sha"], twin[index]["sha"],
                                 "the transform digest of op %d differs between the two paths (headless != GUI)" % index)
            else:
                self.assertIsNotNone(widget[index]["bone"], "op %d (the pick) does not report the bone it hit" % index)
            self.assertEqual(widget[index]["bone"], twin[index]["bone"],
                             "the hit bone of op %d differs between the two paths" % index)
        events = re.search(r"the widget path was fed (\d+) mouse events", self.text)
        self.assertIsNotNone(events, "the probe did not report how many mouse events it fed")
        self.assertGreaterEqual(int(events.group(1)), 2 * len(self.OPS) - 2)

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
        self.assertIn("is NOT the same result", text)
        self.assertIn("transform_sha256", text)


class WriteBackSeamTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.dump = gizmo_dump("writeback.json", DRAGS_AFTER_A_TRANSLATE)

    def test_write_back_goes_through_the_operator_and_lands(self):
        code, named = the_answer(self.proc, self.dump, "the write-back drags")
        self.assertEqual(code, 0, named)
        self.assertFalse(self.dump["edit_unchanged"],
                         "after the drag the read-only digest of the edit data did not change -- the edit did not land (either the operator never ran or it was refused)")
        self.assertNotEqual(self.dump["edit_before_sha256"], self.dump["edit_after_sha256"])
        for op in self.dump["results"]:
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
            self.assertIn("interactive entry", edit["log"],
                          "the operator log has no interactive-entry line -- this seam may go through execute (the CLI path)")
            self.assertGreater(edit["product_bytes"], 0, "the write-back succeeded but there are no product bytes")
            self.assertEqual(len(edit["product_sha256"]), 64, "the product bytes have no sha256")
            self.assertEqual(edit["product_error"], "")
            self.assertTrue(op["range_recomputed"])
            self.assertEqual(op["stale_max_frame_after"], "",
                             "after the session recompute the independent criterion still shouts stale => the recompute is wrong")

    def test_bypass_injection_is_caught_and_named(self):
        proc, dump = gizmo_dump("writeback-bypass.json", DRAGS[:1], env={"MMDM_EDIT_BYPASS": "direct-write"})
        code, combined = the_answer(proc, dump, "the drag with $MMDM_EDIT_BYPASS=direct-write")
        self.assertEqual(code, 1, combined)
        self.assertIn("MMDM_EDIT_BYPASS", combined)
        self.assertIn("BYPASS", combined)
        self.assertTrue(dump["violation"], "the dump does not record this violation")
        op = dump["results"][0]
        self.assertTrue(op["edit"]["bypassed"])
        self.assertTrue(op["edit"]["wrote_edit"])
        self.assertFalse(dump["edit_unchanged"], "the bypassing run did not even change the edit data (did the injection not take?)")


#   这一族的三个形态：数据路径那条**读数**是命令行那个程序的内部算子（算子面），另外两条是窗口这个
#   程序的入口。下面的臂按名字点它们，启动器由 OPERATOR 决定（哪个名字走命令行那个程序）。
GIZMO_ENTRIES = ("gizmo_dump", "gizmo_probe", "gizmo_window")
OPERATOR = "gizmo_dump"   # 这三个名字里唯一一个是算子的那一个（其余两条是入口）
#   两个面各自那句话怎么说"这一条可以给多次"：这一条判的是那句话**在不在**（"它真的能重复"由下面
#   那条按行为判的臂钉着），不是哪一种写法。
REPEAT_SAID = re.compile(r"repeat this parameter|give this parameter again")
#   这一族认的那些操作器。每一对都是「喂一条 -> 真的过了解析期 / 被点名拒绝」，
#   不是读帮助里那句话。
GIZMO_OPS = ("pick:640,300", "select:3", "hit:translate:640,300",
             "drag:translate_x:world:axis:0:600,150:700,150",
             "grab:rotate:world:axis:0:723,489:723,589", "scrub:0",
             "keypose:\u652d\u70b9:0", "setkey:\u652d\u70b9:0:0,0,0:0,0,0,1", "delkey:\u652d\u70b9:0",
             "undo", "redo")
#   探针与真窗口不接的那几个（会话级、没有鼠标那一路）。给它们一条必须是点名拒绝。
MOUSE_ONLY_ENTRIES = ("gizmo_probe", "gizmo_window")
DATA_PATH_OPS = ("scrub:0", "setkey:\u652d\u70b9:0:0,0,0:0,0,0,1", "delkey:\u652d\u70b9:0",
                 "keypose:\u652d\u70b9:0", "undo", "redo")
#   故意不存在的模型：把「解析器认下了」与「会话开不起来」这两条臂分开。
NO_SUCH_MODEL = "no-such-model.pmx"
SYNTAX_MARK = "(syntax: "
SYNTAX_TAIL = "); nothing was done"


def entry_help(name):
    """那个形态自己的参数表：算子面走命令行那个程序，入口走窗口那个程序（两段帮助都是真跑出来的）。

    读数交给判据之前先问**这一页自己**成形了没有：短了一截的读数在这一步具名抛出一条
    NotJudged，于是本模块那些「帮助里少了某一串字节」说到的只可能是产品。
    """
    proc = run_cli("--help", name) if name == OPERATOR else run_gui("--help", name)
    if name == OPERATOR:
        return proc, operator_page_text(proc, name)
    return proc, entry_page_text(proc, name)


def op_grammar_row(help_text):
    """--op 那一行的帮助句（声明表渲染的那一份，不是第二份手抄）。"""
    for line in help_text.split("\n"):
        if line.startswith("  --op "):
            return line
    raise AssertionError("the parameter table of the entry has no --op line: %s" % help_text[:1200])


def syntax_bytes():
    """手柄操作器语法的**唯一一份**文本，就取命令自己打出来的那一串字节：
    认不出一条 op 时的点名里印的那一段。判据从输出里读它，而不是从源码里抄它。"""
    proc = run_cli("gizmo_dump", "--output", os.path.join(TMP, "grammar.json"),
                   "--model", NO_SUCH_MODEL, "--op", "no-such-op:1")
    if proc.returncode != 2:
        raise AssertionError("this command did not take the refusal path (rc=%d): %s" % (proc.returncode, text_of(proc)))
    blob = (proc.stderr or "") + (proc.stdout or "")
    start = blob.index(SYNTAX_MARK) + len(SYNTAX_MARK)
    stop = blob.index(SYNTAX_TAIL, start)
    return blob[start:stop]


def op_token(op):
    """一个操作器在语法文本里出现的样子：带参的那种是 name:，undo/redo 那样的是裸名字。"""
    return op if ":" not in op else op.split(":")[0] + ":"


def set_problems(wanted, got, what):
    """双向：多出来的与少掉的都点名（判集合，不判顺序也不判措辞）。"""
    problems = []
    if sorted(set(wanted) - set(got)):
        problems.append("%s: should be there and is not: %s" % (what, sorted(set(wanted) - set(got))))
    if sorted(set(got) - set(wanted)):
        problems.append("%s: extra: %s" % (what, sorted(set(got) - set(wanted))))
    return problems


class GizmoEntryHelpTest(unittest.TestCase):
    """三个入口各自的参数表 + 操作器语法：集合与字节都判。"""

    def test_each_entry_renders_its_own_parameter_table_and_the_op_grammar(self):
        for name in GIZMO_ENTRIES:
            with self.subTest(entry=name):
                proc, text = entry_help(name)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 0, "the --help of %s has to be green: %s" % (name, blob))
                self.assertIn("--op", text, "the parameter table of %s has no --op: %s" % (name, blob))
                self.assertRegex(text, REPEAT_SAID,
                                 "the --op of %s does not say that it may be given more than once (that is exactly the"
                                 " parameter for a string of ops): %s" % (name, blob))
                for needle in ("pick:<x>,<y>", "hit:", "grab:", "keypose:<bone>", "translate|rotate",
                               "translate_x"):
                    self.assertIn(needle, text, "the operator grammar of %s is missing %r: %s" % (name, needle, blob))

    def test_op_is_the_repeatable_one_and_the_others_are_not(self):
        #   判**行为**，不判帮助里有没有某个标记：给两次 --op 被收下（按顺序跑一串），
        #   给两次别的参数按"一个入口一个参数各一次"点名拒绝。
        for name in GIZMO_ENTRIES:
            with self.subTest(entry=name):
                run = run_cli if name == OPERATOR else run_gui
                argv = [name, "--model", NO_SUCH_MODEL, "--op", "select:1", "--op", "undo"]
                if name == OPERATOR:
                    argv = [OPERATOR, "--output", os.path.join(TMP, "twice.json")] + argv[1:]
                twice_op = run(*argv)
                blob = text_of(twice_op)
                #   两个面各自那句话：入口说「got --op twice」，命令行那个程序说「duplicate parameter --op」。
                #   判的是"第二次 --op 没有被拒"，不是哪一种写法。
                self.assertNotIn("got --op twice", blob,
                                 "%s does not take a second op (it is the one repeatable parameter): %s" % (name, blob))
                self.assertNotIn("duplicate parameter --op", blob,
                                 "%s does not take a second op (it is the one repeatable parameter): %s" % (name, blob))
                twice_other = run(*(argv[:-2] + ["--radius", "0.5", "--radius", "0.6"]))
                blob = text_of(twice_other)
                self.assertEqual(twice_other.returncode, 2, blob)
                self.assertIn("--radius", blob,
                              "giving a non-repeatable parameter twice must be named as refused: %s" % blob)

    def test_the_syntax_bytes_come_from_one_definition(self):
        #   手柄操作器语法的唯一一份文本 = 命令自己打出来的那一串字节（syntax_bytes()）。
        #   三个入口的参数表里 --op 那一行都必须含着那同一串字节，不是三份看起来一样的手抄。
        syntax = syntax_bytes()
        self.assertTrue(syntax.startswith("pick:") and "undo redo" in syntax,
                        "the stretch of grammar read out of the command output does not look like grammar: %r" % syntax[:200])
        for name in GIZMO_ENTRIES:
            with self.subTest(entry=name):
                _proc, text = entry_help(name)
                row = op_grammar_row(text)
                #   逐字相同 = **末尾就是那同一串字节**（声明把入口自己那句放在语法前面，
                #   于是语法只能是尾巴）："含有"判不出"多打了一个字节"那种漂移。
                self.assertTrue(row.endswith(syntax),
                                "the --op line of %r does not end with the grammar bytes the command prints: %r"
                                % (name, row[-160:]))

    def test_a_second_hand_written_copy_of_the_syntax_is_red(self):
        #   反证：把帮助里那一段换成差一个字节的另一份手抄，同一个字节判定必须红。
        syntax = syntax_bytes()
        _proc, text = entry_help("gizmo_dump")
        row = op_grammar_row(text)
        self.assertTrue(row.endswith(syntax),
                        "the control group (the help ends with exactly that byte string) is already red => this criterion has no discriminating power")
        drifted = row[:-len(syntax)] + syntax.replace("undo redo", "undo")
        self.assertNotEqual(drifted, row, "this replacement changed nothing => the counter-evidence spins on nothing")
        self.assertFalse(drifted.endswith(syntax),
                         "the tail of the help and the one the command surface prints are no longer verbatim identical, yet the same criterion is still green => it spins on nothing")

    def test_the_declared_operator_set_is_exactly_what_the_parser_accepts(self):
        #   集合双向：语法文本里点名的每一个操作器，真喂进去都被认下；再加两个谁都不认的名字，
        #   它们必须被点名拒绝（于是「帮助里多写了一个」与「帮助里漏写了一个」都会红）。
        syntax = syntax_bytes()
        listed = [op for op in GIZMO_OPS if op_token(op) in syntax]
        problems = set_problems(sorted(GIZMO_OPS), sorted(listed), "the operators the syntax text names")
        self.assertEqual(problems, [], "%s" % problems)
        #   对照用的模型故意不存在：于是「被解析器认下」的那一臂一定死在开不了会话上（rc=1、
        #   点名那个模型），而「被解析器拒了」的那一臂死在解析期（rc=2、nothing was done）。
        #   两臂的差别因此是解析器给的，不是模型给的。
        for op in GIZMO_OPS:
            with self.subTest(op=op):
                parsed = run_cli("gizmo_dump", "--output", os.path.join(TMP, "op.json"),
                                 "--model", NO_SUCH_MODEL, "--op", op)
                blob = text_of(parsed)
                self.assertEqual(parsed.returncode, 1,
                                 "the operator %r named by the grammar text was not taken by the parser: %s" % (op, blob))
                self.assertNotIn("is not recognised (only", blob,
                                 "the parser refused the operator %r although the grammar text names it: %s" % (op, blob))
        for invented in ("no_such_op:1", "another-op"):
            with self.subTest(op=invented):
                parsed = run_cli("gizmo_dump", "--output", os.path.join(TMP, "op.json"),
                                 "--model", NO_SUCH_MODEL, "--op", invented)
                blob = text_of(parsed)
                self.assertEqual(parsed.returncode, 2, blob)
                self.assertIn("is not recognised (only", blob,
                              "an operator %r that nobody declared must be named as refused: %s" % (invented, blob))
                self.assertIn("nothing was done", blob, "a refusal is nothing was done: %s" % blob)

    def test_dropping_one_operator_from_the_syntax_is_red_and_names_it(self):
        #   反证：从语法文本里摘掉一个操作器的名字之后，同一个双向判定必须点名它。
        syntax = syntax_bytes()
        for victim in GIZMO_OPS:
            trimmed = syntax.replace(op_token(victim), "", 1)
            self.assertNotEqual(trimmed, syntax, "this replacement changed nothing (%r) => the counter-evidence spins on nothing" % victim)
            listed = [op for op in GIZMO_OPS if op_token(op) in trimmed]
            problems = set_problems(sorted(GIZMO_OPS), sorted(listed),
                                    "the grammar text (after dropping %r)" % victim)
            self.assertTrue(problems, "dropping %r leaves the two-way verdict green => it spins on nothing" % victim)
            self.assertIn(op_token(victim).rstrip(":"), " ".join(problems))


class GizmoEntryRefusalTest(unittest.TestCase):
    """拒绝：点名、rc=2、stdout 什么都不许有、磁盘上不许留产物。"""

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

    def test_the_mouse_entries_refuse_a_data_path_operator_by_name_and_name_the_entry(self):
        #   票面的反证：给探针入口喂一个数据路径的操作器 ⇒ 点名拒绝，并说清该用哪个入口。
        for entry in MOUSE_ONLY_ENTRIES:
            for op in DATA_PATH_OPS:
                with self.subTest(entry=entry, op=op):
                    product = os.path.join(TMP, "refused-%s.json" % entry)
                    if os.path.exists(product):
                        os.remove(product)
                    proc = run_gui(entry, "--model", NO_SUCH_MODEL, "--op", op)
                    blob = text_of(proc)
                    self.assertEqual(proc.returncode, 2,
                                     "%s took the data-path operator %r (rc=%d): %s"
                                     % (entry, op, proc.returncode, blob))
                    self.assertIn("data-path operator", blob,
                                  "the refusal has to name which operator: %s" % blob)
                    self.assertIn("gizmo_dump", blob,
                                  "the refusal has to say which entry point to use: %s" % blob)
                    self.assertEqual(proc.stdout, "", "a refusal is nothing was done: %s" % proc.stdout)
                    self.assertFalse(os.path.exists(product),
                                     "the refused run left a product behind: %s" % product)

    def test_renaming_the_recommended_entry_makes_that_judgement_red(self):
        #   反证：把「该用哪个入口」那一段换成别的名字，同一个判定必须红。
        blob = text_of(run_gui("gizmo_probe", "--model", NO_SUCH_MODEL, "--op", "scrub:0"))
        self.assertIn("gizmo_dump", blob, "the control group is already red => this criterion has no discriminating power")
        drifted = blob.replace("gizmo_dump", "gizmo_probe")
        self.assertNotEqual(drifted, blob, "this replacement changed nothing => the counter-evidence spins on nothing")
        self.assertNotIn("gizmo_dump", drifted,
                         "the naming no longer holds that entry name, yet the same criterion is still green => it spins on nothing")

    def test_the_dump_entry_takes_the_data_path_operators_the_others_refuse(self):
        #   对照臂：同一个操作器在数据路径那条入口上过了解析期（它死在开不了会话上，不是死在
        #   「数据路径的操作器」那条拒绝上）—— 否则「点名拒绝」没有判别力。
        proc = run_cli("gizmo_dump", "--output", os.path.join(TMP, "accepted-on-the-data-path.json"),
                       "--model", NO_SUCH_MODEL, "--op", "undo")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 2, "the data-path entry refused undo as well => that criterion has no discriminating power")
        self.assertNotIn("data-path operator", blob, blob)


class GizmoCliContractTest(unittest.TestCase):
    def test_a_flag_from_the_deleted_spelling_is_no_longer_accepted(self):
        #   旧形态在本票结束时删除：那些 flag 一个都不许再被认下（rc=2、点名）。
        for old in ("--gizmo-dump", "--gizmo-probe", "--gizmo-window", "--gizmo-op",
                    "--gizmo-shot", "--gizmo-shot-before", "--gizmo-radius"):
            with self.subTest(flag=old):
                proc = run_gui(old, os.path.join(TMP, "old.json"))
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 2, blob)
                self.assertIn(old, blob, "the refusal has to name that flag: %s" % blob)

    def test_smoke_test_contract_is_untouched(self):
        proc = run_gui("--smoke-test")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("key widgets=15/15", text)
        self.assertTrue(all(n in text for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "all four menu entries are there by objectName (the interface text goes through the language "
                                                                                                                          "catalog, the criterion does not judge the wording): %s" % text)
