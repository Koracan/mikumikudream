#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402
from test_13_gui_shell import gui_environment         # noqa: E402
from test_92_control_port import Port                 # noqa: E402
import hashing                                       # noqa: E402

import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t107-export-preview-replay")

REPLAY_PHASE = "evaluation_replay"
CALLS_KEY = "calls"
PHASES_OP = "phases"
APPEARANCE_COMMAND = "appearance"
APPEARANCE_CELLS = ("upload_identity", "upload_frame", "upload_indices", "upload_vertices")
WORLD_CELL = "world_frame"
CURSOR_CELL = "frame"

CURSOR_WALK = (5, 900, 100, 900, 200, 800, 900)
FAR_FRAME = 900
OUT_OF_RANGE_FRAME = 999999
#   探针这一次跑的脚本：一行 = 一次算子调用（票 07 的标签格式是"算子名 + 参数"）。
#   旁边那一列是同一个调用在失败消息里的短名字（说的是同一次调用，不读产品的任何一格）。
PROBE_FRAME_CALL = "mmdm.invoke_operator('set_frame', frame=5)"
PROBE_ORDINARY_CALLS = (("select_bone index=3", "mmdm.invoke_operator('select_bone', index=3)"),
                        ("select_bone index=4", "mmdm.invoke_operator('select_bone', index=4)"))
#   标签那一格（op 与 ok 之间）在脚本那条输入下是"算子名 + 参数"，可以带空格，所以读到 " ok=" 为止
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>[0-9]+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>[^ ]+) "
    r"action=(?P<action>[^ ]+) command=(?P<command>[^ ]+) account_delta=(?P<account_delta>-?[0-9]+) "
    r"account_lines=(?P<account_lines>[0-9]+) record_delta=(?P<record_delta>-?[0-9]+) "
    r"record_lines=(?P<record_lines>[0-9]+) upload=(?P<upload>[^ ]+) viewport=(?P<viewport>[^ ]+) "
    r"upload_vertices=(?P<upload_vertices>[0-9]+) upload_indices=(?P<upload_indices>[0-9]+) "
    r"upload_frame=(?P<upload_frame>-?[0-9]+) ")
PHYSICS = re.compile(
    r"^\[PHYSICS\] window op (?P<index>[0-9]+) has_session=(?P<has_session>[01]) profile=(?P<profile>[^ ]+) "
    r"origin=(?P<origin>[^ ]+) substeps=(?P<substeps>[0-9]+) step_seconds=(?P<step_seconds>[^ ]+) "
    r"stepper=(?P<stepper>[01]) advanced=(?P<advanced>[01]) frame=(?P<frame>-?[0-9]+) "
    r"bones=(?P<bones>[0-9]+) world_sha256=(?P<world_sha256>[^ ]+) bone_sha256=(?P<bone_sha256>[^ ]+) "
    r"pose_sha256=(?P<pose_sha256>[^ ]+) vertex_sha256=(?P<vertex_sha256>[^ ]+)")
WORLD_CELLS = ("frame", "world_sha256", "bone_sha256", "pose_sha256", "vertex_sha256")
VIEWPORT = re.compile(r"^\[VIEWPORT\] window op (?P<index>[0-9]+) .*"
                      r"conclusion_batch_sha256=(?P<batch_sha256>[^ ]+) ")
UPLOAD_CELLS = ("upload_frame", "upload", "batch_sha256")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+$")
EDIT_VERSION = re.compile(r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:(?P<edit>\d+)/")
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789
READ_FRAME = 5
READ_ARMS = ("the script face", "the operator entry")
EDIT_ARM = "a real edit"

BAKE_FIXTURE_MODEL = "assets/fixtures/chain-hang.pmx"
BAKE_FIXTURE_MOTION = "assets/fixtures/chain-hang.vmd"
BAKE_PROFILE = "profiles/stable.json"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def write_probe_script(lines):
    """探针的脚本落在本模块自己的临时目录里（票 07：--script 只收文件，不收行内源码）。"""
    os.makedirs(TMP, exist_ok=True)
    source = "import mmdm\n" + "".join(line + "\n" for line in lines)
    path = os.path.join(TMP, "probe-%s.py" % hashlib.sha256(source.encode("utf-8")).hexdigest()[:16])
    if not os.path.isfile(path):
        scratch = path + ".%d.part" % os.getpid()
        with open(scratch, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source)
        os.replace(scratch, path)
    return path


def differs(before, after, cells):
    problems = []
    for cell in cells:
        was = before.get(cell)
        now = after.get(cell)
        if was != now:
            problems.append("%s: %s was %r and is now %r" % ("one cell moved", cell, was, now))
    return problems


def kept_problems(label, standing, after, cells):
    problems = differs(standing, after, cells)
    if not problems:
        return []
    return ["%s: the frame the world stands on and its own reading are supposed to stay put over a"
            " command that changed nothing, but %s" % (label, "; ".join(problems))]


def edit_version_of(identity):
    match = EDIT_VERSION.match(str(identity or ""))
    return int(match.group("edit")) if match else None


def read_kept_problems(label, before, after):
    was = edit_version_of(before)
    now = edit_version_of(after)
    if was is None or now is None:
        return ["%s: the identity this read is judged on carries no edit version (%r -> %r)"
                % (label, before, after)]
    if now == was:
        return []
    return ["%s: naming a digest moved the identity's edit version from %d to %d (%r -> %r): the edit version"
            " is bumped by a WRITE, and a request that only names a digest writes nothing - with this cell"
            " moving, the frame cache and the upload de-duplication would call the same bytes another batch"
            " only because somebody read a digest in between"
            % (label, was, now, before, after)]


def edit_moved_problems(label, before, after):
    was = edit_version_of(before)
    now = edit_version_of(after)
    if was is None or now is None:
        return ["%s: the identity this edit is judged on carries no edit version (%r -> %r)"
                % (label, before, after)]
    if now > was:
        return []
    return ["%s: the edit changed the edit data and the identity's edit version stayed at %d (it was %d)"
            " (%r -> %r): the cell that says WHICH edit data these bytes belong to did not move, so the frame"
            " cache and the upload de-duplication would keep answering with the bytes of the old batch"
            % (label, now, was, before, after)]


def delta_of(before, after):
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0)}
    return delta


def replay_of(delta):
    if not isinstance(delta, dict) or not isinstance(delta.get(REPLAY_PHASE), dict):
        return None
    calls = delta[REPLAY_PHASE].get(CALLS_KEY)
    return calls if isinstance(calls, int) and not isinstance(calls, bool) else None


def cursor_problems(label, before, after):
    problems = []
    if after.get(CURSOR_CELL) != after.get("target"):
        problems.append("%s: the cursor was supposed to stand on frame %r and the answer says %r"
                        % (label, after.get("target"), after.get(CURSOR_CELL)))
    if after.get(WORLD_CELL) != before.get(WORLD_CELL):
        problems.append("%s: moving the cursor moved the world too: %s was %r and is now %r (%s)"
                        % (label, WORLD_CELL, before.get(WORLD_CELL), after.get(WORLD_CELL),
                           json.dumps(after.get("delta"))))
    if after.get("replay") != 0:
        problems.append("%s: moving the cursor left the evaluator replaying %r time(s) (%s) - in export"
                        " preview a command that only moves the cursor does not run the world"
                        % (label, after.get("replay"), json.dumps(after.get("delta"))))
    return problems


def named_run_problems(label, after):
    problems = []
    replay = after.get("replay")
    already_there = after.get("world_before") == after.get(CURSOR_CELL)
    if not isinstance(replay, int) or (replay != 0 if already_there else replay <= 0):
        problems.append("%s: naming it answered for frame %r while the world stood on frame %r and"
                        " %s replayed %r time(s) of %s: naming is what runs the world to the frame the"
                        " cursor stands on, and only when it is not there yet (state=%s)"
                        % (label, after.get(CURSOR_CELL), after.get("world_before"),
                           "it" if already_there else "it should have", replay, REPLAY_PHASE,
                           json.dumps(after.get("state"))))
    if after.get(WORLD_CELL) != after.get(CURSOR_CELL):
        problems.append("%s: after the named read the cursor stands on frame %r while the world stands"
                        " on frame %r: the named read is supposed to have run it there"
                        % (label, after.get(CURSOR_CELL), after.get(WORLD_CELL)))
    if after.get("upload_frame") != after.get(CURSOR_CELL):
        problems.append("%s: the named read answered upload_frame=%r while the cursor stands on frame"
                        " %r" % (label, after.get("upload_frame"), after.get(CURSOR_CELL)))
    return problems


def bake_problems(label, report):
    problems = []
    if report.get("returncode") != 0:
        problems.append("%s: the command line bake did not conclude (rc=%r): %s"
                        % (label, report.get("returncode"), fold(report.get("text"))))
        return problems
    timeline = report.get("timeline") or {}
    physics = report.get("physics") or {}
    start = timeline.get("start")
    end = timeline.get("end")
    frames = timeline.get("frames")
    if not isinstance(start, int) or not isinstance(end, int) or not isinstance(frames, int):
        problems.append("%s: the manifest carries no frame range (%r)"
                        % (label, json.dumps(timeline)))
    elif frames != end - start + 1:
        problems.append("%s: the manifest says frames %s..%s (%r frame(s), the range is %r) - the bake"
                        " is supposed to run every frame of the range it was asked for"
                        % (label, start, end, frames, end - start + 1))
    if not physics.get("profile_name") or not isinstance(physics.get("substeps"), int):
        problems.append("%s: the manifest carries no physics block of its own (%r): the bake brings its"
                        " own world, it does not borrow anybody's" % (label, json.dumps(physics)))
    elif physics.get("start_frame") != start:
        problems.append("%s: the world is seeded at frame %r while the bake starts at %r"
                        % (label, physics.get("start_frame"), start))
    outputs = report.get("outputs") or []
    product = outputs[0] if outputs else {}
    written = report.get("product_sha256")
    if not product.get("sha256"):
        problems.append("%s: the manifest names no product (%r)" % (label, json.dumps(outputs)))
    elif written != product.get("sha256"):
        problems.append("%s: the product on disk has sha256 %r while the manifest says %r"
                        % (label, written, product.get("sha256")))
    printed = report.get("printed_sha256")
    if printed and printed != product.get("sha256"):
        problems.append("%s: the run printed product sha256 %r while the manifest says %r"
                        % (label, printed, product.get("sha256")))
    return problems


class InExportPreviewNothingReplaysUnlessSomeoneNamesItTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t107-replay")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % cls.motion)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.run_script("mmdm.invoke_operator('select_bone', index=0)['data']")

        cls.quiet = [cls.bracket("mmdm.invoke_operator('set_frame', frame=%d)['data']" % CURSOR_WALK[0]),
                     cls.bracket("mmdm.invoke_operator('select_bone', index=2)['data']")]
        cls.named_before = cls.named_cells()
        cls.between = cls.run_script("mmdm.invoke_operator('select_bone', index=2)['data']")
        cls.named_after = cls.named_cells()

        cls.walk = []
        for target in CURSOR_WALK:
            before = cls.snapshot()
            cursor = cls.bracket("mmdm.invoke_operator('set_frame', frame=%d)['data']" % target)
            cursor["target"] = target
            cursor["before"] = before
            named = cls.bracket("mmdm.invoke_operator('%s')['data']" % APPEARANCE_COMMAND)
            named["target"] = target
            named["cells"] = cls.named_cells()
            named["upload_frame"] = (named["cells"] or {}).get("upload_frame")
            named["world_before"] = cursor["world"]
            cls.walk.append((cursor, named))

        cls.out_of_range_before = cls.snapshot()
        cls.out_of_range = cls.bracket("mmdm.invoke_operator('set_frame', frame=%d)['data']" % OUT_OF_RANGE_FRAME)
        cls.out_of_range_after = cls.snapshot()

        cls.settled = cls.bracket("mmdm.invoke_operator('%s')['data']" % APPEARANCE_COMMAND)

        cls.probe = cls.run_probe()

        cls.bake = cls.run_bake()

        cls.readings = {}
        cls.run_script("mmdm.invoke_operator('select_bone', index=0)['data']")
        cls.bracket("mmdm.invoke_operator('set_frame', frame=%d)['data']" % READ_FRAME)
        command_arm = cls.readings[READ_ARMS[0]] = {}
        command_arm["before_identity"] = cls.identity_text()
        command_arm["before_digest"] = cls.named_digest("DIGEST")
        command_arm["after_identity"] = cls.identity_text()
        command_arm["after_digest"] = cls.named_digest("DIGEST")
        operator_arm = cls.readings[READ_ARMS[1]] = {}
        operator_arm["before_identity"] = cls.identity_text()
        operator_arm["answer"] = cls.ask({"op": "run_operator", "context": "invoke",
                                          "operator": "content_digest",
                                          "params": {"scope": "edit_data"}})
        operator_arm["after_identity"] = cls.identity_text()
        edit_arm = cls.readings[EDIT_ARM] = {}
        edit_arm["before_identity"] = cls.identity_text()
        edit_arm["before_digest"] = cls.named_digest("DIGEST")
        edit_arm["edit"] = cls.run_script("mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']"
                                          % (EDIT_COMPONENT, EDIT_VALUE))
        edit_arm["after_identity"] = cls.identity_text()
        edit_arm["after_digest"] = cls.named_digest("DIGEST")
        for label, arm in sorted(cls.readings.items()):
            print("[T107] %s: identity %s -> %s" % (label, arm["before_identity"], arm["after_identity"]))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_script(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def phases(cls):
        block = cls.ask({"op": PHASES_OP}).get(PHASES_OP)
        return block if isinstance(block, dict) else {}

    @classmethod
    def snapshot(cls):
        answer = cls.run_script("mmdm.invoke_operator('state')['data']")
        state = answer.get("state") or {}
        return {"state": state, CURSOR_CELL: state.get(CURSOR_CELL),
                WORLD_CELL: state.get(WORLD_CELL)}

    @classmethod
    def bracket(cls, code):
        before = cls.phases()
        answer = cls.run_script(code)
        after = cls.phases()
        state = answer.get("state") or {}
        delta = delta_of(before, after)
        record = {"code": code, "answer": answer, "delta": delta, "state": state,
                  CURSOR_CELL: state.get(CURSOR_CELL), WORLD_CELL: state.get(WORLD_CELL),
                  "cursor": state.get(CURSOR_CELL), "world": state.get(WORLD_CELL),
                  "replay": replay_of(delta), "upload_frame": None,
                  "duration_ms": answer.get("duration_ms")}
        print("[T107] bracket %-34s ok=%-5s cursor=%-5s world=%-5s duration_ms=%-6s replay=%-4s %s"
              % (code, answer.get("ok"), record["cursor"], record["world"],
                 record["duration_ms"], record["replay"], json.dumps(delta)))
        return record

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker + " "):
                return json.loads(line[len(marker) + 1:])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    @classmethod
    def identity_text(cls):
        answer = cls.run_script("import json\nprint('IDENTITY',"
                                " json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))")
        return str(cls.printed(answer, "IDENTITY").get("upload_identity") or "")

    @classmethod
    def named_digest(cls, mark):
        answer = cls.run_script("import json\nprint(%r,"
                                " json.dumps(mmdm.invoke_operator('digest', scope='edit_data', frame='None', start_frame='None', preview='None')['data'],"
                                " sort_keys=True))" % mark)
        return str(cls.printed(answer, mark).get("digest_value") or "")

    @classmethod
    def named_cells(cls):
        answer = cls.run_script("import json\nprint('NAMED', json.dumps(mmdm.invoke_operator('%s')['data'],"
                                " sort_keys=True))" % APPEARANCE_COMMAND)
        for line in (answer.get("text") or "").splitlines():
            if line.startswith("NAMED "):
                cells = json.loads(line[6:])
                return {name: cells.get(name) for name in APPEARANCE_CELLS}
        raise AssertionError("the named request printed no answer: %s" % fold(json.dumps(answer)))

    @classmethod
    def run_probe(cls):
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        ops = ["mmdm.invoke_operator('open_model', path=%r)" % cls.model,
               "mmdm.invoke_operator('open_motion', path=%r)" % cls.motion,
               PROBE_FRAME_CALL]
        ops += [line for _label, line in PROBE_ORDINARY_CALLS]
        argv = [environment.exe, "window_probe", "--profile", "stable",
                "--script", write_probe_script(ops)]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
        steps, physics = {}, {}
        for line in (proc.stdout or "").splitlines():
            stepped = STEP.match(line.strip())
            if stepped is not None:
                steps[int(stepped.group("index"))] = stepped.groupdict()
            batch = VIEWPORT.match(line.strip())
            if batch is not None:
                steps.setdefault(int(batch.group("index")), {})["batch_sha256"] = batch.group("batch_sha256")
            physical = PHYSICS.match(line.strip())
            if physical is not None:
                physics[int(physical.group("index"))] = physical.groupdict()
        report = {"ops": ops, "returncode": proc.returncode, "text": proc.stdout + proc.stderr,
                  "steps": steps, "physics": physics}
        print("[T107] probe rc=%r ops=%s" % (proc.returncode, json.dumps(ops)))
        for index in sorted(set(steps) | set(physics)):
            print("[T107]   op %d %s" % (index, (steps.get(index) or {}).get("op")))
            print("[T107]     step   %s"
                  % json.dumps({name: (steps.get(index) or {}).get(name)
                                for name in UPLOAD_CELLS}))
            print("[T107]     world  %s"
                  % json.dumps({name: (physics.get(index) or {}).get(name) for name in WORLD_CELLS}))
        return report

    @classmethod
    def run_bake(cls):
        output = os.path.join(TMP, "bake")
        os.makedirs(output, exist_ok=True)
        argv = [os.path.join(ROOT, "build", "mmdm.exe"), "bake",
                "--model", BAKE_FIXTURE_MODEL, "--motion", BAKE_FIXTURE_MOTION,
                "--profile", BAKE_PROFILE, "--output-dir", output]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
        report = {"argv": argv, "returncode": proc.returncode, "text": proc.stdout + proc.stderr}
        printed = re.search(r"sha256 ([0-9a-f]{64})", proc.stdout or "")
        if printed is not None:
            report["printed_sha256"] = printed.group(1)
        manifest_path = os.path.join(output, "manifest.json")
        print("[T107] bake rc=%r output=%s" % (proc.returncode, output))
        for line in (proc.stdout or "").splitlines():
            if line.startswith("[OK] bake") or line.startswith("[FAIL] bake"):
                print("[T107]   %s" % line.strip())
        if not os.path.isfile(manifest_path):
            report["timeline"], report["physics"], report["outputs"] = {}, {}, []
            return report
        with open(manifest_path, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        report["timeline"] = manifest.get("timeline") or {}
        report["physics"] = manifest.get("physics") or {}
        report["outputs"] = manifest.get("outputs") or []
        print("[T107]   manifest timeline=%s physics=%s"
              % (json.dumps(report["timeline"]),
                 json.dumps({name: report["physics"].get(name)
                             for name in ("profile_name", "substeps", "start_frame")})))
        for product in report["outputs"]:
            written = os.path.join(output, os.path.basename(product.get("path") or ""))
            if os.path.isfile(written):
                report["product_sha256"] = hashing.sha256_file(written)
            print("[T107]   product %s bytes=%r sha256=%s on-disk=%s"
                  % (product.get("path"), product.get("bytes"), product.get("sha256"),
                     report.get("product_sha256")))
        return report


    def test_naming_a_digest_does_not_move_the_identity_cell(self):
        problems = []
        for label in READ_ARMS:
            arm = self.readings[label]
            problems += read_kept_problems("naming a digest through %s" % label,
                                           arm["before_identity"], arm["after_identity"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_named_digest_of_the_same_bytes_is_bit_for_bit_the_same(self):
        arm = self.readings[READ_ARMS[0]]
        print("[T107] the two named digests around a read: %s -> %s"
              % (arm["before_digest"], arm["after_digest"]))
        for value in (arm["before_digest"], arm["after_digest"]):
            self.assertRegex(value, HEX64, "a named digest is not a sha256: %r" % (value,))
        self.assertEqual(arm["before_digest"], arm["after_digest"],
                         "reading a digest changed the digest of the same bytes: the two named requests"
                         " answered %r and %r" % (arm["before_digest"], arm["after_digest"]))
        answer = self.readings[READ_ARMS[1]]["answer"]
        self.assertTrue(answer.get("ok"),
                        "the operator entry did not run: %s" % fold(json.dumps(answer)))

    def test_a_real_edit_moves_the_identity_cell(self):
        arm = self.readings[EDIT_ARM]
        print("[T107] the edit: named digest %s -> %s" % (arm["before_digest"], arm["after_digest"]))
        self.assertTrue((arm["edit"] or {}).get("ok"),
                        "the edit did not run: %s" % fold(json.dumps(arm["edit"])))
        problems = edit_moved_problems("a real edit", arm["before_identity"], arm["after_identity"])
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(arm["before_digest"], arm["after_digest"],
                            "that edit was supposed to change a value, yet the two named digests are the"
                            " same (%s): the control above would spin on nothing" % arm["after_digest"])

    def test_that_identity_cell_criterion_goes_red_in_both_directions(self):
        read_arm = self.readings[READ_ARMS[0]]
        control = read_kept_problems("the read", read_arm["before_identity"], read_arm["after_identity"])
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        edit_arm = self.readings[EDIT_ARM]
        control = edit_moved_problems("the edit", edit_arm["before_identity"], edit_arm["after_identity"])
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        version = edit_version_of(read_arm["before_identity"])
        self.assertIsNotNone(version, "the identity carries no edit version to build the counter-evidence with:"
                                      " %r" % read_arm["before_identity"])
        moved = str(read_arm["before_identity"]).replace("edit:%d" % version, "edit:%d" % (version + 1), 1)
        problems = read_kept_problems("a read that bumped it", read_arm["before_identity"], moved)
        self.assertTrue(problems, "a read request that moved the edit version is still judged as fine =>"
                                  " this criterion spins on nothing")
        self.assertIn("edit version", "\n".join(problems))
        problems = edit_moved_problems("an edit that did not move it", edit_arm["before_identity"],
                                       edit_arm["before_identity"])
        self.assertTrue(problems, "an edit that left the edit version alone is still judged as fine =>"
                                  " this criterion spins on nothing")
        self.assertIn("edit version", "\n".join(problems))

    def test_moving_the_cursor_does_not_run_the_world(self):
        print("[T107] the premise: %s, %s cpu(s), offscreen window, the real fixtures (%s / %s)"
              % (platform.platform(), os.cpu_count(), os.path.basename(self.model),
                 os.path.basename(self.motion)))
        problems = []
        for index, target in enumerate(CURSOR_WALK):
            cursor, _named = self.walk[index]
            problems += cursor_problems("moving the cursor to frame %d" % target, cursor["before"],
                                        cursor)
        self.assertEqual(problems, [], "\n".join(problems))
        far = self.walk[1][0]
        print("[T107] the far cursor move: cursor=%r world=%r replay=%r (was world=%r)"
              % (far["cursor"], far["world"], far["replay"],
                 (far["before"].get("state") or {}).get(WORLD_CELL)))
        self.assertNotEqual(far["world"], far["cursor"],
                            "the far cursor move ended with the world already standing on the cursor"
                            " frame: the world must not be run by the move itself")

    def test_naming_it_runs_the_world_to_the_frame_the_cursor_stands_on(self):
        problems = []
        for index, target in enumerate(CURSOR_WALK):
            _cursor, named = self.walk[index]
            problems += named_run_problems("naming the appearance at frame %d" % target, named)
            self.assertRegex(str((named["cells"] or {}).get("upload_identity")), BATCH_IDENTITY,
                             "the named read at frame %d answered no identity for the batch: %s"
                             % (target, json.dumps(named["cells"])))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.settled["replay"], 0,
                         "a named read with the world already on that frame replayed %r time(s): %s"
                         % (self.settled["replay"], json.dumps(self.settled["delta"])))

    def test_a_cursor_move_out_of_range_is_still_refused(self):
        answer = self.out_of_range["answer"]
        print("[T107] set_frame(%d): ok=%r refused=%r cursor=%r world=%r"
              % (OUT_OF_RANGE_FRAME, answer.get("ok"), answer.get("refused"),
                 (self.out_of_range_after.get("state") or {}).get(CURSOR_CELL),
                 (self.out_of_range_after.get("state") or {}).get(WORLD_CELL)))
        self.assertFalse(answer.get("ok"), "an out-of-range cursor move was not refused: %s"
                         % fold(json.dumps(answer)))
        said = str(answer.get("text") or "") + str(answer.get("traceback") or "")
        self.assertIn("not in [start, end]", said,
                      "the refusal does not name the range it judged: %s" % fold(json.dumps(answer)))
        self.assertTrue(answer.get("refused"), "the refusal is not marked as a refusal: %s"
                        % fold(json.dumps(answer)))
        before = self.out_of_range_before.get("state") or {}
        after = self.out_of_range_after.get("state") or {}
        self.assertEqual(after.get(CURSOR_CELL), before.get(CURSOR_CELL),
                         "the refused move still moved the cursor: %r -> %r"
                         % (before.get(CURSOR_CELL), after.get(CURSOR_CELL)))
        self.assertEqual(after.get(WORLD_CELL), before.get(WORLD_CELL),
                         "the refused move still moved the world: %r -> %r"
                         % (before.get(WORLD_CELL), after.get(WORLD_CELL)))
        self.assertEqual(self.out_of_range["replay"], 0,
                         "the refused move ran the world: %s" % json.dumps(self.out_of_range["delta"]))

    def test_a_command_that_changed_nothing_leaves_the_replay_phase_alone(self):
        problems = []
        for bracket in self.quiet:
            if bracket["replay"] != 0:
                problems.append("the command %r left the evaluator replaying %r time(s) (%s) - in"
                                " export preview nothing replays unless a request names it"
                                % (bracket["code"], bracket["replay"], json.dumps(bracket["delta"])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_named_reading_is_bit_for_bit_the_same_across_a_command_that_changed_nothing(self):
        print("[T107] the named reading before the command: %s" % json.dumps(self.named_before))
        print("[T107] the named reading after the command:  %s" % json.dumps(self.named_after))
        problems = kept_problems("the named reading", self.named_before, self.named_after,
                                 APPEARANCE_CELLS)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(int(self.named_after.get("upload_frame")), CURSOR_WALK[0],
                         "the named read answered another frame than the one the cursor stands on:"
                         " %s" % json.dumps(self.named_after))
        self.assertGreater(int(self.named_after.get("upload_vertices") or 0), 0,
                           "the named read answered a batch with no vertex in it: %s"
                           % json.dumps(self.named_after))
        self.assertGreater(int(self.named_after.get("upload_indices") or 0), 0,
                           "the named read answered a batch with no index in it: %s"
                           % json.dumps(self.named_after))

    def test_the_window_keeps_the_frame_and_its_reading_over_two_commands_that_changed_nothing(self):
        report = self.probe
        self.assertEqual(report["returncode"], 0,
                         "the window probe did not conclude: %s" % fold(report["text"]))
        standing = report["physics"].get(2) or {}
        self.assertEqual(int((report["steps"].get(2) or {}).get("upload_frame", -1)), 5,
                         "the op that stood on frame 5 did not upload that frame: %s"
                         % json.dumps(report["steps"].get(2)))
        problems = []
        for index, (op, _line) in ((3, PROBE_ORDINARY_CALLS[0]), (4, PROBE_ORDINARY_CALLS[1])):
            step = report["steps"].get(index) or {}
            world = report["physics"].get(index) or {}
            problems += kept_problems("the window op %r" % op, standing, world, WORLD_CELLS)
            problems += kept_problems("the window op %r" % op, report["steps"].get(2) or {}, step,
                                      UPLOAD_CELLS)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_batch_that_moved_over_a_command_that_changed_nothing_turns_that_criterion_red(self):
        standing = dict(self.probe["steps"].get(2) or {})
        control = kept_problems("the control arm", standing, dict(standing), UPLOAD_CELLS)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        moved = dict(standing)
        moved["batch_sha256"] = "0" * 64
        problems = kept_problems("a batch that moved", standing, moved, UPLOAD_CELLS)
        self.assertTrue(problems, "a batch of bytes that changed under a command that changed nothing"
                                  " is still judged as fine => that criterion spins on nothing")
        self.assertIn("batch_sha256", "\n".join(problems))

    def test_the_delivery_path_still_bakes_the_whole_range_with_its_own_world(self):
        problems = bake_problems("the command line bake", self.bake)
        self.assertEqual(problems, [], "\n".join(problems))
        for product in self.bake.get("outputs") or []:
            self.assertTrue(product.get("bytes") or 0,
                            "the bake wrote an empty product: %s" % json.dumps(product))

    def test_moving_the_cursor_and_watching_the_world_move_turns_that_criterion_red(self):
        cursor, _named = self.walk[1]
        control = cursor_problems("moving the cursor to frame %d" % FAR_FRAME, cursor["before"], cursor)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        moved = dict(cursor)
        moved["delta"] = {REPLAY_PHASE: {CALLS_KEY: 2}}
        moved[WORLD_CELL] = FAR_FRAME
        problems = cursor_problems("moving the cursor to frame %d" % FAR_FRAME, cursor["before"], moved)
        self.assertTrue(problems, "a cursor move that ran the world and answered the world's frame is"
                                  " still judged as fine => this criterion spins on nothing")
        self.assertIn(WORLD_CELL, "\n".join(problems))
        self.assertIn("replay", "\n".join(problems))

    def test_a_cursor_move_that_answers_the_worlds_frame_turns_the_named_criterion_red(self):
        _cursor, named = self.walk[1]
        merged = dict(named)
        merged.update(named.get("cells") or {})
        control = named_run_problems("naming the appearance at frame %d" % FAR_FRAME, merged)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        stale = dict(merged)
        stale["replay"] = 0
        stale[WORLD_CELL] = CURSOR_WALK[1] - 1
        problems = named_run_problems("naming the appearance at frame %d" % FAR_FRAME, stale)
        self.assertTrue(problems, "a named read that ran nothing and answered another world frame is"
                                  " still judged as fine => that criterion spins on nothing")
        self.assertIn("replay", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
