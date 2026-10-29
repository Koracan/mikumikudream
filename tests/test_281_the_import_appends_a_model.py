#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块按的是窗口 File 菜单那一行（那一行只住在链接了界面层的那个程序里），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算：三次窗口启动，每次一串调用。
"""票 15：File 菜单那一条“导入 PMX 模型”往池里加一份，不是换一份。

按的是那一行本身（trigger_action action=mmdm_action_import_pmx），不是自己去叫算子 —— 用户按的是
窗口上那一行，判据也就按那一行。期望值全部来自产品自己的读数（[STEP] 那一行、state 那几格、答案里的
landed 格）与盘上的字节（工程文件里每一段模型），没有一句来自 src/。

五组读数：
一、场景已有一份模型（还带着动作）时按那一行：模型数 1 -> 2，第一份那一段工程字节一个字节不变
   （身份、reference、动作、位置都在这一段里），第二段是刚加的那一份；当前模型是新的那一份（读数点名
   它的身份与名字）。
二、0 份模型的空工程里按那一行：得到 1 份，仍是原来那一份会话（撤销栈长了一格，不是从 0 开始的新会话），
   has_session=1 / instances=1。
三、一次导入一个事务：撤销一次把刚加的那一份拿掉，模型数 / 身份 / 动作 / 当前模型一起回来，
   存盘的字节与导入前逐字节相同。
四、同一份 PMX 经这一行按两次：两份实例、两个不同的身份（池发号，不按路径去重）。
五、“这一下是加了一份”是产品自己报的格：那一步报的 command 与答案的 landed 格都是这一行落到的那个
   入口（import_model），state 那几格说加进去的是第几份、一共几份，答案点名它落到的身份与导入后的模型数。
   哪一条分支真的跑了不靠一句人话：读的是模型数、当前模型的身份与盘上那两段字节。

   票 09 改形：原来这一格点的是"换一份那条路报的是 open_model"，那个入口已经不存在，所以反证里那个
   错值改成 open_project —— 今天活着的那条会把整个会话换掉的路。
六、空工程里按下那一行的那一步之内，窗口就把那一批字节交到了控件上：[STEP] 的 upload 是一批的身份
   （instances 那一格是 1）、[VIEWPORT] 的 conclusion_batch_sha256 是一份 64 位摘要、控件手里那一份与
   结论里那一份是同一批。交了没有是"画面跟不跟得上"的前提，所以它与"哪一套读数是同一份"一起判：
   三处只要有一样不是同一批就红。

判不了什么：
- “没有会话时导入会开一份新的会话”这一格在本版驱动不出来：窗口与无窗口宿主起来的时候就各持有一份
  0 份模型的空工程，到不了“还没有会话”那一档；本模块没有一条按了会红的路去判它，所以不判（写在
  票面 Comments 的“判不了什么”下面）。
- 导入的具名拒绝（空队列、坏文件）与“一次导入恰好一行账”归 test_60 / test_59；像素与物理归
  装配与物理那一族。
- 真上传那一格（uploads>=1、控件变脏之后真的被画出来）在离屏平台上读不到：那里没有 RHI，台账那一格
  自己报 unavailable(offscreen)，所以本模块判的是“窗口把那一批交到控件上了”（scene_upload 与它那一份
  摘要）。真台账由打包窗口路径那一跑判（probe 的 flush 失败就是它红的方式），不在这一档里。
- 菜单那一行落成哪个算子由能力表（test_199）与 test_59 的菜单表两向对账判；本模块只判按下去发生了什么。
"""
import hashing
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

from test_13_gui_shell import gui_environment  # noqa: E402
from door_support import door  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import model_segments  # noqa: E402
from test_59_window_wiring import action_lines, steps, text_of  # noqa: E402
#   [VIEWPORT] 那一行按具名格读：本模块要的是"窗口交没交那一批"（scene_upload）与它那一份摘要，
#   读法与判同一件事的 test_62 共用一份，不在这里再写第二种。
from test_62_viewport_timeline_binding import identity_cells, identity_problems, viewports  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t281-import-appends")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "collision-pair.pmx")
OTHER = os.path.join(FIXTURES, "collision-pair.b.pmx")
MOTION = os.path.join(FIXTURES, "collision-pair.vmd")
FRAME = 0

ACTION = "mmdm_action_import_pmx"
VMD_ACTION = "mmdm_action_import_vmd"
MENU = "mmdm_menu_file"
ROW_LANDING = "import_model"
REPLACING = "open_project"

#   产品自己写工程文件时的那一格：每一段模型的身份（票 02/03）。
IDENTITY = re.compile(r'"identity": (\d+)')
#   那一批字节的内容摘要：产品自报的 64 位，只答"这是哪一批字节"。
HEX64 = r"[0-9a-f]{64}"
TAG = re.compile(r"^(?P<tag>[A-Z][A-Z0-9-]*) (?P<json>\{.*\})$")

INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT",
              "MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def same_file(reference, asset):
    return os.path.normcase(os.path.realpath(reference)) == os.path.normcase(os.path.realpath(asset))


def resolved_against(project, reference):
    """工程文件里的 reference 是相对它的：按工程文件所在的目录解析，再与那份资产比。"""
    if os.path.isabs(reference):
        return reference
    return os.path.join(os.path.dirname(project), reference)


def the_reference_of(segment, project):
    return resolved_against(project, json.loads(segment)["reference"])


def the_identity_of(segment):
    found = IDENTITY.search(segment)
    if found is None:
        raise AssertionError("the model segment carries no identity: %r" % (segment[:200],))
    return int(found.group(1))


def identity_cell(identity):
    """读数里那张身份牌的形状（产品自己拼的：井号加号）。"""
    return "#" + str(identity)


# ---- 产品面：一次窗口启动，一串调用，每一条按它自己的名字交回读数 ------------------------------


def the_script(calls):
    """一串调用：每一条都按 tag 把自己那份答案交出来（拒绝也交，判据才看得见名字）。"""
    lines = ["import json", "import mmdm", "",
             "def say(tag, payload):",
             "    print(tag + ' ' + json.dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)", "",
             "def call(tag, name, **params):",
             "    try:",
             "        answer = mmdm.invoke_operator(name, **params)",
             "    except BaseException as problem:",
             "        say(tag, {'ran': False, 'said': type(problem).__name__ + ': ' +"
             " str(problem).replace(chr(10), ' ')})",
             "        return",
             "    say(tag, {'ran': True, 'ok': bool(answer.get('ok')), 'data': answer.get('data') or {},",
             "              'log': (answer.get('log') or [''])[0]})", ""]
    for tag, name, params in calls:
        rendered = "".join(", %s=%r" % (key, value) for key, value in sorted(params.items()))
        lines.append("call(%r, %r%s)" % (tag, name, rendered))
    return "\n".join(lines) + "\n"


def run_the_window(label, calls, answers=None):
    source = the_script(calls)
    digest = hashing.sha256_bytes(source.encode("utf-8"))[:16]
    path = work("run-%s-%s.py" % (label, digest))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["MMDM_DATA_DIR"] = os.path.join(TMP, "data-%s-%s" % (label, digest))
    for name in INJECTIONS:
        env.pop(name, None)
    if answers is None:
        env.pop("MMDM_FILE_DIALOG_ANSWERS", None)
    else:
        env["MMDM_FILE_DIALOG_ANSWERS"] = answers
    os.makedirs(TMP, exist_ok=True)
    proc = subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env)
    reading = {"rc": proc.returncode, "blob": text_of(proc), "calls": calls}
    reading["steps"] = steps(proc)
    tagged = {}
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is not None:
            tagged[match.group("tag")] = json.loads(match.group("json"))
    reading["said"] = tagged
    reading["rows"] = action_lines(proc)
    reading["viewports"] = viewports(proc)
    return reading


def one_step(reading, index):
    found = [step for step in reading["steps"] if int(step["index"]) == index]
    if len(found) != 1:
        raise AssertionError("this run printed %d [STEP] line(s) for call #%d, not one:\n%s"
                             % (len(found), index, reading["blob"][-2500:]))
    return found[0]


def said(reading, tag):
    if tag not in reading["said"]:
        raise AssertionError("this run answered nothing for %r:\n%s" % (tag, reading["blob"][-2500:]))
    return reading["said"][tag]


def cells(reading, tag):
    answer = said(reading, tag)
    if not answer.get("ran"):
        raise AssertionError("the call behind %r did not run: %r\n%s"
                             % (tag, answer.get("said"), reading["blob"][-2500:]))
    return answer["data"]


def gizmo_report(name, model):
    report = work(name + ".gizmo.json")
    env = dict(os.environ)
    for injection in INJECTIONS:
        env.pop(injection, None)
    proc = subprocess.run([CLI, "gizmo_dump", "--model", model, "--frame", str(FRAME), "--profile", "none",
                           "--output", report, "--op", "pick:640,400"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env)
    if proc.returncode != 0 or not os.path.isfile(report):
        raise AssertionError("the model-name reading this module's setup needs cannot be produced:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        return json.load(handle)


# ---- 那几格：谁判都读同一份 ----------------------------------------------------------------


def the_import_that_added_one(step, landed, instances, index, name=None):
    """这一步是不是“加了一份”：报的正是窗口那一行落的那个入口，state 与答案点名身份与模型数。

    期望值由调用者从读数与盘上字节里取（导入后几条），这里只对账。哪一条分支真的跑了看的是
    state 那几格（换一份会换掉整个会话：模型数与撤销栈都从头来）与答案点名的身份 / 模型数 ——
    换一份那条路的答案两者都不点。
    """
    problems = []
    if step["ok"] != "1" or step["status"] != "ok":
        problems.append("the press on that row did not conclude green: %s" % step["raw"])
    if step["action"] != ACTION:
        problems.append("that step belongs to the action %r and not to %r: %s"
                        % (step["action"], ACTION, step["raw"]))
    if step["command"] != ROW_LANDING:
        problems.append("the answer reports command=%r and not %r (the window's row ran the entry that decides"
                        " between 'one more' and 'a session of its own'): %s"
                        % (step["command"], ROW_LANDING, step["raw"]))
    if landed != ROW_LANDING:
        problems.append("the answer's landed cell says %r and not %r: %s" % (landed, ROW_LANDING, step["raw"]))
    state = step["state_fields"]
    if state.get("instances") != str(instances):
        problems.append("the step's own state cell says instances=%r, and the scene holds %d model instance(s): %s"
                        % (state.get("instances"), instances, step["raw"]))
    if state.get("model_index") != str(index):
        problems.append("the step's own state cell says model_index=%r, and the added model is model %d: %s"
                        % (state.get("model_index"), index, step["raw"]))
    if ("model %d" % index) not in step["message"]:
        problems.append("the answer does not name the instance it landed on ('model %d'): %s"
                        % (index, step["raw"]))
    if ("%d model instance" % instances) not in step["message"]:
        problems.append("the answer does not name the model count after the import ('%d model instance'): %s"
                        % (instances, step["raw"]))
    if name is not None and name not in step["message"] and "the current model is the added one" not in step["message"]:
        problems.append("the answer names neither the current model %r nor the added one as the current model: %s"
                        % (name, step["raw"]))
    return problems


def the_window_was_handed_a_batch(step, viewport, instances):
    """这一步之内窗口有没有把那一批字节交到控件上：三处说的是不是同一批。

    期望值不在这里算：身份与摘要都是产品这一步自己报的（[STEP] 的 upload、[VIEWPORT] 的 conclusion_*），
    控件手里那一份是同一行报的读数。这里判的是"有"与"三处同一批"。
    """
    problems = []
    upload = step["upload"]
    if upload in ("", "-"):
        problems.append("the step reports no batch identity (upload=%r): the import left the session a model and"
                        " nothing to draw" % (upload,))
    else:
        problems.extend(identity_problems(upload))
        if identity_cells(upload).get("instances") != str(instances):
            problems.append("the batch identity %r does not carry the %d model instance(s) the scene holds after"
                            " this import" % (upload, instances))
    digest = viewport.get("conclusion_batch_sha256") or "-"
    if re.match(r"^%s$" % HEX64, digest) is None:
        problems.append("the window reports no content digest for this batch (conclusion_batch_sha256=%r):"
                        " there is no batch of bytes to draw" % (digest,))
    if viewport.get("scene_upload") in (None, "", "-"):
        problems.append("the viewport widget holds no batch (scene_upload=%r): the window did not hand this frame"
                        " over, so there is nothing it could upload" % (viewport.get("scene_upload"),))
    elif viewport.get("scene_upload") != viewport.get("conclusion_upload"):
        problems.append("the batch the widget holds (%r) and the batch of the conclusion (%r) are not the same one"
                        % (viewport.get("scene_upload"), viewport.get("conclusion_upload")))
    elif upload not in ("", "-") and viewport.get("conclusion_upload") != upload:
        problems.append("the conclusion hands over the batch %r while this step reports %r"
                        % (viewport.get("conclusion_upload"), upload))
    return problems


def the_first_segment_did_not_move(before_path, after_path, asset):
    """第一段（导入之前就在的那一份）逐字节相同：身份、reference、动作、位置都在这一段里。"""
    before, after = model_segments(before_path), model_segments(after_path)
    problems = []
    if len(before) != 1:
        problems.append("the baseline document holds %d model object(s), not one" % len(before))
    if len(after) != 2:
        problems.append("after the import the document holds %d model object(s), and the scene holds 2"
                        % len(after))
        return problems
    if before and before[0] != after[0]:
        problems.append("the model that was there before the import is not the same bytes any more:\n"
                        " before %r\n  after %r" % (before[0][:400], after[0][:400]))
    if not same_file(the_reference_of(after[0], after_path), asset):
        problems.append("the first segment's reference resolves to %r, and that model is %r"
                        % (the_reference_of(after[0], after_path), asset))
    return problems


class TheImportRowAppendsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.names = {"first": gizmo_report("name-first", MODEL)["model_name"],
                     "other": gizmo_report("name-other", OTHER)["model_name"]}
        if cls.names["first"] == cls.names["other"]:
            raise AssertionError("the two assets carry the same model name (%r): the name cell cannot tell the two"
                                 " models apart" % (cls.names["first"],))
        cls.main = cls.the_scene_that_already_holds_one()
        cls.empty = cls.the_empty_project()
        cls.twice = cls.the_same_pmx_twice()

    # ---- 那三跑：每跑一次窗口，一串调用 ------------------------------------------------

    @classmethod
    def the_scene_that_already_holds_one(cls):
        cls.main_before = work("main-before.project.json")
        cls.main_after = work("main-after.project.json")
        cls.main_undone = work("main-undone.project.json")
        calls = [(name, name, params) for name, params in door(MODEL)] + [
                 ("MOTION", "open_motion", {"path": MOTION}),
                 ("SAVE-BEFORE", "save_project", {"path": cls.main_before}),
                 ("BEFORE", "state", {}),
                 ("IMPORT", "trigger_action", {"action": ACTION}),
                 ("AFTER", "state", {}),
                 ("SAVE-AFTER", "save_project", {"path": cls.main_after}),
                 ("UNDO", "undo", {}),
                 ("UNDONE", "state", {}),
                 ("SAVE-UNDONE", "save_project", {"path": cls.main_undone})]
        return run_the_window("main", calls, answers=OTHER)

    @classmethod
    def the_empty_project(cls):
        cls.empty_after = work("empty-after.project.json")
        calls = [("BEFORE", "state", {}),
                 ("IMPORT", "trigger_action", {"action": ACTION}),
                 ("AFTER", "state", {}),
                 ("SAVE-AFTER", "save_project", {"path": cls.empty_after}),
                 ("MOTION", "trigger_action", {"action": VMD_ACTION}),
                 ("MOTION-AFTER", "state", {})]
        return run_the_window("empty", calls, answers=";".join([OTHER, MOTION]))

    @classmethod
    def the_same_pmx_twice(cls):
        cls.twice_after = work("twice-after.project.json")
        calls = [("BEFORE", "state", {}),
                 ("IMPORT-ONE", "trigger_action", {"action": ACTION}),
                 ("AFTER-ONE", "state", {}),
                 ("IMPORT-TWO", "trigger_action", {"action": ACTION}),
                 ("AFTER-TWO", "state", {}),
                 ("SAVE-AFTER", "save_project", {"path": cls.twice_after})]
        return run_the_window("twice", calls, answers=";".join([MODEL, MODEL]))

    def green(self, reading, what):
        self.assertEqual(reading["rc"], 0, "the %s run is not green (rc=%r):\n%s"
                         % (what, reading["rc"], reading["blob"][-3000:]))

    def test_the_file_row_lands_on_the_entry_that_appends(self):
        self.green(self.main, "main")
        row = self.main["rows"].get(ACTION)
        self.assertIsNotNone(row, "the window reports no File menu row named %s (its rows are: %s)"
                             % (ACTION, ", ".join(sorted(self.main["rows"]))))
        self.assertEqual(row["menu"], MENU, row)
        self.assertEqual(row["command"], ROW_LANDING,
                         "the File menu's import-PMX row lands on %r and not on %r (the entry that appends one"
                         " model to the pool): %r" % (row["command"], ROW_LANDING, row))

    # ---- 一、场景已有一份模型：数 1 -> 2，第一份一个字节不动，当前模型是新的那一份 ------------

    def test_importing_into_a_scene_that_holds_one_adds_the_second(self):
        self.green(self.main, "main")
        before, after = cells(self.main, "BEFORE"), cells(self.main, "AFTER")
        self.assertTrue(before.get("has_session"), "the premise is a session: %r" % (before,))
        self.assertEqual(before.get("instances"), 1, "the premise is a scene with one model: %r" % (before,))
        self.assertEqual(before.get("model_name"), self.names["first"],
                         "the premise is the model %r: %r" % (self.names["first"], before))
        segments = model_segments(self.main_after)
        added_identity = the_identity_of(segments[1]) if len(segments) == 2 else 0
        step = one_step(self.main, 5)
        landed = said(self.main, "IMPORT").get("data", {}).get("landed")
        problems = the_import_that_added_one(step, landed, 2, 1, self.names["other"])
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(after.get("instances"), 2, "after the import the reading says instances=%r: %r"
                         % (after.get("instances"), after))
        self.assertEqual(after.get("model_index"), 1, "after the import the current model is %r: %r"
                         % (after.get("model_index"), after))
        self.assertEqual(after.get("model_name"), self.names["other"],
                         "after the import the current model is named %r, and the imported asset is %r: %r"
                         % (after.get("model_name"), self.names["other"], after))
        self.assertEqual(after.get("model_identity"), identity_cell(added_identity),
                         "the reading names the current model %r, and the identity the product wrote into the"
                         " document's second segment is %r: %r"
                         % (after.get("model_identity"), identity_cell(added_identity), after))
        self.assertNotEqual(after.get("model_identity"), before.get("model_identity"),
                            "the two models carry the same identity (%r): %r"
                            % (after.get("model_identity"), after))
        self.assertTrue(same_file(after.get("model_reference") or "", OTHER),
                        "the current model's reference is %r, and the imported file is %r"
                        % (after.get("model_reference"), OTHER))

    def test_the_model_that_was_there_keeps_its_bytes_and_the_added_one_is_the_second(self):
        self.green(self.main, "main")
        problems = the_first_segment_did_not_move(self.main_before, self.main_after, MODEL)
        self.assertEqual(problems, [], "\n".join(problems))
        segments = model_segments(self.main_after)
        self.assertTrue(same_file(the_reference_of(segments[1], self.main_after), OTHER),
                        "the second segment's reference resolves to %r, and the imported file is %r"
                        % (the_reference_of(segments[1], self.main_after), OTHER))
        self.assertNotEqual(the_identity_of(segments[0]), the_identity_of(segments[1]),
                            "the two segments carry the same identity: %r"
                            % ([the_identity_of(segment) for segment in segments],))

    # ---- 二、空工程：得到一份，仍是原来那一份会话 --------------------------------------------

    def test_importing_into_an_empty_project_gives_one_model_in_the_same_session(self):
        self.green(self.empty, "empty")
        before, after = cells(self.empty, "BEFORE"), cells(self.empty, "AFTER")
        self.assertTrue(before.get("has_session"),
                        "the premise is the empty project the program starts on: %r" % (before,))
        self.assertEqual(before.get("instances"), 0, "the premise is 0 models: %r" % (before,))
        self.assertFalse(before.get("has_model"), "the premise is a scene with no model: %r" % (before,))
        step = one_step(self.empty, 1)
        landed = said(self.empty, "IMPORT").get("data", {}).get("landed")
        problems = the_import_that_added_one(step, landed, 1, 0, self.names["other"])
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(after.get("has_session"),
                        "after the import the reading says there is no session (%r): the model went into the"
                        " project that was there, it did not open a session" % (after,))
        self.assertEqual(after.get("instances"), 1, "after the import the reading says instances=%r: %r"
                         % (after.get("instances"), after))
        self.assertEqual(after.get("undo_depth"), before.get("undo_depth") + 1,
                         "one import into the empty project has to land exactly one undo entry: the stack went"
                         " %r -> %r (a session opened anew starts at 0)"
                         % (before.get("undo_depth"), after.get("undo_depth")))
        #   这一份进来之后会话才认得"我的模型是哪一个"：下一行（导入 VMD）就挂在那一格上。
        motion = one_step(self.empty, 4)
        self.assertEqual((motion["ok"], motion["status"]), ("1", "ok"),
                         "right after the import into the empty project the File menu's import-VMD row was"
                         " refused, so the session does not know which model it holds: %s" % motion["raw"])
        self.assertEqual(motion["action"], VMD_ACTION, motion["raw"])
        self.assertTrue(cells(self.empty, "MOTION-AFTER").get("has_motion"),
                        "the motion row concluded green and the reading says there is no motion: %r"
                        % (cells(self.empty, "MOTION-AFTER"),))
        segments = model_segments(self.empty_after)
        self.assertEqual(len(segments), 1, "the document holds %d model object(s), not one" % len(segments))
        self.assertTrue(same_file(the_reference_of(segments[0], self.empty_after), OTHER),
                        "that segment's reference resolves to %r, and the imported file is %r"
                        % (the_reference_of(segments[0], self.empty_after), OTHER))
        self.assertEqual(after.get("model_identity"), identity_cell(the_identity_of(segments[0])),
                         "the reading names the current model %r and the document's one segment carries %r: %r"
                         % (after.get("model_identity"), identity_cell(the_identity_of(segments[0])), after))

    def test_the_first_import_hands_the_window_a_batch_within_that_step(self):
        self.green(self.empty, "empty")
        before = cells(self.empty, "BEFORE")
        self.assertEqual(before.get("instances"), 0, "the premise is an empty project: %r" % (before,))
        step = one_step(self.empty, 1)
        viewport = self.empty["viewports"].get(1)
        self.assertIsNotNone(viewport, "the probe printed no [VIEWPORT] line for the import step:\n%s"
                             % self.empty["blob"][-2500:])
        problems = the_window_was_handed_a_batch(step, viewport, 1)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + step["raw"] + "\n" + viewport["raw"])
        self.assertEqual(viewport["conclusion_frame"], str(FRAME),
                         "the batch handed over belongs to another frame: %s" % viewport["raw"])
        #   同一行按在一个已经有模型的场景上（第二份）也一样：那一步之内控件手里就是两份实例的那一批。
        added = one_step(self.main, 5)
        two = self.main["viewports"].get(5)
        self.assertIsNotNone(two, "the probe printed no [VIEWPORT] line for the import step of the run that"
                             " already held one model:\n%s" % self.main["blob"][-2500:])
        problems = the_window_was_handed_a_batch(added, two, 2)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + added["raw"] + "\n" + two["raw"])
        #   "交出去了"不是这一段自己说了算的读数：同一份判词喂一条改坏的读数必须红。
        self.assertTrue(the_window_was_handed_a_batch(step, dict(viewport, scene_upload="-"), 1),
                        "a widget that holds no batch went green => this criterion cannot tell a hand-over from"
                        " a frame nobody handed over")
        self.assertTrue(the_window_was_handed_a_batch(step, dict(viewport, conclusion_batch_sha256="-"), 1),
                        "a step with no content digest went green => the digest cell is not judged")

    # ---- 三、一次导入一个事务：撤销一次回到导入之前 ------------------------------------------

    def test_one_undo_takes_the_added_model_back_out(self):
        self.green(self.main, "main")
        before, undone = cells(self.main, "BEFORE"), cells(self.main, "UNDONE")
        undo = one_step(self.main, 8)
        self.assertEqual((undo["ok"], undo["status"]), ("1", "ok"), undo["raw"])
        self.assertEqual(undone.get("instances"), 1, "after one undo the reading says instances=%r: %r"
                         % (undone.get("instances"), undone))
        self.assertEqual(undone.get("model_index"), before.get("model_index"),
                         "after one undo the current model is %r, and it was %r before the import"
                         % (undone.get("model_index"), before.get("model_index")))
        self.assertEqual(undone.get("model_identity"), before.get("model_identity"),
                         "after one undo the current model's identity is %r, and it was %r"
                         % (undone.get("model_identity"), before.get("model_identity")))
        self.assertEqual(undone.get("model_name"), self.names["first"],
                         "after one undo the current model is named %r, and it was %r"
                         % (undone.get("model_name"), self.names["first"]))
        self.assertEqual(undone.get("undo_cursor"), before.get("undo_cursor"),
                         "undoing the import did not walk the cursor back to where it started: %r -> %r"
                         % (before.get("undo_cursor"), undone.get("undo_cursor")))
        self.assertEqual(read_bytes(self.main_undone), read_bytes(self.main_before),
                         "after one import and one undo the document is not the one before the import:\n"
                         " before %r\n  after %r"
                         % (read_bytes(self.main_before)[:400], read_bytes(self.main_undone)[:400]))

    # ---- 四、同一份 PMX 两次：两份实例、两个身份 ----------------------------------------------

    def test_the_same_pmx_twice_is_two_instances_with_two_identities(self):
        self.green(self.twice, "twice")
        one, two = cells(self.twice, "AFTER-ONE"), cells(self.twice, "AFTER-TWO")
        self.assertEqual(one.get("instances"), 1, "the first press gave %r model instance(s): %r"
                         % (one.get("instances"), one))
        self.assertEqual(two.get("instances"), 2, "the second press gave %r model instance(s): %r"
                         % (two.get("instances"), two))
        self.assertEqual(two.get("model_index"), 1, "after the second press the current model is %r: %r"
                         % (two.get("model_index"), two))
        self.assertNotEqual(one.get("model_identity"), two.get("model_identity"),
                            "one and the same PMX imported twice landed on the same identity (%r): the pool hands"
                            " out numbers, it does not de-duplicate by path: %r"
                            % (two.get("model_identity"), two))
        segments = model_segments(self.twice_after)
        self.assertEqual(len(segments), 2, "the document holds %d model object(s), not two" % len(segments))
        for index, segment in enumerate(segments):
            self.assertTrue(same_file(the_reference_of(segment, self.twice_after), MODEL),
                            "segment %d's reference resolves to %r, and both presses were about %r"
                            % (index, the_reference_of(segment, self.twice_after), MODEL))
        self.assertNotEqual(the_identity_of(segments[0]), the_identity_of(segments[1]),
                            "the document carries the same identity twice: %r"
                            % ([the_identity_of(segment) for segment in segments],))
        self.assertEqual(two.get("model_identity"), identity_cell(the_identity_of(segments[1])),
                         "the reading names the current model %r and the document's second segment carries %r: %r"
                         % (two.get("model_identity"), identity_cell(the_identity_of(segments[1])), two))
        second = one_step(self.twice, 3)
        self.assertEqual(second["action"], ACTION, second["raw"])
        self.assertEqual(second["command"], ROW_LANDING, second["raw"])
        self.assertEqual(said(self.twice, "IMPORT-TWO").get("data", {}).get("landed"), ROW_LANDING,
                         "the second press answered %r"
                         % (said(self.twice, "IMPORT-TWO").get("data", {}),))

    # ---- 五、反证：判据自己能被改坏的读数判红 ------------------------------------------------

    def test_a_doctored_reading_is_caught(self):
        self.green(self.main, "main")
        step = one_step(self.main, 5)
        landed = said(self.main, "IMPORT").get("data", {}).get("landed")
        self.assertEqual(the_import_that_added_one(step, landed, 2, 1, self.names["other"]), [])
        #   把整个会话换掉的那条路（open_project）报的 command 与 landed 都不是这一行落到的那个入口。
        opened = dict(step)
        opened["command"] = REPLACING
        self.assertTrue(any("command" in problem
                            for problem in the_import_that_added_one(opened, landed, 2, 1, self.names["other"])),
                        "a step that reports command=%s went green => this criterion cannot tell the"
                        " window's entry from the one that replaces the session" % REPLACING)
        self.assertTrue(any("landed" in problem
                            for problem in the_import_that_added_one(step, REPLACING, 2, 1, self.names["other"])),
                        "a landed cell that says %s went green" % REPLACING)
        no_identity = dict(step)
        no_identity["message"] = "opening model 'x': model name 'y', 3 bones; there is no motion yet"
        problems = the_import_that_added_one(no_identity, landed, 2, 1, self.names["other"])
        self.assertTrue(any("model 1" in problem or "model count" in problem for problem in problems),
                        "an answer that names neither the identity it landed on nor the model count went green:"
                        " %r" % (problems,))
        self.assertTrue(any("instances" in problem
                            for problem in the_import_that_added_one(step, landed, 1, 0, self.names["other"])),
                        "an import that left one model went green => the model count is not judged")
        segments = model_segments(self.main_after)
        doctored = json.loads(segments[0])
        doctored["reference"] = OTHER
        swapped = work("doctored-swapped.project.json")
        with open(swapped, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(read_text(self.main_after).replace(segments[0], json.dumps(doctored)))
        self.assertTrue(the_first_segment_did_not_move(self.main_before, swapped, MODEL),
                        "a document whose first model was swapped for another asset went green: the bytes of the"
                        " model that was there are not judged")


if __name__ == "__main__":
    unittest.main(verbosity=2)
