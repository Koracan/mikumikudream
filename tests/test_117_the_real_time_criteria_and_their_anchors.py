#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

import json
import os
import re
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from ground_truth import require_lamb, require_miku      # noqa: E402
from test_13_gui_shell import gui_environment, text_of   # noqa: E402
from test_92_control_port import Port                    # noqa: E402

import tmp_root                                          # noqa: E402

TMP = tmp_root.tmp_dir("t117-criteria-and-anchors")

EXPORT = "export"
REAL_TIME = "real-time"
# 常驻循环只有真窗口才有（离屏是空壳）
DISPLAY_PLATFORM = "windows"

RESIDENT_PHASE = "real_time_world_advance"

STAND_FRAME = 6
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PENDULUM_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CURSOR_MOVE = 2
IDLE_BEATS = 27

HEX64 = re.compile(r"^[0-9a-f]{64}$")
EVIDENCE_CELLS = ("edit_digest", "product_bytes", "product_sha256")
EXPORT_STATE_CELLS = EVIDENCE_CELLS + ("appearance_in_the_export_state", "appearance_frame_in_the_export_state")

ARM_MARK = "T117-ARM "
NAMED_MARK = "T117-NAMED "

ARM_SCRIPT = "\n".join([
    "import json",
    "import mmdm",
    "",
    "def named(name, **params):",
    "    return mmdm.invoke_operator(name, **params)['data']",
    "",
    "def line(tag, payload):",
    "    print(" + repr(ARM_MARK) + " + tag + ' ' + json.dumps(payload, sort_keys=True))",
    "",
    "named('select_bone', index=0)",
    "named('set_frame', frame=%d)" % STAND_FRAME,
    "opened = named('state')",
    "named('edit_pose', component='py', value=1.0)",
    "own = named('appearance')",
    "own_state = named('state')",
    "switch = mmdm.invoke_operator('set_preview', name='export')",
    "after = named('state')",
    "exported = named('appearance')",
    "evidence = named('evidence')",
    "digest = named('digest', scope='edit_data', frame='None', start_frame='None', preview='None')",
    "line('opened', {'preview': opened.get('preview'), 'frame': opened.get('frame'),",
    "                'world_frame': opened.get('world_frame')})",
    "line('own-copy', {'preview': own_state.get('preview'), 'appearance': own.get('upload_batch_sha256'),",
    "                  'frame': own.get('upload_frame')})",
    "line('switch', {'ok': switch.get('ok'), 'preview_before': own_state.get('preview'),",
    "                'preview_after': after.get('preview')})",
    "line('exported', {'preview': evidence.get('preview'), 'appearance': exported.get('upload_batch_sha256'),"
    "                  'frame': exported.get('upload_frame'), 'edit_digest': digest.get('digest_value'),",
    "                  'product_bytes': evidence.get('product_bytes'),",
    "                  'product_sha256': evidence.get('product_sha256')})",
])


PRODUCT_FILES = (
    "src/eval/vmd_draft.h",
    "src/eval/vmd_draft.cpp",
    "src/session/edit_seam.h",
    "src/session/edit_seam.cpp",
    "src/bake/bake_operator.cpp",
    "src/export/abc_file.h",
    "src/export/abc_file.cpp",
    "src/export/export_abc_operator.cpp",
    "src/export/abc_selftest_operator.cpp",
)

PRODUCT_BODIES = (
    ("src/session/timeline_edit.cpp",
     "bool TimelineSession::write_motion_bytes(",
     "ProjectEvidence TimelineSession::project_evidence() const {",
     "把这一份会话的动作物化成算子吃的那批字节"),
    # 起点与终点取的是同一份文件里相邻的两个函数，取出的文本与拆分前逐字相同
    ("src/session/app_session_load.cpp",
     "AppOutcome AppSession::do_export_baked_vmd(",
     "std::string AppSession::suggested_export_name() const {",
     "导出那条命令：把物化出来的动作交给算子，再把产物装上盘"),
)

# 读源码前先切掉 // 之后的部分，只认这些英文名字
MODE_TOKENS = ("kPreviewExport", "kPreviewRealTime", "preview", "WorldStartPoint",
               "world_start", "world_policy", "starts_over")


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def code_lines(text):
    out = []
    for line in text.split("\n"):
        cut = line.find("//")
        if cut >= 0:
            line = line[:cut]
        out.append(line)
    return out


def source_pairs(rels):
    pairs = []
    for rel in rels:
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace", newline="") as handle:
            pairs.append((rel, handle.read()))
    return pairs


def body_between(text, rel, start_anchor, end_anchor):
    start = text.find(start_anchor)
    end = text.find(end_anchor)
    if start < 0 or end <= start:
        raise AssertionError("cannot find the product-path passage %r .. %r in %s (this criterion has come"
                             " adrift from the code: the passage moved or was renamed)"
                             % (start_anchor, end_anchor, rel))
    return text[start:end]


def product_path_pairs():
    pairs = list(source_pairs(PRODUCT_FILES))
    for rel, start_anchor, end_anchor, _why in PRODUCT_BODIES:
        text = dict(source_pairs((rel,))).get(rel)
        if text is None:
            continue
        pairs.append((rel + " [" + start_anchor + " ... ]", body_between(text, rel, start_anchor, end_anchor)))
    return pairs


def offenders_of(lines, tokens):
    found = []
    for index, line in enumerate(lines, start=1):
        for token in tokens:
            if token in line:
                found.append((index, token, line.strip()[:120]))
    return found


def mode_read_offenders(pairs):
    found = []
    for rel, text in pairs:
        for index, token, excerpt in offenders_of(code_lines(text), MODE_TOKENS):
            found.append("%s:%d reads the mode cell (it names %r): %s" % (rel, index, token, excerpt))
    return found


def patch_after(pairs, victim, anchor, injected):
    out = []
    for rel, text in pairs:
        if not rel.startswith(victim) or anchor not in text:
            out.append((rel, text))
            continue
        out.append((rel, text.replace(anchor, anchor + "\n" + injected, 1)))
    return out



def viewport_of(widgets):
    block = widgets.get("viewport")
    return block if isinstance(block, dict) else {}


def identity_of(widgets):
    return str(viewport_of(widgets).get("identity") or "")


def viewport_frame_of(widgets):
    return viewport_of(widgets).get("frame")


def handovers_of(widgets):
    value = widgets.get("handovers")
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else -1


def phase_delta(before, after):
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {
            "calls": int(now.get("calls") or 0) - int(was.get("calls") or 0),
            "ms": round(float(now.get("ms") or 0.0) - float(was.get("ms") or 0.0), 6),
        }
    return delta


def cell(delta, name):
    reading = delta.get(name)
    return reading if isinstance(reading, dict) else {"calls": 0, "ms": 0.0}


def beats_of(delta):
    return int(cell(delta, RESIDENT_PHASE).get("calls") or 0)


def reading_of(state, widgets, appearance, delta):
    return {
        "preview": state.get("preview"),
        "frame": state.get("frame"),
        "world_frame": state.get("world_frame"),
        "viewport_frame": viewport_frame_of(widgets),
        "viewport_identity": identity_of(widgets),
        "appearance": str(appearance.get("upload_batch_sha256") or ""),
        "appearance_frame": appearance.get("upload_frame"),
        "handovers": handovers_of(widgets),
        "beats": beats_of(delta),
        "beats_ms": cell(delta, RESIDENT_PHASE).get("ms"),
    }


def describe(reading):
    return json.dumps({name: reading.get(name) for name in
                       ("preview", "frame", "world_frame", "appearance", "handovers", "beats")}, sort_keys=True)



def running_problems(label, before, after):
    problems = []
    if int(after.get("beats") or 0) <= 0:
        problems.append("%s: the resident advancement (%s) recorded not one beat (%r): the real-time preview is"
                        " not running" % (label, RESIDENT_PHASE, after.get("beats")))
    if not after.get("appearance") or after.get("appearance") == before.get("appearance"):
        problems.append("%s: the batch of bytes the viewport would upload is the same one (%s) although the world"
                        " kept running: the named appearance did not move"
                        % (label, str(before.get("appearance"))[:12] or "(none)"))
    if int(after.get("handovers") or 0) <= int(before.get("handovers") or 0):
        problems.append("%s: the hand-over count did not move (%s -> %s): the window was never handed the world"
                        " this beat produced" % (label, before.get("handovers"), after.get("handovers")))
    if after.get("frame") != before.get("frame"):
        problems.append("%s: the cursor moved (%r -> %r) while nobody operated it: the world running must not"
                        " push the cursor" % (label, before.get("frame"), after.get("frame")))
    if after.get("viewport_frame") != before.get("viewport_frame"):
        problems.append("%s: the viewport's own frame moved (%r -> %r) while nobody operated it"
                        % (label, before.get("viewport_frame"), after.get("viewport_frame")))
    if after.get("world_frame") != before.get("world_frame"):
        problems.append("%s: the world frame moved (%r -> %r): one beat is one frame's worth of physics ON the"
                        " frame the world already stands on, it does not walk the world away"
                        % (label, before.get("world_frame"), after.get("world_frame")))
    if after.get("world_frame") != after.get("frame"):
        problems.append("%s: the cursor stands on frame %r while the world stands on frame %r: in the real-time"
                        " preview the world keeps going ON the frame the cursor stands on"
                        % (label, after.get("frame"), after.get("world_frame")))
    if after.get("beats_ms") is not None and float(after.get("beats_ms") or 0.0) <= 0.0:
        problems.append("%s: %s recorded %r milliseconds over %s beat(s): the milliseconds cell does not move"
                        % (label, RESIDENT_PHASE, after.get("beats_ms"), after.get("beats")))
    return problems


def relation_problems(label, reading, wanted_frame, relation, wanted_world=None):
    problems = []
    if reading.get("frame") != wanted_frame:
        problems.append("%s: the cursor should stand on frame %s and the state says %r"
                        % (label, wanted_frame, reading.get("frame")))
    world = reading.get("world_frame")
    if relation == "on-the-cursor":
        if world != reading.get("frame"):
            problems.append("%s: the cursor stands on frame %r while the world stands on frame %r - in the"
                            " real-time preview the world keeps going ON the frame the cursor stands on"
                            % (label, reading.get("frame"), world))
    elif relation == "may-differ":
        if world == reading.get("frame"):
            problems.append("%s: the world frame reads %r, the same number as the cursor (%r) - moving the cursor"
                            " alone must not carry the world along, and the two cells are reported separately"
                            % (label, world, reading.get("frame")))
    else:
        raise ValueError("unknown relation %r" % (relation,))
    if wanted_world is not None and world != wanted_world:
        problems.append("%s: the world frame reads %r while it stood on %r before the cursor moved: moving the"
                        " cursor does not run the world" % (label, world, wanted_world))
    return problems


def product_identity_problems(label, arm_a, arm_b):
    problems = []
    if arm_a.get("preview_before") != REAL_TIME or arm_b.get("preview_before") != EXPORT:
        problems.append("%s: the two arms are not the two copies this criterion compares (before the switch they"
                        " read %r and %r)" % (label, arm_a.get("preview_before"), arm_b.get("preview_before")))
    for name, arm in (("the arm opened in the real-time preview", arm_a),
                      ("the arm opened in the export preview", arm_b)):
        if arm.get("preview_after") != EXPORT:
            problems.append("%s: %s does not read the export preview after the switch (%r): the evidence below"
                            " would not be the one named in the export state"
                            % (label, name, arm.get("preview_after")))
        if not HEX64.match(str(arm.get("edit_digest") or "")):
            problems.append("%s: %s reports no edit-data digest (%r)" % (label, name, arm.get("edit_digest")))
        if not HEX64.match(str(arm.get("product_sha256") or "")):
            problems.append("%s: %s reports no product sha256 (%r)" % (label, name, arm.get("product_sha256")))
        if int(arm.get("product_bytes") or 0) <= 0:
            problems.append("%s: %s reports %r bytes of product" % (label, name, arm.get("product_bytes")))
        if not HEX64.match(str(arm.get("appearance_in_the_export_state") or "")):
            problems.append("%s: %s reports no appearance identity in the export state (%r)"
                            % (label, name, arm.get("appearance_in_the_export_state")))
        if arm.get("appearance_frame_in_the_export_state") != STAND_FRAME:
            problems.append("%s: %s names the appearance for frame %r while the session stands on frame %s"
                            % (label, name, arm.get("appearance_frame_in_the_export_state"), STAND_FRAME))
    for cell_name in EXPORT_STATE_CELLS:
        left = arm_a.get(cell_name)
        right = arm_b.get(cell_name)
        if left != right:
            problems.append("%s: %s differs between the two arms: the arm opened in the real-time preview reads"
                            " %r while the arm opened in the export preview reads %r - what the session delivers"
                            " must not depend on which copy it was looking at"
                            % (label, cell_name, left, right))
    return problems


def two_worlds_problems(label, arm_a, arm_b):
    problems = []
    pair = (("the arm opened in the real-time preview", str(arm_a.get("appearance_in_own_copy") or "")),
            ("the arm opened in the export preview", str(arm_b.get("appearance_in_own_copy") or "")))
    for name, value in pair:
        if not HEX64.match(value):
            problems.append("%s: %s reports no appearance identity (%r)" % (label, name, value))
    if pair[0][1] and pair[0][1] == pair[1][1]:
        problems.append("%s: the two arms hand over the SAME batch of bytes (%s) after the same string of"
                        " commands while each one stands in its own copy: the two previews are not two worlds"
                        " here, so 'the evidence is the same' would not say anything"
                        % (label, pair[0][1][:12]))
    return problems



class TheRealWindowInTheRealTimePreviewTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t117-anchors", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.opened_request = cls.run_script(
            "mmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']\n"
            "mmdm.invoke_operator('set_preview', name=%r)['data']\nmmdm.invoke_operator('set_frame', frame=%d)['data']\nmmdm.invoke_operator('appearance')['data']"
            % (PENDULUM_MODEL, PENDULUM_MOTION, REAL_TIME, STAND_FRAME))
        cls.opened = cls.opened_request.get("state") or {}

        cls.before = cls.reading()
        standing_since = cls.phases()
        cls.after = cls.reading()
        while beats_of(phase_delta(standing_since, cls.phases())) < IDLE_BEATS:
            cls.after = cls.reading()
        cls.idle_beats = beats_of(phase_delta(standing_since, cls.phases()))

        cls.world_before_move = cls.after.get("world_frame")
        cls.to_export = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        cls.moved = cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % (STAND_FRAME + CURSOR_MOVE))
        cls.after_move_state = cls.state()
        cls.after_move = reading_of(cls.after_move_state, {}, {}, {})

        print("[T117] the window: opened in %r, cursor %r, world frame %r"
              % (cls.opened.get("preview"), cls.opened.get("frame"), cls.opened.get("world_frame")))
        print("[T117] standing for %d resident beat(s): %s -> %s"
              % (cls.idle_beats, describe(cls.before), describe(cls.after)))
        print("[T117] the resident beat over that stretch: %s call(s) / %r ms, handovers %s -> %s, viewport"
              " identity %s -> %s" % (cls.after.get("beats"), cls.after.get("beats_ms"),
                                         cls.before.get("handovers"), cls.after.get("handovers"),
                                         str(cls.before.get("viewport_identity"))[:12],
                                         str(cls.after.get("viewport_identity"))[:12]))
        print("[T117] switched to %r (ok=%r) and moved the cursor to frame %s: %s"
              % (EXPORT, (cls.to_export.get("ok")), STAND_FRAME + CURSOR_MOVE, describe(cls.after_move)))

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
    def state(cls):
        return cls.run_script("mmdm.invoke_operator('state')['data']").get("state") or {}

    @classmethod
    def named(cls, code):
        answer = cls.run_script("import json\nprint(%r + json.dumps(%s, sort_keys=True))" % (NAMED_MARK, code))
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(NAMED_MARK):
                return json.loads(line[len(NAMED_MARK):])
        raise AssertionError("the named request printed no answer: %s" % fold(json.dumps(answer)))

    @classmethod
    def widgets(cls):
        block = cls.ask({"op": "widgets"}).get("widgets")
        return block if isinstance(block, dict) else {}

    @classmethod
    def phases(cls):
        block = cls.ask({"op": "phases"}).get("phases")
        return block if isinstance(block, dict) else {}

    @classmethod
    def appearance(cls):
        return cls.named("mmdm.invoke_operator('appearance')['data']")

    @classmethod
    def reading(cls):
        phases_before = cls.phases()
        widgets = cls.widgets()
        appearance = cls.appearance()
        state = cls.state()
        phases_after = cls.phases()
        return reading_of(state, widgets, appearance, phase_delta(phases_before, phases_after))


    def test_the_premise_is_the_real_time_preview_on_a_real_window(self):
        problems = []
        if self.opened.get("preview") != REAL_TIME:
            problems.append("the window did not take the declared copy: the cell reads %r, and this whole module"
                            " judges the real-time preview" % self.opened.get("preview"))
        if self.opened.get("has_model") is not True or self.opened.get("has_motion") is not True:
            problems.append("the session carries no model/motion, so there is nothing for the world to run: %s"
                            % fold(json.dumps(self.opened, sort_keys=True)))
        if self.before.get("viewport_frame") is None:
            problems.append("the on-demand widget reading carries no viewport frame: %s"
                            % fold(json.dumps(self.before, sort_keys=True)))
        self.assertEqual(problems, [], "\n".join(problems))


    def test_the_real_time_preview_keeps_running_by_its_named_readings(self):
        problems = running_problems("the standing window in the real-time preview", self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreater(int(self.after.get("beats") or 0), 0)

    def test_a_window_that_moves_the_cursor_turns_that_criterion_red(self):
        control = running_problems("the standing window", self.before, self.after)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        frozen = dict(self.after)
        frozen["appearance"] = self.before.get("appearance")
        frozen["handovers"] = self.before.get("handovers")
        problems = running_problems("the standing window", self.before, frozen)
        self.assertTrue(problems, "a window whose named appearance and hand-over count both stood still while the"
                                  " resident advancement ran is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn("appearance", joined)
        self.assertIn("hand-over", joined)
        pushed = dict(self.after)
        pushed["frame"] = int(self.after.get("frame") or 0) + 1
        problems = running_problems("the standing window", self.before, pushed)
        self.assertTrue(problems, "a world that pushed the cursor is still judged as fine")
        self.assertIn("cursor", "\n".join(problems))
        away = dict(self.after)
        away["world_frame"] = int(self.after.get("world_frame") or 0) + 1
        problems = running_problems("the standing window", self.before, away)
        self.assertTrue(problems, "a world frame that walked away from the cursor's frame is still judged as fine")
        self.assertIn("world frame moved", "\n".join(problems))
        silent = dict(self.after)
        silent["beats"] = 0
        problems = running_problems("the standing window", self.before, silent)
        self.assertTrue(problems, "a window whose resident phase recorded nothing is still judged as fine")
        self.assertIn(RESIDENT_PHASE, "\n".join(problems))


    def test_the_world_keeps_going_on_the_frame_the_cursor_stands_on(self):
        problems = relation_problems("the standing window in the real-time preview", self.after, STAND_FRAME,
                                     "on-the-cursor", wanted_world=STAND_FRAME)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_world_that_walked_away_from_the_cursor_turns_that_criterion_red(self):
        control = relation_problems("the standing window", self.after, STAND_FRAME, "on-the-cursor",
                                    wanted_world=STAND_FRAME)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        drifted = dict(self.after)
        drifted["world_frame"] = STAND_FRAME + 3
        problems = relation_problems("the standing window", drifted, STAND_FRAME, "on-the-cursor",
                                     wanted_world=STAND_FRAME)
        self.assertTrue(problems, "a world that stands on another frame than the cursor is still judged as fine")
        self.assertIn(str(STAND_FRAME + 3), "\n".join(problems))

    def test_in_the_export_preview_the_two_cells_may_differ_and_are_reported_as_they_are(self):
        wanted_frame = STAND_FRAME + CURSOR_MOVE
        problems = relation_problems("the same window in the export preview, after moving the cursor alone",
                                     self.after_move, wanted_frame, "may-differ",
                                     wanted_world=self.world_before_move)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(self.after_move.get("world_frame"), self.after_move.get("frame"),
                            "the two cells read the same number here, so this criterion did not judge the"
                            " 'they may differ' half at all: %s" % describe(self.after_move))

    def test_a_cursor_move_that_carried_the_world_turns_that_criterion_red(self):
        wanted_frame = STAND_FRAME + CURSOR_MOVE
        control = relation_problems("the same window in the export preview", self.after_move, wanted_frame,
                                    "may-differ", wanted_world=self.world_before_move)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        carried = dict(self.after_move)
        carried["world_frame"] = wanted_frame
        problems = relation_problems("the same window in the export preview", carried, wanted_frame, "may-differ",
                                     wanted_world=self.world_before_move)
        self.assertTrue(problems, "a cursor move that carried the world along is still judged as fine")
        self.assertIn("carry the world along", "\n".join(problems))
        ran_away = dict(self.after_move)
        walked = int(self.world_before_move or 0) + 1
        ran_away["world_frame"] = walked
        problems = relation_problems("the same window in the export preview", ran_away, wanted_frame, "may-differ",
                                     wanted_world=self.world_before_move)
        self.assertTrue(problems, "a world that moved on its own while only the cursor was moved is judged fine")
        self.assertIn(str(walked), "\n".join(problems))



def run_arm(preview, tag):
    os.makedirs(TMP, exist_ok=True)
    script = os.path.join(TMP, "the-same-script.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(ARM_SCRIPT)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    argv = [environment.exe, "python", "--script", script, "--model", require_miku(),
            "--motion", require_lamb(), "--preview", preview]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    lines = {}
    for line in (proc.stdout or "").splitlines():
        stripped = line.strip()
        if stripped.startswith(ARM_MARK):
            head, _sep, payload = stripped[len(ARM_MARK):].partition(" ")
            lines[head] = json.loads(payload)
    arm = {"tag": tag, "preview": preview, "returncode": proc.returncode,
           "text": (proc.stdout or "") + (proc.stderr or ""), "lines": lines}
    opened = lines.get("opened") or {}
    own = lines.get("own-copy") or {}
    switch = lines.get("switch") or {}
    exported = lines.get("exported") or {}
    arm.update({"preview_before": switch.get("preview_before") or opened.get("preview"),
                "appearance_in_own_copy": own.get("appearance"),
                "preview_after": switch.get("preview_after") or exported.get("preview"),
                "appearance_in_the_export_state": exported.get("appearance"),
                "appearance_frame_in_the_export_state": exported.get("frame"),
                "edit_digest": exported.get("edit_digest"),
                "product_bytes": exported.get("product_bytes"),
                "product_sha256": exported.get("product_sha256")})
    return arm


class TheProductDoesNotDependOnTheCopyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.opened_real_time = run_arm(REAL_TIME, "opened-real-time")
        cls.all_export = run_arm(EXPORT, "all-export")
        for arm in (cls.opened_real_time, cls.all_export):
            assert arm["returncode"] == 0, "the arm %s did not run: %s" % (arm["tag"], fold(arm["text"]))
        evidence_text = lambda arm: json.dumps({name: arm.get(name) for name in EVIDENCE_CELLS}, sort_keys=True)
        print("[T117] arm opened in %r: the appearance in its own copy %s, the evidence %s"
              % (cls.opened_real_time.get("preview_before"),
                 str(cls.opened_real_time.get("appearance_in_own_copy"))[:16], evidence_text(cls.opened_real_time)))
        print("[T117] arm opened in %r: the appearance in its own copy %s, the evidence %s"
              % (cls.all_export.get("preview_before"),
                 str(cls.all_export.get("appearance_in_own_copy"))[:16], evidence_text(cls.all_export)))
        print("[T117] in the export state the two arms hand over %s and %s; the evidence and the appearance the"
              " criterion compares cell by cell are %s"
              % (str(cls.opened_real_time.get("appearance_in_the_export_state"))[:16],
                 str(cls.all_export.get("appearance_in_the_export_state"))[:16],
                 json.dumps({name: cls.opened_real_time.get(name) for name in EXPORT_STATE_CELLS}, sort_keys=True)))

    def test_the_named_evidence_is_bit_for_bit_the_same_in_the_export_state(self):
        problems = product_identity_problems("the two entry arms", self.opened_real_time, self.all_export)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_arms_really_are_two_worlds(self):
        problems = two_worlds_problems("the two entry arms", self.opened_real_time, self.all_export)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_arm_that_wrote_other_bytes_turns_that_criterion_red(self):
        control = product_identity_problems("the two entry arms", self.opened_real_time, self.all_export)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        other = dict(self.all_export)
        other["product_sha256"] = "0" * 64
        problems = product_identity_problems("the two entry arms", self.opened_real_time, other)
        self.assertTrue(problems, "two arms whose products differ are still judged as fine")
        joined = "\n".join(problems)
        self.assertIn("product_sha256", joined)
        self.assertIn("0" * 12, joined)
        missing = dict(self.all_export)
        missing["product_bytes"] = 0
        missing["edit_digest"] = ""
        problems = product_identity_problems("the two entry arms", self.opened_real_time, missing)
        self.assertTrue(problems, "an arm that reports no evidence at all is still judged as fine")
        self.assertIn("edit_digest", "\n".join(problems))
        stale = dict(self.all_export)
        stale["appearance_in_the_export_state"] = self.opened_real_time.get("appearance_in_own_copy")
        problems = product_identity_problems("the two entry arms", self.opened_real_time, stale)
        self.assertTrue(problems, "two arms that hand over different bytes in the export state are still judged"
                                  " as fine")
        joined = "\n".join(problems)
        self.assertIn("appearance_in_the_export_state", joined)
        self.assertIn(str(self.opened_real_time.get("appearance_in_own_copy"))[:12], joined)
        same = dict(self.all_export)
        same["preview_before"] = REAL_TIME
        problems = product_identity_problems("the two entry arms", self.opened_real_time, same)
        self.assertTrue(problems, "two arms opened in the same copy are still judged as fine")
        self.assertIn(REAL_TIME, "\n".join(problems))

    def test_two_arms_that_hand_over_the_same_bytes_turn_the_control_red(self):
        control = two_worlds_problems("the two entry arms", self.opened_real_time, self.all_export)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        merged = dict(self.all_export)
        merged["appearance_in_own_copy"] = self.opened_real_time.get("appearance_in_own_copy")
        problems = two_worlds_problems("the two entry arms", self.opened_real_time, merged)
        self.assertTrue(problems, "two arms that hand over the same batch while each stands in its own copy are"
                                  " still judged as fine")
        self.assertIn(str(self.opened_real_time.get("appearance_in_own_copy"))[:12], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
