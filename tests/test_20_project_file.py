#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是1 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
第四刀（票 08）：删掉的两条 —— "载入是新会话、栈是空的"与 test_17 的 appendix 2 判同一件事；"每一层的未知成员都保住"与"未知成员逐字保住"是同一件坏事的两个样本（留后者，它带 sha 固定点）。重新立层次变体的条件：某一层的未知成员走的是另一条读侧路径。"""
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


# 64 字节插值块的规范布局（VMD 格式）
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




class ProjectGravityIsAProjectInputTest(unittest.TestCase):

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


class ProjectFormatTest(ProjectFixture):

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
