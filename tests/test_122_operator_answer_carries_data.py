#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""算子答案里那一格**数据**：声明说什么，机读出口就报什么（票 01）。

判的是行为与集合，不判措辞：

* **两个方向**：注册表报的"哪些算子的答案带数据" == 机读出口（--api-json 逐算子那一格）报的那一份。
  判据自己 owning 的三条器械算子（answer_probe / answer_probe_bad / answer_probe_undeclared）让这条
  对账**不是**在两个"全 false"上成立：出口真的要把声明读出来才可能绿。
* **今天没有一条产品算子带数据**：产品那一半的声明表与随包那个二进制（build/mmdm.exe）逐名对账，
  两个方向，差值恰好是那三条器械 —— 于是"四类前端的结论逐字不变"这件事有读数（每条产品算子那一
  格都是 false，而既有判据读的正是那几份结论：信封字段表、dict 的键集、包里那两份文档）。
* **声明是唯一的门**：槽位被填了、算子没声明 ⇒ 一格都不许带出去；声明了却交不出"一份 JSON 对象"
  ⇒ 同一句具名拒绝（ContextRefusedError、exit_code 2）；跑完另一条算子之后那一格是空的（没有
  "上一次的旧值"这条路）。
* **反证会红并点名**：同一条对账喂给"把某一条算子那一格翻过来"或"摘掉某一格"的那份出口，必须红，
  并点名是哪一个算子；控制臂先自证那两条真读数本来是绿的。
* **那句拒绝只写了一次**：器械在 Python 出口上打出来的那一句（逐字等于算子层那一处写下的那半句）
  当针去扫 src/ —— 同一个前端自己再写一份就是同一件拒绝的第二处来源（反证：把同一句话抄进一个
  前端，扫描必须点出第二处）。

控制端口那一格今天驱动不了（要一个真窗口，而且那份注册表里得真的有声明者）。它的**反向**
（产品算子一个都不带它 ⇒ run_operator 的信封字段一个都不变）由 tests/test_92_control_port.py 的
信封字段表钉着 —— 这条判据不重复一份。
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root   # noqa: E402 —— 用例的 scratch 只有一个落点（build/test-tmp/<模块>/）
#   会话上那一族动作的算子面**从算子层那一张声明表里读**（不是这里抄的一份名单）：票 03 起
#   产品里真的有声明者，而"哪些算子面算这一族"这件事只有一个出处。
#   读法住在 tests/test_124（那一张表自己的解析器：按声明表的格序读），这里只按名字取那两格。
from test_124_session_actions_are_operators import parse_rows as declaration_rows  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
UNIT = os.path.join(BUILD, "operator_answer_carries_data_test.exe")
#: 该器械二进制的总检查数（它自己那份检查数，红里会把两个数都点出来）。
UNIT_CHECKS = 11
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is operator_answer_carries_data_test,"
             " declared in src/operators/CMakeLists.txt")
#: 这一模块自己的 scratch 只有一个落点（tmp_root 只算路径，不建目录）。
TMP = tmp_root.tmp_dir("t122-answer-carries-data")

#: 判据自己 owning 的那三条器械算子（产品注册表里没有它们）。
INSTRUMENTS = ("answer_probe", "answer_probe_bad", "answer_probe_undeclared")
#: 那三条里**声明**带数据的（第三条第故意填了槽位却不声明：声明是唯一的门）。
DECLARING_INSTRUMENTS = ("answer_probe", "answer_probe_bad")
#: 出口里逐算子那一格的名字（产品侧那一份声明读的就是它）。
CELL = "answer_carries_data"
#: 器械打出来的那一段与那一行的标记（"decl: " 与 tests/test_32 那一族同一种写法）。
DECL_PREFIX = "decl: "
#: 器械打出来的那一句拒绝（逐字 = 算子层那一处写下的那半句 + 调用方给的名字）。
SENTENCE_PREFIX = "SENTENCE "
#: 扫描面：src/ 下的那些后缀（那句话只有一处实现 ⇒ 这句话写在两个文件里就是第二处来源）。
SOURCE_SUFFIXES = (".cpp", ".h")
#: 那句话**该**住在哪一处（与缺窗口 / 缺会话那三句同一处）。
SENTENCE_HOME = "src/operators/registry.cpp"
TABLE_MARKER = "every entry's answer carries data, read off the registry ("
API_BEGIN = "----- api-json of this process -----"
API_END = "----- end of api-json -----"

#: 器械里那几条检查的判词（红了要能看出是哪一条没跑到；判据不自己拼这些句子）。
EXPECTED_DECL_LINES = (
    "this criterion's own three entries are in the registry now",
    "the entry whose answer carries data declares it on the operator itself",
    "an entry that does not declare the data half never hands it out",
    "a call assigns the whole result (another entry leaves no stale data half behind)",
    "the embedded interpreter ran the probe script cleanly",
    "the answer that declares the data half carries exactly one more cell than before",
    "that cell is the parsed object itself (its cells are indexable, not a text to parse again)",
    "an entry that declares nothing keeps today's cells exactly (no key, no empty value)",
    "the declaration decides, not the slot (a filled slot is not handed out without it)",
    "a declared answer whose text is not one JSON object is the same named refusal (ContextRefusedError, exit_code 2), and it is that one sentence word for word",
)


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def run_unit():
    """跑器械：它 owning 那三条算子，并把三个交付点各驱动一次（没有参数、不写任何文件）。"""
    if not os.path.isfile(UNIT):
        raise AssertionError("%s was not built (%s)" % (UNIT, UNIT_HINT))
    proc = subprocess.run([UNIT], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    return proc, proc.stdout + proc.stderr


def decl_lines(text):
    """器械打出来的那几行判词（绿与红都算），每行剥掉标记。"""
    out = []
    for line in text.splitlines():
        stripped = line.strip()
        for tag in ("[ ok ] ", "[FAIL] "):
            if stripped.startswith(tag + DECL_PREFIX):
                out.append(stripped[len(tag) + len(DECL_PREFIX):])
                break
    return out


def ran_green(text):
    return [line.strip()[len("[ ok ] " + DECL_PREFIX):] for line in text.splitlines()
            if line.strip().startswith("[ ok ] " + DECL_PREFIX)]


def shared_sentence(text):
    """器械打出来的那一句拒绝（= 算子层那一处写下的那半句，前面是调用方给的名字）。

    判据拿它当针去扫源码 —— 那一句是**产品跑出来的**，不是这里抄的一份。
    """
    for line in text.splitlines():
        if line.startswith(SENTENCE_PREFIX):
            return line[len(SENTENCE_PREFIX):]
    return None


def source_files(root):
    """src/ 下所有 .cpp/.h（扫描面；与 tests/test_83 的 locate 同一条路子）。"""
    found = []
    for base, _dirs, names in os.walk(os.path.join(root, "src")):
        for name in names:
            if name.endswith(SOURCE_SUFFIXES):
                found.append(os.path.join(base, name))
    return sorted(found)


def locate(root, needle):
    """这句话写在哪些源文件里（相对路径，按名字序）。"""
    return sorted(os.path.relpath(path, root).replace(os.sep, "/")
                  for path in source_files(root) if needle in read(path))


def declared_table(text):
    """注册表那一侧：<算子名>=<1|0> 逐个（器械按注册表的名字序打出来的那一行）。"""
    for line in text.splitlines():
        stripped = line.strip()
        for tag in ("[ ok ] ", "[FAIL] "):
            if not stripped.startswith(tag + DECL_PREFIX + TABLE_MARKER):
                continue
            body = stripped[len(tag) + len(DECL_PREFIX) + len(TABLE_MARKER):].rstrip(")")
            table = {}
            for token in body.split():
                name, sep, value = token.partition("=")
                if sep:
                    table[name] = value == "1"
            return table
    return None


def api_json_block(text):
    """器械自己那份 --api-json 的正文（真二进制那个由 mmdm.exe 自己答）。"""
    start = text.index(API_BEGIN) + len(API_BEGIN)
    end = text.index(API_END, start)
    return json.loads(text[start:end])


def agreement_problems(label, rows, declared):
    """出口报的逐算子那一格 == 注册表那一份声明（两向）。

    名字集合也要两向：出口少一条或多一条都点名。空列表 = 两份说的是同一件事。
    """
    problems = []
    reported = {}
    for entry in rows:
        name = str(entry.get("name", ""))
        if CELL not in entry:
            problems.append("%s: the operator %s carries no %s cell at all (the exit owes the declaration for"
                            " every operator)" % (label, name, CELL))
            continue
        value = entry[CELL]
        if not isinstance(value, bool):
            problems.append("%s: %s reports %s = %r, which is not true/false" % (label, name, CELL, value))
            continue
        reported[name] = value
    for name in sorted(set(reported) & set(declared)):
        if reported[name] != declared[name]:
            problems.append("%s: %s says the answer carries data = %r; the registry declaration says %r"
                            % (label, name, reported[name], declared[name]))
    for name in sorted(set(reported) - set(declared)):
        problems.append("%s: the exit lists %s and the registry declaration does not" % (label, name))
    for name in sorted(set(declared) - set(reported)):
        problems.append("%s: the registry declares %s and the exit does not list it" % (label, name))
    return problems


def declared_names(rows):
    return sorted(str(entry.get("name", "")) for entry in rows if entry.get(CELL) is True)


def session_action_faces():
    """会话上那一族动作的算子面（表里**有算子面**的那些行）：这一族是产品声明者里的主体。

    一个动作只有一个叫法，所以算子面的名字就是那一行的 name；而"这一行没有算子面"由 face_note
    那一格表达（非空 = 没有面，为什么没有写在那里）。
    """
    return sorted(row["name"] for row in declaration_rows() if not row["face_note"])


#: 产品注册表里**内部**入口之中声明了数据那一半的那些。内部 = 自检 / 验收器械（不进用户的清单），
#: 所以在「用户看得见的那些声明者就是会话那一族动作」这份账里它们不在 —— 但那一格里它们是真的
#: （每一条入口都自己说自己要不要带这一半）。今天只有一条：节拍日程那条纯算式的小读数。
INTERNAL_DECLARERS = ("beat_schedule",)

#: 产品侧既不是会话动作、也不是内部器械，却声明了数据那一半的那几条：答案带的是它们自己跑出来的
#: 读数（render_frame 带的是它写下的那份文件与画它的那个渲染器）。
OPERATOR_DECLARERS = ("render_frame",)


def product_declarers():
    """产品侧声明了数据那一半的那些（名字序）：会话动作那一族 + 内部器械那几条。

    这一份是**期望值**，拼的是两处声明：会话动作那一族读算子层那张表（session_action_faces），
    内部那几条只有它们自己说得出（它们不占那张表的行）。
    """
    return sorted(list(session_action_faces()) + list(INTERNAL_DECLARERS) + list(OPERATOR_DECLARERS))


class TheAnswerCellIsOneDeclarationTest(unittest.TestCase):
    """器械自己那三条算子：三个交付点各被真的驱动一次，而且声明是唯一的门。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = run_unit()
        cls.decl = decl_lines(cls.text)
        cls.green = ran_green(cls.text)
        cls.table = declared_table(cls.text)
        cls.payload = api_json_block(cls.text)

    def assert_ran(self, needle):
        self.assertTrue(any(needle in line for line in self.green),
                        "the criterion never reached %r (it reads the lines the instrument prints):\n%s"
                        % (needle, fold(self.text)))

    def test_the_instrument_ran_every_check(self):
        print("[T122] the instrument's verdict: %s" % fold(self.text))
        self.assertEqual(self.proc.returncode, 0, self.text)
        self.assertIn("%d/%d 检查通过" % (UNIT_CHECKS, UNIT_CHECKS), self.text,
                      "the instrument ran %r checks and this criterion expects %d (fix whichever moved):\n%s"
                      % ([line for line in self.text.splitlines() if "检查通过" in line], UNIT_CHECKS,
                         fold(self.text)))
        for needle in EXPECTED_DECL_LINES:
            with self.subTest(check=needle):
                self.assert_ran(needle)

    def test_the_exit_reads_the_declaration_out_of_the_registry(self):
        #   器械那份出口与器械那份注册表逐名对账（两向）：出口要是自己手写一张名单，这里就红。
        self.assertIsNotNone(self.table, "the instrument reported no registry declaration table:\n%s"
                             % fold(self.text))
        problems = agreement_problems("the instrument's own exit", self.payload.get("operators") or [], self.table)
        self.assertEqual(problems, [], "\n".join(problems))
        for name in INSTRUMENTS:
            with self.subTest(instrument=name):
                self.assertIn(name, self.table, "the instrument's own entry %s is not in its registry table" % name)
        self.assertEqual(declared_names(self.payload.get("operators") or []),
                         sorted(DECLARING_INSTRUMENTS + tuple(product_declarers())),
                         "the entries that declare the data half are neither this instrument's own three nor"
                         " the product's (the session actions + the internal instruments + the operators)")

    def test_the_product_declarers_are_the_session_actions(self):
        #   产品侧那一份声明：带数据那一半的**就是**会话上那一族动作（表里有算子面的那些行）——
        #   多一条少一条都点名，所以"产品里今天没有声明者"这句话变成"声明者就是这一族"。
        product = dict((name, value) for name, value in self.table.items() if name not in INSTRUMENTS)
        self.assertTrue(product, "the instrument's registry carries no product operator at all => this criterion"
                                 " would spin on nothing:\n%s" % fold(self.text))
        self.assertEqual([name for name, value in sorted(product.items()) if value], product_declarers(),
                         "the product operators that declare the data half are not the session actions + the"
                         " internal instruments + the operators (a VISIBLE operator that declared it without"
                         " being any of those would be exactly this diff)")
        self.assertTrue(session_action_faces(), "the declaration table declares no action face at all")


class TheShippedExitAgreesWithTheRegistryTest(unittest.TestCase):
    """随包那个二进制（build/mmdm.exe）：逐算子那一格 == 注册表那一份声明（两向）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = run_unit()
        cls.table = declared_table(cls.text)
        cls.product = dict((name, value) for name, value in (cls.table or {}).items() if name not in INSTRUMENTS)
        cls.exit_proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                                       errors="replace", cwd=ROOT)
        cls.payload = json.loads(cls.exit_proc.stdout)

    def test_the_two_sides_agree_operator_by_operator(self):
        self.assertEqual(self.exit_proc.returncode, 0, fold(self.exit_proc.stdout + self.exit_proc.stderr))
        problems = agreement_problems("mmdm --api-json", self.payload.get("operators") or [], self.product)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_shipped_exit_does_not_know_the_instruments(self):
        #   器械自己 owning 的那三条不在产品里 —— 这条也说明"两向一致"不是因为两边都少。
        listed = sorted(str(entry.get("name", "")) for entry in self.payload.get("operators") or [])
        for name in INSTRUMENTS:
            with self.subTest(instrument=name):
                self.assertNotIn(name, listed)
        self.assertTrue(self.product, "the instrument's registry reported no product operator")

    def test_the_shipped_exit_reports_the_cell_for_every_operator(self):
        #   --api-json 只读注册表：它照样不执行任何算子，只给出口那一份（票 01 不许改它的别的形状）。
        self.assertEqual(self.exit_proc.stdout.count("\"" + CELL + "\""), len(self.payload.get("operators") or []),
                         "the exit does not carry the %s cell exactly once per operator" % CELL)
        self.assertEqual(declared_names(self.payload.get("operators") or []), product_declarers(),
                         "the shipped exit's declaring set is not the product's (the session actions + the"
                         " internal instruments): either a visible operator declared the data half without"
                         " being a session action, or one of the two is missing")


class TheAgreementCanGoRedTest(unittest.TestCase):
    """反证：那一条对账真的判得动（控制臂先自证真读数是绿的，再各注入一次坏）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = run_unit()
        cls.table = declared_table(cls.text)
        cls.payload = api_json_block(cls.text)
        cls.rows = cls.payload.get("operators") or []

    def test_the_control_arm_is_silent(self):
        self.assertEqual(agreement_problems("the control arm", self.rows, self.table), [])

    def test_flipping_one_operators_cell_turns_it_red_and_names_it(self):
        rows = copy.deepcopy(self.rows)
        victim = next(entry for entry in rows if entry["name"] == "version")
        self.assertIs(victim[CELL], False, "the control group: version does not declare it => flipping it is a change")
        victim[CELL] = True
        problems = agreement_problems("the flipped exit", rows, self.table)
        self.assertTrue(problems, "one operator's cell was flipped and the criterion is still green => it spins on nothing")
        self.assertIn("version", "\n".join(problems))

    def test_dropping_one_operators_cell_turns_it_red_and_names_it(self):
        rows = copy.deepcopy(self.rows)
        for entry in rows:
            if entry["name"] == "version":
                del entry[CELL]
                break
        else:
            self.fail("there is no version in the exit (the counter-evidence changed nothing)")
        problems = agreement_problems("the trimmed exit", rows, self.table)
        self.assertTrue(problems, "one operator's cell was dropped and the criterion is still green")
        self.assertIn("version", "\n".join(problems))


class TheRefusalSentenceLivesInOnePlaceTest(unittest.TestCase):
    """那句拒绝（"这段文本不是一份 JSON 对象"）在 src/ 里只写了一次 —— 两个出口问的是同一处。"""

    @classmethod
    def setUpClass(cls):
        _proc, cls.text = run_unit()
        cls.sentence = shared_sentence(cls.text)
        #   针 = 那句话**去掉调用方给的名字**之后的那一半：源码里那一个字面量就是它。
        cls.needle = cls.sentence[cls.sentence.index(": "):] if cls.sentence else None
        cls.files = source_files(ROOT)

    def test_the_instrument_printed_the_sentence_it_got(self):
        self.assertIsNotNone(self.sentence, "the instrument printed no %r line:\n%s"
                             % (SENTENCE_PREFIX, fold(self.text)))
        self.assertTrue(self.needle and len(self.needle) > 40,
                        "the sentence the instrument got is too short to be a needle: %r" % self.sentence)

    def test_that_refusal_is_written_in_exactly_one_source_file(self):
        found = locate(ROOT, self.needle)
        self.assertEqual(found, [SENTENCE_HOME],
                         "that refusal is not written exactly once (expected it in %s): %s"
                         % (SENTENCE_HOME, found))

    def test_the_scan_really_covered_the_source_tree(self):
        #   扫描面自己要报出来：一个空扫描面会让上一条在"哪儿都没有"上变绿。
        self.assertGreaterEqual(len(self.files), 150,
                                "the scan surface is too small to be a verdict: %d source file(s)"
                                % len(self.files))
        for name in (SENTENCE_HOME, "src/cli/embedded_python.cpp", "src/gui/control_port.cpp"):
            with self.subTest(file=name):
                self.assertIn(os.path.join(ROOT, name.replace("/", os.sep)), self.files)

    def test_a_second_copy_of_that_sentence_turns_it_red_and_names_it(self):
        #   反证：把同一句话抄进一个前端（这条判据防的就是这种改法）⇒ 扫描必须点出第二处。
        stage = os.path.join(TMP, "sentence-copy")
        shutil.rmtree(stage, ignore_errors=True)
        shutil.copytree(os.path.join(ROOT, "src"), os.path.join(stage, "src"))
        self.assertEqual(locate(stage, self.needle), [SENTENCE_HOME],
                         "the control group (a copy of this tree) is red to begin with: this criterion has no"
                         " resolving power")
        victim = os.path.join(stage, "src", "cli", "embedded_python.cpp")
        with open(victim, "a", encoding="utf-8", newline="\n") as handle:
            handle.write('\nstd::string local_copy() { return "%s"; }\n' % self.needle)
        self.assertEqual(locate(stage, self.needle), ["src/cli/embedded_python.cpp", SENTENCE_HOME],
                         "after copying that sentence into a front end the criterion did not go red: it did not"
                         " find the second one")


if __name__ == "__main__":
    unittest.main(verbosity=2)
