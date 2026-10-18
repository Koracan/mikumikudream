#!/usr/bin/env python3
"""mmdm_gui 对自己的入口面声明了什么、**印**了什么、又**收下 / 拒绝**了什么。

判的是**一个题目**：这个程序自己的入口面 —— 它**声明**的（src/gui/entries.cpp 与它拼进来的参数组）、
它**渲染**的（--help 的第一段清单与每个入口的参数表）、它**收下 / 拒绝**的（照着声明跑一遍，以及给它
一个它没声明的名字）。名字里的 "gui_entries" 不是漏了帮助那一半：帮助就是入口面的另一半。判的是
**行为与集合**，不判措辞：

* 第一段帮助的入口清单 == 声明表里那些「可见」的入口（双向）。声明从源码那张表读 —— 帮助渲染读的
  是同一份，所以这条判据抓的是「渲染手抄了第二份名单」那一种坏法，而不是测试自己另抄一份名录。
* 内部入口一个都不许出现在清单里，但它们仍然注册、仍然可被调用、仍然拒绝它们没声明的参数。
* "--help <入口>" 渲染出的参数名集合 == 该入口声明的集合（双向：多一个或少一个都红）。
* 帮助里**起行**的长名 vs 声明里那一份：多出来的是"帮助说了谎"、少掉的是"渲染没跟上"（**双向**集合差）。
* "mmdm_gui <入口> --key value" 能跑起来，而且与旧拼写走的是**同一份实现**：stdout 逐字节相同、退出
  码相同、产物相同；没声明的参数一律拒绝（rc=2、点名那个参数、stdout 空、磁盘上不留产物）。
* 每一条守护都配一条会红的反证，喂的是**同一个**判定函数且必须点名；"--help <入口>" 的渲染在本进程里
  只起一次进程（键是"哪一段"：第一段清单与某个入口的参数表是两格）。

**这一条是两条判据模块并成的一条**（票 07；原来那一半住在 tests/test_90_help_matches_the_binary.py）。
理由不是"少一个文件名"：一个进程里**逐字节相同的命令行只起一次进程**，所以"这一段帮助"这份读数在两
半之间共享 —— 原先两条模块各起一次的那些渲染，现在只起一次。

换了哪条判据、现在靠什么证明那几条性质（票 02 + 票 07）：

* **拒绝那一族**（票 02）：原来"每个入口 x 每个任何入口声明过的名字各起一次进程"（433 次，随产品规模
  二次方长）；现在**每个入口两个探针**（一个借别处声明过的名字，一个谁都没声明过的名字），四条性质
  只有一处判定（refusal_problems）：rc 恰为 2、点名那个参数、stdout 空、磁盘上不留产物。
* **帮助说的与二进制收的**（票 02 + 票 07）由三处合成，每处**各只有一处**判定：集合差 table_problems
  （整段帮助里起行的长名 vs 声明给那个入口的那一份，双向）；严格两向 set_problems（只读 "params:" 那
  一段，连它自己的形状一起判）；每入口**一条**"全声明 + 控制名"探针（解析从左往右走、遇第一个不认识
  的名字就停 ⇒ 走到控制名就等于说前面那些名字一个不落地都收下了，判定是 taken_problems）。票 07 给
  集合差那一向补了**构造出来的非零现场**：健康树上是 0 个，所以"它会红吗"由一次真构造证明（改的是
  渲染的**副本**，不用 git checkout -- 那种会抹掉这一趟改动的还原）。
* **「这个参数吃不吃值」只有一处来源：声明表自己那一格（takes_value）**。票 07 之前测试里手抄了一份
  开关名录（FLAG_PARAMETERS），那是同一件事的第二个来源；它守的性质（照着声明跑一遍时开关型参数只给
  名字）今天由 declaration_rows 读出来的那一格守（declared_flags），红不红由
  test_the_flag_reading_comes_from_the_declaration_and_goes_red_when_that_cell_is_flipped 证明。
  """
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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

#   读者住在 tests/gui_entries_support.py（读源码那张声明表与两段帮助的文本；它们不是判据）。
#   PARAM_ROW / PARAM_DECL_ROW / GROUP_CALL / read_group / block_after 本模块自己不再直接用 —— 它们是
#   tests/test_88_viewport_entries.py 与 tests/test_89_session_source_group.py 从**这一层**拿的名字，
#   所以在这里也绑一次（导入不是第二份实现；那两个模块这一趟一个字都不动）。
from gui_entries_support import (  # noqa: E402
    DECLARATION, ENTRY_LINE, GROUP_CALL, GROUP_DECLARATION, PARAM_DECL_ROW, PARAM_ROW, PARAMS_HEADING,
    block_after, declared_flags, declared_legacy_flags, fold, listed_entries, read_declaration,
    read_group, rendered_params)
#   读一页帮助**先问它成形了没有**（唯一实现住在 tests/api_json_support.py）：短了一截的读数不是
#   产品的事，它在这一步就具名抛出，于是本模块此后读到的「少了一行」只可能是产品。
from api_json_support import ENTRIES_CLOSING_NOTE  # noqa: E402
from api_json_support import ENTRIES_HEADING  # noqa: E402
from api_json_support import FedReading  # noqa: E402
from api_json_support import SHORT_READING_MARK  # noqa: E402
from api_json_support import ShortReading  # noqa: E402
from api_json_support import entry_listing_text, entry_page_text  # noqa: E402
from api_json_support import entry_reading, listing_reading  # noqa: E402
from api_json_support import require_well_formed, short_reading_report  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t87-gui-entries")
QT_LINE = re.compile(r"^Qt: build (?P<build>\S+) / runtime (?P<runtime>\S+)$")
WINDOW_FACT = re.compile(r"window=(?P<w>\d+)x(?P<h>\d+)")
KEY_WIDGET_FACT = re.compile(r"key widgets=(?P<found>\d+)/(?P<total>\d+)")
VERSION_FACT = re.compile(r"^(?:mmdm_gui |\[INFO\] MikuMikuDream )(?P<version>\S+)")

#   「已声明的参数」那一臂要真值，于是每个参数配一个能跑通的样本值；新增一个参数而忘了配，那条判定会
#   当场点名它（这是测试数据的完备性，不是第二份参数表）。**开关型参数不在这里**：它不吃值，所以不需要
#   样本值，而"哪些参数不吃值"读的是声明自己那一格（declared_flags）。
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
#   请求序列那一组
    "scrub": "0",
#   手柄那一族自己那几项
    "radius": "0.5",
    "shot-before": "declared-shot-before.png",
}

#   一个参数在不同族里是**不同的词**（--op 收窗口 op 还是手柄 op），所以按入口给一份覆盖：
#   全局那张表给"大多数入口能用"的那一个值，这里逐条写清哪一个入口为什么不一样。
ENTRY_SAMPLE_OVERRIDES = {
    "python": {"script": os.path.join(ROOT, "tests", "blender", "empty_session_probe.py")},
    "gizmo_probe": {"op": "select:1"},
    "gizmo_window": {"op": "select:1"},
}

#   一次给全**不是**每个入口都能做的事：下面这些参数与别的参数互斥，给了它就否掉了那些，所以「一次给全」
#   那一臂对它是空转的 —— 逐个点名为什么，并由它自己那条判据单判。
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

#   控制组：谁都没声明过的名字（第一段帮助那一位给全局 flag，入口的参数位用下面那一个）。
CONTROL_GLOBAL = "--zz-no-such-flag-control-9f2a"
CONTROL_GLOBAL_NAME = CONTROL_GLOBAL.lstrip("-")
CONTROL_PARAM = "zz-no-such-parameter-control-9f2a"
PLACEHOLDER = "<the name under test>"

#   解析期拒绝的那一个码（"什么都没做"）：与 ADR-0024 同一处定义的读数。
REFUSAL_EXIT = 2

#   一次拒绝里那两处**结构**：它停在哪个名字上，以及它自报的那一份声明。两句都不是判据判的措辞，
#   判的是它们**点名的集合**；读不到时下面会把它当成"这条臂失去了材料"（红，不是绿）。
NO_PARAMETER = re.compile(r"has no parameter (?P<name>--[a-z][a-z0-9-]*)")
DECLARES_CLAUSE = re.compile(r"it declares: (?P<names>[^;]*)")
DECLARES_NOTHING = "it declares no parameters"

#   **渲染在本进程里记忆化**（票 02）：同一个入口的 "--help <入口>" 只起一次进程，键是"哪一段"：None =
#   第一段入口清单，入口名 = 那个入口的参数表（两件事两格，混成一格就会把"清单对了、那张表漏了一行"读成
#   绿的）。块是四个进程，所以每块各自渲染它真正要读的那几段。票 07 把两条模块并成一条之后，第二段渲染
#   在两族之间共享的就是这一本账（原先两条模块各起一次的那些渲染，现在只起一次）。
_HELP_RENDERS = {}
#   第一段帮助那份读数：名字 -> 二进制收不收（一条探针 + 一条控制组，判一次就够）。
GLOBAL_CACHE = {}
#   每个入口那一条「全声明 + 控制名」探针的读数：键是入口名（它同时也是"这一臂真的跑过"的证据）。
PROBE_CACHE = {}


def help_render(entry=None):
    """--help 的那一段渲染（第一段清单 / 某个入口的参数表），每段一次。"""
    if entry not in _HELP_RENDERS:
        _HELP_RENDERS[entry] = run_gui("--help") if entry is None else run_gui("--help", entry)
    return _HELP_RENDERS[entry]


def declared_params_of(entry):
    """声明表里那个入口的那一份参数名（成形检查的刻度：声明了参数而这一页一行都没有）。"""
    for name, _visibility, params in read_declaration():
        if name == entry:
            return params
    return []


def stage_text(entry=None):
    """那一段帮助的**文本**；rc!=0 是「这一段渲染不出来」（响亮地红，不带着空文本往下判）。

    交回来的这一份已经过成形检查（`entry_listing_text` / `entry_page_text`）：短读在这一步具名
    抛出，于是本模块此后读到的「少了一行」说的只可能是产品 —— 不是这一趟少读了字节。
    """
    proc = help_render(entry)
    if entry is None:
        return entry_listing_text(proc)
    return entry_page_text(proc, entry, declared_params_of(entry))


def both_stages(declared):
    """两段帮助：第一段清单的文本，以及每个入口自己那一份参数表的文本。"""
    return stage_text(None), {name: stage_text(name) for name, _visibility, _params in declared}


def text_of(proc):
    return fold((proc.stdout or "") + (proc.stderr or ""))


def normalise(text, name):
    """把被测名字换成占位符，于是"程序对一个名字说的话"与"对另一个名字说的话"可以直接比。"""
    return (text or "").replace("--" + name, PLACEHOLDER).replace(name, PLACEHOLDER)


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


def line_head_names(text):
    """这份帮助里起行的长名（{名字: 它起行的那些行号}）。"""
    found = {}
    for number, line in enumerate((text or "").split("\n"), 1):
        match = ENTRY_LINE.match(line)
        if match:
            found.setdefault(match.group("name"), []).append(number)
    return found


def table_problems(declared, stages):
    """每一段入口帮助里**起行的长名** vs 声明表给那个入口的那一份（**双向**，两向各自点名）。

    **纯函数**：喂进去的是已经渲染好的文本（或一份**改坏了的副本**），于是反证走的是同一个判定，
    不另抄一条。两向都判：
      * 「帮助印了、声明里没有」= 帮助对用户说了谎（票 07 补的那个构造出来的非零现场就是这一向）；
      * 「声明里有、帮助没印」= 渲染没跟上声明。

    它读的是**整段帮助里起行的长名**，比 rendered_params 那条（只读 "params:" 那一段，且连那一段的
    形状一起判）宽一一截：两处读数不一样宽，所以两处都留着，各自判各自看得见的那一半。
    """
    problems = []
    for name, _visibility, params in declared:
        if name not in stages:
            problems.append("the entry %r has no second stage rendered: this criterion cannot judge its "
                            "parameter table at all" % name)
            continue
        printed = {head.lstrip("-") for head in line_head_names(stages[name])}
        for extra in sorted(printed - set(params)):
            problems.append("the parameter table of the entry %r prints --%s, and no declaration gives that"
                            " entry that name: the help says something the binary does not have"
                            % (name, extra))
        for missing in sorted(set(params) - printed):
            problems.append("the entry %r declares --%s and its help starts no line with it: the rendering"
                            " did not keep up with the declaration" % (name, missing))
    return problems


def starts_with(line, name):
    match = ENTRY_LINE.match(line)
    return match is not None and match.group("name") == name


def global_flag_taken(name):
    """第一段帮助里那个全局 flag，二进制**真的**收吗？判据是它与控制组那个名字的判决**逐字不同**。

    探针给的是一条"只缺一个值"的命令行（--X --X --X）：那个名字收下了 ⇒ 解析期点名它自己那件事
    （要一个值 / 少一个数字 / 只能给一次）；没声明 ⇒ 点名"没有这个 flag"。两者不同 = 它被收下了。
    """
    if name in GLOBAL_CACHE:
        return GLOBAL_CACHE[name]
    probe = run_gui(*(["--" + name] * 3))
    control = run_gui(*([CONTROL_GLOBAL] * 3))
    left = (probe.returncode, fold(probe.stdout), normalise(probe.stderr, name))
    right = (control.returncode, fold(control.stdout), normalise(control.stderr, CONTROL_GLOBAL_NAME))
    GLOBAL_CACHE[name] = left != right
    return GLOBAL_CACHE[name]


def global_flag_note(name):
    """判据红的时候用它点名：两个读数各是什么（证据是命令，不是源码）。"""
    probe = run_gui(*(["--" + name] * 3))
    control = run_gui(*([CONTROL_GLOBAL] * 3))
    return ("--%s -> rc=%d %r ; control %s -> rc=%d %r"
            % (name, probe.returncode, fold(probe.stderr)[:220],
               CONTROL_GLOBAL, control.returncode, fold(control.stderr)[:220]))


def probe_argv(entry, params):
    """每条入口那一条探针：先给全它声明的每个名字（--名字=1 的形状），最后给控制名。

    值是 1 而不是夹具：解析期只看**名字**，值在派发那一步才被解释，而这条命令行在解析期就被拒了。
    """
    return [entry] + ["--%s=1" % param for param in params] + ["--%s=1" % CONTROL_PARAM]


def probe_reading(entry, params):
    """那个入口的探针读数（每入口一次，进程内记忆化）。判定由 taken_problems 负责。"""
    if entry not in PROBE_CACHE:
        argv = probe_argv(entry, params)
        PROBE_CACHE[entry] = (argv, run_gui(*argv))
    return PROBE_CACHE[entry]


def says_it_declares(blob):
    """一次拒绝里它自报的那一份声明，读成名字列表；读不到就是 None（这条臂失去了材料）。"""
    match = DECLARES_CLAUSE.search(blob)
    if match is not None:
        return [item.strip().lstrip("-") for item in match.group("names").split(",") if item.strip()]
    if DECLARES_NOTHING in blob:
        return []
    return None


def taken_problems(entry, params, argv, proc):
    """那条「全声明 + 控制名」探针的四条读数（缺一条就点名；每条各自有一条反证）。

      1. 退出码恰为 2（解析期拒绝 = 什么都没做）；
      2. 它停在**控制名**上：一旦停在某个已声明的名字上，那个名字就没有被收下 ⇒ 点它的名；
      3. 它自报的那一份声明 == 声明表给这个入口的那一份（双向）；
      4. 标准输出为空（解析期拒绝不许顺手印一屏结论）。

    判定只有这一份：正控与四条反证喂的都是它。
    """
    command = " ".join(argv)
    blob = fold((proc.stdout or "") + (proc.stderr or ""))
    problems = []
    if proc.returncode != REFUSAL_EXIT:
        problems.append("%s: rc=%d, and a parse-time refusal is %d (%s)"
                        % (command, proc.returncode, REFUSAL_EXIT, blob))
    if proc.stdout:
        problems.append("%s: a refusal did nothing at all, yet stdout carries text: %s"
                        % (command, fold(proc.stdout)))
    stopped = NO_PARAMETER.search(proc.stderr or "")
    if stopped is None:
        problems.append("%s: the refusal names no parameter, so nothing here says which name it stopped"
                        " at (%s)" % (command, blob))
    elif stopped.group("name").lstrip("-") != CONTROL_PARAM:
        problems.append("the entry %r does not take --%s, which the declaration table gives it: %s"
                        % (entry, stopped.group("name").lstrip("-"), blob))
    said = says_it_declares(proc.stderr or "")
    if said is None:
        problems.append("%s: this run cannot read the binary's own declared set of parameters out of that"
                        " refusal, so the two declarations cannot be reconciled (this arm lost its"
                        " material; it is not a verdict about any wording): %s" % (command, blob))
    else:
        problems += set_problems(params, said, "the names the binary says the entry %r declares" % entry)
    return problems


def sample_material_problems(declared, samples, excluded, flags):
    """「照着它声明的参数跑一遍」那一臂的**材料完备性**（不是第二份参数表，也不是第二份开关名录）：

      1. 声明里每个名字要么有样本值、要么写明了为什么不给（excluded）、要么是声明自己写着**不吃值**
         的那一类（flags，读的是 declaration_rows 的 takes_value 那一格）；
      2. 每个样本值 / 互斥注记都还对着一个真的声明着的名字（陈旧的那一条点名）；
      3. 互斥注记要给出理由；声明说它不吃值、却没有任何入口声明它，也算陈旧。
    """
    wanted = {param for _name, _visibility, params in declared for param in params}
    problems = ["%s: no sample value, and no reason written why it is not given" % param
                for param in sorted(wanted - set(samples) - set(excluded) - set(flags))]
    problems += ["%s: nobody declares this sample value / mutual-exclusion note any more (either delete it,"
                 " or write why it is still there)" % param
                 for param in sorted((set(samples) | set(excluded)) - wanted)]
    problems += ["%s: the mutual-exclusion note has no reason" % param for param in sorted(excluded)
                 if not excluded[param].strip()]
    problems += ["%s: the declaration says it takes no value, and no entry declares it any more" % param
                 for param in sorted(set(flags) - wanted)]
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

#   这些样本值指向**本模块自己的产物路径**（工程文件 / 运动 / 约束图回写 / 脚本）。本模块在文件末尾声明
#   了四块，四块各起一个进程、并行跑 —— **同一个路径被两块同时写**就是划块唯一要人负责的那条性质（产物
#   路径相交 / 共享可变状态）被破坏，代价是互踩。所以每个吃文件的样本值都按**吃它的那条用例的 tag** 取
#   一份：不相交由路径本身保证。资产夹具（model / motion / camera）是只读输入，两块读同一个文件不构成互踩。
FILE_SAMPLE_PARAMS = ("script", "ik-graph")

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
    开关型参数（声明里 takes_value=false 的那些）只给名字，不给值 —— 那份名录读的是声明
    （declared_flags），不是这里抄的一份。
    """
    skip = set(NEEDS_A_REAL_WINDOW.get(name, ()))
    flags = declared_flags()
    if "ik-graph" in params:
        #   会话要真读那份约束图才跑得起来，而它落到这条用例自己的路径上，所以先真造一份。
        derived_graph_for(tag)
    argv = [name]
    for param in params:
        if param in skip or param in NOT_TOGETHER_WITH:
            continue
        if param in flags:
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


def flipped_declaration_copy(name):
    """把声明里那一行的 **takes_value** 翻过来写到一份**副本**上，-> 喂给 declared_flags 的关键字参数。

    构造现场按本仓纪律走：改的是副本（build/test-tmp/<模块>/ 下自己那一份），产品与真声明一个字节
    没动，还原也不需要 git checkout -- 那种会把这一趟改动一起抹掉的动作。
    """
    os.makedirs(TMP, exist_ok=True)
    pattern = re.compile(r'\{"%s",\s*(?:true|false),\s*(?P<takes_value>true|false),' % re.escape(name))
    for source, keyword in ((DECLARATION, "path"), (GROUP_DECLARATION, "groups")):
        with open(source, encoding="utf-8") as handle:
            body = handle.read()
        row = pattern.search(body)
        if row is None:
            continue
        flipped = "false" if row.group("takes_value") == "true" else "true"
        copy_path = tmp_path("flipped-%s-%s" % (name, os.path.basename(source)))
        with open(copy_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body[:row.start("takes_value")] + flipped + body[row.end("takes_value"):])
        return {keyword: copy_path}
    raise AssertionError("the parameter %r has no row of its own in %s / %s: this arm lost its material"
                         % (name, DECLARATION, GROUP_DECLARATION))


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
    #   时间轴在这个程序里剩下的两条：真窗口那一条是用户自己会开的（拖滑块、点播放）；探针是验收器械
    #   （一串控件结论），可被调用但不占用户的注意力。（整份数据那条读数是命令行那个程序的算子
    #   timeline_dump，不是这个程序的一条入口。）
    "timeline_window": "visible",
    "timeline_probe": "internal",
    "viewport_render": "visible",  # 用户自己会敲的那一条：开真窗口把视口画一遍看结果
    "rhi_probe": "internal",       # 验收用的后端探针：同一套后端判定，不占用户的注意力
    #   窗口验收那条路：op 脚本是**协议注入**（合成鼠标、按像素拾取、逐行大纲…），它不是用户
    #   自己会敲的东西，所以是内部入口 —— 注册、照样可被调用，只是不进 --help 的清单。
    "window_probe": "internal",
    #   手柄在这个程序里剩下的两条：真窗口那一条是用户自己会开的（拖手柄、画面跟着动）；无头控件 /
    #   孪生对账是验收器械（逐位摘要），可被调用但不占用户的注意力。（整份报告那条读数是命令行那个
    #   程序的算子 gizmo_dump。）
    "gizmo_window": "visible",
    "gizmo_probe": "internal",
}


class TheEntryListIsTheDeclaredVisibleSetTest(unittest.TestCase):
    """第一段帮助：入口清单 == 声明表里「可见」的那些（双向），内部入口一个都不许在。"""

    @classmethod
    def setUpClass(cls):
        cls.help = help_render()
        cls.text = stage_text(None)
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
        #   这一条是**唯一**判「第一段清单 == 声明里的可见集合」的地方（票 07 把另一条模块里那
        #   一条并进来时发现它是同一个差：两份都读同一段渲染与同一张声明，留两份就是两处事实）。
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
        cls.listed = listed_entries(stage_text(None))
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
            problems = set_problems(params, rendered_params(stage_text(name)),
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

    def test_every_declared_parameter_is_given_a_value_or_is_a_declared_flag(self):
        #   这条不是参数表那条：它是「已声明的参数真的被收下」那一臂的**材料**完备性。
        #   **开关型参数不需要样本值**，而"哪些参数不吃值"读的是声明自己那一格（declared_flags）——
        #   票 07 之前这里是手抄的一份开关名录（FLAG_PARAMETERS），那是同一件事的第二个来源。
        #   与别的参数互斥的那几个不在样本命令行里（NOT_TOGETHER_WITH 逐个写了为什么），
        #   但它们仍然要在这里露一次面 —— 免得「忘了配」与「有意不给」分不出来。
        problems = sample_material_problems(self.declared, SAMPLE_VALUES, NOT_TOGETHER_WITH, declared_flags())
        self.assertEqual(problems, [], "the completeness of the sample values: %s" % problems)

    def test_the_flag_reading_comes_from_the_declaration_and_goes_red_when_that_cell_is_flipped(self):
        #   反证（票 07）：这条材料完备性读的是声明里 takes_value 那一格 —— 不是这里另抄的名录。
        #   把**副本**里那一格翻过来（takes_value=false -> true），同一个判定必须红并点名那个名字：
        #   它从此"要吃值"了，于是它需要样本值，而样本表里没有它。
        flags = declared_flags()
        self.assertTrue(flags, "the declaration names no parameter that takes no value: this arm has no material")
        for name in sorted(flags):
            with self.subTest(parameter=name):
                flipped = declared_flags(**flipped_declaration_copy(name))
                self.assertNotIn(name, flipped,
                                 "after flipping its takes_value cell the reader still calls %r a flag =>"
                                 " this reading is not the declaration's own" % name)
                problems = sample_material_problems(self.declared, SAMPLE_VALUES, NOT_TOGETHER_WITH, flipped)
                self.assertTrue(problems, "after the declaration says %r takes a value this verdict is still"
                                " green => the completeness does not read that cell" % name)
                self.assertIn(name, " ".join(problems))

    def test_the_rendered_set_equals_the_declared_set_for_every_entry(self):
        for name, visibility, params in self.declared:
            with self.subTest(entry=name):
                proc = help_render(name)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 0, "--help %s must be green: %s" % (name, blob))
                problems = set_problems(params, rendered_params(stage_text(name)),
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
        #   反证（集合差那一向）：把渲染出来的表摘掉一个参数名之后，同一个双向判定必须点名它。
        #   票 07 把另一条模块里同形的那一条并进来时发现它是同一条：「声明有、帮助没印」这一向
        #   由 rendered_params 那条严格两向判定判，所以它只有这一处，且逐条走全部参数（更严）。
        for name, _visibility, params in self.declared:
            if not params:
                continue
            proc = help_render(name)
            rendered = rendered_params(stage_text(name))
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
                extra = rendered_params(stage_text(name)) + ["not_declared"]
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
#   就只可能是这一族还在自己印自己的语法。· 装载 / 保存 / 导出：open-model: open-motion: open-project:
#   save-project: export-baked-vmd:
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


class TheInjectionVerbsLiveBehindAnInternalEntryTest(unittest.TestCase):
    """协议注入类动词只作为**内部**入口存在，不出现在面向用户的那一面。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.help = help_render()
        cls.listed = listed_entries(stage_text(None))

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
            table = stage_text(name)
            hits += ["%s/%s" % (name, verb) for verb in INJECTION_VERBS if verb in table]
        self.assertEqual(hits, [],
                         "a protocol injection verb appears in the help of a **visible** entry: %s" % hits)

    def test_the_owning_internal_entry_documents_its_own_grammar(self):
        #   而那条**内部**入口要自己答自己：完整语法在它自己的帮助里（与解析期的点名拒绝读的是
        #   同一个来源），所以"op 有没有登记"在两处问出来的答案是同一个。
        helped = stage_text(PROBE_ENTRY)
        missing = [verb for verb in INJECTION_VERBS if verb not in helped]
        self.assertEqual(missing, [],
                         "the own help of %r does not document these ops (a new op becomes visible on this one): %s"
                         % (PROBE_ENTRY, missing))

    def test_the_reading_is_not_vacuous(self):
        #   反证的前提：这些词在产品里**真的**存在（解析期的点名拒绝会把完整语法打出来），
        #   所以上面那两条不是扫一个空集合。这里读的是**产品自己的那一整句**（不是折成一行的
        #   摘要）：窗口那一路的语法现在与手柄那一份是同一个定义（drag:/grab: 由 gizmo.cpp 里那
        #   个函数拼出来），所以整句比先前长了一截。
        refused = run_gui(PROBE_ENTRY, "--op", "no-such-op:text")
        blob = (refused.stdout or "") + (refused.stderr or "")
        self.assertEqual(refused.returncode, 2, text_of(refused))
        missing = [verb for verb in INJECTION_VERBS if verb not in blob]
        self.assertEqual(missing, [],
                         "the refusal text of %r does not document these ops (this group of criteria has no material): %s"
                         % (PROBE_ENTRY, missing))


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


class TheNamesTheHelpPrintsAreDeclaredTest(unittest.TestCase):
    """方向一：帮助里起行的每个长名都在那份声明里（集合差），第一段的全局 flag 各自一条探针。

    这一族是票 07 并进来的（原来住在 tests/test_90_help_matches_the_binary.py）：判的是同一个题目的
    另一半 —— 这个程序**印**了什么，与它**声明**了什么之间的那个差。
    """

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.stage1, cls.stages = both_stages(cls.declared)

    def test_the_two_stages_are_not_empty(self):
        self.assertTrue(self.stage1.strip())
        self.assertGreaterEqual(len(self.stages), 8, "only %d entries rendered a second stage" % len(self.stages))

    def test_no_stage_prints_a_name_no_declaration_has(self):
        #   集合差那一向，判定只有一处（table_problems）。它替代的是原先把每个名字各跑一遍的那条矩阵：
        #   「帮助里印的每个名字都被二进制收下」= 差为空（这一条）+ 探针走到控制名（下一条）。
        problems = table_problems(self.declared, self.stages)
        self.assertEqual(problems, [],
                         "%d name(s) of the help stages are not in the declaration table:\n%s"
                         % (len(problems), "\n".join(problems)))

    def test_a_name_put_into_a_rendered_stage_is_red_and_names_it(self):
        #   **构造出来的非零现场**（票 07）：今天健康树上是 0 个「帮助印了而声明里没有的名字」，
        #   所以"这条会不会红"必须由一次**真构造**证明，而不是由"它看起来对"相信。
        #
        #   构造按本仓纪律走：真渲染先落成一份**副本**，往副本里插一行那个名字，再从磁盘读回来喂给
        #   **同一个** table_problems —— 产品与那一次渲染本身一个字节没动，所以也没有"还原注入"这件事
        #   （不用 git checkout -- 那种会把这一趟改动一起抹掉的动作）。
        entry = self.declared[0][0]
        params = declared_params(entry, self.declared)
        printed = {head.lstrip("-") for head in line_head_names(self.stages[entry])}
        self.assertEqual(sorted(printed - set(params)), [],
                         "this counter-proof starts from a non-empty difference => the healthy tree is already red")

        smuggled = "  --gizmo-dump <file.json>   a data path no declaration has any more"
        lines = self.stages[entry].split("\n")
        at = lines.index(PARAMS_HEADING) + 1
        copy_path = tmp_path("stage-%s-with-an-undeclared-name.help" % entry)
        os.makedirs(TMP, exist_ok=True)
        with open(copy_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines[:at] + [smuggled] + lines[at:]))
        with open(copy_path, encoding="utf-8") as handle:
            copy_text = handle.read()

        #   现场**真的是非零的**：多出来的名字恰是插进去的那一个（差不是一团模糊的东西）。
        self.assertEqual(sorted({head.lstrip("-") for head in line_head_names(copy_text)} - set(params)),
                         ["gizmo-dump"],
                         "the constructed site does not hold exactly the one undeclared name")

        broken = dict(self.stages)
        broken[entry] = copy_text
        problems = table_problems(self.declared, broken)
        self.assertTrue(problems, "after a stage prints an undeclared name this verdict is still green => it is vacuous")
        self.assertIn("gizmo-dump", " ".join(problems))
        self.assertIn(entry, " ".join(problems), "when it goes red it has to name which entry: %s" % problems)

    def test_a_name_the_declaration_has_and_a_stage_drops_is_red_and_names_it(self):
        #   反证（集合差那一向的另一半）：把渲染出来的那一行摘掉之后，**同一个** table_problems 必须
        #   点名它 —— 两向里少了那一半就不成"帮助与声明一致"。
        checked = 0
        for entry, _visibility, params in self.declared:
            if not params:
                continue
            victim = params[0]
            trimmed = dict(self.stages)
            trimmed[entry] = "\n".join(line for line in self.stages[entry].split("\n")
                                       if not starts_with(line, "--" + victim))
            problems = table_problems(self.declared, trimmed)
            checked += 1
            self.assertTrue(problems, "entry %s: the two-way verdict is still green after dropping %s => it is vacuous"
                            % (entry, victim))
            self.assertIn(victim, " ".join(problems))
        self.assertGreaterEqual(checked, 8,
                                "only %d entries were walked, the traversal did not cover them all" % checked)

    def test_every_global_flag_the_first_stage_prints_is_taken(self):
        #   第一段帮助里那些全局 flag 是一小撮固定的名字（不随入口表长大），所以一条一个探针。
        problems = []
        for name in sorted(line_head_names(self.stage1)):
            if not global_flag_taken(name.lstrip("-")):
                problems.append("the first-stage help starts a line with %s: the binary does not take it -- %s"
                                % (name, global_flag_note(name.lstrip("-"))))
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_control_name_itself_reads_as_not_accepted(self):
        #   反证的前提：上面那个读数**有分辨力**。控制组那个名字（谁都没声明过）必须读成"不收"，
        #   否则上面那一条对任何东西都是绿的。
        self.assertFalse(global_flag_taken(CONTROL_GLOBAL_NAME),
                         "the control %s reads as \"accepted\" => this criterion has no teeth" % CONTROL_GLOBAL)

    def test_the_reading_is_not_vacuous(self):
        #   这一臂量的是"判据还读得到东西"：两段帮助里起行的长名要有一批、每个入口都渲染过一段，
        #   而且每个入口的那一条探针真的跑过（PROBE_CACHE 里那份读数就是证据）。
        heads = set(line_head_names(self.stage1))
        for text in self.stages.values():
            heads.update(line_head_names(text))
        self.assertGreaterEqual(len(heads), 20,
                                "only %d long names start a line across the two help stages => this criterion cannot see anything" % len(heads))
        self.assertGreaterEqual(len(PROBE_CACHE), len(self.declared),
                                "only %d entries were really probed but the declaration table has %d"
                                % (len(PROBE_CACHE), len(self.declared)))
        self.assertGreaterEqual(len(GLOBAL_CACHE), 2,
                                "only %d names of the first stage were really run" % len(GLOBAL_CACHE))


class TheNamesTheEntryDeclaresAreAcceptedTest(unittest.TestCase):
    """方向二：声明的每个名字那条入口都真的收它（每入口一条探针，判定只有 taken_problems 一处）。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()

    def test_each_entry_takes_every_name_it_declares(self):
        #   每个入口**一条**探针（见 taken_problems 那四条读数）：它替代的是原先把每个名字各跑一次
        #   二进制的那条矩阵。
        problems = []
        for entry, _visibility, params in self.declared:
            argv, proc = probe_reading(entry, params)
            problems += taken_problems(entry, params, argv, proc)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_probe_reading_goes_red_on_each_of_its_four_readings(self):
        #   反证（探针那一向）：拿**真读数**逐样改一样，同一个判定必须红并点名 —— 四条读数一条都不许
        #   空转。每一样只动一个字段，所以红的成因不会被别的字段盖住。
        #   材料取 screenshot 的真读数：它声明了两个名字，所以「它自报的声明少了一个」那一臂有东西可动。
        found = [own for name, _visibility, own in self.declared if name == "screenshot"]
        self.assertEqual(len(found), 1, "the entry this counter-evidence is built on is gone from the table")
        entry, params = "screenshot", found[0]
        self.assertGreaterEqual(len(params), 2, "this counter-evidence needs an entry with two declared names")
        argv, proc = probe_reading(entry, params)
        self.assertEqual(taken_problems(entry, params, argv, proc), [],
                         "this counter-evidence starts from a red reading => it has no material")

        ran = taken_problems(entry, params, argv, doctored(proc, returncode=0))
        self.assertEqual(len(ran), 1, "only the exit code moved, so exactly one reading may go red: %s" % ran)
        self.assertIn("rc=0", " ".join(ran))

        chattered = taken_problems(entry, params, argv, doctored(proc, stdout="half a screen of conclusions\n"))
        self.assertEqual(len(chattered), 1, "%s" % chattered)
        self.assertIn("stdout", " ".join(chattered))

        drifted = (proc.stderr or "").replace("--" + ", --".join(params), "--" + params[0])
        self.assertNotEqual(drifted, proc.stderr, "the declares clause is not where this arm looks for it")
        shifted = taken_problems(entry, params, argv, doctored(proc, stderr=drifted))
        self.assertTrue(shifted, "after the binary stops saying it declares %r this verdict is still green => it is vacuous"
                        % params[1])
        self.assertIn(params[1], " ".join(shifted))

        stopped = (proc.stderr or "").replace("has no parameter --" + CONTROL_PARAM,
                                              "has no parameter --" + params[0])
        self.assertNotEqual(stopped, proc.stderr, "the refusal subject is not where this arm looks for it")
        wrong = taken_problems(entry, params, argv, doctored(proc, stderr=stopped))
        self.assertTrue(wrong, "after the binary stops at a declared name this verdict is still green => it is vacuous")
        self.assertIn(params[0], " ".join(wrong))
        self.assertNotIn(CONTROL_PARAM, " ".join(wrong), "the wrong name went red, not the one that was moved")


#: 假入口只活在**判据里**：它没有实现、不在注册表、不会进任何产品代码。它存在的唯一理由是让
#: 同一个双向判定对"声明里多出来一个入口"发红 —— 于是"加一条声明，两段帮助就自动带上它"
#: 是被钉着的，而不是被相信的。
FAKE_ENTRY = ("fake_probe", "Visible", ["made_up_param"])


class AFakeEntryShowsUpInBothStagesTest(unittest.TestCase):
    """假入口（只在判据里）：同一个双向判定对"声明里多出来一个入口"发红。

    票面的第三条：**加一条声明，两段帮助就自动带上它，而不用改任何渲染代码**。判据判不了
    "渲染代码有没有被改"（那是评审的事），它判的是这条**关系**：声明 ⊆ 两段帮助，双向。
    假入口就是这条关系的反面 —— 它一旦进声明，第一段清单与第二段参数表都必须立刻有它。
    """

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.stage1, cls.stages = both_stages(cls.declared)
        cls.fake_name, cls.fake_visibility, cls.fake_params = FAKE_ENTRY

    def visible_set(self, declared):
        return {name for name, visibility, _params in declared if visibility == "Visible"}

    def test_the_fake_entry_is_nowhere_in_the_product(self):
        #   正控：判据跑的时候它确实不在声明、不在清单、也不可被调用（否则这一族是空转的）。
        self.assertNotIn(self.fake_name, self.visible_set(self.declared))
        self.assertNotIn(self.fake_name, listed_entries(self.stage1))
        refused = run_gui(self.fake_name)
        self.assertEqual(refused.returncode, 2,
                         "the fake entry %r can be called today (rc=%d)" % (self.fake_name, refused.returncode))

    def test_adding_it_to_the_declaration_makes_the_same_check_red_and_names_it(self):
        declared = list(self.declared) + [FAKE_ENTRY]
        visible = self.visible_set(declared)
        listed = set(listed_entries(self.stage1))
        problems = set_problems(visible, listed, "the first-stage list (after adding the fake entry %s)" % self.fake_name)
        self.assertTrue(problems, "after adding the fake entry into the declaration the two-way verdict is still green => it is vacuous")
        joined = " ".join(problems)
        self.assertIn(self.fake_name, joined, "when it goes red it has to name which entry it is: %s" % joined)
        #   第二段同理：它连自己的帮助都渲染不出来（那个名字不是入口），所以第一段与第二段
        #   一起被这条关系钉着 —— 不需要任何渲染代码的改动，两段就都欠它。
        self.assertEqual(run_gui("--help", self.fake_name).returncode, 2,
                         "the second stage of the fake entry %r rendered after all" % self.fake_name)
        self.assertNotIn(self.fake_name, self.stages,
                         "the fake entry %r suddenly has its own second stage" % self.fake_name)


# ============================ 读一页帮助：它先证明自己成形（票 01） ============================
#
# 一条判据去读一页帮助，读回来的那一页**偶发**短了一截甚至 0 字符而 rc=0（同一天三次现场：
# `--help ik_takeover_probe` 0 字符、`collapse` 缺一条参数行、`mmdm_gui --help gizmo_dump` 0 字节）。
# 判据把「没读到」当成了「产品没渲染」，于是同一份字节的 exe 在机器忙时判红 —— ADR-0043 明令这种红是
# **测试系统的缺陷**。所以读回来的那一页先过成形检查（唯一实现在 tests/api_json_support.py）：不成形
# 就落 ShortReading（NotJudged：这一格记「这一次判不了」、整跑 no verdict），一个字都不判产品。
class TheHelpPageProvesItsOwnShapeTest(unittest.TestCase):
    """一页入口帮助与第一段清单：控制臂 / 剪短一臂 / 成形而内容不符一臂。"""

    #: 剪哪一页：末尾就是一条参数行的那个入口（窗口探针那一页末尾还带着语法段，剪到的会是语法）。
    CUT_ENTRY = "python"

    @classmethod
    def setUpClass(cls):
        cls.declared = {name: params for name, _visibility, params in read_declaration()}
        cls.page_proc = help_render(cls.CUT_ENTRY)
        cls.listing_proc = help_render()
        cls.page = stage_text(cls.CUT_ENTRY)
        cls.listing = stage_text(None)
        print("[T87-reading] the page of %s is %d characters on %d line(s); the listing is %d characters"
              " on %d line(s)"
              % (cls.CUT_ENTRY, len(cls.page), len(cls.page.splitlines()),
                 len(cls.listing), len(cls.listing.splitlines())))

    def declared_of_cut(self):
        """那个入口**声明**的那一份参数名（成形检查的刻度，也是两向比较的另一侧）。"""
        return self.declared.get(self.CUT_ENTRY) or []

    def readings(self, page=None, listing=None):
        """这一趟的两份读数（默认是真读数）：入口那一页与第一段清单。"""
        return [entry_reading(self.CUT_ENTRY,
                              self.page_proc if page is None else FedReading(page),
                              self.declared_of_cut()),
                listing_reading(self.listing_proc if listing is None else FedReading(listing),
                                ENTRIES_HEADING, "mmdm_gui --help", ENTRIES_CLOSING_NOTE)]

    def cut_page(self):
        """末行整行丢掉，其余逐字不变（census 那条现场的形状：`collapse` 少了最后一个参数）。"""
        return "".join((self.page_proc.stdout or "").splitlines(True)[:-1])

    def cut_listing(self):
        """末尾三行丢掉：最后那个入口的说明行、那个空行、以及收尾那一句。"""
        return "".join((self.listing_proc.stdout or "").splitlines(True)[:-3])

    def page_without(self, param):
        """把 `--param` 从**两处**都摘掉（usage 行与参数表各一处），其余逐字不变。"""
        pattern = re.compile(r"\[?--" + re.escape(param) + r"(?: <value>)?\]?")
        out = []
        for line in self.page.splitlines(True):
            if line.startswith("  --" + param + " "):
                continue
            if line.strip().startswith("mmdm_gui " + self.CUT_ENTRY + " "):
                line = pattern.sub("", line)
            out.append(line)
        return "".join(out)

    # ---- 控制臂：真读数必须成形（不然成形检查本身就是个噪声源）----
    def test_a_complete_reading_is_judged_well_formed(self):
        for label, _proc, problems in self.readings():
            self.assertEqual(problems, [], "%s was judged short although it is the real reading" % label)
        require_well_formed(self.readings())        # 成形的那两份不抛
        self.assertEqual(entry_listing_text(self.listing_proc), self.listing)
        self.assertEqual(entry_page_text(self.page_proc, self.CUT_ENTRY, self.declared_of_cut()), self.page)

    # ---- 装上检查：同一份短读数被点名成「这一次读回来的短了一截」----
    def test_a_page_that_lost_its_last_parameter_row_is_named_as_this_runs_reading(self):
        page = self.cut_page()
        self.assertNotEqual(page, self.page, "the cut dropped nothing => this arm spins on nothing")
        with self.assertRaises(ShortReading):
            entry_page_text(FedReading(page), self.CUT_ENTRY, self.declared_of_cut())
        report = short_reading_report(*self.readings(page=page)[0])
        print("[T87-reading] the same page, cut at a line boundary:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.CUT_ENTRY, report)
        self.assertIn("%d character" % len(page), report)
        self.assertIn(self.declared_of_cut()[-1], report,
                      "the report has to name which row is missing: %s" % report)
        self.assertNotIn("does not render", report,
                         "a short reading must not be told as the product not rendering it: %s" % report)

    def test_a_listing_that_lost_its_tail_is_named_as_this_runs_reading(self):
        listing = self.cut_listing()
        self.assertNotEqual(listing, self.listing, "the cut dropped nothing => this arm spins on nothing")
        with self.assertRaises(ShortReading):
            entry_listing_text(FedReading(listing))
        report = short_reading_report(*self.readings(listing=listing)[1])
        print("[T87-reading] the same listing, cut three lines short:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn("no summary line below it", report)
        self.assertIn("closing note", report)
        self.assertNotIn("does not render", report)

    def test_without_the_shape_check_the_same_short_page_blames_the_product(self):
        """今天的样子：拿掉成形检查、把同一份短读数直接交给两向比较 ⇒ 判词说产品没渲染那个参数。"""
        page = self.cut_page()
        dropped = self.declared_of_cut()[-1]
        problems = set_problems(self.declared_of_cut(), rendered_params(page),
                                "the parameter table of the entry %r" % self.CUT_ENTRY)
        print("[T87-reading] the same page without the shape check: %s" % " / ".join(problems))
        self.assertTrue(problems, "the cut page has to come out as today's wording without the check")
        self.assertIn("declared but not rendered", " ".join(problems))
        self.assertIn(dropped, " ".join(problems))
        self.assertNotIn(SHORT_READING_MARK, " ".join(problems))

    # ---- 成形而内容不符：检查不许吃掉真红 ----
    def test_a_page_that_dropped_one_parameter_everywhere_is_formed_and_still_reds(self):
        """这一页两处都少了同一个参数（自洽）⇒ 成形检查放它过去；两向比较照旧红并点名。

        这就是「产品少渲染了一个参数」那一侧：成形检查只判这一页**自己**是否自洽，它管不着
        「声明里有它、这一页两处都没有」。
        """
        param = self.declared_of_cut()[-1]
        page = self.page_without(param)
        self.assertNotEqual(page, self.page, "this sample shows no change => the arm spins on nothing")
        shape = entry_reading(self.CUT_ENTRY, FedReading(page), self.declared_of_cut())
        self.assertEqual(shape[2], [],
                         "a page that dropped one parameter in both places is self-consistent: %r" % (shape[2],))
        problems = set_problems(self.declared_of_cut(), rendered_params(page),
                                "the parameter table of the entry %r" % self.CUT_ENTRY)
        print("[T87-reading] a self-consistent page without --%s: %s" % (param, " / ".join(problems)))
        self.assertTrue(problems, "a formed page that disagrees with the declaration stayed green")
        self.assertIn(param, " ".join(problems))


# BLOCK-MODULE: block_partition


def block_partition():
    """本模块的 53 条用例划成四块：拒绝臂 / 照着声明真跑 / 要真窗口不留产物 / 其余。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度 —— 块数固定是四、不跟随 -j，什么时候
    起几个进程仍然归 runner（ADR-0027）。它必须**纯且廉价**：它跑在规划阶段，一个进程也不起、
    一个文件也不写，所以这里只有**方法对象引用**（不是手打的用例名名册：改名会在这里当场炸）与
    每块一条理由。父进程校验并点名：并集 = 这个模块的全部用例 / 两两不相交 / 理由非空 /
    块名非空且唯一。
    """
    return (
        block("refusals",
              "拒绝臂：12 个入口 x 两个探针（一个借别处声明过的名字，一个谁都没声明过的名字）= 24 次彼此独立的解析期拒绝，每一次都是自己的一次进程启动与一个自己判的退出码；票 02 之前这里是 433 次（每个入口 x 每个任何入口声明过的名字，随产品规模二次方长）。产物路径：这一块里每条命令行只可能写它自己那个 refused-<入口>-<参数>.png（判据要求它根本不存在），反证那一条用的是自己的 counter-proof-refusal.png，与另外三块互不相交。",
              TheEntryParameterTableIsTwoWayTest.test_a_name_the_entry_does_not_declare_is_refused_with_its_name,
              TheEntryParameterTableIsTwoWayTest.test_the_refusal_judgement_goes_red_on_each_of_its_four_readings,
              ),

        block("declared-runs",
              "照着声明真跑：这一条把每个入口按它自己声明的全部参数真跑一遍（要真窗口的那两个入口由另一块判，两边逐条判的入口互不相交），它跑的命令行与另外三块跑的那些逐字不同。产物路径：declared-run-<入口>.png 与这一条用例自己带 tag 的样本文件（约束图 / 工程 / 运动 / 约束图回写 / 脚本）—— 与另外三块产物路径不相交、不共享可变状态。",
              TheEntryParameterTableIsTwoWayTest.test_the_declared_parameters_really_run_the_entry,
              ),

        block("real-window-no-products",
              "要真窗口不留产物：无头下 viewport_render / gizmo_window 判否时必须一件产物都不留（一张看着像成功的图比一个非零码坏得多），而 EXPECTED_RUN_EXIT 那张表就是本模块谁归谁判的分工表：表里的入口由这一块判，不在表里的归 declared-runs。产物路径：real-window-<入口>.png 连同它的 .shot.png / .shot-before.png，与另外三块产物路径不相交、不共享可变状态。",
              TheEntryParameterTableIsTwoWayTest.test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses,
              ),

        block("everything-else",
              "其余四十来条：两段式帮助的渲染、可见 / 内部划分、内部入口仍可调用、新旧拼写是同一份实现、默认值、帮助与声明之间的那个差（双向，含构造出来的非零现场）、每入口一条探针、协议注入动词只在内部入口 —— 它们彼此独立的读数，共享的只是**一个进程**（同块必须共享的那些；票 07 把两条模块并成一条之后，两族的第二段渲染走的是同一本账，所以它们必须是同一块）。产物路径：会落产物的那几条各写各的（internal-<入口>.png / default-size.png / same-path.png / old-spelling.png / real-window-param-window_probe-shot.png / stage-<入口>-with-an-undeclared-name.help，以及带 tag 的样本文件），彼此不相交、不共享可变状态。",
              TheEntryAndTheOldSpellingAreOneImplementationTest.test_a_one_character_drift_between_the_two_spellings_would_be_red,
              TheEntryAndTheOldSpellingAreOneImplementationTest.test_each_entry_runs_and_the_old_spelling_says_the_same_thing,
              TheEntryAndTheOldSpellingAreOneImplementationTest.test_the_screenshot_entry_and_the_old_screenshot_flag_are_one_implementation,
              TheEntryAndTheOldSpellingAreOneImplementationTest.test_the_version_entry_reports_the_facts_the_two_programs_share,
              TheEntryListIsTheDeclaredVisibleSetTest.test_dropping_one_entry_from_the_list_is_red_and_names_it,
              TheEntryListIsTheDeclaredVisibleSetTest.test_every_listed_entry_renders_its_own_parameter_table,
              TheEntryListIsTheDeclaredVisibleSetTest.test_one_line_per_entry_and_each_line_carries_one_sentence,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_declared_visibility_partition_is_the_contracted_one,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_help_run_itself_is_green,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_list_is_exactly_the_declared_visible_set,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_reading_is_not_vacuous,
              TheEntryParameterTableIsTwoWayTest.test_both_spellings_of_the_second_stage_render_the_same_text,
              TheEntryParameterTableIsTwoWayTest.test_dropping_one_parameter_from_the_rendered_table_is_red_and_names_it,
              TheEntryParameterTableIsTwoWayTest.test_every_declared_parameter_is_given_a_value_or_is_a_declared_flag,
              TheEntryParameterTableIsTwoWayTest.test_inventing_one_parameter_in_the_rendered_table_is_red_and_names_it,
              TheEntryParameterTableIsTwoWayTest.test_leaving_a_parameter_out_uses_the_declared_default,
              TheEntryParameterTableIsTwoWayTest.test_the_flag_reading_comes_from_the_declaration_and_goes_red_when_that_cell_is_flipped,
              TheEntryParameterTableIsTwoWayTest.test_the_rendered_set_equals_the_declared_set_for_every_entry,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_no_injection_verb_is_in_any_visible_entry_help,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_no_injection_verb_is_in_the_user_facing_help,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_owning_internal_entry_documents_its_own_grammar,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_reading_is_not_vacuous,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_verifying_entry_is_declared_internal,
              TheInternalEntriesAreCallableButNotListedTest.test_each_internal_entry_still_renders_its_own_parameter_table,
              TheInternalEntriesAreCallableButNotListedTest.test_each_internal_entry_still_runs_and_refuses_what_it_does_not_declare,
              TheInternalEntriesAreCallableButNotListedTest.test_no_internal_entry_is_in_the_list,
              TheInternalEntriesAreCallableButNotListedTest.test_there_is_at_least_one_internal_entry_to_judge,
              TheNamesTheEntryDeclaresAreAcceptedTest.test_each_entry_takes_every_name_it_declares,
              TheNamesTheEntryDeclaresAreAcceptedTest.test_the_probe_reading_goes_red_on_each_of_its_four_readings,
              TheNamesTheHelpPrintsAreDeclaredTest.test_a_name_put_into_a_rendered_stage_is_red_and_names_it,
              TheNamesTheHelpPrintsAreDeclaredTest.test_a_name_the_declaration_has_and_a_stage_drops_is_red_and_names_it,
              TheNamesTheHelpPrintsAreDeclaredTest.test_every_global_flag_the_first_stage_prints_is_taken,
              TheNamesTheHelpPrintsAreDeclaredTest.test_no_stage_prints_a_name_no_declaration_has,
              TheNamesTheHelpPrintsAreDeclaredTest.test_the_control_name_itself_reads_as_not_accepted,
              TheNamesTheHelpPrintsAreDeclaredTest.test_the_reading_is_not_vacuous,
              TheNamesTheHelpPrintsAreDeclaredTest.test_the_two_stages_are_not_empty,
              TheOldFormsKeepWorkingTest.test_a_name_that_is_no_entry_is_refused_by_name,
              TheOldFormsKeepWorkingTest.test_help_still_refuses_a_surplus_argument_with_exit_two,
              TheOldFormsKeepWorkingTest.test_the_four_old_spellings_still_run,
              TheOldFormsKeepWorkingTest.test_the_short_spellings_still_run,
              TheRealWindowParametersAreStillCollectedTest.test_the_parameter_is_collected_and_the_run_refuses_it_by_name,
              TheRealWindowParametersAreStillCollectedTest.test_the_table_of_real_window_parameters_matches_the_declarations,
              AFakeEntryShowsUpInBothStagesTest.test_the_fake_entry_is_nowhere_in_the_product,
              AFakeEntryShowsUpInBothStagesTest.test_adding_it_to_the_declaration_makes_the_same_check_red_and_names_it,
              TheHelpPageProvesItsOwnShapeTest.test_a_complete_reading_is_judged_well_formed,
              TheHelpPageProvesItsOwnShapeTest.test_a_listing_that_lost_its_tail_is_named_as_this_runs_reading,
              TheHelpPageProvesItsOwnShapeTest.test_a_page_that_dropped_one_parameter_everywhere_is_formed_and_still_reds,
              TheHelpPageProvesItsOwnShapeTest.test_a_page_that_lost_its_last_parameter_row_is_named_as_this_runs_reading,
              TheHelpPageProvesItsOwnShapeTest.test_without_the_shape_check_the_same_short_page_blames_the_product,
              ),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
