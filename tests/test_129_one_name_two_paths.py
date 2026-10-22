#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import ast
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import gui_environment   # noqa: E402
from test_92_control_port import Port               # noqa: E402
import hashing                                      # noqa: E402
import tmp_root                                     # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CLI_MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
CLI_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
SESSION_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
SESSION_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
OTHER_MODEL = CLI_MODEL
TMP = tmp_root.tmp_dir("t129-one-name-two-paths")

CLI_RECORDED_SHA256 = "d7dcf2d28953e619dab05dc9d6863f6887372735fa89e77d287a6e9685039b25"
CLI_RECORDED_BYTES = 19230
CLI_RECORDED_SAMPLES = "147 samples (21 frames x 7 bones)"
FLAG_SCOPE_MARK = "refusing to run because these flags would have no effect here"
HEADLESS_ONLY = ("motion", "start", "end", "profile", "substeps", "vertices")
SHAPE_FLAG = "format"
SHAPE_ACCEPTED = "json"
SHAPE_REFUSED = "csv"
NOT_ONE_BYTE = "not one byte was written"
NOTHING_DONE = "nothing was done"
PIN_INJECTION = "MMDM_SESSION_MODEL_NAIL"
PIN_OFF = "off"
NAME = "dump_bones"
OUTPUT = "output"
PIN = "model"
REFUSED_PRODUCTS = ("csv.csv", "wrong.jsonl", "switch-motion.jsonl", "switch-start.jsonl",
                    "switch-end.jsonl", "switch-profile.jsonl", "switch-substeps.jsonl",
                    "switch-vertices.jsonl")


def refused_product_markers():
    return sorted("LEFT_BEHIND_" + name.replace(".", "_").replace("-", "_").upper()
                  for name in REFUSED_PRODUCTS)


STATE_CELLS = ("frame", "account_lines", "bones")
DATA = "data"
EXIT_CODE = "exit_code"
REFUSAL = "refusal"
TEXT = "text"
SCRIPT_ENTRY = "python"
# 拒绝的码是 2，表里定死的，不是从被测代码读出来的
REFUSED_CODE = 2


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


BONE = "全ての親"


def digest_of(stage, name):
    return hashing.sha256_file(os.path.join(stage, name))


def os_path(*parts):
    path = os.path.join(TMP, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def run_mmdm(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_mmdm got unexpected keyword arguments: %r" % (kwargs,))
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def run_gui(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got unexpected keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["MMDM_DATA_DIR"] = os.path.join(TMP, "data")
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS", PIN_INJECTION):
        env.pop(name, None)
    env.update(extra)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def fields_of(stdout):
    found = {}
    for line in (stdout or "").splitlines():
        key, sep, value = line.partition(" ")
        if sep and key.isupper():
            found.setdefault(key, []).append(value.strip())
    return found


def only(fields, key):
    values = sorted(set(fields.get(key) or []))
    if len(values) != 1:
        raise AssertionError("the reading %s is not exactly one value: %r" % (key, values))
    return values[0]


def one_refusal(fields, key):
    values = sorted(set(fields.get(key) or []))
    if len(values) != 1:
        raise AssertionError("the reading %s is not exactly one line: %r" % (key, values))
    parts = values[0].split(" ")
    if len(parts) < 3 or not parts[1].isdigit():
        raise AssertionError("the reading %s is not <class> <code> <sentence>: %r" % (key, values[0]))
    sentence = ast.literal_eval(" ".join(parts[2:]))
    return parts[0], int(parts[1]), sentence


def strip_label(sentence):
    text = sentence
    if text.startswith("[FAIL] "):
        text = text[len("[FAIL] "):]
    head, sep, rest = text.partition(": ")
    return rest if sep and head.endswith(NAME) else text


def api_json():
    proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("--api-json is not green (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    return json.loads(proc.stdout)


_REFUSAL_CLASSES = None


def refusal_classes():
    global _REFUSAL_CLASSES
    if _REFUSAL_CLASSES is None:
        module = api_json().get("python_module") or {}
        _REFUSAL_CLASSES = set(str(row.get("exception", "")) for row in module.get("refusals") or []
                               if int(row.get("exit_code", -1)) == REFUSED_CODE)
    return _REFUSAL_CLASSES


def api_entry(payload, name):
    for entry in payload.get("operators") or []:
        if entry.get("name") == name:
            return entry
    raise AssertionError("the exit does not report the operator %s" % name)

def headless_refusal_cases(product):
    return (
        ("missing --output", [NAME, "--model", CLI_MODEL], 2, "--output"),
        ("missing --model", [NAME, "--output", product], 2, "--model"),
        ("substeps without a profile", [NAME, "--model", CLI_MODEL, "--output", product,
                                        "--substeps", "2"], 2, FLAG_SCOPE_MARK),
        ("--end before --start", [NAME, "--model", CLI_MODEL, "--output", product, "--start", "5",
                                  "--end", "2"], 1, "before --start"),
        ("an unknown --format", [NAME, "--model", CLI_MODEL, "--output", product, "--format", "xml"],
         1, "unknown --format"),
        ("a profile that cannot be read", [NAME, "--model", CLI_MODEL, "--output", product,
                                           "--profile", "no-such-profile-at-all"], 1, "no-such-profile-at-all"),
    )


class TheHeadlessPathIsUnchangedTest(unittest.TestCase):

    def test_it_still_writes_the_recorded_bytes(self):
        product = os_path("headless", "cli.jsonl")
        rm(product)
        proc = run_mmdm(NAME, "--model", CLI_MODEL, "--motion", CLI_MOTION, "--start", "0",
                        "--end", "20", "--output", product)
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        self.assertTrue(os.path.isfile(product), "the headless path wrote nothing")
        self.assertEqual(hashing.sha256_file(product), CLI_RECORDED_SHA256,
                         "the headless path's bytes are not the ones it wrote before this change"
                         " (model=%s motion=%s start=0 end=20)" % (CLI_MODEL, CLI_MOTION))
        self.assertIn(CLI_RECORDED_SAMPLES, proc.stdout,
                      "the conclusion's sample count changed: %s" % fold(proc.stdout))
        self.assertIn(str(CLI_RECORDED_BYTES) + " bytes", proc.stdout,
                      "the conclusion's byte count changed: %s" % fold(proc.stdout))

    def test_a_second_run_writes_the_same_bytes(self):
        second = os_path("headless", "cli-again.jsonl")
        rm(second)
        again = run_mmdm(NAME, "--model", CLI_MODEL, "--motion", CLI_MOTION, "--start", "0",
                         "--end", "20", "--output", second)
        self.assertEqual(again.returncode, 0, fold(again.stdout + again.stderr))
        self.assertEqual(hashing.sha256_file(second), CLI_RECORDED_SHA256,
                         "the same input did not write the same bytes twice")

    def test_the_two_paths_write_the_same_shape_on_one_frame(self):
        # 数值不逐字节相同：会话那一侧带着这个会话的物理（profile / substeps），无头那一次没有 stepper
        cli = os_path("headless", "one-frame.jsonl")
        rm(cli)
        proc = run_mmdm(NAME, "--model", SESSION_MODEL, "--motion", SESSION_MOTION, "--start", "3",
                        "--end", "3", "--output", cli)
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        interactive = os.path.join(DRIVE_FIELDS["stage"], "new.jsonl")
        self.assertTrue(os.path.isfile(interactive), "the interactive path wrote nothing to compare")
        read = lambda path: [json.loads(line) for line in
                             open(path, encoding="utf-8").read().strip().splitlines()]
        headless_rows, interactive_rows = read(cli), read(interactive)
        self.assertTrue(headless_rows and interactive_rows, "one of the two products is empty")
        self.assertEqual([list(row) for row in interactive_rows], [list(row) for row in headless_rows],
                         "the two paths do not write the same fields in the same order per bone")
        self.assertEqual([row["bone"] for row in interactive_rows], [row["bone"] for row in headless_rows],
                         "the two paths do not write the same bones")
        self.assertEqual([row["frame"] for row in interactive_rows],
                         [row["frame"] for row in headless_rows],
                         "the two paths do not label the frame the same way")
        # 两份产物的数值都走 io/json_writer 的 json::number（%.9g，float32 逐位往返），所以根骨那一行必须逐字节相同
        first_line = lambda path: open(path, encoding="utf-8").readline().strip()
        self.assertEqual(first_line(interactive), first_line(cli),
                         "the root bone's line (the identity matrix on both paths) is not byte for byte the"
                         " same => the two paths do not render numbers with the one implementation"
                         " (json::number, src/io/json_writer.cpp)")

    def test_a_rule_about_the_values_themselves_is_asked_on_both_paths(self):
        fields = DRIVE_FIELDS["fields"]
        invoke = one_refusal(fields, "FACE_FLAG_SCOPE_INVOKE")
        execute = one_refusal(fields, "FACE_FLAG_SCOPE_EXECUTE")
        self.assertEqual(invoke[0], "FlagScopeError",
                         "the interactive path did not refuse a value combination the rule judges: %r"
                         % (invoke,))
        self.assertEqual(invoke[1], REFUSED_CODE,
                         "the interactive path answered %r where a refusal is %d: %s"
                         % (invoke[1], REFUSED_CODE, invoke[2]))
        self.assertIn("--translation", invoke[2], "the refusal does not name the values: %r" % (invoke[2],))
        self.assertIn("--rotation", invoke[2], "the refusal does not name the values: %r" % (invoke[2],))
        self.assertEqual(execute[0], "FlagScopeError",
                         "the headless path lost that rule: %r" % (execute,))
        self.assertEqual(strip_label(invoke[2]), strip_label(execute[2]),
                         "the same rule says different things on the two paths: %r vs %r"
                         % (invoke[2], execute[2]))

    def test_every_refusal_it_had_is_still_a_refusal_with_the_same_code(self):
        product = os_path("headless", "refused.jsonl")
        for label, argv, code, needle in headless_refusal_cases(product):
            with self.subTest(case=label):
                rm(product)
                proc = run_mmdm(*argv)
                text = proc.stdout + proc.stderr
                self.assertEqual(proc.returncode, code,
                                 "%s: rc=%d, expected %d: %s" % (label, proc.returncode, code, fold(text)))
                self.assertIn(needle, text,
                              "%s: the conclusion does not name %r: %s" % (label, needle, fold(text)))
                self.assertFalse(os.path.isfile(product),
                                 "%s: a product was left behind (that refusal wrote something)" % label)
                self.assertFalse(os.path.isfile(product + ".part"),
                                 "%s: half a product was left behind" % label)


EDIT_COMPONENT = "pz"
EDIT_VALUE = "3.5"

DRIVE = """
import json
import os

import mmdm

out = os.environ["T129_DIR"]
model = os.environ["T129_MODEL"]
motion = os.environ["T129_MOTION"]
other = os.environ["T129_OTHER"]


def state():
    now = mmdm.invoke_operator('state')['data']
    return {key: now[key] for key in ("frame", "account_lines", "bones")}


def show(tag, call):
    try:
        answer = call()
        data = answer.get("data") if isinstance(answer, dict) else None
        print("READING_%s %s" % (tag, json.dumps(data, sort_keys=True)))
    except BaseException as exc:
        print("FACE_%s %s %s %r" % (tag, type(exc).__name__, getattr(exc, "exit_code", "<none>"),
                                    str(exc)))


mmdm.invoke_operator('open_model', path=model)['data']
mmdm.invoke_operator('open_motion', path=motion)['data']
mmdm.invoke_operator('set_frame', frame=3)['data']
mmdm.invoke_operator('select_bone', index=0)['data']

#   无头那条路先跑一次（同一串参数、同一份文件）：它是"读数从文件来"那一侧的对照臂。
exec_once = os.path.join(out, "exec-before.jsonl")
show("EXECUTE", lambda: mmdm.execute_operator("dump_bones", model=model, motion=motion, start="0",
                                              end="3", output=exec_once))

new = os.path.join(out, "new.jsonl")
show("INVOKE", lambda: mmdm.invoke_operator("dump_bones", output=new))
print("NEW_FIRST %s" % open(new, encoding="utf-8").readline().strip())
print("NEW_FRAME %s" % json.loads(open(new, encoding="utf-8").readline())["frame"])

#   会话里改一格（改的是**这个会话此刻的状态**，盘上那两个文件没动）：交互那条路写出的字节必须
#   跟着变，而无头那条路再跑一次必须还是同一份字节 —— "两条路的读数从哪儿来"由这一对判。
edited = os.path.join(out, "edited-op.jsonl")
show("EDIT", lambda: mmdm.invoke_operator('edit_pose', component=EDIT_ONE_COMPONENT, value=EDIT_ONE_VALUE)['data'])
#   改一格之后把它写成**这一帧的键**：这样"这次改动"是会话自己那份数据（盘上那两个文件里没有），
#   而这一帧的姿势与位移也就跟着变了。
show("KEY", lambda: mmdm.invoke_operator('keypose', bone=None, frame=3)['data'])
show("INVOKE_EDITED", lambda: mmdm.invoke_operator("dump_bones", output=edited))
exec_again = os.path.join(out, "exec-after.jsonl")
show("EXECUTE_AGAIN", lambda: mmdm.execute_operator("dump_bones", model=model, motion=motion, start="0",
                                                    end="3", output=exec_again))

show("SHAPE_JSON", lambda: mmdm.invoke_operator("dump_bones", output=os.path.join(out, "json.jsonl"),
                                                format="json"))

#   flag 适用域那一问**按路**问：一条规则说"这几个 flag 只在无头那一跑上才谈得上效果"（dump_bones 的
#   --substeps 无 --profile），另一条说**值的组合**（motion_set_key 一个值都没给）。后者两条路上都成立
#   —— 这里同一次运行里两条路各读一次：都必须是同码同句的拒绝。
show("FLAG_SCOPE_INVOKE", lambda: mmdm.invoke_operator("motion_set_key", bone=BONE_NAME, frame="7"))
show("FLAG_SCOPE_EXECUTE", lambda: mmdm.execute_operator("motion_set_key", bone=BONE_NAME, frame="7"))
show("PIN_RIGHT", lambda: mmdm.invoke_operator("dump_bones", output=os.path.join(out, "right.jsonl"),
                                               model=model))
show("PIN_OMITTED", lambda: mmdm.invoke_operator("dump_bones", output=os.path.join(out, "omitted.jsonl")))

print("STATE_BEFORE_REFUSALS %s" % json.dumps(state(), sort_keys=True))
for flag in ("motion", "start", "end", "profile", "substeps", "vertices"):
    path = os.path.join(out, "switch-" + flag + ".jsonl")
    show("SWITCH_" + flag.upper(),
         lambda flag=flag, path=path: mmdm.invoke_operator("dump_bones", output=path, **{flag: "1"}))
show("SWITCH_FORMAT", lambda: mmdm.invoke_operator("dump_bones", output=os.path.join(out, "csv.csv"),
                                                   format="csv"))
show("PIN_WRONG", lambda: mmdm.invoke_operator("dump_bones", output=os.path.join(out, "wrong.jsonl"),
                                               model=other))
print("STATE_AFTER_REFUSALS %s" % json.dumps(state(), sort_keys=True))

print("SHAPE_JSON_WROTE %s" % os.path.isfile(os.path.join(out, "json.jsonl")))
for name in PRODUCT_LIST:
    print("LEFT_BEHIND_%s %s" % (name.replace(".", "_").replace("-", "_").upper(),
                                 os.path.isfile(os.path.join(out, name))))
"""

DRIVE_FIELDS = {}


def drive_launch(env_extra=None, label="t129"):
    stage = os.path.join(TMP, "drive-" + label)
    os.makedirs(stage, exist_ok=True)
    script = os.path.join(stage, "drive.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(DRIVE.replace("PRODUCT_LIST", repr(list(REFUSED_PRODUCTS)))
                     .replace("EDIT_ONE_COMPONENT", repr(EDIT_COMPONENT))
                     .replace("EDIT_ONE_VALUE", repr(EDIT_VALUE))
                     .replace("BONE_NAME", repr(BONE)))
    env = {"T129_DIR": stage, "T129_MODEL": SESSION_MODEL, "T129_MOTION": SESSION_MOTION,
           "T129_OTHER": OTHER_MODEL}
    if env_extra:
        env.update(env_extra)
    proc = run_gui(SCRIPT_ENTRY, "--script", script, "--model", SESSION_MODEL,
                   "--motion", SESSION_MOTION, env=env)
    if proc.returncode != 0:
        raise AssertionError("the script entry did not run cleanly (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    return fields_of(proc.stdout), stage


def setUpModule():
    # 上一跑留下的残留会让「一个字节都没写」那几条假红（实测 switch-start.jsonl），所以先清 scratch
    shutil.rmtree(TMP, ignore_errors=True)
    os.makedirs(TMP, exist_ok=True)
    DRIVE_FIELDS["fields"], DRIVE_FIELDS["stage"] = drive_launch()

class TheTwoPathsAreOneImplementationTest(unittest.TestCase):

    def test_the_product_is_this_sessions_own_frame(self):
        self.assertEqual(only(DRIVE_FIELDS["fields"], "NEW_FRAME"), "3",
                         "the interrupted frame is not the one the session stood on: %s"
                         % only(DRIVE_FIELDS["fields"], "NEW_FIRST"))

    def test_this_entry_reads_this_sessions_state_and_the_headless_one_reads_the_files(self):
        stage = DRIVE_FIELDS["stage"]
        self.assertNotEqual(digest_of(stage, "edited-op.jsonl"), digest_of(stage, "new.jsonl"),
                            "a change made inside the session is invisible in what this entry writes =>"
                            " this entry is not reading this session's state")
        self.assertEqual(digest_of(stage, "exec-after.jsonl"), digest_of(stage, "exec-before.jsonl"),
                         "the headless path's bytes moved although the files it reads did not => this pair"
                         " cannot tell the two readings apart (and the session's change is not what the"
                         " headless path follows)")

    def test_the_interactive_answer_carries_the_state_half(self):
        data = json.loads(only(DRIVE_FIELDS["fields"], "READING_INVOKE"))
        self.assertIsInstance(data, dict, "the interactive answer's data half is not one object")
        for cell in ("surface", "frame", "has_session"):
            self.assertIn(cell, data, "the interactive answer's data half lacks %r" % cell)
        self.assertEqual(data["frame"], 3, "the answer is not about the frame the session stands on: %r" % data)

    def test_the_headless_answer_carries_a_data_half_of_its_own(self):
        data = json.loads(only(DRIVE_FIELDS["fields"], "READING_EXECUTE"))
        self.assertIsInstance(data, dict, "the headless answer's data half is not one object")
        self.assertEqual(data.get("operation"), NAME, "the headless data half is not about this name: %r" % data)
        for cell in ("path", "format", "frames", "bones", "samples", "bytes"):
            self.assertIn(cell, data, "the headless data half lacks %r" % cell)
        self.assertTrue(os.path.isfile(data["path"]), "the data half names a product that is not there")


class TheInteractivePathRefusesWhatItDoesNotHonourTest(unittest.TestCase):

    def test_each_switch_of_the_headless_path_is_a_named_refusal(self):
        fields = DRIVE_FIELDS["fields"]
        for flag in HEADLESS_ONLY:
            with self.subTest(flag=flag):
                name, code, sentence = one_refusal(fields, "FACE_SWITCH_" + flag.upper())
                self.assertEqual(code, REFUSED_CODE,
                                 "--%s: this entry answered %r (a refusal is %d): %s"
                                 % (flag, code, REFUSED_CODE, sentence))
                self.assertIn(name, refusal_classes(),
                              "--%s: refused as %s, which is not one of the refusal classes the exit reports"
                              " (%s)" % (flag, name, sorted(refusal_classes())))
                self.assertIn("--" + flag, sentence,
                              "--%s: the refusal does not name the switch: %r" % (flag, sentence))
                self.assertIn(NOTHING_DONE, sentence,
                              "--%s: the refusal does not say that nothing was done: %r" % (flag, sentence))

    def test_the_family_says_one_sentence_whatever_the_switch_is(self):
        fields = DRIVE_FIELDS["fields"]
        shapes = set()
        for flag in HEADLESS_ONLY:
            _name, _code, sentence = one_refusal(fields, "FACE_SWITCH_" + flag.upper())
            shapes.add(sentence.replace("--" + flag, "--FLAG"))
        self.assertEqual(len(shapes), 1,
                         "the six switches of the headless path are refused with %d different sentences"
                         " (one parameter family, one sentence): %r" % (len(shapes), sorted(shapes)))

    def test_the_csv_shape_is_refused_and_the_json_shape_is_taken(self):
        fields = DRIVE_FIELDS["fields"]
        name, code, sentence = one_refusal(fields, "FACE_SWITCH_FORMAT")
        self.assertEqual(code, REFUSED_CODE, "the csv shape answered %r: %r" % (code, sentence))
        self.assertIn("--" + SHAPE_FLAG, sentence, "the refusal does not name the switch: %r" % sentence)
        self.assertIn("'" + SHAPE_REFUSED + "'", sentence,
                      "the refusal does not name the value it refused: %r" % sentence)
        self.assertIn(NOT_ONE_BYTE, sentence,
                      "the refusal does not say that nothing was written: %r" % sentence)
        reading = json.loads(only(fields, "READING_SHAPE_JSON"))
        self.assertIn("has_session", reading,
                      "the json shape did not run through this entry: %r" % reading)
        self.assertEqual(only(fields, "SHAPE_JSON_WROTE"), "True",
                         "--format json was not taken (no product was written)")

    def test_the_refusals_wrote_nothing_at_all(self):
        fields = DRIVE_FIELDS["fields"]
        markers = refused_product_markers()
        self.assertEqual(sorted(name for name in fields if name.startswith("LEFT_BEHIND_")), markers,
                         "the drive did not report every product the refused calls could have written")
        for key in markers:
            with self.subTest(marker=key):
                self.assertEqual(only(fields, key), "False",
                                 "%s: a refused call left a product behind" % key)

    def test_the_refusals_did_not_move_the_session(self):
        fields = DRIVE_FIELDS["fields"]
        self.assertEqual(only(fields, "STATE_BEFORE_REFUSALS"), only(fields, "STATE_AFTER_REFUSALS"),
                         "the session moved while every one of those calls was refused (frame / account /"
                         " bones): %s -> %s" % (only(fields, "STATE_BEFORE_REFUSALS"),
                                                only(fields, "STATE_AFTER_REFUSALS")))


class TheModelPinIsANailTest(unittest.TestCase):

    def test_a_model_that_is_not_this_session_s_one_is_refused_and_names_both(self):
        name, code, sentence = one_refusal(DRIVE_FIELDS["fields"], "FACE_PIN_WRONG")
        self.assertEqual(code, REFUSED_CODE, "naming another model answered %r: %r" % (code, sentence))
        self.assertIn("--" + PIN, sentence, "the refusal does not name the nail: %r" % sentence)
        self.assertIn(OTHER_MODEL, sentence, "the refusal does not name the value it judged: %r" % sentence)
        self.assertIn(SESSION_MODEL, sentence,
                      "the refusal does not name the model this session stands on: %r" % sentence)
        self.assertIn(NOT_ONE_BYTE, sentence.lower(),
                      "the refusal does not say that nothing was written: %r" % sentence)

    def test_naming_this_sessions_model_or_leaving_it_out_runs(self):
        fields = DRIVE_FIELDS["fields"]
        for tag in ("PIN_RIGHT", "PIN_OMITTED"):
            with self.subTest(case=tag):
                data = json.loads(only(fields, "READING_" + tag))
                self.assertEqual(data.get("frame"), 3, "%s: the answer is not about this session: %r"
                                 % (tag, data))


class ThePinIsReallyLiveTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.fields, cls.stage = drive_launch({PIN_INJECTION: PIN_OFF}, label="injected")

    def test_with_the_cell_dropped_the_wrong_model_is_silently_adopted(self):
        self.assertEqual(self.fields.get("FACE_PIN_WRONG", []), [],
                         "the pin fired although %s=%s was set: %r"
                         % (PIN_INJECTION, PIN_OFF, self.fields.get("FACE_PIN_WRONG")))
        reading = only(self.fields, "READING_PIN_WRONG")
        self.assertIn("frame", reading,
                      "the wrong model was adopted and the call did not run: %r" % reading)

    def test_the_rest_of_the_run_is_unaffected_by_that_drop(self):
        self.assertEqual(digest_of(self.stage, "new.jsonl"),
                         digest_of(DRIVE_FIELDS["stage"], "new.jsonl"),
                         "dropping the pin cell changed the product the interactive path writes")

CONSOLE_CODE = """
import mmdm

answer = mmdm.invoke_operator("dump_bones", output=os_environ_output)
data = answer["data"]
print("CONSOLE_DATA type=%s surface=%s frame=%s" % (type(data).__name__, data["surface"], data["frame"]))
"""


def console_code(product):
    return CONSOLE_CODE.replace("os_environ_output", "%r" % product)


def console_step_ok(text):
    """console 那一步的 [STEP] 那一格：那段代码自己带换行，那一行会断成几行，所以从标签那一段往后找第一个 ok=。"""
    at = (text or "").find("console code=")
    if at < 0:
        return None
    tail = text[at:]
    hits = [(index, value) for index, value in ((tail.find(" ok=0"), "0"), (tail.find(" ok=1"), "1"))
            if index >= 0]
    return min(hits)[1] if hits else None


class TheConsoleHandsOutTheSameShapeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.product = os_path("console", "console.jsonl")
        rm(cls.product)
        cls.script = os_path("console", "the-console-run.py")
        with open(cls.script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\n"
                         "mmdm.invoke_operator('open_model', path=%r)\n"
                         "mmdm.invoke_operator('open_motion', path=%r)\n"
                         "mmdm.invoke_operator('set_frame', frame=3)\n"
                         "mmdm.invoke_operator('console', code=%r)\n"
                         % (SESSION_MODEL, SESSION_MOTION, console_code(cls.product)))
        cls.proc = run_gui("window_probe", "--profile", "none", "--script", cls.script)

    def test_the_console_answer_carried_the_same_data_half(self):
        text = self.proc.stdout + self.proc.stderr
        self.assertEqual(self.proc.returncode, 0,
                         "this run is not green (rc=%d): the console call was not judged yes, so nothing it ran"
                         " is reported as done and the answer below is not the console's: %s"
                         % (self.proc.returncode, fold(text)))
        self.assertEqual(console_step_ok(text), "1",
                         "the [STEP] step that carries the console call does not report ok=1 (it reports %r),"
                         " so 'the console handed the answer out' was never judged: %s"
                         % (console_step_ok(text), fold(text)))
        found = [line for line in text.split("CONSOLE_DATA ") if line.startswith("type=")]
        self.assertTrue(found, "the console printed no reading of the answer's data half: %s" % fold(text))
        first = found[0].split(chr(10))[0]
        self.assertIn("type=dict", first, "the console's answer data is not one object: %r" % first)
        self.assertIn("surface=console", first,
                      "the console's answer data does not say which front end produced it: %r" % first)
        self.assertIn("frame=3", first, "the console's answer data is not about this session's frame: %r" % first)
        self.assertTrue(os.path.isfile(self.product), "the console path wrote nothing")


SCRIPT_FACE_PROBE = """
import json

import mmdm


def show(tag, call):
    try:
        answer = call()
        data = answer.get("data") if isinstance(answer, dict) else None
        print("READING_%s %s" % (tag, json.dumps(data, sort_keys=True)))
    except BaseException as exc:
        print("FACE_%s %s %s %r" % (tag, type(exc).__name__, getattr(exc, "exit_code", "<none>"),
                                    str(exc)))


show("BYTES", lambda: mmdm.invoke_operator("dump_bones", output=PRODUCT_PATH))
show("SWITCH_MOTION", lambda: mmdm.invoke_operator("dump_bones", output=SWITCH_PATH, motion="1"))
show("PIN_WRONG", lambda: mmdm.invoke_operator("dump_bones", output=PIN_PATH, model=OTHER_MODEL_PATH))
"""


def script_face_probe(product, switch_path, pin_path):
    return (SCRIPT_FACE_PROBE.replace("PRODUCT_PATH", "%r" % product)
            .replace("SWITCH_PATH", "%r" % switch_path)
            .replace("PIN_PATH", "%r" % pin_path)
            .replace("OTHER_MODEL_PATH", "%r" % OTHER_MODEL))


class TheControlPortAnswersWithBothHalvesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t129-two-paths")
        cls.invoke_product = os_path("port", "invoke.jsonl")
        cls.execute_product = os_path("port", "execute.jsonl")
        for path in (cls.invoke_product, cls.execute_product):
            rm(path)
        cls.opened = cls.port.ask_json({"op": "run_script",
                                        "script": "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\n"
                                                  "mmdm.invoke_operator('open_motion', path=%r)['data']\n"
                                                  "mmdm.invoke_operator('set_frame', frame=3)['data']\n"
                                                  % (SESSION_MODEL, SESSION_MOTION)})
        cls.invoke = cls.port.ask_json({"op": "run_operator", "operator": NAME,
                                        "params": {OUTPUT: cls.invoke_product},
                                        "context": "invoke"})
        cls.execute = cls.port.ask_json({"op": "run_operator", "operator": NAME,
                                         "params": {"model": SESSION_MODEL, "motion": SESSION_MOTION,
                                                    "start": "0", "end": "2", OUTPUT: cls.execute_product},
                                         "context": "execute"})
        cls.script_product = os_path("port", "script.jsonl")
        cls.edited_product = os_path("port", "invoke-edited.jsonl")
        cls.script_edited_product = os_path("port", "script-edited.jsonl")
        cls.switch_product = os_path("port", "switch-motion.jsonl")
        cls.pin_product = os_path("port", "wrong.jsonl")
        for path in (cls.script_product, cls.edited_product, cls.script_edited_product):
            rm(path)
        cls.script_answer = cls.port.ask_json(
            {"op": "run_script",
             "script": script_face_probe(cls.script_product, cls.switch_product, cls.pin_product)})
        cls.script_faces = fields_of(cls.script_answer.get(TEXT) or "")
        cls.switch_refusal = cls.port.ask_json({"op": "run_operator", "operator": NAME,
                                                "params": {OUTPUT: cls.switch_product, "motion": "1"},
                                                "context": "invoke"})
        cls.pin_refusal = cls.port.ask_json({"op": "run_operator", "operator": NAME,
                                             "params": {OUTPUT: cls.pin_product, "model": OTHER_MODEL},
                                             "context": "invoke"})
        cls.port.ask_json({"op": "run_script",
                           "script": "import mmdm\n"
                                     "mmdm.invoke_operator('select_bone', index=0)['data']\n"
                                     "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']\n"
                                     "mmdm.invoke_operator('keypose', bone=None, frame=3)['data']"
                                     % (EDIT_COMPONENT, EDIT_VALUE)})
        cls.invoke_edited = cls.port.ask_json({"op": "run_operator", "operator": NAME,
                                               "params": {OUTPUT: cls.edited_product},
                                               "context": "invoke"})
        cls.script_edited = cls.port.ask_json(
            {"op": "run_script",
             "script": "import mmdm\nmmdm.invoke_operator('dump_bones', output=%r)['data']"
                       % cls.script_edited_product})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_session_was_open(self):
        self.assertEqual(self.opened.get("exit_code"), 0,
                         "the port's script could not open a session: %s" % fold(json.dumps(self.opened)))
        self.assertEqual(self.script_answer.get(EXIT_CODE), 0,
                         "the script face's run was not green: %s" % fold(json.dumps(self.script_answer)))

    def test_the_invoke_answer_carries_a_data_object(self):
        self.assertEqual(self.invoke.get(EXIT_CODE), 0,
                         "the port's invoke answer is not green: %s" % fold(json.dumps(self.invoke)))
        data = self.invoke.get(DATA)
        self.assertIsInstance(data, dict, "the port's invoke answer has no data object: %s"
                              % fold(json.dumps(self.invoke)))
        self.assertEqual(data.get("frame"), 3, "the port's answer is not about this session's frame: %r" % data)
        self.assertTrue(os.path.isfile(self.invoke_product), "the port's invoke path wrote nothing")

    def test_the_execute_answer_carries_a_data_object(self):
        self.assertEqual(self.execute.get(EXIT_CODE), 0,
                         "the port's execute answer is not green: %s" % fold(json.dumps(self.execute)))
        data = self.execute.get(DATA)
        self.assertIsInstance(data, dict, "the port's execute answer has no data object: %s"
                              % fold(json.dumps(self.execute)))
        self.assertEqual(data.get("operation"), NAME, "the port's execute answer is not about this name: %r"
                         % data)
        self.assertTrue(os.path.isfile(self.execute_product), "the port's execute path wrote nothing")

    def test_the_same_command_on_the_two_faces_wrote_the_same_bytes(self):
        for face, path in (("the port face", self.invoke_product), ("the script face", self.script_product)):
            self.assertTrue(os.path.isfile(path), "%s wrote nothing" % face)
        self.assertEqual(hashing.sha256_file(self.script_product), hashing.sha256_file(self.invoke_product),
                         "one name, two faces, one implementation: the two faces wrote different bytes")

    def test_after_a_change_inside_the_session_the_two_faces_agree_again(self):
        for face, path in (("the port face", self.edited_product),
                           ("the script face", self.script_edited_product)):
            self.assertTrue(os.path.isfile(path), "%s wrote nothing after the change" % face)
        self.assertEqual(hashing.sha256_file(self.edited_product),
                         hashing.sha256_file(self.script_edited_product),
                         "after the change the two faces disagree about the session they just edited")

    def test_the_same_refusal_says_the_same_thing_on_the_two_faces(self):
        for label, tag, answer, product in (
                ("a switch of the headless path", "SWITCH_MOTION", self.switch_refusal, self.switch_product),
                ("the model nail", "PIN_WRONG", self.pin_refusal, self.pin_product)):
            with self.subTest(case=label):
                _name, code, sentence = one_refusal(self.script_faces, "FACE_" + tag)
                port_code = answer.get(EXIT_CODE)
                self.assertEqual(code, REFUSED_CODE, "%s: the script face answered %s: %s"
                                 % (label, code, sentence))
                self.assertEqual(port_code, REFUSED_CODE, "%s: the port face answered %r: %s"
                                 % (label, port_code, fold(json.dumps(answer))))
                self.assertEqual(code, port_code, "%s: the two faces report different codes for one and the"
                                 " same refusal (%s vs %r)" % (label, code, port_code))
                self.assertEqual(
                    strip_label(sentence), strip_label(str(answer.get(REFUSAL) or "")),
                    "%s: the two faces do not say the same sentence (apart from each face's own name):"
                    " %r vs %r" % (label, sentence, answer.get(REFUSAL)))
                self.assertFalse(os.path.isfile(product),
                                 "%s: a refused call left a product behind (%s)" % (label, product))


class TheDeclarationTableSaysWhichPathTakesWhatTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = api_json()

    def test_the_two_paths_are_reported_by_the_operator_itself(self):
        entry = api_entry(self.payload, NAME)
        self.assertIs(entry.get("answer_carries_data"), True,
                      "this operator does not declare the data half its two paths both hand out")
        self.assertTrue(entry.get("requires_context"),
                        "the interactive path needs a session, and the declaration has to say so: %r" % entry)
        params = dict((param["name"], param) for param in entry.get("params") or [])
        self.assertTrue(params.get(OUTPUT, {}).get("required"),
                        "the output parameter is the one both paths need, so it stays required: %r" % params)
        self.assertFalse(params.get(PIN, {}).get("required"),
                         "naming a model must be optional on the interactive path (the headless path's own"
                         " requirement is its own refusal): %r" % params.get(PIN))

    def test_the_exit_reports_this_row_in_exactly_one_block(self):
        self.assertNotIn("session", self.payload,
                         "the machine-readable exit still reports a block of its own for that family"
                         " (top-level keys: %s)" % sorted(self.payload))
        rows = [entry for entry in self.payload.get("operators") or [] if entry.get("name") == NAME]
        self.assertEqual(len(rows), 1, "the exit reports %s in %d blocks (one name carries one table): %r"
                         % (NAME, len(rows), rows))


if __name__ == "__main__":
    unittest.main(verbosity=2)