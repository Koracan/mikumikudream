#!/usr/bin/env python3
# 不写 WINDOW-MODULE：本模块一次窗口都不起了 —— 它唯一的窗口入口是时间轴那条读数（票 04 把它换成
#   了算子面 `mmdm timeline_dump`），其余每一处本来就是 mmdm.exe（不链 Qt，不占冷启账）。
#   所以它进默认的快档、也不占预算表那一笔。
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

from test_13_gui_shell import text_of  # noqa: E402
from ground_truth import require_miku  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t20-project-file")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_PMX = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_VMD = os.path.join(FIXTURES, "single-leg-ik.vmd")
OTHER_PMX = os.path.join(FIXTURES, "append-chain.pmx")
SHIPPED_SOURCE = os.path.join(FIXTURES, "shrinkable-tail.vmd")
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT")
SHRINK = {"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1"}
SHRINK_DELETED = 2


BONE_STRIDE = 111
MORPH_STRIDE = 23
CAMERA_STRIDE = 61


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(path):
    return hashing.sha256_bytes(read_bytes(path))


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def vmd_sections(path):
    data = read_bytes(path)
    offset = 30
    model_field = data[offset:offset + 20]
    offset += 20
    bones = []
    count, = struct.unpack_from("<I", data, offset)
    offset += 4
    for index in range(count):
        raw = data[offset:offset + BONE_STRIDE]
        offset += BONE_STRIDE
        frame, = struct.unpack_from("<I", raw, 15)
        bones.append({
            "index": index,
            "name_field": raw[0:15],
            "frame": frame,
            "translation": struct.unpack_from("<3f", raw, 19),
            "rotation": struct.unpack_from("<4f", raw, 31),
            "block": raw[47:111],
        })
    morphs = []
    count, = struct.unpack_from("<I", data, offset)
    offset += 4
    for index in range(count):
        raw = data[offset:offset + MORPH_STRIDE]
        offset += MORPH_STRIDE
        frame, = struct.unpack_from("<I", raw, 15)
        weight, = struct.unpack_from("<f", raw, 19)
        morphs.append({"index": index, "name_field": raw[0:15], "frame": frame, "weight": weight})
    cameras = []
    count, = struct.unpack_from("<I", data, offset)
    offset += 4
    for index in range(count):
        raw = data[offset:offset + CAMERA_STRIDE]
        offset += CAMERA_STRIDE
        frame, = struct.unpack_from("<I", raw, 0)
        cameras.append({"index": index, "frame": frame})
    lights, = struct.unpack_from("<I", data, offset)
    offset += 4 + lights * 28
    shadows, = struct.unpack_from("<I", data, offset)
    offset += 4 + shadows * 9
    ik_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    ik = []
    for _ in range(ik_count):
        frame, visible, links = struct.unpack_from("<IBi", data, offset)
        offset += 9 + links * 21
        ik.append({"frame": frame, "enabled": bool(visible)})
    assert offset == len(data), ("the VMD block cannot be read to the end: %s (read %d / %d bytes) -- the independent parser "
                                 "is wrong, so the later reconciliation does not count" % (path, offset, len(data)))
    return {"model_field": model_field, "bones": bones, "morphs": morphs, "cameras": cameras, "ik": ik}


def true_last_frame(sections):
    frames = [row["frame"] for row in sections["bones"]]
    frames += [row["frame"] for row in sections["morphs"]]
    frames += [row["frame"] for row in sections["cameras"]]
    frames += [row["frame"] for row in sections["ik"]]
    return max(frames) if frames else 0


# 64 字节插值块的规范布局（VMD 格式；同 src/io/vmd_file.cpp 的 canonical_bone_interpolation_block）
def canonical_interpolation_block(block):
    curves = [tuple(block[ch * 16 + k] for k in (0, 4, 8, 12)) for ch in range(4)]
    xx1, yx1, zx1, rx1 = (c[0] for c in curves)
    xy1, yy1, zy1, ry1 = (c[1] for c in curves)
    xx2, yx2, zx2, rx2 = (c[2] for c in curves)
    xy2, yy2, zy2, ry2 = (c[3] for c in curves)
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    out = []
    for row in rows:
        out.extend(row)
    return bytes(out)


def cp932_decodes(field15):
    semantic = field15.split(b"\x00")[0]
    try:
        semantic.decode("cp932")
    except UnicodeDecodeError:
        return False
    return True


def run_cli_reading(*argv, **kwargs):
    """起一次命令行那个程序，带上这一跑的注入与工作目录（时间轴那条读数走这一条缝）。"""
    extra = kwargs.pop("env", None) or {}
    cwd = kwargs.pop("cwd", ROOT)
    if kwargs:
        raise TypeError("run_cli_reading got surplus keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd, env=env)


def run_cli(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the independent producer %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def gui_dump(name, *argv, **kwargs):
    """时间轴那条读数（**算子面**，一例一次命令行进程）：它从前是窗口程序的一条内部入口 ——
    换的是启动器，不是判据（参数名与那几处具名拒绝逐字沿用那一份声明）。"""
    path = work(name + ".json")
    proc = run_cli_reading("timeline_dump", "--output", path, *argv, **kwargs)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, path


def project_text(path):
    return read_bytes(path).decode("utf-8")


def load_project(path):
    with open(path, encoding="utf-8") as handle:
        return json.loads(handle.read(), parse_int=float, parse_float=float)


def project_bone_keys(doc):
    out = {}
    for track in doc["scene"]["models"][0]["motion"]["bone_tracks"]:
        for key in track["keys"]:
            out[int(key["file_record"])] = key
    return out


def project_morph_keys(doc):
    out = {}
    for track in doc["scene"]["models"][0]["motion"]["morph_tracks"]:
        for key in track["keys"]:
            out[int(key["file_record"])] = key
    return out


def patch_json(source, target, mutate):
    with open(source, encoding="utf-8") as handle:
        doc = json.load(handle)
    mutate(doc)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(doc, handle, ensure_ascii=False, indent=2)
    return target


def relative_reference(target_path, project_path):
    rel = os.path.relpath(target_path, os.path.dirname(project_path))
    return rel.replace("\\", "/")


class ProjectFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = require_miku()
        cls.source = SHIPPED_SOURCE
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP, exist_ok=True)
        cls.basic = os.path.join(TMP, "basic.project.json")
        proc, data, _ = gui_dump("basic", "--model", cls.model, "--motion", cls.source, "--profile", "none",
                                 "--scrub", "0", "--project-save", cls.basic)
        if proc.returncode != 0 or data is None:
            raise AssertionError("cannot build an unedited project file: \n %s" % text_of(proc))
        cls.basic_dump = data
        cls.edited = os.path.join(TMP, "edited.project.json")
        cls.edited_product = os.path.join(TMP, "edited-product.vmd")
        proc, data, _ = gui_dump("edited", "--model", cls.model, "--motion", cls.source, "--profile", "none",
                                 "--scrub", "0", "--project-save", cls.edited,
                                 "--project-write-motion", cls.edited_product, env=SHRINK)
        if proc.returncode != 0 or data is None:
            raise AssertionError("cannot build an edited project file: \n %s" % text_of(proc))
        cls.edited_dump = data


class ProjectRoundTripTest(ProjectFixture):
    def test_save_load_save_is_byte_identical(self):
        again = work("round-trip.project.json")
        proc, data, _ = gui_dump("round-trip", "--project-load", self.basic, "--scrub", "0",
                                 "--project-save", again)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "it did not land in the JSON: %s" % text_of(proc))
        first, second = sha256_of(self.basic), sha256_of(again)
        self.assertEqual(first, second,
                         "save -> load -> save is not byte-for-byte identical: \n   first %s \n  second %s \n %s"
                         % (first, second, text_of(proc)))
        evidence = data["project"]
        self.assertTrue(evidence["loaded"], "the load path did not record loaded: %r" % (evidence,))
        self.assertTrue(evidence["saved"], "the save path did not record saved: %r" % (evidence,))
        self.assertEqual(evidence["document_bytes"], os.path.getsize(again), "%r" % (evidence,))
        self.assertEqual(evidence["document_sha256"], second, "%r" % (evidence,))
        self.assertEqual(evidence["load_format"], "mmdm.project/1", "%r" % (evidence,))
        doc = load_project(self.basic)
        reference = doc["scene"]["models"][0]["reference"]
        self.assertFalse(os.path.isabs(reference), "the model reference is an absolute path: %r" % (reference,))
        self.assertNotIn("\\", reference, "the reference holds a backslash (it should be separated by /): %r" % (reference,))
        self.assertTrue(reference.endswith("miku.pmx"), "%r" % (reference,))

    def test_evaluation_is_bit_identical_after_the_round_trip(self):
        frames = "0,4,7"
        proc_a, data_a, _ = gui_dump("eval-before", "--model", self.model, "--motion", self.source,
                                     "--profile", "none", "--scrub", frames)
        self.assertEqual(proc_a.returncode, 0, text_of(proc_a))
        proc_b, data_b, _ = gui_dump("eval-after", "--project-load", self.basic, "--scrub", frames)
        self.assertEqual(proc_b.returncode, 0, text_of(proc_b))
        self.assertIsNotNone(data_a)
        self.assertIsNotNone(data_b)
        self.assertEqual(len(data_a["requests"]), 3, "%r" % (data_a["requests"],))
        for before, after in zip(data_a["requests"], data_b["requests"]):
            self.assertEqual(before["frame"], after["frame"])
            for field in ("digest", "bone_sha256", "world_sha256", "local_sha256", "vertex_sha256",
                          "normal_sha256", "pose_sha256"):
                self.assertEqual(before["frames"][field], after["frames"][field],
                                 "frame %d: the %s changed after the save/load round trip: %s -> %s"
                                 % (before["frame"], field, before["frames"][field], after["frames"][field]))
            self.assertEqual(before["camera"]["eye"], after["camera"]["eye"], "the session camera changed")
            self.assertEqual(before["camera"]["matrix_sha256"], after["camera"]["matrix_sha256"],
                             "the session camera matrix changed")
        self.assertEqual(data_a["start_frame"], data_b["start_frame"])
        self.assertEqual(data_a["end_frame"], data_b["end_frame"])
        self.assertEqual(data_b["profile"], "none", "the profile after the load is not the none of the file: %r" % (data_b["profile"],))
        self.assertEqual(data_b["profile_origin"], "null-stepper",
                         "the physics seam after the load is not the empty stepper: %r" % (data_b["profile_origin"],))
        log_text = "\n".join(data_b["log"])
        self.assertIn("profile 'none'", log_text,
                      "the load log has no accounting entry for the empty stepper: \n %s" % log_text)

    def test_the_edited_motion_itself_is_in_the_file(self):
        sections_source = vmd_sections(self.source)
        sections_edited = vmd_sections(self.edited_product)
        self.assertGreater(len([b for b in sections_source["bones"] if b["frame"] == 620]), 0,
                           "the source file has no bone key on last frame 620 -- this example cannot construct the delete-the-last-frame-key case")
        self.assertEqual([b for b in sections_edited["bones"] if b["frame"] == 620], [],
                         "the edited product still has a bone key on last frame 620 (did the edit take?)")
        self.assertEqual(len(sections_source["bones"]) - len(sections_edited["bones"]), SHRINK_DELETED,
                         "the number of deleted bone keys does not match the measurement of ticket 36: %d vs %d"
                         % (len(sections_source["bones"]), len(sections_edited["bones"])))
        doc = load_project(self.edited)
        self.assertEqual(len(project_bone_keys(doc)), len(sections_edited["bones"]),
                         "the number of bone keys in the project file disagrees with the edited product")
        again = work("edited-product-2.vmd")
        proc, data, _ = gui_dump("edited-load", "--project-load", self.edited, "--scrub", "0",
                                 "--project-write-motion", again)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(sha256_of(again), sha256_of(self.edited_product),
                         "the product encoded after loading the project file back differs from the edited one: \n %s" % text_of(proc))
        self.assertNotEqual(sha256_of(again), sha256_of(self.source), "the product equals the source file => the edit was lost")
        self.assertEqual(data["end_frame"], 620, "the load record changed: %r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], 615, "the live last frame is not recomputed from the keys: %r" % (data["live_end_frame"],))
        self.assertEqual(data["live_max_frame"], 615, "%r" % (data["live_max_frame"],))
        self.assertEqual(data["project"]["motion_reference"], relative_reference(self.source, self.edited),
                         "the reference to the source motion was not recorded (a diagnostic field): %r" % (data["project"],))

    def test_the_source_bytes_come_back_from_the_project(self):
        exported = work("from-project.vmd")
        proc, data, _ = gui_dump("export", "--project-load", self.basic, "--scrub", "0",
                                 "--project-write-motion", exported)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(sha256_of(exported), sha256_of(self.source),
                         "the bytes of project file -> VMD differ from the source file: \n %s" % text_of(proc))
        self.assertEqual(os.path.getsize(exported), os.path.getsize(self.source))
        self.assertTrue(data["carrier"]["checked"], "the carrier self-check did not run while loading the project file: %r" % (data["carrier"],))
        self.assertTrue(data["carrier"]["matches_source"], "%r" % (data["carrier"],))

    def test_raw_records_survive_bit_for_bit(self):
        sections = vmd_sections(self.source)
        doc = load_project(self.basic)
        flat = project_bone_keys(doc)
        self.assertEqual(len(flat), len(sections["bones"]), "the number of bone keys in the project file does not equal the source file")
        expect_raw_interp = set()
        expect_raw_name = set()
        for row in sections["bones"]:
            if canonical_interpolation_block(row["block"]) != row["block"]:
                expect_raw_interp.add(row["index"])
            if not cp932_decodes(row["name_field"]):
                expect_raw_name.add(row["index"])
        self.assertEqual(len(expect_raw_interp), 99, "the number of non-canonical-block records that Python computes is not 99")
        self.assertEqual(len(expect_raw_name), 2, "the number of name-field-decode-failure records that Python computes is not 2")
        got_raw_interp = {i for i, key in flat.items() if "raw_interpolation" in key}
        got_raw_name = {i for i, key in flat.items() if "raw_name_field" in key}
        self.assertEqual(got_raw_interp, expect_raw_interp,
                         "the set of records carrying raw_interpolation is not the one Python worked out: extra %r, missing %r"
                         % (sorted(got_raw_interp - expect_raw_interp),
                            sorted(expect_raw_interp - got_raw_interp)))
        self.assertEqual(got_raw_name, expect_raw_name,
                         "the set of records carrying raw_name_field is not the one Python worked out: extra %r, missing %r"
                         % (sorted(got_raw_name - expect_raw_name), sorted(expect_raw_name - got_raw_name)))
        bad = []
        for row in sections["bones"]:
            key = flat[row["index"]]
            if struct.pack("<I", int(key["frame"])) != struct.pack("<I", row["frame"]):
                bad.append((row["index"], "frame"))
            if struct.pack("<3f", *key["translation"]) != struct.pack("<3f", *row["translation"]):
                bad.append((row["index"], "translation", key["translation"], row["translation"]))
            if struct.pack("<4f", *key["rotation"]) != struct.pack("<4f", *row["rotation"]):
                bad.append((row["index"], "rotation", key["rotation"], row["rotation"]))
            if "raw_interpolation" in key:
                if bytes.fromhex(key["raw_interpolation"]) != row["block"]:
                    bad.append((row["index"], "the bytes of raw_interpolation differ from the source file"))
            if "raw_name_field" in key:
                if bytes.fromhex(key["raw_name_field"]) != row["name_field"]:
                    bad.append((row["index"], "the bytes of raw_name_field differ from the source file"))
        self.assertEqual(bad, [], "the bit-for-bit reconciliation failed: %r" % (bad[:6],))
        morphs = project_morph_keys(doc)
        self.assertEqual(len(morphs), len(sections["morphs"]), "the number of morph keys in the project file does not equal the source file")
        morph_bad = []
        for row in sections["morphs"]:
            key = morphs[row["index"]]
            if struct.pack("<I", int(key["frame"])) != struct.pack("<I", row["frame"]):
                morph_bad.append((row["index"], "frame"))
            if struct.pack("<f", key["weight"]) != struct.pack("<f", row["weight"]):
                morph_bad.append((row["index"], "weight"))
        self.assertEqual(morph_bad, [], "%r" % (morph_bad[:6],))
        self.assertEqual(doc["scene"]["models"][0]["motion"]["target_model_name"], "内容豊富")
        evidence = self.basic_dump["project"]
        self.assertEqual(evidence["bone_keys"], len(sections["bones"]))
        self.assertEqual(evidence["morph_keys"], len(sections["morphs"]))
        self.assertEqual(evidence["raw_interpolations"], len(expect_raw_interp), "%r" % (evidence,))
        self.assertEqual(evidence["raw_name_fields"], len(expect_raw_name), "%r" % (evidence,))
        print("[t20] raw-byte records: raw_interpolation %d %r..., raw_name_field %d %r"
              % (len(expect_raw_interp), sorted(expect_raw_interp)[:4], len(expect_raw_name),
                 sorted(expect_raw_name)))

    def test_save_is_not_an_undoable_action(self):
        saved = work("save-stack.project.json")
        proc, data, _ = gui_dump("save-stack", "--model", self.model, "--motion", self.source, "--profile",
                                 "none", "--scrub", "0", "--project-save", saved, env=SHRINK)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        evidence = data["project"]
        self.assertEqual(evidence["stack_depth_before"], 1,
                         "the stack depth before the save is not 1 (did this edit not get onto the stack?): %r" % (evidence,))
        self.assertEqual(evidence["stack_depth_after"], evidence["stack_depth_before"],
                         "the save changed the depth of the stack: %r -> %r" % (evidence["stack_depth_before"],
                                                        evidence["stack_depth_after"]))
        self.assertEqual(evidence["stack_cursor_after"], evidence["stack_cursor_before"], "%r" % (evidence,))
        self.assertEqual(evidence["stack_top_bytes_after"], evidence["stack_top_bytes_before"],
                         "the save changed the bytes on the top of the stack: %r" % (evidence,))
        self.assertGreater(evidence["stack_top_bytes_before"], 0, "the top of the stack is empty => this criterion is empty")
        self.assertEqual(evidence["stack_top_sha256_after"], evidence["stack_top_sha256_before"])
        self.assertNotEqual(evidence["stack_top_sha256_before"], "")
        proc2, data2, _ = gui_dump("no-save-stack", "--model", self.model, "--motion", self.source,
                                   "--profile", "none", "--scrub", "0", env=SHRINK)
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(data2["undo_depth"], 1, "%r" % (data2["undo_depth"],))
        self.assertEqual(data2["undo_top_sha256"], evidence["stack_top_sha256_before"],
                         "the stack top of the same edit differs in another run => this (self-reported) criterion has no discriminating power")
        self.assertEqual(data2["undo_top_bytes"], evidence["stack_top_bytes_before"])
        text = project_text(saved)
        self.assertNotIn("shrink-last-frame-keys", text,
                         "the name of the undo-stack gesture shows up in the project file => the stack was written into the file")
        self.assertNotIn("\"undo\"", text, "the undo layer shows up in the project file")
        self.assertTrue(evidence["saved"])

    def test_load_is_a_new_session_with_an_empty_stack(self):
        proc, data, _ = gui_dump("load-stack", "--project-load", self.edited, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["undo_depth"], 0, "the stack is not empty after loading the project file: %r" % (data["undo_depth"],))
        self.assertEqual(data["undo_cursor"], 0)
        self.assertEqual(data["undo_record_calls"], 0)
        self.assertEqual(data["undo_top_bytes"], 0, "there are still bytes on the top of the stack: %r" % (data["undo_top_bytes"],))
        self.assertEqual(data["undo_top_sha256"], "", "the stack top still has a sha256 (empty means no stack top, not an empty string)")
        proc2, data2, _ = gui_dump("load-stack-control", "--model", self.model, "--motion", self.source,
                                   "--profile", "none", "--scrub", "0", env=SHRINK)
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(data2["undo_depth"], 1, "the control group has no non-empty stack => the sentence that the stack is empty after load is empty")
        self.assertNotEqual(data2["undo_top_sha256"], "")


    def test_a_missing_motion_source_is_named_not_silent(self):
        source = project_text(self.basic)
        reference = load_project(self.basic)["scene"]["models"][0]["motion_source"]
        needle = '"motion_source": "' + reference + '"'
        self.assertIn(needle, source, "the project file has no motion_source field (did the format change?)")
        patched = work("missing-source.project.json")
        with open(patched, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source.replace(needle, '"motion_source": "../../ground/t20-does-not-exist.vmd"', 1))
        exported = work("missing-source-product.vmd")
        proc, data, _ = gui_dump("missing-source", "--project-load", patched, "--scrub", "0",
                                 "--project-write-motion", exported)
        self.assertEqual(proc.returncode, 0,
                         "the project file cannot be read either once the file it references is gone (it is only a "
                         "diagnostic reference): \n %s" % text_of(proc))
        carrier = data["carrier"]
        self.assertFalse(carrier["checked"], "the source file is gone, yet the self-check says it ran: %r" % (carrier,))
        reason = carrier["unchecked_reason"]
        self.assertIn("motion_source", reason, "it does not name which reference got no verdict: %r" % (reason,))
        self.assertIn("t20-does-not-exist.vmd", reason, "it does not name that file it cannot find: %r" % (reason,))
        self.assertIn("DIAGNOSTIC", reason, "it does not say that it is only a diagnostic reference (the load is not affected): %r" % (reason,))
        self.assertIn("NO VERDICT", reason, "%r" % (reason,))
        log_text = "\n".join(data["log"])
        self.assertIn("t20-does-not-exist.vmd", log_text, "the log does not name that reference it cannot find: \n %s" % log_text)
        self.assertEqual(sha256_of(exported), sha256_of(self.source),
                         "dropping one **diagnostic reference** changed the product bytes: \n %s" % text_of(proc))
        proc2, data2, _ = gui_dump("source-control", "--project-load", self.basic, "--scrub", "0")
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertTrue(data2["carrier"]["checked"], "%r" % (data2["carrier"],))
        self.assertEqual(data2["carrier"]["unchecked_reason"], "", "%r" % (data2["carrier"],))


    def test_no_conclusion_is_always_named(self):
        proc, data, _ = gui_dump("no-motion-file", "--model", self.model, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertFalse(data["carrier"]["checked"], "%r" % (data["carrier"],))
        self.assertIn("no motion file", data["carrier"]["unchecked_reason"], "%r" % (data["carrier"],))
        source = project_text(self.basic)
        reference = load_project(self.basic)["scene"]["models"][0]["motion_source"]
        needle = '"motion_source": "' + reference + '"'
        self.assertIn(needle, source, "the project file has no motion_source field (did the format change?)")
        patched = work("no-reference.project.json")
        with open(patched, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source.replace(needle, '"motion_source": ""', 1))
        proc2, data2, _ = gui_dump("no-reference", "--project-load", patched, "--scrub", "0")
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertFalse(data2["carrier"]["checked"], "%r" % (data2["carrier"],))
        self.assertIn("records no source motion reference", data2["carrier"]["unchecked_reason"], "%r" % (data2["carrier"],))
        proc3, data3, _ = gui_dump("reference-ok", "--project-load", self.basic, "--scrub", "0")
        self.assertEqual(proc3.returncode, 0, text_of(proc3))
        self.assertTrue(data3["carrier"]["checked"], "%r" % (data3["carrier"],))
        self.assertEqual(data3["carrier"]["unchecked_reason"], "", "%r" % (data3["carrier"],))


class ProjectGravityIsAProjectInputTest(unittest.TestCase):
    """T07：工程文件里那一格重力是**用户输入**，不是求值的副产品。

    判据（票面）：载入工程 → 跑过物理 → 写出的工程文件里重力 == 载入时的值。今天 build_world 把它
    覆写成 profile 的重力，于是「载入 -50、写回 -98」：那一格既不可信也不可编辑（它记的是"最后一次
    profile 的重力"）。窗口今天没有编辑重力的界面，所以"用户输入"这条通道由文件本身承担 —— 这条判据
    判的正是"文件里写下的那个值会不会被求值改掉"。
    """

    def test_the_gravity_that_was_loaded_is_the_gravity_that_is_written_back(self):
        model = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
        motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
        source = work("gravity-source.project.json")
        proc, data, _ = gui_dump("gravity-source", "--model", model, "--motion", motion,
                                 "--profile", "stable", "--scrub", "0", "--project-save", source)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "it did not land in the JSON: %s" % text_of(proc))
        patched = patch_json(source, work("gravity-50.project.json"),
                             lambda doc: doc["scene"]["physics"].update({"gravity": [0, -50.0, 0]}))
        written = work("gravity-round-trip.project.json")
        proc, data, _ = gui_dump("gravity-round-trip", "--project-load", patched, "--scrub", "0",
                                 "--project-save", written)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        loaded = load_project(patched)["scene"]["physics"]["gravity"]
        self.assertEqual(loaded, [0, -50.0, 0], "the hand-edited field did not go into the file (the premise of this criterion)")
        self.assertEqual(load_project(written)["scene"]["physics"]["gravity"], loaded,
                         "the gravity written back after physics is not the value at load time => that field in the project file became a by-product of the evaluation")


class ProjectRecordHonestyTest(ProjectFixture):
    def _patched_end(self, name, value):
        source = project_text(self.basic)
        needle = '"end": 620,'
        self.assertIn(needle, source, "the project file has no end field (did the format change?)")
        target = work(name + ".project.json")
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source.replace(needle, '"end": %d,' % value, 1))
        return target

    def test_a_record_larger_than_the_truth_does_not_win(self):
        truth = true_last_frame(vmd_sections(self.source))
        self.assertEqual(truth, 620, "the real last frame that Python counts is not 620 (is it a different source file?)")
        patched = self._patched_end("end-hi", 900)
        proc, data, _ = gui_dump("end-hi", "--project-load", patched, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["end_frame"], 900, "the load record was not read in faithfully: %r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], truth, "the live last frame was overridden by the record of the file: %r" % (data,))
        self.assertEqual(data["live_max_frame"], truth, "max_frame was not recomputed from the keys: %r" % (data,))
        self.assertEqual(data["project"]["record_end"], 900)
        self.assertEqual(data["project"]["live_end"], truth)
        proc2, _, _ = gui_dump("end-hi-scrub", "--project-load", patched, "--scrub", "900")
        self.assertNotEqual(proc2.returncode, 0,
                            "scrubbing to 900 actually worked (does the out-of-range criterion follow the record value?): "
                            "\n %s" % text_of(proc2))
        self.assertIn("900", text_of(proc2), "the refusal does not name 900: \n %s" % text_of(proc2))
        self.assertIn("620", text_of(proc2), "the refusal does not name the live value 620: \n %s" % text_of(proc2))
        proc3, _, _ = gui_dump("end-hi-scrub-ok", "--project-load", patched, "--scrub", "620")
        self.assertEqual(proc3.returncode, 0, "620 inside the live range cannot be scrubbed away: \n %s" % text_of(proc3))

    def test_a_record_smaller_than_the_truth_does_not_clamp(self):
        truth = true_last_frame(vmd_sections(self.source))
        patched = self._patched_end("end-lo", 12)
        proc, data, _ = gui_dump("end-lo", "--project-load", patched, "--scrub", str(truth))
        self.assertEqual(proc.returncode, 0,
                         "a record that is too small clamps the live range (the real last frame cannot be scrubbed "
                         "to): \n %s" % text_of(proc))
        self.assertEqual(data["end_frame"], 12, "%r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], truth, "%r" % (data,))
        self.assertEqual(data["requests"][0]["frame"], truth)
        self.assertNotEqual(data["end_frame"], data["live_end_frame"],
                            "the two values are equal => this example cannot construct the record != live-value case")


class ProjectStartOptionTest(ProjectFixture):
    def test_the_start_option_comes_from_the_file_and_the_end_is_still_recomputed(self):
        truth = true_last_frame(vmd_sections(self.source))
        source = project_text(self.basic)
        self.assertIn('"start": 0,', source, "the project file has no start field (did the format change?)")
        patched = work("start-5.project.json")
        with open(patched, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source.replace('"start": 0,', '"start": 5,', 1))
        proc, data, _ = gui_dump("start-5", "--project-load", patched, "--scrub", "5,620")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["start_frame"], 5, "start after the load is not the 5 of the file: %r" % (data["start_frame"],))
        self.assertEqual(data["requests"][0]["frame"], 5)
        self.assertEqual(data["requests"][1]["frame"], truth)
        self.assertEqual(data["live_end_frame"], truth, "the last frame is not recomputed from the keys: %r" % (data,))
        self.assertEqual(data["end_frame"], truth, "the head of the load record changed (the file says 620): %r" % (data,))
        proc2, _, _ = gui_dump("start-5-below", "--project-load", patched, "--scrub", "4")
        self.assertNotEqual(proc2.returncode, 0, "the file says start=5, yet frame 4 can be scrubbed to: \n %s" % text_of(proc2))
        self.assertIn("5", text_of(proc2), "the refusal does not name the lower bound 5: \n %s" % text_of(proc2))


class ProjectFormatTest(ProjectFixture):
    def test_a_newer_format_is_refused_with_the_version_named(self):
        patched = patch_json(self.basic, work("newer.project.json"),
                             lambda doc: doc.__setitem__("format", "mmdm.project/7"))
        proc, _, _ = gui_dump("newer", "--project-load", patched, "--scrub", "0")
        self.assertNotEqual(proc.returncode, 0, "a project file of a newer version was read in: \n %s" % text_of(proc))
        text = text_of(proc)
        self.assertIn("mmdm.project/7", text, "the refusal does not name the version of the file: %s" % text)
        self.assertIn("mmdm.project/1", text, "the refusal does not name the version this program knows: %s" % text)
        self.assertIn("is NEWER than", text, "the refusal does not say how new relates to old: %s" % text)
        patched2 = patch_json(self.basic, work("alien.project.json"),
                              lambda doc: doc.__setitem__("format", "somethingelse/1"))
        proc2, _, _ = gui_dump("alien", "--project-load", patched2, "--scrub", "0")
        self.assertNotEqual(proc2.returncode, 0, "an unrecognised format was let through: \n %s" % text_of(proc2))
        proc3, data3, _ = gui_dump("format-control", "--project-load", self.basic, "--scrub", "0")
        self.assertEqual(proc3.returncode, 0, text_of(proc3))
        self.assertEqual(data3["project"]["load_format"], "mmdm.project/1")

    def test_missing_required_fields_are_refused_by_name(self):
        cases = []
        text = project_text(self.basic)
        cases.append(("no-format", '"format": "mmdm.project/1",\n', ""))
        cases.append(("no-ik-graph", '  "ik_graph": {\n', '  "ik_graph_missing": {\n'))
        cases.append(("no-start", '      "start": 0,\n', ""))
        cases.append(("no-motion", '        "motion": {\n', '        "motion_missing": {\n'))
        for name, needle, replacement in cases:
            self.assertIn(needle, text, "the project file has no %r (did the format change?)" % needle)
            target = work(name + ".project.json")
            with open(target, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text.replace(needle, replacement, 1))
            proc, _, _ = gui_dump(name, "--project-load", target, "--scrub", "0")
            self.assertNotEqual(proc.returncode, 0,
                                "missing %s was read in anyway (silently using the default?): \n %s" % (name, text_of(proc)))
            self.assertIn("project", text_of(proc), "the refusal does not name the path of the field: \n %s" % text_of(proc))
        def drop_frame(doc):
            doc["scene"]["models"][0]["motion"]["bone_tracks"][3]["keys"][0].pop("frame")
        patched = patch_json(self.basic, work("no-frame.project.json"), drop_frame)
        proc, _, _ = gui_dump("no-frame", "--project-load", patched, "--scrub", "0")
        self.assertNotEqual(proc.returncode, 0, "one missing frame was read in anyway: \n %s" % text_of(proc))
        self.assertIn("frame", text_of(proc), "the naming does not say that the frame is the one missing: \n %s" % text_of(proc))

    def test_conflicting_flags_are_refused(self):
        for flag, value in (("--model", self.model), ("--motion", self.source), ("--profile", "none"),
                            ("--start", "0"), ("--end", "10"), ("--substeps", "2"),
                            ("--camera-aspect", "1.6"), ("--no-frame-cache", None)):
            argv = ["timeline_dump", "--output", work("conflict.json"), "--project-load", self.basic, "--scrub",
                    "0", flag]
            if value is not None:
                argv.append(value)
            proc = run_cli_reading(*argv)
            self.assertEqual(proc.returncode, 2, "%s together with --project-load is not rc=2: \n %s"
                             % (flag, text_of(proc)))
            self.assertIn(flag, text_of(proc), "the refusal does not name %s: \n %s" % (flag, text_of(proc)))

    def test_unknown_members_are_preserved_verbatim(self):
        snippet = '  "t20_root_note": {"kept": [1, 2], "why": "unknown members are preserved verbatim"}'
        text = project_text(self.basic)
        tail = "  }\n}\n"
        self.assertTrue(text.endswith(tail), "the tail of the project file is not the expected shape: %r" % (text[-12:],))
        patched = work("unknown.project.json")
        with open(patched, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text[:-len(tail)] + "  },\n" + snippet + "\n}\n")
        again = work("unknown-again.project.json")
        proc, data, _ = gui_dump("unknown", "--project-load", patched, "--scrub", "0",
                                 "--project-save", again)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn(snippet, project_text(again), "the unknown member does not appear verbatim in the file that was written")
        self.assertEqual(sha256_of(patched), sha256_of(again),
                         "a project file with unknown members is not byte-for-byte identical after reading it back and "
                         "writing it out: \n %s" % text_of(proc))
        self.assertEqual(data["project"]["preserved_unknown_members"], 1,
                         "the number of unknown members kept is wrong: %r" % (data["project"],))
        third = work("unknown-third.project.json")
        proc2, data2, _ = gui_dump("unknown-2", "--project-load", again, "--scrub", "0",
                                   "--project-save", third)
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(sha256_of(third), sha256_of(again), "the second round is no longer a fixed point")
        self.assertEqual(data2["project"]["preserved_unknown_members"], 1)

    def test_unknown_members_at_every_level_survive(self):
        def mutate(doc):
            doc["t20_root"] = {"a": [1, 2, 3]}
            doc["scene"]["t20_scene"] = "scene level"
            doc["scene"]["models"][0]["t20_model"] = {"kept": True}
            doc["viewport"]["t20_viewport"] = [0.5, 1.5]
            doc["session"]["t20_session"] = None
            doc["ik_graph"]["t20_graph"] = {"present": False, "why": "unknown"}

        patched = patch_json(self.basic, work("unknown-levels.project.json"), mutate)
        again = work("unknown-levels-again.project.json")
        proc, data, _ = gui_dump("unknown-levels", "--project-load", patched, "--scrub", "0",
                                 "--project-save", again)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        with open(patched, encoding="utf-8") as handle:
            before = json.load(handle)
        with open(again, encoding="utf-8") as handle:
            after = json.load(handle)
        self.assertEqual(after["t20_root"], before["t20_root"])
        self.assertEqual(after["scene"]["t20_scene"], before["scene"]["t20_scene"])
        self.assertEqual(after["scene"]["models"][0]["t20_model"],
                         before["scene"]["models"][0]["t20_model"])
        self.assertEqual(after["viewport"]["t20_viewport"], before["viewport"]["t20_viewport"])
        self.assertEqual(after["session"]["t20_session"], before["session"]["t20_session"])
        self.assertEqual(after["ik_graph"]["t20_graph"], before["ik_graph"]["t20_graph"])
        self.assertEqual(data["project"]["preserved_unknown_members"], 6,
                         "six unknown members, so six kept is what it should be: %r" % (data["project"],))


class ProjectGraphTest(ProjectFixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.derived = work("derived.ikgraph")
        proc = run_cli("ik_graph_from_model", "--model", LEG_PMX, "--bindings", cls.derived)
        if proc.returncode != 0:
            raise AssertionError("the standalone producer cannot build the graph: \n %s" % text_of(proc))
        cls.with_graph = os.path.join(TMP, "graph.project.json")
        cls.graph_echo = os.path.join(TMP, "graph-echo.ikgraph")
        proc, data, _ = gui_dump("graph", "--model", LEG_PMX, "--motion", LEG_VMD, "--profile", "none",
                                 "--ik-graph", cls.derived, "--scrub", "0",
                                 "--project-save", cls.with_graph, "--project-write-graph", cls.graph_echo)
        if proc.returncode != 0 or data is None:
            raise AssertionError("a session with the graph cannot save a project file: \n %s" % text_of(proc))
        cls.graph_dump = data

    def test_graph_blob_round_trips_byte_for_byte(self):
        self.assertEqual(read_bytes(self.graph_echo), read_bytes(self.derived),
                         "the graph the session hands back is not the derived graph verbatim")
        again = work("graph-again.project.json")
        echo2 = work("graph-echo-2.ikgraph")
        proc, data, _ = gui_dump("graph-load", "--project-load", self.with_graph, "--scrub", "0",
                                 "--project-save", again, "--project-write-graph", echo2)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(read_bytes(echo2), read_bytes(self.derived), "the graph loaded back from the project file changed")
        self.assertEqual(sha256_of(again), sha256_of(self.with_graph),
                         "a project file with the graph is not byte-for-byte identical after reading it back and "
                         "writing it out: \n %s" % text_of(proc))
        doc = load_project(self.with_graph)
        blob = doc["ik_graph"]
        self.assertTrue(blob["present"], "%r" % (blob,))
        self.assertEqual(blob["format"], "mmdm.project.ikgraph/1", "%r" % (blob,))
        carrier = "text" if "text" in blob else "hex"
        payload = blob[carrier].encode("utf-8") if carrier == "text" else bytes.fromhex(blob[carrier])
        self.assertEqual(payload, read_bytes(self.derived), "the bytes of that field in the project file differ from the derived graph")
        self.assertEqual(blob["sha256"], hashing.sha256_bytes(payload), "%r" % (blob,))
        self.assertEqual(blob["bytes"], len(payload), "%r" % (blob,))
        self.assertEqual(data["project"]["graph_bytes"], len(payload))
        self.assertEqual(data["project"]["graph_sha256"], hashing.sha256_bytes(payload))
        self.assertEqual(data["project"]["graph_carrier"], carrier)
        self.assertEqual(data["ik_graph_text_sha256"],
                         hashing.sha256_bytes(read_bytes(self.derived)))

    def test_a_graph_that_does_not_match_the_model_is_refused_by_name(self):
        def mutate(doc):
            doc["scene"]["models"][0]["reference"] = relative_reference(OTHER_PMX, self.with_graph)

        patched = patch_json(self.with_graph, work("wrong-model.project.json"), mutate)
        proc, _, _ = gui_dump("wrong-model", "--project-load", patched, "--scrub", "0")
        self.assertNotEqual(proc.returncode, 0, "a graph that does not match the model was loaded: \n %s" % text_of(proc))
        text = text_of(proc)
        self.assertIn("constraint graph", text, "the refusal does not name the constraint graph: %s" % text)
        self.assertIn("does not match", text, "the refusal does not say that it does not match the model: %s" % text)
        self.assertIn("6", text, "the refusal does not name that the graph was built over 6 bones: %s" % text)
        proc2, data2, _ = gui_dump("graph-control", "--project-load", self.with_graph, "--scrub", "0")
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(data2["ik_graph_constraints"], 1)
        def corrupt(doc):
            payload = b"this is not an ikgraph\n"
            doc["ik_graph"]["text"] = payload.decode("utf-8")
            doc["ik_graph"]["bytes"] = len(payload)
            doc["ik_graph"]["sha256"] = hashing.sha256_bytes(payload)
            self.assertNotIn("text_hex", doc["ik_graph"], "this change was carried by text")

        broken = patch_json(self.with_graph, work("broken-graph.project.json"), corrupt)
        proc3, _, _ = gui_dump("broken-graph", "--project-load", broken, "--scrub", "0")
        self.assertNotEqual(proc3.returncode, 0, "a graph with broken content was loaded: \n %s" % text_of(proc3))
        self.assertIn("constraint graph", text_of(proc3), "the refusal does not name the constraint graph: %s" % text_of(proc3))


    def test_a_self_inconsistent_blob_is_refused_by_name(self):
        def break_digest(doc):
            doc["ik_graph"]["sha256"] = "0" * 64

        def break_bytes(doc):
            doc["ik_graph"]["bytes"] = int(doc["ik_graph"]["bytes"]) + 1

        cases = (("blob-digest", break_digest, "sha256"), ("blob-bytes", break_bytes, "bytes"))
        for name, mutate, field in cases:
            patched = patch_json(self.with_graph, work(name + ".project.json"), mutate)
            proc, _, _ = gui_dump(name, "--project-load", patched, "--scrub", "0")
            self.assertNotEqual(proc.returncode, 0,
                                "the self-consistent field %s was broken and read in anyway: \n %s" % (field, text_of(proc)))
            self.assertIn("ik_graph." + field, text_of(proc),
                          "the refusal does not name ik_graph.%s: \n %s" % (field, text_of(proc)))
            self.assertIn("contradicts itself", text_of(proc),
                          "the refusal does not say that it contradicts itself: \n %s" % text_of(proc))
        proc, data, _ = gui_dump("blob-control", "--project-load", self.with_graph, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(data["project"]["loaded"], "%r" % (data["project"],))


class ProjectExportSurfaceTest(ProjectFixture):
    BONE = "全ての親"

    def test_the_delivery_does_not_depend_on_the_project_file(self):
        before = (sha256_of(LEG_PMX), sha256_of(LEG_VMD))
        project = os.path.join(TMP, "surface.project.json")
        proc, _, _ = gui_dump("surface", "--model", LEG_PMX, "--motion", LEG_VMD, "--profile", "none",
                              "--scrub", "0", "--project-save", project)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(os.path.isfile(project), "the project file did not land on disk => the premise of this case does not hold")
        self.assertEqual((sha256_of(LEG_PMX), sha256_of(LEG_VMD)), before,
                         "the save/load of the project file modified the source assets (PMX / VMD) -- they have to be read-only")
        out_with = work("delivery-with-project.vmd")
        proc_cli = run_cli("motion_set_key", "--model", LEG_PMX, "--motion", LEG_VMD, "--bone", self.BONE,
                           "--frame", "5", "--translation", "1,2,3", "--rotation", "0,0,0,1",
                           "--output", out_with)
        self.assertEqual(proc_cli.returncode, 0, text_of(proc_cli))
        os.remove(project)
        self.assertFalse(os.path.isfile(project))
        out_without = work("delivery-without-project.vmd")
        proc_cli2 = run_cli("motion_set_key", "--model", LEG_PMX, "--motion", LEG_VMD, "--bone", self.BONE,
                            "--frame", "5", "--translation", "1,2,3", "--rotation", "0,0,0,1",
                            "--output", out_without)
        self.assertEqual(proc_cli2.returncode, 0,
                         "the delivery path no longer runs once the project file is deleted: \n %s" % text_of(proc_cli2))
        self.assertEqual(sha256_of(out_with), sha256_of(out_without),
                         "the delivered VMD depends on whether the project file is there (it must not show up on the export surface)")
        self.assertEqual((sha256_of(LEG_PMX), sha256_of(LEG_VMD)), before, "the source asset changed")
        self.assertGreater(os.path.getsize(out_with), 0)
