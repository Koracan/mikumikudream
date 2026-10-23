#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是2 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。

第二轮（误咬表）：只留了「默认配置走既有假双」那一条（其余四条钉的是中文输出句与采样计数）。这个模块现在判的就是「默认配置仍然只写那两个文件」；重新立的条件：顶点出口多出一件盘上字节的事实。"""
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
import fake_mmd_scene as fake_scene  # noqa: E402

import tmp_root
PYTHON = sys.executable
TMP = tmp_root.tmp_dir("t09-vertices")

BONES = ["ルート", "リンク0"]
VERTEX_BUFFERS = [3, 2]


def _flat_matrix(bone, frame):
    return [1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            0.1 * frame, 1.0 * bone, -0.05 * frame, 1.0]


def _expected_matrix(bone, frame):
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
    base = os.path.join(TMP, name)
    shutil.rmtree(base, ignore_errors=True)
    scripts = os.path.join(base, "mmdbridge_scripts")
    os.makedirs(scripts)
    output_dir = os.path.join(base, "out")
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
    wanted_env = {"FAKE_MMD_BASE": base, "FAKE_MMD_START": str(start), "FAKE_MMD_END": str(end),
                  "FAKE_MMD_FPS": str(fps), "MMDM_ORACLE_CONFIG": config_path}
    saved_env = {key: os.environ.get(key) for key in wanted_env}
    os.environ.update(wanted_env)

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
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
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


class ExistingFakeDoubleStillWorksTest(unittest.TestCase):
    def test_default_config_through_the_existing_fake_double(self):
        base = os.path.join(TMP, "existing-double")
        shutil.rmtree(base, ignore_errors=True)
        scripts = os.path.join(base, "mmdbridge_scripts")
        os.makedirs(scripts)
        output_dir = os.path.join(base, "out")
        model_path, motion_path, _collector = fake_scene.prepare(base)
        config_path = os.path.join(scripts, "mmd_oracle_collect.config.json")
        with open(config_path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"output_dir": output_dir, "sample": "fake",
                       "model_path": model_path, "motion_path": motion_path}, handle)
        env = dict(os.environ)
        env["MMDM_ORACLE_CONFIG"] = config_path
        proc = subprocess.run([PYTHON, FAKE_RUNNER, COLLECTOR, base, "0", "2", "30"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(sorted(os.listdir(output_dir)), ["oracle.jsonl", "provenance.json"])
        with open(os.path.join(output_dir, "provenance.json"), "r", encoding="utf-8") as handle:
            self.assertNotIn("vertices", json.load(handle))


if __name__ == "__main__":
    unittest.main(verbosity=2)
