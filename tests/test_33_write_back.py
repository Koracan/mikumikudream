#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""削过（票 20）：22 条里删了 7 条。①「源文件是 111 根骨、最大帧 620」与「新的最大帧不是猜的」是夹具前提
②「插入一条新键与 CLI 逐字节相同」与替/删两条是同一个事实（同一次编辑两条路给同一批字节），已经两条各一路
③「这道缝用的是交互入口」判的是日志里一句 "interactive entry" ④「GUI 的 before/after 世界矩阵等于 CLI 那句
world=(...) -> (...)」钉的是命令行那条日志的写法 ⑤「加载记录与活区间都看得见」是 recompute 那条已经读过的三格
⑥「只转不动的拖拽只写旋转」名不副实：它只判了 status 与字节数，与「一次拖拽落进同一道缝」重复。
留下的 15 条判的是盘上的字节（GUI 与 CLI 两条路逐字节相同、no-op 不写、输入文件不动）与产品自报的格子。"""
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

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from ground_truth import require_miku  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t33-write-back")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
DUMP_SCHEMA = "mmdm_gui.gizmo.dump/2"
SET_OPERATOR = "motion_set_key"
DELETE_OPERATOR = "motion_delete_key"
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
SHIPPED_SOURCE = os.path.join(FIXTURES, "shrinkable-tail.vmd")

INJECTIONS = ("MMDM_EDIT_BYPASS", "MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE",
              "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT")

EDIT_FRAME = 620
EDIT_TRANSLATION = "1.5,-2.25,3.125"
EDIT_ROTATION = "0.1825741858,0.3651483717,0.5477225575,0.7302967433"
MODEL = None
SOURCE = SHIPPED_SOURCE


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
        raise unittest.SkipTest("%s is missing (the CLI side is the other half of this ticket's "
                                "byte-for-byte reconciliation); build it: mise run build"
                                % CLI)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def file_sha256(path):
    with open(path, "rb") as handle:
        return hashing.sha256_bytes(handle.read())


def setkey_op(bone, frame, translation, rotation):
    return "setkey:%s:%d:%s:%s" % (bone, frame, translation, rotation)


def delkey_op(bone, frame):
    return "delkey:%s:%d" % (bone, frame)


def gizmo_dump(name, ops, extra=(), env=None, motion=None, frame=None):
    path = os.path.join(TMP, name)
    motion = motion if motion is not None else SOURCE
    argv = ["gizmo_dump", "--output", path, "--model", MODEL, "--motion", motion]
    if frame is not None:
        argv += ["--frame", str(frame)]
    for op in ops:
        argv += ["--op", op]
    argv += list(extra)
    proc = run_cli(*argv, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, path


def marker_pixel(name, bone=2):
    """产品自己报出来的那颗关节像素（select + hit:translate:0,0 的 pivot_screen）：只点标记之后，
    手写一个像素就跟不上动作把关节挪到哪去了。"""
    proc, dump, _path = gizmo_dump(name, ["select:%d" % bone, "hit:translate:0,0"], extra=["--frame", "0"])
    if dump is None:
        raise AssertionError("the pixel probe was refused: %s" % text_of(proc))
    pivot = dump["results"][-1]["handle_hit"]["pivot_screen"]
    return int(round(float(pivot[0]))), int(round(float(pivot[1])))


def cli_edit(kind, bone, frame, output, motion=None, translation=None, rotation=None):
    argv = [kind, "--model", MODEL, "--motion", motion or SOURCE, "--output", output,
            "--bone", bone, "--frame", str(frame)]
    if translation is not None:
        argv += ["--translation", translation]
    if rotation is not None:
        argv += ["--rotation", rotation]
    return run_cli(*argv), output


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
        raise AssertionError("this motion file is not VMD 0002: %s" % data[:30])
    offset = 50
    bone_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    bones = []
    for _ in range(bone_count):
        name = decode_name(data[offset:offset + 15].split(b"\x00")[0])
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        translation = struct.unpack_from("<3f", data, offset + 19)
        rotation = struct.unpack_from("<4f", data, offset + 31)
        bones.append({"bone": name, "frame": frame, "translation": translation, "rotation": rotation})
        offset += 111
    morph_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    morphs = []
    for _ in range(morph_count):
        name = decode_name(data[offset:offset + 15].split(b"\x00")[0])
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        morphs.append({"bone": name, "frame": frame})
        offset += 23
    camera_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    cameras = [{"frame": struct.unpack_from("<I", data, offset + 61 * index)[0]}
               for index in range(camera_count)]
    return {"bones": bones, "morphs": morphs, "cameras": cameras}


def track_frames(parsed, bone):
    return sorted(key["frame"] for key in parsed["bones"] if key["bone"] == bone)


def key_at(parsed, bone, frame):
    for key in parsed["bones"]:
        if key["bone"] == bone and key["frame"] == frame:
            return key
    return None


def float_text(value):
    return "%.9g" % value


def translation_of(key):
    return ",".join(float_text(value) for value in key["translation"])


def rotation_of(key):
    return ",".join(float_text(value) for value in key["rotation"])


class ByteExactReconciliationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL, SOURCE
        MODEL = require_miku()
        SOURCE = SHIPPED_SOURCE
        os.makedirs(TMP, exist_ok=True)
        cls.parsed = read_vmd(SOURCE)
        cls.source_sha = file_sha256(SOURCE)

    def test_replacing_a_key_matches_the_cli_product_byte_for_byte(self):
        proc, dump, _path = gizmo_dump("replace.json",
                                       [setkey_op("センター", EDIT_FRAME, EDIT_TRANSLATION, EDIT_ROTATION)],
                                       frame=EDIT_FRAME)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        edit = dump["results"][0]["edit"]
        self.assertEqual(edit["operator"], SET_OPERATOR)
        self.assertEqual(edit["status"], "ok", edit["problem"])
        cli, output = cli_edit(SET_OPERATOR, "センター", EDIT_FRAME, os.path.join(TMP, "cli-replace.vmd"),
                               translation=EDIT_TRANSLATION, rotation=EDIT_ROTATION)
        self.assertEqual(cli.returncode, 0, text_of(cli))
        on_disk = file_sha256(output)
        self.assertEqual(edit["product_sha256"], on_disk,
                         "the product bytes of GUI (invoke) and CLI (execute) are **not the same batch**:\n"
                         "  GUI product_sha256 = %s (%d bytes)\n  CLI file sha256   = %s (%d bytes)"
                         % (edit["product_sha256"], edit["product_bytes"], on_disk,
                            os.path.getsize(output)))
        self.assertEqual(edit["product_bytes"], os.path.getsize(output))
        self.assertNotEqual(on_disk, self.source_sha)
        self.assertGreater(edit["product_bytes"], 10000)

    def test_deleting_the_last_bone_keys_matches_the_cli_product_byte_for_byte(self):
        ops = [delkey_op("センター", EDIT_FRAME), delkey_op("頭", EDIT_FRAME)]
        proc, dump, _path = gizmo_dump("delete.json", ops, frame=EDIT_FRAME)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = dump["results"]
        self.assertEqual(first["edit"]["operator"], DELETE_OPERATOR)
        self.assertEqual(second["edit"]["operator"], DELETE_OPERATOR)
        cli, mid = cli_edit(DELETE_OPERATOR, "センター", EDIT_FRAME, os.path.join(TMP, "cli-del1.vmd"))
        self.assertEqual(cli.returncode, 0, text_of(cli))
        self.assertEqual(first["edit"]["product_sha256"], file_sha256(mid))
        cli, last = cli_edit(DELETE_OPERATOR, "頭", EDIT_FRAME, os.path.join(TMP, "cli-del2.vmd"),
                             motion=mid)
        self.assertEqual(cli.returncode, 0, text_of(cli))
        self.assertEqual(second["edit"]["product_sha256"], file_sha256(last))

    def test_a_no_op_edit_reports_exactly_that(self):
        no_op_frame = 518
        key = key_at(self.parsed, "センター", no_op_frame)
        self.assertIsNotNone(key, "the source file has to hold a key for \u30bb\u30f3\u30bf\u30fc on frame %d" % no_op_frame)
        proc, dump, _path = gizmo_dump("noop.json",
                                       [setkey_op("センター", no_op_frame, translation_of(key),
                                                  rotation_of(key))],
                                       frame=no_op_frame)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        result = dump["results"][0]
        edit = result["edit"]
        self.assertEqual(edit["status"], "ok")
        self.assertFalse(edit["changed"], "the same Set applied a second time reported a change")
        self.assertFalse(edit["wrote_edit"])
        self.assertEqual(edit["before_sha256"], edit["after_sha256"])
        self.assertEqual(edit["product_sha256"], "", "an edit that changed nothing must not produce bytes")
        self.assertFalse(result["range_recomputed"], "when nothing changed there must be no recomputed range at all")
        self.assertTrue(dump["edit_unchanged"])

    def test_deleting_a_key_that_is_not_there_is_refused_by_name(self):
        used = set(track_frames(self.parsed, "センター"))
        missing_frame = next(frame for frame in range(0, 200) if frame not in used)
        proc, dump, _path = gizmo_dump("delete-missing.json",
                                       [delkey_op("センター", missing_frame)], frame=missing_frame)
        self.assertEqual(proc.returncode, 1, text_of(proc))
        edit = dump["results"][0]["edit"]
        self.assertFalse(edit["ok"])
        self.assertFalse(edit["wrote_edit"])
        self.assertEqual(edit["before_sha256"], edit["after_sha256"])
        self.assertIn(DELETE_OPERATOR, edit["problem"])
        self.assertIn(str(missing_frame), edit["problem"])
        self.assertTrue(dump["edit_unchanged"])

    def test_the_bypass_injection_is_still_caught(self):
        proc, dump, _path = gizmo_dump("bypass.json",
                                       [setkey_op("センター", EDIT_FRAME, EDIT_TRANSLATION, EDIT_ROTATION)],
                                       frame=EDIT_FRAME, env={"MMDM_EDIT_BYPASS": "direct-write"})
        self.assertEqual(proc.returncode, 1, text_of(proc))
        self.assertIn("MMDM_EDIT_BYPASS", text_of(proc))
        self.assertTrue(dump["violation"])
        edit = dump["results"][0]["edit"]
        self.assertTrue(edit["bypassed"])
        self.assertTrue(edit["wrote_edit"])
        self.assertTrue(edit["operator_found"], "the operator **is** in the registry -- precisely because of that this counter-evidence has to rely on 'it ran'")
        self.assertFalse(dump["edit_unchanged"])

    def test_the_source_file_on_disk_is_never_touched(self):
        self.assertEqual(file_sha256(SOURCE), self.source_sha)


class EditVisibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL, SOURCE
        MODEL = require_miku()
        SOURCE = SHIPPED_SOURCE
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.dump, cls.path = gizmo_dump(
            "visible.json", [setkey_op("センター", EDIT_FRAME, EDIT_TRANSLATION, EDIT_ROTATION)],
            frame=EDIT_FRAME)
        cls.cli, cls.output = cli_edit(SET_OPERATOR, "センター", EDIT_FRAME,
                                       os.path.join(TMP, "cli-visible.vmd"),
                                       translation=EDIT_TRANSLATION, rotation=EDIT_ROTATION)

    def test_the_bone_really_moves_at_that_frame(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        result = self.dump["results"][0]
        self.assertEqual(result["frame"], EDIT_FRAME)
        self.assertEqual(result["bone_name"], "センター")
        self.assertTrue(result["pose_changed"], "after the edit the pose digest of the same frame did not change -- the edit is not visible")
        self.assertNotEqual(result["pose_before_sha256"], result["pose_after_sha256"])
        self.assertNotEqual(result["bone_world_before"], result["bone_world_after"])
        self.assertEqual(len(result["pose_before_sha256"]), 64)
        self.assertEqual(len(result["pose_after_sha256"]), 64)

    def test_the_frame_really_gets_evaluated_again(self):
        self.assertGreater(self.dump["results"][0]["cache_entries_dropped"], 0,
                           "the frame cache was not invalidated after the edit")


class RangeRecomputeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL, SOURCE
        MODEL = require_miku()
        SOURCE = SHIPPED_SOURCE
        os.makedirs(TMP, exist_ok=True)
        cls.parsed = read_vmd(SOURCE)
        removed = {("センター", EDIT_FRAME), ("頭", EDIT_FRAME)}
        remaining = [key["frame"] for key in cls.parsed["bones"]
                     if (key["bone"], key["frame"]) not in removed]
        remaining += [key["frame"] for key in cls.parsed["morphs"] + cls.parsed["cameras"]]
        cls.expected_end = max(remaining)
        cls.ops = [delkey_op("センター", EDIT_FRAME), delkey_op("頭", EDIT_FRAME),
                   "scrub:%d" % cls.expected_end]
        cls.proc, cls.dump, _path = gizmo_dump("range.json", cls.ops, frame=EDIT_FRAME)
        cls.cli1, cls.mid = cli_edit(DELETE_OPERATOR, "センター", EDIT_FRAME,
                                     os.path.join(TMP, "cli-range1.vmd"))
        cls.cli2, cls.last = cli_edit(DELETE_OPERATOR, "頭", EDIT_FRAME,
                                      os.path.join(TMP, "cli-range2.vmd"), motion=cls.mid)
        cls.inspect = run_cli("inspect", "--model", MODEL, "--motion", cls.last, "--format", "json")

    def test_the_session_recomputes_the_range_and_names_the_stale_value_first(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        first, second, scrub = self.dump["results"]
        self.assertEqual((first["timeline_end_before"], first["timeline_end_after"]),
                         (EDIT_FRAME, EDIT_FRAME))
        self.assertEqual(first["stale_max_frame_before"], "")
        self.assertTrue(second["stale_max_frame_before"],
                        "the stale value was not named before the recompute: %r"
                        % (second["stale_max_frame_before"],))
        self.assertEqual(second["timeline_end_before"], EDIT_FRAME)
        self.assertEqual(second["timeline_end_after"], self.expected_end)
        self.assertEqual(second["max_frame_after"], self.expected_end)
        self.assertTrue(second["range_recomputed"])
        self.assertEqual(second["stale_max_frame_after"], "",
                         "after the session recomputed, the independent criterion still shouts stale => the recompute is wrong")
        self.assertGreater(second["cache_entries_dropped"], 0)

    def test_the_second_producer_agrees_on_the_new_max_frame(self):
        self.assertEqual(self.cli2.returncode, 0, text_of(self.cli2))
        self.assertEqual(self.inspect.returncode, 0, text_of(self.inspect))
        payload = json.loads(self.inspect.stdout[self.inspect.stdout.index("{"):])
        self.assertEqual(payload["models"][0]["motion"]["max_frame"], self.expected_end)

    def test_scrubbing_to_the_new_last_frame_matches_the_file_round_trip(self):
        edited = self.dump["results"][2]
        self.assertEqual(edited["kind"], "scrub")
        self.assertEqual(edited["frame"], self.expected_end)
        clean_proc, clean_dump, _path = gizmo_dump("range-clean.json", ["scrub:%d" % self.expected_end])
        self.assertEqual(clean_proc.returncode, 0, text_of(clean_proc))
        self.assertNotEqual(clean_dump["results"][0]["pose_after_sha256"], edited["pose_after_sha256"],
                            "the pose of this frame is the same before and after the edit => this criterion has no weight")
        roundtrip_proc, roundtrip_dump, _path = gizmo_dump("range-roundtrip.json",
                                                           ["scrub:%d" % self.expected_end],
                                                           motion=self.last)
        self.assertEqual(roundtrip_proc.returncode, 0, text_of(roundtrip_proc))
        self.assertEqual(roundtrip_dump["results"][0]["pose_after_sha256"], edited["pose_after_sha256"],
                         "the session edited in memory and the session loaded from the product file are not bit for bit identical on the same frame")
        self.assertEqual(roundtrip_dump["max_frame"], self.expected_end)
        self.assertEqual(roundtrip_dump["timeline_end"], self.expected_end)
        self.assertEqual(roundtrip_dump["end"], self.expected_end)


class SeamContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global MODEL, SOURCE
        MODEL = require_miku()
        SOURCE = SHIPPED_SOURCE
        os.makedirs(TMP, exist_ok=True)

    def test_the_dump_names_the_write_back_operators(self):
        proc, dump, _path = gizmo_dump("names.json",
                                       [setkey_op("センター", EDIT_FRAME, EDIT_TRANSLATION, EDIT_ROTATION)],
                                       frame=EDIT_FRAME)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(dump["schema"], DUMP_SCHEMA)
        self.assertEqual(dump["write_back_operator"], SET_OPERATOR)
        self.assertEqual(dump["results"][0]["edit"]["operator"], SET_OPERATOR)

    def test_the_probe_refuses_data_path_ops(self):
        proc = run_gui("gizmo_probe", "--model", MODEL, "--motion", SOURCE, "--op", "scrub:10")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        text = text_of(proc)
        self.assertIn("scrub", text)
        self.assertIn("gizmo_dump", text)

    def test_bad_op_grammar_is_refused(self):
        for op in ("setkey:センター:518:1,2:0,0,0,1", "setkey:センター:518:1,2,3",
                   "setkey::518:1,2,3:0,0,0,1", "setkey:センター:x:1,2,3:0,0,0,1",
                   "delkey:センター", "scrub:-1", "wat:1"):
            with self.subTest(op=op):
                proc = run_cli("gizmo_dump", "--output", os.path.join(TMP, "bad.json"),
                               "--model", MODEL, "--motion", SOURCE, "--op", op)
                self.assertEqual(proc.returncode, 2, "%s ⇒ rc=%d\n%s" % (op, proc.returncode, text_of(proc)))

    def test_a_drag_and_the_return_still_land_through_the_same_seam(self):
        #   一次手势 = 拖 + 回车：松手只结束那一次拖拽，写键的是回车那一下（keypose 那条动作）。
        px, py = marker_pixel("drag-pixel.json")
        drag = "drag:translate_x:world:axis:0:%d,%d:%d,%d" % (px, py, px + 100, py)
        first, first_dump, _first_path = gizmo_dump("drag-land-first.json", [drag], extra=["--frame", "0"])
        self.assertEqual(first.returncode, 0, text_of(first))
        bone = first_dump["results"][0].get("bone_name") or ""
        self.assertTrue(bone, "the drag picked no bone name: %r" % (first_dump["results"][0],))
        self.assertFalse(first_dump["results"][0]["edit"]["attempted"],
                         "the release of a drag reached the seam: a release only ends the drag")
        proc, dump, _path = gizmo_dump("drag-land.json",
                                       [drag, "keypose:%s:0" % bone],
                                       extra=["--frame", "0"])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertFalse(dump["results"][0]["edit"]["attempted"],
                         "the release of a drag went through the write-back seam")
        self.assertEqual(dump["results"][0]["undo_depth"], 0,
                         "the release of a drag put something on the undo stack")
        edit = dump["results"][1]["edit"]
        self.assertEqual(edit["operator"], SET_OPERATOR)
        self.assertEqual(edit["status"], "ok", edit["problem"])
        self.assertTrue(edit["wrote_edit"])
        self.assertGreater(edit["product_bytes"], 0)
        self.assertIn("motion_set_key", edit["log"])



if __name__ == "__main__":
    unittest.main(verbosity=2)
