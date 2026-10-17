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
* 同一个入口的 "--help <入口>" 渲染在本进程里只起一次进程（键是"哪一段"：第一段清单与某个入口
  的参数表是两格）。

**票 02 换的是"拒绝"那一族的粒度**（换判据，不是等价重构）：原来是"每个入口 × 每个任何入口声明
过的名字各起一次进程" —— 433 次，随产品规模**二次方**长。现在是**每个入口两个探针**：一个借
**别的**入口声明的名字（含那几条入口自己声明的旧拼写），一个谁都没声明过的名字。四条性质一条
不少，且只有一处判定（refusal_problems）：退出码恰为 2、点名那个参数、标准输出为空、磁盘上不留
产物。覆盖没有变薄 ——「一个这条入口没声明的名字会被拒」在**每条**入口上都判一次，而四条性质各有
一条会红的反证（把读数改成"它跑起来了"、改成"拒绝却不说名字"、改成"顺手印了一屏"、改成"留下了
产物"），四条反证喂的都是那一个判定函数，且必须点名。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import json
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
from run_all import block  # noqa: E402 —— 块声明的唯一入口（ADR-0027：声明住在模块源码里，runner 不带名单表）

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t87-gui-entries")
DECLARATION = os.path.join(ROOT, "src", "gui", "entries.cpp")

LIST_HEADING = "entries:"
PARAMS_HEADING = "params:"
#   清单的形状与 CLI 的算子清单（`mmdm --help`）一致：名字一行，那一句人话缩进 8 格另起一行。
#   两条正则都留着：只有名字没有说明、或说明没有名字，都读不成一份清单（listed_entries 当场报出来）。
LIST_NAME_ROW = re.compile(r"^ {2}(?P<name>[a-z][a-z0-9_]*)$")
LIST_SUMMARY_ROW = re.compile(r"^ {8}(?P<summary>\S.*)$")
PARAM_ROW = re.compile(r"^ {2}(?P<name>--[a-z][a-z0-9-]*) ")
QT_LINE = re.compile(r"^Qt: build (?P<build>\S+) / runtime (?P<runtime>\S+)$")
WINDOW_FACT = re.compile(r"window=(?P<w>\d+)x(?P<h>\d+)")
KEY_WIDGET_FACT = re.compile(r"key widgets=(?P<found>\d+)/(?P<total>\d+)")
VERSION_FACT = re.compile(r"^(?:mmdm_gui |\[INFO\] MikuMikuDream )(?P<version>\S+)")

#   声明表里的一条入口 / 一条参数（行首就是它，所以判据读的是那张表本身，不是测试里的名录）。
ENTRY_ROW = re.compile(
    r'^\s*\{"(?P<name>[a-z][a-z0-9_]*)",\s*EntryVisibility::(?P<visibility>Visible|Internal),')
#   参数名带连字符（与渲染出来的那一列、以及全仓长 flag 的写法同形），所以这一条要收连字符；
#   必填与是否吃值也一起读出来（"跑一遍"那一臂要按它拼命令行）。
PARAM_DECL_ROW = re.compile(
    r'^\s*\{"(?P<name>[a-z][a-z0-9_-]*)",\s*(?P<required>true|false),\s*(?P<takes_value>true|false),')

#   **参数组**：入口的参数表由若干份共享声明拼出来（src/gui/param_groups.cpp）。这里认出
#   「这个入口拼了哪几组」，并从那份声明里读它自己那几行 —— 所以拼出来的参数表也在判据射程里，
#   而不是"声明表里看不到、只有帮助渲染看得见"的一截。
GROUP_DECLARATION = os.path.join(ROOT, "src", "gui", "param_groups.cpp")
#   **某一层里的那一项**（member_param）：只实现了某一层里一项的族用它 —— 它返回的是那份共享
#   声明里的那一行，所以调用点上没有自己的名字 / 必填 / 帮助句。声明读取器要认得这一种拼法，
#   否则那张表读出来就少了那一项（帮助渲染出来的那几行会比声明多）。
MEMBER_CALL = re.compile(r'member_param\("(?P<tier>[a-z_]+)",\s*"(?P<member>[a-z0-9-]+)"\)')
GROUP_CALL = re.compile(
    r"\b(?P<group>session_source_params|session_range_params|session_load_params|scrub_params|play_params|output_params|viewport_params)\(")

#   「已声明的参数」那一臂要真值，于是每个参数配一个能跑通的样本值。新增一个参数而忘了配，
#   那条判定会当场点名它（这是测试数据的完备性，不是第二份参数表）。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
#   样本值取**带 IK 的那份**夹具：时间轴那份约束图必须与它的模型同族（单关节摆没有 IK，推不出
#   约束），而同一对夹具对视口与手柄两族也跑得通 —— 所以一个值服务全部入口，不必按入口覆盖。
IK_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
IK_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
SAMPLE_VALUES = {
    "op": "trigger:mmdm_action_new_project",
    #   脚本入口要的那一份：真的存在、真的能被读成一段 Python（判据会真跑它，所以不能是空壳）。
    "script": os.path.join(TMP, "declared-script.py"),
    "output": "declared-output.png",
    "shot": "declared-shot.png",
    "size": "320x240",
#   profile 给的是 stable（窗口的默认值）：子步要有真的步进器，所以「--profile none + --substeps」
#   是一条点名拒绝 —— 样本值不能自己把这一臂变成拒绝臂。
    "profile": "stable",
#   视口那一族的参数组（会话来源 + 视口 + 后端）：几何与顶点要和别的出口逐位对账，所以指真的夹具。
    "camera": IK_MOTION,
    "instances": "1:t=12,0,0",
    "viewport-size": "1280x800",
    "print-vertices": "1",
    "backend": "d3d11",
#   会话来源那份参数组（三个时间轴入口共用）
    "model": IK_MODEL,
    "motion": IK_MOTION,
    "substeps": "2",
    "start": "0",
#   末帧要比 --play 的最后一帧大：播放越过末帧是**点名拒绝**（不是夹取），所以样本值取 2。
    "end": "2",
    "frame": "0",
    "ik-graph": os.path.join(TMP, "declared-graph.ikgraph"),
    "camera-aspect": "1.6",
    #   世界的起点给缺省那一格（export）：它也是"这一跑与不带这个参数的跑逐条读数相同"的那一个值。
    "preview": "export",
    "no-frame-cache": "",   # 开关型参数没有值（这一格只是让它在完备性那一臂里露一次面）
#   请求序列 / 输出那两组
    "scrub": "0",
    "play": "0-1",
    "project-save": os.path.join(TMP, "declared-session.project.json"),
    "project-write-motion": os.path.join(TMP, "declared-session.vmd"),
    "project-write-graph": os.path.join(TMP, "declared-graph-echo.ikgraph"),
#   手柄那一族自己那几项
    "ik-graph-out": os.path.join(TMP, "declared-graph-echo.ikgraph"),
    "radius": "0.5",
    "shot-before": "declared-shot-before.png",
}

#   一个参数在不同族里是**不同的词**（--op 收窗口 op 还是手柄 op），所以按入口给一份覆盖：
#   全局那张表给"大多数入口能用"的那一个值，这里逐条写清哪一个入口为什么不一样。
ENTRY_SAMPLE_OVERRIDES = {
    "python": {"script": os.path.join(ROOT, "tests", "blender", "empty_session_probe.py")},
    "gizmo_dump": {"op": "select:1"},
    "gizmo_probe": {"op": "select:1"},
    "gizmo_window": {"op": "select:1"},
}

#   开关型参数没有值（入口表里 takes_value=false 那一半就是这件事）。
FLAG_PARAMETERS = ("no-frame-cache",)

#   一次给全**不是**每个入口都能做的事。下面这些参数与别的参数互斥，给了它就等于否掉了那些，
#   所以「一次给全」那一臂对它是空转的 —— 逐个点名为什么，并由它自己那条判据单判。
NOT_TOGETHER_WITH = {
    "project-load": "工程装载与会话来源其余参数互斥：这两个来源必然漂（那条判决由它自己那条判据单判）",
}

#   「照着自己声明的参数跑一遍」这一臂要每个入口都绿，可是不是每个入口都能在这台机器上判过。
#   逐个入口写清理由（入口名 -> 期望退出码；不给 = 0）：viewport_render 要真窗口，offscreen 下
#   顶层窗口拿不到 RHI，它**必须**判否（rc=1，「跑了但判定否」那一档），那不是拒绝（rc=2）。
EXPECTED_RUN_EXIT = {
    "viewport_render": 1,
    "gizmo_window": 1,
}

#   有一类参数只有**真窗口**下才有意义（截图）。无头下带着它跑是一次**点名拒绝**：op 真的跑过了、
#   判定否 ⇒ rc=1（不是 2 —— 2 是"什么都没做"）。所以「带着全部声明参数必须绿」那一臂对它们
#   不适用；那一臂另有判据（TheRealWindowParametersAreStillCollectedTest），而这张表不许悄悄
#   长出第二份：某个入口开始声明这样一条参数时，它得出现在这里。
NEEDS_A_REAL_WINDOW = {"window_probe": ("shot",)}

#   没声明就该被拒的探测名：**别的入口声明的那些参数**（含那几条入口自己声明的旧拼写）
#   + 两个谁都没声明过的名字（每入口只用得到其中一个：按入口轮着取，两种字形都留在射程里）。
#   两个方向都要红。
#   名字全部来自**声明表**（读下面那几个正则），不再扫源码里引号包的长 flag：那扫描读的是
#   "源码里还写着这个名字"，而不是"解析器认得它"（票 09 把那种判据换成了真跑一次二进制）。
INVENTED = ("no_such_parameter", "another-one")

#   旧拼写（那几条入口自己声明的）只写在那个条入口的声明里，所以这里读的是声明，不是手拼。
LEGACY_ROW = re.compile(r'\{"(?P<flag>--[a-z][a-z0-9-]*)",\s*"(?P<parameter>[a-z0-9-]*)",')


#   **渲染在本进程里记忆化**（票 02）：同一个入口的 "--help <入口>" 只起一次进程 —— 本模块各处用例
#   读的都是同一批渲染，第二次起进程买不到任何新信息。键是"哪一段"：None = 第一段入口清单，入口名 = 那个
#   入口的参数表；两件事两格，混成一格就会把"清单对了、那张表漏了一行"读成绿的。块是四个进程，
#   所以每块各自渲染它真正要读的那几段（这本账是进程内的，跨块不共享）。
_HELP_RENDERS = {}


def help_render(entry=None):
    """--help 的那一段渲染（第一段清单 / 某个入口的参数表），每段一次。"""
    if entry not in _HELP_RENDERS:
        _HELP_RENDERS[entry] = run_gui("--help") if entry is None else run_gui("--help", entry)
    return _HELP_RENDERS[entry]


def fold(text):
    """一行的摘要。runner 把失败理由取成「traceback 里最后一条顶格的行」：理由里塞一段
    多行输出，那一行就会被最后一句 Qt 警告盖住，判据判了什么就看不见了。"""
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:600]


def text_of(proc):
    return fold((proc.stdout or "") + (proc.stderr or ""))


def read_group(name, path=GROUP_DECLARATION):
    """一份参数组自己那几行（入口把它拼进参数表，所以它也是「声明」而不是帮助文本）。"""
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    start = None
    for index, line in enumerate(lines):
        if line.startswith("const std::vector<EntryParam>& %s(" % name):
            start = index
            break
    if start is None:
        raise AssertionError("the parameter group %s is not declared in %s" % (name, path))
    params = []
    for line in lines[start + 1:]:
        if line.strip() == "};":
            break
        param = PARAM_DECL_ROW.match(line)
        if param is not None:
            params.append(param.group("name"))
    return params


def read_declaration(path=DECLARATION):
    """-> [(name, visibility, [param, ...])]：那张声明表（帮助渲染与 argv 解析读的是它）。

    拼进来的参数组按**声明顺序**插在它出现的那一处 —— 于是读出来的顺序就是入口真正的顺序。
    """
    with open(path, encoding="utf-8") as handle:
        body = handle.read()
    rows = []
    for line in body.split("\n"):
        entry = ENTRY_ROW.match(line)
        if entry is not None:
            rows.append([entry.group("name"), entry.group("visibility"), []])
            continue
        if not rows:
            continue
        for group in GROUP_CALL.finditer(line):
            rows[-1][2].extend(read_group(group.group("group")))
        for one in MEMBER_CALL.finditer(line):
            rows[-1][2].append(one.group("member"))
        param = PARAM_DECL_ROW.match(line)
        if param is not None:
            rows[-1][2].append(param.group("name"))
    return [(name, visibility, params) for name, visibility, params in rows]


def block_after(text, heading):
    """那一段标题之后的行（到第一个空行为止）。"""
    lines = text.split("\n")
    if heading not in lines:
        raise AssertionError("stdout has no %r section: %s" % (heading, text[:2000]))
    at = lines.index(heading)
    out = []
    for line in lines[at + 1:]:
        if not line.strip():
            break
        out.append(line)
    return out


def listed_entries(help_stdout):
    """--help 的入口清单：{入口名: 那一句人话}。名字一行、说明在它下一行；多一行少一行都要看得见。"""
    rows = block_after(help_stdout, LIST_HEADING)
    out = {}
    current = None
    for line in rows:
        name_match = LIST_NAME_ROW.match(line)
        if name_match is not None:
            name = name_match.group("name")
            if name in out:
                raise AssertionError("the entry %r appears twice in the list" % name)
            out[name] = ""
            current = name
            continue
        summary_match = LIST_SUMMARY_ROW.match(line)
        if summary_match is not None and current is not None and not out[current]:
            out[current] = summary_match.group("summary")
            continue
        raise AssertionError("a line of the list is neither an entry name nor the sentence under it: %r (list: %s"
                             % (line, "\n".join(rows)))
    return out


def rendered_params(entry_help):
    """--help <入口> 渲染出来的参数名集合（声明为空的入口渲染出 '(none)'，那也是一个读数）。"""
    out = []
    for line in block_after(entry_help, PARAMS_HEADING):
        match = PARAM_ROW.match(line)
        if match is None:
            if line.strip() == "(none)" and not out:
                return []
            raise AssertionError("a line of the parameter table is not 'parameter name ...': %r" % line)
        out.append(match.group("name")[2:])
    return out


def set_problems(wanted, got, what):
    """双向：多出来的与少掉的都点名（判集合，不判顺序也不判措辞）。"""
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s: declared but not rendered: %s" % (what, missing))
    if extra:
        problems.append("%s: rendered but not declared: %s" % (what, extra))
    return problems


def same_run_problem(left, right, left_name, right_name):
    """两条命令行逐字比：不一致时点名第一行不同的行与两个值。"""
    if left.returncode != right.returncode:
        return "the exit code of %s is %d, the one of %s is %d" % (left_name, left.returncode, right_name,
                                               right.returncode)
    if left.stdout == right.stdout and left.stderr == right.stderr:
        return None
    expected = (left.stdout or "").split("\n")
    actual = (right.stdout or "").split("\n")
    for number in range(max(len(expected), len(actual))):
        first = expected[number] if number < len(expected) else "<no such line>"
        second = actual[number] if number < len(actual) else "<no such line>"
        if first != second:
            return ("the output of %s and of %s is not the same: it drifts from line %d on -- %r vs %r"
                    % (left_name, right_name, number + 1, first[:200], second[:200]))
    return ("the stdout of %s and of %s is word for word identical but the stderr differs"
            " (stdout %d / %d bytes)"
            % (left_name, right_name, len(left.stdout or ""), len(right.stdout or "")))


def tmp_path(*parts):
    return os.path.join(TMP, *parts)


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


PRODUCT_PARAMETERS = ("output", "shot", "shot-before")

#   这些样本值指向**本模块自己的产物路径**（工程文件 / 运动 / 约束图回写 / 脚本）。本模块在文件末尾
#   声明了四块，四块各起一个进程、并行跑 —— **同一个路径被两块同时写**就是划块唯一要人负责的那条性质
#   （产物路径相交 / 共享可变状态）被破坏，代价是互踩（一份半写的文件、一次读失败、一次判红）。
#   所以每个吃文件的样本值都按**吃它的那条用例的 tag** 取一份：不相交这件事由路径本身保证，
#   而不是靠人记得哪两条用例不撞。资产夹具（model / motion / camera）与"一个参数不是文件"的那几项
#   原样共用 —— 它们是只读输入，两块读同一个文件不构成互踩。
FILE_SAMPLE_PARAMS = ("script", "ik-graph", "project-save", "project-write-motion",
                      "project-write-graph", "ik-graph-out")

#: 本进程里已经真造过的那几份约束图（一个用例内顺序跑，造一次就够）。
_DERIVED_GRAPHS = set()


def sample_value(param, tag):
    """参数 param 在**带 tag 的那条用例**里的样本值：吃文件的那几个按 tag 分开，其余原样。"""
    value = SAMPLE_VALUES[param]
    if param not in FILE_SAMPLE_PARAMS:
        return value
    return tmp_path("%s-%s" % (tag, os.path.basename(value)))


def run_entry_with_declared(name, params, product, tag):
    """按**它自己声明的参数**跑那条路（少给一个必填参数是另一个读数，下面单独判）。

    tag 是**调用它的那条用例**：凡是要落产物的样本路径都按它分开（见 FILE_SAMPLE_PARAMS 那段），
    所以并行跑的两块不会写到同一条路径上。

    两类参数不走这一条判据，逐类点名为什么：
      * 「要真窗口」的那几条（NEEDS_A_REAL_WINDOW）：无头下带着它跑是一次点名拒绝，不是参数表不对。
      * 与别的参数互斥的那几个（NOT_TOGETHER_WITH）：给了它就等于否掉了别的参数，那条判决由它
        自己那条判据单判；少给一个在这里不是缺覆盖（完备性那一臂逐个点名它们）。
    开关型参数（FLAG_PARAMETERS）只给名字，不给值。
    """
    skip = set(NEEDS_A_REAL_WINDOW.get(name, ()))
    if "ik-graph" in params:
        #   会话要真读那份约束图才跑得起来，而它落到这条用例自己的路径上，所以先真造一份。
        derived_graph_for(tag)
    argv = [name]
    for param in params:
        if param in skip or param in NOT_TOGETHER_WITH:
            continue
        if param in FLAG_PARAMETERS:
            argv.append("--" + param)
            continue
        overrides = ENTRY_SAMPLE_OVERRIDES.get(name, {})
        if param in overrides:
            value = overrides[param]
        elif param in PRODUCT_PARAMETERS:
            value = product
        elif param in FILE_SAMPLE_PARAMS:
            value = sample_value(param, tag)
        else:
            value = SAMPLE_VALUES[param]
        argv += ["--" + param, value]
    return run_gui(*argv)


#   拒绝的那一个码（"什么都没做"）：与 ADR-0024 同一处定义的读数。
REFUSAL_EXIT = 2


def refusal_problems(name, product, argv, proc):
    """那条「这条入口没声明这个名字」的探针的四条性质（缺一条就点名；每条各自有一条反证）：

      1. 退出码恰为 REFUSAL_EXIT（拒绝 = 什么都没做，不是"跑了但判否"）；
      2. 那条拒绝**点名**那个参数（不点名的拒绝，判据看不见它判的是谁）；
      3. 标准输出为空（拒绝不许顺手印半屏结论）；
      4. 磁盘上不留产物（那次跑不该写任何东西）。

    判定只有这一份：正控与四条反证喂的都是它（改一样、其余原样带过来）。
    """
    blob = fold((proc.stdout or "") + (proc.stderr or ""))
    problems = []
    if proc.returncode != REFUSAL_EXIT:
        problems.append("%r was not refused (rc=%d, and a refusal is %d): %s"
                        % (name, proc.returncode, REFUSAL_EXIT, blob))
    if name not in blob:
        problems.append("%r was refused without naming it (a refusal has to say which parameter it would"
                        " have ignored): %s" % (name, blob))
    if proc.stdout:
        problems.append("%r was refused, yet stdout carries text (a refusal does nothing at all): %s"
                        % (name, fold(proc.stdout)))
    if os.path.exists(product):
        problems.append("%r was refused, yet the product %s landed on disk" % (name, product))
    return problems


def undeclared_probe(entry, params, name, product=None):
    """一条探针：这条入口没声明这个名字。-> (名字, 产物路径, 命令行, 读数)。

    产物路径只在那个入口声明了 --output 时进命令行（别的入口根本没有一个会被写的路径），但它无论如何
    都进判定 —— "拒绝没留下产物"读的就是那个路径不存在。
    """
    if product is None:
        product = tmp_path("refused-%s-%s.png" % (entry, name.replace("/", "_")))
    rm(product)
    argv = [entry, "--" + name, "1"]
    if "output" in params:
        argv += ["--output", product]
    return name, product, argv, run_gui(*argv)


def borrowed_probe(declared, entry, index):
    """给那个入口借一个**别的**地方在用的名字（它自己没声明），按它在声明表里的位置轮着取。

    候选集合是"别的入口声明的名字 + 那几条入口自己声明的旧拼写"，两样都从声明表读（不手抄名录），
    所以入口增删自动跟着动，读数也可复现。借不到（整个表只剩它自己那一份）是 AssertionError ——
    那是这条臂失去了材料，不是跳过。
    """
    every = sorted({param for _name, _visibility, params in declared for param in params}
                   | {flag.lstrip("-") for flag in declared_legacy_flags()})
    own = set()
    for name, _visibility, params in declared:
        if name == entry:
            own = set(params)
    candidates = [param for param in every if param not in own]
    if not candidates:
        raise AssertionError("the entry %r declares every name the table and the legacy spellings name:"
                             " there is nothing to borrow for this arm" % entry)
    return candidates[index % len(candidates)]


def doctored(proc, returncode=None, stdout=None, stderr=None):
    """一份读数**只动一样**（反证用）：其余三样原样带过来。"""
    return subprocess.CompletedProcess(
        list(getattr(proc, "args", ()) or ()),
        proc.returncode if returncode is None else returncode,
        proc.stdout if stdout is None else stdout,
        proc.stderr if stderr is None else stderr)


def declared_params(name, declared=None):
    """某个入口声明的那几条参数（从声明表读，不是这里抄的一份）。"""
    for entry, _visibility, params in (declared if declared is not None else read_declaration()):
        if entry == name:
            return params
    return []


def derived_graph(path):
    """一份真的约束图（会话要真读它才跑得起来，所以它不是一句"随便写个文件名"）。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rm(path)
    proc = subprocess.run([MMDM, "ik_graph_from_model", "--model", IK_MODEL,
                           "--bindings", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("cannot produce that constraint graph (rc=%d): %s" % (proc.returncode, text_of(proc)))
    return path


def derived_graph_for(tag):
    """**这一条用例**自己那份约束图（真的由命令行那份实现造出来，不是一句文件名）。

    按 tag 分开：并行的块各造各的那一份（造出来之后只被读，所以同一条用例内共用一份就够）——
    这就是"这些用例的产物路径不相交"里唯一一份**被造出来**的东西。
    """
    path = sample_value("ik-graph", tag)
    if path not in _DERIVED_GRAPHS:
        derived_graph(path)
        _DERIVED_GRAPHS.add(path)
    return path


def declared_legacy_flags(path=DECLARATION):
    """那几条入口自己声明的旧拼写（读声明表，不是扫源码里的引号）。
    """
    with open(path, encoding="utf-8") as handle:
        return [match.group("flag") for match in LEGACY_ROW.finditer(handle.read())]


def setUpModule():
    #   那份约束图是"一次给全"那一臂的材料：会话要真读它，所以它由命令行那份实现真造一份 ——
    #   而它**按吃它的那条用例的 tag 各造各的**（derived_graph_for）：四块并行跑，同一条路径被两
    #   块写就是"产物路径不相交"破了。所以这里只把临时目录准备好，造图由用例自己那一处触发，
    #   一个进程里造一次（每个块一个进程 ⇒ 每块造它真正要用到的那几份）。
    os.makedirs(TMP, exist_ok=True)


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
    "version": "visible",      # 用户自己会敲的那一条：版本与 Qt 版本
    #   脚本入口：用户自己会敲的那一条（给他一个会话、跑一段脚本）。它**可见**，因为它是
    #   用户诉求里点名要的那个东西（拿会话、批量做窗口能做的事）；探针与转储那些才是内部的。
    "python": "visible",
    "screenshot": "visible",   # 用户自己会敲的那一条：把窗口存成图看一眼
    "self_test": "internal",   # 验收用的最小自检：可被调用，但不占用户的注意力
    "smoke_test": "internal",  # 验收用的整树冒烟：同上
    #   时间轴的三个形态：真窗口那一条是用户自己会开的（拖滑块、点播放）；数据路径与探针是
    #   验收器械（一份 JSON 报告 / 一串控件结论），可被调用但不占用户的注意力。
    "timeline_window": "visible",
    "timeline_dump": "internal",
    "timeline_probe": "internal",
    "viewport_render": "visible",  # 用户自己会敲的那一条：开真窗口把视口画一遍看结果
    "viewport_dump": "internal",   # 验收用的数据路径：几何/矩阵/摘要逐位对账靠它
    "rhi_probe": "internal",       # 验收用的后端探针：同一套后端判定，不占用户的注意力
    #   窗口验收那条路：op 脚本是**协议注入**（合成鼠标、按像素拾取、逐行大纲…），它不是用户
    #   自己会敲的东西，所以是内部入口 —— 注册、照样可被调用，只是不进 --help 的清单。
    "window_probe": "internal",
    #   手柄的三个形态：真窗口那一条是用户自己会开的（拖手柄、画面跟着动）；数据路径与无头
    #   控件/孪生对账是验收器械（JSON 报告、逐位摘要），可被调用但不占用户的注意力。
    "gizmo_window": "visible",
    "gizmo_dump": "internal",
    "gizmo_probe": "internal",
}


class TheEntryListIsTheDeclaredVisibleSetTest(unittest.TestCase):
    """第一段帮助：入口清单 == 声明表里「可见」的那些（双向），内部入口一个都不许在。"""

    @classmethod
    def setUpClass(cls):
        cls.help = help_render()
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
                problems.append("%s: an entry the contract has, missing from the declaration table" % name)
            elif name not in EXPECTED_VISIBILITY:
                problems.append("%s: an extra entry in the declaration table (either write it into the contract"
                                " with a reason, or delete it)" % name)
            elif got[name] != EXPECTED_VISIBILITY[name]:
                problems.append("%s: the visibility is %r, the contract wants %r"
                                % (name, got[name], EXPECTED_VISIBILITY[name]))
        self.assertFalse(problems, "the partition of entry names / visibility does not match the contract: %s" % problems)

    def test_the_list_is_exactly_the_declared_visible_set(self):
        problems = set_problems(self.visible_set(self.declared), set(self.listed),
                                "the entry list (every visible entry has to be in it, no internal entry may be)")
        self.assertEqual(problems, [], "%s" % problems)

    def test_one_line_per_entry_and_each_line_carries_one_sentence(self):
        for name, summary in sorted(self.listed.items()):
            self.assertTrue(summary.strip(), "the line of the entry %r carries no prose (a name + one sentence of user-facing meaning)" % name)
            self.assertLessEqual(len(summary.encode("utf-8")), 160,
                                 "the line of the entry %r is too long: it has to be the one sentence of prose that fits on one screen" % name)

    def test_every_listed_entry_renders_its_own_parameter_table(self):
        for name in sorted(self.listed):
            proc = help_render(name)
            self.assertEqual(proc.returncode, 0,
                             "the entry %r in the list cannot even render its --help: %s" % (name, text_of(proc)))

    def test_the_reading_is_not_vacuous(self):
        self.assertGreaterEqual(len(self.declared), 4,
                                "only %d entries were read from the declaration table: the scan did not keep up with the code,"
                                " this criterion would become vacuous"
                                % len(self.declared))
        self.assertGreaterEqual(len(self.listed), 2,
                                "only %d entries were read from the list: the rendering read nothing, this criterion would"
                                " become vacuous" % len(self.listed))

    def test_dropping_one_entry_from_the_list_is_red_and_names_it(self):
        visible = self.visible_set(self.declared)
        for victim in sorted(self.listed):
            trimmed = {name: text for name, text in self.listed.items() if name != victim}
            problems = set_problems(visible, set(trimmed), "the entry list (after dropping %r)" % victim)
            self.assertTrue(problems, "after dropping the entry %r from the list this verdict is still green => it is vacuous" % victim)
            self.assertIn(victim, " ".join(problems))


class TheInternalEntriesAreCallableButNotListedTest(unittest.TestCase):
    """内部入口只有一条语义：不进清单。注册、可调用、照样拒绝没声明的参数。"""

    @classmethod
    def setUpClass(cls):
        cls.help = help_render()
        cls.listed = listed_entries(cls.help.stdout)
        cls.internal = [(name, params) for name, visibility, params in read_declaration()
                        if visibility == "Internal"]

    def test_there_is_at_least_one_internal_entry_to_judge(self):
        self.assertTrue(self.internal,
                        "the declaration table holds not one internal entry: this criterion cannot judge that the internal entries are still callable")

    def test_no_internal_entry_is_in_the_list(self):
        listed = [name for name, _params in self.internal if name in self.listed]
        self.assertEqual(listed, [],
                         "an internal entry appears in the --help list (its one meaning is not to be in the list): %s" % listed)

    def test_each_internal_entry_still_renders_its_own_parameter_table(self):
        for name, params in self.internal:
            proc = help_render(name)
            blob = text_of(proc)
            self.assertEqual(proc.returncode, 0, "the --help of the internal entry %r must render: %s" % (name, blob))
            problems = set_problems(params, rendered_params(proc.stdout),
                                         "the parameter table of the entry %r" % name)
            self.assertEqual(problems, [], "%s" % problems)

    def test_each_internal_entry_still_runs_and_refuses_what_it_does_not_declare(self):
        for name, params in self.internal:
            #   tag = 这一条用例 + 那个入口：凡是要落产物的路径都从这里长出来，于是同一条命令行
            #   的产物路径是它自己的，与另外三条并行跑的用例不相交。
            tag = "internal-%s" % name
            product = tmp_path("%s.png" % tag)
            rm(product)
            ran = run_entry_with_declared(name, params, product, tag)
            self.assertEqual(ran.returncode, 0,
                             "the internal entry %r must still be callable (the acceptance instrument relies on it): %s"
                             % (name, text_of(ran)))
            self.assertTrue(ran.stdout.strip(), "the internal entry %r ran without saying a single word" % name)
            rm(product)   # 正控跑完留下的那份产物，不许被后面那些拒绝臂当成"留下了东西"
            #   一条探针（票 02）：「没声明的名字会被拒」这件事已经由矩阵那一条对**每个**入口判过了，
            #   这里判的是另一件事 —— 这条内部入口**真的跑过之后**仍然拒绝它没声明的名字，而且那份
            #   正控会写下的产物没有因为这次拒绝而出现。判定仍然是那一个函数。
            problems = refusal_problems(*undeclared_probe(name, params, INVENTED[0], product))
            self.assertEqual(problems, [], "the internal entry %r is callable yet does not refuse an"
                             " undeclared name the way every entry does: %s" % (name, problems))


class TheEntryParameterTableIsTwoWayTest(unittest.TestCase):
    """--help <入口> 的参数名集合 == 该入口声明的集合（双向），且真的能照着跑。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.declared = read_declaration()

    def test_every_declared_parameter_has_a_sample_value_here(self):
        #   这条不是参数表那条：它是「已声明的参数真的被收下」那一臂的**材料**完备性。
        #   与别的参数互斥的那几个不在样本命令行里（NOT_TOGETHER_WITH 逐个写了为什么），
        #   但它们仍然要在这里露一次面 —— 免得「忘了配」与「有意不给」分不出来。
        wanted = {param for _name, _visibility, params in self.declared for param in params}
        problems = ["%s: no sample value, and no reason written why it is not given" % param
                    for param in sorted(wanted - set(SAMPLE_VALUES) - set(NOT_TOGETHER_WITH))]
        problems += ["%s: nobody declares this sample value / mutual-exclusion note any more (either delete it,"
                     " or write why it is still there)" % param
                     for param in sorted((set(SAMPLE_VALUES) | set(NOT_TOGETHER_WITH)) - wanted)]
        problems += ["%s: the mutual-exclusion note has no reason" % param for param in sorted(NOT_TOGETHER_WITH)
                     if not NOT_TOGETHER_WITH[param].strip()]
        self.assertEqual(problems, [], "the completeness of the sample values: %s" % problems)

    def test_the_rendered_set_equals_the_declared_set_for_every_entry(self):
        for name, visibility, params in self.declared:
            with self.subTest(entry=name):
                proc = help_render(name)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 0, "--help %s must be green: %s" % (name, blob))
                problems = set_problems(params, rendered_params(proc.stdout),
                                         "the parameter table of the entry %r" % name)
                self.assertFalse(problems, "%s (visibility %s)" % (problems, visibility))

    def test_both_spellings_of_the_second_stage_render_the_same_text(self):
        for name, _visibility, _params in self.declared:
            with self.subTest(entry=name):
                first = help_render(name)
                second = run_gui(name, "--help")
                self.assertEqual(first.returncode, 0, text_of(first))
                self.assertEqual(second.returncode, 0, text_of(second))
                self.assertEqual(first.stdout, second.stdout,
                                 "--help %s and %s --help do not render the same table" % (name, name))

    def test_a_name_the_entry_does_not_declare_is_refused_with_its_name(self):
        #   每个入口**两个**探针（票 02）：一个借**别的**地方在用的名字（别的入口声明的，或那几条入口
        #   自己声明的旧拼写），一个谁都没声明过的名字。判的四条性质没有变，它们全部住在
        #   refusal_problems 那一个函数里；四条反证喂的也是它。
        for index, (name, _visibility, params) in enumerate(self.declared):
            unknown = (borrowed_probe(self.declared, name, index), INVENTED[index % len(INVENTED)])
            for probe in unknown:
                with self.subTest(entry=name, parameter=probe):
                    problems = refusal_problems(*undeclared_probe(name, params, probe))
                    self.assertEqual(problems, [], "%s" % problems)

    def test_the_refusal_judgement_goes_red_on_each_of_its_four_readings(self):
        #   反证：拿一条**真读数**逐样改一样，同一个判定必须红并点名 —— 四条性质一条都不许空转。
        #   每一样只动一个字段，所以红的成因不会被别的字段盖住。
        entry, _visibility, params = self.declared[0]
        probe = INVENTED[0]
        product = tmp_path("counter-proof-refusal.png")
        name, product, argv, proc = undeclared_probe(entry, params, probe, product)
        self.assertEqual(refusal_problems(name, product, argv, proc), [],
                         "this counter-evidence starts from a red reading => it has no material")

        ran = refusal_problems(name, product, argv, doctored(proc, returncode=0))
        self.assertEqual(len(ran), 1, "only the exit code moved, so exactly one reading may go red: %s" % ran)
        self.assertIn(name, " ".join(ran))

        anonymous = doctored(proc, stderr="[FAIL] entry '%s' takes --key value arguments, got this one: 1\n" % entry)
        hidden = refusal_problems(name, product, argv, anonymous)
        self.assertEqual(len(hidden), 1, "only the sentence moved, so exactly one reading may go red: %s" % hidden)
        self.assertIn(name, " ".join(hidden))

        chattered = refusal_problems(name, product, argv, doctored(proc, stdout="half a screen of conclusions\n"))
        self.assertEqual(len(chattered), 1, "%s" % chattered)
        self.assertIn("stdout", " ".join(chattered))

        try:
            with open(product, "w", encoding="utf-8") as handle:
                handle.write("a product that should not be there\n")
            left = refusal_problems(name, product, argv, proc)
        finally:
            rm(product)
        self.assertEqual(len(left), 1, "only the product appeared, so exactly one reading may go red: %s" % left)
        self.assertIn(os.path.basename(product), " ".join(left))

    def test_the_declared_parameters_really_run_the_entry(self):
        for name, _visibility, params in self.declared:
            if name in EXPECTED_RUN_EXIT:
                #   要真窗口的那两个入口（viewport_render / gizmo_window）**不在这里跑**：它们归
                #   test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses（那张表自己
                #   就是判据：EXPECTED_RUN_EXIT 的每一个入口都由那条用例跑，不在本表里的才归这里）。
                #   理由不是"少判一点"，而是那边判的**一样强**：它对退出码的判决同样是
                #   "恰为 EXPECTED_RUN_EXIT[name]"（不是"非 0"），另加"判否就不许留产物"这一条。
                #   而两边跑的是**逐字相同的两条命令行**（各自声明的全部参数，只有产物路径不同），
                #   所以在这里再抄一遍是同一笔判决的第二次抄写，而每次都要付满一整笔等待预算。
                continue
            with self.subTest(entry=name):
                os.makedirs(TMP, exist_ok=True)
                tag = "declared-run-%s" % name
                product = tmp_path("%s.png" % tag)
                rm(product)
                proc = run_entry_with_declared(name, params, product, tag)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 0,
                                 "%r cannot run with the full set of parameters it declares itself (the entries"
                                 " that cannot are the ones in EXPECTED_RUN_EXIT, and they are judged by"
                                 " test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses): %s"
                                 % (name, blob))
                self.assertNotIn("[FAIL]", proc.stdout, blob)
                self.assertTrue(proc.stdout.strip(), "%r ran without saying a single word" % name)
                if name == "screenshot":
                    self.assertTrue(os.path.isfile(product),
                                    "the screenshot path wrote no product: %s" % blob)
                    self.assertEqual(png_ihdr(product)[:2], (320, 240),
                                     "the product is not of the size given by --size: %s" % blob)
                if name == "viewport_dump":
                    self.assertTrue(os.path.isfile(product),
                                    "the viewport data path wrote no product: %s" % blob)
                    with open(product, "r", encoding="utf-8") as handle:
                        self.assertEqual(json.load(handle)["schema"], "mmdm_gui.viewport.dump/1",
                                         "the file that landed is not the viewport data path: %s" % blob)

    def test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses(self):
        #   要真窗口的入口在无头下判否（EXPECTED_RUN_EXIT 里写着为什么）：它不许顺手落下半份产物 ——
        #   一张"看着像成功"的图或一份 JSON，比一个非零码坏得多。
        #
        #   **EXPECTED_RUN_EXIT 那张表就是这个模块里"谁归谁判"的分工表**：表里的入口由本条跑
        #   （循环的就是那张表的键，不在本表里的入口归 test_the_declared_parameters_really_run_the_entry），
        #   所以把某个入口挪进 / 挪出那张表，两边的覆盖面一起动，不会出现"没人跑"的那一格。
        #   下面那条退出码断言是**恰为** EXPECTED_RUN_EXIT[name]（不是"非 0"），它与原先**并行**写在
        #   test_the_declared_parameters_really_run_the_entry 里那一条逐字同形 —— 所以那边把这两个入口
        #   跳掉之后，"无头下这两个入口的退出码必须恰为 1"这一条判决仍然留着，且只留一份。
        declared = {name: params for name, _visibility, params in self.declared}
        for name in sorted(EXPECTED_RUN_EXIT):
            with self.subTest(entry=name):
                self.assertIn(name, declared, "the entry %r that needs a real window is not in the declaration table" % name)
                tag = "real-window-%s" % name
                product = tmp_path("%s.png" % tag)
                leftovers = [product, product + ".shot.png", product + ".shot-before.png"]
                for path in leftovers:
                    rm(path)
                proc = run_entry_with_declared(name, declared[name], product, tag)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, EXPECTED_RUN_EXIT[name],
                                 "the exit code of %r headless is not the one it should have: %s" % (name, blob))
                self.assertTrue(blob.strip(), "%r quit without saying a single sentence" % name)
                for path in leftovers:
                    self.assertFalse(os.path.exists(path), "%r left a product behind although it judged no: %s" % (name, path))

    def test_leaving_a_parameter_out_uses_the_declared_default(self):
        #   --size 的默认值不是一句帮助里的字面量：不给它的时候产物就是那个尺寸。
        os.makedirs(TMP, exist_ok=True)
        product = tmp_path("default-size.png")
        rm(product)
        proc = run_gui("screenshot", "--output", product)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(product), "without --size the screenshot wrote no product: %s" % blob)
        self.assertEqual(png_ihdr(product)[:2], (1280, 800), blob)

    def test_dropping_one_parameter_from_the_rendered_table_is_red_and_names_it(self):
        #   反证：把渲染出来的表摘掉一个参数名之后，同一个双向判定必须点名它。
        for name, _visibility, params in self.declared:
            if not params:
                continue
            proc = help_render(name)
            rendered = rendered_params(proc.stdout)
            for victim in rendered:
                trimmed = [item for item in rendered if item != victim]
                problems = set_problems(params, trimmed,
                                        "the parameter table of the entry %r (after dropping %r)" % (name, victim))
                self.assertTrue(problems, "after dropping %r the two-way verdict is still green => it is vacuous" % victim)
                self.assertIn(victim, " ".join(problems))

    def test_inventing_one_parameter_in_the_rendered_table_is_red_and_names_it(self):
        for name, _visibility, params in self.declared:
            with self.subTest(entry=name):
                proc = help_render(name)
                extra = rendered_params(proc.stdout) + ["not_declared"]
                problems = set_problems(params, extra, "the parameter table of the entry %r (one rendered too many)" % name)
                self.assertTrue(problems, "after rendering one more parameter the two-way verdict is still green => it is vacuous")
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
                self.assertTrue(new_form.stdout.strip(), "%r ran without saying a single word" % name)

    def test_the_screenshot_entry_and_the_old_screenshot_flag_are_one_implementation(self):
        #   两次跑写**同一个**路径（报告里印的就是那个路径，路径不同的话两次输出本来就该不同，
        #   那就判不到「同一份实现」这件事上）。
        product = tmp_path("same-path.png")
        rm(product)
        new_form = run_gui("screenshot", "--output", product, "--size", "320x240")
        self.assertEqual(new_form.returncode, 0, text_of(new_form))
        self.assertTrue(os.path.isfile(product), "the new spelling wrote no product: %s" % text_of(new_form))
        with open(product, "rb") as handle:
            new_bytes = handle.read()
        self.assertEqual(png_ihdr(product)[:2], (320, 240), text_of(new_form))
        rm(product)
        old_form = run_gui("--screenshot", product, "--screenshot-size", "320x240")
        self.assertEqual(old_form.returncode, 0, text_of(old_form))
        self.assertTrue(os.path.isfile(product), "the old spelling wrote no product: %s" % text_of(old_form))
        with open(product, "rb") as handle:
            old_bytes = handle.read()
        problem = same_run_problem(new_form, old_form, "mmdm_gui screenshot", "mmdm_gui --screenshot")
        self.assertIsNone(problem, problem)
        self.assertEqual(new_bytes, old_bytes, "the two spellings produce different PNG bytes => they are not one and the same implementation")

    def test_the_version_entry_reports_the_facts_the_two_programs_share(self):
        proc = run_gui("version")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        qt = [match.groupdict() for match in
              (QT_LINE.match(line.strip()) for line in proc.stdout.splitlines()) if match]
        self.assertTrue(qt, "the version path did not report the Qt build / runtime: %s" % blob)
        self.assertEqual(qt[0]["build"], qt[0]["runtime"],
                         "the build-time and the run-time Qt are not the same one: %s" % qt[0])
        cli = subprocess.run([MMDM, "version"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", cwd=ROOT)
        self.assertEqual(cli.returncode, 0, text_of(cli))
        self.assertEqual(verbatim_version(proc.stdout), verbatim_version(cli.stdout),
                         "the two programs report different tool versions (that one fact has a single source)")

    def test_a_one_character_drift_between_the_two_spellings_would_be_red(self):
        new_form = run_gui("version")
        old_form = run_gui("--version")
        self.assertIsNone(same_run_problem(new_form, old_form, "the new spelling", "the old spelling"),
                          "the control group (the two command lines are identical right now) is red to begin with => this verdict has no resolving power")
        drifted = subprocess.CompletedProcess(new_form.args, new_form.returncode,
                                              (new_form.stdout or "") + "x", new_form.stderr)
        problem = same_run_problem(drifted, old_form, "the new spelling (one byte more)",
                                 "the old spelling")
        self.assertIsNotNone(problem, "after the two command lines differ by one byte the criterion is still green => it is vacuous")
        self.assertIn("is not the same", problem)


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




#   协议注入类动词（合成鼠标、按像素拾取、逐行大纲…）只作为**内部**入口的 op 脚本存在，所以面向用户的
#   那一面（--help 与任何一个入口渲染出来的参数表）里一个字都不许有它们；它们仍然出现在**解析期的点名
#   拒绝**里 —— 那是判据自己也要能看见它们的地方（下面那条"不是空转"就靠它）。
#
#   逐条写清为什么收这几个：窗口 op 语法里的每一个动词都由**这一族**独家声明，所以 --help 里出现它们
#   就只可能是这一族还在自己印自己的语法。
#     · 装载 / 保存 / 导出：open-model: open-motion: open-project: save-project: export-baked-vmd:
#     · 协议注入：outline:（逐行大纲）pixel-of:（按像素拾取）view-mouse:press/move/release/wheel（合成鼠标）
#     · 看的方式：orbit: pan: zoom: align-camera assemble ledger play:
#     · 其余脚本动词：dump-bones: trigger: frame:
#   **不**收进来的（各自写理由，免得这张名单变成"看起来像全部"的糊涂账）：
#     · pick: / drag: / grab: / select: / scrub: / setkey: / hit: —— 手柄那一族的 --gizmo-op 段也在印它们，
#       那是那一族自己的帮助（票 07 收）；本票不替它判。
#     · pose: —— 它是 keypose: 的子串，手柄那一族的帮助里有 keypose:，所以拿它当名字会误判。
#     · console: —— 把一段 Python 喂给窗口里那个控制台面板。那是**代码**不是协议注入（人敲的是面板上
#       那一格），同族的 pose: / keypose: 也不在这张名单里；它「只属于内部入口」那一半由
#       tests/test_91_console_and_executor.py 单独判（它在 window_probe 自己的帮助里、不在任何可见入口的
#       帮助里、而且真的有实现 —— 换句话说它不是一张没人兑现的名单）。
INJECTION_VERBS = ("open-model:", "open-motion:", "open-project:", "save-project:",
                   "export-baked-vmd:", "outline:", "pixel-of:", "view-mouse:press:",
                   "view-mouse:move:", "view-mouse:release", "view-mouse:wheel:",
                   "orbit:", "pan:", "zoom:", "align-camera", "assemble", "ledger",
                   "dump-bones:", "play:", "trigger:", "frame:")
PROBE_ENTRY = "window_probe"


class TheRealWindowParametersAreStillCollectedTest(unittest.TestCase):
    """只有真窗口下才有意义的参数（截图）：它被收下了，op 真的跑完了，最后一步才点名拒绝。

    这不是 rc=2 那一档：rc=2 是"什么都没做"，而这里会话已经跑过了 op（判定否 ⇒ rc=1）。
    """

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        os.makedirs(TMP, exist_ok=True)

    def test_the_table_of_real_window_parameters_matches_the_declarations(self):
        #   双向：声明里少了或多了一条要真窗口的参数，都红并点名（这张表不许悄悄漂）。
        for name, _visibility, params in self.declared:
            wanted = sorted(p for p in params if p in NEEDS_A_REAL_WINDOW.get(name, ()))
            got = sorted(NEEDS_A_REAL_WINDOW.get(name, ()))
            with self.subTest(entry=name):
                problems = set_problems(got, wanted, "the parameters that need a real window in the entry %r" % name)
                self.assertEqual(problems, [], "%s" % problems)

    def test_the_parameter_is_collected_and_the_run_refuses_it_by_name(self):
        for name, wanted in sorted(NEEDS_A_REAL_WINDOW.items()):
            params = declared_params(name, self.declared)
            self.assertEqual(sorted(wanted), sorted(p for p in wanted if p in params),
                             "the entry %r does not declare %s" % (name, wanted))
            for param in wanted:
                with self.subTest(entry=name, parameter=param):
                    #   tag 与别的三块不相交（这条命令行落产物时用的是它）。
                    tag = "real-window-param-%s-%s" % (name, param)
                    product = tmp_path("%s.png" % tag)
                    rm(product)
                    if "ik-graph" in params:
                        derived_graph_for(tag)
                    argv = [name]
                    for other in params:
                        if other == param:
                            continue
                        argv += ["--" + other, sample_value(other, tag)]
                    argv += ["--" + param, product]
                    proc = run_gui(*argv)
                    blob = text_of(proc)
                    self.assertNotEqual(proc.returncode, 0,
                                        "%r accepted %r yet gave another verdict: %s" % (name, param, blob))
                    #   点名在 stderr 上（stdout 那一屏是脚本自己的结论，判据读 stderr 那一行）。
                    self.assertIn("--" + param, proc.stderr or "",
                                  "the refusal must name that parameter: %s" % (proc.stderr or ""))
                    self.assertNotEqual(proc.stdout, "",
                                       "the parameter was accepted (the script really ran), it is not a parse-time refusal: %s" % proc.stdout)
                    self.assertFalse(os.path.exists(product),
                                     "the refusal left a product behind: %s" % product)


class TheInjectionVerbsLiveBehindAnInternalEntryTest(unittest.TestCase):
    """协议注入类动词只作为**内部**入口存在，不出现在面向用户的那一面。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.help = help_render()
        cls.listed = listed_entries(cls.help.stdout)

    def test_the_verifying_entry_is_declared_internal(self):
        visibility = {name: kind for name, kind, _params in self.declared}
        self.assertEqual(visibility.get(PROBE_ENTRY), "Internal",
                         "the entry of the protocol injection verbs must be internal (visibility %r)" % visibility.get(PROBE_ENTRY))
        self.assertNotIn(PROBE_ENTRY, self.listed,
                         "an internal entry appears in the --help list: %s" % self.listed)

    def test_no_injection_verb_is_in_the_user_facing_help(self):
        blob = self.help.stdout
        hits = [verb for verb in INJECTION_VERBS if verb in blob]
        self.assertEqual(hits, [],
                         "those protocol injection verbs appear in --help (the user-facing side): %s" % hits)

    def test_no_injection_verb_is_in_any_visible_entry_help(self):
        #   协议注入动词**不进面向用户的那一面**：--help 的清单（上一条）与每一个**可见**入口渲染
        #   出来的帮助里都不许有它们。
        hits = []
        for name, visibility, _params in self.declared:
            if visibility != "Visible":
                continue
            table = help_render(name).stdout
            hits += ["%s/%s" % (name, verb) for verb in INJECTION_VERBS if verb in table]
        self.assertEqual(hits, [],
                         "a protocol injection verb appears in the help of a **visible** entry: %s" % hits)

    def test_the_owning_internal_entry_documents_its_own_grammar(self):
        #   而那条**内部**入口要自己答自己：完整语法在它自己的帮助里（与解析期的点名拒绝读的是
        #   同一个来源），所以"op 有没有登记"在两处问出来的答案是同一个。
        helped = help_render(PROBE_ENTRY).stdout
        missing = [verb for verb in INJECTION_VERBS if verb not in helped]
        self.assertEqual(missing, [],
                         "the own help of %r does not document these ops (a new op becomes visible on this one): %s"
                         % (PROBE_ENTRY, missing))

    def test_the_reading_is_not_vacuous(self):
        #   反证的前提：这些词在产品里**真的**存在（解析期的点名拒绝会把完整语法打出来），
        #   所以上面那两条不是扫一个空集合。这里读的是**产品自己的那一整句**（不是折成一行
        #   的摘要）：窗口那一路的语法现在与手柄那一份是同一个定义（drag:/grab: 由 gizmo.cpp 里那
        #   个函数拼出来），所以整句比先前长了一截。
        refused = run_gui(PROBE_ENTRY, "--op", "no-such-op:text")
        blob = (refused.stdout or "") + (refused.stderr or "")
        self.assertEqual(refused.returncode, 2, text_of(refused))
        missing = [verb for verb in INJECTION_VERBS if verb not in blob]
        self.assertEqual(missing, [],
                         "the refusal text of %r does not document these ops (this group of criteria has no material): %s"
                         % (PROBE_ENTRY, missing))



# BLOCK-MODULE: block_partition


def block_partition():
    """本模块的 36 条用例划成四块：拒绝臂 / 照着声明真跑 / 要真窗口不留产物 / 其余。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度 —— 块数固定是四、不跟随 -j，什么时候
    起几个进程仍然归 runner（ADR-0027）。它必须**纯且廉价**：它跑在规划阶段，一个进程也不起、
    一个文件也不写，所以这里只有**方法对象引用**（不是手打的用例名名册：改名会在这里当场炸）与
    每块一条理由。父进程校验并点名：并集 = 这个模块的全部用例 / 两两不相交 / 理由非空 /
    块名非空且唯一。
    """
    return (
        block("refusals",
              "拒绝臂：15 个入口 x 两个探针（一个借**别的**地方在用的名字 —— 别的入口声明的，或那几条"
              " 入口自己声明的旧拼写；一个谁都没声明过的名字）= 30 次**彼此独立**的解析期拒绝，每一次"
              " 都是自己的一次进程启动与一个自己判的退出码。票 02 之前这里是 433 次：那时它是"
              " 「任何入口声明过的每个名字」x 每个入口的矩阵，随产品规模**二次方**长，也是本模块里唯一"
              " 一处不是 (入口数) 量级的成本；换判据之后它不再是**单次不可再分的固定成本**"
              "（判据见 refusal_problems：四条性质一条不少，各带一条反证）。产物路径：这一块里每条"
              " 命令行只可能写它自己那个 refused-<入口>-<参数>.png（判据要求它**根本不存在**），"
              " 反证那一条用的是自己的 counter-proof-refusal.png，与另外三块互不相交。",
              TheEntryParameterTableIsTwoWayTest
              .test_a_name_the_entry_does_not_declare_is_refused_with_its_name,
              TheEntryParameterTableIsTwoWayTest
              .test_the_refusal_judgement_goes_red_on_each_of_its_four_readings),

        block("declared-runs",
              "照着声明真跑：这一条把每个入口按**它自己声明的全部参数**真跑一遍（票 02 把两个要真窗口"
              " 的入口摘掉之后，这里逐条判的入口与那一块逐条判的那些互不相交）。它跑的命令行与"
              " 另外三块跑的那些**逐字不同**，所以三块可以重叠。产物路径：runs 那一份与这一条用例"
              " 自己带 tag 的样本文件（约束图 / 工程 / 运动 / 约束图回写 / 脚本）——与另外三块"
              " 产物路径不相交、不共享可变状态。",
              TheEntryParameterTableIsTwoWayTest.test_the_declared_parameters_really_run_the_entry),

        block("real-window-no-products",
              "要真窗口不留产物：无头下 viewport_render / gizmo_window 判否时必须**一件产物都不留**"
              "（一张「看着像成功」的图比一个非零码坏得多），而 EXPECTED_RUN_EXIT 那张表就是本模块"
              " 「谁归谁判」的分工表：表里的入口由这一块判，不在表里的归 declared-runs。票 01 的"
              " 提前判否之后这一块只剩秒级，所以**不再**往里拆第二块（spec Out of Scope）。产物路径："
              " real-window-<入口>.png 连同它的 .shot.png / .shot-before.png，与另外三块"
              " 产物路径不相交、不共享可变状态。",
              TheEntryParameterTableIsTwoWayTest
              .test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses),

        block("everything-else",
              "其余三十几条：两段式帮助的渲染、可见/内部划分、内部入口仍可调用、新旧拼写是同一份"
              " 实现、默认值、三条反证、协议注入动词只在内部入口 —— 它们彼此独立的读数，共享的只是"
              " **一个进程**（同块必须共享的那些）。产物路径：这一块里会落产物的那几条各写各的"
              " （internal-<入口>.png / default-size.png / same-path.png / old-spelling.png /"
              " real-window-param-window_probe-shot.png，以及带 tag 的样本文件），这些用例的产物路径"
              " 不相交、不共享可变状态。",
              #   块内**按 unittest 的收集顺序**写（类名字母序、类内方法名字母序）：runner 逐字比
              #   「worker 交回的用例名单」与「父进程计划里这一块的名单」，顺序不同也会被判成
              #   「跑错了块」。所以这一段的顺序不是排版，是契约的一部分（改名仍会当场炸）。
              TheEntryAndTheOldSpellingAreOneImplementationTest
              .test_a_one_character_drift_between_the_two_spellings_would_be_red,
              TheEntryAndTheOldSpellingAreOneImplementationTest
              .test_each_entry_runs_and_the_old_spelling_says_the_same_thing,
              TheEntryAndTheOldSpellingAreOneImplementationTest
              .test_the_screenshot_entry_and_the_old_screenshot_flag_are_one_implementation,
              TheEntryAndTheOldSpellingAreOneImplementationTest
              .test_the_version_entry_reports_the_facts_the_two_programs_share,

              TheEntryListIsTheDeclaredVisibleSetTest
              .test_dropping_one_entry_from_the_list_is_red_and_names_it,
              TheEntryListIsTheDeclaredVisibleSetTest
              .test_every_listed_entry_renders_its_own_parameter_table,
              TheEntryListIsTheDeclaredVisibleSetTest
              .test_one_line_per_entry_and_each_line_carries_one_sentence,
              TheEntryListIsTheDeclaredVisibleSetTest
              .test_the_declared_visibility_partition_is_the_contracted_one,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_help_run_itself_is_green,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_list_is_exactly_the_declared_visible_set,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_reading_is_not_vacuous,

              TheEntryParameterTableIsTwoWayTest
              .test_both_spellings_of_the_second_stage_render_the_same_text,
              TheEntryParameterTableIsTwoWayTest
              .test_dropping_one_parameter_from_the_rendered_table_is_red_and_names_it,
              TheEntryParameterTableIsTwoWayTest.test_every_declared_parameter_has_a_sample_value_here,
              TheEntryParameterTableIsTwoWayTest
              .test_inventing_one_parameter_in_the_rendered_table_is_red_and_names_it,
              TheEntryParameterTableIsTwoWayTest.test_leaving_a_parameter_out_uses_the_declared_default,
              TheEntryParameterTableIsTwoWayTest
              .test_the_rendered_set_equals_the_declared_set_for_every_entry,

              TheInjectionVerbsLiveBehindAnInternalEntryTest
              .test_no_injection_verb_is_in_any_visible_entry_help,
              TheInjectionVerbsLiveBehindAnInternalEntryTest
              .test_no_injection_verb_is_in_the_user_facing_help,
              TheInjectionVerbsLiveBehindAnInternalEntryTest
              .test_the_owning_internal_entry_documents_its_own_grammar,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_reading_is_not_vacuous,
              TheInjectionVerbsLiveBehindAnInternalEntryTest
              .test_the_verifying_entry_is_declared_internal,

              TheInternalEntriesAreCallableButNotListedTest
              .test_each_internal_entry_still_renders_its_own_parameter_table,
              TheInternalEntriesAreCallableButNotListedTest
              .test_each_internal_entry_still_runs_and_refuses_what_it_does_not_declare,
              TheInternalEntriesAreCallableButNotListedTest.test_no_internal_entry_is_in_the_list,
              TheInternalEntriesAreCallableButNotListedTest
              .test_there_is_at_least_one_internal_entry_to_judge,

              TheOldFormsKeepWorkingTest.test_a_name_that_is_no_entry_is_refused_by_name,
              TheOldFormsKeepWorkingTest.test_help_still_refuses_a_surplus_argument_with_exit_two,
              TheOldFormsKeepWorkingTest.test_the_four_old_spellings_still_run,
              TheOldFormsKeepWorkingTest.test_the_short_spellings_still_run,

              TheRealWindowParametersAreStillCollectedTest
              .test_the_parameter_is_collected_and_the_run_refuses_it_by_name,
              TheRealWindowParametersAreStillCollectedTest
              .test_the_table_of_real_window_parameters_matches_the_declarations),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)

