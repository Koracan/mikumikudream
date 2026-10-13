#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""退出前问一次保存，与那条内置脚本的第二个入口。

判的是行为与集合，不判措辞：

* **保存点那一格**（会话状态里那一格 dirty，探针的 state= 那一场上读得到）：装载之后不算脏、
  存盘成功之后不算脏、改动之后算脏 —— 三条各判一次（依据是**编辑数据的版本号 vs 会话记下的存盘点**，
  见这一票 Comments 里"选哪一条、为什么不选另外几条"那一段）。
* **没有未保存的改动时一次都不问**：干净会话上退出（菜单那条与关窗那条各一次）**一个答复都不取** ——
  队列**没装**（没人能答）那两次仍然是绿的，那是"没问"最硬的一条读数（问了就会变成具名拒绝）。
* **有改动时问一次，三支各走到该走的地方**：save（跑那条脚本、写在答复给的那个路径上、窗口关）、
  discard（一个字节都没写、窗口关）、cancel（窗口留下、会话一个字节没动）。
* **保存支落到那条内置脚本上**：退出流程那一行报的落点名字 == 菜单里"保存工程"那一行的落点名
  （同一个名字 = 同一条脚本、同一处实现）。这一事判的是**身份**不是措辞：两条读数各来自产品自己的
  输出（[QUIT] 那一行与 [MENU] 那一行），判据读的是它们相等。
* **那条脚本在探针下可被喂一个答复并判出它选了哪条路**：会话有落点时它一个路径答复都不取（存回原处），
  没有落点时它才取一个（写在那条答复给的地方）—— 两次都由**取答复的序号**读出来（驱动方知道自己喂了
  什么、按什么顺序喂）。
* **问不出口的时候必须点名拒绝**：有未保存的改动 + **没装**答复队列 + 离屏（没有人能点）⇒ 那一下是
  具名拒绝：窗口留下、一个答复都没取、会话一个字节没动，而那一跑**跑得完**（真开了一个模态 exec()
  的话它永远不返回 —— "这一跑结束了"就是离屏下"没有模态"的那条读数）。
* **模态那一支只在"有真窗口"为真时可达**（结构读数，一个窗口都不起）：问一句那条路的闸读的是那一处
  has_a_real_window()，而"有没有真窗口"在 src/gui 里只有一处说出（比平台名那个判断只出现在它的定义里）。
  真窗口下那一支真的会开一个模态（这是它存在的理由）；离屏下它走不到，所以判它的是**结构**：

  反证（四条，各拆一处 —— 拆闸 / 把闸反过来 / 把模态建在闸前面 / 让那一处判断永远说有窗口，
  外加一条：在别处再写一份平台判断）每一条都必须红并点名自己拆的那一处。

反证（四条行为，各起一次窗口 —— 注入是进程启动时读一次的，所以每一支都要自己的那一台）：

* $MMDM_QUIT_PROMPT=off：把"问一次"那一下摘掉（这一票之前的样子）⇒ 判"有改动 ⇒ 问一次"的那条必须红并点名 asked。
* $MMDM_QUIT_SAVE_ENTRANCE=operator：保存支绕开那条脚本、界面层直接调会话 ⇒ 判"两个入口同一条脚本"的那条必须红并点名两个名字。
* $MMDM_SESSION_DIRTY=off：把保存点算成"永远干净"（危险的那一头）⇒ 判"改动之后算脏"与"有改动 ⇒ 问一次"的两条必须红并点名那一格。
* $MMDM_SESSION_DIRTY=on：把保存点算成"永远脏"⇒ 判"装载之后不算脏"的那条必须红并点名那一格。

另外几条反证**不另起窗口**：把同一组判据函数喂上动过手脚的读数（把 branch 换成另一支、把 asked 折成 0、
把 landed 换成另一条脚本），它们必须红并点名（见 QuitReadingCanGoRedTest）。
"""
# WINDOW-MODULE: 本模块起窗口进程（**九**次），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算（那一笔里逐条写了这九次各买什么）：菜单那条路一次
#   （干净不问 / 有改动问一次的 save、discard、cancel 三支 / 存回原处 / 保存点那一格的三次读数，
#   全在**同一台**窗口上按顺序读 —— 每一条都要求是同一个会话上前后发生的事）、关窗那条路两次
#   （取消与不保存各一次、干净时不问一次；"关窗真的把窗口关掉了吗"是**活控件读数**，所以每一条要
#   自己的那一次关闭事件）、保存失败那一次（窗口留下）、问不出口那一次（离屏 + 没装队列：具名拒绝，
#   而"这一跑跑得完"就是"没有模态"的读数）、四条行为反证各一次（注入是启动时读一次的，谁也搭不了
#   谁的车）。结构那一条（模态那一支的可达性）一个窗口都不起。
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import (  # noqa: E402 —— 窗口探针那一族的唯一一份 harness
    menu_rows, run_probe, steps, text_of,
)

import hashing  # noqa: E402 —— 盘上那些字节的摘要只有一份实现

import tmp_root  # noqa: E402

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
#: 那个摆动模型上挨着支点的那根骨（编辑它一定是一次真的写回：一个姿态分量换成一个别的数）。
PIVOT_BONE = 1
#: 一次**真的改动**（写回那一步走的是编辑数据那条缝）。
EDIT_OPS = ("select:%d" % PIVOT_BONE, "pose:pz:2")
#: 菜单那一行（保存工程）与退出那一行的稳定名：两处报名都按它们读。
SAVE_ROW = "mmdm_action_save_project"
QUIT_ROW = "mmdm_action_quit"
TMP = tmp_root.tmp_dir("t130-quit-with-save-prompt")

#: 退出流程那一行（唯一一份格式在 src/gui/session_executor.cpp 的 QuitStep::report_line）。
QUIT_LINE = re.compile(
    r"^\[QUIT\] quit dirty=(?P<dirty>[01]) asked=(?P<asked>[01]) branch=(?P<branch>\S+) "
    r"landed=(?P<landed>\S+) closes=(?P<closes>[01])$")
#: 关窗那一路接上去的活控件读数（流程的判定 vs 控件真的关没关：两格一致才算接上）。
CLOSE_LINE = re.compile(
    r"^\[CLOSE\] window close-event outcome_closes=(?P<outcome_closes>[01]) "
    r"window_visible=(?P<window_visible>[01])$")
#: 取走一条答复那一下（注入队列的读者自己印出来的）：取了队列里第几个、取走的是什么。
ANSWER_LINE = re.compile(
    r"^\[INFO\] (?P<label>[^:]+):(?P<what>.*) -> '(?P<answer>[^']*)' "
    r"\(answer (?P<index>\d+)/(?P<total>\d+) of \$MMDM_FILE_DIALOG_ANSWERS\)$")
#: 那个文件对话框那一行（保存支要一个路径时留下的读数：路径从哪来、要的是哪一种）。
DIALOG_LINE = re.compile(r"^\[DIALOG\] kind=(?P<kind>\S+) .* source=(?P<source>\S+) path=(?P<path>.*)$")
STEP_LINE = re.compile(r"^\[STEP\] window op (?P<index>\d+) ")

#: 没有未保存的改动时的那一支的名字（不是三个答案之一：那一支根本没有问过）。
CLEAN = "clean"
#: 驱动方喂进去的那三个答案（顺序 = 被取走的顺序）。它们同时是脚本与驱动方之间的机读值。
SAVE, DISCARD, CANCEL = "save", "discard", "cancel"


def work(name):
    os.makedirs(TMP, exist_ok=True)
    absolute_path = os.path.join(TMP, name)
    if os.path.isfile(absolute_path):
        os.remove(absolute_path)
    return TMP + "/" + name


def absolute(path):
    return os.path.join(ROOT, path.replace("/", os.sep))


def sha256_of(path):
    """盘上那些字节的摘要：**唯一**一份实现在 tools/hashing.py（判据不再抄一份裸的）。"""
    return hashing.sha256_file(absolute(path))


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def notes_of(proc):
    """探针印出来的每一个 op 与它**前面**那些行（[QUIT] / [CLOSE] / [INFO] / [DIALOG]）-> {op 序号: [行]}。

    探针把一条 op 的报告行印在它自己那一行 [STEP] **之前**（同一次 printf 序列里），所以按出现顺序
    归给下一条 [STEP] 就是"哪一行属于哪一条 op" —— 判据不必猜。
    """
    out = {}
    pending = []
    for line in (proc.stdout or "").splitlines():
        stripped = line.strip()
        match = STEP_LINE.match(stripped)
        if match:
            out[int(match.group("index"))] = list(pending)
            pending = []
            continue
        if stripped.startswith(("[QUIT]", "[CLOSE]", "[INFO]", "[DIALOG]")):
            pending.append(stripped)
    return out


def one_of(pattern, lines):
    for line in lines:
        match = pattern.match(line)
        if match:
            return match.groupdict()
    return None


def quit_readings(proc):
    """每一条退出读数（按 op 序号）-> {序号: 那几格}。"""
    out = {}
    for index, lines in notes_of(proc).items():
        found = one_of(QUIT_LINE, lines)
        if found is not None:
            out[index] = found
    return out


def close_readings(proc):
    out = {}
    for index, lines in notes_of(proc).items():
        found = one_of(CLOSE_LINE, lines)
        if found is not None:
            out[index] = found
    return out


def answers_taken(proc):
    """按出现顺序：这几次取走答复的是哪几条 op、取走队列里第几条、取走的是什么。"""
    out = []
    found = notes_of(proc)
    for index in sorted(found):
        for line in found[index]:
            match = ANSWER_LINE.match(line)
            if match:
                fields = match.groupdict()
                fields["op"] = index
                out.append(fields)
    return out


def paths_asked(proc):
    """按出现顺序：保存支问路径那几步留下的读数（哪一种对话框、路径从哪来）。"""
    out = []
    found = notes_of(proc)
    for index in sorted(found):
        for line in found[index]:
            match = DIALOG_LINE.match(line)
            if match:
                fields = match.groupdict()
                fields["path"] = fields["path"].strip("'")   # 那一行里的路径是带引号的
                fields["op"] = index
                out.append(fields)
    return out


def state_of(proc, index):
    """那一条 op 之后会话自己报的那一串（判据按名字读格子，不按位置）。"""
    for step in steps(proc):
        if int(step["index"]) == index:
            return step
    raise AssertionError("the probe printed no [STEP] line for op #%d:\n%s" % (index, fold(text_of(proc))))


# ---------------------------------------------------------------- 判据（纯函数那一层）----

def quit_problems(label, reading, state, want):
    """一次退出该有的样子（**纯函数**：喂真读数必须绿，喂弄坏的读数必须红并点名）。

    want 是**驱动方给的期望值**（喂进去的是哪一条答复、那一刻会话有没有未保存的改动，都是判据自己
    定的）：{"dirty", "asked", "branch", "closes"} 四格。
    """
    if reading is None:
        return ["%s: the quit flow left no [QUIT] reading at all - 'it asked once' cannot be read"
                " (that is the shape this window had before this ticket)" % label]
    problems = []
    for key in ("dirty", "asked", "branch", "closes"):
        if key not in want:
            raise AssertionError("this criterion wants no %r cell: %r" % (key, want))
        if reading[key] == want[key]:
            continue
        what = {
            "dirty": "the save point cell the flow read",
            "asked": "whether the person was asked exactly once",
            "branch": "which branch was taken",
            "closes": "whether the window closes with this click",
        }[key]
        extra = ""
        if key == "asked" and want["asked"] == "1":
            extra = (" (there ARE unsaved changes: they must be asked about exactly once - and with an empty"
                     " answer queue this run would have been a named refusal instead)")
        if key == "asked" and want["asked"] == "0":
            extra = (" (there is nothing unsaved for that click: it must NOT be asked about - an answer taken"
                     " here shows up as one more answer index below)")
        problems.append("%s: %s reads %r, expected %r%s" % (label, what, reading[key], want[key], extra))
    #   同一格的两个读者：流程读的那一格（这一条命令**开始之前**）与状态那一场（这一条命令**之后**，
    #   [STEP] 那一行里 state= 就是它）。除了"那一支真的存了盘"以外两处必须一样；而存盘成功那一次，
    #   "之后"必须是 0 —— 那正是"存盘成功之后不算脏"这一条在床上被读到的样子。
    wanted_after = want.get("after_dirty", want["dirty"])
    got_after = state.get("dirty") if state is not None else None
    if got_after is not None and got_after != wanted_after:
        problems.append("%s: the state line right after this command says dirty=%s, expected %s (the flow"
                        " itself read %s before it ran) - those two are one and the same cell"
                        % (label, got_after, wanted_after, reading["dirty"]))
    if reading["branch"] not in (CLEAN, "-", SAVE, DISCARD, CANCEL):
        problems.append("%s: the branch reads %r, which is neither one of the three answers this question"
                        " takes (%s / %s / %s) nor %r (there was nothing to ask about) nor %r (nobody was"
                        " asked although something was unsaved)"
                        % (label, reading["branch"], SAVE, DISCARD, CANCEL, CLEAN, "-"))
    return problems


def save_point_problems(label, readings):
    """保存点那三条（**纯函数**）：[(那一刻的名字, 读到的 dirty, 该是什么, 为什么)]。"""
    problems = []
    for what, got, want, why in readings:
        if got != want:
            problems.append("%s: %s reads dirty=%r, expected %r - %s" % (label, what, got, want, why))
    return problems


def landed_problems(label, reading, save_target):
    """保存支落到的名字 == 菜单里"保存工程"那一行的落点名（同一个名字 = 同一条脚本）。"""
    if reading is None:
        return ["%s: the quit flow left no [QUIT] reading, so the landing of its save branch cannot be read"
                % label]
    landed = reading["landed"]
    if landed == "-":
        return ["%s: the save branch landed on NOTHING (landed=-) - the saving has to land on the entry the"
                " menu row %s names (%r)" % (label, SAVE_ROW, save_target)]
    problems = []
    kind, _, name = landed.partition(":")
    if kind != "script":
        problems.append("%s: the save branch landed on a %s (%r) - the menu row %s names the built-in script %r:"
                        " the two entrances have to be the SAME entry, otherwise renaming it or changing what"
                        " it does means changing two places"
                        % (label, kind, landed, SAVE_ROW, save_target))
    if name != save_target:
        problems.append("%s: the save branch landed on %r and the menu row %s names %r - two entrances, two"
                        " entries (%r vs %r)" % (label, name, SAVE_ROW, save_target,
                                                 "script:" + name, "script:" + save_target))
    return problems


def question_plan_problems(label, taken, plan, total):
    """取走答复的**计划**（**纯函数**）：哪几条 op 各取了哪几条、取走的顺序对不对。

    plan = [(op 序号, 这一条 op 该取走的答复条数, 为什么)]；total = 这一次一共喂了几条。
    干净的那几条退出必须**一条都不取**（次数 0）—— 那与"问了一次"是同一件事的两个读数。
    """
    problems = []
    counts = {}
    for entry in taken:
        counts[entry["op"]] = counts.get(entry["op"], 0) + 1
    expected = dict((index, count) for index, count, _why in plan)
    for index, count, why in plan:
        got = counts.get(index, 0)
        if got != count:
            problems.append("%s: op #%d took %d answer(s), expected %d - %s" % (label, index, got, count, why))
    for index in sorted(counts):
        if index not in expected:
            problems.append("%s: op #%d took %d answer(s) and this plan expects it to take none (did"
                            " something ask without anything being unsaved?)"
                            % (label, index, counts[index]))
    #   取走的**序号集合**必须是队列的前 N 条（各一次）：谁多取一条、谁跳着取一条都露出来。
    #   （序号出现的先后**不当判据**：产品里"那条脚本自己印的"与"流程附在结论上的"两处打印的先后
    #   不等于取走的先后 —— 判据只读每一格自己的值。）
    indices = sorted(int(entry["index"]) for entry in taken)
    if indices != list(range(1, len(indices) + 1)):
        problems.append("%s: the answers taken are not the first %d of the queue (taken %r, %d were fed) -"
                        " something took an answer nobody planned for, or took one of them twice"
                        % (label, len(indices), indices, total))
    return problems


def choice_problems(label, taken, quits, options=(SAVE, DISCARD, CANCEL)):
    """问过的那些 op 各取走**恰好一条**三个答案之一，而且取走的那一条就是它报的那一支。

    这一条把"它问了一次"与"它选了哪条路"扣在同一份读数上：只读 [QUIT] 那一行的话，一个把答复丢了、
    自己编一支的坏法看不出来；只读答复的话，"它问了但没说它选了哪条路"看不出来。
    """
    problems = []
    by_op = {}
    for entry in taken:
        by_op.setdefault(int(entry["op"]), []).append(entry)
    for index, reading in sorted(quits.items()):
        chosen = [entry for entry in by_op.get(index, []) if entry["answer"] in options]
        if reading["asked"] == "1":
            if len(chosen) != 1:
                problems.append("%s: op #%d says it asked once (%r) and took %d answer(s) out of the three it"
                                " takes (%r) - the answer the person gave and the branch it reports have to be"
                                " the same one" % (label, index, reading["branch"], len(chosen),
                                                   [entry["answer"] for entry in by_op.get(index, [])]))
            elif chosen[0]["answer"] != reading["branch"]:
                problems.append("%s: op #%d reports the branch %r and the answer it really took is %r"
                                % (label, index, reading["branch"], chosen[0]["answer"]))
        elif chosen:
            problems.append("%s: op #%d says nobody was asked (%r) and it took the answer %r"
                            % (label, index, reading["branch"], chosen[0]["answer"]))
    return problems


#: 菜单那条路的那**一次**窗口调用。它是同一份读数，两个类共用
#: （纯函数那一层那几条反证也读它）—— 同一个 argv 起两次窗口买不到新信息，
#: 而且类的执行顺序（按类名）不该决定"哪一条判据能读到读数"。
_MENU_PATH_RUN = {}


def the_menu_path_run():
    """-> {proc, blob, quits, taken, menu, saved, saved_sha256}。只起一次窗口。"""
    if _MENU_PATH_RUN:
        return _MENU_PATH_RUN
    saved = work("menu-path-saved.project.json")
    #: 喂进去的五条答复（按被取走的顺序）：save 那一支的选择 + 它随后要的那个路径，
    #: 然后 discard 与 cancel；最后一条喂给那一条收尾 op（谁多取一条一条，序号就露出来）。
    answers = (SAVE, saved, DISCARD, CANCEL, FIXTURE_MOTION)
    proc = run_probe(
            "open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
            "trigger:" + QUIT_ROW,   # 2 干净：一次都不问
            *EDIT_OPS,               # 3 / 4 改动：从此算脏
            "trigger:" + QUIT_ROW,   # 5 有改动：问一次 -> save（没有落点：脚本再要一个路径）
            "trigger:" + QUIT_ROW,   # 6 刚存过：不问
            "pose:pz:3",             # 7 再改一次
            "trigger:" + QUIT_ROW,   # 8 discard
            "trigger:" + QUIT_ROW,   # 9 cancel（窗口留下）
            "trigger:" + SAVE_ROW,   # 10 菜单那一行：有落点，不问路径
            "trigger:" + QUIT_ROW,   # 11 干净：不问
            "open-motion:",          # 12 收尾：取走队列里最后那一条答复
            env={"MMDM_FILE_DIALOG_ANSWERS": ";".join(answers)})
    _MENU_PATH_RUN.update({
        "proc": proc,
        "blob": text_of(proc),
        "quits": quit_readings(proc),
        "taken": answers_taken(proc),
        "menu": menu_rows(proc),
        "saved": saved,
        "answers": len(answers),
        "saved_sha256": sha256_of(saved) if os.path.isfile(absolute(saved)) else "",
    })
    return _MENU_PATH_RUN


class TheMenuPathTest(unittest.TestCase):
    """菜单那条路：干净时不问、有改动时问一次、三支各走到该走的地方、保存支落在那条脚本上。"""

    @classmethod
    def setUpClass(cls):
        #   注意：不许把它挂在 cls.run 上 —— TestCase.run 是 runner 自己调的那个方法，占掉它就是
        #   "'dict' object is not callable"（一条与判据无关的崩）。
        cls.reading = the_menu_path_run()
        cls.proc = cls.reading["proc"]
        cls.blob = cls.reading["blob"]
        cls.quits = cls.reading["quits"]
        cls.taken = cls.reading["taken"]
        cls.menu = cls.reading["menu"]
        cls.SAVED = cls.reading["saved"]
        cls.saved_sha256 = cls.reading["saved_sha256"]

    def test_the_run_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_menu_row_names_the_entry_the_save_branch_lands_on(self):
        #   两条读数都是产品自己的输出：菜单那一行说它落在谁身上、退出流程那一行报它真的落到了谁身上。
        self.assertIn(SAVE_ROW, self.menu, self.blob)
        target = self.menu[SAVE_ROW]["target"]
        self.assertTrue(target, self.menu[SAVE_ROW])
        problems = landed_problems("the save branch of the quit flow", self.quits.get(5), target)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_nothing_unsaved_is_never_asked_about_and_the_three_branches_go_where_they_belong(self):
        problems = []
        problems += quit_problems("the clean quit (#2)", self.quits.get(2),
                                  state_of(self.proc, 2)["state_fields"],
                                  {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        problems += quit_problems("the quit with unsaved changes (#5)", self.quits.get(5),
                                  state_of(self.proc, 5)["state_fields"],
                                  {"dirty": "1", "asked": "1", "branch": SAVE, "closes": "1",
                                   "after_dirty": "0"})
        problems += quit_problems("the quit right after that save (#6)", self.quits.get(6),
                                  state_of(self.proc, 6)["state_fields"],
                                  {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        problems += quit_problems("the discard branch (#8)", self.quits.get(8),
                                  state_of(self.proc, 8)["state_fields"],
                                  {"dirty": "1", "asked": "1", "branch": DISCARD, "closes": "1"})
        problems += quit_problems("the cancel branch (#9)", self.quits.get(9),
                                  state_of(self.proc, 9)["state_fields"],
                                  {"dirty": "1", "asked": "1", "branch": CANCEL, "closes": "0"})
        problems += quit_problems("the clean quit (#11)", self.quits.get(11),
                                  state_of(self.proc, 11)["state_fields"],
                                  {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        problems += choice_problems("the menu path", self.taken, self.quits)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_answers_taken_are_exactly_the_planned_ones(self):
        #   干净那几条一次都不取；有改动那三条各取一条（save 那一支多取一条 = 它要的那个路径）；
        #   最后那一条收尾 op 取走队列里最后一条 —— 于是"谁多取了一条"在这个序号上露出来。
        plan = [(2, 0, "there is nothing unsaved: nothing may be asked about"),
                (5, 2, "one question (the three branches) plus the one path the save branch asks for while"
                       " the session has no landing place yet"),
                (6, 0, "the save just moved the save point forward: nothing is unsaved any more"),
                (8, 1, "one question, and the discard branch asks for no path"),
                (9, 1, "one question, and the cancel branch asks for no path"),
                (10, 0, "the menu row of that same script asks for no path either: the session has one by now"),
                (11, 0, "nothing unsaved again: nothing may be asked about"),
                (12, 1, "the closing op takes the last answer of the queue")]
        problems = question_plan_problems("the menu path", self.taken, plan, self.reading["answers"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_save_script_asks_for_a_path_only_while_the_session_has_none(self):
        #   那条脚本"选了哪条路"读的是**取答复的次序**与它留下的那一行 [DIALOG]：第一次存（还没有落点）
        #   它是问了路径的；此后（退出那一支与菜单那一行）它一次都没问，写回的是原处。
        asked = [entry for entry in paths_asked(self.proc) if entry["kind"] == "save-project"]
        self.assertEqual([entry["op"] for entry in asked], [5],
                         "the save step asked for a path %d time(s) (%r); it has to ask on the first save"
                         " (the session has no landing place yet) and never again after that: %s"
                         % (len(asked), [entry["op"] for entry in asked], self.blob))
        self.assertEqual(asked[0]["kind"], "save-project", asked[0])
        self.assertEqual(asked[0]["source"], "queue", asked[0])
        self.assertEqual(asked[0]["path"], self.SAVED, asked[0])
        self.assertTrue(os.path.isfile(absolute(self.SAVED)), self.blob)
        self.assertNotEqual(self.saved_sha256, "", self.blob)   # 那一份产物真的在盘上
        for index in (5, 6, 10, 11):
            self.assertEqual(state_of(self.proc, index)["state_fields"]["project"], self.SAVED,
                             state_of(self.proc, index)["raw"])

    def test_the_discard_and_cancel_branches_touch_neither_the_file_nor_the_session(self):
        #   discard：一个字节都没写（盘上还是 save 那一支写下的那一片字节）、会话照旧算脏；
        #   cancel：会话照旧算脏，而且**没有再存一次**（文件还是同一份字节）。
        self.assertEqual(sha256_of(self.SAVED), self.saved_sha256, self.blob)

    def test_the_save_point_moves_where_it_should_and_nowhere_else(self):
        readings = [
            ("the state right after the model and motion load (#1)",
             state_of(self.proc, 1)["state_fields"]["dirty"], "0",
             "装载之后不算脏：存盘点就记在装载完成那一刻"),
            ("the state right after the save branch (#5)", state_of(self.proc, 5)["state_fields"]["dirty"],
             "0", "存盘成功之后不算脏：存盘点跟着那次成功的存盘走"),
            ("the state right after the edit (#4)", state_of(self.proc, 4)["state_fields"]["dirty"],
             "1", "改动之后算脏：编辑数据比存盘点更靠后了"),
            ("the state right after the menu row saved again (#10)",
             state_of(self.proc, 10)["state_fields"]["dirty"], "0",
             "那一条脚本存回原处之后同样不算脏（存盘点只有一处记号）"),
            ("the state right after the cancel branch (#9)", state_of(self.proc, 9)["state_fields"]["dirty"],
             "1", "取消什么都没做：会话照旧算脏"),
        ]
        problems = save_point_problems("the menu path", readings)
        self.assertEqual(problems, [], "\n".join(problems))


class TheClosePathTest(unittest.TestCase):
    """关窗那一路：同一条流程，只是最后那一步由 closeEvent 应用（活控件读数判它真的关了没有）。"""

    ANSWERS = (CANCEL, DISCARD)

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(
            "open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
            *EDIT_OPS,        # 2 / 3 改动：从此算脏
            "close-window",   # 4 有改动：问一次 -> cancel（窗口留下）
            "close-window",   # 5 还有改动：问一次 -> discard（窗口真的关掉）
            env={"MMDM_FILE_DIALOG_ANSWERS": ";".join(cls.ANSWERS)})
        cls.blob = text_of(cls.proc)
        cls.quits = quit_readings(cls.proc)
        cls.closes = close_readings(cls.proc)
        cls.taken = answers_taken(cls.proc)

    def test_the_run_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_close_route_asks_once_and_the_cancelled_close_leaves_the_window_open(self):
        problems = quit_problems("the cancelled close (#4)", self.quits.get(4),
                                 state_of(self.proc, 4)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": CANCEL, "closes": "0"})
        self.assertEqual(problems, [], "\n".join(problems))
        reading = self.closes.get(4)
        self.assertIsNotNone(reading, "the close route left no live widget reading:\n%s" % self.blob)
        self.assertEqual((reading["outcome_closes"], reading["window_visible"]), ("0", "1"),
                         "the flow decided to stay and the live widget has to say the window is still open:"
                         " %r" % (reading,))

    def test_the_discard_branch_really_closes_the_window(self):
        problems = quit_problems("the discarded close (#5)", self.quits.get(5),
                                 state_of(self.proc, 5)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": DISCARD, "closes": "1"})
        self.assertEqual(problems, [], "\n".join(problems))
        reading = self.closes.get(5)
        self.assertIsNotNone(reading, self.blob)
        self.assertEqual((reading["outcome_closes"], reading["window_visible"]), ("1", "0"),
                         "the flow decided to close and the live widget reading has to agree (the window is"
                         " really hidden): %r" % (reading,))

    def test_each_close_asked_exactly_once_and_asked_for_no_path(self):
        plan = [(4, 1, "one question for that close, and the cancel branch asks for no path"),
                (5, 1, "one question for that close, and the discard branch asks for no path")]
        problems = question_plan_problems("the close route", self.taken, plan, len(self.ANSWERS))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(paths_asked(self.proc), [], self.blob)


class TheCleanCloseIsNeverAskedAboutTest(unittest.TestCase):
    """干净会话上关窗：**一个答复都不取** —— 队列根本没装，它照样是绿的。

    这一条是"没问"最硬的那一个读数：只要它问了，那一次就是**具名拒绝**（没人能答），这一跑当场红。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("open-model:" + FIXTURE_MODEL, "close-window")
        cls.blob = text_of(cls.proc)

    def test_the_run_is_green_with_an_unarmed_answer_queue(self):
        self.assertEqual(self.proc.returncode, 0,
                         "closing a window that has nothing unsaved must not ask anything (with no answer"
                         " queue armed, asking is a named refusal):\n%s" % self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_reading_says_it_was_not_asked_and_the_window_really_closed(self):
        reading = quit_readings(self.proc).get(1)
        problems = quit_problems("the clean close (#1)", reading, state_of(self.proc, 1)["state_fields"],
                                 {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        self.assertEqual(problems, [], "\n".join(problems))
        close = close_readings(self.proc).get(1)
        self.assertIsNotNone(close, self.blob)
        self.assertEqual((close["outcome_closes"], close["window_visible"]), ("1", "0"), close)


class TheSaveThatFailsKeepsTheWindowOpenTest(unittest.TestCase):
    """保存那一支没成 ⇒ 窗口**留下**：一份没保存的改动不许被关掉（拒绝而不是猜）。

    这一次是**期望中的红**：那一跑自己报具名拒绝（文件对话框那一层拒了那条答复 —— 它给的那个目录
    不存在），所以进程码非零；判据读的是"窗口没有关、会话一个字节没动、没有半份产物"。
    """

    MISSING_DIR = TMP + "/no-such-directory-anywhere"
    TARGET = MISSING_DIR + "/half.project.json"

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(
            "open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
            *EDIT_OPS,
            "trigger:" + QUIT_ROW,
            env={"MMDM_FILE_DIALOG_ANSWERS": SAVE + ";" + cls.TARGET})
        cls.blob = text_of(cls.proc)

    def test_the_run_is_a_named_refusal_and_names_the_path_it_judged(self):
        self.assertNotEqual(self.proc.returncode, 0, self.blob)
        self.assertIn(self.TARGET, self.blob, self.blob)

    def test_the_window_does_not_close_and_nothing_is_written(self):
        reading = quit_readings(self.proc).get(4)
        problems = quit_problems("the save that failed (#4)", reading, state_of(self.proc, 4)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": SAVE, "closes": "0"})
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertFalse(os.path.exists(absolute(self.TARGET)),
                         "the failed save left a file behind: %s" % self.TARGET)
        self.assertFalse(os.path.isdir(absolute(self.MISSING_DIR)),
                         "the save path created a directory on the user's behalf")
        self.assertEqual(state_of(self.proc, 4)["state_fields"]["dirty"], "1",
                         "the session has to stay dirty: nothing was saved")


class TheCounterProofTest(unittest.TestCase):
    """四条反证（各起一次窗口，注入是启动时读一次的）：产品被故意弄坏 ⇒ 上面那几条判据必须红并点名。"""

    def menu_target(self, proc):
        return menu_rows(proc)[SAVE_ROW]["target"]

    def test_dropping_the_question_turns_that_criterion_red_and_names_the_cell(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, *EDIT_OPS,
                         "trigger:" + QUIT_ROW, env={"MMDM_QUIT_PROMPT": "off"})
        blob = text_of(proc)
        print("[T130] $MMDM_QUIT_PROMPT=off -> %s" % fold(blob, 700))
        reading = quit_readings(proc).get(4)
        self.assertIsNotNone(reading, blob)
        self.assertEqual(reading["dirty"], "1", blob)
        problems = quit_problems("the quit with unsaved changes ($MMDM_QUIT_PROMPT=off)", reading,
                                 state_of(proc, 4)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": SAVE, "closes": "1"})
        self.assertTrue(problems, "the question was dropped on purpose and the criterion is still green"
                                  " => it cannot tell 'it asks once' from 'it never asks'")
        joined = "\n".join(problems)
        self.assertIn("asked", joined, "when it goes red it has to name the cell that moved: %s" % joined)

    def test_the_second_entrance_turns_that_criterion_red_and_names_both_names(self):
        target = work("counter-proof-saved.project.json")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, *EDIT_OPS,
                         "trigger:" + QUIT_ROW,
                         env={"MMDM_QUIT_SAVE_ENTRANCE": "operator",
                              "MMDM_FILE_DIALOG_ANSWERS": SAVE + ";" + target})
        blob = text_of(proc)
        print("[T130] $MMDM_QUIT_SAVE_ENTRANCE=operator -> %s" % fold(blob, 700))
        reading = quit_readings(proc).get(4)
        self.assertIsNotNone(reading, blob)
        menu_target = self.menu_target(proc)
        problems = landed_problems("the save branch ($MMDM_QUIT_SAVE_ENTRANCE=operator)", reading, menu_target)
        self.assertTrue(problems, "the save branch went round the built-in script and this criterion is still"
                                  " green => 'the two entrances are one entry' is not judged")
        joined = "\n".join(problems)
        self.assertIn("save_project", joined,
                      "when it goes red it has to name the entry it landed on: %s" % joined)
        self.assertIn(menu_target, joined,
                      "when it goes red it has to name the entry the menu row names: %s" % joined)

    def test_a_save_point_that_is_always_clean_turns_both_criteria_red_and_names_the_cell(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, *EDIT_OPS,
                         "trigger:" + QUIT_ROW, env={"MMDM_SESSION_DIRTY": "off"})
        blob = text_of(proc)
        print("[T130] $MMDM_SESSION_DIRTY=off -> %s" % fold(blob, 700))
        after_edit = state_of(proc, 3)["state_fields"]
        problems = save_point_problems("the save point ($MMDM_SESSION_DIRTY=off)",
                                       [("the state right after an edit", after_edit["dirty"], "1",
                                         "改动之后算脏：编辑数据比存盘点更靠后了")])
        self.assertTrue(problems, "the save point was folded to 'always clean' and the criterion is still green"
                                  " => the three rules of this ticket are not judged")
        self.assertIn("dirty", "\n".join(problems))
        #   同一台窗口上另一条判据（有改动 ⇒ 问一次）也必须红：它是同一格的读者。
        reading = quit_readings(proc).get(4)
        self.assertIsNotNone(reading, blob)
        self.assertEqual(reading["asked"], "0",
                         "with that cell folded to 'always clean' the quit has to stop asking (that is the"
                         " dangerous direction this counter-proof stands for): %r" % (reading,))
        asked_problems = quit_problems("the quit ($MMDM_SESSION_DIRTY=off)", reading, after_edit,
                                       {"dirty": "1", "asked": "1", "branch": SAVE, "closes": "1"})
        self.assertTrue(asked_problems, blob)
        self.assertIn("asked", "\n".join(asked_problems))

    def test_a_save_point_that_is_always_dirty_turns_the_load_rule_red(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:" + QUIT_ROW,
                         env={"MMDM_SESSION_DIRTY": "on", "MMDM_FILE_DIALOG_ANSWERS": DISCARD})
        blob = text_of(proc)
        print("[T130] $MMDM_SESSION_DIRTY=on -> %s" % fold(blob, 700))
        after_load = state_of(proc, 1)["state_fields"]
        problems = save_point_problems("the save point ($MMDM_SESSION_DIRTY=on)",
                                       [("the state right after the load", after_load["dirty"], "0",
                                         "装载之后不算脏：存盘点就记在装载完成那一刻")])
        self.assertTrue(problems, "the save point was folded to 'always dirty' and the criterion is still green")
        self.assertIn("dirty", "\n".join(problems))
        #   那一格真的驱动了流程：装载完就问了一次（这就是"永远脏"的样子）。
        reading = quit_readings(proc).get(2)
        self.assertIsNotNone(reading, blob)
        self.assertEqual(reading["asked"], "1", reading)


class QuitReadingCanGoRedTest(unittest.TestCase):
    """纯函数那一层的反证（**不另起窗口**）：把真读数动过手脚 ⇒ 那几条判据必须红并点名。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = the_menu_path_run()
        cls.proc = cls.reading["proc"]
        cls.quits = cls.reading["quits"]
        cls.menu_target = cls.reading["menu"][SAVE_ROW]["target"]

    def doctored(self, reading, **changes):
        out = dict(reading)
        out.update(changes)
        return out

    def test_the_control_arm_is_silent(self):
        reading = self.quits[9]
        self.assertEqual(quit_problems("the control arm (#9)", reading,
                                       state_of(self.proc, 9)["state_fields"],
                                       {"dirty": "1", "asked": "1", "branch": CANCEL, "closes": "0"}), [])
        self.assertEqual(landed_problems("the control arm (#5)", self.quits[5], self.menu_target), [])

    def test_folding_the_asked_cell_away_turns_it_red_and_names_it(self):
        problems = quit_problems("a quit that never asked", self.doctored(self.quits[8], asked="0"),
                                 state_of(self.proc, 8)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": DISCARD, "closes": "1"})
        self.assertTrue(problems, "a quit that silently stopped asking stayed green")
        self.assertIn("asked", "\n".join(problems))

    def test_swapping_the_branch_turns_it_red_and_names_it(self):
        problems = quit_problems("a quit whose branch moved", self.doctored(self.quits[8], branch=CANCEL),
                                 state_of(self.proc, 8)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": DISCARD, "closes": "1"})
        self.assertTrue(problems, "the branch cell was swapped and the criterion stayed green")
        self.assertIn("branch", "\n".join(problems))

    def test_a_landing_on_another_entry_turns_it_red_and_names_both_entries(self):
        problems = landed_problems("a landing on a second script",
                                   self.doctored(self.quits[5], landed="script:save_the_project"),
                                   self.menu_target)
        self.assertTrue(problems, "the second entrance was not caught by the criterion")
        joined = "\n".join(problems)
        self.assertIn("save_the_project", joined)
        self.assertIn(self.menu_target, joined)

    def test_a_save_point_read_wrong_turns_that_criterion_red_and_names_it(self):
        problems = save_point_problems("a save point read wrong",
                                       [("the state right after an edit",
                                         state_of(self.proc, 4)["state_fields"]["dirty"], "0",
                                         "改动之后算脏")])
        self.assertTrue(problems, "a save point read the other way round stayed green")
        self.assertIn("dirty", "\n".join(problems))


#   ------------------------------------------------------- 问一句那三条路的第二半 ----
#
#   队列那一条（探针喂答复）在菜单那条路上已经读过；有真窗口那一条在离屏下走不到，所以
#   "模态那一支只在有真窗口时可达"这件事判的是**结构**：路本身 + 它用的那**一处**判断。
#   这一组判据一个窗口都不起。

#: 这条判据的扫面：这一票涉及的那**两份**文件（问一句那条路，与那唯一一处判断住着的那一份）。
#: 界面层别处今天还各自比平台名（各有各的用途，与这一票无关），所以这条判据不扫成"整个 src/gui" ——
#: 它判的是这一票**自己不添第二处**，而且问一句那条路读的是那一处。
FILES_OF_THIS_CLAIM = ("src/gui/session_executor.cpp", "src/gui/file_dialogs.cpp")
#: 「有没有真窗口」那一个判断：比平台名。
PLATFORM_COMPARISON = re.compile(r"platformName\(\)\s*(==|!=)")
#: 那一个判断唯一住着的地方，与它的签名。
SOURCE_OF_TRUTH = "src/gui/session_executor.cpp"
PREDICATE_SIGNATURE = "bool has_a_real_window()"
#: 问一句那条路住着的地方、它的签名，以及"没有真窗口"那一支的闸。
QUESTION_ROUTE = "src/gui/file_dialogs.cpp"
QUESTION_SIGNATURE = "ChoiceAnswer ask_a_question(const std::string &question,"
QUESTION_GUARD = "if (!has_a_real_window()) {"
GUI_SUFFIXES = (".cpp", ".h")


def without_comments(text):
    """判**代码**不判注释：注释里提到某个名字，不等于那里真的用了它。

    （剥注释那件事**只有一处实现**：test_82 那份界面层文本扫描器；这里延迟导入 —— 判据自己要用的
    不是产品事实，没有第二份判词。）
    """
    from test_82_i18n_catalog import strip_comments
    return strip_comments(text)


def function_body(text, signature):
    """一个函数定义的正文 -> (签名那一行的行号, 正文)；找不到 -> None。

    「正文的结尾」= 下一个**行首**的 '}'（这个仓库的函数体一律缩进，所以行首那个就是它自己的）。
    """
    start = text.find(signature)
    if start < 0:
        return None
    end = text.find("\n}", start)
    if end < 0:
        return None
    return text.count("\n", 0, start) + 1, text[start:end]


def gui_source_files(root):
    """src/gui 下全部 *.cpp / *.h（"有没有真窗口"可能被写在哪儿的那个扫面）。"""
    found = []
    for base, _dirs, names in os.walk(os.path.join(root, "src", "gui")):
        for name in sorted(names):
            if name.endswith(GUI_SUFFIXES):
                found.append(os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/"))
    return sorted(found)


def reachability_problems(root, texts=None):
    """模态那一支只在"有真窗口"为真时可达，而这条路的"有没有真窗口"读的是那一处 -> 问题清单（空 = 绿）。

    扫面 = 这一票涉及的那两份文件（见 FILES_OF_THIS_CLAIM）：扫的是**代码**（注释里提到那个名字不算），
    判的是这一票**自己不添第二处**，以及那**一处**判断仍然说得出它自己的意思。
    texts: {相对路径: 文本}（不给就自己读真树；反证臂喂动过手脚的那一份）。
    """
    def text_of(rel):
        if texts is not None and rel in texts:
            return texts[rel]
        with open(os.path.join(root, rel.replace("/", os.sep)), encoding="utf-8", errors="replace") as handle:
            return handle.read()

    problems = []
    sources = {rel: without_comments(text_of(rel)) for rel in gui_source_files(root)}
    sources[SOURCE_OF_TRUTH] = without_comments(text_of(SOURCE_OF_TRUTH))
    sources[QUESTION_ROUTE] = without_comments(text_of(QUESTION_ROUTE))
    predicate = function_body(sources[SOURCE_OF_TRUTH], PREDICATE_SIGNATURE)
    if predicate is None:
        return ["%s: the one source of truth %r is gone: nothing says what a real window is"
                % (SOURCE_OF_TRUTH, PREDICATE_SIGNATURE)]
    predicate_line, predicate_body = predicate
    hits = []
    for rel in FILES_OF_THIS_CLAIM:
        for number, line in enumerate(sources[rel].splitlines(), 1):
            if PLATFORM_COMPARISON.search(line):
                hits.append((rel, number))
    inside = [(rel, number) for rel, number in hits
              if rel == SOURCE_OF_TRUTH
              and predicate_line <= number <= predicate_line + predicate_body.count("\n")]
    if not inside:
        problems.append("nothing in the files of this claim compares the platform name any more (hits: %r): %s"
                        " has stopped"
                        " saying what it means, so 'there is a real window' can be true where nobody can click"
                        % (hits, PREDICATE_SIGNATURE))
    for rel, number in hits:
        if (rel, number) not in inside:
            problems.append("%s:%d compares the platform name outside %s: 'is there a real window' would then be"
                            " spelled twice" % (rel, number, PREDICATE_SIGNATURE))
    if "offscreen" not in predicate_body:
        problems.append("%s: %s no longer names the headless platform" % (SOURCE_OF_TRUTH, PREDICATE_SIGNATURE))

    route = function_body(sources[QUESTION_ROUTE], QUESTION_SIGNATURE)
    if route is None:
        return problems + ["%s: the question route %r is gone" % (QUESTION_ROUTE, QUESTION_SIGNATURE)]
    _route_line, route_body = route
    guard_at = route_body.find(QUESTION_GUARD)
    reads = route_body.count("has_a_real_window()")
    if reads != 1:
        problems.append("%s: the question route reads has_a_real_window() %d time(s), expected exactly one guard"
                        % (QUESTION_ROUTE, reads))
    if guard_at < 0:
        problems.append("%s: the question route no longer guards the modal branch with %r - a modal question"
                        " could then be opened where nobody can click it" % (QUESTION_ROUTE, QUESTION_GUARD))
        return problems
    question_at = route_body.find("QMessageBox")
    if question_at < 0:
        problems.append("%s: the question route never builds a QMessageBox (the real window's own question is"
                        " gone)" % QUESTION_ROUTE)
    elif question_at < guard_at:
        problems.append("%s: the modal question is built BEFORE the %s guard, so it also runs where nobody can"
                        " click it" % (QUESTION_ROUTE, QUESTION_GUARD))
    else_at = route_body.find("} else {", guard_at)
    headless = route_body[guard_at:else_at if else_at > guard_at else len(route_body)]
    if "[FAIL]" not in headless:
        problems.append("%s: the no-real-window branch of the question route is not a NAMED refusal"
                        % QUESTION_ROUTE)
    return problems


def patched(text, old, new):
    """把一处换掉（反证臂自己写对锚点才算数：换不上就当场断言，不许静默变成绿）。"""
    assert old in text, "the counter-proof anchor is not in the file any more: %r" % old
    return text.replace(old, new, 1)


def read_source(rel):
    with open(os.path.join(ROOT, rel.replace("/", os.sep)), encoding="utf-8", errors="replace") as handle:
        return handle.read()


class TheModalQuestionIsOnlyReachableWithARealWindowTest(unittest.TestCase):
    """「模态那一支只在有真窗口时可达」：闸读的是那**一处**判断，而那一处判断只有一处。

    离屏那一跑里模态那一支永远走不到（走到了就是一个永远不返回的 exec()），所以判它的是结构读数；
    四条反证各拆一处，每一条都必须红并点名自己拆的那一处。一个窗口都不起。
    """

    def sources(self, **replacements):
        """真树那两份文件（replacements: {相对路径: 动过手脚的文本}）。"""
        out = {}
        for rel in (SOURCE_OF_TRUTH, QUESTION_ROUTE):
            out[rel] = replacements.get(rel, read_source(rel))
        return out

    def test_the_real_tree_is_silent(self):
        problems = reachability_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_scan_covered_the_layer(self):
        files = gui_source_files(ROOT)
        self.assertGreaterEqual(len(files), 20,
                                "only %d src/gui files were scanned: the reading would spin on nothing: %r"
                                % (len(files), files))
        self.assertTrue(any(PLATFORM_COMPARISON.search(line)
                            for rel in files for line in read_source(rel).splitlines()),
                        "no file under src/gui compares the platform name: 'is there a real window' would be"
                        " nowhere")

    def test_a_guard_that_stops_reading_the_predicate_turns_it_red_and_names_the_route(self):
        #   反证：把闸换成恒真 —— 模态那一支从此在离屏下也能走（那一支会永远不返回）。
        problems = reachability_problems(
            ROOT, self.sources(**{QUESTION_ROUTE: patched(read_source(QUESTION_ROUTE),
                                                           QUESTION_GUARD, "if (true) {")}))
        self.assertTrue(problems, "a guard that always says 'there is a window' stayed green")
        self.assertIn(QUESTION_GUARD, "\n".join(problems))

    def test_a_guard_turned_around_turns_it_red_and_names_it(self):
        #   反证：把闸反过来（有真窗口才进拒绝那一支）—— 同样让模态那一支在离屏下可达。
        problems = reachability_problems(
            ROOT, self.sources(**{QUESTION_ROUTE: patched(read_source(QUESTION_ROUTE),
                                                           QUESTION_GUARD, "if (has_a_real_window()) {")}))
        self.assertTrue(problems, "a guard turned around stayed green")
        self.assertIn(QUESTION_GUARD, "\n".join(problems))

    def test_a_modal_built_before_the_guard_turns_it_red_and_names_it(self):
        #   反证：闸还在、也还读那一处判断，但模态在那**之前**就建了（一个 compile 得上的形状：
        #   一条永远不走的路上先建一个模态框）。
        before = "if (false) { QMessageBox box; box.exec(); }\n    " + QUESTION_GUARD
        problems = reachability_problems(
            ROOT, self.sources(**{QUESTION_ROUTE: patched(read_source(QUESTION_ROUTE),
                                                           QUESTION_GUARD, before)}))
        self.assertTrue(problems, "a modal built before the guard stayed green")
        self.assertIn("BEFORE", "\n".join(problems))

    def test_a_predicate_that_always_says_yes_turns_it_red_and_names_it(self):
        #   反证：那**一处**判断自己说谎（永远说有窗口）—— 它是唯一一处，所以从那里坏起也算坏。
        source = read_source(SOURCE_OF_TRUTH)
        _line, body = function_body(source, PREDICATE_SIGNATURE)
        told_yes = re.sub(r"return .*;", "return true;", body, count=1)
        problems = reachability_problems(ROOT,
                                        self.sources(**{SOURCE_OF_TRUTH: source.replace(body, told_yes, 1)}))
        self.assertTrue(problems, "a predicate that always says 'yes, there is a window' stayed green")
        self.assertIn(PREDICATE_SIGNATURE, "\n".join(problems))

    def test_a_second_platform_check_turns_it_red_and_names_the_file_and_the_line(self):
        #   反证：在退出流程那一侧再写一份平台判断 —— 同一个事实就有两处说它。
        source = read_source(SOURCE_OF_TRUTH)
        anchor = "const char *const kQuitPromptEnv"
        twice = "const bool real_window_again = QGuiApplication::platformName() != QString::fromUtf8(\"offscreen\");\n" + anchor
        problems = reachability_problems(ROOT,
                                        self.sources(**{SOURCE_OF_TRUTH: patched(source, anchor, twice)}))
        self.assertTrue(problems, "a second spelling of 'is there a real window' stayed green")
        self.assertIn("spelled twice", "\n".join(problems))
        self.assertIn("%s:" % SOURCE_OF_TRUTH, "\n".join(problems))


#: 那一跑：有未保存的改动 + **没装**答复队列 + 离屏 ⇒ 问不出口，那一下必须是具名拒绝。
_HEADLESS_REFUSAL_RUN = {}


def the_headless_refusal_run():
    """-> {proc, blob, quits, taken}。只起一次窗口。

    这一跑自己就是一条读数：**它跑完了**（真开了一个模态 exec() 的话它永远不会返回），而且退出那一条
    之后的 op 照旧跑（窗口还在）。探针 run_probe 会把注入那几个变量清掉，所以"没装队列"是真的没装。
    """
    if _HEADLESS_REFUSAL_RUN:
        return _HEADLESS_REFUSAL_RUN
    proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                     *EDIT_OPS,               # 3 / 4 改动：会话从此有未保存的改动
                     "trigger:" + QUIT_ROW,   # 5 问不出口：没人能答
                     "pose:pz:4")             # 6 窗口还在（这一条照旧跑）
    _HEADLESS_REFUSAL_RUN.update({
        "proc": proc,
        "blob": text_of(proc),
        "quits": quit_readings(proc),
        "taken": answers_taken(proc),
    })
    return _HEADLESS_REFUSAL_RUN


class TheHeadlessQuestionIsANamedRefusalTest(unittest.TestCase):
    """没装队列 + 离屏：不能问人 ⇒ 具名拒绝（什么都没做、窗口留下、绝不假装用户取消了）。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = the_headless_refusal_run()
        cls.proc = cls.reading["proc"]
        cls.blob = cls.reading["blob"]

    def test_the_run_names_the_one_it_did_not_hold(self):
        #   这一行是**期望中的**具名拒绝（ticket==0 的动作行被拒 ⇒ 探针 rc=1）；它必须点出是哪一条。
        self.assertEqual(self.proc.returncode, 1, self.blob)
        self.assertIn("[FAIL] window op 4 trigger:%s" % QUIT_ROW, self.blob)
        self.assertIn("named a refusal", self.blob)

    def test_the_refusal_says_which_queue_is_missing_and_both_ways_to_drive_it(self):
        said = self.blob
        self.assertIn("[FAIL] question (Save before quitting?)", said)
        for needle in ("$MMDM_FILE_DIALOG_ANSWERS", "not armed", "HEADLESS",
                       "QT_QPA_PLATFORM=windows", "NOT pretended to have cancelled"):
            self.assertIn(needle, said,
                          "the refusal does not say %r: a refusal has to name what is missing and how to"
                          " drive this path\n%s" % (needle, fold(said)))

    def test_the_reading_says_it_was_not_asked_and_the_window_stayed(self):
        problems = quit_problems("the quit with unsaved changes and nobody to ask (#4)",
                                 self.reading["quits"].get(4), state_of(self.proc, 4)["state_fields"],
                                 {"dirty": "1", "asked": "0", "branch": "-", "closes": "0"})
        self.assertEqual(problems, [], "\n".join(problems))
        after = state_of(self.proc, 5)
        self.assertEqual(after["ok"], "1",
                         "the op right after the refused quit did not run (%s): the window is gone or something"
                         " blocked this run (a modal exec() under a headless platform never returns)" % after)
        self.assertEqual(after["state_fields"]["has_session"], "1", after)

    def test_the_queue_was_never_touched(self):
        self.assertEqual(self.reading["taken"], [],
                         "the question took an answer out of an unarmed queue: %r" % (self.reading["taken"],))
        self.assertNotIn("[DIALOG]", self.blob)
        self.assertNotIn("[INFO] answer injection", self.blob)

    def test_pretending_the_person_cancelled_turns_that_criterion_red_and_names_it(self):
        #   反证（不另起窗口）：同一份真读数，只把"问到没有"那一格换成 cancel —— 判"问不出口 ⇒ 具名拒绝"
        #   的那条判据必须红并点名那一格（把具名拒绝当成"用户取消了"就是这个形状）。
        reading = dict(self.reading["quits"][4])
        reading["branch"] = CANCEL
        problems = quit_problems("the same run, pretending the person cancelled", reading,
                                 state_of(self.proc, 5)["state_fields"],
                                 {"dirty": "1", "asked": "0", "branch": "-", "closes": "0"})
        self.assertTrue(problems, "the refusal read as 'the person cancelled' stayed green")
        self.assertIn("branch", "\n".join(problems))



if __name__ == "__main__":
    unittest.main(verbosity=2)
