#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 25（采集语义）的用例：让**采集器**把本轮实测出来的四条语义写进 provenance，并保证它**能红**。

背景（全部是实测，见 `.scratch/cli-bake-pipeline/issues/25-collect-semantics.md`）：

1. **顶点流比骨骼流晚 1 帧**：三份带顶点的真值都满足 `V(f) = skin(A(f-1))`（残差 8.14e-08 / 7.19e-08 /
   1.35e-07），按同帧读则差 2.6e-02…4.95e-01 ⇒ 采集侧必须把这条记进 provenance，分析侧才知道要错位。
2. **顶点窗口的第一个采样疑似"坏样本"**：`ik-vertex-window` 的首帧 f=15 不匹配任何姿态
   （最好 0.468，疑似导出前缓冲区残留）⇒ 第一个采样应当被丢弃。
3. **帧 0 的物理状态是历史量**：`pendulum-free` 帧 0 已带 -1721 单位/s 的速度；`single-body-drop`
   帧 0 已经落地静置 ⇒ 采集流程必须写死「先 reset 物理 → 播到第 0 帧 → 再导」。
4. **开关值必须机器可读**：配置里写结构化字段，采集器**原样**复制进 provenance；配置里没写就记
   `null`，**采集器不许自己猜**。

本文件断言（每条都配反证，见 `MutationMustMakeItRedTest`）：

* 配置里写了 `switches` ⇒ provenance 里**逐字**出现（含未知的额外键，也原样抄）；
* 配置里没写（或写得不是对象）⇒ 三个已知键都是 `null`，而且**不许崩**（既有配置照旧能跑）；
* 顶点模式下 provenance 出现 `vertex_stream`，两个事实字段如实出现 + 首个采样帧号；
* 默认（顶点模式关）路径**一个顶点字段都不多**（与 `tests/test_09_oracle_vertices.py` 同一条纪律）；
* ★ 反证 ★：把采集器里**复制开关值**的那一步短路（复制到临时目录、只改一处），同一条断言必须红；
  再把顶点相位常量短路，`vertex_stream` 的断言也必须红。

测试缝照旧：subprocess 走 MMDBridge 的调用约定（`tests/fake_mmdbridge_for_tests/run_fake_export.py`），
需要顶点 API 的那两条按 `tests/test_09_oracle_vertices.py` 的既有做法就地补一个 **仓库自带替身的副本**
（既有替身故意不带顶点 API，用它证明"老 MMDBridge 会降级为不采顶点"）。
"""
import contextlib
import importlib.util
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
FAKE_DOUBLE = os.path.join(FAKE_DIR, "mmdbridge.py")
FAKE_RUNNER = os.path.join(FAKE_DIR, "run_fake_export.py")
PYTHON = os.environ.get("MMDM_PYTHON") or sys.executable
TMP = os.path.join(ROOT, "build", "test-tmp", "t25")

# 三个**必须**覆盖的开关键（采集器只原样抄，不猜）
SWITCH_KEYS = ("physics_enabled", "morph_weights", "ik_tracks")

# 反证用的两处短路（原串必须在采集器里**逐字**存在；改了名就会在这里明确报错，不会静默放过）
SHORT_CIRCUIT_SWITCHES = (
    "def _switches_from_config(config):\n",
    "def _switches_from_config(config):\n    return dict.fromkeys(SWITCH_KEYS)\n",
)
SHORT_CIRCUIT_LAG = ("VERTEX_STREAM_LAG_FRAMES = 1", "VERTEX_STREAM_LAG_FRAMES = 0")


# --------------------------------------------------------------------------- 检查器（正例与反证共用）
def switch_problems(provenance, expected):
    """`provenance["switches"]` 是否**逐字**等于 expected（缺键/多键/值或类型不同都算问题）。"""
    actual = provenance.get("switches")
    if not isinstance(actual, dict):
        return ["provenance 里没有 switches 对象：%r" % (actual,)]
    problems = []
    for key, value in expected.items():
        if key not in actual:
            problems.append("switches 少了 %s" % key)
        elif actual[key] != value or type(actual[key]) is not type(value):
            problems.append("switches[%s] = %r（期望 %r，且**类型**也要逐字相同）"
                            % (key, actual[key], value))
    extra = sorted(set(actual) - set(expected))
    if extra:
        problems.append("switches 多了 %s" % ", ".join(extra))
    return problems


def vertex_stream_problems(provenance, first_frame):
    """`provenance["vertex_stream"]` 的两个事实字段是否如实出现。"""
    stream = provenance.get("vertex_stream")
    if not isinstance(stream, dict):
        return ["provenance 里没有 vertex_stream 对象：%r" % (stream,)]
    problems = []
    if stream.get("lags_bone_stream_by_frames") != 1:
        problems.append("lags_bone_stream_by_frames = %r（必须 1：V(f) = skin(A(f-1))）"
                        % (stream.get("lags_bone_stream_by_frames"),))
    if stream.get("first_sample_is_garbage") is not True:
        problems.append("first_sample_is_garbage = %r（必须 True）"
                        % (stream.get("first_sample_is_garbage"),))
    if stream.get("first_sample_frame") != first_frame:
        problems.append("first_sample_frame = %r（本次窗口的第一个采样是帧 %r）"
                        % (stream.get("first_sample_frame"), first_frame))
    return problems


# --------------------------------------------------------------------------- 两条测试缝
def _write_config(base, config):
    scripts = os.path.join(base, "mmdbridge_scripts")
    os.makedirs(scripts, exist_ok=True)
    output_dir = os.path.join(base, "out")
    payload = dict(config)
    payload.setdefault("output_dir", output_dir)
    config_path = os.path.join(scripts, "mmd_oracle_collect.config.json")
    with open(config_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    return output_dir, config_path


def run_subprocess(name, config, start=0, end=2, fps=30, script=COLLECTOR):
    """用**仓库自带**的假 mmdbridge（subprocess 走 run_fake_export.py）跑一遍采集器。"""
    base = os.path.join(TMP, "subprocess", name)
    shutil.rmtree(base, ignore_errors=True)
    output_dir, config_path = _write_config(base, config)
    env = dict(os.environ)
    env["MMDM_ORACLE_CONFIG"] = config_path
    proc = subprocess.run([PYTHON, FAKE_RUNNER, script, base, str(start), str(end), str(fps)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300, cwd=ROOT, env=env)
    return output_dir, proc


def _load_fake_double():
    """按路径加载仓库自带的替身（`tests/fake_mmdbridge_for_tests/mmdbridge.py`），不复制它的代码。"""
    spec = importlib.util.spec_from_file_location("fake_mmdbridge_double", FAKE_DOUBLE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_fake_module(with_vertex_api=True):
    """仓库自带替身 + （可选）顶点 API；顶点 API 的签名照抄真 MMDBridge（d3d9.cpp:840-861）。"""
    double = _load_fake_double()
    module = types.ModuleType("mmdbridge")
    for name in ("get_object_size", "get_object_filename", "get_bone_size", "get_bone_name",
                 "get_bone_matrix", "get_frame_number", "get_start_frame", "get_end_frame",
                 "get_export_fps", "get_base_path", "get_hwnd", "messagebox"):
        setattr(module, name, getattr(double, name))
    if with_vertex_api:
        module.get_vertex_buffer_size = lambda: 1
        module.get_vertex_size = lambda buf: 2 if buf == 0 else 0
        module.get_vertex = lambda buf, vpos: [float(buf), float(vpos), 0.5]
    return module, double


def run_in_process(name, config, start=0, end=2, fps=30.0, script=COLLECTOR, with_vertex_api=True):
    """按真 MMDBridge 的调用约定（每帧整份 exec 到同一个 __main__ 字典）跑一遍采集器。

    返回 (output_dir, stdout_text, stderr_text)。
    """
    base = os.path.join(TMP, "in-process", name)
    shutil.rmtree(base, ignore_errors=True)
    output_dir, config_path = _write_config(base, config)
    module, double = make_fake_module(with_vertex_api=with_vertex_api)
    os.environ["FAKE_MMD_BASE"] = base
    os.environ["FAKE_MMD_START"] = str(start)
    os.environ["FAKE_MMD_END"] = str(end)
    os.environ["FAKE_MMD_FPS"] = str(fps)
    os.environ["FAKE_MMD_MODEL"] = os.path.join(base, "model.pmx")
    os.environ["MMDM_ORACLE_CONFIG"] = config_path
    with open(script, "r", encoding="utf-8") as handle:
        source = handle.read()
    saved = sys.modules.get("mmdbridge")
    sys.modules["mmdbridge"] = module
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        namespace = {}
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(stdout):
            for frame in range(int(start), int(end) + 1):
                double.set_frame(frame)
                exec(compile(source, script, "exec"), namespace)
    finally:
        if saved is None:
            sys.modules.pop("mmdbridge", None)
        else:
            sys.modules["mmdbridge"] = saved
    return output_dir, stdout.getvalue(), stderr.getvalue()


def read_provenance(output_dir):
    with open(os.path.join(output_dir, "provenance.json"), "r", encoding="utf-8") as handle:
        return json.load(handle)


def write_mutated_collector(name, mutation):
    """把采集器复制到临时目录并按 (old, new) 改一处；old 必须逐字命中（否则明确报错）。"""
    old, new = mutation
    with open(COLLECTOR, "r", encoding="utf-8") as handle:
        source = handle.read()
    if old not in source:
        raise AssertionError("反证的锚点不在采集器里了：%r —— 反证会变成假绿，先修这条用例" % (old,))
    target = os.path.join(TMP, "mutations", name, "mmd_oracle_collect.py")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source.replace(old, new, 1))
    return target


# --------------------------------------------------------------------------- 1. 开关值机器可读
class SwitchCopyTest(unittest.TestCase):
    """配置里的开关值必须**原样**进 provenance；没写就记 null；不许因为缺字段崩。"""

    SWITCHES = {"physics_enabled": True, "morph_weights": 0, "ik_tracks": "on",
                "extra_switch_we_do_not_know": "still copied"}

    def test_switch_values_are_copied_verbatim(self):
        output_dir, proc = run_subprocess("verbatim", {"sample": "fake", "switches": self.SWITCHES})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, self.SWITCHES), [],
                         "配置里写的开关值必须逐字出现在 provenance 里")
        # 形状版本号：`schema` 字符串**故意**停在 "/1"（既有记账与 tests/test_09_oracle.py:160 钉着它，
        # 那条断言不在本票的边界内）；本轮起的形状版本用新增的机器可读字段表达。
        self.assertEqual(provenance["schema"], "mmdm.oracle.provenance/1")
        self.assertGreaterEqual(provenance["schema_revision"], 2,
                                "provenance 必须带一个机器可读的形状版本号 ≥ 2")

    def test_absent_switches_are_null_and_do_not_crash(self):
        output_dir, proc = run_subprocess("absent", {"sample": "fake"})
        self.assertEqual(proc.returncode, 0, "没有 switches 的既有配置必须照旧能跑")
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, {key: None for key in SWITCH_KEYS}), [],
                         "配置里没写开关值 ⇒ 三个已知键都记 null（采集器**不许**自己猜）")
        self.assertIn("switches", proc.stderr, "缺 switches 要给一行 WARN，别静默")

    def test_partial_switches_fill_the_rest_with_null(self):
        output_dir, proc = run_subprocess("partial", {"sample": "fake",
                                                      "switches": {"morph_weights": 1}})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, {"physics_enabled": None, "morph_weights": 1,
                                                      "ik_tracks": None}), [])

    def test_non_object_switches_is_null_and_warns(self):
        output_dir, proc = run_subprocess("not-an-object", {"sample": "fake", "switches": "on"})
        self.assertEqual(proc.returncode, 0, "写坏了也不许崩：按全 null 处理并 WARN")
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, {key: None for key in SWITCH_KEYS}), [])
        self.assertIn("switches", proc.stderr)

    def test_switches_exist_even_in_the_plain_default_run(self):
        # 默认路径：三个键必须在，值全 null —— 分析方读不到"没记"和"记了 null"的差别才是歧义。
        output_dir, _, _ = run_in_process("default-switches", {"sample": "fake"})
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, {key: None for key in SWITCH_KEYS}), [])


# --------------------------------------------------------------------------- 2. 顶点流的两个事实
class VertexStreamFactsTest(unittest.TestCase):
    """顶点模式打开时，provenance 必须带上"晚 1 帧"与"首个采样是残留"这两条事实。"""

    def test_vertex_stream_facts_are_recorded_for_this_window(self):
        output_dir, stdout_text, _ = run_in_process("vertex-stream", {"sample": "fake", "vertices": "all"},
                                                    start=15, end=16)
        self.assertIn("顶点采样", stdout_text)
        provenance = read_provenance(output_dir)
        self.assertEqual(vertex_stream_problems(provenance, 15), [],
                         "vertex_stream 的两个事实字段必须如实出现在 provenance 里")
        self.assertTrue(str(provenance["vertex_stream"].get("note") or "").strip(),
                        "vertex_stream 要带一句人能读的 note（把'错位'与'丢首帧'说到）")

    def test_default_run_has_no_vertex_keys_at_all(self):
        # 同 tests/test_09_oracle_vertices.py 的纪律：默认路径的 provenance 一个顶点字段都不多。
        output_dir, _, _ = run_in_process("no-vertex-keys", {"sample": "fake"})
        provenance = read_provenance(output_dir)
        for key in provenance:
            self.assertNotIn("vertex", key.lower(), "默认路径出现了顶点相关键: %s" % key)


# --------------------------------------------------------------------------- 3. 反证（能红）
class MutationMustMakeItRedTest(unittest.TestCase):
    """★ 反证：把复制逻辑短路 ⇒ 上面那两条断言必须红（否则它们是假绿）。★

    做法：把采集器**复制**到 build/test-tmp/ 下改一处，用**同一个检查器**跑同一条断言。
    """

    def test_short_circuiting_the_switch_copy_turns_the_check_red(self):
        config = {"sample": "fake", "switches": {"physics_enabled": True, "morph_weights": 0,
                                                 "ik_tracks": "off"}}
        # 正对照：原封不动的采集器必须绿（否则下面的"红"就说明不了什么）
        output_dir, _, _ = run_in_process("control-switches", config)
        self.assertEqual(switch_problems(read_provenance(output_dir), config["switches"]), [],
                         "正对照不绿 ⇒ 这条反证是废的")
        # 短路：_switches_from_config 直接返回三个 null
        mutated = write_mutated_collector("switch-short-circuit", SHORT_CIRCUIT_SWITCHES)
        output_dir, _, _ = run_in_process("mutated-switches", config, script=mutated)
        problems = switch_problems(read_provenance(output_dir), config["switches"])
        self.assertTrue(problems, "把复制逻辑短路了却没问题 ⇒ 这条反证是废的（用例是假绿）")

    def test_zeroing_the_lag_constant_turns_the_check_red(self):
        config = {"sample": "fake", "vertices": "all"}
        output_dir, _, _ = run_in_process("control-vertex-stream", config, start=15, end=16)
        self.assertEqual(vertex_stream_problems(read_provenance(output_dir), 15), [],
                         "正对照不绿 ⇒ 这条反证是废的")
        mutated = write_mutated_collector("lag-short-circuit", SHORT_CIRCUIT_LAG)
        output_dir, _, _ = run_in_process("mutated-vertex-stream", config, start=15, end=16,
                                          script=mutated)
        problems = vertex_stream_problems(read_provenance(output_dir), 15)
        self.assertTrue(problems, "把 VERTEX_STREAM_LAG_FRAMES 改成 0 却没问题 ⇒ 反证是废的")


if __name__ == "__main__":
    unittest.main(verbosity=2)
