#!/usr/bin/env python3
"""测试入口：按 glob 收集 tests/test_*.py 并用 unittest 跑。

唯一的测试缝是 CLI（plan §7）：测试只通过 subprocess 跑 mmdm，断言退出码与 stdout/stderr。

**陈旧二进制守卫（D3 + 票 22）**：直接跑本脚本时，若被测的二进制比**它自己的**构建输入还旧，
默认**拒绝运行**（rc=2）并提示跑 `tools\test.bat`。理由：`tools\test.bat` 先 build 再跑，
构建失败时连一行 `Ran N tests` 都不会有；而**直接跑本脚本**是"拿旧 exe 跑出假绿"的唯一入口。

★ 票 22：判定**按二进制分别算**，输入**问构建图**（不是"src/** 全都是"）★
仓库已经不是单二进制了（`src/gui` 只在设了 `MMDM_QT_ROOT` 时参与构建）。旧版把 `src/**` 下每个非文档
文件都当成同一个 exe 的输入，于是**没装 Qt** 的机器上 `touch src/gui/main.cpp` 就会判 `mmdm.exe` 陈旧
⇒ **拒绝运行整批用例**（rc=2，一行 `Ran N tests` 都没有）——而 ninja 本人说那文件不是它的输入
（"no work to do"）。这是假红，而且硬阻塞（票 13～20 会持续改 `src/gui/**`）。
判据见下面「构建图与陈旧判定」那段注释：每个被测二进制只与**它自己的**输入比 mtime；"谁喂谁"从
`ninja -t inputs` + `ninja -t deps`（depfile 里的头）推导；构建图拿不到时**保守**（`src/` 下非文档
文件全算作输入）并**明确打印**它试过什么 —— 与"确认不陈旧"分开说。

三类文件三种判法（细节见下面 NON_BUILD_SUFFIXES 那段注释）：
  * 源码/头（`src/**/*.cpp`、`*.h`）-> 跟**它喂的那个**二进制比 mtime（输入集合来自构建图）；
  * 构建描述（`src/**/CMakeLists.txt`、`*.cmake`）-> 跟构建系统自己的产物 `build/build.ninja` 比 mtime
    （改描述但没 configure 会被抓到；改了描述又正常 build 过则不会永久卡住入口）；
  * 文档（`src/**/*.md`）-> 完全不参与判定（文档不进二进制；否则改一句 README 就会永久卡住入口：
    ninja 认为 "no work to do"、exe 的 mtime 不会变）。
**边界（说清，别当盲区）**：本守卫只对 `src/` 下的文件负责 —— `third_party/**` 与
`assets/**`、`profiles/**` 不是它判的对象（第三方与运行时输入各有各的来路）。
特殊情况可用 `--allow-stale-binary` 显式放行（会打 WARN）。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器，或直接 cmd /c tools\\test.bat）：
  <python> tests/run_all.py [--mmdm <mmdm.exe>] [--pattern test_*.py] [--list] [--allow-stale-binary]
退出码：0 = 全绿；1 = 有测试失败；2 = 环境/参数错误（含"拒绝在陈旧二进制上跑"）。
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


# ---- "哪些文件算构建输入"是从构建系统本身推导的，不是拍脑袋 ----
#
# 实测 census（本仓库 src/** 全部文件）：41 个 *.cpp / 31 个 *.h / 11 个 CMakeLists.txt / 1 个 *.md。
# 三类的判法各不相同：
#
#   * 源码与头（*.cpp / *.h）：被各层 CMakeLists 的
#     `file(GLOB ... CONFIGURE_DEPENDS "*.cpp")`（或 cli 的 add_executable 显式列表）收进编译；
#     头文件经 MSVC 的 depfile 参与编译。改它们一定会重编重链 -> **与 exe 比 mtime**（主判据）。
#   * 构建描述（CMakeLists.txt / *.cmake）：由 cmake 消费。它"已经被消费"这件事由构建系统**自己的产物**
#     `build/build.ninja` 记录 -> **与 build/build.ninja 比 mtime**，不跟 exe 比。
#     理由：改一句注释这种没有实质变化的编辑，cmake 重跑后 ninja 无事可做、exe 的 mtime 不会前进，
#     拿它跟 exe 比就会**永久**卡死测试入口（E7 在 *.md 上踩过的同一个坑，这里提前堵掉）。
#     反方向也不漏：描述比 build.ninja 新 = "改了描述但还没 configure" -> 判陈旧。
#   * 文档（*.md）：任何构建规则都不读 -> 完全不参与判定（E7）。
#
# 逐个给结论（父 agent 要求把"哪些算构建输入"讨论到底，别从一个坑换到另一个坑）：
#   * `*.cpp` / `*.h`        -> **是**构建输入（GLOB 收源文件；头经 depfile 参与编译）-> 跟 exe 比。
#   * `CMakeLists.txt`        -> **是**构建描述（cmake 读它）-> 跟 `build/build.ninja` 比。
#     实测：往里加一行注释再 build，cmake 会重跑但 ninja 无事可做、exe 的 mtime **不动**（差 0 秒）——
#     拿它跟 exe 比就会把测试入口**永久**卡死；所以必须跟 build.ninja（配置印记）比。
#   * `*.cmake`               -> 同 `CMakeLists.txt`（构建描述；src/ 下目前没有，规则先备好）。
#   * `profiles/*.json` 等运行时输入 -> **不是**构建输入，而且**不在 src/ 下** -> 本守卫根本不看它们。
#     实测：`profiles/stable.json` 在仓库根，src/ 下一个 `.json` 都没有；改 profile 不需要重建 exe，
#     所以"看不看它"对 exe 的新旧毫无意义（看了才是错的）。
#   * `tools/*.bat`（`build.bat` 等） -> **不是** exe 的输入，也不在 src/ 下 -> 守卫不看。
#     它们变了就是"构建流程变了"，跑一遍 tools\test.bat 即可；不存在"exe 因它而变旧"的说法。
#   * `*.md`                  -> 文档，任何构建规则都不读 -> 排除（见 NON_BUILD_SUFFIXES）。
# tests/test_run_all_stale_guard.py 有一条 census 用例：src/** 下出现没分类的后缀时会红，逼人来这里做决定。
NON_BUILD_SUFFIXES = (".md",)
BUILD_DESCRIPTION_NAMES = ("cmakelists.txt",)
BUILD_DESCRIPTION_SUFFIXES = (".cmake",)
NINJA_STAMP = "build.ninja"   # 相对 build_dir（调用方传进来的就是 <repo>/build）

# src/ 下的**目录**归谁（票 22）：census 用例会在出现没归类的目录时红，逼人在这里做决定，
# 而不是默默把新目录当"没人要的源码"。值 = 消费这个目录的**被测二进制**（名字与 build/ 下的 .exe 同名）。
# 实测（构建图，本机无 Qt）：mmdm.exe <- bake/cli/core/eval/export/fixtures/io/operators/physics/report；
# mmdm_io_selftest.exe <- core/fixtures/io/operators；motion_sampler_key_order_test.exe <- core/eval/io/operators/physics；
# gui 只有 mmdm_gui.exe 消费（没装 Qt 时那个目标根本不存在）。
# ★ 票 13 的裁决（tech lead 2026-09-28 明确授权）★ mmdm_gui.exe 为什么**合法地**消费下面 11 个目录：
# 票 13 让 GUI 外壳**链算子注册表 + 嵌 CPython**（src/cli/embedded_python.cpp 是同一份实现，不是第二份），
# 于是 ADR-0007 的「算子表在 GUI 里是同一套」在构建图上就表现为「mmdm_gui.exe 的输入覆盖算子与它依赖的
# 全部模块」——不是抄漏，是真实依赖（`mmdm_gui --python script.py` 能在无头下真的调 execute_operator）。
# ★ 票 32 的裁决（tech lead 2026-09-29 明确授权，越界记录在票面）★
# motion_edit_invoke_identity_test.exe 为什么也进这张表：它是「**两条入口产出的动作逐位相同**」的 C++ 单测
# （源文件 tests/test_32_invoke_identity.cpp，目标声明在 src/operators/CMakeLists.txt），与
# motion_sampler_key_order_test.exe（票 12）**同一个形状** —— 一条 CLI 缝测不出来的判据要一个自己的进程。
# 为什么**必须独立成进程**：CLI 只走 execute，而 Python 的 invoke_operator 是 NotImplementedError
# （src/cli/embedded_python.cpp:313-324），于是「两个入口」这个判据要**两条路各自产出一份字节**来对账；
# 放进同一个进程（例如做成一个 *_selftest 算子）拿同一份内存对同一份内存，就是自证。
# 它读 src/{core,eval,io,operators,physics}，与 motion_sampler_key_order_test.exe 是同一批目录。
# 改动这张表之前先读 census 用例（test_run_all_stale_guard.py::test_directory_census_forces_a_decision）：
# 它存在的唯一目的就是「谁让某个二进制的构建图多出一个 src/<dir>，谁就在这张表里做一次有意识的决定」。
SOURCE_DIR_OWNERS = {
    "bake": ("mmdm.exe", "mmdm_gui.exe"),
    "cli": ("mmdm.exe", "mmdm_gui.exe"),
    "core": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe",
             "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe"),
    "eval": ("mmdm.exe", "motion_sampler_key_order_test.exe", "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe"),
    "export": ("mmdm.exe", "mmdm_gui.exe"),
    "fixtures": ("mmdm.exe", "mmdm_io_selftest.exe", "mmdm_gui.exe"),
    "gui": ("mmdm_gui.exe",),
    "io": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe",
           "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe"),
    "operators": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe",
                  "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe"),
    "physics": ("mmdm.exe", "motion_sampler_key_order_test.exe", "motion_edit_invoke_identity_test.exe",
                "mmdm_gui.exe"),
    "report": ("mmdm.exe", "mmdm_gui.exe"),
    # ★ 票 01 ★ runtime = 运行期相对 exe 定位 CPython 运行时（<exe 旁>/python/，找不到才回退
    # 编译期的 MMDM_PYTHON_HOME）。GUI 与 CLI 必须用**同一份**判定：两条路各写一份就是
    # 本仓反复点名的那个坑，所以它按真实依赖登记进两个 exe。
    "runtime": ("mmdm.exe", "mmdm_gui.exe"),
}

# =====================================================================================
# 票 22：陈旧判定按**被测二进制**分别算，输入**问构建图**（不再"src/** 全都是同一个 exe 的"）
# =====================================================================================
#
# 现象（票 22，实测复现）：票 12 把 src/gui 接进构建，但只在设了 MMDM_QT_ROOT 时参与。
# 没装 Qt 的机器上 touch src/gui/main.cpp 之后跑 tools\test.bat：
#   ninja: no work to do + [OK] build/mmdm.exe，**然后**本脚本判 "mmdm.exe 陈旧" ⇒ rc=2，
#   一行 Ran N tests 都没有。可 ninja 亲口说那文件不是 mmdm.exe 的输入（no work to do）。
#   票 13～20 会持续改 src/gui/** ⇒ 每一步都被挡住。
#
# 判据（**按二进制三态** —— 别把两种"不知道"混成一种：票 22 的第二种假红就是混出来的）：
#   1. 每个被测二进制只与**它自己的**构建输入比 mtime；
#   2. "谁喂谁"从**构建图**推导：`ninja -t inputs <target>`（源 + .obj）∪ 这些 .obj 的
#      `ninja -t deps`（depfile 里的**头文件** —— `-t inputs` 只走 build.ninja 声明过的边，看不见头）；
#   3. 问下来有三种结果，**分别对待**：
#        * `-t inputs <exe>` 成功  -> **照旧守卫**：比它自己的输入（盲区保护不变）；
#        * 报 **unknown target**          -> **确定的事实**：这个 exe 不属于**这次配置**（多半是上一次
#                                            带 Qt 配置留下的产物，这次 GUI 是 OFF）⇒ **不守卫**，但
#                                            **必须打一条 [WARN] 点名文件与原因**，绝不静默忽略；
#        * 图真不可用 / 不完整           -> "我不知道"（没有 ninja、build.ninja 读不了、`-t deps`
#                                            零行…）⇒ **保守**（src/ 下非文档文件全算输入）+ 打印它
#                                            试过什么，宁可拦。
#      为什么 unknown target 不能走保守那条：那会让"同一棵树带 Qt 建过一次、之后不带 Qt 跑"**永久**被挡住
#      （src/gui/** 一改就判那个旧产物陈旧 ⇒ 整套用例一行都不跑），而票 13～20 天天要动 src/gui/**。
#
# 实测（本机 ninja 1.13.2，本仓库 build/）：
#   * `ninja -C build -t inputs mmdm.exe` -> 563 个节点（.obj 274 / .cpp 266 / .lib 14 / .c 8），头 0 个；
#   * `ninja -C build -t deps`            -> 27504 行（每个 .obj 的 depfile 依赖，含 ../src/core/scene.h）；
#   * 合起来 mmdm.exe 的 src/ 输入 = 77 个文件（43 源 + 34 头），**不含 src/gui/main.cpp**（Qt 没装，
#     src/gui 根本没进构建）—— 这正是本票要的：假红消失，而 src/gui 一旦被某个二进制消费就自动生效；
#   * 两次调用一共 0.33s（实测），比整套用例便宜三个数量级。
NINJA_ENV = "MMDM_NINJA"
# build.bat 用的就是这一个（VS 18 内置；PATH 上通常没有 ninja）；找不到再退 PATH。
NINJA_FALLBACKS = (
    r"C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe",
    "ninja",
)
GRAPH_TIMEOUT_SECONDS = 120


def find_ninja():
    """(ninja 路径 或 None, 试过的候选)。顺序：$MMDM_NINJA -> VS 内置 -> PATH。"""
    tried = []
    for candidate in (os.environ.get(NINJA_ENV),) + NINJA_FALLBACKS:
        if not candidate:
            tried.append("$%s（未设）" % NINJA_ENV)
            continue
        resolved = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        tried.append("%s -> %s" % (candidate, resolved or "找不到"))
        if resolved and os.path.isfile(resolved):
            return resolved, tried
    return None, tried


# cmd.exe 的 AutoRun（本机注册了 `chcp 65001`）会在**任何** .cmd 的 stdout 前面塞一行
# "Active code page: N"。真 ninja 是 .exe，不会被塞；测试替身（tests/fake_ninja_for_tests）是 .cmd，
# 会被塞 —— 它会变成一个**假节点**（甚至把空图变成"非空图"），所以统一滤掉。
NINJA_STDOUT_NOISE = ("Active code page:",)


def ninja_stdout_lines(text):
    """ninja 的 stdout -> 行（保留缩进；滤掉 cmd.exe AutoRun 的噪声行）。"""
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith(NINJA_STDOUT_NOISE):
            yield line


def ninja_node_path(build_dir, name):
    """ninja 节点名 -> 归一化绝对路径（相对名按 build_dir 解析；分隔符与大小写归一）。"""
    return os.path.normcase(os.path.normpath(os.path.join(build_dir, name)))


def is_under(path, directory):
    """path 在 directory 里（不含 directory 自己）。"""
    path = os.path.normcase(os.path.normpath(path))
    directory = os.path.normcase(os.path.normpath(directory))
    return path.startswith(directory + os.sep)


class BuildGraph(object):
    """某次构建的**图**：问 ninja 本人"这个二进制由哪些文件编出来"。

    只实现本守卫要的两件事（`-t inputs` / `-t deps`）；失败一律**如实记账**（self.tried），
    由调用方决定保守到什么程度 —— 这里绝不猜。
    """

    def __init__(self, build_dir, ninja=None, runner=None, timeout=GRAPH_TIMEOUT_SECONDS):
        self.build_dir = os.path.abspath(build_dir) if build_dir else None
        self.runner = runner or subprocess.run
        self.timeout = timeout
        if ninja is None:
            self.ninja, self.ninja_tried = find_ninja()
        else:
            self.ninja, self.ninja_tried = ninja, ["%s（显式给定）" % ninja]
        self.tried = []
        self._inputs = {}
        self._deps = None
        self._deps_note = None
        self._targets = None

    def _run(self, args):
        """跑一次 ninja；返回 CompletedProcess 或 None（跑不动时把原因留在 self.tried）。"""
        if not self.ninja:
            self.tried.append("找不到 ninja（试过：%s）" % "; ".join(self.ninja_tried))
            return None
        if not self.build_dir or not os.path.isdir(self.build_dir):
            self.tried.append("构建目录不存在：%r" % (self.build_dir,))
            return None
        command = [self.ninja, "-C", self.build_dir] + list(args)
        self.tried.append(" ".join(command))
        try:
            return self.runner(command, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=self.timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            self.tried.append("跑不动：%s" % exc)
            return None

    @staticmethod
    def _first_line(text):
        for line in ninja_stdout_lines(text):
            if line.strip():
                return line.strip()
        return ""

    def deps_map(self):
        """{归一化输出节点: {归一化依赖}}（depfile 的头在这里）；拿不到就 ({}, 原因)。"""
        if self._deps is None:
            proc = self._run(["-t", "deps"])
            if proc is None or proc.returncode != 0:
                self._deps = {}
                self._deps_note = "ninja -t deps 拿不到（rc=%s %s）" % (
                    getattr(proc, "returncode", "?"),
                    self._first_line((getattr(proc, "stderr", "") or "")
                                     + (getattr(proc, "stdout", "") or "")))
            else:
                self._deps = self._parse_deps(proc.stdout)
                self._deps_note = None
        return self._deps, self._deps_note

    def _parse_deps(self, text):
        table = {}
        current = None
        for line in ninja_stdout_lines(text):
            if line.startswith("    "):
                if current is not None:
                    table[current].add(ninja_node_path(self.build_dir, line.strip()))
            elif line.strip():
                current = ninja_node_path(self.build_dir, line.split(":", 1)[0].strip())
                table.setdefault(current, set())
        return table

    def target_nodes(self):
        """`-t targets all` 里的节点名（缓存）；拿不到就空集合（调用方按"不知道"处理）。

        实测形态（ninja 1.13.2 + CMake）是每行 `<节点>: <rule>`，例如
          `mmdm.exe: CXX_EXECUTABLE_LINKER__mmdm_Release`
          `src/core/CMakeFiles/mmdm_core.dir/scene.cpp.obj: CXX_COMPILER__...`
        """
        if self._targets is None:
            proc = self._run(["-t", "targets", "all"])
            if proc is None or proc.returncode != 0:
                self._targets = set()
            else:
                self._targets = {line.split(": ", 1)[0].strip()
                                 for line in ninja_stdout_lines(proc.stdout) if line.strip()}
        return self._targets

    def mentions(self, name):
        """图里有没有跟 name 对应的节点（兜"目标名不是 basename"：带目录前缀 / 不带扩展名 / `<stem>.dir`）。

        只在 `-t inputs` 报 unknown target 时问一次：**盲区优先** —— 认不出名字不等于"它不属于这次配置"。
        """
        stem = os.path.splitext(name)[0].lower()
        for node in self.target_nodes():
            tail = node.replace("/", "\\").split("\\")[-1].strip().lower()
            if tail in (name.lower(), stem) or tail == stem + ".dir":
                return True
        return False

    def inputs_for(self, target):
        """(status, {归一化路径}, 说明)；status ∈ {"ok", "unknown-target", "unavailable"}。

        * "ok"            图里有这个目标 ⇒ 集合 = `-t inputs` ∪ 这些 .obj 的 depfile 头；
        * "unknown-target" 图在，但这个目标不在图里（例如没装 Qt 时的 mmdm_gui.exe）；
        * "unavailable"   图本身读不到（没有 ninja / build.ninja 被改名 / ninja 报错）。
        """
        if target in self._inputs:
            return self._inputs[target]
        proc = self._run(["-t", "inputs", target])
        if proc is None:
            result = ("unavailable", set(),
                      "跑不动 ninja（%s）" % (self.tried[-1] if self.tried else "未知原因"))
        elif proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            if "unknown target" not in blob:
                result = ("unavailable", set(),
                          "ninja rc=%d：%s" % (proc.returncode, self._first_line(blob)))
            elif self.mentions(target):
                # 兜一手"目标名不是 basename"（图里有同名节点，而 `-t inputs` 认不出这个名字）：
                # 那不是"外来产物"而是"我没问到点上" ⇒ 退成保守（盲区优先）。
                result = ("unavailable", set(),
                          "ninja -t inputs 报 unknown target，但图里有同名节点（%s）⇒ 名字对不上，退成保守"
                          % self._first_line(blob))
            elif not self.target_nodes():
                # "unknown target" 有两种含义，**必须分清**（票 22 第二种假红）：
                #   图里**有别的**节点 ⇒ 这套配置只是不建这个 exe（这次 GUI 是 OFF）= **确定的事实** ⇒ foreign；
                #   图里**一个节点都没有**（build.ninja 是空的 / 被改坏 / 压根没配过）= **我不知道** ⇒ 保守。
                result = ("unavailable", set(),
                          "ninja -t inputs 报 unknown target（%s），而且图里连一个节点都没有"
                          "（build.ninja 是空的 / 被改坏了？）⇒ 退成保守" % self._first_line(blob))
            else:
                result = ("unknown-target", set(), self._first_line(blob))
        else:
            nodes = {ninja_node_path(self.build_dir, line.strip())
                     for line in ninja_stdout_lines(proc.stdout) if line.strip()}
            objects = [node for node in nodes if node.lower().endswith((".obj", ".o"))]
            deps, deps_note = self.deps_map()
            for node in list(nodes):
                nodes |= deps.get(node, set())
            # 实测（本机 ninja 1.13.2）：把 build/.ninja_deps 挪走之后，`ninja -t deps` **rc=0 但一行都没有**
            # —— 不是报错！那种形态下"头文件归谁"就是未知的：退成"半个图"（unavailable），不许冒充 ok，
            # 否则改了头也看不见 = 盲区（票 22 的反证专门钉这条）。
            if deps_note or (objects and not any(deps.get(node) for node in objects)):
                why = deps_note or ("ninja -t deps 一条依赖都没有（例如 .ninja_deps 不在）"
                                    "，%d 个 .obj 的头文件归属未知" % len(objects))
                result = ("unavailable", set(), "ninja -t inputs 能走，但 %s" % why)
            else:
                result = ("ok", nodes, "ninja -t inputs + -t deps = %d 个节点" % len(nodes))
        self._inputs[target] = result
        return result


def guarded_binaries(mmdm, build_dir):
    """要判陈旧的二进制 = `--mmdm` + 它同目录下的**所有** `*.exe`。

    为什么自动收同目录的 exe（票 13 的 mmdm_gui.exe 就是这么进来的）：测试缝消费的二进制不止一个
    （mmdm.exe / mmdm_io_selftest.exe / motion_sampler_key_order_test.exe；票 13 再加 mmdm_gui.exe），
    而"哪些是测试缝"没有一处显式登记。**新加一个 .exe 不需要改本文件**；只有"不是 .exe 的消费者"
    （例如将来的 DLL）才需要在这里显式加一行。
    """
    candidates = []
    if build_dir and os.path.isdir(build_dir):
        candidates += [os.path.join(build_dir, name) for name in sorted(os.listdir(build_dir))
                       if name.lower().endswith(".exe")]
    candidates.append(os.path.abspath(mmdm))
    found, seen = [], set()
    for path in candidates:
        key = os.path.normcase(os.path.abspath(path))
        if key in seen or not os.path.isfile(path):
            continue
        seen.add(key)
        found.append(os.path.abspath(path))
    return found


def iter_source_files(src_dir, predicate=None):
    """src/** 下满足 predicate 的文件（递归）；predicate 默认"全部"。"""
    for dirpath, _dirnames, filenames in os.walk(src_dir):
        for name in filenames:
            path = os.path.join(dirpath, name)
            if predicate is None or predicate(path):
                yield path


def newest_file(paths):
    """mtime 最新的那个（读不到 mtime 的跳过）；空集合 -> (None, None)。"""
    newest_path, newest_mtime = None, None
    for path in paths:
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if newest_mtime is None or mtime > newest_mtime:
            newest_mtime, newest_path = mtime, path
    return newest_path, newest_mtime


# 不属于**当前配置**的二进制要说的话（票 22 第二种假红：绝不静默忽略）。
FOREIGN_WARNING = ("[WARN] %s **不是当前构建图的 target**（%s）：它多半是**另一次配置**（例如带 Qt 建过一次、"
                   "这次 GUI 是 OFF）留下的产物，本次配置根本不会重建它 ⇒ **不参与陈旧判定**。"
                   "要让它重新受守卫，就用同一套配置 build 一次；不再需要它就删掉。")


def check_binary_staleness(binary, graph, src_dir, conservative_files):
    """**一个**二进制旧不旧。mode **三态**，别把两种"不知道"混成一种（票 22 第二种假红）：

      * "graph"        图里有它 ⇒ 照旧守卫：比**它自己的**输入；
      * "foreign"      `-t inputs` 报 unknown target = **确定的事实**：它不属于这次配置
                       （上次带 Qt 建过、这次 GUI 是 OFF）⇒ **不守卫**（否则 src/gui/** 一改就永久挡住），
                       但调用方**必须**用 FOREIGN_WARNING 点名（不静默、不假装比过）；
      * "conservative" 构建图**真不可用 / 不完整** = "我不知道" ⇒ 保守：src/ 下非文档文件全算输入。
    """
    status, nodes, note = graph.inputs_for(os.path.basename(binary))
    mode = {"ok": "graph", "unknown-target": "foreign"}.get(status, "conservative")
    if mode == "graph":
        inputs = [path for path in nodes
                  if is_under(path, src_dir) and os.path.isfile(path) and not is_documentation(path)]
    elif mode == "foreign":
        inputs = []
    else:
        inputs = conservative_files
    newest, newest_mtime = newest_file(inputs)
    exe_mtime = os.path.getmtime(binary)
    return {"binary": binary, "mtime": exe_mtime, "mode": mode, "graph_status": status, "note": note,
            "inputs_under_src": len(inputs), "newest": newest, "newest_mtime": newest_mtime,
            "stale": mode != "foreign" and newest is not None and exe_mtime < newest_mtime}


def is_documentation(path):
    """任何构建规则都不会读的文件（*.md）—— 不参与陈旧判定。"""
    return path.lower().endswith(NON_BUILD_SUFFIXES)


def is_build_description(path):
    """构建描述（CMakeLists.txt / *.cmake）：跟 build/build.ninja 的 mtime 比，不跟 exe 比。"""
    low = path.lower()
    return os.path.basename(low) in BUILD_DESCRIPTION_NAMES or low.endswith(BUILD_DESCRIPTION_SUFFIXES)


def is_build_input(path):
    """会不会影响 mmdm.exe？文档不算，其余都算 —— 方向取 fail-safe（宁可让你重建）。"""
    return not is_documentation(path)


def newest_source_file(src_dir, predicate=None):
    """src/** 里 mtime 最新、且 predicate 为真的文件（递归），返回 (path, mtime)；没有则 (None, None)。"""
    if predicate is None:
        predicate = lambda _path: True   # noqa: E731 —— 默认"什么都算"
    newest_path = None
    newest_mtime = None
    for dirpath, _dirnames, filenames in os.walk(src_dir):
        for name in filenames:
            path = os.path.join(dirpath, name)
            if not predicate(path):
                continue
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            if newest_mtime is None or mtime > newest_mtime:
                newest_mtime = mtime
                newest_path = path
    return newest_path, newest_mtime


def check_stale_binary(mmdm, src_dir, build_dir=None, graph=None, binaries=None):
    """被测二进制是否旧于**它自己的**构建输入（票 22）。

    三类判法见文件头：源码/头 -> 跟**它喂的那个**二进制比 mtime（输入集合来自构建图）；
    构建描述 -> 跟 build/build.ninja 比；文档 -> 不看。
    构建图**拿不到**时保守（src/ 下非文档文件全算作输入），并把"试过什么"写进 reason。

    返回 (stale, reason, detail)；detail 是给日志/断言用的 dict。src 不存在/没有构建输入时不拦
    （那不是"旧"，是"这个树里没有可比的东西"），但仍然会打印出来。
    """
    if not os.path.isdir(src_dir):
        return False, "src 目录不存在，跳过陈旧检查", {"src_dir": src_dir, "checked": False}
    desc_path, desc_mtime = newest_source_file(src_dir, is_build_description)
    # 保守集合 = "任何构建规则都可能读它"的文件（is_build_input 的口径：文档不算），再刨掉构建描述
    # （描述走 build.ninja 那条规则，不跟 exe 比 mtime）。
    conservative_files = sorted(iter_source_files(
        src_dir, lambda path: is_build_input(path) and not is_build_description(path)))
    if not conservative_files and desc_path is None:
        return False, "src 目录里没有构建输入（只剩文档？），跳过陈旧检查", {
            "src_dir": src_dir, "checked": False}
    graph = graph if graph is not None else BuildGraph(build_dir)
    if binaries is None:
        binaries = guarded_binaries(mmdm, build_dir)
    checks = [check_binary_staleness(binary, graph, src_dir, conservative_files)
              for binary in binaries]
    newest_src, newest_src_mtime = None, None
    for check in checks:
        if check["newest"] and (newest_src_mtime is None or check["newest_mtime"] > newest_src_mtime):
            newest_src, newest_src_mtime = check["newest"], check["newest_mtime"]
    stamp_path = os.path.join(build_dir, NINJA_STAMP) if build_dir else None
    stamp_mtime = None
    if stamp_path and os.path.isfile(stamp_path):
        try:
            stamp_mtime = os.path.getmtime(stamp_path)
        except OSError:
            stamp_mtime = None
    detail = {
        "src_dir": src_dir,
        "checked": True,
        "binaries": checks,
        "graph_tried": list(graph.tried),
        "graph_candidates": list(graph.ninja_tried),
        "conservative_files": len(conservative_files),
        "newest_src": newest_src,
        "newest_src_mtime": newest_src_mtime,
        "newest_description": desc_path,
        "newest_description_mtime": desc_mtime,
        "ninja_stamp": stamp_path if stamp_mtime is not None else None,
        "ninja_stamp_mtime": stamp_mtime,
        "exe_mtime": checks[0]["mtime"] if checks else None,
    }
    # 不属于当前配置的二进制（"foreign"）：**不判**，但必须**看得见**（绝不静默忽略）。
    foreign = [check for check in checks if check["mode"] == "foreign"]
    guarded = [check for check in checks if check["mode"] != "foreign"]
    detail["foreign"] = foreign
    detail["warnings"] = [FOREIGN_WARNING % (check["binary"], check["note"]) for check in foreign]
    stale_checks = [check for check in checks if check["stale"]]
    if stale_checks:
        parts = []
        for check in stale_checks:
            if check["mode"] == "graph":
                how = "构建图：%s" % check["note"]
            else:
                how = ("**构建图不可用 ⇒ 保守判定（src/ 下非文档文件全部算作输入）**："
                       "graph_status=%s %s" % (check["graph_status"], check["note"]))
            parts.append("%s 比它的构建输入还旧（%s）：exe mtime=%s < %s mtime=%s"
                         % (check["binary"], how, fmt_time(check["mtime"]),
                            check["newest"], fmt_time(check["newest_mtime"])))
        reason = "；".join(parts)
        if any(check["mode"] == "conservative" for check in stale_checks):
            reason += "；构建图试过：" + " | ".join(list(graph.ninja_tried) + list(graph.tried))
        return True, reason, detail
    # 构建描述那条规则只跟**受守卫**的二进制比（foreign 的不是本次配置的产物）。
    oldest_binary_mtime = min((check["mtime"] for check in guarded), default=None)
    if desc_path is not None:
        if stamp_mtime is None:
            if oldest_binary_mtime is not None and oldest_binary_mtime < desc_mtime:
                reason = ("被测二进制比构建描述还旧，而且没有 build/build.ninja 可比（还没 configure 过）："
                          "exe mtime=%s < %s mtime=%s"
                          % (fmt_time(oldest_binary_mtime), desc_path, fmt_time(desc_mtime)))
                return True, reason, detail
        elif desc_mtime > stamp_mtime:
            reason = ("构建描述比 build/build.ninja 新（改了构建描述但还没 configure+build）："
                      "%s mtime=%s > %s mtime=%s"
                      % (desc_path, fmt_time(desc_mtime), stamp_path, fmt_time(stamp_mtime)))
            return True, reason, detail
    modes = sorted({check["mode"] for check in guarded})
    if not guarded:
        how = "本次没有属于**当前配置**的被测二进制（见上面的 [WARN]：它们都不在这套构建图里）"
    elif modes == ["graph"]:
        how = "构建图（ninja -t inputs + -t deps）"
    elif modes == ["conservative"]:
        how = "**构建图不可用 ⇒ 保守判定**（src/ 下非文档文件全部算作输入）"
    else:
        how = "混合（每个二进制分别记 mode：graph / conservative；见上面）"
    summary = "，".join(
        "%s%s mtime=%s" % (os.path.basename(check["binary"]),
                           "（foreign：不在这套构建图里，**未判**）" if check["mode"] == "foreign" else "",
                           fmt_time(check["mtime"]))
        for check in checks)
    reason = ("每个**受守卫**的被测二进制的构建输入都不比它新（%s；检查了 %s；只对 src/ 下的文件负责；"
              "文档 *.md 不参与判定，构建描述已被 build.ninja 消费）：%s"
              % (how, "、".join(os.path.basename(check["binary"]) for check in checks), summary))
    if any(check["mode"] == "conservative" for check in checks):
        reason += "；构建图试过：" + " | ".join(list(graph.ninja_tried) + list(graph.tried))
    return False, reason, detail
def fmt_time(seconds):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))


def skip_census(result):
    """skip 普查（票 01）：把 result.skipped 的**每一条**打出来（用例名 + 原因），不只给一个数。

    为什么要它：unittest 自己的 `OK (skipped=N)` 只有一个**数**。数变了没人知道少了/多了哪一条、
    为什么 —— 一条"没人看见的 skip"和一条"通过的用例"在日志里长得一样。所以每次跑完都逐条打印。
    **rc 语义不变**：skip 不是失败（rc 仍只由失败/出错决定），但它必须**被数出来**。
    每条 skip 的 reason 由抛它的地方给出；真值现场那几条的理由里带**它找过的所有候选路径**
    （见 tests/ground_truth.py 的 require()）。
    """
    skipped = list(getattr(result, "skipped", []) or [])
    lines = ["[SKIP-CENSUS] 跳过 %d 条（skip 不是失败；rc 仍只由失败/出错决定）" % len(skipped)]
    if not skipped:
        lines.append("[SKIP-CENSUS]   0 条：本机所有用例都真的跑了")
    for case, reason in skipped:
        flat = " ".join(str(reason).split())
        lines.append("[SKIP-CENSUS]   %s :: %s" % (case, flat))
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mmdm", default=os.path.join(ROOT, "build", "mmdm.exe"),
                    help="被测 mmdm 可执行文件（默认 <repo>/build/mmdm.exe）")
    ap.add_argument("--pattern", default="test_*.py", help="收集哪些测试模块")
    ap.add_argument("--list", action="store_true", help="只列出收集到的用例，不运行")
    ap.add_argument("--allow-stale-binary", action="store_true",
                    help="显式放行陈旧二进制（默认拒绝；只给明确知道自己在做什么的场景用）")
    args = ap.parse_args(argv)

    if not os.path.isdir(HERE):
        print("[FAIL] tests 目录不存在: %s" % HERE, file=sys.stderr)
        return 2

    mmdm = os.path.abspath(args.mmdm)
    if not args.list:
        if not os.path.isfile(mmdm):
            print("[FAIL] 找不到 mmdm: %s（先跑 tools\\build.bat）" % mmdm, file=sys.stderr)
            return 2
        # ---- 陈旧二进制守卫：直接跑本脚本也必须挡住"拿旧 exe 跑出假绿" ----
        stale, reason, detail = check_stale_binary(mmdm, os.path.join(ROOT, "src"),
                                                    os.path.join(ROOT, "build"))
        # "不属于当前配置"的二进制必须**看得见**（票 22 第二种假红）：不判它，但绝不静默忽略。
        for warning in detail.get("warnings", []):
            print(warning, file=sys.stderr)
        if stale:
            if args.allow_stale_binary:
                print("[WARN] 陈旧二进制：%s" % reason, file=sys.stderr)
                print("[WARN] --allow-stale-binary 已显式放行；下面的结论**不是**当前源码的结论。",
                      file=sys.stderr)
            else:
                print("[FAIL] 拒绝在陈旧二进制上跑测试：%s" % reason, file=sys.stderr)
                print("[FAIL] 请跑 tools\\test.bat（它先 build.bat 再跑本脚本；构建失败时一行 "
                      "Ran N tests 都不会有）。", file=sys.stderr)
                print("[INFO] 确有必要时才用 --allow-stale-binary 显式放行。", file=sys.stderr)
                return 2
        else:
            print("[INFO] 陈旧检查通过：%s" % reason)
    # 测试通过这个环境变量拿到被测 CLI，不猜路径。
    os.environ["MMDM_EXE"] = mmdm

    sys.path.insert(0, HERE)
    suite = unittest.defaultTestLoader.discover(HERE, pattern=args.pattern, top_level_dir=HERE)

    if args.list:
        names = []
        for group in suite:
            for case in group:
                names.append(str(case))
        print("\n".join(names))
        print("[INFO] %d 个用例" % len(names))
        return 0

    print("[INFO] mmdm = %s" % mmdm)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    n_run = result.testsRun
    n_bad = len(result.failures) + len(result.errors)
    # 票 01：skip 普查在**两种结局**下都要打印（失败时更需要知道哪些根本没跑）。
    for line in skip_census(result):
        print(line)
    if result.wasSuccessful():
        print("[OK] %d 个用例全部通过" % n_run)
        return 0
    print("[FAIL] %d 个用例，%d 个失败/出错" % (n_run, n_bad))
    return 1


if __name__ == "__main__":
    sys.exit(main())
