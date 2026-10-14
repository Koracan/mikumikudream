#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**一次**：整串 op 都跑在同一台窗口上），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来的
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的。一台窗口跑完整串 op 是这笔预算小的原因。
"""一次会话上的动作花在哪几相上：按需的读数按名字读得到、只增不减，别的答案一格都不带。

判的是**行为与集合**，不判措辞：

* **八个相位按名字读得到**：一台**没有真窗口**的会话（离屏窗口，state.has_window 为假）上，
  那条按需的只读请求（op=phases）报出八个名字各自的**两条**读数 —— 跑过几次（calls）与一共多少
  毫秒（ms）。名字是稳定名，判据按名字取值、不按位置。
* **名字与声明逐字一致**：这一台会话答出来的名字、端口声明表（`mmdm --api-json` 的
  `control_port.phase_fields`）里的名字、以及本模块写下的那份期望，三者是**同一组**。生成的端口
  文档就是从这一份出口渲染的（包里那一份的逐字节对账由打包那一族判）。
* **常规答案里一格都不带**：判的是**集合** —— 一条 run_script 答案与一条 phases 答案的顶层键集
  之差**只有** phases 这一格；status 与 widgets 的答案里也没有它。
* **累计，不是逐请求**：同一相位的两条读数在一串读取之间**只增不减**。
* **（搬走了）同量级**：一个括号里那一条请求的 duration_ms 与那八个相位在这段区间里的差之和**同量级**
  —— 那是一条只许跑内差分的计时判据，它连同控制臂与反证臂住在 `benchmarks/session_action_cost.py`。
  留在这里的是**集合与计数**：八个名字一格不少、只有问它的那条答案带那一块、两条读数只增不减、
  每个括号至少动了一条。
* **无名那一段看得见新那一相**（纯函数 + 喂坏读数）：每拍**无名**那一段 = 每拍进程 CPU − 有名各相
  之和；把 `viewport_beat_present` 记成 0 的那一份读数必须让这一相重新掉回无名里。它判的是**读数的
  形状**（这一相真的在有名的那一半里，不是加了一格空读数），不是机器上那一段有多大 —— 那一段的大小
  是墙钟结论，住 bench 与真资产括号（ADR-0037 / ADR-0040 决定 5），不进这条预算。

harness 与别处共用：起窗口、发请求、收答案都是 tests/test_92_control_port.py 那个 Port（同一形状，
一个窗口跑完整串 op）；真资产由 tests/ground_truth.py 定位（缺 ⇒ 红，不 skip）。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
from test_92_control_port import Port                  # noqa: E402 —— 既有那个起真窗口的 harness

#: 那八个相位的稳定名（产品那边同一组名字；判据按名字取值，所以这里也按名字写一份期望）。
#: 最后那一个就是常驻那一拍里"交给窗口 + 画出去"那半：它今天不再是无名的那一段，所以它有一个名字。
PHASE_NAMES = ("edit_digest", "motion_encode", "viewport_assembly", "evaluation_replay",
               "state_and_log", "outline_and_live_range", "real_time_world_advance",
               "viewport_beat_present")
#: 常驻那一拍里"交给窗口 + 画出去"那一半的名字（上面那份期望里最后那一个，单独取出来按名字用）。
PRESENT_PHASE = "viewport_beat_present"
#: 那条按需的只读请求，以及它多出来的那一格的名字。
PHASES_OP = "phases"
#: 那两条读数的名字（计数与毫秒）。
CALLS_KEY = "calls"
MS_KEY = "ms"
#: 命令行那一侧（只读声明表，一个窗口都不起）：`mmdm --api-json` 是控制端口声明的机器可读出口，
#: 生成的端口文档就是从它渲染的。
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
#: 相位声明在出口里的位置：control_port → phase_fields（每条三格：name / required / meaning）。
DECLARED_PHASE_TABLE = "phase_fields"
#: 一个括号里那**一条**请求：先挪游标到 500，再点名要那一帧要画的那批字节（读那条路），
#: 另一条括号改一个键（编辑命令）。
#: 为什么括号里要带那条**点名**的读：挪游标那条路（set_frame）按规格**什么都不算** —— 世界只在
#: 有人点名要一个需要它的读数时才走过去，所以只挪游标的括号里那一相一次都不会动。为什么擦到 500
#: 而不是第 5 帧：一条**什么都没改**的命令不再重算整份编辑数据摘要，近处的擦洗里相里那几步也只剩
#: 装配那几十毫秒；到第 500 帧时相里真的走了一步（连续重放到这一帧 + 装配），"每个括号至少动了一条
#: 读数"这条判据才不是说空话。（这两笔账的**比**是搬走的那条判据，见模块 docstring。）
READ_COMMAND = "mmdm.invoke_operator('set_frame', frame=500)['data']\nmmdm.invoke_operator('appearance')['data']"
EDIT_COMMAND = "mmdm.invoke_operator('edit_pose', component='py', value=1.5)['data']"
SELECT_BONE = "mmdm.invoke_operator('select_bone', index=0)['data']"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def reading_problems(block, label):
    """一块相位读数：八个名字一个不少，每条两格（计数是不小于零的整数、毫秒是不小于零的数）。"""
    problems = []
    if not isinstance(block, dict):
        return ["%s: there is no phase block at all (%r)" % (label, block)]
    missing = sorted(set(PHASE_NAMES) - set(block))
    if missing:
        problems.append("%s: the phase block carries no reading for %s (it carries %r)"
                        % (label, ", ".join(missing), sorted(block)))
    for name in PHASE_NAMES:
        reading = block.get(name)
        if not isinstance(reading, dict):
            problems.append("%s: the reading for %s is not an object of two cells (%r)"
                            % (label, name, reading))
            continue
        calls = reading.get(CALLS_KEY)
        if isinstance(calls, bool) or not isinstance(calls, int) or calls < 0:
            problems.append("%s: the call count of %s is not a count of runs (%r)"
                            % (label, name, calls))
        ms = reading.get(MS_KEY)
        if isinstance(ms, bool) or not isinstance(ms, (int, float)) or ms < 0:
            problems.append("%s: the milliseconds of %s are not a total in milliseconds (%r)"
                            % (label, name, ms))
    return problems


def delta_of(before, after):
    """两次累计读数之差：按**名字**减，不假设顺序，也不假设一共几个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {
            CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
            MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6),
        }
    return delta


def declared_phase_names_problems(label, declared, expected):
    """声明表里的相位名单与这一份期望必须是**同一组**名字（少一个、多一个都点名）。空 = 一致。"""
    problems = []
    missing = sorted(set(expected) - set(declared))
    extra = sorted(set(declared) - set(expected))
    if missing:
        problems.append("%s: the names this criterion expects are missing over there: %s (it declares %s)"
                        % (label, missing, sorted(declared)))
    if extra:
        problems.append("%s: it declares names this criterion does not expect: %s (it declares %s)"
                        % (label, extra, sorted(declared)))
    return problems


def read_declared_phase_names():
    """`mmdm --api-json` 里那一份相位声明（控制端口收什么，第一次不读实现就读得到）。"""
    proc = subprocess.run([CLI, "--api-json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          encoding="utf-8", errors="replace", timeout=300)
    if proc.returncode != 0:
        raise AssertionError("--api-json answered rc=%s: %s" % (proc.returncode, fold(proc.stderr)))
    payload = json.loads(proc.stdout)
    table = ((payload.get("control_port") or {}).get(DECLARED_PHASE_TABLE)) or []
    if not isinstance(table, list):
        raise AssertionError("the control port's %s is not a table of field declarations (%r)"
                             % (DECLARED_PHASE_TABLE, table))
    return [str(row.get("name") or "") for row in table if isinstance(row, dict)]


def named_ms(delta):
    """这一段读数里**有名**各相的毫秒和（按名字一个一个读；缺格当 0，不假设一共几个名字）。"""
    return sum(float((delta.get(name) or {}).get(MS_KEY) or 0.0) for name in delta)


def unnamed_ms_per_beat(cpu_ms, delta, beats):
    """每拍**无名**那一段 = 每拍进程 CPU − 有名各相之和。两个数都是喂进来的读数。"""
    return round((float(cpu_ms) - named_ms(delta)) / float(beats), 6)


def the_present_half_names_money_problems(label, cpu_ms, beats, delta):
    """把"画出去那半"那一相记成 0 之后，无名那一段必须**重新出现**它自己那一段大小。

    射程：这条判的是**读数的形状**能看见这件事 —— 那一相真的被算进了有名的一半（不是加了一格空
    读数），而且无名那一段真的因此变小。它不判机器上那一段有多大：那是墙钟结论，住 bench 与真资产
    括号（ADR-0037 / ADR-0040 决定 5）。
    """
    reading = delta.get(PRESENT_PHASE)
    if not isinstance(reading, dict):
        return ["%s: this reading carries no %s at all (it carries %s), so the half that hands the beat"
                " over and draws it is not named anywhere" % (label, PRESENT_PHASE, sorted(delta))]
    present_ms = float(reading.get(MS_KEY) or 0.0)
    if present_ms <= 0.0:
        return ["%s: %s recorded %r over this stretch: a phase recorded as 0 leaves the unnamed band"
                " exactly where it was, so the money this beat spends on presenting is invisible again"
                " (%s)" % (label, PRESENT_PHASE, reading.get(MS_KEY), json.dumps(reading))]
    problems = []
    with_it = unnamed_ms_per_beat(cpu_ms, delta, beats)
    blanked = dict(delta, **{PRESENT_PHASE: {CALLS_KEY: 0, MS_KEY: 0.0}})
    without = unnamed_ms_per_beat(cpu_ms, blanked, beats)
    per_beat = round(present_ms / float(beats), 6)
    if abs(round(without - with_it, 6) - per_beat) > 1e-6:
        problems.append("%s: blanking %s out grows the unnamed band by %r ms per beat while that phase"
                        " recorded %r ms over %r beat(s) (%r ms per beat): the band is not that sum"
                        % (label, PRESENT_PHASE, round(without - with_it, 6), present_ms, beats, per_beat))
    return problems


def non_decreasing_problems(earlier, later, label):
    """累计读数：后一次读到的每一个名字都不许比前一次小（计数与毫秒都是）。"""
    problems = []
    for name in sorted(set(earlier) | set(later)):
        was = earlier.get(name) if isinstance(earlier.get(name), dict) else {}
        now = later.get(name) if isinstance(later.get(name), dict) else {}
        for key in (CALLS_KEY, MS_KEY):
            if float(now.get(key) or 0.0) < float(was.get(key) or 0.0):
                problems.append("%s: %s went DOWN between two reads (%s: %r -> %r): this block is the"
                                " accumulation of a whole session, not a per-request reading"
                                % (label, name, key, was.get(key), now.get(key)))
    return problems


class ThePhasesOfACommandAreReadableTest(unittest.TestCase):
    """一台无真窗口的会话上，八个相位按名字读得到；只有问它的那条答案带它；两条读数在一串读取之间只增不减；名字与声明同一组。"""

    @classmethod
    def setUpClass(cls):
        #   真资产先定位：缺了要红，而红之前不该先付一次窗口冷启。
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t102-phases")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        #   单调那一条判的那些读取：**一个会话之内**按顺序的每一次（见下面为什么不含装载之前那一次）。
        cls.reads = []
        cls.answers = {}        # op -> 那一封答案的顶层键集合
        cls.brackets = {}       # 括号名 -> 那一段的读数

        #   一串 op 都在这一台窗口上：装载（模型 + 动作）、两条括号、若干次按需读数。
        #   单调那一条只判**一个会话之内**的读取：会话被换上来时这份账要清零（它属于那个会话），
        #   所以跨一次装载去比大小读的是清零，不是累计。
        before_any_session = cls.ask({"op": PHASES_OP})
        cls.answers[PHASES_OP] = set(before_any_session.keys())
        cls.before_any_session = before_any_session.get(PHASES_OP)
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % cls.motion)):
            answer = cls.run_command(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.reads.append(("after the session was opened", cls.phases()))
        with_a_session = cls.ask({"op": PHASES_OP})
        cls.answers[PHASES_OP] = set(with_a_session.keys())
        cls.phase_block = with_a_session.get(PHASES_OP)
        cls.window_state = with_a_session.get("state") or {}

        cls.run_command(SELECT_BONE)                       # 编辑那条命令要先有一根选中的骨（括号之外）
        cls.brackets["read"] = cls.bracket("set_frame+appearance", READ_COMMAND)
        cls.brackets["edit"] = cls.bracket("edit_pose", EDIT_COMMAND)
        #   普通答案那几封：一条跑了脚本的、一条按需的控件读数、一条控制类的。
        cls.answers["run_script"] = set(cls.run_command("mmdm.invoke_operator('state')['data']").keys())
        cls.answers["widgets"] = set(cls.ask({"op": "widgets"}).keys())
        cls.answers["status"] = set(cls.ask({"op": "status"}).keys())

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一台窗口上的几件小事（只有一处实现，判据不自己拼请求）----

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request, read_timeout=900)

    @classmethod
    def run_command(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def phases(cls):
        block = cls.ask({"op": PHASES_OP}).get(PHASES_OP)
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, label, code):
        """一个括号：读一次、跑**一条**会话上的动作、再读一次。原始数字在这里就打出来。"""
        before = cls.phases()
        cls.reads.append(("%s: before" % label, before))
        answer = cls.run_command(code)
        after = cls.phases()
        cls.reads.append(("%s: after" % label, after))
        delta = delta_of(before, after)
        print("[T102] bracket %s: %s" % (label, code))
        print("[T102]   duration_ms=%r queue.waited_ms=%r ok=%r refused=%r"
              % (answer.get("duration_ms"), (answer.get("queue") or {}).get("waited_ms"),
                 answer.get("ok"), answer.get("refused")))
        for name in PHASE_NAMES:
            reading = delta.get(name) or {}
            print("[T102]   %-24s calls=%-4s ms=%s"
                  % (name, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        return {"label": label, "code": code, "answer": answer, "delta": delta,
                "duration_ms": answer.get("duration_ms")}

    # ---- 判据 ----

    def test_a_session_without_a_real_window_reads_the_eight_phases_by_name(self):
        #   读数取自**一次真跑**：这台窗口离屏（没有真窗口），会话就开在上面。
        #   "有没有真窗口"**不在**会话状态里（它是**宿主**的事实）⇒ 这条判据问那个宿主：要宿主能力的
        #   那条动作在离屏那个空壳上按**具名拒绝**（rc=2）—— 于是"这一台不是真窗口"是一格读数，
        #   而不是少了一格。
        self.assertNotIn("has_window", self.window_state,
                         "the session state document still carries the window cell: %s"
                         % fold(json.dumps(self.window_state)))
        self.assertEqual(self.ask({"op": "run_operator", "operator": "window",
                                   "context": "invoke"}).get("exit_code"), 2,
                         "the window operator did not refuse by name on this offscreen window: %s"
                         % fold(json.dumps(self.window_state)))
        self.assertIs(self.window_state.get("has_session"), True,
                      "there is no session to read phases for: %s" % fold(json.dumps(self.window_state)))
        problems = reading_problems(self.phase_block, "a phase reading on that session")
        self.assertEqual(problems, [], "\n".join(problems))
        #   同一个形状在**没有会话**的时候也成立：那一块不是"会话开起来之后才长出来的一格"。
        problems = reading_problems(self.before_any_session, "a phase reading before any session")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T102] the session reads the eight phases by name: %s" % json.dumps(self.phase_block))

    def test_an_ordinary_answer_carries_no_phase_block(self):
        ordinary = self.answers.get("run_script")
        with_the_block = self.answers.get(PHASES_OP)
        self.assertTrue(ordinary, "no run_script answer was recorded")
        self.assertTrue(with_the_block, "no phases answer was recorded")
        extra = sorted(with_the_block - ordinary)
        missing = sorted(ordinary - with_the_block)
        self.assertEqual(missing, [],
                         "the phases answer is missing fields the ordinary answer carries: %s" % missing)
        self.assertEqual(extra, [PHASES_OP],
                         "a phases answer differs from an ordinary answer by %s, and the only thing it"
                         " may add is %r (an ordinary answer carrying a phase block would make every"
                         " answer a reading)" % (extra, PHASES_OP))
        for op in ("status", "widgets"):
            keys = self.answers.get(op) or set()
            self.assertNotIn(PHASES_OP, keys,
                             "a %s answer carries a phase block too (%s): the reading is supposed to"
                             " appear only in the answer to the request that asks for it"
                             % (op, sorted(keys)))

    def test_the_two_readings_only_grow_between_reads(self):
        problems = []
        for (was_label, was), (now_label, now) in zip(self.reads, self.reads[1:]):
            problems += non_decreasing_problems(was, now, "%s -> %s" % (was_label, now_label))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_bracket_moved_at_least_one_of_the_two_readings(self):
        for name, bracket in sorted(self.brackets.items()):
            moved = [phase for phase in PHASE_NAMES
                     if int((bracket["delta"].get(phase) or {}).get(CALLS_KEY) or 0) > 0]
            self.assertTrue(moved, "the %s bracket moved not one call count: %s"
                            % (name, json.dumps(bracket["delta"])))

    def test_the_names_are_the_ones_the_declaration_declares(self):
        #   三条缝上的同一组名字：这一份期望、端口声明表（--api-json，生成的端口文档就是从它渲染的）、
        #   以及这一台会话真的答出来的那一块。反证臂：把声明里的新那一相拿掉，这条必须红并点名它。
        declared = read_declared_phase_names()
        print("[T102] the declaration declares these phase names: %s" % json.dumps(sorted(declared)))
        problems = declared_phase_names_problems("the port declaration (mmdm --api-json)",
                                                declared, PHASE_NAMES)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(sorted(self.phase_block), sorted(PHASE_NAMES),
                         "the answer carries %s while this criterion expects %s"
                         % (sorted(self.phase_block), sorted(PHASE_NAMES)))
        self.assertIn(PRESENT_PHASE, self.phase_block,
                      "the half of one beat that hands the world over and draws it is read out of the"
                      " accumulations by name too: %s" % json.dumps(self.phase_block))
        counter = declared_phase_names_problems(
            "a declaration that has no name for the present half",
            [name for name in declared if name != PRESENT_PHASE], PHASE_NAMES)
        self.assertTrue(counter, "a declaration without %s is judged as fine => this criterion spins on"
                                 " nothing" % PRESENT_PHASE)
        self.assertIn(PRESENT_PHASE, "\n".join(counter),
                      "when it goes red it has to name the phase that is missing: %s" % counter)


class ThePresentHalfComesOutOfTheUnnamedBandTest(unittest.TestCase):
    """每拍**无名**那一段 = 每拍进程 CPU − 有名各相之和：新那一相必须真的把那一半从无名里挪走。

    这里喂进来的是**读数**：进程外那台量尺（GetProcessTimes 差 ÷ 拍数）与相位块都是喂进来的数，
    所以这条判的是**读数的形状**（那一相真的在有名的那一半里，不是加了一格空读数），不是机器上那段
    有多大 —— 那一段的大小是墙钟结论，住 bench 与真资产括号（ADR-0037 / ADR-0040 决定 5）。
    """

    #: 喂进来的形状：票 01「收尾后重量」那一节的量级（每拍工作 ≈4.2 ms、每拍进程 CPU ≈7.3 ms）。
    #: 它们是这一条判据的**输入**，不是本模块在机器上量到的东西。
    BEATS = 180
    CPU_MS_PER_BEAT = 7.3
    NAMED_MS_PER_BEAT = {"real_time_world_advance": 3.9, "viewport_assembly": 0.3, PRESENT_PHASE: 1.6}

    @classmethod
    def fed(cls, present_ms_per_beat):
        """一份喂进来的读数：那三相按每拍的大小摊到这一段上，别的相一格不占。"""
        delta = {}
        for name in PHASE_NAMES:
            per_beat = cls.NAMED_MS_PER_BEAT.get(name, 0.0)
            if name == PRESENT_PHASE:
                per_beat = present_ms_per_beat
            delta[name] = {CALLS_KEY: cls.BEATS, MS_KEY: round(per_beat * cls.BEATS, 6)}
        return delta

    def test_the_present_half_comes_out_of_the_unnamed_band(self):
        #   控制臂：这一相记着自己那一段 ⇒ 无名那一段比"它记成 0"的那一份小，而且小的正好是它。
        delta = self.fed(self.NAMED_MS_PER_BEAT[PRESENT_PHASE])
        problems = the_present_half_names_money_problems("a fed reading", self.CPU_MS_PER_BEAT * self.BEATS,
                                                         self.BEATS, delta)
        self.assertEqual(problems, [], "\n".join(problems))
        with_it = unnamed_ms_per_beat(self.CPU_MS_PER_BEAT * self.BEATS, delta, self.BEATS)
        without = unnamed_ms_per_beat(self.CPU_MS_PER_BEAT * self.BEATS,
                                      dict(delta, **{PRESENT_PHASE: {CALLS_KEY: 0, MS_KEY: 0.0}}),
                                      self.BEATS)
        print("[T102] the unnamed band of the fed reading: %.3f ms/beat with %s named, %.3f ms/beat with"
              " it recorded as 0 (fed readings, not this machine)" % (with_it, PRESENT_PHASE, without))

    def test_a_present_half_recorded_as_zero_puts_that_money_back_into_the_unnamed_band(self):
        #   反证臂：同一份读数，只有这一相记成 0（别的一格都不动）⇒ 这一条必须红并点名它。
        delta = self.fed(0.0)
        problems = the_present_half_names_money_problems("a fed reading whose present half is 0",
                                                         self.CPU_MS_PER_BEAT * self.BEATS, self.BEATS, delta)
        self.assertTrue(problems, "a phase recorded as 0 ms is judged as naming the money: %s"
                        % json.dumps(delta))
        self.assertIn(PRESENT_PHASE, "\n".join(problems),
                      "when it goes red it has to name the phase it judged: %s" % problems)
        print("[T102] counter-proof arm: red as it must be -- %s" % fold("\n".join(problems)))

    def test_a_reading_without_that_phase_at_all_is_red_too(self):
        #   第二张坏读数：那一格整个缺席（相位账里没有这个名字）。同一件事的另一面。
        delta = {name: reading for name, reading in self.fed(1.6).items() if name != PRESENT_PHASE}
        problems = the_present_half_names_money_problems("a fed reading that has no such phase",
                                                         self.CPU_MS_PER_BEAT * self.BEATS, self.BEATS, delta)
        self.assertTrue(problems, "a reading that carries no %s at all is judged as fine" % PRESENT_PHASE)
        self.assertIn(PRESENT_PHASE, "\n".join(problems),
                      "when it goes red it has to name the phase that is missing: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
