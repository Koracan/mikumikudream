#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是4 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
削过（票 20）：20 条里删了 10 条。①四条「反证」是把采集器的源码里一段文字换成另一段再跑（write_mutated_collector），
坏法落在源码的写法上，采集器换一种写法它就红，删 ②两条同族：默认跑那一份 switches 全 null（partial 那条已覆盖）、
默认跑里不许出现任何带 vertex 的键（产品合法地写一个 "vertex_stream": null 就会红） ③「十二份历史 /1」那条钉的是
资产清单的长度与名字 ④「读侧要把看过的字段与文件列出来」判的是诊断文本里的字段名与 "path=" ⑤v2 缺 switches 那一格
与 v2 声明那一条是同一个判定函数的两条输入。留下的十条只判盘上那份 provenance 的格子与采集器的退出码。"""
# SELF-TEST-MODULE: scripts/mmd_oracle_collect.py -- the provenance cells it writes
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

import hashing  # noqa: E402

import oracle_common as oc  # noqa: E402

COLLECTOR = os.path.join(ROOT, "scripts", "mmd_oracle_collect.py")
ORACLE_ASSETS = os.path.join(ROOT, "assets", "oracle")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FAKE_DIR = os.path.join(HERE, "fake_mmdbridge_for_tests")
FAKE_DOUBLE = os.path.join(FAKE_DIR, "mmdbridge.py")
FAKE_RUNNER = os.path.join(FAKE_DIR, "run_fake_export.py")
# 这里用跑本 suite 的那个解释器是有意的，不是回落；覆盖只有 MMDM_PYTHON
PYTHON = os.environ.get("MMDM_PYTHON") or sys.executable
if FAKE_DIR not in sys.path:
    sys.path.insert(0, FAKE_DIR)
import fake_mmd_scene as fake_scene  # noqa: E402

import tmp_root
TMP = tmp_root.tmp_dir("t27-collect-semantics")

SWITCH_KEYS = ("physics_enabled", "morph_weights", "ik_tracks")

LEGACY_V1_FILE = os.path.join(ORACLE_ASSETS, "single-body-drop", "provenance.json")


def switch_problems(provenance, expected):
    actual = provenance.get("switches")
    if not isinstance(actual, dict):
        return ["provenance has no switches object: %r" % (actual,)]
    problems = []
    for key, value in expected.items():
        if key not in actual:
            problems.append("switches is missing %s" % key)
        elif actual[key] != value or type(actual[key]) is not type(value):
            problems.append("switches[%s] = %r (expected %r, and the **type** has to match literally too)"
                            % (key, actual[key], value))
    extra = sorted(set(actual) - set(expected))
    if extra:
        problems.append("switches carries the extra keys %s" % ", ".join(extra))
    return problems


def _write_config(base, config, script=None):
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
    base = os.path.join(TMP, "subprocess", name)
    shutil.rmtree(base, ignore_errors=True)
    output_dir, config_path = _write_config(base, config, script=script)
    env = dict(os.environ)
    env["MMDM_ORACLE_CONFIG"] = config_path
    proc = subprocess.run([PYTHON, FAKE_RUNNER, script, base, str(start), str(end), str(fps)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env)
    return output_dir, proc


def _load_fake_double():
    spec = importlib.util.spec_from_file_location("fake_mmdbridge_double", FAKE_DOUBLE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_fake_module(with_vertex_api=True):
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
    base = os.path.join(TMP, "in-process", name)
    shutil.rmtree(base, ignore_errors=True)
    output_dir, config_path = _write_config(base, config, script=script)
    module, double = make_fake_module(with_vertex_api=with_vertex_api)
    wanted_env = {"FAKE_MMD_BASE": base, "FAKE_MMD_START": str(start), "FAKE_MMD_END": str(end),
                  "FAKE_MMD_FPS": str(fps), "FAKE_MMD_MODEL": os.path.join(base, "model.pmx"),
                  "MMDM_ORACLE_CONFIG": config_path}
    saved_env = {key: os.environ.get(key) for key in wanted_env}
    os.environ.update(wanted_env)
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


def read_provenance(output_dir):
    with open(os.path.join(output_dir, "provenance.json"), "r", encoding="utf-8") as handle:
        return json.load(handle)


sha256_of_file = hashing.sha256_file


def collector_pin_problems(provenance, installed_copy):
    problems = []
    want = sha256_of_file(installed_copy)
    if provenance.get("collector_sha256") != want:
        problems.append("collector_sha256=%r is not the value of %s (the copy that is running), whose sha256 is %r"
                        % (provenance.get("collector_sha256"), installed_copy, want))
    if not provenance.get("collector_path"):
        problems.append("collector_path is missing: there is no way to tell which copy the sha256 was computed over")
    problems += oc.check_provenance_inputs(provenance, source="<test_21 fake run>")
    return problems


def input_hash_problems(provenance, model_path, motion_path):
    problems = []
    model = provenance.get("model") or {}
    if not model:
        return ["provenance has no model record"]
    for _index, entry in sorted(model.items()):
        if not isinstance(entry, dict) or entry.get("sha256") != sha256_of_file(model_path):
            problems.append("the model record carries sha256=%r but %s really has sha256=%r"
                            % (entry, model_path, sha256_of_file(model_path)))
    motion = provenance.get("motion") or {}
    if motion.get("sha256") != sha256_of_file(motion_path):
        problems.append("the motion record carries sha256=%r but %s really has sha256=%r"
                        % (motion.get("sha256"), motion_path, sha256_of_file(motion_path)))
    return problems


def physics_reset_problems(provenance, expected):
    value = provenance.get("physics_reset")
    if not isinstance(value, bool):
        return ["physics_reset=%r is not a boolean (null means \"not recorded\" and must not stand in for \"not done\")" % (value,)]
    if value is not expected:
        return ["physics_reset=%r does not match what the configuration declared (expected %r)" % (value, expected)]
    return []


class SwitchCopyTest(unittest.TestCase):
    SWITCHES = {"physics_enabled": True, "morph_weights": 0, "ik_tracks": "on",
                "extra_switch_we_do_not_know": "still copied"}

    def test_switch_values_are_copied_verbatim(self):
        output_dir, proc = run_subprocess("verbatim", {"sample": "fake", "switches": self.SWITCHES})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, self.SWITCHES), [],
                         "the switch values written in the configuration must appear verbatim in the provenance")
        self.assertEqual(provenance["schema"], "mmdm.oracle.provenance/2")

    def test_partial_switches_fill_the_rest_with_null(self):
        output_dir, proc = run_subprocess("partial", {"sample": "fake",
                                                      "switches": {"morph_weights": 1}})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, {"physics_enabled": None, "morph_weights": 1,
                                                      "ik_tracks": None}), [])

class LegacyV1IsUnknownTest(unittest.TestCase):
    def test_a_real_v1_file_reads_without_error_and_as_unknown(self):
        provenance = oc.load_json(LEGACY_V1_FILE)
        for key, value in oc.provenance_switches(provenance).items():
            self.assertIs(value, oc.UNKNOWN, "%s has to be read as unknown and **must not** be faked with None" % key)
        self.assertIs(oc.provenance_vertex_stream(provenance), oc.UNKNOWN)
        problems, checked, files = oc.check_all_provenances(ORACLE_ASSETS, FIXTURES)
        self.assertEqual(problems, [], "the read side has to **accept both** /1 and /2:\n  " + "\n  ".join(problems))
        self.assertGreater(checked, 0, "not one provenance record was examined => this assertion is vacuous")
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
                         "what the /2 file yields must be the **declared value**, not UNKNOWN")
        self.assertIsNone(oc.provenance_vertex_stream(provenance))



def _config_of(output_dir):
    return os.path.join(os.path.dirname(output_dir), "mmdbridge_scripts", "mmd_oracle_collect.config.json")


def _installed_collector(output_dir):
    return os.path.join(os.path.dirname(output_dir), "mmdbridge_scripts", "mmd_oracle_collect.py")


class InputAccountingTest(unittest.TestCase):
    def test_model_and_motion_hashes_are_the_real_files_hashes(self):
        output_dir, proc = run_subprocess("input-hashes", {"sample": "fake"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(_config_of(output_dir), encoding="utf-8") as handle:
            config = json.load(handle)
        provenance = read_provenance(output_dir)
        self.assertEqual(input_hash_problems(provenance, config["model_path"], config["motion_path"]), [])
        self.assertEqual(oc.check_provenance_inputs(provenance), [],
                         "the read-side threshold must accept this /2 product")

    def test_a_missing_input_file_is_an_error_and_writes_nothing(self):
        output_dir, proc = run_subprocess(
            "missing-input", {"sample": "fake", "model_path": os.path.join(TMP, "no-such-model.pmx")})
        self.assertNotEqual(proc.returncode, 0, "an unreadable input file has to raise an error, it must never write null silently")
        self.assertIn("sha256", proc.stdout + proc.stderr)
        self.assertFalse(os.path.isfile(os.path.join(output_dir, "provenance.json")),
                         "on error it must not leave a half-written provenance behind")

    def test_collector_sha256_is_computed_by_the_collector_itself(self):
        bogus = "0" * 64
        output_dir, proc = run_subprocess("collector-pin", {"sample": "fake", "collector_sha256": bogus})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        provenance = read_provenance(output_dir)
        self.assertEqual(collector_pin_problems(provenance, _installed_collector(output_dir)), [])
        self.assertNotEqual(provenance["collector_sha256"], bogus,
                            "collector_sha256 equals the hand-written string in the configuration => what is pinned is text, not code")
        self.assertEqual(provenance["collector_path"], _installed_collector(output_dir),
                         "collector_path has to say which copy is being hashed")

    def test_physics_reset_is_a_boolean_never_null(self):
        for declared, config in ((False, {"sample": "fake"}),
                                 (True, {"sample": "fake", "physics_reset": True})):
            with self.subTest(declared=declared):
                output_dir, proc = run_subprocess("physics-reset-%s" % declared, config)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                provenance = read_provenance(output_dir)
                self.assertEqual(physics_reset_problems(provenance, declared), [])
        output_dir, proc = run_subprocess("physics-reset-warn", {"sample": "fake"})
        self.assertIn("physics_reset", proc.stderr)


class InputGateReadSideTest(unittest.TestCase):
    BROKEN = {"schema": "mmdm.oracle.provenance/2", "switches": {},
              "model": {"0": {"path": None, "sha256": None}},
              "motion": {"path": None, "sha256": None}}

    def test_incomplete_pins_are_not_dropped_from_the_ledger(self):
        self.assertEqual(oc.provenance_pins(self.BROKEN), [("model", None, None), ("motion", None, None)])

    def test_the_gate_does_not_judge_v1_history(self):
        legacy = oc.load_json(LEGACY_V1_FILE)
        self.assertEqual(oc.check_provenance_inputs(legacy, source="single-body-drop"), [],
                         "/1 is historical bookkeeping: the read side must not judge it retroactively by today's new rule")



if __name__ == "__main__":
    unittest.main(verbosity=2)
