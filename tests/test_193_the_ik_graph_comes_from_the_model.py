#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 11：从模型生成 IK 约束。

这个模块判的是"从当前模型的 PMX IK 派生一张约束图装进会话"这一件事，判在两条路上：
窗口那一路（真窗口 + 脚本串界面层算子 + 真的点菜单项 + 真的在视口像素上抓控制器）与
无窗口那一路（没有窗口层的那台会话宿主，控制端口上调同一批算子）。两路读的是产品自己报的读数：
ik_graph 那条阅读的五格（约束条数 / 几条来自模型 / 几条来自控制器 / 本动作里几帧由控制器驱动 / 来源）、
会话状态的 undo_depth / undo_cursor、菜单项自报的那一行（mmdm_action_build_ik_graph 落在哪条算子上），
以及两路各自保存的工程文件里那一份图的不透明 blob 的字节。

票 02 改判：接管账没有了（「这一帧由 IK 驱动」= 这一帧有没有那个控制器的键），所以
- 第五格从 taken_over 换成 driven_frames（期望值来自动作自己：那个控制器的骨键有几帧，测试侧自己解析 VMD 数）；
- 第五判据（派生被拒/强制/撤销）的触发条件从「接管账非空」换成「手上这份图不是此刻派生出来的那一份」：
  手上那份由一份改了 iterations 的工程 blob 造出来，判"点名拒绝 + 什么都不写 + 强制覆盖 + 撤销整份还回来"；
- 第六判据（抓一帧）改判：抓的是控制器，量的是「那一帧从此有没有这个控制器的键」，
  所以两路都抓一个**本来没有键**的帧（asset 自己是 0 与 30 有键，见 controller_key_frames），读数从 2 走到 3。

判不了什么（写清，不改宽成永远绿）：
* 解算顺序与 MMD 是否一致：本票不管解算，那条挂在既有的真值议题下（那个议题的后续段）。
* 菜单那一行的显示文案：措辞不是判据（PHILOSOPHY「判据只判事实」）。这里只判"那一行在 Edit 菜单里、
  落在 build_ik_graph 上、带一句状态提示"；文案本身在 i18n/catalog.tsv 里由 test_82 对账。
* 窗口里"抓的是哪一帧"：gizmo 会话的帧是装载那一刻的帧（既有的、不属于本票的一条口子），所以窗口那
  一路在会话打开的那一帧上按像素抓；两路都另外走一遍接管算子，帧号由参数明说。
"""
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION = os.path.join(FIXTURES, "ik-toggle-on-nocam.vmd")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t193-ik-graph")
WINDOW_DIR = os.path.join(TMP, "window")
HEADLESS_DIR = os.path.join(TMP, "headless")

IK_BONE = "左足ＩＫ"
IK_INDEX = 5
#   动作里带着这个控制器的键的帧；这里本来没有键的那一帧就是两路要抓的那一帧。
GRAB_FRAME = 15
ACTION = "mmdm_action_build_ik_graph"
OPERATOR = "build_ik_graph"
MENU = "mmdm_menu_edit"
INJECTIONS = ("MMDM_TAKEOVER_BYPASS", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_HIT_NEAREST", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_OPERATOR_READING_ARM", "MMDM_OPERATOR_NO_ACCOUNTING",
              "MMDM_WINDOW_SYNC_HALF")


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def clean_environment(**overrides):
    env = dict(os.environ)
    for name in INJECTIONS + ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    env.update(overrides)
    return env


def project_graph_blob(path):
    """工程文件里那一份图：载体是 text 或 text_hex 之一，两种都读成字节。"""
    with open(path, "r", encoding="utf-8") as handle:
        document = json.load(handle)
    blob = document["ik_graph"]
    if "text" in blob:
        return blob["text"].encode("utf-8")
    return bytes.fromhex(blob["text_hex"])


def model_ik_count(path):
    """期望值来自产品自己那条 inspect 读数：这个模型声明了几条启用的 IK。"""
    proc = subprocess.run([MMDM, "inspect", "--model", path, "--format", "json"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                          env=clean_environment())
    if proc.returncode != 0:
        raise AssertionError("inspect answered rc=%d: %s" % (proc.returncode, fold(proc.stdout + proc.stderr)))
    bones = json.loads(proc.stdout)["models"][0]["bones"]
    return len([bone for bone in bones if (bone.get("ik") or {}).get("enabled")])


def controller_key_frames(path, bone):
    """期望值来自资产自己：这条动作里有哪几帧带着这个控制器的骨键（VMD 骨骼段，15 字节 Shift-JIS 名字）。"""
    with open(path, "rb") as handle:
        data = handle.read()
    offset = 50
    count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    frames = []
    for _ in range(count):
        name = data[offset:offset + 15].split(bytes([0]))[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        if name == bone:
            frames.append(frame)
        offset += 111
    return sorted(frames)


def shared_script(directory, route):
    """两条路跑同一段脚本：只有"怎么生成"与"怎么抓"两处不同（窗口那一路点菜单项、在像素上抓）。"""
    if route == "window":
        build = ("a = mmdm.invoke_operator('trigger_action', action='%s')\n"
                 "print('MENU ok=%%s landed=%%s' %% (a['ok'], (a.get('data') or {}).get('landed')))" % ACTION)
        #   像素上那一次手势是“按 / 拖 / 松 / 回车”：松开只结束这次拖拽，键在回车那一下写。
        grab = ("d = mmdm.invoke_operator('pixel_of', bone=%d)['data']\n"
                "px, py = d['pixel_x'], d['pixel_y']\n"
                "mmdm.invoke_operator('select_bone', index=%d)\n"
                "mmdm.invoke_operator('gizmo_mouse', phase='press', x=px, y=py)\n"
                "mmdm.invoke_operator('gizmo_mouse', phase='move', x=px + 20.0, y=py)\n"
                "released = mmdm.invoke_operator('gizmo_mouse', phase='release', x=px + 20.0, y=py)\n"
                "a = mmdm.invoke_operator('viewport_key', key='return')\n"
                "print('GRAB ok=%%s released=%%s' %% (a['ok'], released['ok']))" % (IK_INDEX, IK_INDEX))
    else:
        build = "mmdm.invoke_operator('%s')" % OPERATOR
        grab = ""
    #   两路都走一遍接管算子：帧号由参数明说，于是"那一帧从此有没有这个控制器的键"是可数的。
    operator_grab = ("a = mmdm.invoke_operator('ik_takeover', chain=%r, frame=%d)\n"
                     "print('OPERATOR_GRAB ok=%%s' %% a['ok'])" % (IK_BONE, GRAB_FRAME))
    lines = [
        "import hashlib, json",
        "import mmdm",
        "",
        "TMP = %r" % directory,
        "",
        "def cell(name):",
        "    d = mmdm.invoke_operator('ik_graph')['data']",
        "    print('STEP %s constraints=%d derived=%d generated=%d driven=%d source=%s' % (",
        "        name, d['ik_graph_constraints'], d['ik_graph_derived'], d['ik_graph_generated'],",
        "        d['ik_graph_driven_frames'], d['ik_graph_source']))",
        "",
        "def save(name):",
        "    a = mmdm.invoke_operator('save_project', path=TMP + '/' + name)",
        "    print('SAVE %s ok=%s' % (name, a['ok']))",
        "    return TMP + '/' + name",
        "",
        "def edit_the_blob(source, target):",
        "    document = json.load(open(source, encoding='utf-8'))",
        "    blob = document['ik_graph']",
        "    carrier = 'text' if 'text' in blob else 'text_hex'",
        "    payload = blob['text'].encode('utf-8') if carrier == 'text' else bytes.fromhex(blob['text_hex'])",
        "    needle = b'constraint.0.iterations=40'",
        "    if needle not in payload:",
        "        raise AssertionError('the saved graph carries no %r (did the key table change?)' % needle)",
        "    payload = payload.replace(needle, b'constraint.0.iterations=7', 1)",
        "    blob.pop('text_hex', None)",
        "    blob.pop('text', None)",
        "    if carrier == 'text':",
        "        blob['text'] = payload.decode('utf-8')",
        "    else:",
        "        blob['text_hex'] = payload.hex()",
        "    blob['bytes'] = len(payload)",
        "    blob['sha256'] = hashlib.sha256(payload).hexdigest()",
        "    json.dump(document, open(target, 'w', encoding='utf-8'))",
        "    return target",
        "",
        "def answer_has_the_cells():",
        "    d = mmdm.invoke_operator('set_frame', frame=0)['data']",
        "    print('PLAIN_CELLS %d' % len([k for k in d if k.startswith('ik_graph')]))",
        "",
        "cell('before')",
        "answer_has_the_cells()",
        build,
        "cell('built')",
        "save('built.project.json')",
        "try:",
        "    mmdm.invoke_operator('undo')",
        "    print('UNDO1 ok')",
        "except mmdm.ContextRefusedError as exc:",
        "    print('UNDO1 refused %s' % str(exc)[:40])",
        "cell('undone')",
        "d = mmdm.invoke_operator('ik_graph')['data']",
        "print('UNDO_DEPTH %d %d' % (d['undo_depth'], d['undo_cursor']))",
        "try:",
        "    mmdm.invoke_operator('undo')",
        "    print('UNDO2 ok')",
        "except mmdm.ContextRefusedError:",
        "    print('UNDO2 refused')",
        build,
        "cell('rebuilt')",
        "save('plain.project.json')",
        "a = mmdm.invoke_operator('open_project', path=TMP + '/plain.project.json')",
        "print('OPEN ok=%s' % a['ok'])",
        "cell('opened')",
        build,
        "cell('overridden')",
        grab,
        operator_grab,
        "cell('grabbed')",
        "save('taken.project.json')",
        "edit_the_blob(TMP + '/plain.project.json', TMP + '/edited.project.json')",
        "a = mmdm.invoke_operator('open_project', path=TMP + '/edited.project.json')",
        "print('OPEN_EDITED ok=%s' % a['ok'])",
        "cell('edited')",
        "try:",
        "    mmdm.invoke_operator('%s')" % OPERATOR,
        "    print('REFUSED no')",
        "except mmdm.ContextRefusedError as exc:",
        "    print('REFUSED yes')",
        "cell('after-refusal')",
        "save('after-refusal.project.json')",
        "a = mmdm.invoke_operator('%s', force='on')" % OPERATOR,
        "print('FORCED ok=%s' % a['ok'])",
        "cell('forced')",
        "save('forced.project.json')",
        "mmdm.invoke_operator('undo')",
        "cell('undo-force')",
        "save('undo-force.project.json')",
    ]
    return "\n".join(lines) + "\n"


def parse_steps(text):
    """产品脚本自己印的那几行（判据读它们，不猜）。"""
    found = {"steps": [], "lines": {}}
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("STEP "):
            parts = line.split()
            cells = dict(piece.split("=", 1) for piece in parts[2:])
            found["steps"].append((parts[1], int(cells["constraints"]), int(cells["derived"]),
                                   int(cells["generated"]), int(cells["driven"]), cells["source"]))
        elif line and (line.split(" ")[0] in ("MENU", "GRAB", "OPERATOR_GRAB", "SAVE", "OPEN", "OPEN_EDITED",
                                              "REFUSED", "FORCED", "UNDO1", "UNDO2", "PLAIN_CELLS", "UNDO_DEPTH")):
            found["lines"].setdefault(line.split(" ")[0], []).append(line)
    return found


def step_of(reading, name):
    for row in reading["steps"]:
        if row[0] == name:
            return row[1:]
    raise AssertionError("the script printed no step named %r (it printed %r)"
                         % (name, [row[0] for row in reading["steps"]]))


_WINDOW = {}
_HEADLESS = {}


def window_reading():
    if not _WINDOW:
        os.makedirs(WINDOW_DIR, exist_ok=True)
        script = os.path.join(WINDOW_DIR, "ik-graph.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(shared_script(WINDOW_DIR, "window"))
        environment = gui_environment()
        env = clean_environment()
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["MMDM_DATA_DIR"] = os.path.join(WINDOW_DIR, "data")
        proc = subprocess.run([environment.exe, "python", "--profile", "none", "--script", script,
                               "--model", MODEL, "--motion", MOTION],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=env, cwd=ROOT)
        _WINDOW["rc"] = proc.returncode
        _WINDOW["blob"] = proc.stdout + proc.stderr
        _WINDOW["reading"] = parse_steps(proc.stdout)
        if proc.returncode != 0:
            raise AssertionError("the window run is not green (rc=%d): %s"
                                 % (proc.returncode, fold(_WINDOW["blob"], 2000)))
    return _WINDOW


def headless_reading():
    if not _HEADLESS:
        os.makedirs(HEADLESS_DIR, exist_ok=True)
        with PortOnAHostWithNoWindow("t193-ik-graph") as port:
            for operator, path in (("open_model", MODEL), ("open_motion", MOTION)):
                answer = port.ask_json({"op": "run_operator", "operator": operator, "params": {"path": path},
                                        "context": "invoke"})
                if answer.get("exit_code") != 0:
                    raise AssertionError("%s on the host with no window answered rc=%s: %s"
                                         % (operator, answer.get("exit_code"),
                                            fold(answer.get("text") or answer.get("refusal"), 800)))
            answer = port.ask_json({"op": "run_script", "script": shared_script(HEADLESS_DIR, "headless")})
        _HEADLESS["rc"] = answer.get("exit_code")
        _HEADLESS["blob"] = (answer.get("text") or "") + "\n" + (answer.get("refusal") or "")
        _HEADLESS["reading"] = parse_steps(answer.get("text"))
        if answer.get("exit_code") != 0:
            raise AssertionError("the run on the host with no window is not green (rc=%s): %s"
                                 % (answer.get("exit_code"), fold(_HEADLESS["blob"], 2000)))
    return _HEADLESS


ACTION_LINE = re.compile(r"^\[OK\]\s+window action (?P<fields>.*)$")


def window_action_lines(blob):
    """窗口自己报的菜单表：每一行是（稳定名, 在哪个菜单, 落在哪条命令, 显示文本）。"""
    out = {}
    for line in (blob or "").splitlines():
        match = ACTION_LINE.match(line.strip())
        if match is None:
            continue
        pieces = match.group("fields").split(" ")
        fields = {"name": pieces[0]}
        for piece in pieces[1:]:
            if "=" in piece:
                key, _, value = piece.partition("=")
                fields[key] = value
        label = match.group("fields").split("label=", 1)
        if len(label) == 2:
            fields["label"] = label[1]
        out[fields["name"]] = fields
    return out


class TheReadingSaysWhereTheGraphComesFromTest(unittest.TestCase):
    """一、五格读数，期望值来自模型自己声明的 IK 与动作自己的键。"""

    @classmethod
    def setUpClass(cls):
        cls.window = window_reading()
        cls.expected = model_ik_count(MODEL)
        cls.keys = controller_key_frames(MOTION, IK_BONE)

    def test_the_cells_change_only_when_the_reading_is_asked(self):
        reading = self.window["reading"]
        plain = reading["lines"].get("PLAIN_CELLS") or []
        self.assertEqual(plain, ["PLAIN_CELLS 0"],
                         "an action's answer carries the ik_graph cells: they belong to the named reading only "
                         "(the answer of a plain action is the session state, not that reading)")
        self.assertTrue(self.expected > 0, "this model declares no enabled IK at all => this criterion spins on nothing")

    def test_the_cells_read_the_graph_the_model_holds(self):
        reading = self.window["reading"]
        keys = self.keys
        self.assertTrue(keys, "this motion carries no key for %r at all => the driven-frame cell reads nothing"
                              % IK_BONE)
        self.assertEqual(step_of(reading, "before"), (0, 0, 0, 0, "none"),
                         "before anything was built the session must say it holds no graph at all")
        self.assertEqual(step_of(reading, "built"), (self.expected, self.expected, 0, len(keys), "model"),
                         "after the derivation: as many constraints as IK entries this model declares, every one of "
                         "them from the model (none generated), as many driven frames as this motion carries keys of "
                         "that controller (%r), and the source says model" % (keys,))
        self.assertEqual(step_of(reading, "grabbed"), (self.expected, self.expected, 0, len(keys) + 1, "model"),
                         "after keying one more frame of that controller the driven-frame cell must grow by one "
                         "and nothing else may move (the grab writes the controller's key, not the graph)")


class TheMenuRowBuildsTheGraphTest(unittest.TestCase):
    """二、菜单那一条：在 Edit 菜单里、落点是这条算子、带一句状态提示；点一次图就进会话。"""

    @classmethod
    def setUpClass(cls):
        cls.window = window_reading()

    def test_the_action_is_one_row_of_the_edit_menu_that_lands_on_the_operator(self):
        rows = window_action_lines(self.window["blob"])
        self.assertIn(ACTION, rows, "the window reports no menu action named %s (its own list is: %s)"
                      % (ACTION, ", ".join(sorted(rows))))
        row = rows[ACTION]
        self.assertEqual(row.get("menu"), MENU, "that row is not in the Edit menu: %r" % (row,))
        self.assertEqual(row.get("command"), OPERATOR, "that row does not land on %s: %r" % (OPERATOR, row))
        self.assertEqual(row.get("found"), "1", "that row is not attached to the window tree: %r" % (row,))
        self.assertTrue(row.get("label", "").strip(),
                        "that row carries no label at all (the copy comes from the i18n catalog): %r" % (row,))

    def test_pressing_it_once_puts_the_graph_in_the_session(self):
        reading = self.window["reading"]
        menu = reading["lines"].get("MENU") or []
        self.assertTrue(menu, "the script never pressed the menu row")
        self.assertEqual(sorted(set(menu)), ["MENU ok=True landed=%s" % OPERATOR],
                         "pressing the menu row did not land on %s: %r" % (OPERATOR, menu))
        self.assertNotEqual(step_of(reading, "before"), step_of(reading, "built"),
                            "the menu row ran and the session's graph reading did not move")


class OneDerivationIsOneUndoStepTest(unittest.TestCase):
    """三、生成是一次事务：撤销一次回到生成之前。"""

    def check(self, reading, route):
        self.assertEqual(step_of(reading, "undone"), (0, 0, 0, 0, "none"),
                         "%s: one undo must put the session back to 'no graph at all' (the derivation is ONE "
                         "transaction), and the source must go back with it" % route)
        self.assertEqual(reading["lines"].get("UNDO_DEPTH"), ["UNDO_DEPTH 1 0"],
                         "%s: after that one undo the stack must hold exactly one entry (the derivation) and the "
                         "cursor stand at 0: %r" % (route, reading["lines"].get("UNDO_DEPTH")))
        self.assertEqual(reading["lines"].get("UNDO2"), ["UNDO2 refused"],
                         "%s: a second undo must be refused by name (there was exactly one step to undo): %r"
                         % (route, reading["lines"].get("UNDO2")))

    def test_the_window_route(self):
        self.check(window_reading()["reading"], "window")

    def test_the_route_with_no_window(self):
        self.check(headless_reading()["reading"], "no window")


class TheProjectComesFirstAndADerivationOverridesItTest(unittest.TestCase):
    """四、打开带图的工程时工程里那份优先，显式生成覆盖它并成为新的来源。"""

    def check(self, reading, route, expected, driven):
        self.assertEqual(step_of(reading, "opened"), (expected, expected, 0, driven, "project"),
                         "%s: opening a project file that carries a graph must say the graph came from the project "
                         "(not from the model, whose own IK would have derived the same constraints)" % route)
        self.assertEqual(step_of(reading, "overridden"), (expected, expected, 0, driven, "model"),
                         "%s: an explicit derivation over the graph a project carried must make model the source "
                         "again" % route)

    def test_the_window_route(self):
        self.check(window_reading()["reading"], "window", model_ik_count(MODEL),
                   len(controller_key_frames(MOTION, IK_BONE)))

    def test_the_route_with_no_window(self):
        self.check(headless_reading()["reading"], "no window", model_ik_count(MODEL),
                   len(controller_key_frames(MOTION, IK_BONE)))


class ADerivationOverAChangedGraphIsRefusedUnlessForcedTest(unittest.TestCase):
    """五、手上那份图不是此刻派生出来的那一份时点名拒绝、什么都没写；强制之后覆盖，撤销一次整份还回来。"""

    def check(self, reading, directory, route, expected, driven, blob=""):
        self.assertEqual(reading["lines"].get("OPEN_EDITED"), ["OPEN_EDITED ok=True"],
                         "%s: the project carrying the changed graph did not open: %s"
                         % (route, fold(blob, 1500)))
        self.assertEqual(step_of(reading, "edited"), (expected, expected, 0, driven, "project"),
                         "%s: the opened project's graph must read back exactly as it was written" % route)
        self.assertEqual(reading["lines"].get("REFUSED"), ["REFUSED yes"],
                         "%s: a derivation over a graph that is not the derived one was not refused by name: %s"
                         % (route, fold(blob, 1500)))
        self.assertEqual(step_of(reading, "after-refusal"), step_of(reading, "edited"),
                         "%s: the refused derivation wrote something anyway (the graph reading moved)" % route)
        edited = project_graph_blob(os.path.join(directory, "edited.project.json"))
        after = project_graph_blob(os.path.join(directory, "after-refusal.project.json"))
        self.assertEqual(edited, after,
                         "%s: the refused derivation changed what the session would save" % route)
        self.assertNotEqual(edited, project_graph_blob(os.path.join(directory, "plain.project.json")),
                            "%s: the 'changed' graph is byte identical to the derived one => this criterion spins on "
                            "nothing" % route)
        self.assertEqual(reading["lines"].get("FORCED"), ["FORCED ok=True"],
                         "%s: asking for force did not run: %r" % (route, reading["lines"].get("FORCED")))
        self.assertEqual(step_of(reading, "forced"), (expected, expected, 0, driven, "model"),
                         "%s: after a forced derivation the graph is a freshly derived one" % route)
        forced = project_graph_blob(os.path.join(directory, "forced.project.json"))
        self.assertEqual(forced, project_graph_blob(os.path.join(directory, "plain.project.json")),
                         "%s: the forced derivation did not land on the graph a plain derivation produces" % route)
        self.assertEqual(step_of(reading, "undo-force"), (expected, expected, 0, driven, "project"),
                         "%s: one undo must bring the replaced graph back together with its source (the forced "
                         "derivation is one transaction)" % route)
        restored = project_graph_blob(os.path.join(directory, "undo-force.project.json"))
        self.assertEqual(restored, edited,
                         "%s: after that undo the session must save the very bytes it held before the forced "
                         "derivation" % route)

    def test_the_window_route(self):
        window = window_reading()
        self.check(window["reading"], WINDOW_DIR, "window", model_ik_count(MODEL),
                   len(controller_key_frames(MOTION, IK_BONE)), window["blob"])

    def test_the_route_with_no_window(self):
        headless = headless_reading()
        self.check(headless["reading"], HEADLESS_DIR, "no window", model_ik_count(MODEL),
                   len(controller_key_frames(MOTION, IK_BONE)), headless["blob"])


class TheGrabbedFrameIsDrivenByTheControllerKeyTest(unittest.TestCase):
    """六、抓一帧 = 给那个控制器写一个键：那一帧从此由它驱动，两条路各一条判据。"""

    @classmethod
    def setUpClass(cls):
        cls.keys = controller_key_frames(MOTION, IK_BONE)

    def test_in_the_window_the_pixels_of_the_handles_reach_the_grab(self):
        reading = window_reading()["reading"]
        self.assertEqual(reading["lines"].get("GRAB"), ["GRAB ok=True released=True"],
                         "the grab in the viewport was refused: %s" % fold(window_reading()["blob"], 2000))
        self.assertTrue(self.keys, "the asset carries no key for this controller => no baseline to grow from")
        self.assertEqual(reading["lines"].get("OPERATOR_GRAB"), ["OPERATOR_GRAB ok=True"],
                         "the takeover operator refused a frame the motion drives: %s"
                         % fold(window_reading()["blob"], 2000))

    def test_on_the_host_with_no_window_the_operator_keys_the_frame(self):
        reading = headless_reading()["reading"]
        self.assertEqual(reading["lines"].get("OPERATOR_GRAB"), ["OPERATOR_GRAB ok=True"],
                         "the takeover on the host with no window was refused: %s"
                         % fold(headless_reading()["blob"], 2000))

    def test_the_frame_it_keyed_is_driven_and_the_one_it_did_not_is_not(self):
        for route, reading in (("window", window_reading()["reading"]),
                               ("no window", headless_reading()["reading"])):
            with self.subTest(route=route):
                self.assertEqual(step_of(reading, "grabbed")[3], len(self.keys) + 1,
                                 "%s: the keyed frame is not counted as driven (the motion's own frames are %r)"
                                 % (route, self.keys))


class TheTwoRoutesAgreeTest(unittest.TestCase):
    """七、两条路的结果逐字节相同。"""

    @classmethod
    def setUpClass(cls):
        cls.window = window_reading()
        cls.headless = headless_reading()

    def test_every_step_reads_the_same_cells_on_both_routes(self):
        self.assertEqual(self.window["reading"]["steps"], self.headless["reading"]["steps"],
                         "the two routes disagree step by step:\nwindow: %r\nno window: %r"
                         % (self.window["reading"]["steps"], self.headless["reading"]["steps"]))

    def test_the_saved_graph_is_the_same_bytes_on_both_routes(self):
        for name in ("built.project.json", "plain.project.json", "taken.project.json",
                     "after-refusal.project.json", "forced.project.json", "undo-force.project.json"):
            with self.subTest(project=name):
                left = project_graph_blob(os.path.join(WINDOW_DIR, name))
                right = project_graph_blob(os.path.join(HEADLESS_DIR, name))
                self.assertEqual(left, right,
                                 "%s: the graph the window saves is not the graph the host with no window saves "
                                 "(%d vs %d bytes)" % (name, len(left), len(right)))

    def test_a_second_derivation_is_the_same_bytes(self):
        for directory, route in ((WINDOW_DIR, "window"), (HEADLESS_DIR, "no window")):
            with self.subTest(route=route):
                first = project_graph_blob(os.path.join(directory, "built.project.json"))
                second = project_graph_blob(os.path.join(directory, "plain.project.json"))
                self.assertEqual(first, second,
                                 "%s: deriving the same model twice produced two different graphs (%d vs %d bytes)"
                                 % (route, len(first), len(second)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
