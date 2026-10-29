#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10：装配交出的那一批字节分成两半——静置网格（一次性）与骨矩阵流（每拍）。

判的都是产品自报的读数：viewport_dump 写下的那几格（每个实例的 vertex_count / bone_count /
bone_matrix_rows / bone_matrix_bytes / morph_weight_bytes / bone_stream_version / bone_matrices /
morph_weights，以及顶上的 vertex_bytes / batch_digest_version / batch_sha256），加上判据自己从资产
里读出来的顶点数与骨数。期望值来自资产的读数与"每骨一行 4×4"这一条定义，不抄产品的中间量，不读源码
文本，不取任何钟。

一、两半各自说得清：每个实例的骨矩阵流有骨数加一行（最后那行是单位矩阵），它的字节就是行数乘 64；
    形态权重按每四个形态一行算字节；静置那一半的字节等于顶点数乘 32。
二、静置那一半不随帧变：同一份资产的两帧上，静置顶点流的 sha256 逐字节相同，而骨矩阵流有的行不同、
    它自己的 sha256 也不同，整批的摘要因此也不同（换的是每拍那一半，不是静置那一半）。
三、每拍那一半的量级是骨数而不是顶点数：标准资产（miku，两万五千顶点、两百零六根骨）上每个实例的
    骨矩阵字节是 207×64 = 13248，而它的静置网格是 25164×32 = 805248 —— 同一份字节账的两边，差 60.8 倍。
    标准资产缺失时红并给下载入口，不 skip。
四、被形态驱动的那一帧不多传一个顶点字节：同一份资产的第 0 帧（形态权重 0）与第 12 帧（形态真的被
    驱动，读数里 morph_weights 有一个非零）上，每拍的骨矩阵字节与形态权重字节一模一样——形态偏移表
    常驻，每拍只传权重。
五、摘要带版本：那一格报的是视口作用域自己的版本（不是编辑数据那一份）。

射程：它判的是"装配交出的两半各自的字节账、静置那一半不随帧变、每拍的负载是骨数量级、形态不把顶点
拖进每拍"。它不判 GPU 与 CPU 蒙出来的像素（那是 300 的两臂对照）、不判浮点逐位（两个渲染器的着色本来
就不共用）、也不判非 D3D11 后端上的顶点缓冲策略。

反证不在这里：产品级的注入（把骨矩阵流的版本号冻成常量，摘要与上传账必红）住在 178 的 stuck 那一臂；
这一份判的是读数本身与它们的字节账，逐格把坏读数喂回判定函数的反证在下面每一条判据旁边。

成对交付：正控是 miku 与三个样机上的真跑读数；反证是把四类坏读数（每拍字节按顶点数长、最后一行不是
单位矩阵、静置那一半跟着帧变、摘要的版本报成编辑数据那一份）喂进同一批判定函数，判决必须红。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth as gt  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t299-bone-matrix-stream")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

#: 骨矩阵流的一行是一个 4×4 的 float。
MATRIX_BYTES = 64
#: 静置顶点流的一行是 position.xyz normal.xyz uv.xy。
VERTEX_BYTES = 32
#: 形态权重每四个形态一行（四个 float）。
MORPH_ROW_BYTES = 16
#: 视口作用域那一份摘要自己的版本。
VIEWPORT_DIGEST_VERSION = "mmdm.viewport-digest/2"
#: 标准资产自己写的两个数与那两行字节。
MIKU_VERTICES = 25164
MIKU_BONES = 206
MIKU_STILL_BYTES = MIKU_VERTICES * VERTEX_BYTES
MIKU_BEAT_BYTES = (MIKU_BONES + 1) * MATRIX_BYTES
#: 形态驱动的那一臂：structure-groups.vmd 的形态键在第 12 帧。
MORPH_FRAME = 12

INJECTIONS = ("MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_VIEWPORT_POSE_IDENTITY", "MMDM_RHI_BACKEND")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def dump(name, frame=0, motion=True):
    """一次数据路径的真跑读数。motion=False = 不交动作（形态权重因此全为 0），用来对照被驱动的那一帧。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "%s-%d-%d.json" % (os.path.basename(name), frame, 1 if motion else 0))
    if os.path.exists(path):
        os.remove(path)
    model = name if os.path.isabs(name) else os.path.join(FIXTURES, name + ".pmx")
    turn = os.path.join(FIXTURES, name + ".vmd")
    argv = [CLI, "viewport_dump", "--output", path, "--model", model, "--frame", str(frame),
            "--print-vertices", "0"]
    if motion and os.path.isfile(turn):
        argv += ["--motion", turn]
    env = dict(os.environ)
    for one in INJECTIONS:
        env.pop(one, None)
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                          env=env)
    blob = (proc.stdout or "") + (proc.stderr or "")
    data = None
    if proc.returncode == 0 and os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, blob


def identity_row():
    return [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]


def halves_problems(label, data):
    """两半各自的字节账说得清 -> [问题]。"""
    problems = []
    instances = data.get("instances") or []
    if not instances:
        return ["%s: this reading carries no instance at all, so the two halves have nothing to account for" % label]
    still = 0
    for instance in instances:
        bones = instance.get("bone_count")
        rows = instance.get("bone_matrix_rows")
        printed = instance.get("bone_matrices") or []
        if not isinstance(bones, int) or bones <= 0:
            problems.append("%s: instance %r reports bone_count %r; a bone matrix stream names the bones it carries"
                            % (label, instance.get("index"), bones))
            continue
        if rows != bones + 1:
            problems.append("%s: instance %r carries %r row(s) for %d bone(s); the stream is one row per bone plus"
                            " the identity row that stands for 'no bone'"
                            % (label, instance.get("index"), rows, bones))
        if len(printed) != rows:
            problems.append("%s: instance %r says %r row(s) and prints %d"
                            % (label, instance.get("index"), rows, len(printed)))
        if instance.get("bone_matrix_bytes") != rows * MATRIX_BYTES:
            problems.append("%s: instance %r reports %r bone matrix byte(s) for %r row(s) of %d bytes"
                            % (label, instance.get("index"), instance.get("bone_matrix_bytes"), rows, MATRIX_BYTES))
        if printed and [round(value, 6) for value in printed[-1]] != identity_row():
            problems.append("%s: instance %r's last bone matrix row is %r; that row is the identity one"
                            % (label, instance.get("index"), printed[-1]))
        morphs = len(instance.get("morph_weights") or [])
        wanted = ((morphs + 3) // 4) * MORPH_ROW_BYTES
        if instance.get("morph_weight_bytes") != wanted:
            problems.append("%s: instance %r reports %r morph weight byte(s) for %d morph(s), expected %d"
                            % (label, instance.get("index"), instance.get("morph_weight_bytes"), morphs, wanted))
        still += instance.get("vertex_count", 0) * VERTEX_BYTES
    if data.get("vertex_bytes") != still:
        problems.append("%s: vertex_bytes reads %r, and the instances carry %d byte(s) of still vertices"
                        % (label, data.get("vertex_bytes"), still))
    return problems


def still_holds_problems(label, before, after):
    """静置那一半不随帧变，而骨矩阵流真的换了 -> [问题]。"""
    problems = []
    if before.get("vertex_bytes_sha256") != after.get("vertex_bytes_sha256"):
        problems.append("%s: the still vertex stream's sha256 is %s on one frame and %s on the other: that half is"
                        " the asset's own geometry and it moved between frames"
                        % (label, before.get("vertex_bytes_sha256"), after.get("vertex_bytes_sha256")))
    if before.get("bone_matrix_sha256") == after.get("bone_matrix_sha256"):
        problems.append("%s: the bone matrix stream's sha256 is %s on both frames: nothing about the pose changed, so"
                        " 'the still half did not move' is judged next to a stream that did not move either"
                        % (label, before.get("bone_matrix_sha256")))
    if before.get("batch_sha256") == after.get("batch_sha256"):
        problems.append("%s: the batch digest is %s on both frames: it does not read this beat's bone matrix stream"
                        % (label, before.get("batch_sha256")))
    moved = 0
    for one, two in zip(before.get("instances") or [], after.get("instances") or []):
        for left, right in zip(one.get("bone_matrices") or [], two.get("bone_matrices") or []):
            if [round(value, 6) for value in left] != [round(value, 6) for value in right]:
                moved += 1
    if moved == 0:
        problems.append("%s: not one bone matrix row differs between the two frames" % label)
    return problems


def beat_is_bones_problems(label, data, vertices, bones):
    """每拍那一半的量级是骨数：每实例 (骨数 + 1) × 64，与顶点数无关 -> [问题]。"""
    problems = []
    instances = data.get("instances") or []
    if not instances:
        return ["%s: this reading carries no instance" % label]
    for instance in instances:
        if instance.get("vertex_count") != vertices or instance.get("bone_count") != bones:
            problems.append("%s: instance %r carries %r vertex/vertices and %r bone(s); this asset has %d and %d"
                            % (label, instance.get("index"), instance.get("vertex_count"),
                               instance.get("bone_count"), vertices, bones))
        if instance.get("bone_matrix_bytes") != (bones + 1) * MATRIX_BYTES:
            problems.append("%s: the per-beat bone matrix bytes read %r, expected (bones + 1) x %d = %d"
                            % (label, instance.get("bone_matrix_bytes"), MATRIX_BYTES, (bones + 1) * MATRIX_BYTES))
        beat = (instance.get("bone_matrix_bytes") or 0) + (instance.get("morph_weight_bytes") or 0)
        still = (instance.get("vertex_count") or 0) * VERTEX_BYTES
        if not beat * 50 < still:
            problems.append("%s: this beat moved %d byte(s) of bone matrices and morph weights while the still mesh"
                            " is %d byte(s): the per-beat half has to be two orders of magnitude below the vertex"
                            " count" % (label, beat, still))
    return problems


def morph_frame_problems(label, quiet, driven):
    """被形态驱动的那一帧不多传一个顶点字节 -> [问题]。"""
    problems = []
    quiet_weights = [value for instance in quiet.get("instances") or [] for value in instance.get("morph_weights") or []]
    driven_weights = [value for instance in driven.get("instances") or [] for value in instance.get("morph_weights") or []]
    if not quiet_weights or not driven_weights:
        return ["%s: one of the two frames carries no morph weight at all, so 'the shape key did not add vertices'"
                " would be read off an emptiness" % label]
    if all(value == 0 for value in driven_weights):
        problems.append("%s: every morph weight on the driven frame is 0: the shape key was not driven" % label)
    if quiet_weights == driven_weights:
        problems.append("%s: the two frames carry the same morph weights, so the second one is not a driven frame"
                        % label)
    for one, two in zip(quiet.get("instances") or [], driven.get("instances") or []):
        if one.get("bone_matrix_bytes") != two.get("bone_matrix_bytes"):
            problems.append("%s: instance %r moved %r and %r bone matrix byte(s) on the two frames"
                            % (label, one.get("index"), one.get("bone_matrix_bytes"), two.get("bone_matrix_bytes")))
        if one.get("morph_weight_bytes") != two.get("morph_weight_bytes"):
            problems.append("%s: instance %r moved %r and %r morph weight byte(s): a driven frame costs the same as"
                            " a quiet one" % (label, one.get("index"), one.get("morph_weight_bytes"),
                                              two.get("morph_weight_bytes")))
    return problems


def version_problems(label, data, version=VIEWPORT_DIGEST_VERSION):
    """摘要带版本，且那一格不是编辑数据那一份 -> [问题]。"""
    problems = []
    if data.get("batch_digest_version") != version:
        problems.append("%s: the viewport batch digest reports version %r, expected %r"
                        % (label, data.get("batch_digest_version"), version))
    for cell in ("batch_sha256", "bone_matrix_sha256"):
        if not SHA256.match(data.get(cell) or ""):
            problems.append("%s: %s is %r, which is not a sha256" % (label, cell, data.get(cell)))
    return problems


def doctor(data, cell, value, index=0):
    """把读数里的一格改掉：改了那一格，判决必须红（这一条判据不是空的）。"""
    copy = json.loads(json.dumps(data))
    copy["instances"][index][cell] = value
    return copy


class TheBoneMatrixStreamTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.dumps = {}
        for name in ("single-joint-pendulum", "sdef-skin", "structure-groups"):
            cls.dumps[name] = dump(name, 0)
        for name in ("single-joint-pendulum", "structure-groups"):
            cls.dumps["%s@%d" % (name, MORPH_FRAME)] = dump(name, MORPH_FRAME)
        #   被形态驱动的那一帧（动作把它推到 0.5）与同一份资产不交动作的那一帧（权重全 0）。
        cls.dumps["structure-groups-quiet"] = dump("structure-groups", 0, motion=False)
        cls.dumps["miku"] = dump(gt.require_miku(), 0, motion=False)

    def reading(self, name):
        proc, data, blob = self.dumps[name]
        self.assertEqual(proc.returncode, 0, "the assembly's own reading has to be green:\n%s" % blob)
        self.assertIsNotNone(data, "no JSON was parsed for %s:\n%s" % (name, blob))
        return data

    def test_the_two_halves_are_accounted_for(self):
        for name in ("single-joint-pendulum", "sdef-skin", "structure-groups", "miku"):
            problems = halves_problems(name, self.reading(name))
            print("[T299-halves] %s: %s" % (name, "no problem" if not problems else problems))
            self.assertEqual(problems, [], "\n".join(problems))

    def test_the_still_half_does_not_follow_the_frame(self):
        for name in ("single-joint-pendulum", "structure-groups"):
            before = self.reading(name)
            after = self.reading("%s@%d" % (name, MORPH_FRAME))
            label = "%s frames 0 and %d" % (name, MORPH_FRAME)
            problems = still_holds_problems(label, before, after)
            print("[T299-still] %s: still=%s beat=%s" % (name, before.get("vertex_bytes_sha256"),
                                                         before.get("bone_matrix_sha256")))
            self.assertEqual(problems, [], "\n".join(problems))

    def test_the_per_beat_half_is_bone_sized_on_the_standard_asset(self):
        data = self.reading("miku")
        first = (data.get("instances") or [{}])[0]
        problems = beat_is_bones_problems("miku", data, MIKU_VERTICES, MIKU_BONES)
        print("[T299-standard] miku: still %r bytes for both instances, per beat %r bone matrix byte(s) + %r morph"
              " weight byte(s) (207 x 64 = %d)" % (data.get("vertex_bytes"), first.get("bone_matrix_bytes"),
                                                   first.get("morph_weight_bytes"), MIKU_BEAT_BYTES))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(data.get("vertex_bytes"), 2 * MIKU_STILL_BYTES,
                         "the still mesh of the standard asset (placed twice) is %r bytes, expected 2 x %d"
                         % (data.get("vertex_bytes"), MIKU_STILL_BYTES))

    def test_a_driven_shape_key_does_not_add_a_vertex_to_the_beat(self):
        problems = morph_frame_problems("structure-groups", self.reading("structure-groups-quiet"),
                                        self.reading("structure-groups"))
        print("[T299-morph] structure-groups with and without the motion: %s"
              % ("no problem" if not problems else problems))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_batch_digest_carries_its_own_version(self):
        for name in ("single-joint-pendulum", "miku"):
            data = self.reading(name)
            problems = version_problems(name, data)
            print("[T299-version] %s: version=%r" % (name, data.get("batch_digest_version")))
            self.assertEqual(problems, [], "\n".join(problems))

    #   反证：把坏读数喂进同一批判定函数，判决必须红。

    def test_a_beat_that_grew_to_the_vertex_count_is_red(self):
        data = self.reading("single-joint-pendulum")
        first = (data.get("instances") or [{}])[0]
        grown = doctor(data, "bone_matrix_bytes", first.get("vertex_count", 24) * VERTEX_BYTES)
        problems = halves_problems("grown", grown) + beat_is_bones_problems(
            "grown", grown, first.get("vertex_count", 24), first.get("bone_count"))
        self.assertTrue(problems, "a beat that uploaded one bone matrix per vertex is still judged as fine")
        self.assertIn("bone matrix byte", " ".join(problems))

    def test_a_stream_without_the_identity_row_is_red(self):
        data = self.reading("sdef-skin")
        blank = [[0.0] * 16 for _ in range(len(data["instances"][0]["bone_matrices"]))]
        problems = halves_problems("no-identity", doctor(data, "bone_matrices", blank))
        self.assertTrue(problems, "a stream whose last row is not the identity row is still judged as fine")
        self.assertIn("identity one", " ".join(problems))

    def test_a_still_half_that_moved_is_red(self):
        before = self.reading("single-joint-pendulum")
        moved = json.loads(json.dumps(before))
        moved["vertex_bytes_sha256"] = "0" * 64
        problems = still_holds_problems("moved", moved, self.reading("single-joint-pendulum@%d" % MORPH_FRAME))
        self.assertTrue(problems, "a still mesh that moved between two frames is still judged as fine")
        self.assertIn("it moved between frames", " ".join(problems))

    def test_a_digest_versioned_as_the_edit_data_is_red(self):
        data = json.loads(json.dumps(self.reading("miku")))
        data["batch_digest_version"] = "mmdm.edit-digest/2"
        problems = version_problems("edit-version", data)
        self.assertTrue(problems, "a viewport digest reporting the edit data's version is still judged as fine")
        self.assertIn("mmdm.viewport-digest/2", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
