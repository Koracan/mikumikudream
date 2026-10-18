#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""四条点名读数各是一条算子：点名就是点那条算子的名字，"就那几格"只在那一条答案里（票 04）。

判的是行为与集合，不判措辞：

* **哪几格属于哪一条读数**由两份声明互相判（都不抄一份名录）：会话那一族声明表里 kind =
  NamedReading 的那几行（名字就是算子名），与那份有类型的来源的**时机**那一列。时机那一列的名字
  说的就是它说的是哪一族（WhenEvidenceIsNamed / WhenAppearanceIsNamed / WhenDigestIsNamed /
  WhenTheDigestIsAboutAFrame），而 Always / WithTheSession 那两格是**每一条**答案都带的（信封 3 格
  + 会话自己那 22 格）⇒ 它们属于状态那一条读数（它就是那份文档）。两处声明**两向**判：时机里出现
  的读数必须在表里有一条读数行，表里每一条读数行也必须有时机认领它 —— 多一条少一条都红并点名
  那一格 / 那一行。
* **测出来的是同一个集合**：一台**没有窗口的宿主**上，四条读数各经**算子入口**答一次（run_operator 的
  invoke 路），每一条的答案（那一格 data）里**恰好**有它自己那一族 + 所有人都有的那 25 格：别的族
  一格都不许有（三条读数与两条动作各判一次，"点名一条不会顺手带出另一条"就是这一条）。
* **贵的那种只在那一条请求里被真算**：每个括号（读一次相位累计 → 发这条请求 → 再读一次）里，
  产物编码 / 视口装配 / 编辑数据摘要这三相各自只在该族点名时增长 —— 点证据 ⇒ motion_encode ≥ 1
  而另两相 0；点外观 ⇒ viewport_assembly ≥ 1 而另两相 0；点摘要（edit_data）⇒ edit_digest
  **恰好 1**（那就是"一次请求只算一次"）而另两相 0；点状态与两条动作 ⇒ 三相全是 0。
  值也真的产出了（字节数 > 0、两枚 sha256 是 64 位小写 hex、装配报的帧号就是会话此刻那一帧）。
* **两条面同值**（一次运行的那一份文档）：同一条读数经**算子入口**（控制端口那条 run_operator，
  context=invoke）与**脚本面**（脚本入口那条 `mmdm.invoke_operator(…)['data']`）各答一次，
  点名的那些格**逐位相同** —— 两个面答的不是"两次各自算出来的两份"，而是同一份实现的那一份。
* **状态那一条不需要一份现成的会话**：一个什么都没装载的会话上，算子面与脚本面答出来的格子集合
  相同（"还没有会话"正是那份文档里的一格 has_session）。
* **反证能红**（都只喂同一组判据函数，不去改产品）：把"每条答案都带上全部三族"的那份键集、
  把"点名的读数什么都没算 / 顺手算了另一族的"那份相位读数、把"一次请求算了两遍摘要"的那个计数
  各喂一次 ⇒ 必须红并点名它判的是哪一份、哪几格 / 哪几相、期望几遍。控制臂先自证真读数是绿的。

harness 与别处共用：起**没有窗口的宿主**、发请求、收答案都是 tests/windowless_host_support.py 的
PortOnAHostWithNoWindow（同一形状，一台宿主跑完整串请求）；真资产由 tests/ground_truth.py 定位
（缺 ⇒ 红，不 skip）。读数只来自这一台宿主自己交出来的答案与相位累计，不读源码（除了那两份
**声明**，它们就是"哪几格属于谁"的出处）。
"""
# 本模块**不起窗口进程**（票 14 把它那一族判据开在**没有窗口的宿主**上：`mmdm --session start` 起的
#   mmdm.exe，它不链 Qt），所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里**没有**一行
#   —— 迁移的理由逐条写在那个文件里那张判据宿主分布表上（WINDOWLESS_HOST_MODULES）。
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

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402 —— 那台没有窗口的宿主
#   两份**声明**（判据不抄名录）：那一族的行（含 kind 与算子面）与那份有类型的来源的格子时机。
from test_124_session_actions_are_operators import parse_rows as declaration_rows  # noqa: E402
#   算子面那几列（这条读数要传哪几个参数名）问产品：取数口只有一处（tests/api_json_support）。
from api_json_support import operator_face  # noqa: E402
from test_123_session_state_shape import (             # noqa: E402
    ALWAYS, WHEN_ABOUT_A_FRAME, WHEN_APPEARANCE, WHEN_DIGEST, WHEN_EVIDENCE, WITH_THE_SESSION,
    read_declared_cells,
)

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")

#: 那一行是哪一类读数（声明表里那一格的值）。
READING_KIND = "NamedReading"
#: 状态那一条的名字：Always / WithTheSession 那两格的时机不点名任何一族（它们属于它）。
STATE_READING = "state"
#: 那条按需的只读 op（分相累计）与它的计数格。
PHASES_OP = "phases"
CALLS_KEY = "calls"
#: 三条贵读数各自的"这一条请求真的算了它"那一相：名字来自产品那一份相位账
#: （tests/test_102 / 104 / 105 / 106 / 121 读的是同一组名字）。哪一条读数付哪一相就是本模块要判的
#: 那件事本身，所以这一份对应写在这里 —— 产品要是把某一族算到别的相上，这里就红。
WORK_PHASE = {"evidence": "motion_encode", "appearance": "viewport_assembly", "digest": "edit_digest"}
#: 那条命令一次都不许多跑的那三相（别的族的钱）。
EXPENSIVE_PHASES = ("motion_encode", "viewport_assembly", "edit_digest")
#: 摘要那一条的**参数**那一格（算子面上收的名字）与它答出来的**格子**那一格（那份文档里的键）。
DIGEST_SCOPE_PARAM = "scope"
DIGEST_SCOPE_CELL = "digest_scope"
#: 本模块点名的两个作用域：编辑数据（与帧无关）与某一个帧。
ABOUT_A_FRAME_SCOPE = "frame"
#: 两条动作（控制组）：它们不是读数，所以一条读数的格子都不许出现在它们的答案里。
ACTIONS = (("select_bone", {"index": "2"}), ("set_frame", {"frame": "5"}))
#: 这一台宿主上那串请求的起点：先选一根骨、再擦到一个便宜又确定的帧（与 test_105 / 106 同一个位置）。
WARM_BONE = 0
WARM_FRAME = 5
HEX64 = re.compile(r"^[0-9a-f]{64}$")
#: 脚本把一条命令自己的答案原样印出来的那一行的标记（与 test_105 / 121 同一种读法）。
ANSWER_MARK = "ANSWER"


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


# ---- 声明那一侧：哪几格属于哪一条读数（两处声明互相判，没有第三份名录） ----

def reading_names(rows):
    """声明表里 kind = NamedReading 的那几条读数（名字 = 那一行的名字 = 算子面的名字）。

    表里一行今天只有一个叫法（那个"旧面的名字"那一格没有了），所以这里读的就是算子面那个名字；
    "这一行有没有算子面"由 face_note 那一格说（非空 = 没有，那一格写的是为什么没有）。
    """
    return [row["name"] for row in rows if row["kind"] == READING_KIND]


def timing_owners(rows, table):
    """时机那一列 -> 它属于哪一条读数（**推导**出来的，不是这里抄的一份对应表）。

    时机那一列的名字说的就是它说的是哪一族（WhenEvidenceIsNamed / WhenAppearanceIsNamed / …），
    而"有哪几条读数"是声明表里 kind = NamedReading 的那几行。判据按**包含**把两处对上：一个时机
    必须被**恰好一条**读数认领。Always（信封那三格）与 WithTheSession（会话自己那 22 格）不点名
    任何一族 —— 每一条答案都带着它们，所以它们属于状态那一条（它就是那份文档）。
    """
    names = reading_names(rows)
    owners = {ALWAYS: STATE_READING, WITH_THE_SESSION: STATE_READING}
    problems = []
    for name, when, line in table:
        if when in owners:
            continue
        matched = [reading for reading in names if reading in when.lower()]
        if len(matched) != 1:
            problems.append("this criterion cannot tell which reading the timing %s belongs to (%s): it is"
                            " claimed by %r and the readings this table declares are %r"
                            % (when, line, matched, names))
            owners[when] = None
            continue
        owners[when] = matched[0]
    for reading in names:
        if reading not in owners.values():
            problems.append("the reading %s is declared with an operator face and no cell belongs to it (a"
                            " reading that carries no cell is not a reading)" % reading)
    return names, owners, problems


def family_cells(owners, table, reading, about_a_frame=True):
    """一条读数**该**带的那几格（顺序 = 声明表的顺序）。

    about_a_frame = 这条请求是不是"关于某一帧"的那一种：与帧无关的那一格（digest_frame）只在它真
    关于某一帧时才在（那一格的时机就是这么说的），所以那一条读数有两条臂各判一次。
    """
    out = []
    for name, when, _line in table:
        if owners.get(when) != reading:
            continue
        if when == WHEN_ABOUT_A_FRAME and not about_a_frame:
            continue
        out.append(name)
    return out


def cell_owner(owners, table, cell):
    """这一格属于哪一条读数（不属于任何一条 = None）。"""
    for name, when, _line in table:
        if name == cell:
            return owners.get(when)
    return None


# ---- 判据（纯算术：把一份读数喂进来判红不红 —— 反证臂喂的就是造出来的那一份） ----

def reading_answer_problems(label, cells, wanted, owners, table, shared=STATE_READING):
    """一份答案的格子：该有的（wanted）一格不少，别的族的**一格都不许有**。-> [problem, ...]

    状态那一条的格子是**每一条**答案都带的（它就是那份文档），所以它们不算"别的族"（shared）。

    它只用一份键集，所以把"每条答案都带上全部三族"的那一份喂进来它照样判 —— 反证臂就是这么做的。
    """
    got = set(cells)
    wanted_set = set(wanted)
    problems = []
    missing = [name for name in wanted if name not in got]
    if missing:
        problems.append("%s: this request named one reading and its answer is missing %d of that family's"
                        " cell(s): %s" % (label, len(missing), ", ".join(missing)))
    stray = []
    for name in sorted(got):
        if name in wanted_set:
            continue
        where = cell_owner(owners, table, name)
        if where in (label, shared):
            continue
        stray.append("%s (%s)" % (name, where or "no reading at all"))
    if stray:
        problems.append("%s: this answer carries cells of a reading this request did not name: %s - naming"
                        " one reading must not drag another one in" % (label, ", ".join(stray)))
    return problems


def phase_problems(label, delta, wanted):
    """一个括号里那几相各跑了几次：wanted = {相位名: (下限, 上限)}，None 表示不限。-> [problem, ...]

    它只用两次读数之差那几个数，所以反证臂喂给它的就是造出来的一份相位读数。
    """
    problems = []
    for phase, (low, high) in sorted(wanted.items()):
        reading = delta.get(phase)
        calls = reading.get(CALLS_KEY) if isinstance(reading, dict) else None
        if isinstance(calls, bool) or not isinstance(calls, int):
            problems.append("%s: this bracket carries no call count for %s (the reading is %r)"
                            % (label, phase, delta.get(phase)))
            continue
        if low is not None and calls < low:
            problems.append("%s: %s ran %d time(s) inside this bracket; naming this reading is what pays for"
                            " that work, so it is supposed to run at least %d (%s)"
                            % (label, phase, calls, low, json.dumps(reading)))
        if high is not None and calls > high:
            problems.append("%s: %s ran %d time(s) inside this bracket; that work belongs to another"
                            " reading's request, so it is supposed to run at most %d (%s)"
                            % (label, phase, calls, high, json.dumps(reading)))
    return problems


def quiet_phases(working=None, exact=None):
    """那三相的期望次数：干活的那一相按 exact / 至少一次，别的全是 0。"""
    wanted = dict((phase, (0, 0)) for phase in EXPENSIVE_PHASES)
    if working is not None:
        wanted[working] = exact if exact is not None else (1, None)
    return wanted


def same_cells_problems(label, one, other, names, left, right):
    """两条面答出来的那几格逐位相同（one = 左面那一份答案，other = 右面那一份）。"""
    problems = []
    for name in names:
        if one.get(name) != other.get(name):
            problems.append("%s: the %s answer says %s=%r and the %s answer says %r - the two faces run the"
                            " same one implementation, so the cells this request named cannot be two"
                            " different readings" % (label, left, name, one.get(name), right, other.get(name)))
    return problems


class TheReadingDeclarationIsOneTableTest(unittest.TestCase):
    """声明那一侧（不起窗口）：四条读数各有一条读数行、各有一个算子面，而格子归属两处互相判。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = declaration_rows()
        cls.table = read_declared_cells()
        cls.names, cls.owners, cls.problems = timing_owners(cls.rows, cls.table)
        proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT)
        cls.rc, cls.payload = proc.returncode, json.loads(proc.stdout)

    def test_the_declaration_has_exactly_four_readings_and_each_has_a_face(self):
        print("[T125] the readings this declaration table names: %r" % (self.names,))
        self.assertEqual(len(self.names), 4,
                         "the session declaration table names %d row(s) as a named reading: %r"
                         % (len(self.names), self.names))
        #   这一行的名字就是它算子面的名字（face_note 空 = 有算子面）；"没有算子面"那几行另有主
        #   （tests/test_124 与机读出口逐行对账）。这里问的是：读数那几行报出来的名字就是它自己。
        faces = dict((row["name"], row["face"]) for row in self.rows if row["kind"] == READING_KIND)
        for reading in self.names:
            with self.subTest(reading=reading):
                self.assertEqual(faces.get(reading), reading,
                                 "the reading %s does not declare its own name as its operator face (%r):"
                                 " naming a reading is naming that operator" % (reading, faces.get(reading)))

    def test_the_reading_rows_do_not_carry_the_face_note_any_more(self):
        #   那一格的话说的是"这一行还没有算子面、为什么没有"：读数面已经在了，那句话留着就是旧值。
        for row in self.rows:
            if row["kind"] != READING_KIND:
                continue
            with self.subTest(reading=row["name"]):
                self.assertEqual(row["face_note"], "",
                                 "the reading %s still declares a face note (%r) while its face %s is"
                                 " registered: that cell is 'why this row has no face'"
                                 % (row["name"], row["face_note"][:60], row["face"] or "(none)"))

    def test_every_cell_of_the_state_document_belongs_to_exactly_one_reading(self):
        print("[T125] the readings and the timings they own: %r" % (self.owners,))
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        for reading in self.names:
            with self.subTest(reading=reading):
                self.assertTrue(family_cells(self.owners, self.table, reading),
                                "the reading %s owns no cell of the state document" % reading)
        #   状态那一条就是那份文档本身：它那一格里装着所有人都有的那几格。
        self.assertEqual(sorted(family_cells(self.owners, self.table, STATE_READING, True)),
                         sorted(name for name, when, _line in self.table
                                if when in (ALWAYS, WITH_THE_SESSION)),
                         "the state reading does not own the cells every answer carries")

    def test_the_exit_reports_those_faces_and_their_data_declaration(self):
        #   "注册表里真的有这四条"与"它们声明自己的答案带数据"：名字从声明表推导，不在这里抄一份。
        self.assertEqual(self.rc, 0, "mmdm --api-json is not green (rc=%d)" % self.rc)
        listed = dict((entry["name"], entry) for entry in self.payload.get("operators") or [])
        for reading in self.names:
            with self.subTest(reading=reading):
                entry = listed.get(reading)
                self.assertIsNotNone(entry, "the exit does not report the operator %s at all" % reading)
                self.assertIs(entry.get("answer_carries_data"), True,
                              "the operator %s does not declare that its answer carries data, and the cells of a"
                              " named reading travel in that half" % reading)
                self.assertTrue(entry.get("visible"),
                                "the operator %s is not visible: a named reading is a name a caller names"
                                % reading)


class TheReadingsAnswerThroughTheOperatorFaceTest(unittest.TestCase):
    """一台**没有窗口的宿主**上：四条读数各经算子入口答一次，格子、相位账与两条面同值都从这里读。"""

    @classmethod
    def setUpClass(cls):
        #   真资产先定位：缺了要红，而红之前不该先把那台宿主起起来。
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.rows = declaration_rows()
        cls.face = operator_face()
        cls.table = read_declared_cells()
        cls.names, cls.owners, cls.problems = timing_owners(cls.rows, cls.table)
        cls.base = family_cells(cls.owners, cls.table, STATE_READING, True)
        cls.port = PortOnAHostWithNoWindow(label="t125-readings")
        if cls.port.port is None:
            raise AssertionError("the host opened no control port at all: %s"
                                 % fold(" | ".join(cls.port.lines)))
        #   一个什么都没装载的会话：读状态那一条在这里就得答得出来（脚本面那一条 state 也是）。
        cls.empty = {"operator": cls.operator_answer("state"),
                     "script": cls.script_face_answer(cls.script_face_call("state"))}
        #   装载真资产，再选一根骨、擦到一个便宜又确定的帧（照 test_105 的位置来）。
        cls.load(cls.model, cls.motion)
        cls.run_script("mmdm.invoke_operator('select_bone', index=%d)['data']\nmmdm.invoke_operator('set_frame', frame=%d)['data']"
                       % (WARM_BONE, WARM_FRAME))
        cls.script_face = {}
        #   四条读数各一个括号：括号里只有这一条请求，读的就是它自己那几相。
        cls.readings = {}
        for reading in cls.names:
            params = cls.params_of(reading)
            about_a_frame = params.get(DIGEST_SCOPE_PARAM) == ABOUT_A_FRAME_SCOPE
            cls.readings[reading] = cls.bracket(reading, reading, params, about_a_frame)
            if reading == STATE_READING:
                #   状态那一条要与**另一端**那条面（脚本面）对着判，而那份文档是**现读**的（别的读数
                #   跑过之后像 world_frame 这样的一格会跟着走）⇒ 这一对必须紧挨着取。
                cls.script_face[reading] = cls.script_face_answer(cls.script_face_call(reading))
        #   摘要那一条的第二条臂：点名一个"关于某一帧"的作用域（那一格的时机就是这么说的）。
        cls.about_a_frame = cls.bracket("digest (about a frame)", "digest",
                                        cls.params_of("digest", ABOUT_A_FRAME_SCOPE), True)
        #   两条动作（控制组）：它们不是读数，答案里一条读数格子都不许有。
        cls.actions = dict((name, cls.bracket(name, name, params, False)) for name, params in ACTIONS)
        #   同一个会话状态上，其余三条读数再经脚本面各答一次：那些格必须同值（它们都是会话状态的
        #   函数：动作跑过之后也还是同一份读数的同一个值）。
        for reading in cls.names:
            if reading in cls.script_face:
                continue
            cls.script_face[reading] = cls.script_face_answer(cls.script_face_call(reading))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一台宿主上的几件小事（只有一处实现，判据不自己拼请求）----

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_script(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def load(cls, model, motion):
        answer = cls.run_script("mmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']"
                                % (model, motion))
        if answer.get("exit_code") != 0:
            raise AssertionError("the fixtures did not load: %s" % fold(json.dumps(answer)))

    @classmethod
    def params_of(cls, reading, scope="edit_data"):
        """这一条读数的参数：**名字问产品**（机读出口逐条算子报的 params[].name），值按要点的那一种填。

        名字这一格是**算子面**的事实（这条读数收哪几个参数），产品自己报得出来，所以不从声明表的
        源码文本里读 —— 那一份文本只有一个读者（tests/test_124 的 parse_rows），而且它读的应当是
        "表怎么说"，不是"这条入口收什么"。
        """
        entry = cls.face.get(reading) or {}
        names = [str(param.get("name", "")) for param in entry.get("params") or []]
        return dict((name, scope if name == DIGEST_SCOPE_PARAM else "None") for name in names)

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker + " "):
                return json.loads(line[len(marker) + 1:])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    @classmethod
    def script_face_call(cls, reading):
        """同一条读数在**脚本面**上怎么调（`mmdm.invoke_operator(name, …)['data']`）。

        参数与值取自声明表本身（params_of）：没有参数的那几条就是光点名；摘要那一条四个格子照声明
        补齐，三格上下文一律 None（= 用会话此刻那一份），与另一条面前面拼的是同一条调用。
        """
        params = cls.params_of(reading)
        rendered = "".join(", %s=%r" % (name, params[name]) for name in sorted(params))
        return "mmdm.invoke_operator(%r%s)['data']" % (reading, rendered)

    @classmethod
    def script_face_answer(cls, call):
        """脚本面那一次调用印出来的那份数据（端口那一侧的答案是另一条面，见 operator_answer）。"""
        answer = cls.run_script("import json\nprint(%r, json.dumps(%s, sort_keys=True))"
                                % (ANSWER_MARK, call))
        return cls.printed(answer, ANSWER_MARK)

    @classmethod
    def operator_answer(cls, reading, params=None):
        """一条读数经**算子入口**答出来的那一份（数据那一格就是这次运行产出的那份文档）。"""
        answer = cls.ask({"op": "run_operator", "operator": reading, "params": params or {},
                          "context": "invoke"})
        if answer.get("exit_code") != 0:
            raise AssertionError("the operator %s did not run: %s" % (reading, fold(json.dumps(answer))))
        data = answer.get("data")
        if not isinstance(data, dict):
            raise AssertionError("the operator %s answered no data cell at all: %s"
                                 % (reading, fold(json.dumps(answer))))
        return {"answer": answer, "cells": sorted(data), "data": data}

    @classmethod
    def calls(cls):
        """相位账的调用计数（按名字取，不假设顺序，也不假设只有这几相）。"""
        block = cls.ask({"op": PHASES_OP}).get(PHASES_OP) or {}
        return dict((name, (reading or {}).get(CALLS_KEY)) for name, reading in block.items())

    @classmethod
    def bracket(cls, label, reading, params, about_a_frame):
        """一个括号：读一次相位累计 → 发这一条请求 → 再读一次；两次之差就是这个括号的开销。"""
        before = cls.calls()
        found = cls.operator_answer(reading, params)
        after = cls.calls()
        delta = dict((name, {CALLS_KEY: (after.get(name) or 0) - (before.get(name) or 0)})
                     for name in sorted(set(before) | set(after)))
        record = {"label": label, "reading": reading, "params": params, "about_a_frame": about_a_frame,
                  "operator": found, "delta": delta}
        print("[T125] bracket %s: %s" % (label, json.dumps(params, sort_keys=True)))
        print("[T125]   exit_code=%r cells=%s"
              % (found["answer"].get("exit_code"), json.dumps(found["cells"])))
        print("[T125]   %s" % json.dumps(dict((name, reading[CALLS_KEY])
                                              for name, reading in sorted(delta.items())
                                              if reading[CALLS_KEY])))
        return record

    def family_of_everyone(self):
        """四条读数全部的格子（反证臂要的"每条答案都带上全部三族"那一份键集）。"""
        out = []
        for reading in self.names:
            out += family_cells(self.owners, self.table, reading, True)
        return sorted(set(out) - set(self.base))

    # ---- 判据 ----

    def test_the_state_reading_answers_on_a_session_with_nothing_loaded(self):
        #   那一条读的是"这份文档现在长什么样"，所以没有现成会话也得答（"还没有会话"正是文档里的一格）。
        operator = self.empty["operator"]
        script_face = self.empty["script"]
        print("[T125] an empty session: the operator says has_session=%r and the script face says %r"
              % (operator["data"].get("has_session"), script_face.get("has_session")))
        self.assertEqual(operator["cells"], sorted(script_face),
                         "the state reading answers a different document on a session with nothing loaded than"
                         " the script face does: %r vs %r" % (operator["cells"], sorted(script_face)))
        self.assertIs(operator["data"].get("has_session"), False,
                      "the premise of this criterion is a session with nothing loaded: %s"
                      % json.dumps(operator["data"])[:400])
        problems = reading_answer_problems("the state reading on an empty session", operator["cells"],
                                           self.base, self.owners, self.table)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_each_reading_answers_with_exactly_its_own_family(self):
        problems = []
        for reading in self.names:
            record = self.readings[reading]
            wanted = family_cells(self.owners, self.table, reading, record["about_a_frame"])
            print("[T125] the %s reading answered %s" % (reading, json.dumps(record["operator"]["cells"])))
            self.assertTrue(wanted, "the reading %s owns no declared cell" % reading)
            problems += reading_answer_problems(reading, record["operator"]["cells"], wanted,
                                                self.owners, self.table)
        #   两条动作：一条读数格子都不许有（它们的答案就是那份所有人都有的文档）。
        for name, record in sorted(self.actions.items()):
            problems += reading_answer_problems(name, record["operator"]["cells"], self.base,
                                                self.owners, self.table)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_naming_a_reading_pays_for_that_family_s_work_and_nothing_else(self):
        problems = []
        for reading in self.names:
            record = self.readings[reading]
            print("[T125] the %s bracket: %s" % (reading, json.dumps(record["delta"])))
            problems += phase_problems("naming the %s reading" % reading, record["delta"],
                                       quiet_phases(WORK_PHASE.get(reading)))
        for name, record in sorted(self.actions.items()):
            problems += phase_problems("naming the action %s" % name, record["delta"], quiet_phases(None))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_named_work_is_really_done_and_once_per_request(self):
        #   值真的产出了没有（不是"某一相动了一下"）：字节数 > 0、两枚 sha256 是 64 位小写 hex。
        evidence = self.readings["evidence"]["operator"]["data"]
        print("[T125] the evidence reading: %r bytes sha256=%s"
              % (evidence.get("product_bytes"), evidence.get("product_sha256")))
        self.assertGreater(int(evidence.get("product_bytes") or 0), 0,
                           "the evidence reading answered a product of zero bytes: %s"
                           % json.dumps(evidence)[:400])
        self.assertRegex(str(evidence.get("product_sha256")), HEX64,
                         "the evidence reading answered no sha256: %r" % evidence.get("product_sha256"))
        appearance = self.readings["appearance"]["operator"]["data"]
        print("[T125] the appearance reading: %s batch_sha256=%s"
              % (appearance.get("upload_identity"), appearance.get("upload_batch_sha256")))
        self.assertRegex(str(appearance.get("upload_batch_sha256")), HEX64,
                         "the appearance reading answered no sha256 for the batch: %r"
                         % appearance.get("upload_batch_sha256"))
        self.assertGreater(int(appearance.get("upload_vertices") or 0), 0,
                           "the appearance reading answered a batch with no vertex in it: %s"
                           % json.dumps(appearance)[:400])
        self.assertEqual(int(appearance.get("upload_frame")), WARM_FRAME,
                         "the assembly the appearance reading answered is not for the frame the session"
                         " stands on: %s" % json.dumps(appearance)[:400])
        #   一次请求算一遍摘要（不是两遍）：编辑数据那一份的相位计数**恰好 1**。
        arm = self.readings["digest"]
        problems = phase_problems("naming the digest reading (edit_data)", arm["delta"],
                                  quiet_phases(WORK_PHASE["digest"], exact=(1, 1)))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertRegex(str(arm["operator"]["data"].get("digest_value")), HEX64,
                         "the digest reading answered no sha256: %s"
                         % json.dumps(arm["operator"]["data"])[:400])

    def test_the_digest_arm_about_a_frame_carries_the_frame_it_is_about(self):
        #   那一格的时机是"这一份摘要与某一帧有关"：点名 edit_data 时它**缺席**（不是 0、不是 -1），
        #   点名 frame 时它在，且就是会话此刻那一帧（三格 None = 用会话自己那一份）。
        about = self.about_a_frame
        not_about = self.readings["digest"]
        with_frame = family_cells(self.owners, self.table, "digest", True)
        without_frame = family_cells(self.owners, self.table, "digest", False)
        conditional = [name for name in with_frame if name not in without_frame]
        print("[T125] the digest arms: about a frame -> %s; edit data -> %s"
              % (json.dumps(about["operator"]["cells"]), json.dumps(not_about["operator"]["cells"])))
        self.assertTrue(conditional, "the digest family declares no cell that only applies to a frame")
        problems = reading_answer_problems("the digest reading (frame)", about["operator"]["cells"],
                                           with_frame, self.owners, self.table)
        problems += reading_answer_problems("the digest reading (edit_data)",
                                            not_about["operator"]["cells"], without_frame,
                                            self.owners, self.table)
        self.assertEqual(problems, [], "\n".join(problems))
        for name in conditional:
            with self.subTest(cell=name):
                self.assertIn(name, about["operator"]["cells"],
                              "the arm about a frame does not carry %s" % name)
                self.assertNotIn(name, not_about["operator"]["cells"],
                                 "the arm about the edit data carries %s: that cell is 'which frame this"
                                 " digest is about' and this digest is not about a frame" % name)
        self.assertEqual(int(about["operator"]["data"].get(conditional[-1])), WARM_FRAME,
                         "the digest about a frame does not say the frame the session stands on: %s"
                         % json.dumps(about["operator"]["data"])[:400])
        self.assertEqual(about["operator"]["data"].get(DIGEST_SCOPE_CELL), ABOUT_A_FRAME_SCOPE,
                         "the digest answered another scope than the one this request named: %s"
                         % json.dumps(about["operator"]["data"])[:400])

    def test_the_script_face_and_the_operator_face_answer_the_same_cells(self):
        #   同一个会话状态上，两条**已发布面**点名的那些格**逐位相同**（同一次运行的那一份文档）：
        #   一条是控制端口那条算子入口（run_operator，context=invoke），一条是脚本入口那条
        #   `mmdm.invoke_operator(…)['data']`（控制台那条 console: op 与它共用同一个执行器）。
        #   比的是"这一条请求点名要的那几格"：surface / account_lines 那种跟着"谁在问"与账走的格子不在此列。
        per_reading = {
            "state": ("frame", "world_frame", "has_session", "has_model", "has_motion", "end_frame",
                      "undo_depth", "preview"),
            "evidence": ("product_bytes", "product_sha256"),
            "appearance": ("upload_batch_sha256", "upload_frame", "upload_vertices", "upload_indices"),
            "digest": ("digest_scope", "digest_value"),
        }
        problems = []
        for reading in self.names:
            names = per_reading.get(reading, ())
            self.assertTrue(names, "this criterion has nothing to compare for %s" % reading)
            here = self.readings[reading]["operator"]["data"]
            other = self.script_face[reading]
            print("[T125] %s: the operator face %s | the script face %s"
                  % (reading, json.dumps(dict((name, here.get(name)) for name in names)),
                     json.dumps(dict((name, other.get(name)) for name in names))))
            problems += same_cells_problems(reading, here, other, names, "operator", "script")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_envelope_state_never_carries_a_named_family(self):
        #   端口那一封信封自己那一格（state）永远是常规答案：一条读数格子都不许出现在它里面。
        problems = []
        for reading in self.names:
            envelope = self.readings[reading]["operator"]["answer"].get("state") or {}
            problems += reading_answer_problems("the envelope state of the %s request" % reading,
                                                sorted(envelope), self.base, self.owners, self.table)
        for name, record in sorted(self.actions.items()):
            envelope = record["operator"]["answer"].get("state") or {}
            problems += reading_answer_problems("the envelope state of the %s request" % name,
                                                sorted(envelope), self.base, self.owners, self.table)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_putting_every_family_into_every_answer_turns_that_criterion_red(self):
        #   反证臂：同一条判据函数喂给"每条答案都带上全部三族"的那一份键集 —— 必须红，并点名是哪几格。
        for reading in self.names:
            record = self.readings[reading]
            wanted = family_cells(self.owners, self.table, reading, record["about_a_frame"])
            control = reading_answer_problems(reading, record["operator"]["cells"], wanted,
                                              self.owners, self.table)
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
            everything = sorted(set(record["operator"]["cells"]) | set(self.family_of_everyone()))
            problems = reading_answer_problems(reading, everything, wanted, self.owners, self.table)
            self.assertTrue(problems, "an answer that carries every family is still judged as fine => this"
                                      " criterion spins on nothing")
            stray = [name for name in self.family_of_everyone()
                     if cell_owner(self.owners, self.table, name) != reading
                     and name not in record["operator"]["cells"]]
            self.assertTrue(stray, "this reading's answer already carries every other family's cell, so the"
                                   " counter-evidence below would spin on nothing")
            for name in stray[:3]:
                self.assertIn(name, "\n".join(problems),
                              "when it goes red it has to name the cell it judged: %s" % problems)

    def test_a_reading_that_did_not_pay_turns_the_phase_criterion_red(self):
        #   反证臂（两个方向）：喂给"点名的读数什么都没算 / 顺手算了另一族的"那两份相位读数必须红。
        for reading in ("evidence", "appearance", "digest"):
            record = self.readings[reading]
            wanted = quiet_phases(WORK_PHASE[reading])
            control = phase_problems(reading, record["delta"], wanted)
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
            #   (i) 什么都没算：点名的读数那一相是 0 ⇒ 必须红并点名那一相。
            nothing = dict((phase, {CALLS_KEY: 0}) for phase in EXPENSIVE_PHASES)
            problems = phase_problems(reading, nothing, wanted)
            self.assertTrue(problems, "a request that paid for nothing is still judged as fine => this"
                                      " criterion spins on nothing")
            self.assertIn(WORK_PHASE[reading], "\n".join(problems))
            #   (ii) 算了**别的**族的那一笔钱（点名的那一相还是 0）⇒ 也必须红并点名。
            somebody_else = dict(nothing)
            for phase in EXPENSIVE_PHASES:
                if phase != WORK_PHASE[reading]:
                    somebody_else[phase] = {CALLS_KEY: 3}
            problems = phase_problems(reading, somebody_else, wanted)
            self.assertTrue(problems, "a request that paid for another family's work is still judged as fine"
                                      " => this criterion spins on nothing")
            self.assertIn(WORK_PHASE[reading], "\n".join(problems))

    def test_two_digests_in_one_request_turn_that_criterion_red(self):
        #   反证臂（那个数）：喂给"一次请求算了两遍"的那个计数必须红，并点名它判的是哪一条请求。
        arm = self.readings["digest"]
        wanted = quiet_phases(WORK_PHASE["digest"], exact=(1, 1))
        control = phase_problems("the digest reading (edit_data)", arm["delta"], wanted)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        twice = dict((phase, {CALLS_KEY: 0}) for phase in EXPENSIVE_PHASES)
        twice["edit_digest"] = {CALLS_KEY: 2}
        problems = phase_problems("the digest reading (edit_data)", twice, wanted)
        self.assertTrue(problems, "a request that computed the digest twice is still judged as fine => this"
                                  " criterion spins on nothing")
        self.assertIn("edit_digest", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
