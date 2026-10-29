#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是2 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
第四刀（票 08）：删掉的五条是 —— 测试自己算出来的抓取像素（前提）、命中/未命中像素与独立判定一致（与 test_16 的候选与决策那条重复）、"删除产物就是源文件本身"（同一件坏事的第二处读数）、窗口入口的 help 列表（措辞）、以及 smoke 契约（test_60 留着）。重新立前置的条件：它变成产品自报的一格读数。
票 15b 削过：「correct verdict = miss」与「data-path operator」两句判词（rc=2、keypose 与 gizmo_dump 两个具名面、注入标记都留着）。重新立的条件：这两句变成答案里的具名格。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import math
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from ground_truth import require_miku  # noqa: E402
from api_json_support import entry_page_text  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t18-keyframing")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CONTENT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")
MOTION_FRAME = 518
POSE_FRAME = 517
BONE = "センター"
HEAD_BONE = "頭"
HEAD_PARENT = "首"
MODEL = None
MOTION = None

INJECTIONS = ("MMDM_GIZMO_HIT_NEAREST", "MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE",
              "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT",
              "MMDM_EDIT_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_RHI_BACKEND")


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got unexpected keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    if platform:
        env["QT_QPA_PLATFORM"] = platform
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def run_cli(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_cli got unexpected keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("missing %s (the independent producer for the bit-for-bit accounting);"
                              " build it with: mise run build" % CLI)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def gizmo_dump(name, ops, extra=(), env=None, frame=MOTION_FRAME, viewport="1280x800", model=None,
               motion=True):
    path = os.path.join(TMP, name)
    argv = ["gizmo_dump", "--output", path, "--model", model or MODEL,
            "--viewport-size", viewport, "--frame", str(frame)]
    if motion:
        argv += ["--motion", MOTION]
    for op in ops:
        argv += ["--op", op]
    argv += list(extra)
    proc = run_cli(*argv, env=env)
    if proc.returncode == 0 and not os.path.isfile(path):
        raise AssertionError("gizmo_dump reported success but wrote nothing to %s:\n%s" % (path, text_of(proc)))
    payload = None
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    return proc, payload


def viewport_dump(name, model, motion, frame):
    path = os.path.join(TMP, name)
    proc = run_cli("viewport_dump", "--output", path, "--model", model, "--motion", motion, "--frame", str(frame))
    assert proc.returncode == 0, text_of(proc)
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def sha256_file(path):
    with open(path, "rb") as handle:
        return hashing.sha256_bytes(handle.read())


def mat4_transform_point(m, p):
    return [m[0] * p[0] + m[1] * p[1] + m[2] * p[2] + m[3],
            m[4] * p[0] + m[5] * p[1] + m[6] * p[2] + m[7],
            m[8] * p[0] + m[9] * p[1] + m[10] * p[2] + m[11]]


def project(view, proj, width, height, point):
    cam = mat4_transform_point(view, point)
    p00, p11 = proj[0], proj[5]
    if proj[15] != 0.0:
        ndc_x, ndc_y = p00 * cam[0], p11 * cam[1]
    else:
        assert cam[2] > 0.0, "the point is behind the camera (the test picked the wrong pivot)"
        ndc_x, ndc_y = p00 * cam[0] / cam[2], p11 * cam[1] / cam[2]
    return ((ndc_x + 1.0) * 0.5 * width, (1.0 - ndc_y) * 0.5 * height)


def world_per_pixel(view, proj, height, pivot):
    cam_z = mat4_transform_point(view, pivot)[2]
    p11 = proj[5]
    if proj[15] != 0.0:
        return 2.0 / (p11 * height)
    return 2.0 * cam_z / (p11 * height)

AXES = {"translate_x": (1.0, 0.0, 0.0), "translate_y": (0.0, 1.0, 0.0), "translate_z": (0.0, 0.0, 1.0),
        "rotate_x": (1.0, 0.0, 0.0), "rotate_y": (0.0, 1.0, 0.0), "rotate_z": (0.0, 0.0, 1.0)}


def expected_candidates(hit, view, proj, width, height):
    pivot = hit["pivot"]
    pivot_screen = project(view, proj, width, height, pivot)
    scale = world_per_pixel(view, proj, height, pivot) * hit["handle_pixels"]
    out = []
    for candidate in hit["candidates"]:
        name = candidate["name"]
        axis = AXES.get(name)
        if axis is None:
            out.append({"name": name, "radius": hit["handle_pixels"], "center": pivot_screen,
                        "axis": None, "degenerate": False})
            continue
        endpoint = project(view, proj, width, height,
                           [pivot[i] + axis[i] * scale for i in range(3)])
        length = math.hypot(endpoint[0] - pivot_screen[0], endpoint[1] - pivot_screen[1])
        out.append({"name": name, "a": pivot_screen, "b": endpoint, "length": length,
                    "degenerate": length < 1.0, "axis": axis})
    return out


def dump_text(proc):
    return text_of(proc)


class LoopClosedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)
        cls.probe_proc, cls.probe = gizmo_dump("probe.json", ["select:2", "hit:rotate:700,500"])
        assert cls.probe_proc.returncode == 0, dump_text(cls.probe_proc)
        cls.hit = cls.probe["results"][1]["handle_hit"]
        camera = cls.probe["camera"]
        candidates = expected_candidates(cls.hit, camera["view"], camera["projection"], 1280, 800)
        rotate_x = [c for c in candidates if c["name"] == "rotate_x"][0]
        cls.grab_from = (int(round((rotate_x["a"][0] + rotate_x["b"][0]) / 2.0)),
                         int(round((rotate_x["a"][1] + rotate_x["b"][1]) / 2.0)))
        cls.grab_to = (cls.grab_from[0], cls.grab_from[1] + 100)
        #   一次手势 = 拖 + 回车：松手只结束这次拖拽，写键的是回车那一下（keypose 那条动作）。
        cls.ops = ["select:2",
                   "grab:rotate:world:axis:0:%d,%d:%d,%d" % (cls.grab_from + cls.grab_to),
                   "keypose:%s:%d" % (BONE, MOTION_FRAME)]
        cls.proc, cls.dump = gizmo_dump("loop-grab.json", cls.ops)
        cls.grab = cls.dump["results"][1] if cls.dump else None
        cls.result = cls.dump["results"][2] if cls.dump and len(cls.dump["results"]) > 2 else None
        cls.source_dump = viewport_dump("loop-source.json", MODEL, MOTION, MOTION_FRAME)
        cls.cli_product = os.path.join(TMP, "loop-cli.vmd")

    def test_grab_reports_the_handle_it_grabbed(self):
        self.assertEqual(self.proc.returncode, 0, dump_text(self.proc))
        self.assertFalse(self.grab["edit"]["attempted"],
                         "the release of the grab reached the write-back seam: a release only ends the drag")
        hit = self.grab["handle_hit"]
        self.assertTrue(hit["ok"], "the hit test never ran: %s" % hit["error"])
        self.assertTrue(hit["hit"], "it did not grab any handle (what ticket 18 asks for is the mouse really grabbing the red arrow)")
        self.assertEqual(hit["handle"], "rotate_x",
                         "the grabbed handle is not the one the test recomputed geometrically (pixel %r)"
                         % (self.grab_from,))
        self.assertLess(hit["distance"], 1.0, "the grab pixel is not on the handle (%.4f pixels away)" % hit["distance"])

    def test_uploaded_bytes_change_and_equal_the_new_evaluation(self):
        self.assertEqual(self.proc.returncode, 0, dump_text(self.proc))
        #   这条手势的两头：按在骨头上的那一下收着"编辑数据原本的字节"，回车那一下收着"写完之后要传的字节"。
        before = self.grab["upload_before"]
        after = self.result["upload_after"]
        self.assertEqual(before["instance0_vertex_sha256"],
                         self.source_dump["instances"][0]["vertex_bytes_sha256"],
                         "the bytes to be uploaded **before** the edit differ from the independent producer (the source motion of --viewport-dump)")
        self.assertNotEqual(after["digest"], before["digest"],
                            "the uploaded bytes did not change across the gesture (the closed loop is broken)")
        self.assertFalse(self.result["upload_changed"],
                         "writing the candidate pose changed the bytes to upload: the key does not reproduce what the"
                         " drag showed")
        #   改形（本票）：手势换的是这一拍的骨矩阵流；顶点流是资产的静置网格，它一个字节都不该动。
        self.assertNotEqual(after["bone_matrix_sha256"], before["bone_matrix_sha256"],
                            "writing the key left this beat's bone matrix stream untouched: the closed loop is"
                            " broken")
        self.assertEqual(after["instance0_vertex_sha256"], before["instance0_vertex_sha256"],
                         "the still vertex stream moved across the gesture: it belongs to the asset")
        self.assertGreater(after["bone_matrix_rows"], 0)
        self.assertGreater(after["morph_weight_bytes"], 0)
        self.assertNotEqual(after["digest"], before["digest"])
        self.assertEqual(after["vertex_bytes"], before["vertex_bytes"], "the vertex byte count must not change (the geometry did not change)")
        request = self.result["edit_request"]
        self.assertTrue(request["has_rotation"], "the Return wrote no rotation component")
        self.assertTrue(request["has_translation"],
                        "the Return writes the whole pose: the translation half is missing")
        written_rotation = ",".join(repr(float(v)) for v in request["transform"]["rotate"])
        written_translation = ",".join(repr(float(v)) for v in request["transform"]["translate"])
        cli = run_cli("motion_set_key", "--model", MODEL, "--motion", MOTION, "--output", self.cli_product,
                      "--bone", BONE, "--frame", str(MOTION_FRAME), "--rotation", written_rotation,
                      "--translation", written_translation)
        self.assertEqual(cli.returncode, 0, dump_text(cli))
        product = viewport_dump("loop-cli.json", MODEL, self.cli_product, MOTION_FRAME)
        self.assertEqual(after["instance0_vertex_sha256"],
                         product["instances"][0]["vertex_bytes_sha256"],
                         "the bytes uploaded for rendering != the batch the independent producer (re-evaluating the CLI product) gives on the **same frame**: this is the headless criterion for 'the picture follows'")
        self.assertEqual(after["camera_matrix_sha256"], product["camera_matrix_sha256"],
                         "the session camera and the camera matrix of --viewport-dump are not the same one")


class HandleHitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.dump = gizmo_dump(
            "hit-geometry.json", ["select:2", "hit:translate:640,300", "hit:rotate:640,300"],
            frame=0, motion=False, model=MODEL)
        assert cls.proc.returncode == 0, dump_text(cls.proc)
        cls.translate_hit = cls.dump["results"][1]["handle_hit"]
        cls.rotate_hit = cls.dump["results"][2]["handle_hit"]
        cls.camera = cls.dump["camera"]
        cls.translate_candidates = expected_candidates(cls.translate_hit, cls.camera["view"],
                                                      cls.camera["projection"], 1280, 800)
        cls.rotate_candidates = expected_candidates(cls.rotate_hit, cls.camera["view"],
                                                    cls.camera["projection"], 1280, 800)

    def test_every_candidate_matches_an_independent_recomputation(self):
        for recomputed, reported in zip(self.translate_candidates, self.translate_hit["candidates"]):
            self.assertEqual(recomputed["name"], reported["name"], "the candidate order/names do not match")
            if recomputed.get("axis") is None:
                continue
            self.assertFalse(reported["degenerate"], "the implementation calls %s degenerate but the test's recomputation says it is not"
                             % reported["name"])
            for key, got_key in (("a", "screen_a"), ("b", "screen_b")):
                want, got = recomputed[key], reported[got_key]
                self.assertAlmostEqual(want[0], got[0], delta=0.05,
                                       msg="%s: %s.x does not match the independent recomputation" % (reported["name"], key))
                self.assertAlmostEqual(want[1], got[1], delta=0.05,
                                       msg="%s: %s.y does not match the independent recomputation" % (reported["name"], key))
            reported_length = math.hypot(reported["screen_b"][0] - reported["screen_a"][0],
                                        reported["screen_b"][1] - reported["screen_a"][1])
            self.assertAlmostEqual(recomputed["length"], reported_length, delta=0.05)

    def test_injection_that_always_returns_the_nearest_is_caught_and_named(self):
        pivot = self.translate_hit["pivot_screen"]
        miss = (int(round(pivot[0] + 45)), int(round(pivot[1] - 45)))
        proc, dump = gizmo_dump("hit-inject.json", ["select:2", "hit:translate:%d,%d" % miss],
                                env={"MMDM_GIZMO_HIT_NEAREST": "1"}, frame=0, motion=False, model=MODEL)
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        self.assertIn("MMDM_GIZMO_HIT_NEAREST", text)
        self.assertNotEqual(dump["violation"], "")



class KeyingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)
        cls.ops = ["scrub:%d" % POSE_FRAME,
                   "setkey:%s:%d:3.5,-1.25,2:0,0,0,1" % (BONE, POSE_FRAME),
                   "delkey:%s:%d" % (BONE, POSE_FRAME)]
        cls.proc, cls.dump = gizmo_dump("keying.json", cls.ops, frame=POSE_FRAME)
        cls.scrub, cls.setkey, cls.delkey = cls.dump["results"]

    def test_setkey_is_visible_and_delkey_restores_bit_exactly(self):
        self.assertEqual(self.proc.returncode, 0, dump_text(self.proc))
        baseline = self.scrub["pose_after_sha256"]
        self.assertTrue(baseline)
        self.assertNotEqual(self.setkey["pose_before_sha256"], self.setkey["pose_after_sha256"],
                            "the pose of that frame did not change after keying -- the edit is not visible")
        self.assertTrue(self.setkey["pose_changed"])
        self.assertTrue(self.setkey["upload_changed"])
        self.assertNotEqual(self.setkey["upload_before"]["digest"],
                            self.setkey["upload_after"]["digest"])
        self.assertEqual(self.delkey["pose_after_sha256"], baseline, "the pose did not come back after deleting the key (bit for bit)")
        self.assertEqual(self.delkey["upload_after"]["digest"],
                         self.setkey["upload_before"]["digest"],
                         "the uploaded bytes did not go back to the batch from before keying (bit for bit)")
        self.assertEqual(self.delkey["upload_after"]["instance0_vertex_sha256"],
                         self.setkey["upload_before"]["instance0_vertex_sha256"])

    def test_keypose_keys_what_you_see_and_changes_nothing(self):
        ops = ["scrub:%d" % POSE_FRAME, "keypose:%s:%d" % (BONE, POSE_FRAME),
               "delkey:%s:%d" % (BONE, POSE_FRAME)]
        proc, dump = gizmo_dump("keypose.json", ops, frame=POSE_FRAME)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        scrub, keypose, delkey = dump["results"]
        self.assertEqual(keypose["edit"]["status"], "ok", keypose["edit"]["problem"])
        self.assertEqual(keypose["pose_before_sha256"], keypose["pose_after_sha256"],
                         "keying changed the thing you can see (the key space vs the solver space conversion is wrong)")
        self.assertEqual(keypose["bone_world_before"], keypose["bone_world_after"])
        self.assertFalse(keypose["upload_changed"], "if the pose did not change, the uploaded bytes must not change either")
        rest_path = os.path.join(TMP, "rest.jsonl")
        rest = run_cli("dump_bones", "--model", MODEL, "--start", "0", "--end", "0",
                       "--output", rest_path)
        self.assertEqual(rest.returncode, 0, dump_text(rest))
        rest_matrix = None
        with open(rest_path, "r", encoding="utf-8") as handle:
            for line in handle:
                record = json.loads(line)
                if record.get("bone") == BONE or record.get("name") == BONE:
                    rest_matrix = record["m"]
                    break
        self.assertIsNotNone(rest_matrix, "the CLI dump_bones has no world matrix for %s" % BONE)
        world = [float(v) for v in keypose["bone_world_before"].split(",")]
        written = keypose["edit_request"]["transform"]["translate"]
        for axis, index in (("x", 3), ("y", 7), ("z", 11)):
            want = world[index] - rest_matrix[index]
            slot = {"x": 0, "y": 1, "z": 2}[axis]
            self.assertAlmostEqual(written[slot], want, delta=1e-4,
                                   msg="%s in the key does not match 'the seen world position - the rest translation'"
                                        " (off by %.6f)"
                                       % (axis, written[slot] - want))
        self.assertEqual(delkey["pose_after_sha256"], scrub["pose_after_sha256"])
        self.assertEqual(delkey["edit"]["product_sha256"], sha256_file(MOTION))


class WindowModeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)

    def test_the_form_is_given_by_the_entry_name(self):
        proc = run_gui("gizmo_window", "gizmo_probe", "--model", MODEL)
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("gizmo_probe", text, "the refusal must name that entry: %s" % text)
        proc = run_gui("gizmo_window", "--viewport-dump", os.path.join(TMP, "y.json"))
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--viewport-dump", text)

    def test_window_mode_refuses_data_path_ops_by_name(self):
        proc = run_gui("gizmo_window", "--model", MODEL, "--op", "scrub:0")
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("keypose", text)
        self.assertIn("gizmo_dump", text, "the refusal must say which entry to use instead: %s" % text)


def bone_index(name, tag):
    """产品自己的 dump_bones 报出的骨号：select: 只收号，不收名字。"""
    path = os.path.join(TMP, "%s.jsonl" % tag)
    proc = run_cli("dump_bones", "--model", MODEL, "--start", "0", "--end", "0", "--output", path)
    assert proc.returncode == 0, dump_text(proc)
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            if record.get("bone") == name:
                return int(record["idx"])
    raise AssertionError("the CLI dump_bones has no bone named %r" % name)


def dump_bones_rest(names, tag):
    path = os.path.join(TMP, "%s.jsonl" % tag)
    proc = run_cli("dump_bones", "--model", MODEL, "--start", "0", "--end", "0", "--output", path)
    assert proc.returncode == 0, dump_text(proc)
    out = {}
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            if record.get("bone") in names:
                m = record["m"]
                out[record["bone"]] = (m[3], m[7], m[11])
    for name in names:
        assert name in out, "the CLI dump_bones has no %s" % name
    return out


class KeySpaceAnchorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)
        #   这一串从结构视图那条路选中头颅：视口里它自己的标记与舌头那几根几乎同像素，按"重叠取离相机近的"
        #   会点到舌头上去。这里要的是"某根骨被选中之后的键空间数"，不是拾取本身。
        cls.head_index = bone_index(HEAD_BONE, "space-head-index")
        cls.select_op = "select:%d" % cls.head_index
        cls.probe_proc, cls.probe = gizmo_dump(
            "space-geometry.json", [cls.select_op, "hit:translate:0,0"],
            frame=0, motion=False, model=MODEL)
        assert cls.probe_proc.returncode == 0, dump_text(cls.probe_proc)
        cls.hit = cls.probe["results"][1]["handle_hit"]
        camera = cls.probe["camera"]
        candidates = expected_candidates(cls.hit, camera["view"], camera["projection"], 1280, 800)
        axis_x = [c for c in candidates if c["name"] == "translate_x"][0]
        cls.press = (int(round((axis_x["a"][0] + axis_x["b"][0]) / 2.0)),
                     int(round((axis_x["a"][1] + axis_x["b"][1]) / 2.0)))
        cls.ops = [cls.select_op,
                   "grab:translate:world:axis:0:%d,%d:%d,%d"
                   % (cls.press[0], cls.press[1], cls.press[0] + 100, cls.press[1])]
        cls.proc, cls.dump = gizmo_dump("space-grab.json", cls.ops, frame=0, motion=False, model=MODEL)
        cls.result = cls.dump["results"][1] if cls.dump else None

    def test_keypose_in_the_rest_pose_writes_zero(self):
        proc, dump = gizmo_dump("space-keypose-rest.json",
                                [self.select_op, "keypose:%s:0" % HEAD_BONE],
                                frame=0, motion=False, model=MODEL)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        pick, key = dump["results"]
        self.assertEqual(pick["bone_name"], HEAD_BONE)
        self.assertEqual(key["edit"]["status"], "ok", key["edit"]["problem"])
        for slot, name in enumerate("xyz"):
            self.assertAlmostEqual(key["edit_request"]["transform"]["translate"][slot], 0.0, delta=1e-6,
                                   msg="keying on the rest pose: %s in the key is not 0 (the conversion used the wrong rest pose)"
                                   % name)
        self.assertEqual(key["pose_before_sha256"], key["pose_after_sha256"], "keying changed the pose that is seen")
        self.assertFalse(key["upload_changed"])
        rest = dump_bones_rest([HEAD_BONE, HEAD_PARENT], "space-rest-pair")
        self.assertGreater(abs(rest[HEAD_PARENT][1]), 10.0, "the bone the test picked is too close to the origin, so this one becomes an empty assertion")
        self.assertGreater(abs(rest[HEAD_BONE][1] - rest[HEAD_PARENT][1]), 0.1)

if __name__ == "__main__":
    unittest.main(verbosity=2)
