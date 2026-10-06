#!/usr/bin/env python3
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
ORACLE_COMMON = os.path.join(HERE, "oracle_common.py")
ORACLE_ASSETS = os.path.join(ROOT, "assets", "oracle")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FAKE_DIR = os.path.join(HERE, "fake_mmdbridge_for_tests")
FAKE_DOUBLE = os.path.join(FAKE_DIR, "mmdbridge.py")
FAKE_RUNNER = os.path.join(FAKE_DIR, "run_fake_export.py")
# 这**不是**回落：这里要的就是「跑我这份 suite 的那个解释器」，而它由 mise 给（落在 pin 系列内，
# series 不符时 tests/test_02_python_pin.py 自己会红）。MMDM_PYTHON 是显式覆盖，缺省不猜第二份。
PYTHON = os.environ.get("MMDM_PYTHON") or sys.executable
if FAKE_DIR not in sys.path:
    sys.path.insert(0, FAKE_DIR)
import fake_mmd_scene as fake_scene  # noqa: E402
TMP = os.path.join(ROOT, "build", "test-tmp", "t27")

SWITCH_KEYS = ("physics_enabled", "morph_weights", "ik_tracks")

SHORT_CIRCUIT_SWITCHES = (
    "def _switches_from_config(config):\n",
    "def _switches_from_config(config):\n    return dict.fromkeys(SWITCH_KEYS)\n",
)
SHORT_CIRCUIT_LAG = ("VERTEX_STREAM_LAG_FRAMES = 1", "VERTEX_STREAM_LAG_FRAMES = 0")
SHORT_CIRCUIT_COLLECTOR_PIN = ('        "collector_sha256": collector_sha256,',
                               '        "collector_sha256": config.get("collector_sha256"),')
SHORT_CIRCUIT_PHYSICS_RESET = ('        "physics_reset": _physics_reset_from_config(config),',
                               '        "physics_reset": config.get("physics_reset"),')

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

LEGACY_V1_RUNS = ("single-body-drop", "single-joint-pendulum", "single-leg-ik", "chain-hang",
                  "chain-hang-vertex-0", "chain-hang-vertex-0-another", "chain-hang-vertex-1",
                  "single-leg-ik-vertex-0", "single-leg-ik-vertex-1",
                  "single-leg-ik-vertex-full-0", "single-leg-ik-vertex-full-1", "synthetic")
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


def vertex_stream_problems(provenance, first_frame):
    stream = provenance.get("vertex_stream")
    if not isinstance(stream, dict):
        return ["provenance has no vertex_stream object: %r" % (stream,)]
    problems = []
    if stream.get("lags_bone_stream_by_frames") != 1:
        problems.append("lags_bone_stream_by_frames = %r (it has to be 1: V(f) = skin(A(f-1)))"
                        % (stream.get("lags_bone_stream_by_frames"),))
    if stream.get("first_sample_is_garbage") is not True:
        problems.append("first_sample_is_garbage = %r (it has to be True)"
                        % (stream.get("first_sample_is_garbage"),))
    if stream.get("first_sample_frame") != first_frame:
        problems.append("first_sample_frame = %r (the first sample of this window is frame %r)"
                        % (stream.get("first_sample_frame"), first_frame))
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
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300, cwd=ROOT, env=env)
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
    problems += oc.check_provenance_inputs(provenance, source="<test_27 fake run>")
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


def write_mutated_collector(name, mutation):
    old, new = mutation
    with open(COLLECTOR, "r", encoding="utf-8") as handle:
        source = handle.read()
    if old not in source:
        raise AssertionError("the counter-evidence anchor is no longer in the collector: %r -- the counter-evidence would turn falsely green, fix this test first" % (old,))
    target = os.path.join(TMP, "mutations", name, "mmd_oracle_collect.py")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source.replace(old, new, 1))
    return target


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_mutated_reader(name, mutation):
    old, new = mutation
    with open(ORACLE_COMMON, "r", encoding="utf-8") as handle:
        source = handle.read()
    if old not in source:
        raise AssertionError("the counter-evidence anchor is no longer in oracle_common: %r -- the counter-evidence would turn falsely green, fix this test first" % (old,))
    target = os.path.join(TMP, "mutations", name, "oracle_common.py")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source.replace(old, new, 1))
    return target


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

    def test_absent_switches_are_null_and_do_not_crash(self):
        output_dir, proc = run_subprocess("absent", {"sample": "fake"})
        self.assertEqual(proc.returncode, 0, "existing configurations without switches must keep working as before")
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, {key: None for key in SWITCH_KEYS}), [],
                         "the configuration writes no switch value => all three known keys are recorded as null (the collector **must not** guess on its own)")
        self.assertIn("switches", proc.stderr, "a missing switches has to give one WARN line, not be silent")

    def test_partial_switches_fill_the_rest_with_null(self):
        output_dir, proc = run_subprocess("partial", {"sample": "fake",
                                                      "switches": {"morph_weights": 1}})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, {"physics_enabled": None, "morph_weights": 1,
                                                      "ik_tracks": None}), [])

    def test_non_object_switches_is_null_and_warns(self):
        output_dir, proc = run_subprocess("not-an-object", {"sample": "fake", "switches": "on"})
        self.assertEqual(proc.returncode, 0, "a broken write must not crash either: treat it as all null and WARN")
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, {key: None for key in SWITCH_KEYS}), [])
        self.assertIn("switches", proc.stderr)

    def test_switches_exist_even_in_the_plain_default_run(self):
        output_dir, _, _ = run_in_process("default-switches", {"sample": "fake"})
        provenance = read_provenance(output_dir)
        self.assertEqual(switch_problems(provenance, {key: None for key in SWITCH_KEYS}), [])


class VertexStreamFactsTest(unittest.TestCase):
    def test_vertex_stream_facts_are_recorded_for_this_window(self):
        output_dir, stdout_text, _ = run_in_process("vertex-stream", {"sample": "fake", "vertices": "all"},
                                                    start=15, end=16)
        self.assertIn("顶点采样", stdout_text)
        provenance = read_provenance(output_dir)
        self.assertEqual(vertex_stream_problems(provenance, 15), [],
                         "the two fact fields of vertex_stream must appear truthfully in the provenance")
        self.assertTrue(str(provenance["vertex_stream"].get("note") or "").strip(),
                        "vertex_stream has to carry a human-readable note (naming the misalignment and the dropped first frame)")

    def test_default_run_has_no_vertex_keys_at_all(self):
        output_dir, _, _ = run_in_process("no-vertex-keys", {"sample": "fake"})
        provenance = read_provenance(output_dir)
        for key in provenance:
            self.assertNotIn("vertex", key.lower(), "the default path produced a vertex-related key: %s" % key)


class LegacyV1IsUnknownTest(unittest.TestCase):
    def test_the_twelve_historical_runs_are_exactly_v1(self):
        for name in LEGACY_V1_RUNS:
            path = os.path.join(ORACLE_ASSETS, name, "provenance.json")
            self.assertTrue(os.path.isfile(path), "the historical bookkeeping is missing: %s" % path)
            self.assertEqual(oc.provenance_schema(oc.load_json(path)), oc.PROVENANCE_SCHEMA_V1,
                             "%s is ground-truth bookkeeping and must not be silently bumped to a newer schema" % name)
        template = oc.load_json(os.path.join(ORACLE_ASSETS, "provenance.template.json"))
        self.assertEqual(oc.provenance_schema(template), oc.PROVENANCE_SCHEMA_V2)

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

    def test_a_v2_file_without_switches_block_is_a_problem(self):
        self.assertTrue(oc.check_provenance_schema({"schema": oc.PROVENANCE_SCHEMA_V2}))
        self.assertEqual(oc.check_provenance_schema({"schema": oc.PROVENANCE_SCHEMA_V2,
                                                     "switches": {}}), [])
        self.assertTrue(oc.check_provenance_schema({"schema": "mmdm.oracle.provenance/99"}))

    def test_removing_the_v1_branch_turns_the_reader_checks_red(self):
        self.assertIs(oc.provenance_switches(oc.load_json(LEGACY_V1_FILE))["ik_tracks"], oc.UNKNOWN)
        self.assertEqual(oc.check_provenance_schema(oc.load_json(LEGACY_V1_FILE)), [])
        mutated = load_module(write_mutated_reader("reader-null-for-v1", NULL_FOR_V1), "oc_null_for_v1")
        self.assertIsNot(mutated.provenance_switches(mutated.load_json(LEGACY_V1_FILE))["ik_tracks"],
                         mutated.UNKNOWN, "removing the unknown branch of /1 still yields UNKNOWN => the counter-evidence is worthless")
        mutated = load_module(write_mutated_reader("reader-rejects-v1", REJECT_V1), "oc_rejects_v1")
        self.assertTrue(mutated.check_provenance_schema(mutated.load_json(LEGACY_V1_FILE)),
                        "removing the /1 branch reports no problem => this counter-evidence is worthless")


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

    def test_a_missing_hashing_py_is_an_error_and_writes_nothing(self):
        base = os.path.join(TMP, "subprocess", "hashing-present")
        shutil.rmtree(base, ignore_errors=True)
        output_dir, config_path = _write_config(base, {"sample": "fake"})
        hashing_copy = os.path.join(base, "mmdbridge_scripts", "hashing.py")
        self.assertTrue(os.path.isfile(hashing_copy),
                        "installing the collector must install the single implementation along with it (the two of section 1)")

        def run_once():
            env = dict(os.environ)
            env["MMDM_ORACLE_CONFIG"] = config_path
            return subprocess.run([PYTHON, FAKE_RUNNER, COLLECTOR, base, "0", "2", "30"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=300, cwd=ROOT, env=env)

        os.remove(hashing_copy)
        proc = run_once()
        self.assertNotEqual(proc.returncode, 0, "a missing single implementation has to raise an error (no silent downgrade)")
        text_out = proc.stdout + proc.stderr
        self.assertIn("hashing.py", text_out, "the error message must name what is missing")
        self.assertIn("与配置同目录", text_out, "the error message must print the candidates it looked at (so that on another machine you see at a glance where to put it)")
        written = sorted(os.listdir(output_dir)) if os.path.isdir(output_dir) else []
        self.assertEqual(written, [], "on error not one file may be written (not even the output directory should be created)")

        shutil.copyfile(fake_scene.HASHING, hashing_copy)
        ok = run_once()
        self.assertEqual(ok.returncode, 0, "with both copies installed it has to be green\n" + ok.stdout + ok.stderr)
        self.assertTrue(os.path.isfile(os.path.join(output_dir, "provenance.json")))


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

    def test_the_gate_lists_the_fields_and_files_it_looked_at(self):
        problems = oc.check_provenance_inputs(self.BROKEN, source="<broken>")
        joined = "\n".join(problems)
        for field in ("physics_reset", "collector_sha256", "collector_path", "sha256"):
            self.assertIn(field, joined, "the gate did not name the field %s it looked at" % field)
        lines = "\n".join(oc.diagnostics_for_provenance_gate(self.BROKEN, source="<broken>"))
        self.assertIn("physics_reset", lines)
        self.assertIn("path=", lines)

    def test_the_gate_does_not_judge_v1_history(self):
        legacy = oc.load_json(LEGACY_V1_FILE)
        self.assertEqual(oc.check_provenance_inputs(legacy, source="single-body-drop"), [],
                         "/1 is historical bookkeeping: the read side must not judge it retroactively by today's new rule")


class MutationMustMakeItRedTest(unittest.TestCase):
    def test_short_circuiting_the_switch_copy_turns_the_check_red(self):
        config = {"sample": "fake", "switches": {"physics_enabled": True, "morph_weights": 0,
                                                 "ik_tracks": "off"}}
        output_dir, _, _ = run_in_process("control-switches", config)
        self.assertEqual(switch_problems(read_provenance(output_dir), config["switches"]), [],
                         "the positive control is not green => this counter-evidence is worthless")
        mutated = write_mutated_collector("switch-short-circuit", SHORT_CIRCUIT_SWITCHES)
        output_dir, _, _ = run_in_process("mutated-switches", config, script=mutated)
        problems = switch_problems(read_provenance(output_dir), config["switches"])
        self.assertTrue(problems, "short-circuiting the copy logic reports no problem => this counter-evidence is worthless (the case is falsely green)")

    def test_zeroing_the_lag_constant_turns_the_check_red(self):
        config = {"sample": "fake", "vertices": "all"}
        output_dir, _, _ = run_in_process("control-vertex-stream", config, start=15, end=16)
        self.assertEqual(vertex_stream_problems(read_provenance(output_dir), 15), [],
                         "the positive control is not green => this counter-evidence is worthless")
        mutated = write_mutated_collector("lag-short-circuit", SHORT_CIRCUIT_LAG)
        output_dir, _, _ = run_in_process("mutated-vertex-stream", config, start=15, end=16,
                                          script=mutated)
        problems = vertex_stream_problems(read_provenance(output_dir), 15)
        self.assertTrue(problems, "changing VERTEX_STREAM_LAG_FRAMES to 0 reports no problem => the counter-evidence is worthless")

    def test_reverting_the_collector_pin_to_the_config_value_turns_the_check_red(self):
        config = {"sample": "fake", "collector_sha256": "0" * 64}
        output_dir, _, _ = run_in_process("control-collector-pin", config)
        self.assertEqual(collector_pin_problems(read_provenance(output_dir),
                                                _installed_collector(output_dir)), [],
                         "the positive control is not green => this counter-evidence is worthless")
        mutated = write_mutated_collector("collector-pin-short-circuit", SHORT_CIRCUIT_COLLECTOR_PIN)
        output_dir, _, _ = run_in_process("mutated-collector-pin", config, script=mutated)
        problems = collector_pin_problems(read_provenance(output_dir), _installed_collector(output_dir))
        self.assertTrue(problems, "switching the collector back to the copy-the-config version does not go red => this counter-evidence is worthless")
        self.assertIn("collector_sha256", "\n".join(problems))

    def test_writing_null_for_physics_reset_turns_the_check_red(self):
        config = {"sample": "fake"}
        output_dir, _, _ = run_in_process("control-physics-reset", config)
        self.assertEqual(physics_reset_problems(read_provenance(output_dir), False), [],
                         "the positive control is not green => this counter-evidence is worthless")
        mutated = write_mutated_collector("physics-reset-short-circuit", SHORT_CIRCUIT_PHYSICS_RESET)
        output_dir, _, _ = run_in_process("mutated-physics-reset", config, script=mutated)
        self.assertTrue(physics_reset_problems(read_provenance(output_dir), False),
                        "passing null off as 'no physics reset was done' does not go red => this counter-evidence is worthless")


if __name__ == "__main__":
    unittest.main(verbosity=2)
