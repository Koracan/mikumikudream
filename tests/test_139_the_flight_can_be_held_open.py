#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""产品侧那条具名的「按住」缝：一次导出停在它的第一条帧进度边界上，直到判据说走（load 族票 07）。

那条缝**只有一处实现**（src/session/app_session_load.cpp 的 do_export_baked_vmd），而它住在**会话那一半**
（src/session 不链 Qt）⇒ 两台宿主（窗口那一台与自己起的那一台后台宿主）经过的是同一个函数：

    $MMDM_EXPORT_HOLD=<dir>  ⇒  这一次导出在它的**第一条帧进度边界**上写下 <dir>/held 并停住，
                                直到 <dir>/go 出现（或者产品自己那条协作取消把这一跑收掉）。

它是**信号，不是钟**：那条缝自己不看钟、不设界。它开出来的是"这一刻那条长活真的在飞"这个**前提** ——
今天那几条前提靠抢一个 0.28 s / 2 s 的窗（机器一忙窗先没了，而判词说得像产品坏了），票 08 把它们改成
按构造开出来。

判什么（读数全部是**可判事件**与产品自报的事实；本模块里一处时间都不取，等待一律是"等一个可判事件、
本身不设界" —— 唯一那道界是 runner 的停滞检测）：

* **① 那个局面真的开出来了**：设了缝 ⇒ 那次导出在飞的时候被按住了 —— <dir>/held 出现，而那条请求
  **还没有答案**，端口自己那一格（control.running.op）还点着它。
* **② 缝只开窗口**：同一条导出、**同一个目标路径**，设缝那一跑与**不设缝**那一跑给出逐格相同的答案
  （除了 pid / port / duration_ms / queue 这几格跨进程本来就会变的，以及产品**每一次运行自己**那份临时
  目录名 —— unique_suffix("run") 拼出来的那个，它出现在导出的结论里，与这条缝无关；比之前把它归一到
  同一个记号上，别的字节照旧逐个比）、同一个退出码，以及**逐字节相同的产物**（sha256 相同）。
* **③ 按住的这一跑仍然收得掉**：按住之后一条 kill 落下来 ⇒ 产品自己那条协作取消（置那个旗标）把这一跑
  收掉：那条请求**答得出来**（不是挂住），而盘上那份产物**一个字节都没动**。
* **④ 反证（会红）**：同一个判定函数喂一条**没有按住**的读数（不设缝那一跑就是）⇒ 它必须红，而且点名
  **前提没满足**，不是"产品坏了"。

不判什么：

* 那条缝打在 stderr 上那行 [WARN] 的措辞（那是记账，不是判据）；
* 谁先用上它（票 08 把 test_92 / test_136 那几条抢时间窗的臂改写成用到它）；
* 窗口那一台宿主上的那一跑：同一条缝落在**会话那一半**，两台宿主经过的是同一个函数；本模块只驱动
  **没有窗口**的那一台宿主（一台 Qt 进程都不起：答案因此逐格可判，窗口冷启预算里一笔都不占）。
"""
import json
import os
import re
import shutil
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                                        # noqa: E402
from control_port_support import EXPORT_HOLD_INJECTION, sha256_file     # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow            # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t139-export-hold")

#: 那条缝的那两个名字：产品写下的（"这一刻它真的在飞"）与判据写下的（"走"）。
HELD = "held"
GO = "go"
#: 两条臂写的是**同一个目标路径**：产物要逐字节比，而"同一份产物"这句话要求路径也一样。
PRODUCT = os.path.join(TMP, "held-baked.vmd")
#: 跨进程 / 跨连接本来就会变的那几格：不比它们的值（与 tests/test_138 同一份口径）。
PER_PROCESS_CELLS = ("duration_ms", "pid", "port", "queue")
#: 产品**每一次运行自己**那份临时目录的名字（do_export_baked_vmd 用 unique_suffix("run") 拼出来的）：
#: 它出现在导出的结论那一句里，而两次运行本来就会有两个不同的目录 —— 与这条缝无关。比之前只把这一
#: 个记号归一掉，别的字节照旧逐个比（"缝改了结论"这件事仍然判得住）。
PER_RUN_SCRATCH = re.compile(r"mmdm-export-baked-vmd-[0-9a-f]{16}-run-\d+-\d+")
SCRATCH_MARK = "<this run's own temporary directory>"
#: 那条缝自己那一段路的名字（判词里点名它，读的人不必去猜是哪一处）。
SEAM = "$MMDM_EXPORT_HOLD (the first frame progress boundary of an export)"
#: 反证要认的那一句：前提没满足（不是"产品坏了"）。
PREMISE = "the premise was not met"


def fold(text, limit=400):
    """一行摘要：判词里贴多行会把别的读数挤掉。"""
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def hold_root(label):
    """这一条臂自己那份缝的目录（先清掉：上一次留下的 go 会让这一跑按不住）。"""
    path = os.path.join(TMP, label)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def marked(root, name):
    return os.path.exists(os.path.join(root, name))


def mark(root, name):
    with open(os.path.join(root, name), "w", encoding="utf-8") as handle:
        handle.write(name)


def export_request(product):
    """那一条请求：装载这份夹具，然后**导出**（会话那条长活就是它）。"""
    return {"op": "run_script",
            "script": ("import mmdm\n"
                       "mmdm.invoke_operator('open_model', path=%r)\n"
                       "mmdm.invoke_operator('open_motion', path=%r)\n"
                       "mmdm.invoke_operator('export_baked_vmd', path=%r)\n" % (MODEL, MOTION, product))}


def wait_for_a_judgeable_event(root, answer):
    """等**一个**可判事件：那条缝报出自己（<dir>/held 出现），或者那条请求已经答了。-> 按住了吗

    两个都是判据看得见的**事实**，一个都不靠时间，而这里**不设界**：等多久由产品自己的行为决定。
    设了缝那一跑**答不出来**（它正停在那个边界上）⇒ 第一条一定先到；不设缝那一跑永远等不到第一条 ⇒
    它由"答案到了"收场（那一跑要判的正是"这个局面根本没开出来"）。
    """
    while not marked(root, HELD):
        if "answer" in answer:
            return False
    return True


def one_export(port, root, product, stop_the_flight=False):
    """跑一次导出：那个"它真的在飞"的局面**按构造**开出来（或者按判据的要求把它收掉）。

    -> 一份读数（全是可判事件 + 产品自报的事实；本函数不取时间，也不给任何超时参数）。
    """
    for name in (HELD, GO):
        leftover = os.path.join(root, name)
        if os.path.exists(leftover):
            os.remove(leftover)
    answer = {}

    def ask():
        answer["answer"] = port.ask_json(export_request(product))

    worker = threading.Thread(target=ask, daemon=True)
    worker.start()
    seen = {"held_path": os.path.join(root, HELD)}
    seen["parked"] = wait_for_a_judgeable_event(root, answer)
    if seen["parked"]:
        #   这一刻它真的在飞：端口自己那一格还点着这条请求，而它**还没有答案**。
        status = port.ask_json({"op": "status"})
        seen["running_op"] = ((status.get("control") or {}).get("running") or {}).get("op")
        seen["answered_while_held"] = "answer" in answer
        if stop_the_flight:
            seen["kill"] = port.ask_json({"op": "kill"})
        else:
            mark(root, GO)   # 判据说走
    worker.join()            # 答案到 = 一个可判事件（不设界：到不了就是 runner 那道停滞检测的事）
    seen["answer"] = answer.get("answer")
    seen["product_bytes"] = os.path.getsize(product) if os.path.isfile(product) else 0
    seen["product_sha256"] = sha256_file(product) if os.path.isfile(product) else ""
    return seen


# ============================ 那两条判词（纯函数：反证喂的就是它们） ============================


def held_open_problems(seen):
    """「这一刻那条长活真的在飞」这个前提成不成立 -> [点名的行]（空 = 成立）。

    判的是三个**可判事实**（不判时间）：①那条缝报出了自己（<dir>/held 出现）；②那一刻那条请求**还没有
    答案**；③端口自己那一格还点着它（control.running.op）。缺任何一条 = **前提没满足** —— 判词说的
    必须是这一句，不是"产品坏了"：这一刻压根没有一场飞行可以判。
    """
    problems = []
    if not seen.get("parked"):
        problems.append("%s: no %s appeared while that export was still unanswered, so %s opened no window "
                        "at all (nothing was ever in flight for this criterion to judge)"
                        % (PREMISE, seen.get("held_path"), SEAM))
        return problems   # 后面那两条读数在没有按住时压根不存在（去读它们只会读到 None）
    if seen.get("answered_while_held"):
        problems.append("%s: the request answered while the seam was supposed to hold it ("
                        "%s opened nothing: the flight was already over)" % (PREMISE, SEAM))
    if seen.get("running_op") != "run_script":
        problems.append("%s: the port does not name that request as the one running (%r), so 'this thing is "
                        "really in flight right now' is not what was observed"
                        % (PREMISE, seen.get("running_op")))
    return problems


def comparable(cell_value):
    """一格里那些与"哪一次运行"无关的字节：每次运行自己那份临时目录名先归一到同一个记号上。"""
    return PER_RUN_SCRATCH.sub(SCRATCH_MARK, json.dumps(cell_value, sort_keys=True))


def answer_problems(seamed, plain):
    """设缝那一跑与不设缝那一跑必须是**同一个结论** -> [点名的行]（空 = 逐格相同）。

    比的是两封答案里那些与"哪一次运行"无关的格子：pid / port / duration_ms / queue 本来就随进程与连接
    变（列在 PER_PROCESS_CELLS 里，整格不比），而每次运行自己那份临时目录名只在字符串里出现 —— 它由
    comparable() 归一到同一个记号上，**别的字节照旧逐个比**；两边都带同一份夹具、写同一个目标路径，
    所以别的格子都应当逐格相同。
    """
    problems = []
    left = seamed.get("answer") or {}
    right = plain.get("answer") or {}
    if not left or not right:
        problems.append("one of the two runs answered nothing (parked-and-released: %s; never parked: %s)"
                        % (fold(json.dumps(left)), fold(json.dumps(right))))
        return problems
    for cell in sorted(set(list(left) + list(right))):
        if cell in PER_PROCESS_CELLS:
            continue
        one = comparable(left.get(cell))
        two = comparable(right.get(cell))
        if one != two:
            problems.append("the answer cell %r is not the same in the two runs: parked-and-released %s vs "
                            "never parked %s" % (cell, fold(one), fold(two)))
    return problems


# ============================ 一次真的 起 -> 按住 -> 放行 / 收掉 -> 问 -> 收 ============================


class TheFlightCanBeHeldOpenTest(unittest.TestCase):
    """同一个夹具、同一条导出请求、同一个目标路径，三条臂：

    * **按住再放行**（缝设了）：判据看见"它真的在飞"才说走；
    * **按住再 kill**（缝设了，同一个宿主）：产品自己那条协作取消收掉它，盘上那份产物一个字节不动；
    * **对照臂**（缝不设）：产品逐字还是从前那样 —— 那份读数同时是**反证**喂给判定函数的那一份
      （它必然"前提没满足"）。
    """

    @classmethod
    def setUpClass(cls):
        cls.ports = []
        try:
            cls.hold = hold_root("seam-on")
            cls.off = hold_root("seam-off")
            seamed = PortOnAHostWithNoWindow("seam-on", env={EXPORT_HOLD_INJECTION: cls.hold})
            cls.ports.append(seamed)
            plain = PortOnAHostWithNoWindow("seam-off")
            cls.ports.append(plain)
            cls.held = one_export(seamed, cls.hold, PRODUCT)
            cls.stopped = one_export(seamed, cls.hold, PRODUCT, stop_the_flight=True)
            cls.plain = one_export(plain, cls.off, PRODUCT)
            print("[T139] the seam parked the flight: %s (running=%r, answered while held=%r)"
                  % (cls.held["parked"], cls.held.get("running_op"), cls.held.get("answered_while_held")))
            #   那三条前提判词原样打出来（红 -> 绿都在这里）：设了缝那一跑与按住后 kill 那一跑是空
            #   （绿），不设缝那一跑点名"前提没满足"（红）—— 同一份判定函数，同一份读数形状。
            print("[T139] the premise verdict, parked . . . : %r" % (held_open_problems(cls.held),))
            print("[T139] the premise verdict, held + kill  : %r" % (held_open_problems(cls.stopped),))
            print("[T139] the premise verdict, seam absent : %r" % (held_open_problems(cls.plain),))
            print("[T139] the product bytes: parked-and-released %s (%d bytes), never parked %s (%d bytes), "
                  "after the kill %s" % (cls.held["product_sha256"][:16], cls.held["product_bytes"],
                                         cls.plain["product_sha256"][:16], cls.plain["product_bytes"],
                                         cls.stopped["product_sha256"][:16]))
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        for port in cls.ports:
            port.close()

    # ---- ① 那个局面真的开出来了 ----

    def test_the_flight_was_really_held_open_and_only_the_criterion_let_it_go(self):
        problems = held_open_problems(self.held)
        self.assertEqual(problems, [], "\n".join(problems))
        # 那一次按住之后这一跑**跑完了**（不是"按住"按出了一场挂住）：产物就在原处。
        self.assertEqual(self.held["answer"].get("exit_code"), 0,
                         "the export that was parked and then released did not finish cleanly: %s"
                         % fold(json.dumps(self.held["answer"].get("traceback")
                                           or self.held["answer"].get("text") or "")))
        self.assertGreater(self.held["product_bytes"], 0,
                           "the parked-and-released export installed nothing: %s" % PRODUCT)

    # ---- ② 缝只开窗口：同一个结论、同一份产物字节 ----

    def test_the_seam_changes_no_answer_and_no_product_byte(self):
        problems = answer_problems(self.held, self.plain)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreater(len(self.held["product_sha256"]), 0,
                           "neither run installed a product, so 'the same product byte for byte' judges nothing")
        self.assertEqual(self.held["product_sha256"], self.plain["product_sha256"],
                         "the two runs wrote two different batches of bytes (%s vs %s): the seam changed a "
                         "product byte" % (self.held["product_sha256"], self.plain["product_sha256"]))
        self.assertEqual(self.held["product_bytes"], self.plain["product_bytes"], "two different product sizes")

    def test_the_answer_comparison_has_teeth(self):
        # 反证（§1.1 第三问）：这个比较器不许是空转的 —— "两跑逐格相同"这句话要能因为一处改动变红。
        broken = dict(self.held)
        answer = dict(broken["answer"])
        answer["exit_code"] = 7
        broken["answer"] = answer
        problems = answer_problems(broken, self.plain)
        self.assertTrue(any("exit_code" in line for line in problems),
                        "changing a cell of the answer leaves the comparison green: it compares nothing: %s"
                        % "\n".join(problems))
        # 结论那一句里有一处本来就要靠归一（每次运行自己那份临时目录名）：只改那一句的一个字节，照旧
        # 必须红 —— 归一不许把整句话变成没人看管的。
        torn = dict(self.held)
        answer = dict(torn["answer"])
        log = list(answer["log"])
        log[-1] = log[-1] + " "
        answer["log"] = log
        torn["answer"] = answer
        problems = answer_problems(torn, self.plain)
        self.assertTrue(any("'log'" in line for line in problems),
                        "one byte changed inside the export's own conclusion line is not caught: %s"
                        % "\n".join(problems))

    def test_without_the_seam_the_window_is_never_opened(self):
        self.assertFalse(marked(self.off, HELD),
                         "the seam reported itself although %s was not set: unset must be byte-for-byte the "
                         "product that was there before" % EXPORT_HOLD_INJECTION)
        # 而那一跑**不是**因为产品坏了才没有按住：它跑完并装上了产物（上面那条比的就是它那份字节）。
        self.assertEqual(self.plain["answer"].get("exit_code"), 0,
                         "the run without the seam did not finish: %s"
                         % fold(json.dumps(self.plain["answer"].get("traceback")
                                           or self.plain["answer"].get("text") or "")))
        self.assertGreater(self.plain["product_bytes"], 0, "the run without the seam installed nothing")

    # ---- ③ 按住的这一跑仍然收得掉（产品自己那条协作取消） ----

    def test_a_parked_export_is_still_stopped_by_the_products_own_cancel(self):
        problems = held_open_problems(self.stopped)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertIn("kill", self.stopped, "the kill was never sent (this arm judges nothing)")
        blob = "%s\n%s\n%s" % (self.stopped["answer"].get("text") or "",
                               self.stopped["answer"].get("traceback") or "",
                               self.stopped["answer"].get("refusal") or "")
        # 那一条请求**答得出来**：按住 + kill 之后它必须由那条协作取消收掉，而不是挂在那里（挂住是
        # runner 那道停滞检测的事，而这里要判的是"产品自己收得掉"）。
        self.assertTrue(blob.strip(),
                        "the parked request answered with nothing, so whether it was stopped cannot be told "
                        "apart from whether it hung")
        self.assertTrue("CANCELLED" in blob.upper() or "KEYBOARDINTERRUPT" in blob.upper(),
                        "the stopped export does not say it was stopped: %s" % fold(blob))
        self.assertNotEqual(self.stopped["answer"].get("exit_code"), 0,
                            "the stopped export was judged as having run fine: %s" % fold(blob))
        # 盘上那一份是**上一次**导出的产物：取消不许碰它一个字节。
        self.assertEqual(self.stopped["product_sha256"], self.held["product_sha256"],
                         "the cancelled run touched the product that was already there (it was %s, it is now "
                         "%s)" % (self.held["product_sha256"], self.stopped["product_sha256"]))

    # ---- ④ 反证：前提缺了就点名前提（同一个判定函数） ----

    def test_the_same_judgement_names_the_premise_when_the_seam_is_absent(self):
        # 端到端那一份读数就是它：不设缝那一跑**永远**开不出那个局面（上面那条已经断言了它没按住）。
        problems = held_open_problems(self.plain)
        self.assertTrue(problems,
                        "the judgement is green on a run where the flight was never parked: it judges nothing")
        for line in problems:
            self.assertIn(PREMISE, line, "this red does not name the premise: %s" % line)
        # 而同一份读数里产品那一半**没有**坏（它跑完了、装上了产物）⇒ 这条红点的只能是前提。
        self.assertEqual(self.plain["answer"].get("exit_code"), 0)
        self.assertGreater(self.plain["product_bytes"], 0)

    def test_the_judgement_has_teeth(self):
        # 反证（§1.1 第三问）：把设缝那一跑那份读数里的"按住"那一位翻掉 ⇒ 同一个判定函数必须红并点名，
        # 否则它是一条空转的守卫（真按住与没按住它都绿）。
        broken = dict(self.held)
        broken["parked"] = False
        problems = held_open_problems(broken)
        self.assertTrue(problems, "flipping 'it was parked' leaves the judgement green: it has no teeth")
        self.assertTrue(all(PREMISE in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        # 对照：同一个函数在真的那份读数上是空的（上面第一条已经判了）。
        self.assertEqual(held_open_problems(self.held), [])


if __name__ == "__main__":
    unittest.main()
