#!/usr/bin/env python3
"""窗口这一层还剩哪些直调会话的地方（票 05）：一张具名白名单，外加"那门方言住在界面层"。

这一条判两件事，两件都是同一个问题的可判形式 —— "窗口里还有哪些地方不是走算子、而是直接调会话"。

一、**白名单**。界面层（src/gui）里直调会话对象的每一个调用点都必须落在下面那张表里：一处不多、
    一处不少；多一处就红，并点名它是哪一份文件的第几行、调的是什么。表里每一条都写着它归哪一类
    （手势 / 构造 / 宿主面 / 记账），于是"还剩哪些"是读得出来的事实，不是靠人记着的纪律。

    **射程**（这条绿覆盖什么）：会话语义的动作（声明表里 kind=Action 的那些名字 —— 它们从那张表
    读出来，不是这里另抄一份名单）加上白名单自己点名的那些名字（手势、构造、宿主面、记账）。**纯读数**
    （state / views / meta / selected_pose / gizmo / timeline_session / has_session …）不在射程里：它们
    不改会话，加一处读数不是一处会话操作。而**新加一条会话操作必须先在那张声明表里有一行**，于是它
    自动落进这条的射程（这条判据不需要跟着改）。

    同一张面还有第三份名单：**退役的名字**（RETIRED）。票 08 把看的方式那一族（编辑器相机、面板显隐）
    从直调搬到了算子面（move_camera / toggle_panel），而那些名字留在名字面里 —— 于是"它们不许回来"
    是可判的：一处再直调它们就红，消息里点名接手的是哪条算子。把它从名字面里删掉，那一处直调就
    落不进射程了（一条没人看着的纪律等于没有）。

二、**方言住在界面层**。窗口探针那条 op 串的方言 —— 定义、解析、渲染三样 —— 住 src/gui，会话库里
    一个字节都不许有它（会话库不认识"窗口怎么被驱动"）。两个方向都判：在旧家（src/session）就红并
    点名那一份文件；在新家就绿。同一段语法文本的字面量也只许有一个出处（帮助里那段与拒绝尾部那段
    因此不可能是两份）。

两条都按"同一份判定函数喂坏输入必须红"交付：每条正控（真树 -> 绿）都配一条反证（把坏东西喂进
那份文本 -> 必须红，并点名它）。空表 / 空扫面也是红 —— 那时这条什么都没判，不是"没问题"。
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

#   剥注释那件事只有一处实现（test_82 那份界面层文本扫描器）：注释里提到一个名字，不等于那里
#   真的调了它。判据自己用的不是产品事实，所以这里只借那一个函数。
from test_82_i18n_catalog import strip_comments  # noqa: E402
#   声明表里"这一行属于哪一类"那一列的唯一读法（test_124 的 parse_rows）：这一条不自己读那份源码。
from test_124_session_actions_are_operators import parse_rows  # noqa: E402

#: 一张表里的四类。类别是这张白名单自己说的话：它回答"这一处为什么还在"。
#: （票 07 之前还有第五类"反证开关"：界面层故意直调一次会话保存，与那条内置脚本对照。会话操作不在会话
#: 对象的公共面上之后那一句根本编不过，那条反证搬到了编译期 —— 见 tests/test_148。）
GESTURE = "gesture"
CONSTRUCTION = "construction"
HOST_FACE = "host-face"
BOOKKEEPING = "bookkeeping"

#: 界面层直调会话的调用点：(文件, 会话上那个名字) -> (几处, 归哪一类, 为什么它还在)。
#: 期望值是这一票的口径（收口之后应当只剩手势与构造，外加票 06 会归类的那几族），不是被测实现
#: 自己报的：所以它是手写的，两向对账（多一处 / 少一处都红）。
WHITELIST = {
    # ---- 手势：切割线唯一的具名例外（spec A）。产物（打键 / IK 接管）已经是算子。----
    ("src/gui/shell.cpp", "mouse_op"): (
        1, GESTURE,
        "视口里按下 / 拖动 / 抬起是**输入**，不是能力：它的产物（打键、IK 接管）本来就是算子",
    ),
    ("src/gui/shell.cpp", "navigate_view"): (
        1, GESTURE,
        "视口导航那条输入路（按键 / 拖动 / 滚轮喂给控件，控件再回到这一处）：同样是手势",
    ),
    # ---- 构造：会话的建立与配置。spec D 把 open_request 划在算子面之外（它不"做"什么，它造）。----
    ("src/gui/timeline_cli.cpp", "open_request"): (
        1, CONSTRUCTION,
        "「会话来源」那份参数组开出一个会话：这是**构造**（spec D），不做算子",
    ),
    ("src/gui/shell.cpp", "the_host_starts_the_session_in"): (
        1, CONSTRUCTION,
        "'眼前有一个真窗口 ⇒ 实时预览'那一句只在窗口启动时说一次（会话自己的初值是导出预览）",
    ),
    ("src/gui/shell.cpp", "set_viewport_size"): (
        2, CONSTRUCTION,
        "把真控件那一对像素交给会话（装配与拾取的输入）：它是**宿主的事实**，不是会话操作",
    ),
    ("src/gui/window_probe.cpp", "set_profile"): (
        1, CONSTRUCTION,
        "探针的 --profile 在开会话时定下物理 profile（与入口参数组同一件事）",
    ),
    ("src/gui/control_port.cpp", "use_the_host"): (
        1, CONSTRUCTION,
        "把宿主标记与 surface 交给会话（谁在问 / 有没有真窗口）：构造那一半",
    ),
    # ---- 宿主面（票 06 给它们改名归类）：装配与账、播放那一拍。（看的方式那一族票 08 搬走了，
    #      见下面那张 RETIRED 表 —— 它们现在是算子：move_camera / toggle_panel。）----
    ("src/gui/shell.cpp", "note_viewport_assembly"): (
        1, HOST_FACE,
        "装配那一条读数（'要上传的那批字节'的身份）：记账，不改会话",
    ),
    ("src/gui/shell.cpp", "note_viewport_ledger"): (
        1, HOST_FACE,
        "上传账本那一条读数（窗口自己那份上传统计）：记账，不改会话",
    ),
    ("src/gui/shell.cpp", "note_bone_pixel"): (
        1, HOST_FACE,
        "骨的世界位置投到视口像素：**只读的名字**（它挪游标那个缺陷由另一条判据钉住，本票不修），记账",
    ),
    ("src/gui/shell.cpp", "note_playback"): (
        1, HOST_FACE,
        "时间轴控件自己跑完的那几拍：这一笔只是记账（票 06 改记前端记录）",
    ),
    # ---- 记账：拒绝构造与前端记录那一行（不走算子，也不会走）。----
    ("src/gui/shell.cpp", "note_refusal"): (
        5, BOOKKEEPING,
        "窗口自己那几条拒绝（没有时间轴控件 / 没有视口控件 / 大纲行不存在 / 没有控制台面板）："
        "记账那一族，记在前端记录里",
    ),
    ("src/gui/session_executor.cpp", "note_refusal"): (
        3, BOOKKEEPING,
        "一次没落到算子上的点击 / 退出时没人答 / 一条算子没跑起来：记账那一族（前端记录）",
    ),
    ("src/gui/session_executor.cpp", "note_console"): (
        1, BOOKKEEPING,
        "控制台那一次执行的那一行执行账（执行器自己那一份），不动会话",
    ),
    ("src/gui/shell.cpp", "request_export_cancel"): (
        1, BOOKKEEPING,
        "取消旗标（进度那一格旁边的控件）：协作取消的信号，不是会话操作",
    ),
}

#: 退役的名字（票 08）：这几处从前是界面层直调会话的调用点，如今它们由算子做 —— 于是"它们不许
#: 回来"也要有可判的形式：名字留在名字面里，任何一处再直调它们都会被这条判据点名（消息里点的是
#: 接手的那条算子）。为什么留在名字面而不是从这张表里删掉：删掉之后同一处直调就不在射程里了 ——
#: 一条"没人看着"的纪律等于没有。（文件, 会话上那个名字）-> (接手的算子, 那一处现在做什么)。
RETIRED = {
    ("src/gui/shell.cpp", "orbit_view"): (
        "move_camera", "编辑器相机的轨道旋转（窗口探针那条 op 串的 orbit:）"),
    ("src/gui/shell.cpp", "pan_view"): (
        "move_camera", "编辑器相机的平移（窗口探针那条 op 串的 pan:）"),
    ("src/gui/shell.cpp", "zoom_view"): (
        "move_camera", "编辑器相机的推拉（窗口探针那条 op 串的 zoom:）"),
    ("src/gui/shell.cpp", "align_view"): (
        "move_camera", "把编辑器相机对齐会话相机（窗口探针那条 op 串的 align-camera）"),
    ("src/gui/session_executor.cpp", "align_view"): (
        "move_camera", "View -> 对齐会话相机那一行（它现在是一行落在算子上的菜单项）"),
    ("src/gui/session_executor.cpp", "toggle_view"): (
        "toggle_panel", "面板显隐那三行（视口 / 时间轴 / 面板；它们现在是落在 toggle_panel 上的菜单项）"),
}

#: 会话对象在界面层里的两个自称（session_ 是 MainWindow 手里那一份，session 是参数里那一份），
#: 外加 window.session() 这种链式写法。只认这几个名字：别的接收者（TimelinePanel 的
#: panel->set_frame、OperatorResult 的 out.refuse、MainWindow 自己的 window.viewport_ledger()）
#: 不是会话对象，它们不在这一条的射程里。
SESSION_RECEIVER = r"(?:\bsession_?\b|\bsession\(\))"
CALL = re.compile(SESSION_RECEIVER + r"\s*(?:\.|->)\s*(?P<name>[a-z_][a-z0-9_]*)\s*\(")


def gui_files(root=ROOT):
    """扫面：src/gui 下每一份 *.cpp / *.h（"这一层还剩哪些直调"的那个面）。"""
    found = []
    base_dir = os.path.join(root, "src", "gui")
    for base, _dirs, names in os.walk(base_dir):
        for name in sorted(names):
            if name.endswith((".cpp", ".h")):
                found.append(os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/"))
    return sorted(found)


def read_sources(root=ROOT):
    """{相对路径: 正文}（src/gui 那一份扫面）。反证臂喂的是动过手脚的那一份，所以它可传。"""
    out = {}
    for rel in gui_files(root):
        with open(os.path.join(root, rel.replace("/", os.sep)), encoding="utf-8", errors="replace") as handle:
            out[rel] = handle.read()
    return out


def session_action_names(rows=None):
    """声明表里 kind=Action 的那几个名字（那份表的唯一读法：test_124 的 parse_rows）。"""
    rows = parse_rows() if rows is None else rows
    return {row["name"] for row in rows if row["kind"] == "Action"}


def candidate_names(whitelist=None, retired=None):
    """这条判据的**名字面**：会话动作 ∪ 白名单自己点名的那些名字 ∪ 退役的那些名字。"""
    whitelist = WHITELIST if whitelist is None else whitelist
    retired = RETIRED if retired is None else retired
    return (session_action_names() | {name for (_rel, name) in whitelist}
            | {name for (_rel, name) in retired})


def retired_problems(observed, retired=None):
    """那几处退役的直调点回来了吗？-> [问题]（空 = 一处都没有）。

    两向都判：一处回来了就点名文件 + 行 + 接手的那条算子；而这张表本身是空的时它什么都没判（红）。
    """
    retired = RETIRED if retired is None else retired
    problems = []
    if not retired:
        problems.append("the retired list is EMPTY: 'not one of those places calls the session directly any"
                        " more' would then be true of nothing at all")
    for (rel, name), (operator, what) in sorted(retired.items()):
        for number, line in observed.get((rel, name), []):
            problems.append("%s:%d calls the session's %s directly again - that is the operator %s's job"
                            " now (%s): %s" % (rel, number, name, operator, what, line))
    return problems


def direct_session_calls(sources, names=None):
    """界面层里直调会话对象的调用点 -> {(相对路径, 名字): [(行号, 那一行)]}。

    注释先剥掉：注释里写着 session_.set_frame(…)，不等于那里真的调了它。
    """
    names = candidate_names() if names is None else names
    found = {}
    for rel, text in sources.items():
        for number, line in enumerate(strip_comments(text).splitlines(), 1):
            for match in CALL.finditer(line):
                if match.group("name") not in names:
                    continue
                found.setdefault((rel, match.group("name")), []).append((number, line.strip()))
    return found


def whitelist_problems(observed, whitelist=None):
    """两向对账 + 两个"空"的出口。-> [问题]（空 = 一致）。

    * **observed ⊆ whitelist**：多一处就点名那一处（文件 + 行号 + 调的是什么）；
    * **whitelist ⊆ observed**：表里那一条代码里已经没有了（陈旧的白名单等于一张空白通行证）；
    * **空表** / **空扫面**：那时这条判据什么都没判 —— 不是"没问题"。
    """
    whitelist = WHITELIST if whitelist is None else whitelist
    problems = []
    if not whitelist:
        problems.append("the whitelist is EMPTY: this criterion judges nothing then (an empty list is not"
                        " 'nothing left to do' but 'nobody looked')")
    if not observed:
        problems.append("not one direct session call was found in src/gui: this criterion spins on nothing"
                        " (the scan surface moved, or the receiver pattern no longer matches)")
    for (rel, name), hits in sorted(observed.items()):
        entry = whitelist.get((rel, name))
        if entry is None:
            for number, line in hits:
                problems.append("%s:%d calls the session's %s directly and is NOT in the whitelist: %s"
                                % (rel, number, name, line))
            continue
        expected = entry[0]
        if len(hits) != expected:
            problems.append("%s: the whitelist says %d direct call(s) of %s, the source has %d (lines %s)"
                            % (rel, expected, name, len(hits), [number for number, _line in hits]))
    for (rel, name), entry in sorted(whitelist.items()):
        if (rel, name) not in observed:
            problems.append("the whitelist lists %s in %s (%d call(s), %s) and the source has none: a stale"
                            " entry is a blank pass" % (name, rel, entry[0], entry[1]))
    return problems


def category_census(observed, whitelist=None):
    """每一类各有几处（判词用：这条绿覆盖的是"还剩哪几类"）。-> {类别: 处数}"""
    whitelist = WHITELIST if whitelist is None else whitelist
    census = {}
    for (rel, name), hits in observed.items():
        entry = whitelist.get((rel, name))
        category = entry[1] if entry is not None else "NOT-WHITELISTED"
        census[category] = census.get(category, 0) + len(hits)
    return census


# ============================ 二、那门方言住在界面层 ============================

#: 方言的三样：那一族名字（定义）/ 解析 / 渲染。哪一样都不许出现在会话库里，而带着它的那些
#: 文件必须全部在界面层 —— 于是"这门方言住在哪一层"是逐字节可判的。
DIALECT_SIGNS = (
    "enum class WindowOpKind",
    "bool parse_window_op(",
    "std::string window_op_grammar()",
)
#: 解析与那段文本的实现必须与那段文本住在同一份文件里（声明可以住在别的头里：编译器替我们看着）。
DIALECT_IMPLEMENTATION = (
    "bool parse_window_op(",
    "std::string window_op_grammar() {",
)
#: 那段语法文本自己的开头（"文字面只有一处"那条读的就是它）：它只许出现在方言的家里。
GRAMMAR_TEXT_MARK = "trigger:<action stable name>"
DIALECT_HOME_PREFIX = "src/gui/"
OLD_HOME_PREFIX = "src/session/"


def src_sources(root=ROOT):
    """{相对路径: 正文}：src 下每一份 *.cpp / *.h（判"旧家有没有它"要扫整层）。"""
    out = {}
    for base, _dirs, names in os.walk(os.path.join(root, "src")):
        for name in sorted(names):
            if name.endswith((".cpp", ".h")):
                path = os.path.join(base, name)
                rel = os.path.relpath(path, root).replace(os.sep, "/")
                with open(path, encoding="utf-8", errors="replace") as handle:
                    out[rel] = handle.read()
    return out


def dialect_problems(sources):
    """那门方言住对家了吗？-> [问题]（空 = 住对了）。

    * src/session 下**一个字节都不许有**那三样（旧家）；
    * 带着那三样的文件必须全部在界面层（新家）；
    * 那段语法文本只有一个出处，而且解析与渲染的**实现**就住在那一份里（帮助里那段与拒绝尾部那段
      因此不可能是两份）。
    """
    problems = []
    if not sources:
        problems.append("not one source file was read: this criterion judges nothing")
        return problems
    for rel, text in sorted(sources.items()):
        if not rel.startswith(OLD_HOME_PREFIX):
            continue
        for sign in DIALECT_SIGNS:
            if sign in text:
                problems.append("%s still carries %r: the probe's op grammar is the interface layer's own"
                                " dialect (the session library knows nothing about how a window is driven)"
                                % (rel, sign))
    carriers = [rel for rel, text in sorted(sources.items())
                if any(sign in text for sign in DIALECT_SIGNS)]
    if not carriers:
        problems.append("none of the dialect's three signs is anywhere in src: the scan surface moved, or"
                        " the grammar was deleted")
    for rel in carriers:
        if not rel.startswith(DIALECT_HOME_PREFIX):
            problems.append("%s carries the probe's op grammar: it belongs to the interface layer, not to"
                            " the session library" % rel)
    marks = [rel for rel, text in sorted(sources.items()) if GRAMMAR_TEXT_MARK in text]
    if len(marks) != 1:
        problems.append("the grammar text is spelled out in %d file(s) (%r): the help section and the"
                        " refusal tail would drift into two" % (len(marks), marks))
        return problems
    for sign in DIALECT_IMPLEMENTATION:
        if sign not in sources[marks[0]]:
            problems.append("%s carries the grammar text but not %r: the parser and the rendered grammar"
                            " have to live in one file" % (marks[0], sign))
    return problems


class TheWindowPathsTest(unittest.TestCase):
    """界面层里直调会话的那些调用点，一张具名白名单。"""

    @classmethod
    def setUpClass(cls):
        cls.sources = read_sources()
        cls.observed = direct_session_calls(cls.sources)
        print("[T146] direct session calls in src/gui: %d place(s) %r"
              % (sum(len(hits) for hits in cls.observed.values()),
                 category_census(cls.observed)))

    def test_the_scan_surface_is_not_empty(self):
        #   先证明这条判据真的读到了东西（否则下面那句"一处不多"是空转的）。
        self.assertGreaterEqual(len(self.sources), 40,
                                "only %d gui sources were read: the scan surface moved" % len(self.sources))
        places = sum(len(hits) for hits in self.observed.values())
        self.assertGreaterEqual(places, 10,
                                "only %d direct session call(s) were found: the receiver pattern no longer"
                                " matches, and this criterion would be green on anything" % places)

    def test_the_session_actions_of_the_declaration_table_are_in_range(self):
        #   名字面里真的带着那张表的那十八行（这条不自己抄一份动作名单）。
        actions = session_action_names()
        self.assertGreaterEqual(len(actions), 18,
                                "only %d session action(s) were read out of the declaration table" % len(actions))
        for name in ("set_frame", "select_bone", "save_project", "open_model", "keypose"):
            self.assertIn(name, candidate_names(), "%r is not in the name surface" % name)

    def test_every_direct_call_is_in_the_named_whitelist(self):
        problems = whitelist_problems(self.observed)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_not_one_retired_direct_call_is_back(self):
        #   票 08：相机那四处与面板那三处从直调搬到了算子面（move_camera / toggle_panel）—— 它们不许
        #   回来，而"不许回来"这件事实由下面那个判定函数说（空表也要红：那时它什么都没判）。
        problems = retired_problems(self.observed)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_retired_direct_call_left_behind_is_red_and_names_that_place(self):
        """反证（票 08 的核心）：把一处直调留回来 ⇒ 判据必须红并点名那一处与接手的算子。"""
        self.assertEqual(retired_problems(self.observed), [], "the control group is red to begin with")
        self.assertEqual(whitelist_problems(self.observed), [], "the control group is red to begin with")
        victim = "src/gui/shell.cpp"
        doctored = dict(self.sources)
        doctored[victim] = doctored[victim] + (
            "\nvoid injected_retired_direct_call(AppSession& session_) {\n"
            "    session_.orbit_view(40.0f, -20.0f);\n"
            "}\n")
        observed = direct_session_calls(doctored)
        #   出口一：那张白名单（它不在里面 ⇒ 点名文件 + 行 + 那个调用）。
        problems = whitelist_problems(observed)
        named = "\n".join(problems)
        self.assertTrue(problems, "a retired direct session_.orbit_view call is still green")
        self.assertIn(victim, named, named)
        self.assertIn("orbit_view", named, named)
        self.assertIn("NOT in the whitelist", named, named)
        #   出口二：退役那张表（它点名接手的是哪条算子 —— 读的人不必自己去认）。
        replaced = retired_problems(observed)
        named = "\n".join(replaced)
        self.assertTrue(replaced, "a retired direct call left behind went green on the retired list too")
        self.assertIn(victim, named, named)
        self.assertIn("orbit_view", named, named)
        self.assertIn("move_camera", named, named)

    def test_an_empty_retired_list_is_red(self):
        self.assertTrue(retired_problems(self.observed, {}),
                        "an empty retired list went green: then it judged nothing")

    def test_the_whitelist_is_worth_something(self):
        #   空表 / 空扫面都是红（那时它什么都没判）。
        self.assertTrue(whitelist_problems({}, {}), "an empty whitelist went green")
        self.assertTrue(whitelist_problems({}, WHITELIST), "an empty census over a full whitelist went green")
        self.assertTrue(whitelist_problems(self.observed, {}), "the real census against an empty whitelist went green")

    def test_a_new_direct_call_is_red_and_names_that_place(self):
        """反证：在界面层随便加一处 session_.set_frame(…) ⇒ 红，并点名文件 + 行 + 那个调用。"""
        self.assertEqual(whitelist_problems(self.observed), [], "the control group is red to begin with")
        victim = "src/gui/shell.cpp"
        doctored = dict(self.sources)
        doctored[victim] = doctored[victim] + (
            "\nvoid injected_direct_call(AppSession& session_) {\n"
            "    session_.set_frame(3);\n"
            "}\n")
        problems = whitelist_problems(direct_session_calls(doctored))
        self.assertTrue(problems, "a direct session_.set_frame(3) in the interface layer is still green")
        named = "\n".join(problems)
        self.assertIn(victim, named, named)
        self.assertIn("set_frame", named, named)
        self.assertIn("NOT in the whitelist", named, named)

    def test_a_stale_whitelist_entry_is_red(self):
        """反证（另一个方向）：表里点一条代码里已经没有的调用 ⇒ 红（陈旧的白名单等于空白通行证）。"""
        stale = dict(WHITELIST)
        stale[("src/gui/shell.cpp", "redo")] = (1, HOST_FACE, "an entry nobody implements any more")
        problems = whitelist_problems(self.observed, stale)
        self.assertTrue(problems, "a whitelist entry with no call behind it is still green")
        self.assertIn("redo", "\n".join(problems), "\n".join(problems))

    def test_a_count_that_drifted_is_red(self):
        """反证（第三条）：同一份文件里同一个名字多一处 ⇒ 计数对不上就红（不是只看名字在不在）。"""
        victim = "src/gui/shell.cpp"
        doctored = dict(self.sources)
        doctored[victim] = doctored[victim].replace(
            "last_outcome_ = session_.navigate_view(event, std::string(\"mmdm_viewport\"));",
            "last_outcome_ = session_.navigate_view(event, std::string(\"mmdm_viewport\"));"
            " session_.navigate_view(event);")
        problems = whitelist_problems(direct_session_calls(doctored))
        self.assertTrue(problems, "a second navigate_view() call in the same file is still green")
        self.assertIn("the whitelist says 1 direct call(s) of navigate_view", "\n".join(problems))


class TheDialectLivesInTheInterfaceLayerTest(unittest.TestCase):
    """窗口探针那条 op 串的方言：旧的家里没有它，新的家里三样都在一处。"""

    @classmethod
    def setUpClass(cls):
        cls.sources = src_sources()
        cls.homes = [rel for rel, text in sorted(cls.sources.items())
                     if GRAMMAR_TEXT_MARK in text]
        print("[T146] the dialect's home: %r (of %d sources)" % (cls.homes, len(cls.sources)))

    def test_the_session_library_has_not_one_byte_of_it(self):
        problems = dialect_problems(self.sources)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_new_home_is_the_interface_layer(self):
        self.assertEqual(len(self.homes), 1, "the dialect has %d homes: %r" % (len(self.homes), self.homes))
        self.assertTrue(self.homes[0].startswith(DIALECT_HOME_PREFIX),
                        "the dialect lives in %r: it belongs to the interface layer" % self.homes[0])

    def test_the_old_home_is_red_and_named(self):
        """反证（方向一）：把三样搬回会话库 ⇒ 红，并点名那一份文件。"""
        self.assertEqual(dialect_problems(self.sources), [], "the control group is red to begin with")
        victim = "src/session/app_session.cpp"
        doctored = dict(self.sources)
        home = self.homes[0]
        moved_out = doctored[home]
        for sign in DIALECT_SIGNS:
            moved_out = moved_out.replace(sign, "/* moved out */ static int not_the_dialect_any_more;")
        doctored[home] = moved_out
        doctored[victim] = doctored[victim] + "\n" + "\n".join(DIALECT_SIGNS) + "\n"
        problems = dialect_problems(doctored)
        self.assertTrue(problems, "the dialect moved back into the session library is still green")
        self.assertIn(victim, "\n".join(problems), "\n".join(problems))

    def test_the_new_home_is_green_in_both_directions(self):
        """反证（方向二）：把**同一份**文件换一个位置（假装它在会话库里）⇒ 判定必须翻面。"""
        home = self.homes[0]
        alone = {home: self.sources[home]}
        self.assertEqual(dialect_problems(alone), [],
                         "the file that really carries the dialect is red on its own")
        renamed = {"src/session/" + os.path.basename(home): self.sources[home]}
        problems = dialect_problems(renamed)
        self.assertTrue(problems, "the very same file under src/session/ is still green")
        self.assertIn("src/session/", "\n".join(problems), "\n".join(problems))

    def test_splitting_the_parser_away_from_the_text_is_red(self):
        """反证（第三条）：语法文本留下、解析搬到另一份 ⇒ 红（解析与渲染一处那条）。"""
        home = self.homes[0]
        doctored = dict(self.sources)
        doctored[home] = self.sources[home].replace("bool parse_window_op(", "bool parse_window_op_elsewhere(", 1)
        doctored["src/gui/elsewhere.cpp"] = "bool parse_window_op(const std::string& t) { return true; }\n"
        problems = dialect_problems(doctored)
        self.assertTrue(problems, "the parser split away from the grammar text is still green")
        self.assertIn("have to live in one file", "\n".join(problems), "\n".join(problems))

    def test_an_empty_scan_is_red(self):
        self.assertTrue(dialect_problems({}), "an empty scan went green: then it judged nothing")


if __name__ == "__main__":
    unittest.main(verbosity=2)
