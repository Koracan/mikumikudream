#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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
#   读一页帮助**先问它成形了没有**（唯一实现住在 tests/api_json_support.py）：短了一截的读数在那一步
#   具名抛出，于是下面那些「帮助里少了某一串」说到的只可能是产品。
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

INJECTIONS = ("MMDM_GIZMO_HIT_NEAREST", "MMDM_PICK_IGNORE_BOUNDS", "MMDM_PICK_NEAREST_BONE",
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
    #   票 05：手柄那条读数是 mmdm.exe 的算子面（换的是启动器，不是判据）。
    proc = run_cli(*argv, env=env)
    if proc.returncode == 0 and not os.path.isfile(path):
        raise AssertionError("gizmo_dump reported success but wrote nothing to %s:\n%s" % (path, text_of(proc)))
    payload = None
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    return proc, payload


def viewport_dump(name, model, motion, frame):
    #   这一族的读数（视口那一批字节）走命令行那个程序的算子面：它不链 Qt，一次窗口冷启都不占。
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


def distance_point_segment(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    wx, wy = p[0] - a[0], p[1] - a[1]
    vv = vx * vx + vy * vy
    s = 0.0 if vv <= 0.0 else max(0.0, min(1.0, (wx * vx + wy * vy) / vv))
    cx, cy = a[0] + vx * s, a[1] + vy * s
    return math.hypot(p[0] - cx, p[1] - cy)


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


def expected_decision(candidates, px, py, tolerance):
    best, best_distance = None, None
    for candidate in candidates:
        if candidate["degenerate"]:
            continue
        if candidate.get("axis") is None:
            distance = abs(math.hypot(px - candidate["center"][0], py - candidate["center"][1])
                           - candidate["radius"])
        else:
            distance = distance_point_segment((px, py), candidate["a"], candidate["b"])
        if best is None or distance < best_distance:
            best, best_distance = candidate, distance
    if best is None or best_distance > tolerance:
        return None, best_distance
    return best, best_distance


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
        cls.ops = ["select:2",
                   "grab:rotate:world:axis:0:%d,%d:%d,%d" % (cls.grab_from + cls.grab_to)]
        cls.proc, cls.dump = gizmo_dump("loop-grab.json", cls.ops)
        cls.result = cls.dump["results"][1] if cls.dump else None
        cls.source_dump = viewport_dump("loop-source.json", MODEL, MOTION, MOTION_FRAME)
        cls.cli_product = os.path.join(TMP, "loop-cli.vmd")

    def test_grab_reports_the_handle_it_grabbed(self):
        self.assertEqual(self.proc.returncode, 0, dump_text(self.proc))
        hit = self.result["handle_hit"]
        self.assertTrue(hit["ok"], "the hit test never ran: %s" % hit["error"])
        self.assertTrue(hit["hit"], "it did not grab any handle (what ticket 18 asks for is the mouse really grabbing the red arrow)")
        self.assertEqual(hit["handle"], "rotate_x",
                         "the grabbed handle is not the one the test recomputed geometrically (pixel %r)"
                         % (self.grab_from,))
        self.assertLess(hit["distance"], 1.0, "the grab pixel is not on the handle (%.4f pixels away)" % hit["distance"])

    def test_uploaded_bytes_change_and_equal_the_new_evaluation(self):
        self.assertEqual(self.proc.returncode, 0, dump_text(self.proc))
        before = self.result["upload_before"]
        after = self.result["upload_after"]
        self.assertEqual(before["instance0_vertex_sha256"],
                         self.source_dump["instances"][0]["vertex_bytes_sha256"],
                         "the bytes to be uploaded **before** the edit differ from the independent producer (the source motion of --viewport-dump)")
        self.assertTrue(self.result["upload_changed"], "the uploaded bytes did not change after the edit (the closed loop is broken)")
        self.assertNotEqual(after["instance0_vertex_sha256"], before["instance0_vertex_sha256"])
        self.assertNotEqual(after["digest"], before["digest"])
        self.assertEqual(after["vertex_bytes"], before["vertex_bytes"], "the vertex byte count must not change (the geometry did not change)")
        request = self.result["edit_request"]
        self.assertTrue(request["has_rotation"])
        self.assertFalse(request["has_translation"], "the rotate handle must not write the translation component")
        written = ",".join(repr(float(v)) for v in request["transform"]["rotate"])
        cli = run_cli("motion_set_key", "--model", MODEL, "--motion", MOTION, "--output", self.cli_product,
                      "--bone", BONE, "--frame", str(MOTION_FRAME), "--rotation", written)
        self.assertEqual(cli.returncode, 0, dump_text(cli))
        product = viewport_dump("loop-cli.json", MODEL, self.cli_product, MOTION_FRAME)
        self.assertEqual(after["instance0_vertex_sha256"],
                         product["instances"][0]["vertex_bytes_sha256"],
                         "the bytes uploaded for rendering != the batch the independent producer (re-evaluating the CLI product) gives on the **same frame**: this is the headless criterion for 'the picture follows'")
        self.assertEqual(after["camera_matrix_sha256"], product["camera_matrix_sha256"],
                         "the session camera and the camera matrix of --viewport-dump are not the same one")

    def test_the_grab_is_the_pixel_the_test_computed(self):
        camera = self.probe["camera"]
        candidates = expected_candidates(self.hit, camera["view"], camera["projection"], 1280, 800)
        winner, _ = expected_decision(candidates, self.grab_from[0], self.grab_from[1], 8.0)
        self.assertIsNotNone(winner, "the test's own recomputation says this pixel is not hit (the test picked the wrong pixel)")
        self.assertEqual(winner["name"], "rotate_x")
        self.assertEqual(self.dump["results"][1]["px"], self.grab_from[0])
        self.assertEqual(self.dump["results"][1]["py"], self.grab_from[1])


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

    def test_a_near_parallel_axis_is_short_and_not_normalised(self):
        lengths = {c["name"]: c["length"] for c in self.translate_candidates if c.get("axis")}
        self.assertGreater(lengths["translate_x"], 88.0, "the x axis should be close to the full length of the handle (90 pixels)")
        self.assertGreater(lengths["translate_y"], 88.0)
        self.assertLess(lengths["translate_z"], 6.0,
                        "the z axis is almost parallel to the line of sight => the screen segment must be shortened by perspective (it must not be normalised into a 90-pixel arrow)")

    def test_hit_and_miss_pixels_agree_with_the_independent_decision(self):
        first, second = self.translate_candidates[0], self.translate_candidates[1]
        on_x = (int(round((first["a"][0] + first["b"][0]) / 2.0)),
                int(round((first["a"][1] + first["b"][1]) / 2.0)))
        on_y = (int(round(second["a"][0])), int(round((second["a"][1] + second["b"][1]) / 2.0)))
        pivot = self.translate_hit["pivot_screen"]
        miss_diag = (int(round(pivot[0] + 45)), int(round(pivot[1] - 45)))
        far = (100, 100)
        pixels = [("on_x", on_x), ("on_y", on_y), ("miss_diag", miss_diag), ("far", far)]
        ops = ["select:2"] + ["hit:translate:%d,%d" % p for _, p in pixels]
        ops += ["hit:rotate:%d,%d" % p for _, p in pixels]
        proc, dump = gizmo_dump("hit-pixels.json", ops, frame=0, motion=False, model=MODEL)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        tolerance = self.translate_hit["tolerance_pixels"]
        for index, (label, pixel) in enumerate(pixels):
            for mode, offset, candidates in (("translate", 1, self.translate_candidates),
                                            ("rotate", 1 + len(pixels), self.rotate_candidates)):
                hit = dump["results"][offset + index]["handle_hit"]
                winner, distance = expected_decision(candidates, pixel[0], pixel[1], tolerance)
                self.assertEqual(pixel[0], hit["px"])
                self.assertEqual(hit["hit"], winner is not None,
                                 "%s/%s: the hit decision of the implementation does not match the"
                                 " independent recomputation (pixel %r)" % (label, mode, pixel))
                if winner is not None:
                    self.assertEqual(hit["handle"], winner["name"],
                                     "%s/%s: the grabbed handle does not match the independent recomputation" % (label, mode))
                self.assertAlmostEqual(hit["distance"], distance, delta=0.05,
                                       msg="%s/%s: the distance does not match the independent recomputation" % (label, mode))

    def test_rotate_mode_ring_is_hit_off_axis(self):
        pivot = self.rotate_hit["pivot_screen"]
        radius = self.rotate_hit["handle_pixels"]
        ring = (int(round(pivot[0] + radius * math.cos(math.radians(45)))),
                int(round(pivot[1] - radius * math.sin(math.radians(45)))))
        proc, dump = gizmo_dump("hit-ring.json", ["select:2", "hit:rotate:%d,%d" % ring],
                                frame=0, motion=False, model=MODEL)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        hit = dump["results"][1]["handle_hit"]
        winner, _ = expected_decision(self.rotate_candidates, ring[0], ring[1],
                                     self.rotate_hit["tolerance_pixels"])
        self.assertEqual(winner["name"], "rotate_view", "the winner of the test's own recomputation is not the outer ring (it picked the wrong pixel)")
        self.assertEqual(hit["handle"], "rotate_view")

    def test_injection_that_always_returns_the_nearest_is_caught_and_named(self):
        pivot = self.translate_hit["pivot_screen"]
        miss = (int(round(pivot[0] + 45)), int(round(pivot[1] - 45)))
        proc, dump = gizmo_dump("hit-inject.json", ["select:2", "hit:translate:%d,%d" % miss],
                                env={"MMDM_GIZMO_HIT_NEAREST": "1"}, frame=0, motion=False, model=MODEL)
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        self.assertIn("MMDM_GIZMO_HIT_NEAREST", text)
        self.assertIn("correct verdict = miss", text)
        self.assertNotEqual(dump["violation"], "")

    def test_headless_only_contracts(self):
        proc, _ = gizmo_dump("hit-no-selection.json", ["hit:translate:640,400"], frame=0, motion=False,
                             model=MODEL)
        self.assertEqual(proc.returncode, 1, dump_text(proc))
        self.assertIn("no bone is selected yet", dump_text(proc))
        proc, _ = gizmo_dump("hit-bad-mode.json", ["select:2", "hit:spin:640,400"], frame=0, motion=False,
                             model=MODEL)
        self.assertEqual(proc.returncode, 2, dump_text(proc))
        self.assertIn("spin", dump_text(proc))
        proc, _ = gizmo_dump("grab-miss.json", ["select:2", "grab:translate:world:axis:0:100,100:200,100"],
                             frame=0, motion=False, model=MODEL)
        self.assertEqual(proc.returncode, 1, dump_text(proc))
        self.assertIn("grabbed no handle", dump_text(proc))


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

    def test_the_delete_product_is_the_source_file_itself(self):
        self.assertEqual(self.delkey["edit"]["status"], "ok", self.delkey["edit"]["problem"])
        self.assertEqual(self.delkey["edit"]["product_sha256"], sha256_file(MOTION),
                         "the product after deleting the key is not the same bytes as the source file")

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

    def test_offscreen_window_mode_fails_by_name_and_leaves_no_png(self):
        shot = os.path.join(TMP, "must-not-exist.png")
        if os.path.exists(shot):
            os.remove(shot)
        proc = run_gui("gizmo_window", "--model", MODEL, "--motion", MOTION,
                       "--frame", str(MOTION_FRAME), "--viewport-size", "1280x800",
                       "--op", "select:2",
                       "--op", "grab:rotate:world:axis:0:723,489:723,589",
                       "--shot", shot)
        text = dump_text(proc)
        self.assertNotEqual(proc.returncode, 0, text)
        self.assertIn("RHI", text)
        self.assertIn("drew NOT ONE PIXEL", text)
        self.assertFalse(os.path.exists(shot), "on failure it must not leave half a PNG behind")

    def test_the_shot_parameter_belongs_to_the_window_entry_only(self):
        #   互斥不再靠一张手抄的清单：那个参数只有真窗口那条入口声明，于是别的那几条点名拒绝它
        #   （数据路径那条读数是命令行那个程序的算子，它在自己那个程序里同样没声明 --shot）。
        for entry in ("gizmo_dump", "gizmo_probe"):
            with self.subTest(entry=entry):
                product = os.path.join(TMP, "refused-shot-%s.png" % entry)
                if os.path.exists(product):
                    os.remove(product)
                run = run_cli if entry == "gizmo_dump" else run_gui
                argv = [entry, "--model", MODEL, "--op", "select:2", "--shot", product]
                if entry == "gizmo_dump":
                    argv = ["gizmo_dump", "--output", os.path.join(TMP, "x.json"),
                            "--model", MODEL, "--op", "select:2", "--shot", product]
                proc = run(*argv)
                text = dump_text(proc)
                self.assertEqual(proc.returncode, 2, text)
                self.assertIn("--shot", text, "the refusal must name that parameter: %s" % text)
                self.assertEqual(proc.stdout, "", "the refusal did nothing at all: %s" % proc.stdout)
                self.assertFalse(os.path.exists(product),
                                 "the refused run left a product behind: %s" % product)

    def test_the_form_is_given_by_the_entry_name(self):
        #   形态由入口名给定：第二个入口名不是参数，于是按"入口只吃 --key value"点名拒绝；
        #   别的族的 flag 同样点名拒绝（rc=2）。（数据路径那第三条是命令行那个程序的算子，不在这里。）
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
        self.assertIn("data-path operator", text)
        self.assertIn("keypose", text)
        self.assertIn("gizmo_dump", text, "the refusal must say which entry to use instead: %s" % text)

    def test_the_entry_help_lists_the_window_mode_and_the_new_ops(self):
        proc = run_gui("--help", "gizmo_window")
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        page = entry_page_text(proc, "gizmo_window")
        for needle in ("gizmo_window", "--shot", "--shot-before", "--op", "hit:", "grab:",
                       "keypose:<bone>", "translate|rotate"):
            self.assertIn(needle, page, "the --help of gizmo_window is missing %r" % needle)

    def test_smoke_contract_is_untouched(self):
        proc = run_gui("--smoke-test")
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("key widgets=15/15", text)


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


def vmd_bone_key(path, bone, frame):
    with open(path, "rb") as handle:
        data = handle.read()
    offset = 50
    count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    for _ in range(count):
        raw = data[offset:offset + 15].split(b"\x00")[0]
        name = None
        for encoding in ("cp932", "utf-8"):
            try:
                name = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        number = struct.unpack_from("<I", data, offset + 15)[0]
        if name == bone and number == frame:
            return struct.unpack_from("<3f", data, offset + 19)
        offset += 111
    return None


class KeySpaceAnchorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)
        cls.probe_proc, cls.probe = gizmo_dump(
            "space-geometry.json", ["pick:600,150", "hit:translate:640,150"],
            frame=0, motion=False, model=MODEL)
        assert cls.probe_proc.returncode == 0, dump_text(cls.probe_proc)
        cls.hit = cls.probe["results"][1]["handle_hit"]
        camera = cls.probe["camera"]
        candidates = expected_candidates(cls.hit, camera["view"], camera["projection"], 1280, 800)
        axis_x = [c for c in candidates if c["name"] == "translate_x"][0]
        cls.press = (int(round((axis_x["a"][0] + axis_x["b"][0]) / 2.0)),
                     int(round((axis_x["a"][1] + axis_x["b"][1]) / 2.0)))
        cls.ops = ["pick:600,150",
                   "grab:translate:world:axis:0:%d,%d:%d,%d"
                   % (cls.press[0], cls.press[1], cls.press[0] + 100, cls.press[1])]
        cls.proc, cls.dump = gizmo_dump("space-grab.json", cls.ops, frame=0, motion=False, model=MODEL)
        cls.result = cls.dump["results"][1] if cls.dump else None

    def test_a_translate_drag_moves_the_bone_along_its_axis_only(self):
        self.assertEqual(self.proc.returncode, 0, dump_text(self.proc))
        result = self.result
        self.assertEqual(result["bone_name"], HEAD_BONE, "the drag did not move the bone the test named")
        self.assertTrue(result["edit_request"]["has_translation"])
        self.assertFalse(result["edit_request"]["has_rotation"], "the translate handle must not write the rotation")
        before = [float(v) for v in result["bone_world_before"].split(",")]
        after = [float(v) for v in result["bone_world_after"].split(",")]
        dx, dy, dz = after[3] - before[3], after[7] - before[7], after[11] - before[11]
        self.assertGreater(dx, 0.0, "dragged to the right but it went towards -x")
        self.assertLess(abs(dy), 1e-3, "dragging 100 pixels along x moved y by %.6f (it carried an extra copy of the rest pose)" % dy)
        self.assertLess(abs(dz), 1e-3, "dragging 100 pixels along x moved z by %.6f (it carried an extra copy of the rest pose)" % dz)
        camera = self.probe["camera"]
        scale = world_per_pixel(camera["view"], camera["projection"], 800, self.hit["pivot"])
        want = 100.0 * scale
        self.assertAlmostEqual(dx, want, delta=0.02 * want,
                               msg="the translation %.6f does not match the world scale %.6f that 100 pixels stand for"
                                   % (dx, want))
        key = result["edit_request"]["transform"]["translate"]
        for slot, (value, expected, name) in enumerate(zip(key, (dx, dy, dz), "xyz")):
            self.assertAlmostEqual(value, expected, delta=1e-5,
                                   msg="%s in the key = %.6f does not match the seen translation %.6f" % (name, value, expected))
        rest = dump_bones_rest([HEAD_BONE, HEAD_PARENT], "space-rest")
        for index, name in ((3, "x"), (7, "y"), (11, "z")):
            self.assertAlmostEqual(before[index], rest[HEAD_BONE][{3: 0, 7: 1, 11: 2}[index]], delta=1e-5,
                                   msg="%s before the drag is not the rest pose (the test picked the wrong frame/bone)" % name)

    def test_keypose_in_the_rest_pose_writes_zero(self):
        proc, dump = gizmo_dump("space-keypose-rest.json",
                                ["pick:600,150", "keypose:%s:0" % HEAD_BONE],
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

    def test_keypose_reproduces_the_authors_numbers(self):
        authored = vmd_bone_key(MOTION, BONE, MOTION_FRAME)
        self.assertIsNotNone(authored, "the source motion has no key for %s at frame %d" % (BONE, MOTION_FRAME))
        proc, dump = gizmo_dump("space-keypose-authored.json",
                                ["scrub:%d" % MOTION_FRAME, "keypose:%s:%d" % (BONE, MOTION_FRAME)],
                                frame=MOTION_FRAME)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        scrub, key = dump["results"]
        self.assertEqual(key["edit"]["status"], "ok", key["edit"]["problem"])
        self.assertFalse(key["edit"]["wrote_edit"], "writing the author's own number back **must not rewrite the file** (a no-op)")
        self.assertEqual(key["edit"]["product_sha256"], "", "a no-op must not produce a product")
        written = key["edit_request"]["transform"]["translate"]
        def as_f32(value):
            return struct.unpack("<f", struct.pack("<f", value))[0]
        for slot, name in enumerate("xyz"):
            self.assertEqual(as_f32(written[slot]), as_f32(authored[slot]),
                             "the %s written back = %.9g differs from the author's %.9g in the file at float32"
                             % (name, written[slot], authored[slot]))

    def test_keypose_on_the_head_at_an_interpolated_frame_changes_nothing(self):
        proc, dump = gizmo_dump("space-keypose-head.json",
                                ["scrub:%d" % POSE_FRAME, "keypose:%s:%d" % (HEAD_BONE, POSE_FRAME)],
                                frame=POSE_FRAME)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        scrub, key = dump["results"]
        self.assertEqual(key["bone_name"], HEAD_BONE)
        self.assertEqual(key["edit"]["status"], "ok", key["edit"]["problem"])
        self.assertEqual(key["pose_before_sha256"], key["pose_after_sha256"],
                         "keying changed the thing you can see (the key space vs the solver space conversion is wrong)")
        self.assertEqual(key["bone_world_before"], key["bone_world_after"])
        self.assertEqual(key["pose_after_sha256"], scrub["pose_after_sha256"])
        self.assertFalse(key["upload_changed"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
