#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""实时预览的判据与它们的锚：一条真的窗口进程，以及同一个脚本在两个预览下的两条入口臂。

这里删掉过一族读 src/ 文本的 helper（判据不读源码）：它读 src/eval、src/session、src/bake、src/export 底
下一列产品路径的文件，剥掉 // 之后的行，判那条产品路径不出现 kPreviewExport / preview / world_start 之类
的 mode 字样，还按两处函数的起止行切出一段正文当锚。判不了：源码文本的形状；而且产品自报里本来就没有
「这条路读不到那一格」这一格，读文本正是被禁的那件事。
今天由两条臂的产品读数判：同一个脚本在两个预览下各报一次 state / appearance / evidence，逐格比
appearance_in_the_export_state 与那三格 evidence，并要求两条臂在自己的副本里交接的字节不是同一批（「实时
预览不污染产品」）。两个预览的起点与切换的读数由 test_115 判。
票 18 削过：原来每一条事实旁边还各喂一份改过的读数（自己动了游标 / 世界走开 / 两臂同一批字节 / 少一份 evidence）给同一个判定函数，那五条是靠弄坏内部写法才红的反证（裁定 A：产品换一种同样正确的写法它们就误咬），删了；能红这件事记成票面一次注入。重新立的条件：这些格子变成产品自报的机器面（读数里带一格「这份读数是真是假」），那时同一件坏事可以按产品级反证再判一次。

「世界站在游标站的那一帧上」这一条不再钉死 6：判的是同一份 state 读数里那两格之间的关系。这条用例的窗口是真的窗口
（常驻节拍要它是可见的），一次按键（方向键 -> step_frame）或一次播放就会把游标挪走，世界随后照着那个帧跑起来；
把 6 钉死等于判「这中间没有人碰过窗口」，那不是产品的一格，也不是这台机器忙不忙能决定的事。
"""

import json
import os
import re
import subprocess
import sys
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


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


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


def whole_frame_problems(label, reading):
    problems = []
    for name in ("frame", "world_frame"):
        value = reading.get(name)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            problems.append("%s: the state reports %s=%r, which is no frame at all: there is no frame the world"
                            " could stand on" % (label, name, value))
    return problems


def relation_problems(label, reading, wanted_frame, relation, wanted_world=None):
    problems = []
    if wanted_frame is not None and reading.get("frame") != wanted_frame:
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


    def test_the_world_keeps_going_on_the_frame_the_cursor_stands_on(self):
        #   判的是同一份 state 读数里那两格之间的关系（世界站在游标站的那一帧上），不是「游标还停在 6」那个数：
        #   这条窗口是真的窗口，一次按键（step_frame）或一次播放都会把游标挪走，而世界随后照着那个帧跑起来
        #   ——那是产品如实报出的输入，不是世界自己走开。数 6 锚在「这中间没有人碰过窗口」，那不是产品的一格。
        label = "the standing window in the real-time preview"
        problems = whole_frame_problems(label, self.after)
        problems += relation_problems(label, self.after, None, "on-the-cursor")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_in_the_export_preview_the_two_cells_may_differ_and_are_reported_as_they_are(self):
        wanted_frame = STAND_FRAME + CURSOR_MOVE
        problems = relation_problems("the same window in the export preview, after moving the cursor alone",
                                     self.after_move, wanted_frame, "may-differ",
                                     wanted_world=self.world_before_move)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(self.after_move.get("world_frame"), self.after_move.get("frame"),
                            "the two cells read the same number here, so this criterion did not judge the"
                            " 'they may differ' half at all: %s" % describe(self.after_move))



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


if __name__ == "__main__":
    unittest.main(verbosity=2)
