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

TMP = os.path.join(ROOT, "build", "test-tmp", "t17-undo")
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
            "库内的真实 MMD 产物不在：%s —— 它随仓库走（assets/mmd-authored/，票 48 入库、票 52 起"
            "消费者读这里，不再读 .dsh/ground/collect2/）。缺了 = 这棵树不完整 ⇒ **红**（不是 skip）。"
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
    timeout = kwargs.pop("timeout", 1800)
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def run_cli(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 1800)
    if kwargs:
        raise TypeError("run_cli 收到多余的关键字参数：%r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("缺 %s；补：mise run build" % CLI)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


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
    path = os.path.join(TMP, name + ".json")
    if os.path.exists(path):
        os.remove(path)
    proc = run_gui("timeline_dump", "--output", path, "--model", model, "--motion", motion, *extra, env=env)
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
        raise AssertionError("这份动作不是 VMD 0002：%s" % path)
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
        raise AssertionError("这份动作里没有'源槽位与帧邻居槽位差 >= %d'的记录：判据 1 没有分辨力"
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
    raise AssertionError("这份动作里没有'原字节装不进规范重建、且源槽位离帧邻居很远'的记录："
                         "the half of the payload that carries the original bytes has no target")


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
        raise AssertionError("mmdm inspect 没有列出骨骼：" + text_of(proc))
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
        self.assertIsNotNone(data, "没有落到 JSON：%s" % text_of(proc))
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
        self.assertTrue(delete["ok"], "删键那一步没成：%r" % (delete["error"],))
        self.assertNotEqual(delete["edit"]["before_sha256"], delete["edit"]["after_sha256"],
                            "the edit did not change the edit data => this criterion is empty")
        self.assertTrue(undo["ok"], "撤销没成：%r" % (undo["error"],))
        self.assertEqual(undo["undo_top_before"], delete["undo_top"],
                         "the undo did not take the top of the stack of **that** transaction")
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "撤销之后 edit_digest() 没有逐位回到编辑前（%s != %s）"
                         % (undo["undo_digest_after"], data["edit_before_sha256"]))
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"],
                         "at the end of the whole run the edit data did not go back to the moment of loading")
        self.assertEqual(undo["undo_product_sha256"], self.source_sha256,
                         "撤销之后的产品字节 != 源文件字节（%s != %s）"
                         % (undo["undo_product_sha256"], self.source_sha256))
        self.assertEqual(undo["undo_depth"], 1, "the undo changed the depth of the stack")
        self.assertEqual(undo["undo_cursor"], 0, "after the undo the cursor is not 0")
        self.assertEqual(undo["undo_top"], "", "after the undo the top of the stack should be empty (there is nothing left to undo)")
        self.assertEqual(undo["undo_record_calls"], delete["undo_record_calls"],
                         "the undo pushed onto the stack by itself (record was called one time too often)")
        print("[t17] 判据1 载体 %s@%d：源里扁平 %d / 帧邻居槽位 %d（差 %d）；撤销后产品 == 源 %s"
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
        print("[t17] 判据1 反例（逆算子）：源里扁平 %d，逆算子把它摆到帧邻居槽位 %d ⇒ 摘要 %s != %s"
              % (self.delete_flat, self.delete_slot, data["edit_after_sha256"][:16],
                 data["edit_before_sha256"][:16]))

    def test_1b_undo_of_the_last_frame_key_grows_the_range_back(self):
        frame = self.max_frame
        inspected = set(name for name, _rest in self.bone_lines)
        keys = [key for key in self.parsed["bones"]
                if key["frame"] == frame and key["bone"] in inspected]
        self.assertTrue(keys, "末帧 %d 上没有一条记录落在模型里：判据 1b 没有靶" % frame)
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
                      "栈顶的载荷里没有源记录的原字节（Python 从盘上算出来的 sha256 = %s）：%s"
                      % (raw_sha256, delete["undo_top"][-600:]))
        first_undo = op_of(data, len(ops))
        self.assertTrue(first_undo["ok"],
                        "撤销没成（frame <= max_frame 那条界回来了？）：%r" % (first_undo["error"],))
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
        print("[t17] 判据1b 末帧 %d（%d 条记录）：删后 max_frame %d -> 一次撤销后 %d；源记录原字节 sha256 %s"
              % (frame, len(keys), last_delete["max_frame_after"], first_undo["max_frame_after"],
                 raw_sha256[:16]))

    def test_2_undo_of_an_insert_drops_the_track_it_created(self):
        ops = [setkey_op(self.insert_bone, 40, "1,2,3", "0,0,0,1"), "undo"]
        proc, data = self.undo_run("c2-insert-new-track", ops)
        insert, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(insert["ok"], "%r" % (insert["error"],))
        self.assertIn("track_created=1", insert["undo_top"],
                      "这次插入建了一条新轨，可载荷里 track_created 不是 1：\n%s" % insert["undo_top"])
        self.assertTrue(undo["ok"], "撤销没成：%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "after the undo the digest did not come back (is an empty track left in bone_tracks?)")
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"])
        self.assertEqual(undo["undo_product_sha256"], self.source_sha256, "the product bytes do not equal the source file")
        print("[t17] 判据2 新建轨 %s@40：撤销后摘要 %s == 装载值" % (self.insert_bone, undo["undo_digest_after"][:16]))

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
        print("[t17] 判据2 控制组 %s@%d（轨已存在）：撤销后摘要回到装载值" % (bone, frame))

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
        print("[t17] 判据2 反例：新建轨 摘要 %s != %s（空轨留下）；控制组 %s == 装载值"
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
                      "载荷里没有这条记录的源槽位：\n%s" % replace["undo_top"])
        self.assertIn("raw_interp={len=64,sha256=%s}" % raw_sha256, replace["undo_top"],
                      "载荷里没有这条记录的原字节（Python 算出来 %s）" % raw_sha256)
        print("[t17] 判据3 %s@%d：撤销后产品 == 源 %s；记录原字节 sha256 %s"
              % (bone, frame, self.source_sha256[:16], raw_sha256[:16]))

    def test_4_restoring_goes_through_the_operator_too(self):
        proc, data = self.undo_run("c4-clean", [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1"), "undo"])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(op_of(data, 1)["ok"], "%r" % (op_of(data, 1)["error"],))
        proc2, data2 = self.undo_run("c4-bypass", [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1"), "undo"],
                                     env={"MMDM_RESTORE_BYPASS": "direct-write"})
        self.assertEqual(proc2.returncode, 1, "绕过算子直接恢复居然 rc=0：%s" % text_of(proc2))
        self.assertIsNotNone(data2)
        failing = op_of(data2, 1)
        self.assertFalse(failing["ok"], "注入之后撤销还是绿的：%r" % (failing,))
        self.assertIn("bypassed the only write-back seam", failing["error"], failing["error"])
        self.assertIn("motion_restore_record", failing["error"], failing["error"])
        self.assertIn("the edit data CHANGED", failing["error"], failing["error"])
        print("[t17] 判据4 注入 $MMDM_RESTORE_BYPASS=direct-write ⇒ rc=1 + 点名：%s"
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
                         "撤销之后那一帧的姿态 != 另一个进程装载源文件跑到同一帧的姿态"
                         "(did the world not re-run from the start frame to it?)")
        self.assertTrue(undo["pose_changed"], "the pose of that frame did not change across the undo => the visibility evidence is empty")
        print("[t17] 判据5 %s@%d：源 %s / 编辑后 %s / 撤销后 %s"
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
            self.assertEqual(op["kind"], "scrub", "op %d 不是擦洗：%r" % (index, op["kind"]))
            self.assertTrue(op["ok"], "%r" % (op["error"],))
            self.assertFalse(op["edit"]["wrote_edit"], "擦洗写进了编辑数据：%r" % (op,))
            self.assertEqual(op["undo_depth"], 1, "第 %d 段擦洗把栈的层数动了" % index)
            self.assertEqual(op["undo_cursor"], 1, "第 %d 段擦洗把游标动了" % index)
            self.assertEqual(op["undo_top"], top_after_edit, "第 %d 段擦洗改了栈顶内容" % index)
            self.assertEqual(op["undo_record_calls"], 1, "第 %d 段擦洗多叫了一次 record()" % index)
            self.assertEqual(op["undo_dangling_deltas"], 0, "第 %d 段擦洗有 delta 落在事务外" % index)
        undo = op_of(data, 4)
        self.assertEqual(undo["undo_top_before"], top_after_edit, "after the scrub the top of the stack changed")
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"], "the undo did not go back to the pre-edit state")
        print("[t17] 判据6 四段：depth 1/1/1/1、cursor 1/1/1/1、record_calls 1/1/1/1、栈顶 %d 字节四段逐字相同；"
              "四段之后撤销仍然生效" % len(top_after_edit))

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
        print("[t17] 判据6 纯擦洗 100,5,100：undo_depth=0 cursor=0 record_calls=0（requests=%d）"
              % len(data["requests"]))

    def test_6_the_write_edit_injection_is_still_caught_and_does_not_enter_the_stack(self):
        proc, data = timeline_dump("c6-write-edit-injection", self.model, self.source,
                                   "--profile", "none", "--scrub", "2",
                                   env={"MMDM_TIMELINE_WRITE_EDIT": "2"})
        self.assertEqual(proc.returncode, 1, "注入之后没有判红：%s" % text_of(proc))
        self.assertFalse(data["edit_unchanged"], "the injection wrote a key, yet the digest did not change")
        self.assertIn("the scrub WROTE EDIT DATA", data["error"] + text_of(proc),
                      data["error"])
        self.assertEqual(data["undo_depth"], 0, "the direct-write path went onto the undo stack")
        self.assertEqual(data["undo_record_calls"], 0, "the direct-write path called record()")
        print("[t17] 判据6 注入 MMDM_TIMELINE_WRITE_EDIT=2：rc=1（摘要 %s -> %s），而栈仍然是 0/0"
              % (data["edit_before_sha256"][:16], data["edit_after_sha256"][:16]))


class TransactionBoundaryTest(UndoCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        probe, data = gizmo_dump("c7-probe", ["pick:600,150", "hit:translate:640,150"], model=cls.model)
        if data is None:
            raise AssertionError("几何探针没有落到 JSON：%s" % text_of(probe))
        midpoint = None
        for candidate in data["results"][1]["handle_hit"]["candidates"]:
            if candidate["name"] == "translate_x":
                start, end = candidate["screen_a"], candidate["screen_b"]
                midpoint = (int(round((start[0] + end[0]) / 2.0)), int(round((start[1] + end[1]) / 2.0)))
        if midpoint is None:
            raise AssertionError("探针里没有 translate_x 候选：%r" % (data["results"][1],))
        cls.press = midpoint

    def grab_ops(self):
        x, y = self.press
        return ["pick:600,150", "grab:translate:world:axis:0:%d,%d:%d,%d" % (x, y, x + 100, y)]

    def test_7_one_gesture_is_one_transaction(self):
        proc, data = self.undo_run("c7-grab", self.grab_ops(), motion=None)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["violation"], "", data["violation"])
        self.assertEqual(seam_calls(data), 1, "一次手势里缝被调用了 %d 次" % seam_calls(data))
        grab = op_of(data, 1)
        self.assertEqual(grab["kind"], "grab")
        self.assertTrue(grab["edit"]["attempted"], "the grab did not reach the seam")
        self.assertTrue(grab["edit"]["wrote_edit"], "grab 什么都没写？%r" % (grab["edit"],))
        self.assertEqual(grab["undo_depth"], 1, "一次手势不是一条事务（depth=%d）" % grab["undo_depth"])
        self.assertEqual(grab["undo_cursor"], 1)
        self.assertEqual(grab["undo_record_calls"], 1, "一次手势里 record() 被叫了 %d 次"
                         % grab["undo_record_calls"])
        self.assertEqual(grab["undo_dangling_deltas"], 0, "a delta landed outside the transaction")
        print("[t17] 判据7 grab：缝调用 %d 次、depth=1、record_calls=1（像素 %s）"
              % (seam_calls(data), self.press))

    def test_7_undo_and_redo_move_the_cursor_only(self):
        ops = self.grab_ops() + ["undo", "redo"]
        proc, data = self.undo_run("c7-grab-undo-redo", ops, motion=None)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        grab, undo, redo = op_of(data, 1), op_of(data, 2), op_of(data, 3)
        top_after_grab = grab["undo_top"]
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_depth"], 1, "撤销自己压了一条（depth=%d）" % undo["undo_depth"])
        self.assertEqual(undo["undo_cursor"], 0)
        self.assertEqual(undo["undo_top"], "", "after the undo the top of the stack should be empty")
        self.assertEqual(undo["undo_record_calls"], grab["undo_record_calls"], "撤销调了 record()")
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"], "撤销没有回到装载摘要")
        self.assertTrue(redo["ok"], "%r" % (redo["error"],))
        self.assertEqual(redo["undo_depth"], 1, "重做自己压了一条")
        self.assertEqual(redo["undo_cursor"], 1)
        self.assertEqual(redo["undo_top"], top_after_grab, "重做之后栈顶字节与当初不同")
        self.assertEqual(redo["undo_digest_after"], undo["undo_digest_before"], "重做没有回到撤销前的摘要")
        self.assertEqual(redo["undo_record_calls"], grab["undo_record_calls"], "重做调了 record()")
        print("[t17] 判据7 undo/redo：depth 恒 1、record_calls 恒 %d、栈顶 %d 字节逐字回来"
              % (grab["undo_record_calls"], len(top_after_grab)))

    def test_7_a_no_op_gesture_does_not_push_an_entry(self):
        translation, rotation = "1,2,3", "0,0,0,1"
        ops = [setkey_op(self.delete_bone, 2, translation, rotation),
               setkey_op(self.delete_bone, 2, translation, rotation)]
        proc, data = self.undo_run("c7-noop", ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = op_of(data, 0), op_of(data, 1)
        self.assertTrue(first["edit"]["wrote_edit"], "第一次编辑没有写")
        self.assertFalse(second["edit"]["wrote_edit"], "第二次编辑居然改了东西：%r" % (second["edit"],))
        self.assertEqual(second["undo_depth"], 1, "no-op 也被压进了历史（depth=%d）" % second["undo_depth"])
        self.assertEqual(second["undo_cursor"], 1)
        self.assertEqual(second["undo_record_calls"], 1, "no-op 调了 record()")
        self.assertEqual(second["undo_top"], first["undo_top"], "no-op 改了栈顶")
        print("[t17] 判据7 no-op：depth 1（没有空记录进历史）、record_calls 恒 1")


class AppendixTest(UndoCase):
    def test_appendix_1_the_encode_step_does_not_touch_the_stack(self):
        ops = [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1"),
               delkey_op(self.delete_bone, self.delete_frame),
               "undo", "undo"]
        proc, data = self.undo_run("a1-encode-does-not-push", ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = op_of(data, 0), op_of(data, 1)
        self.assertGreater(first["edit"]["product_bytes"], 0, "编辑没有编出产品字节")
        self.assertGreater(second["edit"]["product_bytes"], 0, "编辑没有编出产品字节")
        self.assertEqual(second["undo_depth"], 2, "两条编辑应当是两条历史（depth=%d）" % second["undo_depth"])
        self.assertEqual(second["undo_record_calls"], 2, "编码/写盘那一步多叫了 record()")
        self.assertEqual(second["undo_dangling_deltas"], 0, "有 delta 落在事务外")
        for index in (2, 3):
            self.assertTrue(op_of(data, index)["ok"], "%r" % (op_of(data, index)["error"],))
        self.assertEqual(op_of(data, 3)["undo_cursor"], 0)
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"], "两次撤销没有回到装载摘要")
        self.assertEqual(op_of(data, 3)["undo_record_calls"], 2, "撤销/编码路径动了 record 计数")
        print("[t17] 附① 两次编辑 + 两次撤销：depth 2、record_calls 恒 2、dangling 0、摘要回到装载值")

    def test_appendix_2_load_is_a_new_session_with_an_empty_stack(self):
        proc, data = self.undo_run("a2-first-session",
                                   [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1")])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["undo_depth"], 1, "正控失败：编辑没有进栈")
        proc2, data2 = self.undo_run("a2-second-session", ["undo"])
        self.assertEqual(proc2.returncode, 1, text_of(proc2))
        first = op_of(data2, 0)
        self.assertFalse(first["ok"], "新会话里居然有东西可撤销：%r" % (first,))
        self.assertIn("there is nothing to ", first["undo_problem"], first["undo_problem"])
        self.assertEqual(first["undo_depth"], 0, "新会话的栈不是空的（历史跨会话了？）")
        self.assertEqual(first["undo_cursor"], 0)
        self.assertEqual(first["undo_top"], "")
        proc3, data3 = timeline_dump("a2-shrink-load-time", self.model, self.source,
                                     "--profile", "none", "--scrub", "0",
                                     env={"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1"})
        self.assertEqual(proc3.returncode, 0, text_of(proc3))
        self.assertGreaterEqual(data3["undo_depth"], 1,
                                "装载期的编辑没有进栈 ⇒ 上面那个 depth=0 说明不了'新会话'")
        print("[t17] 附② 新进程的 undo：depth 0 + 点名；装载期编辑（shrink 注入）depth=%d"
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
                        "这份文件不可复现，会话却没有点名：%r" % (edit["edit"]["carrier_checked"],))
        self.assertIn("motion_edit.source_not_reproducible", edit["edit"]["carrier_problem"])
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "会话内的摘要没有回到编辑前")
        self.assertNotEqual(undo["undo_product_sha256"], file_sha256(cam),
                            "不可复现的载体居然给出了与源文件逐位相同的产品字节 —— 那这条适用域就该重写")
        print("[t17] 附③ cam-authored.vmd：会话摘要回来（%s），而产品 %d 字节 sha256=%s != 源文件 %d 字节 %s"
              "（首差 byte 367；逐位回到过去只在会话内成立）"
              % (undo["undo_digest_after"][:16], undo["undo_product_bytes"],
                 undo["undo_product_sha256"][:16], os.path.getsize(cam), file_sha256(cam)[:16]))


class EditDigestCoverageTest(unittest.TestCase):
    def test_scene_camera_track_is_in_the_digest(self):
        os.makedirs(TMP, exist_ok=True)
        parsed = read_vmd(PENDULUM_VMD)
        self.assertGreaterEqual(len(parsed["cameras"]), 1, "这份夹具里一个相机键都没有：判据没有靶")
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
                         "逐字节副本给出了不同的摘要 ⇒ 判据的对照坏了")
        self.assertNotEqual(dump_c["edit_before_sha256"], dump_a["edit_before_sha256"],
                            "只改了相机段的一个 float，摘要却不变 ⇒ Scene::camera_keyframes 没进摘要"
                            "（票 16 §16.6 的那个缺口又回来了）")
        self.assertEqual(dump_a["edit_graph"], "graph=absent", "图那一格不是点名的取值")
        print("[t17] 摘要①：原 %s / 逐字节副本 %s / 改一个相机键 %s"
              % (dump_a["edit_before_sha256"][:16], dump_b["edit_before_sha256"][:16],
                 dump_c["edit_before_sha256"][:16]))

    def test_the_graph_slot_is_named_and_the_ticket_15_literal_is_rerecorded(self):
        proc, data = timeline_dump("digest-pendulum-scrub5", PENDULUM_PMX, PENDULUM_VMD,
                                   "--scrub", "5")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["edit_graph"], "graph=absent",
                         "图那一格不是点名的取值：%r" % (data["edit_graph"],))
        self.assertEqual(data["edit_before_sha256"], PENDULUM_EDIT_DIGEST_AFTER_TICKET_17,
                         "票 15 那一行重记的新值与实测不一致：%s" % data["edit_before_sha256"])
        self.assertEqual(data["edit_after_sha256"], PENDULUM_EDIT_DIGEST_AFTER_TICKET_17)
        self.assertTrue(data["edit_unchanged"])
        self.assertEqual(data["undo_depth"], 0)
        print("[t17] 摘要②③：edit_digest() = %s（旧值 e6cd3286… 由票 17 提交 1 取代）、edit_graph=%s"
              % (data["edit_before_sha256"][:16], data["edit_graph"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
