#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11：两个模型的 FK 与蒙皮各走各的线程，物理步进仍串行 —— 两条臂交出的字节逐位相同。

这一条判什么（每一句都只说它自己那件事）：

一、两模型、三十帧、三种顶点规模（小 4 / 中 256 / 大 16384 个顶点）：默认那一臂（串行）与并行臂
  （$MMDM_MODEL_THREADS=4）交出的骨世界矩阵、蒙皮后的位置与法线逐字节相同。字节由器械
  model_arms_test.exe 写成盘上的两份产物（<臂>.bones.bin / <臂>.skinned.bin），本模块只比字节。
二、并行臂的前提：它真的跑在多条线程上（器械自报 threads / resident / starts），而两条臂付的轮次与
  逐模型作业数相同 —— 换线程数不换这一拍干的活；一分模型每帧各蒙一次。
三、反证：把并行臂的结果挪一帧（产品级注入 $MMDM_MODEL_THREADS_SHIFT=1），逐位判据立刻红，红里点名
  第一处差异落在第几帧、第几份模型、哪根骨（名字由产品自己的 inspect 读出）的哪个分量，以及两边的值。

期望值从哪来：骨的名字来自产品对那份 .pmx 的 inspect（不是本模块自己写的字面量）；样机由产品自己的
  generate_fixtures 从 spec 写出来（落在 build/test-tmp 下，不进 assets/）；逐位相等由两条臂互相比出。

判不了什么：不判墙钟（并行臂快不快不在这一条里，那是 bench 与手工对照的事）；不判物理步进的并行
  （它按票面仍是串行的，这里也判不到）；不判模型数超过核数时的收益；不判 GUI 那条路径。
"""
import json
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402 —— 临时文件的唯一落点

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
INSTRUMENT = os.path.join(BUILD, "model_arms_test.exe")
INSTRUMENT_HINT = ("build first (or set MMDM_BUILD): the target is model_arms_test, declared in"
                   " src/session/CMakeLists.txt")
TMP = tmp_root.tmp_dir("t311-parallel-arms")

#: 三种顶点规模：每份模型几个四边形（一个四边形 4 个顶点）。小 / 中 / 大。
SCALES = (("small", 1), ("medium", 64), ("large", 4096))
#: 这一条量的帧数（票面写的就是三十帧）。
FRAMES = 30

#: 两条臂：不设开关 = 串行（今天的样子）；$MMDM_MODEL_THREADS=4 = 四条线程跑逐模型的活。
SERIAL_ENV = {}
PARALLEL_ENV = {"MMDM_MODEL_THREADS": "4"}
#: 反证那一臂：并行臂的结果挪一帧（只在多线程那一支上生效）。
SHIFT_ENV = {"MMDM_MODEL_THREADS": "4", "MMDM_MODEL_THREADS_SHIFT": "1"}
#: 反证那一臂：两条模型的警告按"谁先跑完"合并（这一票的合并规则要排掉的那种竞赛）。
BY_FINISH_ENV = {"MMDM_MODEL_THREADS": "4", "MMDM_MODEL_THREADS_WARNINGS_BY_FINISH": "1"}
#: 反证那一臂：蒙皮自己单独一轮（这一票拿掉的那种形状）。
SKIN_ROUND_ENV = {"MMDM_MODEL_THREADS": "4", "MMDM_MODEL_THREADS_SKIN_ROUND": "1"}
#: 反证那一臂：每一轮都新建线程（"每帧建线程"那一挡）。
SPAWN_ENV = {"MMDM_MODEL_THREADS": "4", "MMDM_MODEL_THREADS_SPAWN_PER_ROUND": "1"}
#: 两份模型各自那根"从外部付与"的骨在这份资产里的下标（spec 的声明次序：center、arm、guest）。
GUEST_INDEX = 2
#: 这一族的开关名：跑之前全部从环境里清掉，免得外面的一个变量替这一跑做决定。
INJECTIONS = ("MMDM_MODEL_THREADS", "MMDM_MODEL_THREADS_SHIFT", "MMDM_MODEL_THREADS_SKIN_ROUND",
              "MMDM_MODEL_THREADS_WARNINGS_BY_FINISH", "MMDM_MODEL_THREADS_SPAWN_PER_ROUND",
              "MMDM_MODEL_SLOTS_FROM_THE_BATCH", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_VIEWPORT_POSE_IDENTITY",
              "MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH")
#: 两份模型各自那根"从外部付与"的骨：名字不同，于是同一个 code 的两条消息分得开。
#: （共享的 code 与"下标小的那条留下"由 test_312 判。）
GUEST_BONES = ("bone.head", "bone.neck")
#: 那一份资产里被动作驱动的骨：两份模型都是这一根。
MOVING_BONE = "bone.arm"

FIELD = re.compile(r"([a-z_]+)=(\S+)")


def fold(text, limit=1200):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def work(directory, name):
    path = os.path.join(TMP, directory)
    os.makedirs(path, exist_ok=True)
    return os.path.join(path, name)


def spec_text(fixture, guest, quads):
    """一份样机的 spec：产品自己的 generate_fixtures 读它写出 .pmx 与 .vmd。"""
    lines = ["fixture " + fixture,
             "",
             'pmx version=2.0 model_name="model.structure-group" model_name_en="' + fixture + '"',
             "",
             'material name="material.bare" name_en="bare" index_count=%d' % (6 * quads),
             "",
             'bone name="bone.center" name_en="center" position=(0,8,0) parent_index=none tail_offset=(0,1,0)'
             " flags=(rotatable, movable, visible, controllable)",
             'bone name="bone.arm" name_en="arm" position=(1,8,0) parent_index="bone.center"'
             " tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable)",
             'bone name="%s" name_en="guest" position=(0,9,0) parent_index=none tail_offset=(0,1,0)'
             " flags=(rotatable, movable, visible, controllable, external_parent)" % guest,
             ""]
    for quad in range(quads):
        x = 1.0 + (quad // 64) * 0.05
        y = 8.0 + (quad % 64) * 0.05
        lines.append('quad bone="bone.arm" center=(%.3f,%.3f,0) right=(1,0,0) up=(0,1,0) half=(0.5,0.5)'
                     " normal=(0,0,-1) winding=forward" % (x, y))
    lines += ["",
              'vmd version=2 model_name="model.structure-group" kind=model_motion measures=bone',
              "",
              'bone_key bone_name="%s" frame=0 position=(1,8,0) rotation=(0,0,0,1)' % MOVING_BONE,
              'bone_key bone_name="%s" frame=%d position=(3,8,0) rotation=(0,0,0,1)' % (MOVING_BONE, FRAMES - 1),
              ""]
    return "\n".join(lines)


def run_cli(*argv):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env)


_PAIRS = {}


def fixtures():
    """三种规模、每种两份模型：产品自己从 spec 写出来（唯一来源是产品的 generate_fixtures）。"""
    if _PAIRS:
        return _PAIRS
    if not os.path.isfile(MMDM):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % MMDM)
    for scale, quads in SCALES:
        spec_dir = os.path.join(TMP, "specs-" + scale)
        out_dir = os.path.join(TMP, "models-" + scale)
        os.makedirs(spec_dir, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)
        for at, guest in enumerate(GUEST_BONES):
            fixture = "t311-%s-%s" % (scale, "ab"[at])
            with open(os.path.join(spec_dir, fixture + ".spec"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(spec_text(fixture, guest, quads))
        proc = run_cli("generate_fixtures", "--spec-dir", os.path.relpath(spec_dir, ROOT),
                       "--output-dir", os.path.relpath(out_dir, ROOT))
        if proc.returncode != 0 or "verification failed" in (proc.stdout or ""):
            raise AssertionError("the product would not write the fixtures this module judges (rc=%d): %s"
                                 % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
        pair = []
        for at in range(len(GUEST_BONES)):
            fixture = "t311-%s-%s" % (scale, "ab"[at])
            pair.append({"model": os.path.join(out_dir, fixture + ".pmx"),
                         "motion": os.path.join(out_dir, fixture + ".vmd")})
        _PAIRS[scale] = pair
    return _PAIRS


def bones_of(model_path):
    """那份 .pmx 的骨表按次序：名字来自产品自己的 inspect（不是本模块写的字面量）。"""
    proc = run_cli("inspect", "--model", os.path.relpath(model_path, ROOT), "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("inspecting %s failed (rc=%d): %s"
                             % (model_path, proc.returncode, fold(proc.stderr or proc.stdout)))
    return [bone["name"] for bone in json.loads(proc.stdout)["models"][0]["bones"]]


def rows_of(text):
    """器械那一行一行：标头 + 那一行的格。WARN 那一行的 message 是 JSON，单独拆。"""
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        head, _, rest = line.partition(" ")
        if head == "WARN":
            found = re.match(r"label=(\S+) index=(\d+) code=(\S+) message=(.*)$", rest)
            if found is None:
                raise AssertionError("the instrument printed a WARN row this module cannot read: %r" % line)
            out.append(("WARN", {"label": found.group(1), "index": int(found.group(2)),
                                 "code": found.group(3), "message": json.loads(found.group(4))}))
            continue
        fields = dict(FIELD.findall(rest))
        out.append((head, fields))
    return out


def numbers(fields, key, where):
    value = fields.get(key)
    if not isinstance(value, str) or not value:
        raise AssertionError("%s: the instrument's row carries no %r cell (it reads %r)" % (where, key, fields))
    try:
        return [int(part) for part in value.split(",")]
    except ValueError:
        raise AssertionError("%s: the instrument's %r cell is not a list of whole numbers (it reads %r)"
                             % (where, key, value))


def whole(fields, key, where):
    values = numbers(fields, key, where)
    if len(values) != 1:
        raise AssertionError("%s: the instrument's %r cell is not one whole number (it reads %r)" % (where, key, values))
    return values[0]


def run_arm(scale, label, env, extra=()):
    """一条臂：器械把这一趟的字节写到 <dir>/<label>.*.bin，把读数印出来。"""
    if not os.path.isfile(INSTRUMENT):
        raise unittest.SkipTest("the instrument %s is missing; %s" % (INSTRUMENT, INSTRUMENT_HINT))
    pair = fixtures()[scale]
    directory = os.path.join(TMP, label)
    os.makedirs(directory, exist_ok=True)
    argv = [INSTRUMENT]
    for one in pair:
        argv += ["--model", one["model"], "--motion", one["motion"]]
    argv += ["--frames", str(FRAMES), "--label", label, "--out", directory]
    argv += list(extra)
    environment = dict(os.environ)
    for name in INJECTIONS:
        environment.pop(name, None)
    environment.update(env)
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=environment)
    if proc.returncode != 0:
        raise AssertionError("the instrument ended rc=%d on the %s arm: %s"
                             % (proc.returncode, label, fold((proc.stdout or "") + (proc.stderr or ""))))
    rows = rows_of(proc.stdout)
    shape = {}
    reading = {}
    warnings = []
    produced = {}
    for head, fields in rows:
        if head == "SHAPE":
            shape = fields
        elif head == "ARM":
            reading = fields
        elif head == "WARN":
            warnings.append((fields["code"], fields["message"]))
        elif head == "BYTES":
            produced = fields
    if not shape or not reading:
        raise AssertionError("the instrument printed no SHAPE/ARM row for the %s arm: %s"
                             % (label, fold(proc.stdout)))
    return {"label": label, "dir": directory, "text": proc.stdout, "shape": shape, "arm": reading,
            "warnings": warnings, "bytes": produced,
            "bones": os.path.join(directory, label + ".bones.bin"),
            "skinned": os.path.join(directory, label + ".skinned.bin")}


def read_floats(path, limit=None):
    with open(path, "rb") as handle:
        raw = handle.read()
    count = len(raw) // 4
    values = struct.unpack("<%df" % count, raw[:count * 4])
    return values if limit is None else values[:limit]


def first_difference(left, right, shape):
    """两份骨矩阵流的第一个不同的分量：第几帧、第几份模型、哪根骨、哪个分量，以及两边的值。"""
    bones = numbers(shape, "bones", "the shape row")
    frames = whole(shape, "frames", "the shape row")
    a = read_floats(left)
    b = read_floats(right)
    if len(a) != len(b):
        return {"kind": "the two files are not even the same length", "left_bytes": len(a) * 4,
                "right_bytes": len(b) * 4}
    for index in range(len(a)):
        if struct.pack("<f", a[index]) == struct.pack("<f", b[index]):
            continue
        frame_floats = sum(bones) * 16
        frame, at = divmod(index, frame_floats)
        model = 0
        while at >= bones[model] * 16:
            at -= bones[model] * 16
            model += 1
        bone, component = divmod(at, 16)
        return {"frame": frame, "model": model, "bone": bone, "component": component,
                "left": a[index], "right": b[index]}
    return None


def difference_text(found, names):
    if found is None:
        return "the two arms handed over the same bytes"
    if "kind" in found:
        return "%s (%d vs %d bytes)" % (found["kind"], found["left_bytes"], found["right_bytes"])
    bone = names[found["model"]][found["bone"]] if found["bone"] < len(names[found["model"]]) else "?"
    return ("frame %d, model %d, bone #%d ('%s'), component m[%d]: %r vs %r"
            % (found["frame"], found["model"], found["bone"], bone, found["component"],
               found["left"], found["right"]))


_RUNS = {}


def a_run(scale, label, env, extra=()):
    key = (scale, label)
    if key not in _RUNS:
        _RUNS[key] = run_arm(scale, label, env, extra)
    return _RUNS[key]


def names_of(scale):
    return [bones_of(one["model"]) for one in fixtures()[scale]]


class TheTwoArmsHandOverTheSameBytesTest(unittest.TestCase):

    def test_the_bytes_are_the_same_at_every_vertex_scale(self):
        problems = []
        for scale, quads in SCALES:
            serial = a_run(scale, "t311-%s-serial" % scale, SERIAL_ENV)
            parallel = a_run(scale, "t311-%s-parallel" % scale, PARALLEL_ENV)
            names = names_of(scale)
            for kind, where in (("bones", "the bone world matrices"), ("skinned", "the skinned positions and normals")):
                found = first_difference(serial[kind], parallel[kind], serial["shape"])
                if found is not None:
                    problems.append("%s (%d vertices per model, %d frames): the two arms' %s are not the same bytes:"
                                    " the first difference is at %s"
                                    % (scale, 4 * quads, FRAMES, where, difference_text(found, names)))
            if not os.path.getsize(serial["bones"]) or not os.path.getsize(serial["skinned"]):
                problems.append("%s: one of the two arms wrote no bytes at all (%d + %d byte(s)): 'the same bytes'"
                                " would be a comparison of nothing with nothing"
                                % (scale, os.path.getsize(serial["bones"]), os.path.getsize(serial["skinned"])))
            print("[T311] %s (%d vertices per model, %d frames): bone matrix bytes %s / %s, skinned bytes %s / %s,"
                  " rounds %s / %s, skins %s / %s"
                  % (scale, 4 * quads, FRAMES, serial["bytes"].get("bones_bytes"),
                     parallel["bytes"].get("bones_bytes"), serial["bytes"].get("skinned_bytes"),
                     parallel["bytes"].get("skinned_bytes"), serial["arm"].get("rounds"),
                     parallel["arm"].get("rounds"), serial["arm"].get("skins"), parallel["arm"].get("skins")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_parallel_arm_really_ran_on_more_than_one_thread(self):
        problems = []
        for scale, _quads in SCALES:
            serial = a_run(scale, "t311-%s-serial" % scale, SERIAL_ENV)
            parallel = a_run(scale, "t311-%s-parallel" % scale, PARALLEL_ENV)
            where = "the %s arm" % scale
            models = len(names_of(scale))
            if whole(serial["arm"], "threads", where) != 1 or whole(serial["arm"], "resident", where) != 0:
                problems.append("%s: the arm without the switch reports %r thread(s) and %r of its own (%r): the"
                                " default arm has to be the caller alone"
                                % (where, serial["arm"].get("threads"), serial["arm"].get("resident"),
                                   serial["arm"]))
            if whole(parallel["arm"], "threads", where) != 4 or whole(parallel["arm"], "resident", where) != 3:
                problems.append("%s: the arm that asks for $MMDM_MODEL_THREADS=4 reports %r thread(s) and %r of its"
                                " own: the parallel arm has to be the one that runs on four"
                                % (where, parallel["arm"].get("threads"), parallel["arm"].get("resident")))
            for key in ("rounds", "jobs"):
                if parallel["arm"].get(key) != serial["arm"].get(key):
                    problems.append("%s: the two arms report %s=%r and %r: how many rounds and per-model jobs this"
                                    " beat pays for may not depend on how many threads run them"
                                    % (where, key, serial["arm"].get(key), parallel["arm"].get(key)))
            values = numbers(parallel["arm"], "pose_serials", where)
            if values != [FRAMES] * models:
                problems.append("%s: the per-model pose numbers read %r over %d frame(s) and %d model(s), expected"
                                " %r: the frame this fixture drives has to move every model's pose every frame,"
                                " otherwise the counter-proof below would compare two identical frames"
                                % (where, values, FRAMES, models, [FRAMES] * models))
            skins = numbers(parallel["arm"], "skins", where)
            if [value for value in skins if value < 1]:
                problems.append("%s: the per-model skin counts read %r: a model nothing skinned puts no skinned"
                                " bytes in the file this criterion compares (%r)"
                                % (where, skins, parallel["bytes"]))
            print("[T311] %s: threads %s -> %s, resident %s -> %s, starts %s -> %s, rounds %s, jobs %s, skins %s"
                  % (scale, serial["arm"].get("threads"), parallel["arm"].get("threads"),
                     serial["arm"].get("resident"), parallel["arm"].get("resident"),
                     serial["arm"].get("starts"), parallel["arm"].get("starts"), parallel["arm"].get("rounds"),
                     parallel["arm"].get("jobs"), parallel["arm"].get("skins")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_result_moved_by_one_frame_is_named(self):
        scale = "small"
        names = names_of(scale)
        serial = a_run(scale, "t311-%s-serial" % scale, SERIAL_ENV)
        parallel = a_run(scale, "t311-%s-parallel" % scale, PARALLEL_ENV)
        shifted = run_arm(scale, "t311-%s-shifted" % scale, SHIFT_ENV)
        #   正控：不注入时两条臂逐位相同（否则这一条红的是别的东西）。
        self.assertIsNone(first_difference(serial["bones"], parallel["bones"], serial["shape"]),
                          "the control arm is not green: the serial and the parallel arm differ without any"
                          " injection, so the counter-proof would spin on nothing")
        found = first_difference(serial["bones"], shifted["bones"], serial["shape"])
        self.assertIsNotNone(found, "the parallel arm's pose was moved by one frame and the bone world matrices"
                                    " came out the same: this criterion cannot see a moved result at all")
        self.assertNotIn("kind", found, "the moved arm's file does not even line up: %s" % difference_text(found, names))
        self.assertEqual((found["frame"], found["model"]), (1, 0),
                         "the first difference sits at %s, expected frame 1 of model 0: one frame of the worker"
                         " path is exactly one frame of the motion" % difference_text(found, names))
        print("[T311] the counter-proof (one frame behind): %s" % difference_text(found, names))

    def test_a_doctored_reading_of_one_component_is_named(self):
        scale = "small"
        names = names_of(scale)
        serial = a_run(scale, "t311-%s-serial" % scale, SERIAL_ENV)
        parallel = dict(a_run(scale, "t311-%s-parallel" % scale, PARALLEL_ENV))
        parallel["bones"] = work("t311-doctored", "doctored.bones.bin")
        with open(serial["bones"], "rb") as handle:
            raw = bytearray(handle.read())
        #   把并行臂那一份字节里模型 0 的第 1 根骨的第 4 个分量（m[3]，平移 x）挪半格。
        offset = (1 * 16 + 3) * 4
        value = struct.unpack("<f", raw[offset:offset + 4])[0] + 0.5
        raw[offset:offset + 4] = struct.pack("<f", value)
        with open(parallel["bones"], "wb") as handle:
            handle.write(raw)
        found = first_difference(serial["bones"], parallel["bones"], serial["shape"])
        self.assertIsNotNone(found, "a byte of the parallel arm's bone matrices was moved and the criterion called"
                                    " the two arms the same")
        self.assertEqual((found["frame"], found["model"], found["bone"], found["component"]), (0, 0, 1, 3),
                         "the doctored reading was caught at %s, and the byte this arm moved is frame 0, model 0,"
                         " bone #1, component m[3]" % difference_text(found, names))
        print("[T311] the doctored reading: %s" % difference_text(found, names))


if __name__ == "__main__":
    unittest.main(verbosity=2)
