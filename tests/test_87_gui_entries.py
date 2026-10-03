#!/usr/bin/env python3
"""mmdm_gui 的命令行是「入口名 + 参数表」：两段式帮助、可见性、拒绝未声明的参数。

判的是**行为与集合**，不判措辞：

* "--help" 的入口清单 == 声明表里那些「可见」的入口（双向）。声明从 src/gui/entries.cpp 读
  —— 帮助渲染读的是同一份，所以这个判据抓的是「渲染手抄了第二份名单」那一种坏法，
  而不是测试自己另抄一份名录。
* 内部入口一个都不许出现在清单里（逐条点名哪一个、为什么），但它们仍然注册、仍然可被调用、
  仍然拒绝它们没声明的参数。
* "mmdm_gui --help <入口>" 渲染出的参数名集合 == 该入口声明的集合（双向：多一个或少一个都红）。
* "mmdm_gui <入口> --key value" 能跑起来，而且与旧拼写走的是**同一份实现**：两条命令行的
  stdout 逐字节相同、退出码相同、产物相同。
* 没声明的参数一律拒绝：rc=2、点名那个参数、stdout 什么都不许有、磁盘上不许留产物。
* 每条守护都配一条反证：摘掉清单里一个入口 / 渲染漏掉一个参数 / 两条命令行差一个字节，
  同一个判定必须红并点名。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_28_gui_screenshot import png_ihdr  # noqa: E402
from test_59_window_wiring import run_raw as run_gui  # noqa: E402
from test_67_help_is_visible import parsed_flag_names  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t87-gui-entries")
DECLARATION = os.path.join(ROOT, "src", "gui", "entries.cpp")
#   样本用那份**有 IK** 的装置：约束图要从这个模型现派生（图与模型要对账），
#   而单关节摆锤那一份根本没有 IK，派生不出来。
FIXTURE_MODEL = os.path.join("assets", "fixtures", "single-leg-ik.pmx")
FIXTURE_MOTION = os.path.join("assets", "fixtures", "single-leg-ik.vmd")
IK_GRAPH_SAMPLE = os.path.join(TMP, "declared.ikgraph")
IK_GRAPH_ECHO = os.path.join(TMP, "declared-echo.ikgraph")

LIST_HEADING = "entries:"
PARAMS_HEADING = "params:"
LIST_ROW = re.compile(r"^ {2}(?P<name>[a-z][a-z0-9_]*)(?: {2,}(?P<summary>\S.*))?$")
PARAM_ROW = re.compile(r"^ {2}(?P<name>--[a-z][a-z0-9-]*) ")
QT_LINE = re.compile(r"^Qt: build (?P<build>\S+) / runtime (?P<runtime>\S+)$")
WINDOW_FACT = re.compile(r"window=(?P<w>\d+)x(?P<h>\d+)")
KEY_WIDGET_FACT = re.compile(r"key widgets=(?P<found>\d+)/(?P<total>\d+)")
VERSION_FACT = re.compile(r"^(?:mmdm_gui |\[INFO\] MikuMikuDream )(?P<version>\S+)")

#   声明表里的一条入口 / 一条参数（行首就是它，所以判据读的是那张表本身，不是测试里的名录）。
ENTRY_ROW = re.compile(
    r'^\s*\{"(?P<name>[a-z][a-z0-9_]*)",\s*EntryVisibility::(?P<visibility>Visible|Internal),')
#   参数名里可以有连字符（--viewport-size / --ik-graph-out / --shot-before）。
PARAM_DECL_ROW = re.compile(r'^\s*\{"(?P<name>[a-z][a-z0-9_-]*)",\s*(?:true|false),\s*(?:true|false),')
#   参数组（"一个名字一个含义一个默认值"的那张组表）与入口里拼接它们的调用。
GROUP_DECL = re.compile(r'^const std::vector<EntryParam>& (?P<name>[a-z_]+)\(\)')
GROUP_CALL = re.compile(r'\b(?P<name>[a-z_]+)\(\)')

#   「已声明的参数」那一臂要真值，于是每个参数配一个能跑通的样本值。新增一个参数而忘了配，
#   那条判定会当场点名它（这是测试数据的完备性，不是第二份参数表）。
SAMPLE_VALUES = {
    "output": "declared-output.png",
    "size": "320x240",
    "model": FIXTURE_MODEL,
    "motion": FIXTURE_MOTION,
    "profile": "none",
    "substeps": "1",
    "start": "0",
    "end": "5",
    "frame": "0",
    "viewport-size": "1280x800",
    "op": "select:1",
    "radius": "0.5",
    "ik-graph": IK_GRAPH_SAMPLE,
    "ik-graph-out": IK_GRAPH_ECHO,
    "shot": "declared-shot.png",
    "shot-before": "declared-shot-before.png",
}

#   约束图不是仓库里的一件现成资产：它由独立生产者（mmdm ik_graph_from_model）从那个模型
#   现派生，所以样本值是一个**当场做出来**的路径，而不是一句手抄的字面量。
#   （派生不出来 ⇒ 那一条参数没有可跑通的样本值，下面那条判据当场点名它。）
def derive_ik_graph():
    os.makedirs(TMP, exist_ok=True)
    proc = subprocess.run([MMDM, "ik_graph_from_model", "--model", FIXTURE_MODEL,
                           "--bindings", IK_GRAPH_SAMPLE], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=600, cwd=ROOT)
    if proc.returncode != 0 or not os.path.isfile(IK_GRAPH_SAMPLE):
        raise AssertionError("独立生产者建不出那份约束图（%s）：\n%s"
                             % (IK_GRAPH_SAMPLE, (proc.stdout or "") + (proc.stderr or "")))
    return IK_GRAPH_SAMPLE


def sample_value(param):
    value = SAMPLE_VALUES[param]
    if param == "ik-graph":
        return derive_ik_graph()
    return value


#   这些入口要一个**真窗口**（offscreen 的平台插件拿不到 RHI）：无头下它们必须**点名**缺什么，
#   而不是假装跑成功了。这不是"跳过一次"，是它自己的另一种被判定的方式。
NEEDS_REAL_WINDOW = {
    "gizmo_window": "真窗口 + QRhiWidget 才有 RHI；offscreen 下视口一个像素都没画"
}

#   没声明就该被拒的探测名：别的入口的参数 + 这个程序别处还认的全部长 flag（跨家族混用
#   正是命令面要拆的那个病）+ 两个谁都没声明过的名字。两个方向都要红。
INVENTED = ("no_such_parameter", "another-one")


def fold(text):
    """一行的摘要。runner 把失败理由取成「traceback 里最后一条顶格的行」：理由里塞一段
    多行输出，那一行就会被最后一句 Qt 警告盖住，判据判了什么就看不见了。"""
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:600]


def text_of(proc):
    return fold((proc.stdout or "") + (proc.stderr or ""))


def ends_block(line):
    """一条声明块（入口的参数表 / 一张组表）到此为止：下一行以 } 或 {} 开头。"""
    text = line.strip()
    return text.startswith("}") or text.startswith("{}")


def read_declaration(path=DECLARATION):
    """-> [(name, visibility, [param, ...])]：那张声明表（帮助渲染与 argv 解析读的是它）。

    入口的参数表可以是字面量，也可以是若干参数组按顺序接起来的那一份 —— 两种写法这里
    一视同仁：组里的每一行与入口自己写的每一行，按它们在文件里出现的先后，一起算成这个
    入口的参数集合。
    """
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    groups = {}
    for number, line in enumerate(lines):
        declared = GROUP_DECL.match(line)
        if declared is None:
            continue
        params = []
        for follow in lines[number + 1:]:
            if ends_block(follow):
                break
            param = PARAM_DECL_ROW.match(follow)
            if param is not None:
                params.append(param.group("name"))
        groups[declared.group("name")] = params
    rows = []
    for number, line in enumerate(lines):
        entry = ENTRY_ROW.match(line)
        if entry is None:
            continue
        params = []
        for follow in lines[number + 1:]:
            if ends_block(follow):
                break
            for call in GROUP_CALL.finditer(follow):
                params.extend(groups.get(call.group("name"), []))
            param = PARAM_DECL_ROW.match(follow)
            if param is not None:
                params.append(param.group("name"))
        rows.append((entry.group("name"), entry.group("visibility"), params))
    return rows


def block_after(text, heading):
    """那一段标题之后的行（到第一个空行为止）。"""
    lines = text.split("\n")
    if heading not in lines:
        raise AssertionError("stdout 里没有 %r 那一段：%s" % (heading, text[:2000]))
    at = lines.index(heading)
    out = []
    for line in lines[at + 1:]:
        if not line.strip():
            break
        out.append(line)
    return out


def listed_entries(help_stdout):
    """--help 的入口清单：{入口名: 那一句人话}。一行一个，多一行少一行都要看得见。"""
    out = {}
    for line in block_after(help_stdout, LIST_HEADING):
        match = LIST_ROW.match(line)
        if match is None:
            raise AssertionError("清单里有一行不是「入口名 + 一句人话」：%r（清单：%s"
                                 % (line, "\n".join(block_after(help_stdout, LIST_HEADING))))
        name = match.group("name")
        if name in out:
            raise AssertionError("入口 %r 在清单里出现了两次" % name)
        out[name] = match.group("summary") or ""
    return out


def rendered_params(entry_help):
    """--help <入口> 渲染出来的参数名集合（声明为空的入口渲染出 '(none)'，那也是一个读数）。"""
    out = []
    for line in block_after(entry_help, PARAMS_HEADING):
        match = PARAM_ROW.match(line)
        if match is None:
            if line.strip() == "(none)" and not out:
                return []
            raise AssertionError("参数表里有一行不是「参数名 …」：%r" % line)
        out.append(match.group("name")[2:])
    return out


def set_problems(wanted, got, what):
    """双向：多出来的与少掉的都点名（判集合，不判顺序也不判措辞）。"""
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s：声明里有而渲染没有的：%s" % (what, missing))
    if extra:
        problems.append("%s：渲染里有而声明没有的：%s" % (what, extra))
    return problems


def same_run_problem(left, right, left_name, right_name):
    """两条命令行逐字比：不一致时点名第一行不同的行与两个值。"""
    if left.returncode != right.returncode:
        return "%s 的退出码是 %d，%s 的是 %d" % (left_name, left.returncode, right_name,
                                               right.returncode)
    if left.stdout == right.stdout and left.stderr == right.stderr:
        return None
    expected = (left.stdout or "").split("\n")
    actual = (right.stdout or "").split("\n")
    for number in range(max(len(expected), len(actual))):
        first = expected[number] if number < len(expected) else "<没有这一行>"
        second = actual[number] if number < len(actual) else "<没有这一行>"
        if first != second:
            return ("%s 与 %s 的输出不是同一份：第 %d 行起就漂了 —— %r vs %r"
                    % (left_name, right_name, number + 1, first[:200], second[:200]))
    return ("%s 与 %s 的 stdout 逐字相同但 stderr 不同（stdout %d / %d 字节）"
            % (left_name, right_name, len(left.stdout or ""), len(right.stdout or "")))


def tmp_path(*parts):
    return os.path.join(TMP, *parts)


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def run_entry_with_declared(name, params, product):
    """按**它自己声明的参数**跑那条路（少给一个必填参数是另一个读数，下面单独判）。"""
    argv = [name]
    for param in params:
        if param == "output":
            argv += ["--output", product]
            continue
        if param == "ik-graph-out":
            argv += ["--ik-graph-out", IK_GRAPH_ECHO]
            continue
        if param in ("shot", "shot-before"):
            argv += ["--" + param, product + ".%s.png" % param]
            continue
        argv += ["--" + param, sample_value(param)]
    return run_gui(*argv)


def verbatim_version(stdout):
    """两个程序都报的那一条工具版本（mmdm_gui 那份多两行 Qt 事实，那不在这条上）。"""
    for line in (stdout or "").splitlines():
        match = VERSION_FACT.match(line.strip())
        if match is not None:
            return match.group("version")
    return None


#   可见 / 内部 这一份划分是**对外的契约**（入口名与可见性都是公开面），所以判据把它钉住，
#   并给每一个名字写清它为什么落在这一边。产品里**没有**第二份名单：帮助渲染与 argv 解析读的都是
#   那张声明表；这里是判据自己的期望值，不是另一份声明。
EXPECTED_VISIBILITY = {
    "version": "visible",       # 用户自己会敲的那一条：版本与 Qt 版本
    "screenshot": "visible",    # 用户自己会敲的那一条：把窗口存成图看一眼
    "gizmo_window": "visible",  # 用户自己会敲的那一条：真窗口里拖手柄，画面跟着动
    "self_test": "internal",    # 验收用的最小自检：可被调用，但不占用户的注意力
    "smoke_test": "internal",   # 验收用的整树冒烟：同上
    "gizmo_dump": "internal",   # 验收用的数据路径（JSON 产物、指纹、写回缝）：同上
    "gizmo_probe": "internal",  # 验收用的无头控件 / 孪生逐位对账：同上
}


class TheEntryListIsTheDeclaredVisibleSetTest(unittest.TestCase):
    """第一段帮助：入口清单 == 声明表里「可见」的那些（双向），内部入口一个都不许在。"""

    @classmethod
    def setUpClass(cls):
        cls.help = run_gui("--help")
        cls.text = cls.help.stdout
        cls.declared = read_declaration()
        cls.listed = listed_entries(cls.text)

    def visible_set(self, declared):
        return {name for name, visibility, _params in declared if visibility == "Visible"}

    def test_the_help_run_itself_is_green(self):
        self.assertEqual(self.help.returncode, 0, text_of(self.help))

    def test_the_declared_visibility_partition_is_the_contracted_one(self):
        #   双向：少一个入口、多一个入口、或者把哪一个翻到另一边，都红并点名它。
        #   （逐条列理由而不是直接比两个 dict：unittest 给 dict 的 diff 会在 stdout 上盖掉
        #   那句人话，判据要能一眼看出它判的是什么。）
        got = {name: visibility.lower() for name, visibility, _params in read_declaration()}
        problems = []
        for name in sorted(set(EXPECTED_VISIBILITY) | set(got)):
            if name not in got:
                problems.append("%s：契约里有的入口，声明表里没有" % name)
            elif name not in EXPECTED_VISIBILITY:
                problems.append("%s：声明表里多出来的入口（要么写进契约并给理由，要么删掉）" % name)
            elif got[name] != EXPECTED_VISIBILITY[name]:
                problems.append("%s：可见性是 %r，契约要的是 %r"
                                % (name, got[name], EXPECTED_VISIBILITY[name]))
        self.assertFalse(problems, "入口名 / 可见性这一份划分与契约不符：%s" % problems)

    def test_the_list_is_exactly_the_declared_visible_set(self):
        problems = set_problems(self.visible_set(self.declared), set(self.listed),
                                "入口清单（每个可见入口都得在里面，每个内部入口都不许在里面）")
        self.assertEqual(problems, [], "%s" % problems)

    def test_one_line_per_entry_and_each_line_carries_one_sentence(self):
        for name, summary in sorted(self.listed.items()):
            self.assertTrue(summary.strip(), "入口 %r 那一行没有人话（名字 + 一句用户语义）" % name)
            self.assertLessEqual(len(summary.encode("utf-8")), 160,
                                 "入口 %r 那一行太长：它要是一屏能读完的那一句人话" % name)

    def test_every_listed_entry_renders_its_own_parameter_table(self):
        for name in sorted(self.listed):
            proc = run_gui("--help", name)
            self.assertEqual(proc.returncode, 0,
                             "清单里的入口 %r 连 --help 都渲染不出来：%s" % (name, text_of(proc)))

    def test_the_reading_is_not_vacuous(self):
        self.assertGreaterEqual(len(self.declared), 4,
                                "声明表里只读到 %d 个入口：扫描没跟上代码，这条判据会变成空转"
                                % len(self.declared))
        self.assertGreaterEqual(len(self.listed), 2,
                                "清单里只读到 %d 个入口：渲染读空了，这条判据会变成空转" % len(self.listed))

    def test_dropping_one_entry_from_the_list_is_red_and_names_it(self):
        visible = self.visible_set(self.declared)
        for victim in sorted(self.listed):
            trimmed = {name: text for name, text in self.listed.items() if name != victim}
            problems = set_problems(visible, set(trimmed), "入口清单（摘掉 %r 之后）" % victim)
            self.assertTrue(problems, "把入口 %r 从清单里摘掉之后这条判定还是绿的 ⇒ 它是空转的" % victim)
            self.assertIn(victim, " ".join(problems))


class TheInternalEntriesAreCallableButNotListedTest(unittest.TestCase):
    """内部入口只有一条语义：不进清单。注册、可调用、照样拒绝没声明的参数。"""

    @classmethod
    def setUpClass(cls):
        cls.help = run_gui("--help")
        cls.listed = listed_entries(cls.help.stdout)
        cls.internal = [(name, params) for name, visibility, params in read_declaration()
                        if visibility == "Internal"]

    def test_there_is_at_least_one_internal_entry_to_judge(self):
        self.assertTrue(self.internal,
                        "声明表里一个内部入口都没有：这条判据判不了「内部入口仍可被调用」")

    def test_no_internal_entry_is_in_the_list(self):
        listed = [name for name, _params in self.internal if name in self.listed]
        self.assertEqual(listed, [],
                         "内部入口出现在 --help 的清单里（它唯一的语义就是不进清单）：%s" % listed)

    def test_each_internal_entry_still_renders_its_own_parameter_table(self):
        for name, params in self.internal:
            proc = run_gui("--help", name)
            blob = text_of(proc)
            self.assertEqual(proc.returncode, 0, "内部入口 %r 的 --help 必须渲染出来：%s" % (name, blob))
            problems = set_problems(params, rendered_params(proc.stdout), "入口 %r 的参数表" % name)
            self.assertEqual(problems, [], "%s" % problems)

    def test_each_internal_entry_still_runs_and_refuses_what_it_does_not_declare(self):
        for name, params in self.internal:
            product = tmp_path("internal-%s.png" % name)
            rm(product)
            ran = run_entry_with_declared(name, params, product)
            self.assertEqual(ran.returncode, 0,
                             "内部入口 %r 仍要可被调用（验收器械靠它）：%s" % (name, text_of(ran)))
            self.assertTrue(ran.stdout.strip(), "内部入口 %r 跑起来一个字都没说" % name)
            rm(product)   # 正控跑完留下的那份产物，不许被后面那些拒绝臂当成"留下了东西"
            for probe in INVENTED:
                refused = run_gui(name, "--" + probe, "1")
                blob = text_of(refused)
                self.assertEqual(refused.returncode, 2,
                                 "内部入口 %r 收下了它没声明的参数 %r：%s" % (name, probe, blob))
                self.assertIn(probe, blob, "拒绝必须点名那个参数：%s" % blob)
                self.assertEqual(refused.stdout, "",
                                 "拒绝就是什么都没做：stdout 不许有半屏东西\n%s" % refused.stdout)
                self.assertFalse(os.path.exists(product),
                                 "内部入口被拒绝的那一次留下了产物：%s" % product)


class TheEntryParameterTableIsTwoWayTest(unittest.TestCase):
    """--help <入口> 的参数名集合 == 该入口声明的集合（双向），且真的能照着跑。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.declared = read_declaration()

    def test_every_declared_parameter_has_a_sample_value_here(self):
        #   这条不是参数表那条：它是「已声明的参数真的被收下」那一臂的**材料**完备性。
        wanted = sorted({param for _name, _visibility, params in self.declared for param in params})
        self.assertEqual(sorted(SAMPLE_VALUES), wanted,
                         "给新参数配一个能跑通的样本值（现在要的是 %s，样本值表里有 %s）"
                         % (wanted, sorted(SAMPLE_VALUES)))

    def test_the_rendered_set_equals_the_declared_set_for_every_entry(self):
        for name, visibility, params in self.declared:
            with self.subTest(entry=name):
                proc = run_gui("--help", name)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 0, "--help %s 必须绿：%s" % (name, blob))
                problems = set_problems(params, rendered_params(proc.stdout), "入口 %r 的参数表" % name)
                self.assertFalse(problems, "%s（可见性 %s）" % (problems, visibility))

    def test_both_spellings_of_the_second_stage_render_the_same_text(self):
        for name, _visibility, _params in self.declared:
            with self.subTest(entry=name):
                first = run_gui("--help", name)
                second = run_gui(name, "--help")
                self.assertEqual(first.returncode, 0, text_of(first))
                self.assertEqual(second.returncode, 0, text_of(second))
                self.assertEqual(first.stdout, second.stdout,
                                 "--help %s 与 %s --help 渲染的不是同一张表" % (name, name))

    def test_a_parameter_the_entry_does_not_declare_is_refused_with_its_name(self):
        declared = {name: set(params) for name, _visibility, params in self.declared}
        probes = sorted({param for params in declared.values() for param in params}
                        | set(parsed_flag_names())
                        | set(INVENTED))
        for name, params in sorted(declared.items()):
            for probe in probes:
                if probe in params:
                    continue
                with self.subTest(entry=name, parameter=probe):
                    product = tmp_path("refused-%s-%s.png" % (name, probe.replace("/", "_")))
                    rm(product)
                    argv = [name, "--" + probe, "1"]
                    if "output" in params:
                        argv += ["--output", product]
                    proc = run_gui(*argv)
                    blob = text_of(proc)
                    self.assertEqual(proc.returncode, 2,
                                     "%r 不认 %r，却给了别的结论（rc=%d）：%s"
                                     % (name, probe, proc.returncode, blob))
                    self.assertIn(probe, blob, "拒绝要点名那个参数 %r：%s" % (probe, blob))
                    self.assertEqual(proc.stdout, "",
                                     "拒绝就是什么都没做：stdout 不许有半屏东西\n%s" % proc.stdout)
                    self.assertFalse(os.path.exists(product),
                                     "被拒绝的那一次留下了产物：%s" % product)

    def test_the_declared_parameters_really_run_the_entry(self):
        for name, _visibility, params in self.declared:
            if name in NEEDS_REAL_WINDOW:
                continue
            with self.subTest(entry=name):
                os.makedirs(TMP, exist_ok=True)
                product = tmp_path("runs-%s.png" % name)
                rm(product)
                proc = run_entry_with_declared(name, params, product)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 0,
                                 "%r 带着它自己声明的全部参数跑不起来：%s" % (name, blob))
                self.assertNotIn("[FAIL]", proc.stdout, blob)
                self.assertTrue(proc.stdout.strip(), "%r 跑起来一个字都没说" % name)
                if name == "screenshot":
                    self.assertTrue(os.path.isfile(product),
                                    "截图那一条路没落产物：%s" % blob)
                    self.assertEqual(png_ihdr(product)[:2], (320, 240),
                                     "产物不是按 --size 给的尺寸：%s" % blob)

    def test_an_entry_that_needs_a_real_window_says_so_by_name_and_writes_nothing(self):
        #   要真窗口的入口在无头下的判定方式**不是**跳过，是点名缺什么：不绿、不假装成功、不留产物。
        declared = {name: params for name, _visibility, params in self.declared}
        self.assertTrue(NEEDS_REAL_WINDOW, "一个要真窗口的入口都没有 ⇒ 这条判据没有材料")
        for name, why in sorted(NEEDS_REAL_WINDOW.items()):
            with self.subTest(entry=name):
                self.assertIn(name, declared, "要真窗口的入口 %r 不在声明表里" % name)
                product = tmp_path("window-%s.png" % name)
                rm(product)
                proc = run_entry_with_declared(name, declared[name], product)
                blob = text_of(proc)
                self.assertNotEqual(proc.returncode, 0,
                                    "%r 在无头下报成功，而它要的是真窗口（%s）：%s" % (name, why, blob))
                self.assertTrue(blob.strip(), "%r 连一句话都没说就退了" % name)
                for leftover in (product, product + ".shot.png", product + ".shot-before.png"):
                    self.assertFalse(os.path.exists(leftover),
                                     "%r 失败时留下了产物：%s" % (name, leftover))

    def test_leaving_a_parameter_out_uses_the_declared_default(self):
        #   --size 的默认值不是一句帮助里的字面量：不给它的时候产物就是那个尺寸。
        os.makedirs(TMP, exist_ok=True)
        product = tmp_path("default-size.png")
        rm(product)
        proc = run_gui("screenshot", "--output", product)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(product), "不给 --size 时截图没有落产物：%s" % blob)
        self.assertEqual(png_ihdr(product)[:2], (1280, 800), blob)

    def test_dropping_one_parameter_from_the_rendered_table_is_red_and_names_it(self):
        #   反证：把渲染出来的表摘掉一个参数名之后，同一个双向判定必须点名它。
        for name, _visibility, params in self.declared:
            if not params:
                continue
            proc = run_gui("--help", name)
            rendered = rendered_params(proc.stdout)
            for victim in rendered:
                trimmed = [item for item in rendered if item != victim]
                problems = set_problems(params, trimmed,
                                        "入口 %r 的参数表（摘掉 %r 之后）" % (name, victim))
                self.assertTrue(problems, "摘掉 %r 之后双向判定还是绿的 ⇒ 它是空转的" % victim)
                self.assertIn(victim, " ".join(problems))

    def test_inventing_one_parameter_in_the_rendered_table_is_red_and_names_it(self):
        for name, _visibility, params in self.declared:
            with self.subTest(entry=name):
                proc = run_gui("--help", name)
                extra = rendered_params(proc.stdout) + ["not_declared"]
                problems = set_problems(params, extra, "入口 %r 的参数表（多渲染了一个）" % name)
                self.assertTrue(problems, "多渲染一个参数之后双向判定还是绿的 ⇒ 它是空转的")
                self.assertIn("not_declared", " ".join(problems))


class TheEntryAndTheOldSpellingAreOneImplementationTest(unittest.TestCase):
    """新形态与旧拼写走的是同一份实现：输出逐字节相同、退出码相同、产物相同。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_each_entry_runs_and_the_old_spelling_says_the_same_thing(self):
        for name, old in (("version", ["--version"]),
                          ("self_test", ["--self-test"]),
                          ("smoke_test", ["--smoke-test"])):
            with self.subTest(entry=name):
                new_form = run_gui(name)
                old_form = run_gui(*old)
                problem = same_run_problem(new_form, old_form, "mmdm_gui " + name,
                                           "mmdm_gui " + " ".join(old))
                self.assertIsNone(problem, problem)
                self.assertEqual(new_form.returncode, 0, text_of(new_form))
                self.assertTrue(new_form.stdout.strip(), "%r 跑起来一个字都没说" % name)

    def test_the_screenshot_entry_and_the_old_screenshot_flag_are_one_implementation(self):
        #   两次跑写**同一个**路径（报告里印的就是那个路径，路径不同的话两次输出本来就该不同，
        #   那就判不到「同一份实现」这件事上）。
        product = tmp_path("same-path.png")
        rm(product)
        new_form = run_gui("screenshot", "--output", product, "--size", "320x240")
        self.assertEqual(new_form.returncode, 0, text_of(new_form))
        self.assertTrue(os.path.isfile(product), "新形态没有落产物：%s" % text_of(new_form))
        with open(product, "rb") as handle:
            new_bytes = handle.read()
        self.assertEqual(png_ihdr(product)[:2], (320, 240), text_of(new_form))
        rm(product)
        old_form = run_gui("--screenshot", product, "--screenshot-size", "320x240")
        self.assertEqual(old_form.returncode, 0, text_of(old_form))
        self.assertTrue(os.path.isfile(product), "旧拼写没有落产物：%s" % text_of(old_form))
        with open(product, "rb") as handle:
            old_bytes = handle.read()
        problem = same_run_problem(new_form, old_form, "mmdm_gui screenshot", "mmdm_gui --screenshot")
        self.assertIsNone(problem, problem)
        self.assertEqual(new_bytes, old_bytes, "两种拼写落下的 PNG 字节不同 ⇒ 它们不是同一份实现")

    def test_the_version_entry_reports_the_facts_the_two_programs_share(self):
        proc = run_gui("version")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        qt = [match.groupdict() for match in
              (QT_LINE.match(line.strip()) for line in proc.stdout.splitlines()) if match]
        self.assertTrue(qt, "version 这一条路没有报 Qt 的 build / runtime：%s" % blob)
        self.assertEqual(qt[0]["build"], qt[0]["runtime"],
                         "编译期与运行期的 Qt 不是同一份：%s" % qt[0])
        cli = subprocess.run([MMDM, "version"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=600, cwd=ROOT)
        self.assertEqual(cli.returncode, 0, text_of(cli))
        self.assertEqual(verbatim_version(proc.stdout), verbatim_version(cli.stdout),
                         "两个程序报的工具版本不是同一个（那一条事实只有一个来源）")

    def test_a_one_character_drift_between_the_two_spellings_would_be_red(self):
        new_form = run_gui("version")
        old_form = run_gui("--version")
        self.assertIsNone(same_run_problem(new_form, old_form, "新形态", "旧拼写"),
                          "控制组（两条命令行此刻相同）本来就红 ⇒ 这条判定没有分辨力")
        drifted = subprocess.CompletedProcess(new_form.args, new_form.returncode,
                                              (new_form.stdout or "") + "x", new_form.stderr)
        problem = same_run_problem(drifted, old_form, "新形态（多一个字节）", "旧拼写")
        self.assertIsNotNone(problem, "两条命令行差一个字节之后判据还是绿的 ⇒ 它是空转的")
        self.assertIn("不是同一份", problem)


class TheOldFormsKeepWorkingTest(unittest.TestCase):
    """expand 阶段：新旧并存，谁都不许红。旧拼写一个都不许塌。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_the_four_old_spellings_still_run(self):
        version = run_gui("--version")
        self.assertEqual(version.returncode, 0, text_of(version))
        qt = [match.groupdict() for match in
              (QT_LINE.match(line.strip()) for line in version.stdout.splitlines()) if match]
        self.assertTrue(qt, text_of(version))
        self_test = run_gui("--self-test")
        self.assertEqual(self_test.returncode, 0, text_of(self_test))
        window = WINDOW_FACT.search(self_test.stdout)
        self.assertIsNotNone(window, text_of(self_test))
        self.assertGreater(int(window.group("w")), 0, text_of(self_test))
        smoke = run_gui("--smoke-test")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        widgets = KEY_WIDGET_FACT.search(smoke.stdout)
        self.assertIsNotNone(widgets, text_of(smoke))
        self.assertEqual(widgets.group("found"), widgets.group("total"), text_of(smoke))
        product = tmp_path("old-spelling.png")
        rm(product)
        shot = run_gui("--screenshot", product, "--screenshot-size", "320x240")
        self.assertEqual(shot.returncode, 0, text_of(shot))
        self.assertEqual(png_ihdr(product)[:2], (320, 240), text_of(shot))

    def test_the_short_spellings_still_run(self):
        for argv in (["-v"], ["-h"]):
            with self.subTest(argv=argv):
                proc = run_gui(*argv)
                self.assertEqual(proc.returncode, 0, text_of(proc))
                self.assertTrue(proc.stdout.strip(), text_of(proc))

    def test_help_still_refuses_a_surplus_argument_with_exit_two(self):
        #   判据（票 01 立的）：--help 至多带一个入口名，多给的名字点名拒绝，且 stdout 为空。
        proc = run_gui("--help", "junk")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("junk", blob, blob)
        self.assertEqual(proc.stdout, "", proc.stdout)

    def test_a_name_that_is_no_entry_is_refused_by_name(self):
        proc = run_gui("no_such_entry")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("no_such_entry", blob, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
