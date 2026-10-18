#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话操作在会话库之外不可见（票 07）：公共面上一个都不剩，而这句话由**编译器**作证。

判的是三件事，三件都不判措辞：

一、**集合**。会话操作那一族 = 声明表（session/session_decls.h）里 kind=Action 的每一行 —— 名字从
    tests/test_124 的 parse_rows 读出来，这里不另抄一份名单。它们在 AppSession 的**公共面**上一个都不许
    剩，而且必须落在**私有那一面**上（"不在公共面"不许靠"这个方法被删掉了"成立）。红的时候点名那个方法。

二、**见证（负）**。库外的一个翻译单元（tests/witness_outside_calls_a_session_action.cpp，用会话库自己
    那一条编译命令编，只去掉 MMDM_SESSION_LIBRARY —— 于是它与 src/gui 里任何一份翻译单元一样）调一条
    会话操作**必须编不过**，而且诊断要点出"它不是公共的"（private）与那个方法的名字。反证（本票的核心）：
    把那一行声明在**影子头**里挪回公共那一边 ⇒ 同一个见证**编得过**，判定必须红并点名它。

三、**见证（正）**。库外的翻译单元够得到的**每一类**（票面第二条：构造 / 只读快照与读数 / 借条 / 问人 /
    记账 / 视图状态 / 手势解释器 / 只读地拿到活时间轴与手柄）各点一次，那一份必须编得过 —— 否则"库外
    编不过"可以靠"什么都编不过"成立，那一半读数就什么都不判。反证（票面第三条）：把**读面**的一条
    （state）在影子头里藏到私有那一边 ⇒ 同一份见证**编不过**。这一条证明"还剩什么"这份名单是准的，
    不是随手写的。

射程（这一条判到哪儿为止）：

* 它判的是**会话库之外**：src/session 以外的每一份源文件（凡是要调那些方法的，都得编得过 / 编不过）加
  这两份见证翻译单元。库里的调用点不在射程里 —— 那一侧由声明表那一行说（"只有那一行的实现调它"）；
* 它**不判**「界面层有没有私有能力」—— 那是能力清单那条判据（票 09）与 tests/test_146 的白名单；
* 它**不判** include 根是否收窄（spec 的 Out of Scope 第 6 条），也不判那十八行还在不在声明表里
  （那是 tests/test_124 / test_145）；
* 它不判"这十八行各做什么"（那是行为面那一族）。它判的是**够不够得到**。

成对交付（docs/agents/test-disciplines.md §1）：每条正控（真树 ⇒ 绿）旁边都有一条把坏东西喂进同一个判定
函数的反证，两条见证臂的反证都由**编译器**当场跑（影子头），不是散文。空集也是红：声明表读不出任何动作、
或者公共面读成空的，那时这条什么都没判，而不是"没问题"。
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import cmake_driver  # noqa: E402 —— 工具链解析的唯一实现
import tmp_root  # noqa: E402 —— 本模块的临时落点（build/test-tmp/，只有这一处实现）
# 剥注释那件事只有一处实现（test_82 那份界面层文本扫描器）：一行注释里写着一个方法名，不等于那里声明了它。
from test_82_i18n_catalog import strip_comments  # noqa: E402
# 声明表"这一行属于哪一类"那一列的唯一读法（test_124 的 parse_rows）：本模块不自己读那份源码。
from test_124_session_actions_are_operators import parse_rows  # noqa: E402
# "用会话库自己那一条编译命令编一份见证"（含 vcvars 那一份环境）的唯一实现：t144 那一套。
import test_144_the_internal_headers_are_guarded as guarded  # noqa: E402

#: 会话对象那份公共头（判"公共面"读的是它；影子头也是它的一份副本）。
HEADER = os.path.join(ROOT, "src", "session", "app_session.h")
#: 库外调一条会话操作的那一份见证（必须编不过）。
WITNESS_ACTION = os.path.join(HERE, "witness_outside_calls_a_session_action.cpp")
#: 那一份见证调的是哪一条会话操作（诊断必须点出这个名字）。
WITNESSED_ACTION = "set_frame"
#: 声明表里"这一行属于哪一类"那一格的值：会话操作就是这一类的每一行。
FAMILY_KIND = "Action"
#: 那份诊断必须说出的事实：那个成员**不是公共的**。判据只要求这一个词出现（MSVC 的 "cannot access
#: private member" / clang 的 "is a private member of" / gcc 的 "is private within this context" 都带着
#: 它），不判整句措辞 —— 换一种写法照样绿，只要它还说得出"私有"。
ACCESS_FACT = "private"
#: 本模块的临时落点（影子头、当场生成的那一份见证都在这里）。
TMP = tmp_root.tmp_dir("t148-session-actions-are-private")

#: 票面第二条那张"外部仍够得到、且**只剩**这些"的名单：每一类下面是库外代码会写的那几句。
#: 它们由本模块当场写成一份见证翻译单元去编（编得过 = 这一格真的还在公共面上）。
ALLOWED_FACE = (
    ("construction", (
        "mmdm::gui::AppSession made{mmdm::gui::HostFacts{}};",
        "session_.set_profile(\"witness\");",
        "session_.set_viewport_size(1280, 800);",
        "session_.the_host_starts_the_session_in(\"export\");",
        "session_.use_the_host(nullptr, \"witness\");",
    )),
    ("readings", (
        "session_.state();",
        "session_.state_text();",
        "session_.physics();",
        "session_.selected_pose();",
        "session_.view_camera();",
        "session_.evidence();",
        "session_.appearance();",
        "session_.has_session();",
        "session_.views();",
        "session_.preview_cell();",
        "session_.profile_choice();",
        "session_.export_in_progress();",
        "session_.session_account();",
        "session_.front_end_record();",
        "session_.last_write_back();",
        "session_.carried_evidence();",
        "session_.project_path();",
        "session_.last_error();",
    )),
    ("borrow", (
        "session_.borrow_interaction_context(\"witness\", nullptr);",
    )),
    ("ask", (
        "session_.ask_the_user_for_a_path(mmdm::gui::FileDialogKind::OpenModel);",
    )),
    ("bookkeeping", (
        "session_.note_refusal(\"witness\", \"witness\", \"witness\");",
        "session_.note_console(\"print(1)\", \"ok\", true);",
        "session_.note_viewport_ledger(0, \"\", \"\", 0, 0, \"offscreen\");",
        "session_.note_viewport_assembly();",
        "session_.note_bone_pixel(0);",
        "session_.note_help_usage();",
        "session_.note_help_about();",
        "session_.note_quit(true, \"witness\");",
        "session_.note_playback(0, 0, 0, 0);",
    )),
    ("view-state", (
        "session_.orbit_view(1.0f, 2.0f);",
        "session_.pan_view(1.0f, 2.0f);",
        "session_.zoom_view(1);",
        "session_.align_view();",
        "mmdm::gui::ViewNavigationEvent navigation;",
        "session_.navigate_view(navigation);",
        "session_.toggle_view(\"panels\");",
    )),
    ("gesture", (
        "mmdm::gui::GizmoOp op;",
        "session_.mouse_op(op);",
    )),
    ("live objects", (
        "session_.timeline_session();",
        "session_.gizmo();",
    )),
)

#: 整个模块共用的一份现场（会话库那一条编译命令 + 装出来的编译器环境），只建一次。
WORLD = {}


def fold(text, limit=500):
    """一行摘要：判词里贴多行输出会被盖住，判据判了什么就看不见了。"""
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


# ============================ 一、公共面（集合判据读的那一面） ============================

#: 那个类从哪一行开始（这一份头只声明这一个类）。
CLASS_HEAD = re.compile(r"^\s*class\s+AppSession\b")
#: 类体里那三种访问说明符（类体这一层的才算；嵌套结构里的不算）。
ACCESS_LINE = re.compile(r"^(public|private|protected)\s*:\s*$")
#: 一句声明里的名字：一行的开头到那个名字，后面紧跟一个左括号（前面一个字符不是标识符的一部分，
#: 于是 mmdm::gui::x( 那一类带限定名的写法不在这里）。
DECLARATION = re.compile(r"(?<![A-Za-z0-9_])([a-z_][a-z0-9_]*)\s*\(")


def header_text():
    with open(HEADER, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def class_faces(text):
    """app_session.h -> ({公共面: 名字->行号}, {私有面: 名字->行号}, [问题])。

    只认**类体这一层**的声明：嵌套结构（AppViewport 那一类）自己的 public / private 不是这个类的，
    所以访问说明符与花括号都按深度算。注释先剥掉 —— 一行注释里写着一个名字不算声明。
    """
    public = {}
    private = {}
    problems = []
    depth = 0
    section = None
    started = False
    opening = 0
    for number, line in enumerate(strip_comments(text).splitlines(), 1):
        if not started:
            if CLASS_HEAD.match(line):
                started = True
                opening = number
                depth = line.count("{") - line.count("}")
            continue
        if depth == 1:
            match = ACCESS_LINE.match(line.strip())
            if match:
                section = match.group(1)
                continue
            if section in ("public", "private"):
                target = public if section == "public" else private
                for declaration in DECLARATION.finditer(line):
                    target.setdefault(declaration.group(1), number)
        depth += line.count("{") - line.count("}")
        if depth <= 0:
            return public, private, problems
    problems.append("the body of class AppSession never closes in %s (it starts at line %d): this criterion"
                    " cannot tell which side of it a name is declared on" % (HEADER, opening))
    return public, private, problems


def session_action_names(rows=None):
    """声明表里 kind=Action 的那几个名字（那份表的唯一读法：test_124 的 parse_rows）。"""
    rows = parse_rows() if rows is None else rows
    return {row["name"] for row in rows if row["kind"] == FAMILY_KIND}


def allowed_names():
    """票面第二条那张名单里的名字（从 ALLOWED_FACE 那一份读出，不另抄）。"""
    names = []
    for _category, calls in ALLOWED_FACE:
        for call in calls:
            match = re.search(r"\.([a-z_][a-z0-9_]*)\s*\(", call)
            if match:
                names.append(match.group(1))
    return names


def face_problems(public, private, family, problems=None):
    """会话操作那一族：公共面一个都不剩、私有面一个都不少。-> [问题]（空 = 一致）。

    * **空集与空面是红**：声明表读不出动作、或者公共面 / 私有面一个名字都没读到时，这一条什么都没判；
    * **family 与公共面不相交**：红时点名那个方法（本票第一条）；
    * **family 全在私有面上**：它们还在这个类里，只是不在公共那一侧（"不在公共面"不许靠删掉它成立）。
    """
    problems = list(problems or [])
    if not family:
        problems.append("the declaration table yielded not one %s row: 'no session action is on the public face'"
                        " would be true of an empty family (this criterion judges nothing)" % FAMILY_KIND)
    if not public:
        problems.append("AppSession's public face was read as empty: 'not one session action is on it' is then"
                        " true of nothing at all (the reader moved, or the class body changed shape)")
    if not private:
        problems.append("AppSession's private side was read as empty: 'they are still declared, just not out here'"
                        " cannot be judged against nothing")
    for name in sorted(family):
        if name in public:
            problems.append("%s is on AppSession's public face (line %d of src/session/app_session.h): it is a"
                            " session action, so a translation unit outside the session library must not be able"
                            " to call it - the window, the ports and the scripts reach it through its operator"
                            % (name, public[name]))
        elif name not in private:
            problems.append("%s is neither on the public face nor on the private side of AppSession: it left the"
                            " class, so 'it is not public' is true of a method nobody has" % name)
    return problems


def allowed_face_problems(public, problems=None):
    """票面第二条那张名单：每一条都还得在公共面上。-> [问题]（空 = 一致）。"""
    problems = list(problems or [])
    if not public:
        problems.append("AppSession's public face was read as empty: the allowed face below is judged against"
                        " nothing")
        return problems
    for name in allowed_names():
        if name not in public:
            problems.append("%s is not on AppSession's public face any more: the host face lost one of its names"
                            " - what outside code may still call is exactly this list" % name)
    return problems


def declaration_lines(text, name):
    """正文里那个名字的声明行（一行里出现 name(、并以分号收尾）-> [那一行]。

    带不带尾随的 const / 默认参数都认：判的是"那句声明占一整行"这件事，不是它的形状。
    """
    pattern = re.compile(r"^[ \t]+[^\n]*\b%s\s*\([^\n]*;[ \t]*$" % re.escape(name), re.M)
    return [match.group(0) for match in pattern.finditer(text)]


def _the_one_declaration(name):
    lines = declaration_lines(header_text(), name)
    if len(lines) != 1:
        raise AssertionError("the declaration of %r is not exactly one line in %s (%d found): this counter-proof"
                             " has no reading" % (name, HEADER, len(lines)))
    return lines[0]


def became_public(name):
    """反证：把私有面里那一行声明挪回公共那一边（门要是开着，库外那一句就该编得过）。"""
    line = _the_one_declaration(name)

    def patch(text):
        return text.replace(line, "public:\n" + line + "\nprivate:", 1)

    return patch


def became_private(name):
    """反证（票面第三条）：把公共面里那一行声明藏到私有那一边（读面少一格，库外那份见证就该编不过）。"""
    line = _the_one_declaration(name)

    def patch(text):
        return text.replace(line, "private:\n" + line + "\npublic:", 1)

    return patch


# ============================ 二、两臂见证（编译器说） ============================


def shadow_header(name, patch):
    """app_session.h 的一份**副本**（照 patch 改一处），落在 <TMP>/<name>/session/ 下 -> 那个 include 根。

    只放这一份头：它 include 的别的 session/*.h 仍然解析到树里那几份（编译器替我们看着），于是这一臂
    动的只有"那一行声明在哪一边"这件事。
    """
    text = header_text()
    patched = patch(text)
    if patched == text:
        raise AssertionError("the shadow copy of %s was not patched: this counter-proof would have no reading"
                             % HEADER)
    root = os.path.join(TMP, name)
    os.makedirs(os.path.join(root, "session"), exist_ok=True)
    path = os.path.join(root, "session", "app_session.h")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(patched)
    return root


def host_face_unit(directory):
    """当场写一份"库外的翻译单元用宿主面"的见证 -> 路径（它不属于产品，落在 build/test-tmp 里）。

    票面第二条那八类各点一次：编得过就是"这些还在公共面上"的读数，编不过就是"某一条不再够得到"的读数。
    """
    os.makedirs(directory, exist_ok=True)
    lines = ["//   generated by tests/test_148_the_session_actions_are_the_library_private.py",
             "//   the outside translation unit that has to compile: one call per allowed category",
             '#include "session/app_session.h"', "",
             "void witness_outside_uses_the_host_face(mmdm::gui::AppSession& session_) {"]
    for category, calls in ALLOWED_FACE:
        lines.append("    //   " + category)
        for call in calls:
            lines.append("    " + call)
    lines.extend(["}", ""])
    path = os.path.join(directory, "unit_outside_host_face.cpp")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines))
    return path


def access_problems(result, name, extra=""):
    """库外那一次会话操作调用编过了吗 -> [问题]（空 = 编译器拒绝了它，而且理由说得出"它不是公共的"）。

    两个事实都要求：那个**方法的名字**，以及 ACCESS_FACT（"私有"）。只要求"编不过"是不够的 ——
    一个笔误（C2065）也会编不过，那样这条判据看不出门在不在。
    """
    if result.returncode == 0:
        return ["%s compiles in a translation unit outside the session library: nothing stops an outside"
                " translation unit from calling a session action%s" % (name, extra)]
    text = (result.stdout or "") + (result.stderr or "")
    lowered = text.lower()
    missing = [fact for fact in (name.lower(), ACCESS_FACT) if fact not in lowered]
    if missing:
        return ["%s does not compile outside the session library, but that reading does not say %s: the"
                " diagnostic has to name the method and say it is not public%s (got: %s)"
                % (name, " and ".join(repr(fact) for fact in missing), extra, fold(text))]
    return []


def acceptance_problems(result, what, extra=""):
    """那一份见证**编得过**吗 -> [问题]（空 = 编过了）。"""
    if result.returncode == 0:
        return []
    return ["%s does not compile outside the session library: the host face is what an outside translation unit"
            " may still call, so this reading has to be green%s (got: %s)"
            % (what, extra, fold((result.stderr or "") + (result.stdout or "")))]


class CompletedReading(object):
    """一次编译器读数的最小形状：只给判定函数喂坏输入用（那几个反证不起编译器）。"""

    __slots__ = ("returncode", "stdout", "stderr")

    def __init__(self, returncode, stdout, stderr):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def world():
    """本模块共用的一份现场（只建一次）：会话库自己那一条编译命令 + 编译器环境。"""
    if WORLD:
        return WORLD
    if not os.path.isfile(guarded.COMPILE_COMMANDS):
        raise AssertionError("there is no %s: the compile command is the evidence and this machine has none"
                             " (run mise run build first - that is not a skip, it is a missing criterion)"
                             % guarded.COMPILE_COMMANDS)
    try:
        toolchain = cmake_driver.toolchain()
    except cmake_driver.ToolchainMissing as exc:
        raise AssertionError("the compiler environment could not be resolved (%s: %s): the witnesses have to be"
                             " compiled by the toolchain that builds the library (run mise run build first)"
                             % (exc.label, exc.path))
    entries = guarded.compilations(guarded.COMPILE_COMMANDS)
    session = sorted((entry for entry in entries if guarded.is_under(entry["file"], guarded.SESSION_SRC)),
                     key=lambda entry: entry["file"].lower())
    if not session:
        raise AssertionError("not a single session-library translation unit is in %s: there is no compile command"
                             " to hand the witnesses" % guarded.COMPILE_COMMANDS)
    objects = os.path.join(TMP, "objects")
    os.makedirs(objects, exist_ok=True)
    WORLD.update({"compile": guarded.LibraryCompile(session[0], objects,
                                                    guarded.compiler_environment(toolchain))})
    return WORLD


# ============================ 三、公共面上一个都不剩（集合判据） ============================


class TheSessionActionsAreOffThePublicFaceTest(unittest.TestCase):
    """AppSession 的公共面：那一族一个都不剩，而且它们还在（私有那一侧）。"""

    @classmethod
    def setUpClass(cls):
        cls.text = header_text()
        cls.public, cls.private, cls.shape = class_faces(cls.text)
        cls.family = session_action_names()
        print("[T148] the public face: %d name(s); the private side: %d name(s); the session actions read out of"
              " the declaration table: %d" % (len(cls.public), len(cls.private), len(cls.family)))

    def test_00_the_family_is_read_out_of_the_declaration_table(self):
        """空集必须红：声明表里一条 Action 都没读到时，下面那些循环什么都没判。"""
        self.assertEqual(self.shape, [], "\n".join(self.shape))
        self.assertGreaterEqual(len(self.family), 18,
                                "only %d %s row(s) were read out of the declaration table: 'not one session"
                                " action is on the public face' would then be true of almost nothing"
                                % (len(self.family), FAMILY_KIND))
        for name in ("set_frame", "select_bone", "save_project", "pick", "set_preview"):
            self.assertIn(name, self.family, "%r is not in the family read out of the table" % name)

    def test_01_not_one_session_action_is_on_the_public_face(self):
        problems = face_problems(self.public, self.private, self.family, self.shape)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_02_every_session_action_is_still_declared_on_the_private_side(self):
        #   "不在公共面"还有一条捷径：把那个方法删掉。那一半由这里判（它必须还在这类里，只是不在外面）。
        problems = [problem for problem in face_problems(self.public, self.private, self.family, self.shape)
                    if "left the class" in problem]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_host_face_is_still_on_the_public_face(self):
        """正控：票面第二条那张名单（八类）每一条都还在公共面上。

        它是上面那条读数的另一头：一份读成空的公共面会让"一个都不剩"空转成绿。
        """
        problems = allowed_face_problems(self.public, self.shape)
        self.assertEqual(problems, [], "\n".join(problems))
        categories = [category for category, _calls in ALLOWED_FACE]
        self.assertGreaterEqual(len(categories), 8,
                                "the allowed face has only %d category(ies): it is a sample, not the list of"
                                " what is left" % len(categories))
        self.assertGreaterEqual(len(allowed_names()), 30,
                                "the allowed face table reads only %d name(s): it would be a sample, not the list"
                                % len(allowed_names()))

    def test_04_a_session_action_moved_back_to_the_public_face_is_red_and_named(self):
        """反证：同一份判定函数喂一份"set_frame 又回到公共那一边"的头 ⇒ 红并点名 set_frame。"""
        self.assertEqual(face_problems(self.public, self.private, self.family, self.shape), [],
                         "the control group is red to begin with")
        public, private, shape = class_faces(became_public("set_frame")(self.text))
        problems = face_problems(public, private, self.family, shape)
        self.assertTrue(problems, "a public set_frame reads as 'the session actions are private': this criterion"
                                  " cannot see the door open")
        self.assertIn("set_frame is on AppSession's public face", "\n".join(problems), "\n".join(problems))

    def test_05_a_reading_hidden_on_the_private_side_is_red_and_named(self):
        """反证（票面第三条，纯函数那一臂）：把 state 藏起来 ⇒ "还剩什么"那张名单必须红并点名 state。"""
        self.assertEqual(allowed_face_problems(self.public, self.shape), [],
                         "the control group is red to begin with")
        public, _private, shape = class_faces(became_private("state")(self.text))
        problems = allowed_face_problems(public, shape)
        self.assertTrue(problems, "a private state() reads as 'the readings are still reachable': this criterion"
                                  " cannot see a method that left the host face")
        self.assertIn("state is not on AppSession's public face", "\n".join(problems), "\n".join(problems))

    def test_06_empty_faces_and_an_empty_family_are_red(self):
        """空集必须红：三种空都喂一遍（那时这一条什么都没判，而不是"没问题"）。"""
        self.assertTrue(face_problems(self.public, self.private, set(), self.shape), "an empty family went green")
        self.assertTrue(face_problems({}, self.private, self.family, self.shape),
                        "an empty public face went green")
        self.assertTrue(face_problems(self.public, {}, self.family, self.shape),
                        "an empty private side went green")
        self.assertTrue(allowed_face_problems({}, []), "an empty public face went green on the allowed list")
        #   另一头：一段根本没有 class AppSession 的正文必须被说成"读不到这个类"，不许读成"公共面上没有名字"。
        _public, _private, shape = class_faces("int not_the_class() { return 0; }\n")
        self.assertTrue(shape, "a text without class AppSession reads as a clean face")


# ============================ 四、编译器作证（两臂都真跑） ============================


class TheCompilerTestifiesTest(unittest.TestCase):
    """库外的一份翻译单元：调一条会话操作编不过，调每一类允许的面编得过（反证两臂都真跑）。"""

    @classmethod
    def setUpClass(cls):
        cls.compile = world()["compile"]
        cls.unit = host_face_unit(os.path.join(TMP, "units"))

    def test_01_an_outside_call_of_a_session_action_does_not_compile(self):
        """本票第一条：库外那一次会话操作调用必须编不过，且诊断点出它不是公共的。"""
        result = self.compile.run(WITNESS_ACTION, "outside-action", macro=False)
        problems = access_problems(result, WITNESSED_ACTION)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_02_the_host_face_compiles_for_an_outside_translation_unit(self):
        """正控：八类允许的面各点一次的那一份必须编得过（否则上面那一臂的绿什么都不判）。"""
        result = self.compile.run(self.unit, "outside-host-face", macro=False)
        problems = acceptance_problems(result, "the outside translation unit that calls the host face")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T148] the allowed face that compiles from outside: %s"
              % ", ".join("%s (%d)" % (category, len(calls)) for category, calls in ALLOWED_FACE))

    def test_03_a_public_session_action_compiles_and_that_judgement_turns_red(self):
        """反证（本票的核心）：把 set_frame 挪回公共那一边 ⇒ 同一个见证**编得过**，判定红并点名它。"""
        control = self.compile.run(WITNESS_ACTION, "outside-action-again", macro=False)
        self.assertEqual(access_problems(control, WITNESSED_ACTION), [],
                         "the control arm is red: the real tree does not refuse that call")
        shadow = shadow_header("shadow-action-public", became_public(WITNESSED_ACTION))
        result = self.compile.run(WITNESS_ACTION, "outside-action-public", macro=False, include_first=shadow)
        self.assertEqual(result.returncode, 0,
                         "the witness still does not compile with %s on the public side of a shadow copy of"
                         " app_session.h (%s): this counter-proof did not reach the door, so it says nothing (%s)"
                         % (WITNESSED_ACTION, shadow, fold((result.stderr or "") + (result.stdout or ""))))
        problems = access_problems(result, WITNESSED_ACTION,
                                   extra=" (fed the shadow copy where it is public: %s)" % shadow)
        self.assertTrue(problems, "with that declaration public again the call compiles just as well and the"
                                  " judgement stays green: this criterion cannot see an open door")
        self.assertIn(WITNESSED_ACTION, "\n".join(problems), "\n".join(problems))

    def test_04_hiding_one_reading_stops_that_witness(self):
        """反证（票面第三条）：把 state 藏到私有那一边 ⇒ 同一份见证编不过（它真的点了读面那一格）。"""
        shadow = shadow_header("shadow-state-private", became_private("state"))
        result = self.compile.run(self.unit, "outside-host-face-state-private", macro=False, include_first=shadow)
        self.assertNotEqual(result.returncode, 0,
                            "the host-face witness still compiles with state() hidden on the private side of a"
                            " shadow copy of app_session.h (%s): that witness does not really walk the host face,"
                            " so the list of what is left would be a guess" % shadow)
        text = ((result.stdout or "") + (result.stderr or "")).lower()
        for fact in ("state", ACCESS_FACT):
            self.assertIn(fact, text, "that reading does not name %r, so it is not the reading this arm is about:"
                                      " %s" % (fact, fold(text)))
        #   对照臂：真的那一份头在同一条路上必须还是编得过 —— 上面那一臂的红只来自"那一行被藏起来了"。
        control = self.compile.run(self.unit, "outside-host-face-control", macro=False)
        self.assertEqual(control.returncode, 0,
                         "the real header does not compile that witness: this counter-proof cannot tell the shadow"
                         " from the real one (%s)" % fold((control.stderr or "") + (control.stdout or "")))

    def test_05_a_failure_that_names_no_private_member_is_red(self):
        """反证：一段**编不过**、但没点出"私有"的诊断不许读成"门在守"（同一个判定函数喂坏输入）。"""
        silent = CompletedReading(2, "", "witness(3): error C2065: 'x': undeclared identifier")
        problems = access_problems(silent, WITNESSED_ACTION)
        self.assertTrue(problems, "a typo reads as 'the door is shut': this criterion cannot tell a door from a typo")
        self.assertIn(WITNESSED_ACTION, "\n".join(problems), "\n".join(problems))
        self.assertIn(ACCESS_FACT, "\n".join(problems), "\n".join(problems))
        #   另一头：一份"编得过"的读数必须红。
        accepted = CompletedReading(0, "", "")
        problems = access_problems(accepted, WITNESSED_ACTION)
        self.assertTrue(problems, "a successful compile reads as 'the door is shut'")
        self.assertIn("compiles in a translation unit outside the session library", "\n".join(problems),
                      "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
