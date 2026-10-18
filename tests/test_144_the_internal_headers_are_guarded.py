#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话库的内部头：库外 include 它就编译不过，错误里说清只有会话库才能 include（票 08）。

判的是什么（票面三条，全由**编译器**说，不由源码里那句注释说）：

* **每一个内部头都是一扇门**：src/session 下每一个 *_internal.h，在一个**没有** MMDM_SESSION_LIBRARY
  的翻译单元里 include 它都必须编不过，而且那份诊断要点出是哪一层（会话库）才能 include。集合是
  **glob** 扫出来的，不是一张名单 —— 新加一份没带守卫的内部头会在这里红并**点名那一份**。
* **守卫没有把库自己挡在外面**：同一批头，带上 MMDM_SESSION_LIBRARY 必须编得过。另外**白名单**头
  （session/app_session.h）在**没有**那个宏时必须编得过 —— 否则"库外编不过"可以靠"什么都编不过"
  成立，那条读数就什么都不判。
* **那个宏只在会话库自己编译时定义**：compile_commands.json 里 src/session 的每一条编译命令都带它，
  其余的翻译单元一条都不带（PRIVATE 就没有第二条边）。宏一旦泄给别的 target，守卫对那个 target
  就等于不存在。

见证是一对真的翻译单元（tests/witness_whitelist_header.cpp 与 tests/witness_internal_header.cpp）：
它们**不进默认构建**（其中一份必须编不过），由这里当场调编译器，用**会话库自己那一条编译命令**
（同一套 include 路径与宏，只换源文件与产物落点）去编。要编十几份，所以 vcvars 整个模块只跑一次
（它一次就要十几秒，见 compiler_environment）—— 见证拿到的仍是工具链自己装出来的那一套环境。

成对交付（docs/agents/test-disciplines.md §1）—— 每条判据都有自己的反证，都真的跑过：

* 正控：白名单那一份编得过；内部头那一份不带宏编不过、带宏编得过；
* 反证（**影子头**，本票核心）：把守卫那一段从 app_session_internal.h 的副本里拿掉，让 include 路径
  先命中那份副本 ⇒ 内部头那一臂必须**变成编得过**，而**同一个判定函数**必须红并点名那一份头；
* 反证（**诊断**）：一段编不过但没点出那一层的诊断（比如一个笔误的 C2065）不许读成"守卫在守"；
* 反证（**宏的定义面**）：给一条库外的编译命令加上那个宏、或者把库里某一条上的它拿掉，都必须红点名；
* 空集必须红：glob 扫不到任何内部头时这一条红（那时它什么都没判，而不是"没问题"）。

射程（它判到哪儿为止）：

* 它**不判**「界面层有没有私有能力」—— 那是能力清单那条判据的事（票 09），与这扇门无关；
* 它**不判** include 根是否收窄（"公共头视图"那条欠账）：这里判的是**已经收口的口子**不再复发，
  不是主防线（主防线是票 07）；
* 它只判 src/session 这一层（别的模块自己的 *_internal.h 各归各的票）；也不判那四个头里的声明该不该
  在里头 —— 只判"库外拿不到"。

它不读任何钟、不设任何时间界（判据不读负载：等编译器返回就是了，那一次返回就是事件本身）。
"""
import glob
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import cmake_driver  # noqa: E402 —— 工具链解析与「跑在编译器环境里」的唯一实现
import tmp_root  # noqa: E402 —— 本模块的临时落点（build/test-tmp/，只有这一处实现）

BUILD_DIR = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
COMPILE_COMMANDS = os.path.join(BUILD_DIR, "compile_commands.json")
SRC = os.path.join(ROOT, "src")
SESSION_SRC = os.path.join(SRC, "session")
#: 那一对见证（都不进默认构建：其中一份必须编不过，由本模块当场调编译器）。
WITNESS_WHITELIST = os.path.join(HERE, "witness_whitelist_header.cpp")
WITNESS_INTERNAL = os.path.join(HERE, "witness_internal_header.cpp")
#: 守卫宏（唯一一处定义在 src/session/CMakeLists.txt 的 target_compile_definitions，PRIVATE）。
GUARD_MACRO = "MMDM_SESSION_LIBRARY"
#: 那份诊断必须说出的两个事实：**哪一层**（会话库）与**什么动作**（include 它）。判据只要求这两件事
#: 出现，不判整句措辞 —— 换一种写法照样绿，只要它还点得出"会话库"与"include"。
LAYER_FACT = "session library"
ACTION_FACT = "include"
#: 内部头在会话库那一层的名字形状（那一批的名字里就写着它是内部的）。
INTERNAL_SUFFIX = "_internal.h"
#: 本模块的临时落点（见证的目标文件、当场生成的那几份 TU、影子头都在这里）。
TMP = tmp_root.tmp_dir("t144-internal-header-guard")

#: 整个模块共用的一份现场（编译表 / 工具链 / 会话库那一条命令），只建一次。
WORLD = {}


def fold(text, limit=500):
    """一行摘要：判词里贴多行输出会被盖住，判据判了什么就看不见了。"""
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def split_command(line):
    """cmake 写下的那一条命令行 -> [token]（双引号成对；引号里的空格不切）。

    引号**留在 token 里**：判据只做整项替换与插入（源文件、产物、一个 include 目录），别的项一个字节
    都不动，于是重新拼起来的那一条命令与 cmake 写下的那一条语义相同（/DMMDM_VERSION=\"0.1.0\" 那一种
    带引号的项因此原样过）。
    """
    tokens = []
    current = []
    quoted = False
    started = False
    for character in line or "":
        if character == '"':
            quoted = not quoted
            current.append(character)
            started = True
            continue
        if character in " \t" and not quoted:
            if started:
                tokens.append("".join(current))
            current = []
            started = False
            continue
        current.append(character)
        started = True
    if started:
        tokens.append("".join(current))
    if quoted:
        raise AssertionError("this command line has an unbalanced double quote: %r" % line)
    return tokens


def compilations(path):
    """compile_commands.json -> [{"file", "directory", "tokens"}]（那条命令就是编译器收到的全部参数）。"""
    with open(path, encoding="utf-8", errors="replace") as handle:
        entries = json.load(handle)
    found = []
    for entry in entries:
        tokens = entry.get("arguments")
        if tokens is None:
            tokens = split_command(entry.get("command") or "")
        found.append({"file": str(entry.get("file", "")),
                      "directory": entry.get("directory") or BUILD_DIR,
                      "tokens": [str(token) for token in tokens]})
    return found


def is_under(path, directory):
    path = os.path.normcase(os.path.abspath(path))
    directory = os.path.normcase(os.path.abspath(directory))
    return path.startswith(directory + os.sep)


DEFINE_PREFIXES = ("/d", "-d")


def _define_name(token):
    """这一项要是"定义一个宏"，它就是那个宏的名字；不是就答空串。"""
    lowered = token.lower()
    for prefix in DEFINE_PREFIXES:
        if lowered.startswith(prefix):
            return lowered[len(prefix):].split("=", 1)[0]
    return ""


def carries_the_macro(tokens):
    """这一条编译命令行定义 MMDM_SESSION_LIBRARY 吗（MSVC 的 /D 与 clang 的 -D 都认）。"""
    wanted = GUARD_MACRO.lower()
    return any(_define_name(token) == wanted for token in tokens)


def without_the_macro(tokens):
    """同一条命令行，去掉定义那个宏的那一项（别的参数一个字节都不动）。"""
    wanted = GUARD_MACRO.lower()
    return [token for token in tokens if _define_name(token) != wanted]


def with_the_macro(tokens):
    """同一条命令行，保证它定义了那个宏（已经带着就原样）。"""
    if carries_the_macro(tokens):
        return list(tokens)
    return without_the_macro(tokens) + ["/D" + GUARD_MACRO]


def guard_problems(result, header, extra=""):
    """**没有宏**时这一份内部头编过吗？-> [问题]（空 = 编译器拒绝了它，而且理由点出了那一层）。

    header 是判词里点名的那个头（相对 src/ 的写法）。extra 是那一次读数的来处（影子头那一臂用它说清
    这一次编的是哪一份副本）。
    """
    if result.returncode == 0:
        return ["%s compiles in a translation unit that does not define %s: nothing stops an outside translation"
                " unit from including it%s" % (header, GUARD_MACRO, extra)]
    text = (result.stdout or "") + (result.stderr or "")
    lowered = text.lower()
    missing = [fact for fact in (LAYER_FACT, ACTION_FACT) if fact not in lowered]
    if missing:
        return ["%s does not compile without %s, but that reading does not say %s: the diagnostic has to name"
                " which layer may include it%s (got: %s)"
                % (header, GUARD_MACRO, " and ".join(repr(fact) for fact in missing), extra, fold(text))]
    return []


def acceptance_problems(result, header, extra=""):
    """**带上宏**时这一份头编得过吗？-> [问题]（空 = 守卫没有把会话库自己挡在外面）。"""
    if result.returncode == 0:
        return []
    return ["%s does not compile although %s is defined: the guard locks the session library out of its own"
            " header, and the library itself could not be built%s (got: %s)"
            % (header, GUARD_MACRO, extra,
               fold((result.stderr or "") + (result.stdout or "")))]


def macro_definition_problems(entries):
    """宏的定义面：会话库自己的每一条编译命令都带着它，别的翻译单元一条都不许带。-> [问题]

    entries = [(源文件, tokens)]。只判这一份表（不读别处）—— 反证因此是拿同一份表改一格再喂进来。
    """
    problems = []
    inside = [(source, tokens) for source, tokens in entries if is_under(source, SESSION_SRC)]
    outside = [(source, tokens) for source, tokens in entries if not is_under(source, SESSION_SRC)]
    if not inside:
        problems.append("not a single translation unit of the session library is in this table (%d entries"
                        " walked): 'whether /D%s is defined for the library itself' would be true of an empty"
                        " set" % (len(entries), GUARD_MACRO))
    for source, tokens in sorted(inside):
        if not carries_the_macro(tokens):
            problems.append("%s compiles without /D%s although it is a session-library translation unit: the"
                            " library's own headers would refuse it" % (source, GUARD_MACRO))
    for source, tokens in sorted(outside):
        if carries_the_macro(tokens):
            problems.append("%s compiles with /D%s although it is not a session-library translation unit: the"
                            " guard is open to whoever copies that flag" % (source, GUARD_MACRO))
    return problems


def without_the_guard(text):
    """把守卫那一段（点名那个宏的 #if 到它那一句 #endif）从一份头的正文里拿掉 -> (正文, 拿掉的行数)。

    只认这一种形状：形状变了就答 0 行，调用方据此说"这一臂没有读数"，不猜。
    """
    lines = text.splitlines(True)
    kept = []
    removed = 0
    index = 0
    while index < len(lines):
        stripped = lines[index].lstrip()
        if stripped.startswith("#") and "if" in stripped and GUARD_MACRO in stripped:
            start = index
            index += 1
            while index < len(lines) and not lines[index].lstrip().startswith("#endif"):
                index += 1
            if index >= len(lines):
                return text, 0
            removed += index - start + 1
            index += 1
            continue
        kept.append(lines[index])
        index += 1
    return "".join(kept), removed


def internal_headers():
    """src/session 下**每一个** *_internal.h（glob，不是名单）。"""
    return sorted(glob.glob(os.path.join(SESSION_SRC, "*" + INTERNAL_SUFFIX)))


def generated_unit(header, directory):
    """当场写一份"只 include 那一份头"的翻译单元 -> 路径（它不属于产品，落在 build/test-tmp 里）。"""
    name = os.path.basename(header).replace(".h", "") + ".cpp"
    path = os.path.join(directory, "unit_" + name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("//   generated by tests/test_144_the_internal_headers_are_guarded.py\n"
                     '#include "session/%s"\n\nvoid witness_%s() {}\n'
                     % (os.path.basename(header), name.replace(".", "_")))
    return path


def compiler_environment(toolchain):
    """编译器环境（vcvars 装出来的那一份）—— **整个模块只要一次**。

    为什么要这一格：这台机器上一次 vcvars 要十几秒，而本模块要编十几份见证；每一份都付一次的话，
    这个模块自己就成了一个几十秒的块。所以这里用**同一个实现**（cmake_driver 的 wrap：一行
    `call "<vcvars>" >nul & <命令>`）只问它一次"你装出来的环境是什么样"（让它在同一层里跑 `set`），
    之后每一份见证都拿着**这一份**环境直接起编译器 —— 于是见证拿到的仍是工具链自己装出来的
    INCLUDE / LIB / PATH，而不是一套手抄的路径。

    -> {变量名: 值}。取不到（vcvars 起不来 / 装完没有 INCLUDE）就红：那时每一份见证都不是在编译器
    环境里编的，这一整个模块的读数都会说话不老实。
    """
    if os.name != "nt":
        return dict(os.environ)
    proc = subprocess.run(toolchain.wrap(["set"]), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    printed = {}
    for line in (proc.stdout or "").splitlines():
        name, separator, value = line.partition("=")
        if not separator or not name.strip():
            continue
        #   Windows 的环境名不分大小写：同名不同写法的那一份留着最后见到的那个（别把两份交给系统）。
        printed[name.strip().upper()] = (name.strip(), value)
    environment = dict(printed.values())
    missing = [name for name in ("PATH", "INCLUDE", "LIB") if name not in printed]
    if proc.returncode != 0 or missing:
        raise AssertionError("the compiler environment could not be read (rc=%d, these are missing: %s):"
                             " every witness in this module has to be compiled in it, so there is nothing to"
                             " read without it (%s)" % (proc.returncode, missing or "nothing",
                                                        fold((proc.stderr or "") + (proc.stdout or ""))))
    return environment


class LibraryCompile(object):
    """会话库自己那一条编译命令，改造成"编这一份见证"的那一条。

    只动三处，别的参数一个字节都不改 —— 见证拿到的 include 路径与宏因此就是会话库自己的那一套：

      * 把源文件换成见证那一份；
      * 把产物（/Fo /Fd，或 -o / -MF）指到 build/test-tmp 里，别把车间的目标文件盖掉；
      * 按那一条臂要的：加 / 去 MMDM_SESSION_LIBRARY，或者把一条 include 目录插到最前面（影子头）。
    """

    def __init__(self, entry, workdir, environment):
        self.source = entry["file"]
        self.directory = entry["directory"]
        self.tokens = list(entry["tokens"])
        self.workdir = workdir
        self.environment = environment

    def _is_the_source(self, token):
        return os.path.normcase(os.path.abspath(token)) == os.path.normcase(os.path.abspath(self.source))

    def argv(self, source, name, macro=None, include_first=None):
        """-> 交给编译器的那一条命令。macro: None 原样 / True 带着它 / False 去掉它。"""
        object_path = os.path.join(self.workdir, name + ".obj")
        pdb_path = os.path.join(self.workdir, name + ".pdb")
        tokens = list(self.tokens)
        if macro is True:
            tokens = with_the_macro(tokens)
        elif macro is False:
            tokens = without_the_macro(tokens)
        retargeted = []
        named_the_source = False
        index = 0
        while index < len(tokens):
            token = tokens[index]
            lowered = token.lower()
            if self._is_the_source(token):
                retargeted.append(source)
                named_the_source = True
                index += 1
                continue
            if lowered.startswith("/fo"):
                retargeted.append("/Fo" + object_path)
                index += 1
                continue
            if lowered.startswith("/fd"):
                retargeted.append("/Fd" + pdb_path)
                index += 1
                continue
            if token in ("-o", "-MF") and index + 1 < len(tokens):
                retargeted.extend([token, object_path if token == "-o" else object_path + ".d"])
                index += 2
                continue
            retargeted.append(token)
            index += 1
        if not named_the_source:
            raise AssertionError("the session library's own compile command does not name its own source (%s):"
                                 " %s" % (self.source, " ".join(tokens)))
        if include_first:
            retargeted.insert(1, "-I" + include_first)
        return retargeted

    def run(self, source, name, **kwargs):
        """编一份见证 -> CompletedProcess（判据只看它的退出码与那份诊断）。

        起编译器用的是 compiler_environment() 装出来的那一份环境（vcvars 整个模块只跑一次），cwd 与会话库
        自己那一次编译相同 —— 于是这一份见证跑的确实是会话库那一条命令，只是换了一份源文件。
        """
        return subprocess.run(self.argv(source, name, **kwargs), cwd=self.directory, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", env=self.environment)


def world():
    """本模块共用的一份现场（只建一次）：编译表、工具链、会话库那一条命令。"""
    if WORLD:
        return WORLD
    if not os.path.isfile(COMPILE_COMMANDS):
        raise AssertionError("there is no %s: the compile command is the evidence and this machine has none"
                             " (run mise run build first - that is not a skip, it is a missing criterion)"
                             % COMPILE_COMMANDS)
    try:
        toolchain = cmake_driver.toolchain()
    except cmake_driver.ToolchainMissing as exc:
        raise AssertionError("the compiler environment could not be resolved (%s: %s): the witnesses have to be"
                             " compiled by the toolchain that builds the library (run mise run build first)"
                             % (exc.label, exc.path))
    entries = compilations(COMPILE_COMMANDS)
    session = sorted((entry for entry in entries if is_under(entry["file"], SESSION_SRC)),
                     key=lambda entry: entry["file"].lower())
    if not session:
        raise AssertionError("not a single session-library translation unit is in %s: there is no compile command"
                             " to hand the witnesses" % COMPILE_COMMANDS)
    command = session[0]
    if not carries_the_macro(command["tokens"]):
        raise AssertionError("the session library's own compile command does not define %s: %s"
                             % (GUARD_MACRO, " ".join(command["tokens"])))
    os.makedirs(TMP, exist_ok=True)
    WORLD.update({"entries": entries, "session": session,
                  "compile": LibraryCompile(command, TMP, compiler_environment(toolchain))})
    return WORLD


# ============================ 一对见证：白名单编得过 / 内部头编不过 / 带宏编得过 ============================


class TheWitnessPairTest(unittest.TestCase):
    """一对见证翻译单元，喂的是**会话库自己那一条编译命令**：两种宏取值、两种结局。"""

    @classmethod
    def setUpClass(cls):
        cls.compile = world()["compile"]

    def test_01_the_whitelist_header_compiles_for_an_outside_translation_unit(self):
        """正控：库外的翻译单元 include 会话库的公共头，**不带**那个宏也必须编得过。

        它同时是"库外编不过"那条读数的底下那一半：一个什么都编不过的编译环境会让那一条空转成绿。
        """
        result = self.compile.run(WITNESS_WHITELIST, "whitelist", macro=False)
        self.assertEqual(result.returncode, 0,
                         "a translation unit that includes session/app_session.h does not compile without %s:"
                         " the public header of the session library is closed to the outside (this reading has"
                         " to see a green compile, or 'the internal header does not compile' means nothing):"
                         " %s" % (GUARD_MACRO, fold((result.stderr or "") + (result.stdout or ""))))

    def test_02_the_internal_header_does_not_compile_for_an_outside_translation_unit(self):
        """正控（本票那一句）：内部头在没有宏的翻译单元里必须编不过，而且诊断点出只有会话库能 include。"""
        result = self.compile.run(WITNESS_INTERNAL, "internal-without-guard", macro=False)
        problems = guard_problems(result, "session/app_session_internal.h")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_internal_header_compiles_for_the_library_itself(self):
        """正控的另一半：会话库自己编译时那个宏是定义着的，内部头必须编得过（守卫没有把库挡在外面）。"""
        result = self.compile.run(WITNESS_INTERNAL, "internal-with-guard", macro=True)
        problems = acceptance_problems(result, "session/app_session_internal.h")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_04_a_failure_that_names_no_layer_is_red(self):
        """反证：一段**编不过**、但不是守卫说的诊断不许读成"守卫在守"（同一个判定函数喂坏输入）。

        没有这一臂，"编不过"这一个事实就够了 —— 一个笔误（C2065）也会被读成门前有人。
        """
        silent = subprocess.CompletedProcess(args=[], returncode=2, stdout="",
                                             stderr="witness_internal_header.cpp(3): error C2065: 'x':"
                                                    " undeclared identifier")
        problems = guard_problems(silent, "session/app_session_internal.h")
        self.assertTrue(problems, "a diagnostic that says nothing about the layer reads as a working guard:"
                                  " this criterion cannot tell a door from a typo")
        self.assertIn("session/app_session_internal.h", "\n".join(problems),
                      "it goes red without naming the header it judged: %s" % "\n".join(problems))
        self.assertIn(LAYER_FACT, "\n".join(problems),
                      "it goes red without naming the fact it missed (%r): %s" % (LAYER_FACT,
                                                                                 "\n".join(problems)))
        #   对照臂：同一份判定函数喂**真的**那一次读数必须是绿的 —— 否则上面那条红是仪器的性质。
        real = self.compile.run(WITNESS_INTERNAL, "internal-without-guard-again", macro=False)
        self.assertEqual(guard_problems(real, "session/app_session_internal.h"), [],
                         "the control arm is red: the real diagnostic does not pass the same reading")
        #   反证的另一半：一份**编得过**的读数必须红（守卫不在时的那一格）。
        accepted = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        problems = guard_problems(accepted, "session/app_session_internal.h")
        self.assertTrue(problems, "a successful compile reads as 'the guard is there': this criterion cannot"
                                  " see a missing guard")
        self.assertIn(GUARD_MACRO, "\n".join(problems), "\n".join(problems))


# ============================ 集合由 glob 说：每一个内部头都是一扇门 ============================


class EveryInternalHeaderIsAGuardedDoorTest(unittest.TestCase):
    """src/session 下每一个 *_internal.h：库外编不过（点名那一份），库里编得过。"""

    @classmethod
    def setUpClass(cls):
        cls.compile = world()["compile"]
        cls.headers = internal_headers()

    def test_00_the_set_is_not_empty(self):
        """空集必须红：一份内部头都扫不到时，下面那些循环什么都没判，而不是"没问题"。"""
        self.assertGreater(len(self.headers), 0,
                           "there is not one *%s under %s: this criterion would be green about an empty set"
                           " (it has nothing to judge)" % (INTERNAL_SUFFIX, SESSION_SRC))

    def test_01_every_internal_header_refuses_an_outside_translation_unit(self):
        for header in self.headers:
            name = "session/" + os.path.basename(header)
            with self.subTest(header=name):
                unit = generated_unit(header, TMP)
                result = self.compile.run(unit, "set-outside-" + os.path.basename(header), macro=False)
                problems = guard_problems(result, name)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_02_every_internal_header_still_compiles_for_the_library(self):
        for header in self.headers:
            name = "session/" + os.path.basename(header)
            with self.subTest(header=name):
                unit = generated_unit(header, TMP)
                result = self.compile.run(unit, "set-inside-" + os.path.basename(header), macro=True)
                problems = acceptance_problems(result, name)
                self.assertEqual(problems, [], "\n".join(problems))


# ============================ 反证：把守卫拿掉，那一臂必须变成编得过 ============================


class TheGuardIsWhatStopsItTest(unittest.TestCase):
    """反证（本票核心）：影子头 —— 守卫拿掉之后，内部头那一臂必须**编得过**，判据必须红并点名。"""

    def test_a_shadow_header_without_the_guard_is_open_and_the_judgement_is_red(self):
        compile = world()["compile"]
        header = "session/app_session" + INTERNAL_SUFFIX
        real = os.path.join(SESSION_SRC, "app_session" + INTERNAL_SUFFIX)
        with open(real, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        stripped, removed = without_the_guard(text)
        self.assertGreater(removed, 0,
                           "the guard could not be removed from %s (%s does not appear in an #if line): this"
                           " counter-proof would have no reading" % (real, GUARD_MACRO))
        shadow_root = os.path.join(TMP, "shadow")
        os.makedirs(os.path.join(shadow_root, "session"), exist_ok=True)
        shadow = os.path.join(shadow_root, "session", "app_session" + INTERNAL_SUFFIX)
        with open(shadow, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(stripped)
        #   同一个见证、同一条编译命令、同一个宏取值 —— 只有 include 路径先命中那份影子头。
        result = compile.run(WITNESS_INTERNAL, "shadow", macro=False, include_first=shadow_root)
        self.assertEqual(result.returncode, 0,
                         "the internal header still does not compile after its guard was removed (%d lines"
                         " taken out, the shadow copy is %s): this counter-proof did not reach the door, so it"
                         " says nothing about the guard (%s)"
                         % (removed, shadow, fold((result.stderr or "") + (result.stdout or ""))))
        problems = guard_problems(result, header, extra=" (fed the shadow copy without the guard: %s)" % shadow)
        self.assertTrue(problems, "with the guard gone the header compiles just as well and the judgement stays"
                                  " green: this criterion cannot see a missing guard")
        self.assertIn("app_session" + INTERNAL_SUFFIX, "\n".join(problems),
                      "it goes red without naming the header it judged: %s" % "\n".join(problems))
        #   对照臂：真的那一份（守卫还在）在同一条路上必须还是编不过 —— 上面那一臂的绿只来自"守卫被拿掉"。
        control = compile.run(WITNESS_INTERNAL, "shadow-control", macro=False)
        self.assertNotEqual(control.returncode, 0,
                            "the real header compiles too: this counter-proof cannot tell the shadow from the"
                            " real one")


# ============================ 宏的定义面：只在会话库自己编译时定义 ============================


class TheMacroIsDefinedOnlyForTheLibraryTest(unittest.TestCase):
    """compile_commands.json：src/session 的每一条命令都带那个宏，别的翻译单元一条都不带。"""

    @classmethod
    def setUpClass(cls):
        cls.entries = [(entry["file"], entry["tokens"]) for entry in world()["entries"]]

    def test_01_the_library_defines_it_and_nobody_else_does(self):
        problems = macro_definition_problems(self.entries)
        self.assertEqual(problems, [], "\n".join(problems))
        #   正控：这张表真的走到了两边（否则上面那句"没问题"落在一次走空的读数上）。
        self.assertGreaterEqual(len(self.entries), 50,
                                "only %d translation units are in %s: this reading is walking almost nothing"
                                % (len(self.entries), COMPILE_COMMANDS))
        self.assertGreaterEqual(len(world()["session"]), 2,
                                "only %d session-library translation units were read: the library side of this"
                                " reading would be a single sample" % len(world()["session"]))

    def test_02_a_translation_unit_that_copies_the_macro_is_red_and_named(self):
        """反证：库外某一条编译命令也带上了那个宏（PRIVATE 写成 PUBLIC 会写下的那一行）。"""
        doctored = list(self.entries)
        outside = next((index for index, (source, _tokens) in enumerate(doctored)
                        if not is_under(source, SESSION_SRC)), None)
        self.assertIsNotNone(outside, "no translation unit outside the session library was read: this"
                                      " counter-proof has nothing to doctor")
        source, tokens = doctored[outside]
        doctored[outside] = (source, with_the_macro(tokens))
        problems = macro_definition_problems(doctored)
        self.assertTrue(problems, "a translation unit outside the library that also defines %s is still green:"
                                  " the guard is open to whoever copies the flag" % GUARD_MACRO)
        self.assertIn(source, "\n".join(problems), "\n".join(problems))

    def test_03_a_library_translation_unit_without_the_macro_is_red_and_named(self):
        """反证：会话库自己某一条命令掉了它（守卫会把库自己挡在外面，而这一条先说得出是谁）。"""
        doctored = list(self.entries)
        inside = next((index for index, (source, _tokens) in enumerate(doctored)
                       if is_under(source, SESSION_SRC)), None)
        self.assertIsNotNone(inside, "no session-library translation unit was read: this counter-proof has"
                                     " nothing to doctor")
        source, tokens = doctored[inside]
        doctored[inside] = (source, without_the_macro(tokens))
        problems = macro_definition_problems(doctored)
        self.assertTrue(problems, "a session-library translation unit that no longer defines %s is still green"
                                  % GUARD_MACRO)
        self.assertIn(source, "\n".join(problems), "\n".join(problems))

    def test_04_an_empty_table_is_red(self):
        """空集必须红：一份编译命令都没有时，"谁定义了那个宏"什么都没判。"""
        problems = macro_definition_problems([])
        self.assertTrue(problems, "an empty compile table reads as 'the macro is defined exactly where it"
                                  " belongs': this criterion would be silent about everything")
        self.assertIn(GUARD_MACRO, "\n".join(problems), "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
