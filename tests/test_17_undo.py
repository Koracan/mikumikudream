#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import json
import os
import shutil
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

import tmp_root

TMP = tmp_root.tmp_dir("t17-undo")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
DUMP_SCHEMA = "mmdm_gui.gizmo.dump/1"
TIMELINE_SCHEMA = "mmdm_gui.timeline.dump/1"
SHIPPED_SOURCE = os.path.join(ROOT, "assets", "fixtures", "shrinkable-tail.vmd")
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
CAM_REL = ("cam-authored.vmd",)


def mmd_authored(*relparts):
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "the real MMD products in the repository are not there: %s -- they travel with the repository "
            "(assets/mmd-authored/, checked in by ticket 48, read from here by ticket 52 onwards instead "
            "of .dsh/ground/collect2/). Missing = this tree is incomplete => **red** (not a skip)."
            % path)
    return path


PENDULUM_PMX = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
PENDULUM_VMD = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")

PENDULUM_EDIT_DIGEST_AFTER_TICKET_17 = \
    "fbe5cec3ec6f6fa91ff14dd10ac0b62dda30e1a67e4c3d8596e6cb7292f7e4f4"

INJECTIONS = ("MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_PICK_IGNORE_BOUNDS", "MMDM_PICK_NEAREST_BONE",
              "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT")


def run_gui(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got extra keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def run_cli(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_cli got extra keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing; build it: mise run build" % CLI)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def write_json(path, payload):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)


def read_json(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def file_sha256(path):
    with open(path, "rb") as handle:
        return hashing.sha256_bytes(handle.read())


def gizmo_dump(name, ops, model=None, motion=None, extra=(), env=None, frame=None):
    path = os.path.join(TMP, name + ".json")
    if os.path.exists(path):
        os.remove(path)
    argv = ["gizmo_dump", "--output", path, "--model", model, "--profile", "none"]
    if motion:
        argv += ["--motion", motion]
    if frame is not None:
        argv += ["--frame", str(frame)]
    for op in ops:
        argv += ["--op", op]
    argv += list(extra)
    proc = run_gui(*argv, env=env)
    return proc, read_json(path)


def timeline_dump(name, model, motion, *extra, env=None):
    """时间轴那条读数（**算子面**，一次命令行进程）：它从前是窗口程序的一条内部入口 ——
    换的是启动器，不是判据（同一个名字、同一份声明、同一组具名拒绝）。"""
    path = os.path.join(TMP, name + ".json")
    if os.path.exists(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--output", path, "--model", model, "--motion", motion, *extra, env=env)
    return proc, read_json(path)


def setkey_op(bone, frame, translation, rotation):
    return "setkey:%s:%d:%s:%s" % (bone, frame, translation, rotation)


def delkey_op(bone, frame):
    return "delkey:%s:%d" % (bone, frame)


def op_of(data, index):
    return data["results"][index]


def seam_calls(data):
    return sum(1 for result in data["results"]
               if result.get("edit") and result["edit"]["attempted"])


def decode_name(raw):
    for encoding in ("cp932", "shift_jis", "utf-8"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def read_vmd(path):
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:25] != b"Vocaloid Motion Data 0002":
        raise AssertionError("this motion is not VMD 0002: %s" % path)
    offset = 50
    bone_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    bones = []
    for index in range(bone_count):
        name = decode_name(data[offset:offset + 15].split(b"\x00")[0])
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        translation = struct.unpack_from("<3f", data, offset + 19)
        rotation = struct.unpack_from("<4f", data, offset + 31)
        bones.append({"bone": name, "frame": frame, "translation": translation, "rotation": rotation,
                      "file_record": index})
        offset += 111
    morph_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    morphs = [{"frame": struct.unpack_from("<I", data, offset + 23 * i + 15)[0], "file_record": i}
              for i in range(morph_count)]
    offset += 23 * morph_count
    camera_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    camera_offset = offset
    cameras = [{"frame": struct.unpack_from("<I", data, offset + 61 * i)[0],
                "record_offset": offset + 61 * i} for i in range(camera_count)]
    return {"bytes": data, "bones": bones, "morphs": morphs, "cameras": cameras,
            "camera_offset": camera_offset}


def tracks_of(parsed):
    tracks = {}
    for key in parsed["bones"]:
        tracks.setdefault(key["bone"], []).append(key)
    return tracks


def max_frame_of(parsed):
    frames = [key["frame"] for key in parsed["bones"]] + [key["frame"] for key in parsed["morphs"]]
    frames += [key["frame"] for key in parsed["cameras"]]
    return max(frames) if frames else 0


def float_text(value):
    return "%.9g" % value


def translation_of(key):
    return ",".join(float_text(value) for value in key["translation"])


def rotation_of(key):
    return ",".join(float_text(value) for value in key["rotation"])


def neighbour_slot(parsed, bone, frame):
    keys = tracks_of(parsed)[bone]
    lower = [key["file_record"] for key in keys if key["frame"] < frame]
    return (max(lower) + 1) if lower else len(parsed["bones"])


def pick_delete_target(parsed, minimum_gap=50):
    candidates = []
    for bone, keys in tracks_of(parsed).items():
        for key in keys:
            if key["frame"] == 0:
                continue
            slot = neighbour_slot(parsed, bone, key["frame"])
            gap = abs(key["file_record"] - slot)
            if gap >= minimum_gap:
                candidates.append((gap, key["file_record"], bone, key["frame"], slot))
    if not candidates:
        raise AssertionError("this motion has no record whose source slot differs from its frame-neighbour slot by >= %d: "
                             "criterion 1 has no target"
                             % minimum_gap)
    candidates.sort(reverse=True)
    gap, flat, bone, frame, slot = candidates[0]
    return bone, frame, flat, slot, gap


# 64 字节插值块的规范布局（VMD 格式；同 src/io/vmd_file.cpp 的 canonical_bone_interpolation_block）
def canonical_interpolation_block(block):
    curve = [(block[16 * ch], block[16 * ch + 4], block[16 * ch + 8], block[16 * ch + 12])
             for ch in range(4)]
    xx1, yx1, zx1, rx1 = curve[0][0], curve[1][0], curve[2][0], curve[3][0]
    xy1, yy1, zy1, ry1 = curve[0][1], curve[1][1], curve[2][1], curve[3][1]
    xx2, yx2, zx2, rx2 = curve[0][2], curve[1][2], curve[2][2], curve[3][2]
    xy2, yy2, zy2, ry2 = curve[0][3], curve[1][3], curve[2][3], curve[3][3]
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(value for row in rows for value in row)


def raw_block_of(parsed, key):
    record_offset = 54 + key["file_record"] * 111
    return parsed["bytes"][record_offset + 47:record_offset + 111]


def raw_is_non_canonical(parsed, key):
    block = raw_block_of(parsed, key)
    return block != canonical_interpolation_block(block)


def pick_non_canonical_key(parsed, model_bones, minimum_gap=50):
    for key in parsed["bones"]:
        if key["bone"] not in model_bones:
            continue
        slot = neighbour_slot(parsed, key["bone"], key["frame"])
        if abs(key["file_record"] - slot) < minimum_gap:
            continue
        if raw_is_non_canonical(parsed, key):
            return key
    raise AssertionError("this motion has no record whose original bytes do not fit a canonical rebuild and whose "
                         "source slot is far from its frame neighbours: the half of the payload that carries the "
                         "original bytes has no target")


# 同一份没变过的模型被几个用例各问一遍：起一次进程就够，键里带上它的 mtime/大小。
INSPECTED = {}


def inspect_text(model_path):
    state = (os.path.getmtime(model_path), os.path.getsize(model_path))
    cached = INSPECTED.get(model_path)
    if cached is None or cached[0] != state:
        cached = (state, text_of(run_cli("inspect", "--model", model_path)))
        INSPECTED[model_path] = cached
    return cached[1]


def inspect_bones(model_path):
    names = []
    for line in inspect_text(model_path).splitlines():
        if not line.startswith("[INFO] bone["):
            continue
        head, _, tail = line.partition("] '")
        name, _, rest = tail.partition("' parent=")
        names.append((name, rest))
    if not names:
        raise AssertionError("mmdm inspect listed no bones: " + text_of(proc))
    return names


def pick_insert_bone(parsed, inspected):
    existing = set(tracks_of(parsed))
    preferred = []
    for name, rest in inspected:
        if name in existing:
            continue
        if "IK" in name.upper() or "ＩＫ" in name:
            continue
        if name.startswith(("右足", "左足", "右つま先", "左つま先")):
            continue
        preferred.append(name)
    if not preferred:
        raise AssertionError("no bone without a track in the source could be found: criterion 2 has no target")
    for special in ("右胸１", "左胸１", "上半身2", "首"):
        if special in preferred:
            return special
    return preferred[0]


def first_source_keyframe(parsed, bone):
    keys = sorted(tracks_of(parsed)[bone], key=lambda key: key["frame"])
    return keys[0]


class UndoCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.model = require_miku()
        cls.source = SHIPPED_SOURCE
        cls.parsed = read_vmd(cls.source)
        cls.bones = tracks_of(cls.parsed)
        cls.max_frame = max(key["frame"] for key in cls.parsed["bones"])
        cls.source_sha256 = file_sha256(cls.source)
        cls.last_key = next(key for key in cls.parsed["bones"]
                            if key["frame"] == cls.max_frame and key["bone"] == "センター")
        cls.delete_bone, cls.delete_frame, cls.delete_flat, cls.delete_slot, cls.delete_gap =             pick_delete_target(cls.parsed)
        cls.bone_lines = inspect_bones(cls.model)
        cls.insert_bone = pick_insert_bone(cls.parsed, cls.bone_lines)
        inspected_names = set(name for name, _rest in cls.bone_lines)
        cls.replace_key = pick_non_canonical_key(cls.parsed, inspected_names)
        cls.replace_frame = cls.replace_key["frame"]

    def undo_run(self, name, ops, **kwargs):
        motion = kwargs.pop("motion", self.source)
        proc, data = gizmo_dump(name, ops, model=self.model, motion=motion, **kwargs)
        self.assertIsNotNone(data, "it did not land in the JSON: %s" % text_of(proc))
        if os.environ.get("MMDM_RAW_OUTPUT") == "1":
            print("### %s\n$ %s\n%s" % (name, proc.args, text_of(proc)[:4000]))
        return proc, data

    def assert_at_load_digest(self, data, message):
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"], message)


class UndoRestoresTheRecordedBytesTest(UndoCase):
    def test_1_undo_of_a_deleted_key_gives_the_source_bytes_and_the_load_digest_back(self):
        bone, frame, flat, slot, gap = (self.delete_bone, self.delete_frame, self.delete_flat,
                                        self.delete_slot, self.delete_gap)
        proc, data = self.undo_run("c1-delete-undo", [delkey_op(bone, frame), "undo"])
        delete, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["violation"], "", data["violation"])
        self.assertTrue(delete["ok"], "the delete step did not go through: %r" % (delete["error"],))
        self.assertNotEqual(delete["edit"]["before_sha256"], delete["edit"]["after_sha256"],
                            "the edit did not change the edit data => this criterion is empty")
        self.assertTrue(undo["ok"], "the undo did not go through: %r" % (undo["error"],))
        self.assertEqual(undo["undo_top_before"], delete["undo_top"],
                         "the undo did not take the top of the stack of **that** transaction")
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "after the undo edit_digest() did not go back bit for bit to the pre-edit value (%s != %s)"
                         % (undo["undo_digest_after"], data["edit_before_sha256"]))
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"],
                         "at the end of the whole run the edit data did not go back to the moment of loading")
        self.assertEqual(undo["undo_product_sha256"], self.source_sha256,
                         "the product bytes after the undo differ from the source file bytes (%s != %s)"
                         % (undo["undo_product_sha256"], self.source_sha256))
        self.assertEqual(undo["undo_depth"], 1, "the undo changed the depth of the stack")
        self.assertEqual(undo["undo_cursor"], 0, "after the undo the cursor is not 0")
        self.assertEqual(undo["undo_top"], "", "after the undo the top of the stack should be empty (there is nothing left to undo)")
        self.assertEqual(undo["undo_record_calls"], delete["undo_record_calls"],
                         "the undo pushed onto the stack by itself (record was called one time too often)")
        print("[t17] criterion 1, carrier %s@%d: flat in the source %d / the frame-neighbour slot %d (gap %d); "
              "after the undo the product == the source %s"
              % (bone, frame, flat, slot, gap, self.source_sha256[:16]))

    def test_1_counterexample_the_inverse_operator_does_not_give_the_source_bytes_back(self):
        bone, frame = self.delete_bone, self.delete_frame
        key = next(item for item in tracks_of(self.parsed)[bone] if item["frame"] == frame)
        proc, data = self.undo_run("c1-inverse", [delkey_op(bone, frame),
                                                  setkey_op(bone, frame, translation_of(key),
                                                             rotation_of(key))])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        restored = op_of(data, 1)
        self.assertTrue(restored["ok"], "%r" % (restored["error"],))
        self.assertNotEqual(data["edit_after_sha256"], data["edit_before_sha256"],
                            "the inverse operator went bit-for-bit back to the pre-edit state => criterion 1 cannot tell the two candidates apart (it has no teeth)")
        self.assertNotEqual(restored["edit"]["product_sha256"], self.source_sha256,
                            "the product bytes of the inverse operator equal the source file => criterion 1 cannot tell the two candidates apart")
        print("[t17] criterion 1 counterexample (the inverse operator): flat in the source %d, the inverse "
              "operator puts it in the frame-neighbour slot %d => digest %s != %s"
              % (self.delete_flat, self.delete_slot, data["edit_after_sha256"][:16],
                 data["edit_before_sha256"][:16]))

    def test_1b_undo_of_the_last_frame_key_grows_the_range_back(self):
        frame = self.max_frame
        inspected = set(name for name, _rest in self.bone_lines)
        keys = [key for key in self.parsed["bones"]
                if key["frame"] == frame and key["bone"] in inspected]
        self.assertTrue(keys, "no record on frame %d lands in the model: criterion 1b has no target" % frame)
        target = min(keys, key=lambda key: key["file_record"])
        raw_block = raw_block_of(self.parsed, target)
        raw_sha256 = hashing.sha256_bytes(raw_block)
        self.assertTrue(raw_is_non_canonical(self.parsed, target),
                        "the original bytes of the last-frame record can be rebuilt canonically => the half of the payload that carries the original bytes has no target on this case")
        ops = [delkey_op(key["bone"], frame) for key in keys]
        proc, data = self.undo_run("c1b-lastframe", ops + ["undo"] * len(ops))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        delete = op_of(data, 0)
        last_delete = op_of(data, len(keys) - 1)
        self.assertTrue(delete["ok"], "%r" % (delete["error"],))
        self.assertTrue(last_delete["ok"], "%r" % (last_delete["error"],))
        self.assertLess(last_delete["max_frame_after"], frame, "after deleting the last-frame key the session did not recompute the range smaller")
        self.assertLess(last_delete["timeline_end_after"], frame, "the timeline end frame did not shrink with it")
        self.assertIn("raw_interp={len=64,sha256=%s}" % raw_sha256, delete["undo_top"],
                      "the payload on the top of the stack does not carry the original bytes of the source record "
                      "(the sha256 Python computed off the file = %s): %s"
                      % (raw_sha256, delete["undo_top"][-600:]))
        first_undo = op_of(data, len(ops))
        self.assertTrue(first_undo["ok"],
                        "the undo did not go through (is the frame <= max_frame bound back?): %r" % (first_undo["error"],))
        self.assertEqual(first_undo["max_frame_after"], frame, "max_frame did not grow back to the loaded value")
        self.assertEqual(first_undo["timeline_end_after"], frame, "timeline.end did not grow back to the loaded value")
        self.assertEqual(first_undo["timeline_end_after"], data["end"], "the live range disagrees with the loaded record")
        last_undo = op_of(data, -1)
        self.assertTrue(last_undo["ok"], "%r" % (last_undo["error"],))
        self.assertEqual(last_undo["undo_digest_after"], data["edit_before_sha256"], "the digest did not go back to the pre-edit state")
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"])
        self.assertEqual(last_undo["undo_product_sha256"], self.source_sha256, "the product bytes do not equal the source file")
        self.assertEqual(last_undo["undo_depth"], len(ops), "the depth is wrong")
        self.assertEqual(last_undo["undo_cursor"], 0)
        print("[t17] criterion 1b, last frame %d (%d records): max_frame after the delete %d -> after one "
              "undo %d; the sha256 of the source record's original bytes %s"
              % (frame, len(keys), last_delete["max_frame_after"], first_undo["max_frame_after"],
                 raw_sha256[:16]))

    def test_2_undo_of_an_insert_drops_the_track_it_created(self):
        ops = [setkey_op(self.insert_bone, 40, "1,2,3", "0,0,0,1"), "undo"]
        proc, data = self.undo_run("c2-insert-new-track", ops)
        insert, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(insert["ok"], "%r" % (insert["error"],))
        self.assertIn("track_created=1", insert["undo_top"],
                      "this insert created a new track, yet track_created is not 1 in the payload: \n %s" % insert["undo_top"])
        self.assertTrue(undo["ok"], "the undo did not go through: %r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "after the undo the digest did not come back (is an empty track left in bone_tracks?)")
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"])
        self.assertEqual(undo["undo_product_sha256"], self.source_sha256, "the product bytes do not equal the source file")
        print("[t17] criterion 2, new track %s@40: the digest after the undo %s == the load value"
              % (self.insert_bone, undo["undo_digest_after"][:16]))

    def test_2_control_group_insert_into_an_existing_track(self):
        bone = self.delete_bone
        occupied = set(key["frame"] for key in tracks_of(self.parsed)[bone])
        frame = next(candidate for candidate in range(1, self.max_frame + 1) if candidate not in occupied)
        ops = [setkey_op(bone, frame, "1,2,3", "0,0,0,1"), "undo"]
        proc, data = self.undo_run("c2-insert-existing-track", ops)
        insert, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(insert["ok"], "%r" % (insert["error"],))
        self.assertIn("track_created=0", insert["undo_top"], insert["undo_top"])
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "the control group did not go back to the pre-edit state (the criterion is out of focus here)")
        self.assertEqual(undo["undo_product_sha256"], self.source_sha256)
        print("[t17] criterion 2 control group %s@%d (the track already exists): the digest after the undo "
              "came back to the load value" % (bone, frame))

    def test_2_counterexample_only_deleting_the_key_leaves_the_empty_track_behind(self):
        proc, data = self.undo_run(
            "c2-inverse-new-track",
            [setkey_op(self.insert_bone, 40, "1,2,3", "0,0,0,1"), delkey_op(self.insert_bone, 40)])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertNotEqual(data["edit_after_sha256"], data["edit_before_sha256"],
                            "deleting only a key wiped out the new-track state too => track_created in the payload means nothing")
        bone = self.delete_bone
        occupied = set(key["frame"] for key in tracks_of(self.parsed)[bone])
        frame = next(candidate for candidate in range(1, self.max_frame + 1) if candidate not in occupied)
        proc2, data2 = self.undo_run("c2-inverse-existing-track",
                                     [setkey_op(bone, frame, "1,2,3", "0,0,0,1"), delkey_op(bone, frame)])
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(data2["edit_after_sha256"], data2["edit_before_sha256"],
                         "the control group (the track already existed) did not come back either => this negative case is not judging track_created")
        print("[t17] criterion 2 counterexample: the new track's digest %s != %s (the empty track is left "
              "behind); the control group %s == the load value"
              % (data["edit_after_sha256"][:16], data["edit_before_sha256"][:16],
                 data2["edit_after_sha256"][:16]))

    def test_3_undo_of_a_replace_restores_the_whole_record(self):
        bone, frame = self.replace_key["bone"], self.replace_key["frame"]
        raw_block = raw_block_of(self.parsed, self.replace_key)
        raw_sha256 = hashing.sha256_bytes(raw_block)
        self.assertTrue(raw_is_non_canonical(self.parsed, self.replace_key),
                        "the chosen record can be rebuilt canonically => the half of the payload that carries the original bytes has no target")
        ops = [setkey_op(bone, frame, "9,-9,9", "0,0,0,1"), "undo"]
        proc, data = self.undo_run("c3-replace-undo", ops)
        replace, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(replace["ok"], "%r" % (replace["error"],))
        self.assertNotEqual(replace["edit"]["before_sha256"], replace["edit"]["after_sha256"], "the criterion is not empty")
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"], "the digest did not go back to the pre-edit state")
        self.assertEqual(undo["undo_product_sha256"], self.source_sha256,
                         "after the undo the product bytes != the source file bytes (only the values were restored, not the whole record?)")
        self.assertIn("file_record=%d" % self.replace_key["file_record"], replace["undo_top"],
                      "the payload does not carry the source slot of this record: \n %s" % replace["undo_top"])
        self.assertIn("raw_interp={len=64,sha256=%s}" % raw_sha256, replace["undo_top"],
                      "the payload does not carry the original bytes of this record (Python worked out %s)" % raw_sha256)
        print("[t17] criterion 3 %s@%d: after the undo the product == the source %s; the sha256 of the "
              "record's original bytes %s"
              % (bone, frame, self.source_sha256[:16], raw_sha256[:16]))

    def test_4_restoring_goes_through_the_operator_too(self):
        proc, data = self.undo_run("c4-clean", [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1"), "undo"])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(op_of(data, 1)["ok"], "%r" % (op_of(data, 1)["error"],))
        proc2, data2 = self.undo_run("c4-bypass", [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1"), "undo"],
                                     env={"MMDM_RESTORE_BYPASS": "direct-write"})
        self.assertEqual(proc2.returncode, 1, "restoring straight past the operator gave rc=0: %s" % text_of(proc2))
        self.assertIsNotNone(data2)
        failing = op_of(data2, 1)
        self.assertFalse(failing["ok"], "the undo is still green after the injection: %r" % (failing,))
        self.assertIn("bypassed the only write-back seam", failing["error"], failing["error"])
        self.assertIn("motion_restore_record", failing["error"], failing["error"])
        self.assertIn("the edit data CHANGED", failing["error"], failing["error"])
        print("[t17] criterion 4, inject $MMDM_RESTORE_BYPASS=direct-write => rc=1 + it names it: %s"
              % failing["error"][:120])

    def test_5_adr_0009_holds_after_undo_the_world_is_rebuilt(self):
        bone, frame = self.replace_key["bone"], self.replace_key["frame"]
        key = self.replace_key
        proc_ref, ref = timeline_dump("c5-reference", self.model, self.source,
                                      "--profile", "none", "--scrub", str(frame))
        self.assertEqual(proc_ref.returncode, 0, text_of(proc_ref))
        reference_pose = ref["requests"][0]["frames"]["pose_sha256"]
        proc, data = self.undo_run("c5-edit-undo", [setkey_op(bone, frame, "9,-9,9", "0,0,0,1"), "undo"])
        edit, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["frame"], frame, "the visibility evidence of the undo is not on the frame that was edited")
        self.assertEqual(undo["bone_name"], bone)
        self.assertNotEqual(edit["pose_after_sha256"], reference_pose,
                            "after the edit the pose of that frame equals the source => this criterion is empty")
        self.assertEqual(undo["pose_after_sha256"], reference_pose,
                         "the pose after the undo differs from the pose another process reaches on that frame by "
                         "loading the source file (did the world not re-run from the start frame to it?)")
        self.assertTrue(undo["pose_changed"], "the pose of that frame did not change across the undo => the visibility evidence is empty")
        print("[t17] criterion 5 %s@%d: source %s / after the edit %s / after the undo %s"
              % (bone, frame, reference_pose[:16], edit["pose_after_sha256"][:16],
                 undo["pose_after_sha256"][:16]))


class ScrubDoesNotTouchTheStackTest(UndoCase):
    def test_6_scrub_four_segments(self):
        ops = [setkey_op(self.insert_bone, 40, "1,2,3", "0,0,0,1"),
               "scrub:100", "scrub:5", "scrub:100", "undo"]
        proc, data = self.undo_run("c6-four-segments", ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["violation"], "", data["violation"])
        edit = op_of(data, 0)
        self.assertTrue(edit["ok"], "%r" % (edit["error"],))
        top_after_edit = edit["undo_top"]
        self.assertTrue(top_after_edit, "after the edit the top of the stack is empty (the edit never went on the stack)")
        self.assertEqual(edit["undo_depth"], 1)
        self.assertEqual(edit["undo_cursor"], 1)
        self.assertEqual(edit["undo_record_calls"], 1, "one edit should mean exactly one record()")
        self.assertEqual(edit["undo_dangling_deltas"], 0, "a delta landed outside the transaction")
        for index, op in enumerate(data["results"][1:4], start=1):
            self.assertEqual(op["kind"], "scrub", "op %d is not a scrub: %r" % (index, op["kind"]))
            self.assertTrue(op["ok"], "%r" % (op["error"],))
            self.assertFalse(op["edit"]["wrote_edit"], "the scrub wrote edit data: %r" % (op,))
            self.assertEqual(op["undo_depth"], 1, "scrub leg %d changed the depth of the stack" % index)
            self.assertEqual(op["undo_cursor"], 1, "scrub leg %d moved the cursor" % index)
            self.assertEqual(op["undo_top"], top_after_edit, "scrub leg %d changed the bytes on the top of the stack" % index)
            self.assertEqual(op["undo_record_calls"], 1, "scrub leg %d called record() one time too often" % index)
            self.assertEqual(op["undo_dangling_deltas"], 0, "scrub leg %d left a delta outside the transaction" % index)
        undo = op_of(data, 4)
        self.assertEqual(undo["undo_top_before"], top_after_edit, "after the scrub the top of the stack changed")
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"], "the undo did not go back to the pre-edit state")
        print("[t17] criterion 6, four scrub legs: depth 1/1/1/1, cursor 1/1/1/1, record_calls 1/1/1/1, "
              "the %d bytes on the top of the stack are the same word for word in all four legs; "
              "the undo still works after the four legs" % len(top_after_edit))

    def test_6_pure_timeline_scrub_leaves_the_stack_empty(self):
        proc, data = timeline_dump("c6-timeline-scrub", self.model, self.source,
                                   "--profile", "none", "--scrub", "100,5,100")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["schema"], TIMELINE_SCHEMA)
        self.assertTrue(data["edit_unchanged"], "the scrub changed the edit data")
        self.assertEqual(data["undo_depth"], 0, "the scrub pushed something onto the stack")
        self.assertEqual(data["undo_cursor"], 0, "the scrub moved the cursor")
        self.assertEqual(data["undo_record_calls"], 0, "the scrub called record()")
        self.assertEqual(data["undo_dangling_deltas"], 0)
        self.assertEqual(data["edit_graph"], "graph=absent")
        print("[t17] criterion 6, pure scrub 100,5,100: undo_depth=0 cursor=0 record_calls=0 (requests=%d)"
              % len(data["requests"]))

    def test_6_the_write_edit_injection_is_still_caught_and_does_not_enter_the_stack(self):
        proc, data = timeline_dump("c6-write-edit-injection", self.model, self.source,
                                   "--profile", "none", "--scrub", "2",
                                   env={"MMDM_TIMELINE_WRITE_EDIT": "2"})
        self.assertEqual(proc.returncode, 1, "the criterion did not go red after the injection: %s" % text_of(proc))
        self.assertFalse(data["edit_unchanged"], "the injection wrote a key, yet the digest did not change")
        self.assertIn("the scrub WROTE EDIT DATA", data["error"] + text_of(proc),
                      data["error"])
        self.assertEqual(data["undo_depth"], 0, "the direct-write path went onto the undo stack")
        self.assertEqual(data["undo_record_calls"], 0, "the direct-write path called record()")
        print("[t17] criterion 6, inject MMDM_TIMELINE_WRITE_EDIT=2: rc=1 (digest %s -> %s), and the stack "
              "is still 0/0"
              % (data["edit_before_sha256"][:16], data["edit_after_sha256"][:16]))


class TransactionBoundaryTest(UndoCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        probe, data = gizmo_dump("c7-probe", ["pick:600,150", "hit:translate:640,150"], model=cls.model)
        if data is None:
            raise AssertionError("the geometry probe did not land in the JSON: %s" % text_of(probe))
        midpoint = None
        for candidate in data["results"][1]["handle_hit"]["candidates"]:
            if candidate["name"] == "translate_x":
                start, end = candidate["screen_a"], candidate["screen_b"]
                midpoint = (int(round((start[0] + end[0]) / 2.0)), int(round((start[1] + end[1]) / 2.0)))
        if midpoint is None:
            raise AssertionError("the probe has no translate_x candidate: %r" % (data["results"][1],))
        cls.press = midpoint

    def grab_ops(self):
        x, y = self.press
        return ["pick:600,150", "grab:translate:world:axis:0:%d,%d:%d,%d" % (x, y, x + 100, y)]

    def test_7_one_gesture_is_one_transaction(self):
        proc, data = self.undo_run("c7-grab", self.grab_ops(), motion=None)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["violation"], "", data["violation"])
        self.assertEqual(seam_calls(data), 1, "the seam was called %d times in one gesture" % seam_calls(data))
        grab = op_of(data, 1)
        self.assertEqual(grab["kind"], "grab")
        self.assertTrue(grab["edit"]["attempted"], "the grab did not reach the seam")
        self.assertTrue(grab["edit"]["wrote_edit"], "the grab wrote nothing at all? %r" % (grab["edit"],))
        self.assertEqual(grab["undo_depth"], 1, "one gesture is not one transaction (depth=%d)" % grab["undo_depth"])
        self.assertEqual(grab["undo_cursor"], 1)
        self.assertEqual(grab["undo_record_calls"], 1, "record() was called %d times in one gesture"
                         % grab["undo_record_calls"])
        self.assertEqual(grab["undo_dangling_deltas"], 0, "a delta landed outside the transaction")
        print("[t17] criterion 7 grab: the seam was called %d times, depth=1, record_calls=1 (pixel %s)"
              % (seam_calls(data), self.press))

    def test_7_undo_and_redo_move_the_cursor_only(self):
        ops = self.grab_ops() + ["undo", "redo"]
        proc, data = self.undo_run("c7-grab-undo-redo", ops, motion=None)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        grab, undo, redo = op_of(data, 1), op_of(data, 2), op_of(data, 3)
        top_after_grab = grab["undo_top"]
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_depth"], 1, "the undo pushed onto the stack by itself (depth=%d)" % undo["undo_depth"])
        self.assertEqual(undo["undo_cursor"], 0)
        self.assertEqual(undo["undo_top"], "", "after the undo the top of the stack should be empty")
        self.assertEqual(undo["undo_record_calls"], grab["undo_record_calls"], "the undo called record()")
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"], "the undo did not go back to the load digest")
        self.assertTrue(redo["ok"], "%r" % (redo["error"],))
        self.assertEqual(redo["undo_depth"], 1, "the redo pushed onto the stack by itself")
        self.assertEqual(redo["undo_cursor"], 1)
        self.assertEqual(redo["undo_top"], top_after_grab, "the bytes on the top of the stack after the redo differ from the original")
        self.assertEqual(redo["undo_digest_after"], undo["undo_digest_before"], "the redo did not go back to the digest from before the undo")
        self.assertEqual(redo["undo_record_calls"], grab["undo_record_calls"], "the redo called record()")
        print("[t17] criterion 7 undo/redo: depth always 1, record_calls always %d, the %d bytes on the top of "
              "the stack came back word for word"
              % (grab["undo_record_calls"], len(top_after_grab)))

    def test_7_a_no_op_gesture_does_not_push_an_entry(self):
        translation, rotation = "1,2,3", "0,0,0,1"
        ops = [setkey_op(self.delete_bone, 2, translation, rotation),
               setkey_op(self.delete_bone, 2, translation, rotation)]
        proc, data = self.undo_run("c7-noop", ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = op_of(data, 0), op_of(data, 1)
        self.assertTrue(first["edit"]["wrote_edit"], "the first edit wrote nothing")
        self.assertFalse(second["edit"]["wrote_edit"], "the second edit actually changed something: %r" % (second["edit"],))
        self.assertEqual(second["undo_depth"], 1, "a no-op was pushed into the history as well (depth=%d)" % second["undo_depth"])
        self.assertEqual(second["undo_cursor"], 1)
        self.assertEqual(second["undo_record_calls"], 1, "the no-op called record()")
        self.assertEqual(second["undo_top"], first["undo_top"], "the no-op changed the top of the stack")
        print("[t17] criterion 7 no-op: depth 1 (no empty record entered the history), record_calls always 1")


class AppendixTest(UndoCase):
    def test_appendix_1_the_encode_step_does_not_touch_the_stack(self):
        ops = [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1"),
               delkey_op(self.delete_bone, self.delete_frame),
               "undo", "undo"]
        proc, data = self.undo_run("a1-encode-does-not-push", ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = op_of(data, 0), op_of(data, 1)
        self.assertGreater(first["edit"]["product_bytes"], 0, "the edit encoded no product bytes")
        self.assertGreater(second["edit"]["product_bytes"], 0, "the edit encoded no product bytes")
        self.assertEqual(second["undo_depth"], 2, "two edits should be two history entries (depth=%d)" % second["undo_depth"])
        self.assertEqual(second["undo_record_calls"], 2, "the encode / write step called record() one time too often")
        self.assertEqual(second["undo_dangling_deltas"], 0, "a delta landed outside the transaction")
        for index in (2, 3):
            self.assertTrue(op_of(data, index)["ok"], "%r" % (op_of(data, index)["error"],))
        self.assertEqual(op_of(data, 3)["undo_cursor"], 0)
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"], "two undos did not go back to the load digest")
        self.assertEqual(op_of(data, 3)["undo_record_calls"], 2, "the undo / encode path moved the record counter")
        print("[t17] appendix 1, two edits + two undos: depth 2, record_calls always 2, dangling 0, the "
              "digest came back to the load value")

    def test_appendix_2_load_is_a_new_session_with_an_empty_stack(self):
        proc, data = self.undo_run("a2-first-session",
                                   [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1")])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["undo_depth"], 1, "the positive control failed: the edit did not get onto the stack")
        proc2, data2 = self.undo_run("a2-second-session", ["undo"])
        self.assertEqual(proc2.returncode, 1, text_of(proc2))
        first = op_of(data2, 0)
        self.assertFalse(first["ok"], "there is something to undo in a new session: %r" % (first,))
        self.assertIn("there is nothing to ", first["undo_problem"], first["undo_problem"])
        self.assertEqual(first["undo_depth"], 0, "the stack of the new session is not empty (does the history cross sessions?)")
        self.assertEqual(first["undo_cursor"], 0)
        self.assertEqual(first["undo_top"], "")
        proc3, data3 = timeline_dump("a2-shrink-load-time", self.model, self.source,
                                     "--profile", "none", "--scrub", "0",
                                     env={"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1"})
        self.assertEqual(proc3.returncode, 0, text_of(proc3))
        self.assertGreaterEqual(data3["undo_depth"], 1,
                                "the edit during the load did not get onto the stack => the depth=0 above does not show a new "
                                "session")
        print("[t17] appendix 2, the undo in a fresh process: depth 0 + it names it; an edit during the load "
              "(the shrink injection) depth=%d"
              % data3["undo_depth"])

    def test_appendix_3_the_applicable_range_is_named_when_the_carrier_is_not_reproducible(self):
        cam = mmd_authored(*CAM_REL)
        proc, data = gizmo_dump("a3-cam-authored", [setkey_op("センター", 2, "1,2,3", "0,0,0,1"), "undo"],
                                model=self.model, motion=cam)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data)
        edit, undo = op_of(data, 0), op_of(data, 1)
        self.assertTrue(edit["ok"], "%r" % (edit["error"],))
        self.assertTrue(edit["edit"]["carrier_not_reproducible"],
                        "this file is not reproducible, yet the session did not name it: %r" % (edit["edit"]["carrier_checked"],))
        self.assertIn("motion_edit.source_not_reproducible", edit["edit"]["carrier_problem"])
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "the digest inside the session did not go back to the pre-edit value")
        self.assertNotEqual(undo["undo_product_sha256"], file_sha256(cam),
                            "a carrier that is not reproducible gave product bytes bit-for-bit identical to the source "
                            "file -- so that applicability range would have to be rewritten")
        print("[t17] appendix 3 cam-authored.vmd: the session digest came back (%s), while the product %d "
              "bytes sha256=%s != the source file %d bytes %s"
              " (the first difference is byte 367; getting back bit for bit only holds inside the session)"
              % (undo["undo_digest_after"][:16], undo["undo_product_bytes"],
                 undo["undo_product_sha256"][:16], os.path.getsize(cam), file_sha256(cam)[:16]))


class EditDigestCoverageTest(unittest.TestCase):
    def test_scene_camera_track_is_in_the_digest(self):
        os.makedirs(TMP, exist_ok=True)
        parsed = read_vmd(PENDULUM_VMD)
        self.assertGreaterEqual(len(parsed["cameras"]), 1, "this fixture has not a single camera key: the criterion has no target")
        original = os.path.join(TMP, "digest-camera-original.vmd")
        control = os.path.join(TMP, "digest-camera-control.vmd")
        edited = os.path.join(TMP, "digest-camera-edited.vmd")
        shutil.copyfile(PENDULUM_VMD, original)
        shutil.copyfile(PENDULUM_VMD, control)
        data = bytearray(parsed["bytes"])
        record = parsed["cameras"][0]["record_offset"]
        old = struct.unpack_from("<f", data, record + 4)[0]
        struct.pack_into("<f", data, record + 4, old + 5.0)
        with open(edited, "wb") as handle:
            handle.write(bytes(data))
        proc_a, dump_a = timeline_dump("digest-camera-a", PENDULUM_PMX, original, "--scrub", "0")
        proc_b, dump_b = timeline_dump("digest-camera-b", PENDULUM_PMX, control, "--scrub", "0")
        proc_c, dump_c = timeline_dump("digest-camera-c", PENDULUM_PMX, edited, "--scrub", "0")
        for proc in (proc_a, proc_b, proc_c):
            self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(dump_b["edit_before_sha256"], dump_a["edit_before_sha256"],
                         "the byte-for-byte copy gave a different digest => the control of the criterion is broken")
        self.assertNotEqual(dump_c["edit_before_sha256"], dump_a["edit_before_sha256"],
                            "only one float of the camera block changed, yet the digest did not => "
                            "Scene::camera_keyframes is not in the digest (the gap of ticket 16 section 16.6 is back)")
        self.assertEqual(dump_a["edit_graph"], "graph=absent", "the graph cell is not the named value")
        print("[t17] digest 1: the original %s / the byte-for-byte copy %s / one camera key changed %s"
              % (dump_a["edit_before_sha256"][:16], dump_b["edit_before_sha256"][:16],
                 dump_c["edit_before_sha256"][:16]))

    def test_the_graph_slot_is_named_and_the_ticket_15_literal_is_rerecorded(self):
        proc, data = timeline_dump("digest-pendulum-scrub5", PENDULUM_PMX, PENDULUM_VMD,
                                   "--scrub", "5")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["edit_graph"], "graph=absent",
                         "the graph cell is not the named value: %r" % (data["edit_graph"],))
        self.assertEqual(data["edit_before_sha256"], PENDULUM_EDIT_DIGEST_AFTER_TICKET_17,
                         "the value re-recorded by the ticket 15 line disagrees with the measurement: %s" % data["edit_before_sha256"])
        self.assertEqual(data["edit_after_sha256"], PENDULUM_EDIT_DIGEST_AFTER_TICKET_17)
        self.assertTrue(data["edit_unchanged"])
        self.assertEqual(data["undo_depth"], 0)
        print("[t17] digest 2+3: edit_digest() = %s (the old value e6cd3286… was superseded by ticket 17 "
              "commit 1), edit_graph=%s"
              % (data["edit_before_sha256"][:16], data["edit_graph"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
