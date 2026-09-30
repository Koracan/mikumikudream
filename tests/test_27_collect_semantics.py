#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 27（采集语义）的用例：让**采集器**把本轮实测出来的四条语义写进 provenance，并保证它**能红**。

背景（全部是实测，见 `.scratch/cli-bake-pipeline/issues/27-collect-semantics.md`）：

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
* **形状的两代**（只有一条版本轴 `schema`）：新写入的产物自称 **/2**；12 份已入库的历史记账留在 **/1**
  （用**名字**钉，不用"目录里所有文件"——下一轮采集会往同一目录加 /2 的新产物，那不是失败）；
  读侧（`tests/oracle_common.py`）**同时接受** /1 与 /2，且 /1 的开关值/顶点流事实一律是
  **UNKNOWN（未知）**，**不许**用 `None` 冒充（`None` = 采集时确实没声明）；
* ★ 反证 ★：
  1. 把采集器里**复制开关值**的那一步短路 ⇒ 同一条断言必须红；
  2. 把顶点相位常量短路 ⇒ `vertex_stream` 的断言必须红；
  3. 把读侧的 **/1 分支换成 `None`** / **把 /1 分支拿掉** ⇒ 那两条读侧断言必须红。
  三组都是"复制到 build/test-tmp/ 下改一处"，不动仓库文件。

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
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

import oracle_common as oc  # noqa: E402  —— 读侧（tests/ 下的共用模块）

COLLECTOR = os.path.join(ROOT, "scripts", "mmd_oracle_collect.py")
ORACLE_COMMON = os.path.join(HERE, "oracle_common.py")
ORACLE_ASSETS = os.path.join(ROOT, "assets", "oracle")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FAKE_DIR = os.path.join(HERE, "fake_mmdbridge_for_tests")
FAKE_DOUBLE = os.path.join(FAKE_DIR, "mmdbridge.py")
FAKE_RUNNER = os.path.join(FAKE_DIR, "run_fake_export.py")
PYTHON = os.environ.get("MMDM_PYTHON") or sys.executable
if FAKE_DIR not in sys.path:
    sys.path.insert(0, FAKE_DIR)
import fake_mmd_scene as fake_scene  # noqa: E402  —— 搭「假 MMD 现场」（采集器副本 + 模型/动作）
TMP = os.path.join(ROOT, "build", "test-tmp", "t27")

# 三个**必须**覆盖的开关键（采集器只原样抄，不猜）
SWITCH_KEYS = ("physics_enabled", "morph_weights", "ik_tracks")

# 反证用的两处短路（原串必须在采集器里**逐字**存在；改了名就会在这里明确报错，不会静默放过）
SHORT_CIRCUIT_SWITCHES = (
    "def _switches_from_config(config):\n",
    "def _switches_from_config(config):\n    return dict.fromkeys(SWITCH_KEYS)\n",
)
SHORT_CIRCUIT_LAG = ("VERTEX_STREAM_LAG_FRAMES = 1", "VERTEX_STREAM_LAG_FRAMES = 0")
# ★ 票 01 的反证锚点：把「采集器自己算自己」改回「从配置里抄一个 collector_sha256」★
# （旧实现就是这个；配置没写就是 null ⇒「钉住采集器版本」是空转的：钉的是那句手写字符串，不是代码）
SHORT_CIRCUIT_COLLECTOR_PIN = ('        "collector_sha256": collector_sha256,',
                               '        "collector_sha256": config.get("collector_sha256"),')
# 把 physics_reset 改回「null 冒充没做」（旧形态：配置里没写就没有这条语义）
SHORT_CIRCUIT_PHYSICS_RESET = ('        "physics_reset": _physics_reset_from_config(config),',
                               '        "physics_reset": config.get("physics_reset"),')

# 读侧反证的两处短路（原串必须在 tests/oracle_common.py 里**逐字**存在）
NULL_FOR_V1 = (
    "    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:\n"
    "        return dict.fromkeys(SWITCH_KEYS, UNKNOWN)\n"
    "    raw = provenance.get(\"switches\")",
    "    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:\n"
    "        return dict.fromkeys(SWITCH_KEYS, None)\n"
    "    raw = provenance.get(\"switches\")",
)
REJECT_V1 = ("    if schema == PROVENANCE_SCHEMA_V1:\n        return []",
             "    if schema == PROVENANCE_SCHEMA_V1:\n        return [\"/1 不再被接受（反证用的短路）\"]")

# ★ 12 份**已入库的「历史」记账**（/1）★ 用**名字**钉，不用"目录里所有文件"：
# 下一轮采集会往 assets/oracle/<sample>/ 里加 /2 的新产物，那不是失败（票 13 的教训）。
# ★ 票 28 的边界（**故意的，不是漏了**）★ `assets/oracle/{ikon-nocam,ikoff-nocam}` 也是 `/1`，但它们是
#   票 28 入库的**一等公民**（由 `tests/test_28_clean_ik_truth_ingest.py` 逐条钉住 schema、`provenance_sha256`
#   与「只改了一处」的还原核对），**不属于这份「历史」清单**（这份清单钉的是票 27 之前那 12 份的形状不被
#   悄悄改写）。所以下面这个元组**保持 12 个名字**、用例名 `test_the_twelve_...` 也不改 ——
#   后来人别把它当成"少登记了两份"。
LEGACY_V1_RUNS = ("single-body-drop", "single-joint-pendulum", "single-leg-ik", "chain-hang",
                  "chain-hang-vertex-0", "chain-hang-vertex-0-another", "chain-hang-vertex-1",
                  "single-leg-ik-vertex-0", "single-leg-ik-vertex-1",
                  "single-leg-ik-vertex-full-0", "single-leg-ik-vertex-full-1", "synthetic")
LEGACY_V1_FILE = os.path.join(ORACLE_ASSETS, "single-body-drop", "provenance.json")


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
def _write_config(base, config, script=None):
    """写配置，并且把现场搭全（票 01）：采集器副本 + 模型/动作文件。

    采集器现在要求 model_path / motion_path 可读（要算 sha256），而且它**自己算自己**的 sha256
    ⇒ 现场必须像真的那样装着 <base>/mmdbridge_scripts/mmd_oracle_collect.py
    （见 tests/fake_mmdbridge_for_tests/fake_mmd_scene.py；script= 用于"被测的是被改过的那份"）。
    """
    scripts = os.path.join(base, "mmdbridge_scripts")
    os.makedirs(scripts, exist_ok=True)
    output_dir = os.path.join(base, "out")
    model_path, motion_path, _collector_copy = fake_scene.prepare(base, script=script)
    payload = dict(config)
    payload.setdefault("output_dir", output_dir)
    payload.setdefault("model_path", model_path)
    payload.setdefault("motion_path", motion_path)
    config_path = os.path.join(scripts, "mmd_oracle_collect.config.json")
    with open(config_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    return output_dir, config_path


def run_subprocess(name, config, start=0, end=2, fps=30, script=COLLECTOR):
    """用**仓库自带**的假 mmdbridge（subprocess 走 run_fake_export.py）跑一遍采集器。"""
    base = os.path.join(TMP, "subprocess", name)
    shutil.rmtree(base, ignore_errors=True)
    output_dir, config_path = _write_config(base, config, script=script)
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
    output_dir, config_path = _write_config(base, config, script=script)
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


sha256_of_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def collector_pin_problems(provenance, installed_copy):
    """采集器记账是不是**自己算出来**的？输入记账齐不齐？（返回问题列表，空 = 通过）

    这就是「钉住采集器版本」那条断言的检查器：正例与反证用**同一个**函数，所以反证证明的是
    「这条断言有牙齿」，不是"另写了一条会红的断言"。
    """
    problems = []
    want = sha256_of_file(installed_copy)
    if provenance.get("collector_sha256") != want:
        problems.append("collector_sha256=%r 不等于**在跑的那份副本** %s 的 sha256=%r"
                        % (provenance.get("collector_sha256"), installed_copy, want))
    if not provenance.get("collector_path"):
        problems.append("collector_path 缺失：不知道 sha256 算的是哪一份副本")
    problems += oc.check_provenance_inputs(provenance, source="<test_27 fake run>")
    return problems


def input_hash_problems(provenance, model_path, motion_path):
    """model/motion 的 sha256 是否等于**配置指的那两个文件**的真实 sha256（票 01）。"""
    problems = []
    model = provenance.get("model") or {}
    if not model:
        return ["provenance 里没有 model 记录"]
    for _index, entry in sorted(model.items()):
        if not isinstance(entry, dict) or entry.get("sha256") != sha256_of_file(model_path):
            problems.append("model 记录 sha256=%r 与 %s 的真实 sha256=%r 不符"
                            % (entry, model_path, sha256_of_file(model_path)))
    motion = provenance.get("motion") or {}
    if motion.get("sha256") != sha256_of_file(motion_path):
        problems.append("motion 记录 sha256=%r 与 %s 的真实 sha256=%r 不符"
                        % (motion.get("sha256"), motion_path, sha256_of_file(motion_path)))
    return problems


def physics_reset_problems(provenance, expected):
    """physics_reset 必须是**布尔**且等于期望值（**不许用 null 冒充**）。"""
    value = provenance.get("physics_reset")
    if not isinstance(value, bool):
        return ["physics_reset=%r 不是布尔（null 的意思是「没记」，不许拿来冒充「没做」）" % (value,)]
    if value is not expected:
        return ["physics_reset=%r 与配置里的声明不符（期望 %r）" % (value, expected)]
    return []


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


def load_module(path, name):
    """按路径加载一个模块（读侧反证用：加载的是**临时目录里被改过**的那份 oracle_common）。"""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_mutated_reader(name, mutation):
    """把 tests/oracle_common.py 复制到临时目录并按 (old, new) 改一处；old 必须逐字命中。"""
    old, new = mutation
    with open(ORACLE_COMMON, "r", encoding="utf-8") as handle:
        source = handle.read()
    if old not in source:
        raise AssertionError("反证的锚点不在 oracle_common 里了：%r —— 反证会变成假绿，先修这条用例" % (old,))
    target = os.path.join(TMP, "mutations", name, "oracle_common.py")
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
        # **只有一条版本轴**：新写入的输出自称 "/2"（多了 switches / vertex_stream 两个块）；
        # 12 份已入库的历史记账留在 "/1"，读侧同时接受两代（见 LegacyV1IsUnknownTest）。
        self.assertEqual(provenance["schema"], "mmdm.oracle.provenance/2")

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


# --------------------------------------------------------------------------- 3. 读侧：两代形状
class LegacyV1IsUnknownTest(unittest.TestCase):
    """★ 12 份**已入库**的历史记账是 /1，不许被悄悄升版；读侧同时接受两代 ★

    /1 的开关值与顶点流事实必须是**未知**（`oc.UNKNOWN` 哨兵），**不是** `None`：
    `None` 在 /2 里的意思是「采集时配置里**确实**没声明」，两者混起来就把"不知道"读成了"当时是关的"。
    """

    def test_the_twelve_historical_runs_are_exactly_v1(self):
        for name in LEGACY_V1_RUNS:
            path = os.path.join(ORACLE_ASSETS, name, "provenance.json")
            self.assertTrue(os.path.isfile(path), "缺历史记账：%s" % path)
            self.assertEqual(oc.provenance_schema(oc.load_json(path)), oc.PROVENANCE_SCHEMA_V1,
                             "%s 是真值记账，不许被悄悄升版" % name)
        # 根下的**模板**是给人照着填的新形状（/2），它不是记账。
        template = oc.load_json(os.path.join(ORACLE_ASSETS, "provenance.template.json"))
        self.assertEqual(oc.provenance_schema(template), oc.PROVENANCE_SCHEMA_V2)

    def test_a_real_v1_file_reads_without_error_and_as_unknown(self):
        provenance = oc.load_json(LEGACY_V1_FILE)
        for key, value in oc.provenance_switches(provenance).items():
            self.assertIs(value, oc.UNKNOWN, "%s 必须判为未知，**不许**用 None 冒充" % key)
        self.assertIs(oc.provenance_vertex_stream(provenance), oc.UNKNOWN)
        problems, checked, files = oc.check_all_provenances(ORACLE_ASSETS, FIXTURES)
        self.assertEqual(problems, [], "读侧必须**同时接受** /1 与 /2：\n  " + "\n  ".join(problems))
        self.assertGreater(checked, 0, "一条 provenance 记录都没检查到 ⇒ 这条断言是空的")
        self.assertEqual(files, len(oc.iter_provenance_files(ORACLE_ASSETS)))

    def test_a_v2_output_reads_as_declared_not_unknown(self):
        output_dir, proc = run_subprocess("v2-declared", {"sample": "fake",
                                                          "switches": {"physics_enabled": True,
                                                                       "morph_weights": 0,
                                                                       "ik_tracks": "off"}})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        provenance = read_provenance(output_dir)
        self.assertEqual(oc.check_provenance_schema(provenance), [])
        self.assertEqual(oc.provenance_switches(provenance),
                         {"physics_enabled": True, "morph_weights": 0, "ik_tracks": "off"},
                         "/2 的文件读出来必须是**声明值**，不是 UNKNOWN")
        # 本次没采顶点 ⇒ 没有顶点流（合法），而**不是**未知
        self.assertIsNone(oc.provenance_vertex_stream(provenance))

    def test_a_v2_file_without_switches_block_is_a_problem(self):
        # /2 = 采集器按纪律跑过的形状 ⇒ switches 必填（清单要求）；缺了要报问题，别静默。
        self.assertTrue(oc.check_provenance_schema({"schema": oc.PROVENANCE_SCHEMA_V2}))
        self.assertEqual(oc.check_provenance_schema({"schema": oc.PROVENANCE_SCHEMA_V2,
                                                     "switches": {}}), [])
        # 不认识的形状要报问题（别把未来版本当今天的数据读）
        self.assertTrue(oc.check_provenance_schema({"schema": "mmdm.oracle.provenance/99"}))

    def test_removing_the_v1_branch_turns_the_reader_checks_red(self):
        # 正对照：真文件读出来是"未知"、而且不报错
        self.assertIs(oc.provenance_switches(oc.load_json(LEGACY_V1_FILE))["ik_tracks"], oc.UNKNOWN)
        self.assertEqual(oc.check_provenance_schema(oc.load_json(LEGACY_V1_FILE)), [])
        # 反证 ①：把 /1 分支换成 None（= 把"不知道"冒充成"当时确实没声明"）⇒ 必须红
        mutated = load_module(write_mutated_reader("reader-null-for-v1", NULL_FOR_V1), "oc_null_for_v1")
        self.assertIsNot(mutated.provenance_switches(mutated.load_json(LEGACY_V1_FILE))["ik_tracks"],
                         mutated.UNKNOWN, "把 /1 的未知分支拿掉却还是 UNKNOWN ⇒ 反证是废的")
        # 反证 ②：把 /1 分支拿掉（= 不再接受历史文件）⇒ 必须红
        mutated = load_module(write_mutated_reader("reader-rejects-v1", REJECT_V1), "oc_rejects_v1")
        self.assertTrue(mutated.check_provenance_schema(mutated.load_json(LEGACY_V1_FILE)),
                        "把 /1 分支拿掉却没报问题 ⇒ 这条反证是废的")


# --------------------------------------------------------------------------- 4. 反证（能红）
# --------------------------------------------------------------------------- 5. 输入记账（票 01）
def _config_of(output_dir):
    """run_subprocess/run_in_process 写的配置路径（base/mmdbridge_scripts/...）。"""
    return os.path.join(os.path.dirname(output_dir), "mmdbridge_scripts", "mmd_oracle_collect.config.json")


def _installed_collector(output_dir):
    """现场里那份**采集器副本**（= 采集器自己算 sha256 的那一份）。"""
    return os.path.join(os.path.dirname(output_dir), "mmdbridge_scripts", "mmd_oracle_collect.py")


class InputAccountingTest(unittest.TestCase):
    """★ 票 01 ★ 采集器必须回答两件事：**这份真值是关于哪份字节的**、**采集器是哪一份**。

    对应的读侧门槛是 tests/oracle_common.py::check_provenance_inputs（/2 才判；/1 是历史记账）。
    """

    def test_model_and_motion_hashes_are_the_real_files_hashes(self):
        output_dir, proc = run_subprocess("input-hashes", {"sample": "fake"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(_config_of(output_dir), encoding="utf-8") as handle:
            config = json.load(handle)
        provenance = read_provenance(output_dir)
        self.assertEqual(input_hash_problems(provenance, config["model_path"], config["motion_path"]), [])
        self.assertEqual(oc.check_provenance_inputs(provenance), [],
                         "读侧门槛必须接受这份 /2 产物")

    def test_a_missing_input_file_is_an_error_and_writes_nothing(self):
        """★ 会失败的路径 ★：配置指的模型文件不存在 ⇒ **报错**（rc != 0），且一个字节都不写。

        旧版这里会写 `"sha256": null`：provenance 看起来齐全，门槛（check_provenance_inputs）
        却查不出任何东西 —— 那就是「空转」。
        """
        output_dir, proc = run_subprocess(
            "missing-input", {"sample": "fake", "model_path": os.path.join(TMP, "no-such-model.pmx")})
        self.assertNotEqual(proc.returncode, 0, "输入文件读不到时必须报错，不许静默写 null")
        self.assertIn("sha256", proc.stdout + proc.stderr)
        self.assertFalse(os.path.isfile(os.path.join(output_dir, "provenance.json")),
                         "报错时不许留下半截 provenance")

    def test_a_missing_hashing_py_is_an_error_and_writes_nothing(self):
        """★ 会失败的路径 ★：现场少了 hashing.py（sha256 的**唯一**实现，ADR-0016）⇒ 报错、一个字节都不写。

        采集器**不是单文件**：它 import 的唯一实现要跟它装在一起（真安装是**两份一起**复制到
        <MMD>/mmdbridge_scripts/，见 docs/mmd-oracle-refresh.md §1）。缺了它必须当场报错，并打印
        **找过的所有候选** —— 不许静默降级成「自己的另一份实现」（那会让「只有一份实现」这条判据空转）。
        """
        base = os.path.join(TMP, "subprocess", "hashing-present")
        shutil.rmtree(base, ignore_errors=True)
        output_dir, config_path = _write_config(base, {"sample": "fake"})
        hashing_copy = os.path.join(base, "mmdbridge_scripts", "hashing.py")
        self.assertTrue(os.path.isfile(hashing_copy),
                        "装采集器时必须把唯一实现一起装上（§1 的两份）")

        def run_once():
            env = dict(os.environ)
            env["MMDM_ORACLE_CONFIG"] = config_path
            return subprocess.run([PYTHON, FAKE_RUNNER, COLLECTOR, base, "0", "2", "30"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=300, cwd=ROOT, env=env)

        os.remove(hashing_copy)                       # ★ 反证：把唯一实现拿走 ★
        proc = run_once()
        self.assertNotEqual(proc.returncode, 0, "缺唯一实现时必须报错（不许静默降级）")
        text_out = proc.stdout + proc.stderr
        self.assertIn("hashing.py", text_out, "报错里必须点名缺的是什么")
        self.assertIn("与配置同目录", text_out, "报错里必须打印找过的候选（换机器时一眼看出该往哪放）")
        written = sorted(os.listdir(output_dir)) if os.path.isdir(output_dir) else []
        self.assertEqual(written, [], "报错时一个文件都不许写（连输出目录都不该建）")

        shutil.copyfile(fake_scene.HASHING, hashing_copy)    # 正控：两份装回去 ⇒ 绿且真的写出数据
        ok = run_once()
        self.assertEqual(ok.returncode, 0, "装全了两份就该绿\n" + ok.stdout + ok.stderr)
        self.assertTrue(os.path.isfile(os.path.join(output_dir, "provenance.json")))


    def test_collector_sha256_is_computed_by_the_collector_itself(self):
        """★ 票 01 ★ 配置里塞一个**假的** collector_sha256：抄配置的实现在这里就会露馅。"""
        bogus = "0" * 64
        output_dir, proc = run_subprocess("collector-pin", {"sample": "fake", "collector_sha256": bogus})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        provenance = read_provenance(output_dir)
        self.assertEqual(collector_pin_problems(provenance, _installed_collector(output_dir)), [])
        self.assertNotEqual(provenance["collector_sha256"], bogus,
                            "collector_sha256 等于配置里那句手写字符串 ⇒ 钉的是文字，不是代码")
        self.assertEqual(provenance["collector_path"], _installed_collector(output_dir),
                         "collector_path 必须指出算的是哪一份副本")

    def test_physics_reset_is_a_boolean_never_null(self):
        for declared, config in ((False, {"sample": "fake"}),
                                 (True, {"sample": "fake", "physics_reset": True})):
            with self.subTest(declared=declared):
                output_dir, proc = run_subprocess("physics-reset-%s" % declared, config)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                provenance = read_provenance(output_dir)
                self.assertEqual(physics_reset_problems(provenance, declared), [])
        # 没声明过的那一次必须打一行 WARN（"没做过就是 false"，不是静默）
        output_dir, proc = run_subprocess("physics-reset-warn", {"sample": "fake"})
        self.assertIn("physics_reset", proc.stderr)


class InputGateReadSideTest(unittest.TestCase):
    """读侧门槛自己也要能红：字段缺了要报问题，**不许**把记录悄悄丢掉（票 01）。"""

    BROKEN = {"schema": "mmdm.oracle.provenance/2", "switches": {},
              "model": {"0": {"path": None, "sha256": None}},
              "motion": {"path": None, "sha256": None}}

    def test_incomplete_pins_are_not_dropped_from_the_ledger(self):
        """★ 反证 ★：字段不全的记录**不许**被丢掉 —— 旧版 `if path or sha` 会丢，
        于是 checked==0、门槛"空转"成绿。"""
        self.assertEqual(oc.provenance_pins(self.BROKEN), [("model", None, None), ("motion", None, None)])

    def test_the_gate_lists_the_fields_and_files_it_looked_at(self):
        problems = oc.check_provenance_inputs(self.BROKEN, source="<broken>")
        joined = "\n".join(problems)
        for field in ("physics_reset", "collector_sha256", "collector_path", "sha256"):
            self.assertIn(field, joined, "门槛没提它找过的字段 %s" % field)
        lines = "\n".join(oc.diagnostics_for_provenance_gate(self.BROKEN, source="<broken>"))
        self.assertIn("physics_reset", lines)
        self.assertIn("path=", lines)

    def test_the_gate_does_not_judge_v1_history(self):
        legacy = oc.load_json(LEGACY_V1_FILE)
        self.assertEqual(oc.check_provenance_inputs(legacy, source="single-body-drop"), [],
                         "/1 是历史记账：读侧不许拿今天的新纪律回溯判它")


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

    def test_reverting_the_collector_pin_to_the_config_value_turns_the_check_red(self):
        """★ 反证（票 01）★：把「自己算自己」改回「从配置里抄」⇒ 上面的钉版断言必须红。

        配置里塞一个假的 collector_sha256（64 个 0）：抄配置的实现会把它原样写进 provenance，
        而检查器比的是**在跑的那份副本**的 sha256 ⇒ 红。正例/反证用**同一个检查器**。
        """
        config = {"sample": "fake", "collector_sha256": "0" * 64}
        # 正对照：原封不动的采集器必须绿（否则下面的"红"说明不了什么）
        output_dir, _, _ = run_in_process("control-collector-pin", config)
        self.assertEqual(collector_pin_problems(read_provenance(output_dir),
                                                _installed_collector(output_dir)), [],
                         "正对照不绿 ⇒ 这条反证是废的")
        mutated = write_mutated_collector("collector-pin-short-circuit", SHORT_CIRCUIT_COLLECTOR_PIN)
        output_dir, _, _ = run_in_process("mutated-collector-pin", config, script=mutated)
        problems = collector_pin_problems(read_provenance(output_dir), _installed_collector(output_dir))
        self.assertTrue(problems, "把采集器版本改回「抄配置」却没红 ⇒ 这条反证是废的")
        self.assertIn("collector_sha256", "\n".join(problems))

    def test_writing_null_for_physics_reset_turns_the_check_red(self):
        """★ 反证（票 01）★：把 physics_reset 改回 config.get("physics_reset")（没写就是 null）
        ⇒ 上面那条「必须是布尔」的断言必须红。"""
        config = {"sample": "fake"}                     # 没声明 ⇒ 必须记 false，不是 null
        output_dir, _, _ = run_in_process("control-physics-reset", config)
        self.assertEqual(physics_reset_problems(read_provenance(output_dir), False), [],
                         "正对照不绿 ⇒ 这条反证是废的")
        mutated = write_mutated_collector("physics-reset-short-circuit", SHORT_CIRCUIT_PHYSICS_RESET)
        output_dir, _, _ = run_in_process("mutated-physics-reset", config, script=mutated)
        self.assertTrue(physics_reset_problems(read_provenance(output_dir), False),
                        "用 null 冒充「没做过物理重置」却没红 ⇒ 这条反证是废的")


if __name__ == "__main__":
    unittest.main(verbosity=2)
