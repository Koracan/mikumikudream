#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起两个真窗口进程（一个 python 脚本窗口、一个控制端口窗口），上传账只有真窗口才有，
#   所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 13：上传账常驻一格"这一拍蒙了几次"。

判的都是产品自报的读数：上传账那条具名读数自己的答案（它答的那几格）、同一跑里状态那一份的实例数，
以及窗口自己有没有真的上传过。不读源码文本，不读墙钟，不看这台机器有多忙。

四条判据：

一、"一拍里一条上传记录也没有"时账里仍报出"蒙了几次"。现场是一个真窗口（platform=windows）而一块也没
   上传过：产品的组合后端被点名成视口没有声明的那一个，视口按自己的规矩拒绝在另一个后端上装作成功
   （"the viewport never pretends success on ANOTHER backend"），于是这一跑 uploads=0。同一串操作在
   一块真的上传过的窗口上跑一遍，两边的数字必须一样 —— 蒙皮次数不因为 GPU 收没收到而变。
二、账里的"蒙了几次"只有一个合计：答案的 JSON 里只有一个格叫 skin_count（合计），那句人读的话里只有
   一处 skin_count=；逐模型那几格叫 skin_count_by_model，是一条数组，它的和就是合计。反证是把一份第二个名字
   （skins，同一个合计的第二种叫法）塞进同一份答案里，判词必须红。
   这一条在票 01 被改过形（见下面"改形的理由"）。
三、装配每拍清零、每蒙一份加一：一份模型的一拍读 1（不是 2、3），两份模型的一拍读 2（不是 4、6），
   而状态那一份说这一跑真的有两条实例。票 01 起同一条判据还读逐模型那一格：它有几行就说明场景有几份模型、
   每一行是 0 或 1（一份模型一拍顶多蒙一次），而它的和必须等于合计（合计就是今天那个整批数）。
四、一拍不重蒙（窗口侧，判据本身不改）：姿态没变的那一拍不再交一批、也不再多蒙一次 —— 上传记录不
   增长，账上那一格也不增长（重蒙一次就会翻倍）。

反证（产品级）：把装配里"这一拍先清零"那一句拿去，第三条必红 —— 每拍都从上一拍的数接着加。

改形的理由（票 01，按 docs/agents/test-disciplines.md §0.4）

原来判什么：答案的 JSON 里"名字带 skin 的格恰好一个"、那句人读的话里 "skin_count=" 恰好一处 —— 也就是
"蒙了几次"这件事在产品里只有一个名字、只印一次。
改成判什么：合计仍然只有一个名字（skin_count）与一处印出来；逐模型那几格有自己的名字（skin_count_by_model），
它是数组、行数等于场景里的模型数、每行 0 或 1、和等于合计。skins 这种"同一个合计的第二个名字"仍然红。
为什么不是弱化：这一格原来的职责是"合计没有第二个来源"，它一字未动地保住了（计数与印出来两处都判）；
新增的是它旁边多了一族不同的事实（逐模型各几格），它们必须与合计对得上，于是判得比原来多一样。
改动来自票 01 的产品面（票面第 3 条：视口账那一格改成"逐模型各一格 + 合计"），不是为了让一条红变绿。

判不了什么

- 不判渲染后端之间谁多蒙了一次（那是别的票的地盘）。
- 一格里没有"这是哪一拍"的编号：这个数说的是窗口手上那一批（装配交下来的那一份场景）蒙了几次，
  所以一拍没交新的一批时它仍是那一批的数（第四条判的正是"没重蒙"，不是"归零"）。
- 没有会话的窗口（刚起来、什么都没装）答的 0 是装配计数自己的零，不是"拍了一次也没蒙"的读数；
  本模块不判那一种现场。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from door_support import door, door_script  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_another_identity)
from control_port_support import Port, run_code  # noqa: E402

import tmp_root  # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t272-ledger-skin-count")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
#   两条实例那一臂：同一份资产放两份（同一条动作能同时推动两份，于是"每蒙一份加一"有 2 可读）。
TWO_INSTANCES_SHIFT = "2.5"
#: 复制出来的那一份要换一个身份：工程文件按身份认模型，重号会被装载按名拒绝，"两份实例"这件事本身
#: 就不成立（这一臂要读的"每蒙一份加一"也就无从读起）。
SECOND_INSTANCE_IDENTITY = 2
#   现场串里的帧号：5 与 9 都在这条动作的键域里，同帧重复一次是第四条要的"姿态没变的一拍"。
FIRST_FRAME = 5
SECOND_FRAME = 9
#   产品自己的那个旋钮：组合后端点成视口没有声明的那一个，视口拒绝在别的后端上装作成功 -> 这一跑零上传。
NO_UPLOAD_ENV = {"QT_QPA_PLATFORM": "windows", "QT_WIDGETS_RHI_BACKEND": "opengl"}
INJECTIONS = ("MMDM_TIMELINE_TIME_BASE", "MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND")
#: 那句人读的话里"蒙了几次"只有一处：这一格的名字就是产品自己印的那一个。
SKIN_CELL = re.compile(r"skin_count=(?P<count>\d+)")

MARK = "T272 "
TAG = re.compile(r"^" + MARK + r"(?P<tag>[A-Z-]+) (?P<name>\S+) (?P<json>\{.*\})$")

SCRIPT = r"""
import json
import mmdm


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get('data')
    return data if isinstance(data, dict) else {}


def say(tag, name, payload):
    print(@MARK@ + tag + " " + name + " " + json.dumps(payload, sort_keys=True))


def ledger():
    try:
        answer = mmdm.invoke_operator('viewport_ledger')
        cells = dict(answer.get('data') or {})
        cells['ok'] = bool(answer.get('ok'))
        cells['lines'] = list(answer.get('log') or [])
        return cells
    except Exception as problem:
        result = getattr(problem, 'result', None) or {}
        cells = dict(result.get('data') or {})
        cells['ok'] = False
        cells['refused'] = str(problem)
        cells['lines'] = list(result.get('log') or [])
        return cells


def state():
    cells = named('state')
    return {"instances": cells.get('instances'), "frame": cells.get('frame'),
            "has_model": cells.get('has_model')}


def step(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
        return {"ok": bool(answer.get('ok')), "message": " ".join(answer.get('log') or [])[:200]}
    except Exception as problem:
        return {"ok": False, "message": str(problem)}


@DOOR@
#   点名外观一次：产品今天保证"没人点名外观之前这扇窗口一批都不装配、一批都不交"，而被驱动那一侧交的是
#   手里那一批的下一拍 —— 所以"这一拍上传了几次"要有得读，得先有人点名要过画面。打开夹具本身不是点名。
say("SAID", "named", step('flush'))
say("STATE", "one-model", state())
for name, frame in (("one-model-beat-1", @FIRST_FRAME@), ("one-model-beat-2", @FIRST_FRAME@),
                    ("one-model-beat-3", @SECOND_FRAME@)):
    say("SAID", name, step('set_frame', frame=frame))
    say("LEDGER", name, ledger())
say("SAID", "project", step('open_project', path=@PROJECT@))
say("STATE", "two-models", state())
say("LEDGER", "two-models-opened", ledger())
for name, frame in (("two-models-beat-1", @FIRST_FRAME@), ("two-models-beat-2", @FIRST_FRAME@),
                    ("two-models-beat-3", @SECOND_FRAME@)):
    say("SAID", name, step('set_frame', frame=frame))
    say("LEDGER", name, ledger())
"""


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def one_model_project():
    """一份模型加一条动作的工程：两条实例那一臂就是在这份文字上再放一份同样的模型。"""
    project = work("one-model.project.json")
    proc = run_cli("timeline_dump", "--model", MODEL, "--motion", MOTION, "--profile", "none",
                   "--scrub", "0", "--output", work("one-model.timeline.json"),
                   "--project-save", project)
    if proc.returncode != 0 or not os.path.isfile(project):
        raise AssertionError("the two-instance setup needs a project and the product would not write one:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    return project


def two_instances_of(project):
    """同一份工程里放两份同样的模型：reference 一个字不改，只把它们沿 x 挪开。"""
    with open(project, encoding="utf-8") as handle:
        text = handle.read()
    segments = model_segments(project)
    if len(segments) != 1:
        raise AssertionError("the setup project holds %d model object(s), not 1" % len(segments))
    segment = segments[0]
    shifted = segment.replace('"translation": [0, 0, 0]',
                              '"translation": [%s, 0, 0]' % TWO_INSTANCES_SHIFT, 1)
    if shifted == segment:
        raise AssertionError("the copied model segment did not move: the two instances would sit on top of"
                             " each other and the arm could not tell them apart")
    renamed = with_another_identity(shifted, SECOND_INSTANCE_IDENTITY)
    if renamed == shifted:
        raise AssertionError("the copied model segment carries no identity to change: two instances sharing"
                             " one number are not two instances (the load refuses them by name)")
    shifted = renamed
    end = text.index(segment) + len(segment)
    target = work("two-instances.project.json")
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + shifted + text[end:])
    return target


def write_script(project):
    path = work("the-ledger-keeps-the-skin-count.py")
    body = (SCRIPT.replace("@MARK@", repr(MARK)).replace("@DOOR@", door_script(MODEL, MOTION))
            .replace("@PROJECT@", repr(os.path.relpath(project, ROOT)))
            .replace("@FIRST_FRAME@", str(FIRST_FRAME)).replace("@SECOND_FRAME@", str(SECOND_FRAME)))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_the_window(project):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "windows"
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, "python", "--script", write_script(project)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


def ask(port, operator, **params):
    return run_operator(port, operator, params)


def run_the_no_upload_window():
    """真窗口、一块也没上传过的现场：一串操作之后读一次账（这是本次唯一一次读账）。"""
    port = Port(env=NO_UPLOAD_ENV, label="t272-no-upload")
    try:
        for operator, params in door(MODEL, MOTION):
            said = ask(port, operator, **params)
            if not said.get("ok"):
                raise AssertionError("this window will not run the door's %s call, so nothing is assembled:\n%r"
                                     % (operator, said.get("text")))
        said = ask(port, "set_frame", frame=FIRST_FRAME)
        if not said.get("ok"):
            raise AssertionError("this window will not stand on frame %d:\n%r"
                                 % (FIRST_FRAME, said.get("text")))
        #   具名 flush 是"要画面"的那一条：这一臂要的是"手里有一批、但一次也没上传过"那一格，
        #   所以先点名要一次画面（没人点名之前这扇窗口一批都不装配、一批都不交）。
        named = ask(port, "flush")
        if not named.get("ok"):
            raise AssertionError("this window will not let the picture catch up after the appearance was named:"
                                 "\n%r" % (named.get("text"),))
        answer = ask(port, "viewport_ledger")
        return {"answer": answer, "data": answer.get("data") or {},
                "text": answer.get("text") or "", "lines": list(answer.get("log") or [])}
    finally:
        port.close()


_RUN = []


def the_run():
    if not _RUN:
        project = two_instances_of(one_model_project())
        proc = run_the_window(project)
        if proc.returncode != 0:
            raise AssertionError("the window script ended rc=%d, so the beats this module judges never ran: %s"
                                 % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""), 2400)))
        _RUN.append({"proc": proc, "readings": readings(proc)})
    return _RUN[0]


def readings(proc):
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is None:
            continue
        out[(match.group("tag"), match.group("name"))] = json.loads(match.group("json"))
    return out


def the_run_text(limit=2400):
    proc = the_run()["proc"]
    joined = " / ".join(line.strip() for line in ((proc.stdout or "") + (proc.stderr or "")).splitlines()
                        if line.strip())
    return joined[:limit]


def payload(tag, name):
    found = the_run()["readings"].get((tag, name))
    if found is None:
        raise AssertionError("the window script printed no %r reading for %r: %s" % (tag, name, the_run_text()))
    return found


def ledger(name):
    return payload("LEDGER", name)


def number(reading, key, where):
    value = reading.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise AssertionError("%s: the ledger carries no %r cell (it reads %r): %s"
                             % (where, key, value, json.dumps(reading)))
    return value


def a_reading(answer, where):
    """一份答案是不是读数：被拒的那一份只带"这一跑没有读数"，所以这一条先问它答没答。"""
    if not answer.get("ok"):
        return ["%s: the upload ledger answered no reading%s: %s"
                % (where, " (refused)" if answer.get("refused") else "", fold(answer.get("refused") or
                                                                              answer.get("text") or
                                                                              answer.get("lines")))]
    return []


def fold(text, limit=600):
    if isinstance(text, list):
        text = " / ".join(str(line) for line in text)
    return " / ".join(line.strip() for line in str(text or "").splitlines() if line.strip())[:limit]


#   票 10 加了两族带 skin 的格：静置那一半的蒙皮属性流建了几条缓冲、传了多少字节
#   （created_skin_attribute_buffers / uploaded_skin_attribute_bytes）。它们答的是那条**属性流**的
#   新建与字节，不是"这一拍蒙了几次"的第二种叫法，所以判"合计只有一个名字"时按后缀把它们排掉；
#   计数那一族（skin_count / skin_count_by_model）仍然只许有两个名字。
SKIN_STREAM_SUFFIXES = ("_bytes", "_buffers")


def cell_names(data):
    return sorted(name for name in data.keys()
                  if "skin" in name.lower() and not name.lower().endswith(SKIN_STREAM_SUFFIXES))


#   票 01 起账里有两族与蒙皮计数有关的格：合计那一格（skin_count）与逐模型那一格（skin_count_by_model）。
#   合计仍然只有一个名字；逐模型那一格是一条数组。除这两格之外的任何计数名字都是同一个数的第二种叫法。
SKIN_CELLS = ("skin_count", "skin_count_by_model")


def one_number_problems(answer, where):
    """二：合计只有一个名字、一处印出来；逐模型那一格是它旁边另一件事，不是合计的第二个名字。"""
    problems = a_reading(answer, where)
    if problems:
        return problems
    names = cell_names(answer)
    if sorted(names) != sorted(SKIN_CELLS):
        problems.append("%s: the answer names the skin cells %r (expected exactly %r: the batch total and the"
                        " per-model rows, and no second name for either)"
                        % (where, names, list(SKIN_CELLS)))
    fragments = SKIN_CELL.findall(fold(answer.get("lines")) + " " + fold(answer.get("refused")))
    if len(fragments) != 1:
        problems.append("%s: the answer prints skin_count= %d time(s) (expected exactly 1): the number of"
                        " times the assembly skinned this beat is one fact and has to be printed once"
                        % (where, len(fragments)))
    return problems


def per_model_problems(answer, expected_rows, where):
    """票 01 新增的那一格：逐模型各几行、每行 0 或 1、行数等于场景里的实例数、和等于合计。"""
    problems = []
    rows = answer.get("skin_count_by_model")
    if not isinstance(rows, list):
        return ["%s: the ledger carries no skin_count_by_model rows (it reads %r): how many times the assembly"
                " skinned each model cannot be read at all" % (where, rows)]
    if len(rows) != expected_rows:
        problems.append("%s: skin_count_by_model carries %d row(s) for %d instance(s): one row per model"
                        % (where, len(rows), expected_rows))
    for index, row in enumerate(rows):
        if isinstance(row, bool) or not isinstance(row, int):
            problems.append("%s: skin_count_by_model[%d] is %r, not a whole number" % (where, index, row))
        elif row not in (0, 1):
            problems.append("%s: skin_count_by_model[%d]=%d: one model is skinned at most once per beat"
                            % (where, index, row))
    got = number(answer, "skin_count", where)
    summed = sum(row for row in rows if isinstance(row, int) and not isinstance(row, bool))
    if summed != got:
        problems.append("%s: skin_count=%d and the per-model rows sum to %d: the batch number is the sum of the"
                        " rows, not a second count beside them" % (where, got, summed))
    return problems


def beats_problems(cells_by_name, expected, where):
    """三：每拍都从零开始数，每蒙一份加一：每一拍都该是 expected，而不是 expected 的累加。"""
    problems = []
    for name, reading in cells_by_name:
        got = number(reading, "skin_count", "%s (%s)" % (where, name))
        if got != expected:
            problems.append("%s at %r: the ledger says the assembly skinned %d time(s), expected %d: every beat"
                            " starts the count from zero and adds one per skinned model (an accumulation would"
                            " read %d, %d, ...)" % (where, name, got, expected, expected * 2, expected * 3))
    return problems


class TheLedgerKeepsTheSkinCountTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.one = {name: ledger(name) for name in
                   ("one-model-beat-1", "one-model-beat-2", "one-model-beat-3")}
        cls.two = {name: ledger(name) for name in
                   ("two-models-opened", "two-models-beat-1", "two-models-beat-2", "two-models-beat-3")}
        cls.states = {name: payload("STATE", name) for name in ("one-model", "two-models")}
        cls.no_upload = run_the_no_upload_window()

    def test_a_beat_with_no_upload_record_still_reports_the_skin_count(self):
        """一：一拍里一条上传记录也没有时，账里仍报出"蒙了几次"，而且与真上传过的同一拍同数。"""
        answer = self.no_upload["answer"]
        data = self.no_upload["data"]
        problems = a_reading(answer, "the window that uploaded not once")
        if not problems:
            if number(data, "uploads", "the window that uploaded not once") != 0:
                problems.append("this arm needs a window that uploaded NOT ONCE and it uploaded %r time(s):"
                                " the state this criterion is about did not happen"
                                % (data.get("uploads"),))
            got = number(data, "skin_count", "the window that uploaded not once")
            wanted = number(self.one["one-model-beat-1"], "skin_count", "the window that uploaded")
            if got != wanted:
                problems.append("the window that uploaded not once answers skin_count=%d while the same beat"
                                " on a window that really uploaded answers %d: how many times the assembly"
                                " skinned the beat is the assembly's own count, it cannot depend on whether"
                                " the GPU ever received the batch" % (got, wanted))
            if wanted < 1:
                problems.append("the reference arm itself reads skin_count=%d for a beat whose pose moved:"
                                " the comparison above is judged against nothing" % (wanted,))
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + fold(self.no_upload["text"]))
        print("[T272] A: no upload record at all -> uploads=%r skin_count=%r (the same beat, really"
              " uploaded: skin_count=%r)"
              % (data.get("uploads"), data.get("skin_count"),
                 self.one["one-model-beat-1"].get("skin_count")))

    def test_the_answer_carries_one_skin_number_and_not_two(self):
        """二：账里只有一个数（一个格名、一处印出来）；反证是把第二个名字塞进同一份答案。"""
        problems = one_number_problems(self.one["one-model-beat-1"], "the ledger after a beat that skinned")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + fold(self.one["one-model-beat-1"]))
        #   反证：同一份答案再长出一格 skins，说同一个数的第二个名字 —— 判词必须红。
        doctored = dict(self.one["one-model-beat-1"])
        doctored["skins"] = doctored.get("skin_count")
        doctors = one_number_problems(doctored, "a doctored answer")
        self.assertTrue(doctors, "a second cell naming the same count is still judged as fine: this criterion"
                                 " spins on nothing")
        self.assertIn("skins", " ".join(doctors))
        #   第二臂：逐模型那几格与合计对不上时也必须红（它们不是合计的第二个名字，而是它旁边的另一件事）。
        doctored_rows = dict(self.two["two-models-beat-1"])
        doctored_rows["skin_count_by_model"] = [1, 0]
        doctors = per_model_problems(doctored_rows, 2, "a doctored answer")
        self.assertTrue(doctors, "per-model rows that sum to less than the batch total are still judged as fine")
        self.assertIn("sum", " ".join(doctors))
        print("[T272] B: the answer names the count once (%r) and a second name is red: %s"
              % (cell_names(self.one["one-model-beat-1"]), doctors[0][:120]))

    def test_the_assembly_zeroes_the_count_each_beat_and_adds_one_per_skinned_model(self):
        """三：一份模型的一拍读 1、两份模型的一拍读 2，且从不累加（姿态变了的每一拍都重新数）。"""
        problems = []
        if number(self.states["two-models"], "instances", "the two-model scene") != 2:
            problems.append("the two-model arm really holds %r instance(s): 'one per skinned model' needs two"
                            " models in the scene to read 2"
                            % (self.states["two-models"].get("instances"),))
        if number(self.states["one-model"], "instances", "the one-model scene") != 1:
            problems.append("the one-model arm really holds %r instance(s), expected 1"
                            % (self.states["one-model"].get("instances"),))
        moving = [name for name in ("one-model-beat-1", "one-model-beat-3")]
        problems += beats_problems([(name, self.one[name]) for name in moving], 1, "one model")
        problems += beats_problems([(name, self.two[name]) for name in
                                    ("two-models-opened", "two-models-beat-1", "two-models-beat-3")],
                                   2, "two models")
        #   票 01：同一拍里逐模型那一格也要对得上 —— 行数等于场景里的模型数，和等于合计。
        problems += per_model_problems(self.one["one-model-beat-1"], 1, "one model")
        problems += per_model_problems(self.two["two-models-beat-1"], 2, "two models")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T272] C: one model -> %r (%r), two models -> %r (%r) (a beat that skins twice would read 2 and 4)"
              % ([self.one[name].get("skin_count") for name in moving],
                 [self.one[name].get("skin_count_by_model") for name in moving],
                 [self.two[name].get("skin_count") for name in
                  ("two-models-opened", "two-models-beat-1", "two-models-beat-3")],
                 [self.two[name].get("skin_count_by_model") for name in
                  ("two-models-opened", "two-models-beat-1", "two-models-beat-3")]))

    def test_a_beat_whose_pose_did_not_move_does_not_re_skin(self):
        """四：一拍不重蒙（窗口侧）：姿态没变的那一拍不再交一批，也不再多蒙一次。"""
        problems = []
        arms = {"one model": self.one, "two models": self.two}
        for arm, before_name, after_name, expected in (
                ("one model", "one-model-beat-1", "one-model-beat-2", 1),
                ("two models", "two-models-beat-1", "two-models-beat-2", 2)):
            before = arms[arm][before_name]
            after = arms[arm][after_name]
            where = "%s: the beat on the same frame" % arm
            problems += a_reading(after, where)
            if problems:
                continue
            if number(after, "uploads", where) != number(before, "uploads", where):
                problems.append("%s: the ledger's record count went %r -> %r: this beat handed over a new batch"
                                " although the pose did not move"
                                % (where, before.get("uploads"), after.get("uploads")))
            if number(after, "skin_count", where) != expected:
                problems.append("%s: the ledger says the assembly skinned %d time(s), expected %d: a beat that"
                                " re-skins a pose that did not move would push that number up (the batch the"
                                " window holds was skinned once, and this beat skinned nothing more)"
                                % (where, after.get("skin_count"), expected))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T272] D: a beat on the same frame leaves uploads at %r / %r and the count at %r / %r"
              % (self.one["one-model-beat-1"].get("uploads"), self.one["one-model-beat-2"].get("uploads"),
                 self.one["one-model-beat-1"].get("skin_count"), self.one["one-model-beat-2"].get("skin_count")))
