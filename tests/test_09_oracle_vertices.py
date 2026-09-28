#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""采集器的**顶点级模式**（可选）与「默认行为逐字节不变」的负例。

背景（实测，写进脚本 docstring）：MMDBridge 暴露顶点级 API ——
  get_vertex_buffer_size() d3d9.cpp:840-843 / get_vertex_size(buf) :845-848 /
  get_vertex(buf, vpos) :850-861（pybind 绑成 VectorFloat，:1583；注册点 :1513-1515）。
所以「顶点级真值」是可采集的；但**默认行为不许变**：不加配置项时脚本必须与旧版逐字节一样。

本文件自带一个**假 mmdbridge 模块**（不复用/不改动票 09 的测试替身），按真 MMDBridge 的调用约定
（d3d9.cpp:1627-1632：整份脚本每帧 exec 到同一个 __main__ 字典）驱动采集器，断言：
  * 默认（没有 vertices 键）-> 产物目录里**只有** oracle.jsonl + provenance.json，
    oracle.jsonl **逐字节**等于期望文本，provenance.json 的键集**一个顶点字段都没有**；
  * vertices="all" / [索引] -> 额外得到 oracle.vertices.jsonl，行结构与值可逐字节断言，
    而 oracle.jsonl **仍然逐字节不变**；
  * vertices 值不认识 -> WARN 并按 none（不静默）；
  * 没有顶点 API 的 mmdbridge（= 老版本 / 票 09 的既有替身）-> 顶点模式降级为 none + WARN，
    骨骼采集照旧（这一条还用**仓库里既有的替身**跑一遍 subprocess 证明）。
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
COLLECTOR = os.path.join(ROOT, "scripts", "mmd_oracle_collect.py")
FAKE_DIR = os.path.join(HERE, "fake_mmdbridge_for_tests")
FAKE_RUNNER = os.path.join(FAKE_DIR, "run_fake_export.py")
if FAKE_DIR not in sys.path:
    sys.path.insert(0, FAKE_DIR)
import fake_mmd_scene as fake_scene  # noqa: E402  —— 搭"假 MMD 现场"（采集器副本 + 模型/动作）
PYTHON = sys.executable
TMP = os.path.join(ROOT, "build", "test-tmp", "t09-vertices")

BONES = ["ルート", "リンク0"]
# 两个顶点缓冲：不同顶点数（3 / 2），值由 (frame, buf, vpos) 确定，便于逐字节断言。
VERTEX_BUFFERS = [3, 2]


def _flat_matrix(bone, frame):
    """D3D 行向量约定（平移在 12/13/14），与真 MMDBridge get_bone_matrix 同构。"""
    return [1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            0.1 * frame, 1.0 * bone, -0.05 * frame, 1.0]


def _expected_matrix(bone, frame):
    """采集器默认 matrix_layout="dump_bones"：out[i*4+j] = flat[j*4+i]（转置）。"""
    flat = _flat_matrix(bone, frame)
    return [flat[column * 4 + row] for row in range(4) for column in range(4)]


def _vertex_point(buf, vpos, frame):
    return [0.25 * frame + buf, float(vpos), -1.5 * frame + buf]


def make_fake_module(frame_state, with_vertex_api=True):
    module = types.ModuleType("mmdbridge")

    def get_object_size():
        return 1

    def get_object_filename(at):
        return os.path.join(os.environ.get("FAKE_MMD_BASE", ""), "model.pmx") if at == 0 else ""

    def get_bone_size(at):
        return len(BONES) if at == 0 else 0

    def get_bone_name(at, bone_index):
        return BONES[bone_index] if at == 0 and 0 <= bone_index < len(BONES) else ""

    def get_bone_matrix(at, bone_index):
        if at != 0 or not (0 <= bone_index < len(BONES)):
            return []
        return [float(value) for value in _flat_matrix(bone_index, frame_state["frame"])]

    def get_vertex_buffer_size():
        return len(VERTEX_BUFFERS)

    def get_vertex_size(at):
        return VERTEX_BUFFERS[at] if 0 <= at < len(VERTEX_BUFFERS) else 0

    def get_vertex(at, vpos):
        return [float(value) for value in _vertex_point(at, vpos, frame_state["frame"])]

    module.get_object_size = get_object_size
    module.get_object_filename = get_object_filename
    module.get_bone_size = get_bone_size
    module.get_bone_name = get_bone_name
    module.get_bone_matrix = get_bone_matrix
    module.get_frame_number = lambda: frame_state["frame"]
    module.get_start_frame = lambda: int(os.environ.get("FAKE_MMD_START", 0))
    module.get_end_frame = lambda: int(os.environ.get("FAKE_MMD_END", 0))
    module.get_export_fps = lambda: float(os.environ.get("FAKE_MMD_FPS", 30.0))
    module.get_base_path = lambda: os.environ.get("FAKE_MMD_BASE", "")
    module.get_hwnd = lambda: 0
    module.set_frame = lambda frame: frame_state.__setitem__("frame", int(frame))
    if with_vertex_api:
        module.get_vertex_buffer_size = get_vertex_buffer_size
        module.get_vertex_size = get_vertex_size
        module.get_vertex = get_vertex
    module.messagebox = lambda message, title="MMDBridge": None
    return module


def run_export(name, config, start=0, end=2, fps=30.0, with_vertex_api=True):
    """按真 MMDBridge 的约定（每帧整份 exec 到同一个 __main__ 字典）跑一遍采集器。

    返回 (output_dir, stdout_text, stderr_text)。
    """
    base = os.path.join(TMP, name)
    shutil.rmtree(base, ignore_errors=True)
    scripts = os.path.join(base, "mmdbridge_scripts")
    os.makedirs(scripts)
    output_dir = os.path.join(base, "out")
    # ★ 票 01：现场要像真的（采集器副本 + 模型/动作文件）——采集器现在要求输入哈希可算、
    # 而且它**自己算自己**的 sha256（见 tests/fake_mmdbridge_for_tests/fake_mmd_scene.py）。
    model_path, motion_path, _collector = fake_scene.prepare(base)
    payload = dict(config)
    payload.setdefault("output_dir", output_dir)
    payload.setdefault("model_path", model_path)
    payload.setdefault("motion_path", motion_path)
    config_path = os.path.join(scripts, "mmd_oracle_collect.config.json")
    with open(config_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False)

    frame_state = {"frame": start}
    fake = make_fake_module(frame_state, with_vertex_api=with_vertex_api)
    os.environ["FAKE_MMD_BASE"] = base
    os.environ["FAKE_MMD_START"] = str(start)
    os.environ["FAKE_MMD_END"] = str(end)
    os.environ["FAKE_MMD_FPS"] = str(fps)
    os.environ["MMDM_ORACLE_CONFIG"] = config_path

    with open(COLLECTOR, "r", encoding="utf-8") as handle:
        source = handle.read()

    saved = sys.modules.get("mmdbridge")
    sys.modules["mmdbridge"] = fake
    stderr = io.StringIO()
    stdout = io.StringIO()
    try:
        namespace = {}
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(stdout):
            for frame in range(start, end + 1):
                fake.set_frame(frame)
                exec(compile(source, COLLECTOR, "exec"), namespace)
    finally:
        if saved is None:
            sys.modules.pop("mmdbridge", None)
        else:
            sys.modules["mmdbridge"] = saved
    return output_dir, stdout.getvalue(), stderr.getvalue()


def read_jsonl(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def expected_bone_jsonl(start, end):
    lines = []
    for frame in range(start, end + 1):
        for bone, name in enumerate(BONES):
            lines.append(json.dumps({"frame": frame, "bone": name, "idx": bone,
                                     "m": _expected_matrix(bone, frame)},
                                    ensure_ascii=False, separators=(",", ":")))
    return "\n".join(lines) + "\n"


class DefaultBehaviourUnchangedTest(unittest.TestCase):
    """★ 主负例：不加 vertices 配置时，产物必须与旧行为逐字节一致。"""

    def test_default_config_writes_exactly_the_two_old_files(self):
        output_dir, stdout_text, _ = run_export("default", {"sample": "fake"})
        self.assertEqual(sorted(os.listdir(output_dir)), ["oracle.jsonl", "provenance.json"],
                         "默认配置只允许产生 oracle.jsonl + provenance.json")
        with open(os.path.join(output_dir, "oracle.jsonl"), "r", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), expected_bone_jsonl(0, 2),
                             "默认路径的 oracle.jsonl 必须逐字节不变")
        with open(os.path.join(output_dir, "provenance.json"), "r", encoding="utf-8") as handle:
            provenance = json.load(handle)
        self.assertNotIn("vertices", provenance, "默认路径的 provenance 里不许出现顶点字段")
        for key in provenance:
            self.assertNotIn("vertex", key.lower(), "provenance 里出现了顶点相关键: %s" % key)
        self.assertIn("写 2 个采样", stdout_text)
        self.assertNotIn("顶点采样", stdout_text, "默认路径不许碰顶点 API")

    def test_vertices_none_is_the_same_as_absent(self):
        output_dir, stdout_text, stderr_text = run_export("explicit-none", {"sample": "fake", "vertices": "none"})
        self.assertEqual(sorted(os.listdir(output_dir)), ["oracle.jsonl", "provenance.json"])
        with open(os.path.join(output_dir, "oracle.jsonl"), "r", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), expected_bone_jsonl(0, 2))
        with open(os.path.join(output_dir, "provenance.json"), "r", encoding="utf-8") as handle:
            self.assertNotIn("vertices", json.load(handle))
        self.assertNotIn("顶点", stderr_text)
        self.assertNotIn("顶点", stdout_text)

    def test_unknown_vertices_value_warns_and_behaves_like_none(self):
        output_dir, _, stderr_text = run_export("bad-value", {"sample": "fake", "vertices": "banana"})
        self.assertEqual(sorted(os.listdir(output_dir)), ["oracle.jsonl", "provenance.json"])
        self.assertIn("vertices='banana' 不认识", stderr_text)
        with open(os.path.join(output_dir, "provenance.json"), "r", encoding="utf-8") as handle:
            self.assertNotIn("vertices", json.load(handle))


class VertexModeTest(unittest.TestCase):
    """顶点模式打开时：多一份顶点文件，骨骼那份**逐字节不变**。"""

    def test_vertices_all_writes_the_vertex_file_and_keeps_bones_identical(self):
        output_dir, stdout_text, _ = run_export("all", {"sample": "fake", "vertices": "all"})
        self.assertEqual(sorted(os.listdir(output_dir)),
                         ["oracle.jsonl", "oracle.vertices.jsonl", "provenance.json"])
        with open(os.path.join(output_dir, "oracle.jsonl"), "r", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), expected_bone_jsonl(0, 2),
                             "顶点模式**不许**改动骨骼产物的一个字节")
        rows = read_jsonl(os.path.join(output_dir, "oracle.vertices.jsonl"))
        self.assertEqual(len(rows), 3 * sum(VERTEX_BUFFERS), "3 帧 × (3+2) 个顶点")
        self.assertEqual(rows[0], {"frame": 0, "buffer": 0, "vertex": 0, "p": [0.0, 0.0, 0.0]})
        self.assertEqual(rows[1]["p"], [0.0, 1.0, 0.0])
        self.assertEqual(rows[3], {"frame": 0, "buffer": 1, "vertex": 0, "p": [1.0, 0.0, 1.0]})
        # 末行 = 帧 2 / 缓冲 1 / 顶点 1：p = [0.25*2 + 1, 1.0, -1.5*2 + 1]
        self.assertEqual(rows[-1], {"frame": 2, "buffer": 1, "vertex": 1, "p": [1.5, 1.0, -2.0]})
        with open(os.path.join(output_dir, "provenance.json"), "r", encoding="utf-8") as handle:
            provenance = json.load(handle)
        self.assertEqual(provenance["vertices"]["mode"], "all")
        self.assertEqual(provenance["vertices"]["buffers"], [0, 1])
        self.assertIsNone(provenance["vertices"]["indices"])
        self.assertEqual(provenance["vertices"]["file"], "oracle.vertices.jsonl")
        self.assertEqual(provenance["vertices"]["samples"], 3 * sum(VERTEX_BUFFERS))
        self.assertIn("写 5 个顶点采样", stdout_text, "每帧要如实报告采了多少顶点")

    def test_vertex_index_list_and_buffer_subset(self):
        output_dir, _, _ = run_export("indices", {"sample": "fake", "vertices": [0, 2],
                                                  "vertex_buffers": [0]})
        rows = read_jsonl(os.path.join(output_dir, "oracle.vertices.jsonl"))
        self.assertEqual([(row["buffer"], row["vertex"]) for row in rows],
                         [(0, 0), (0, 2)] * 3, "只采缓冲 0 的顶点 0 与 2（缓冲 1 被排除）")
        with open(os.path.join(output_dir, "provenance.json"), "r", encoding="utf-8") as handle:
            provenance = json.load(handle)
        self.assertEqual(provenance["vertices"]["mode"], "indices")
        self.assertEqual(provenance["vertices"]["indices"], [0, 2])
        self.assertEqual(provenance["vertices"]["buffers"], [0])
        self.assertEqual(provenance["vertices"]["samples"], 6)

    def test_missing_vertex_api_degrades_to_none_with_a_warning(self):
        output_dir, _, stderr_text = run_export("no-api", {"sample": "fake", "vertices": "all"},
                                                with_vertex_api=False)
        self.assertEqual(sorted(os.listdir(output_dir)), ["oracle.jsonl", "provenance.json"])
        self.assertIn("没有 get_vertex", stderr_text)
        with open(os.path.join(output_dir, "oracle.jsonl"), "r", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), expected_bone_jsonl(0, 2))
        with open(os.path.join(output_dir, "provenance.json"), "r", encoding="utf-8") as handle:
            self.assertNotIn("vertices", json.load(handle))


class ExistingFakeDoubleStillWorksTest(unittest.TestCase):
    """仓库里既有的替身（tests/fake_mmdbridge_for_tests/**，**没有**顶点 API）必须照旧能跑。

    这条用 subprocess 走真入口（run_fake_export.py），证明顶点 API 是**可选**的：
    老 MMDBridge / 老替身 + 默认配置 -> 骨骼采集一切照旧。
    """

    def test_default_config_through_the_existing_fake_double(self):
        base = os.path.join(TMP, "existing-double")
        shutil.rmtree(base, ignore_errors=True)
        scripts = os.path.join(base, "mmdbridge_scripts")
        os.makedirs(scripts)
        output_dir = os.path.join(base, "out")
        # 票 01：现场要像真的（采集器副本 + 模型/动作），否则测的是"没有 MMD 现场"的失败路径。
        model_path, motion_path, _collector = fake_scene.prepare(base)
        config_path = os.path.join(scripts, "mmd_oracle_collect.config.json")
        with open(config_path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"output_dir": output_dir, "sample": "fake",
                       "model_path": model_path, "motion_path": motion_path}, handle)
        env = dict(os.environ)
        env["MMDM_ORACLE_CONFIG"] = config_path
        proc = subprocess.run([PYTHON, FAKE_RUNNER, COLLECTOR, base, "0", "2", "30"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300, cwd=ROOT, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(sorted(os.listdir(output_dir)), ["oracle.jsonl", "provenance.json"])
        with open(os.path.join(output_dir, "provenance.json"), "r", encoding="utf-8") as handle:
            self.assertNotIn("vertices", json.load(handle))


if __name__ == "__main__":
    unittest.main(verbosity=2)
