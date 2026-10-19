#!/usr/bin/env python3
"""构建图与陈旧二进制守卫：被测的 exe 是不是当前配置的产物、有没有比它的输入旧。

它是 tests/run_all.py 拆出来的一层；run_all.py 是入口，把这些名字原样再导出，
所以 `import run_all` 看到的表面与拆分之前一样。
"""
import os
import shutil
import subprocess
import time


NON_BUILD_SUFFIXES = (".md",)
BUILD_DESCRIPTION_NAMES = ("cmakelists.txt",)
BUILD_DESCRIPTION_SUFFIXES = (".cmake",)
NINJA_STAMP = "build.ninja"

SOURCE_DIR_OWNERS = {
    #   这张表按**构建图**逐格判等（见 tests/test_run_all_stale_guard.py 的目录普查）：一个 exe 的图里
    #   出现哪个 src/<目录>，就登记在哪个目录名下 —— 它是**事实**，不是期望值。
    #
    #   三个器械（motion_edit_invoke_identity_test、operator_answer_carries_data_test 与
    #   operators_install_test）要的是**完整的产品注册表**，所以它们链组合根 mmdm_registration；组合根
    #   链每一个模块，于是这三个的图里从此有全部模块目录。反向那一半照样成立：**库里一格 src/gui 都
    #   没有**，所以"命令行那个程序的图里没有一格界面层"仍然是构建图说了算的，不是靠纪律。
    "bake": ("mmdm.exe", "mmdm_gui.exe", "motion_edit_invoke_identity_test.exe",
             "operator_answer_carries_data_test.exe", "operators_install_test.exe"),
    #   三个器械都读得到 src/cli 里的一份头（前两个照 mmdm.exe 的配方编前端那几个源文件，同时经控制
    #   端口那一层读到解释器那一份声明；第三个只看算子层那几个头，经 mmdm_session 读到它们）。
    "cli": ("mmdm.exe", "mmdm_gui.exe", "motion_edit_invoke_identity_test.exe",
            "operator_answer_carries_data_test.exe", "operators_install_test.exe"),
    "control": ("mmdm.exe", "mmdm_gui.exe", "motion_edit_invoke_identity_test.exe",
                "operator_answer_carries_data_test.exe", "operators_install_test.exe"),
    "core": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe",
             "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe",
             "operator_answer_carries_data_test.exe", "session_state_shape_test.exe",
             "operators_install_test.exe"),
    "eval": ("mmdm.exe", "motion_sampler_key_order_test.exe", "motion_edit_invoke_identity_test.exe",
             "mmdm_gui.exe", "operator_answer_carries_data_test.exe", "session_state_shape_test.exe",
             "operators_install_test.exe"),
    "export": ("mmdm.exe", "mmdm_gui.exe", "motion_edit_invoke_identity_test.exe",
               "operator_answer_carries_data_test.exe", "operators_install_test.exe"),
    "fixtures": ("mmdm.exe", "mmdm_io_selftest.exe", "mmdm_gui.exe",
                 "motion_edit_invoke_identity_test.exe", "operator_answer_carries_data_test.exe",
                 "operators_install_test.exe"),
    #   src/gui 只由**窗口那个程序**读：两个预览名字与"这一会话缺省跑哪一份"住在会话那一侧
    #   （session/session_state.h，票 04 从算子层搬过去的），所以命令行那个程序与那三个器械的图里
    #   一格 gui 都没有 —— "下面那一层不读界面层"这件事因此是构建图说了算的，不是靠纪律。
    "gui": ("mmdm_gui.exe",),
    "io": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe",
           "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe",
           "operator_answer_carries_data_test.exe", "session_state_shape_test.exe",
           "operators_install_test.exe"),
    #   src/operators 是算子 API 那个**叶子库**（票 04）：每一个实现库都链它，于是它出现在每一个
    #   exe 的图里 —— 这一格是所有格子里唯一"每一台都读"的那一个，读它的是库图那条判据
    #   （tests/test_143_the_operator_api_is_a_leaf.py）。
    "operators": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe",
                  "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe",
                  "operator_answer_carries_data_test.exe", "session_state_shape_test.exe",
                  "operators_install_test.exe"),
    "physics": ("mmdm.exe", "motion_sampler_key_order_test.exe", "motion_edit_invoke_identity_test.exe",
                "mmdm_gui.exe", "operator_answer_carries_data_test.exe", "session_state_shape_test.exe",
                "operators_install_test.exe"),
    #   组合根（一张模块表 + 一个安装入口）：两个前端与那三个要完整注册表的器械都链它。它不进
    #   MMDM_MODULE_LIBS，所以"哪些 exe 读它"这条事实只由各自那一行链接行说。
    "registration": ("mmdm.exe", "mmdm_gui.exe", "motion_edit_invoke_identity_test.exe",
                     "operator_answer_carries_data_test.exe", "operators_install_test.exe"),
    #   票 03 起 motion_edit_invoke_identity_test 也读 src/report：它链了 mmdm_session，而那一层链
    #   mmdm_report（世界起点那份来源摘要住在那里）。票 04 起 session_state_shape_test 也读它：它
    #   链的就是 mmdm_session（那份形状与它唯一的序列化点现在住在那一层里）。
    "report": ("mmdm.exe", "mmdm_gui.exe", "operator_answer_carries_data_test.exe",
               "motion_edit_invoke_identity_test.exe", "operators_install_test.exe",
               "session_state_shape_test.exe"),
    #   票 04 起 src/runtime 里多了一条算子（version）：它与数据根、Python 家目录同住一个模块，
    #   所以"哪些 exe 读它"没有变。
    "runtime": ("mmdm.exe", "mmdm_gui.exe", "motion_edit_invoke_identity_test.exe",
                "operator_answer_carries_data_test.exe", "operators_install_test.exe"),
    #   src/session 是**会话实现那个不链 Qt 的库**。它挂在两个程序共用的模块库列表上，所以它与
    #   mmdm.exe / mmdm_gui.exe 同进同出；三个器械经组合根（它链每一个模块）与 mmdm_control 也读它 ——
    #   "产品注册表有哪几个内部入口"那一侧的期望值本来就住在这里（beat_schedule 之类的器械算子）。
    #   票 04 起它还装着会话状态那一份形状、会话动作那张声明表与摘要算子的实现，所以
    #   session_state_shape_test 也读它（那台器械只要这一层：它不链组合根）。
    "session": ("mmdm.exe", "mmdm_gui.exe", "operator_answer_carries_data_test.exe",
                "motion_edit_invoke_identity_test.exe", "operators_install_test.exe",
                "session_state_shape_test.exe"),
    #   src/cpu_render 是渲染那一侧的**声明**（交错顶点格式：位置、法线、材质色的九个 float）。它挂在
    #   模块库列表上，所以两个程序与那几个链组合根的器械都与它同进同出；装配（src/session）读它，
    #   所以会话那一份的输入里也有它。这一格是事实：谁真的拿到它，只看谁的那条链接行。
    "cpu_render": ("mmdm.exe", "mmdm_gui.exe", "motion_edit_invoke_identity_test.exe",
                   "operator_answer_carries_data_test.exe", "operators_install_test.exe",
                   "session_state_shape_test.exe"),
    #   src/render 是 render_frame 那一条与渲染器表的读者：产品模块，与两个程序同进同出；
    #   三个器械经组合根读它，session_state_shape_test 只链会话库所以不读它。
    "render": ("mmdm.exe", "mmdm_gui.exe", "motion_edit_invoke_identity_test.exe",
               "operator_answer_carries_data_test.exe", "operators_install_test.exe"),
}

NINJA_ENV = "MMDM_NINJA"
NINJA_FALLBACKS = (
    r"C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe",
    "ninja",
)
GRAPH_TIMEOUT_SECONDS = 120


def find_ninja():
    tried = []
    for candidate in (os.environ.get(NINJA_ENV),) + NINJA_FALLBACKS:
        if not candidate:
            tried.append("$%s (not set)" % NINJA_ENV)
            continue
        resolved = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        tried.append("%s -> %s" % (candidate, resolved or "not found"))
        if resolved and os.path.isfile(resolved):
            return resolved, tried
    return None, tried


def can_be_started(path):
    """这个文件能不能交给系统去起：Windows 只认映像（MZ 头）与 cmd 能读的 .cmd/.bat 脚本。

    为什么要先看这一眼：把一个**不是映像**的文件交给系统加载器，Windows 会弹一个模态框
    （「不支持的 16 位应用程序」，Wow64 Emulation Layer 事件 1109），无人值守的整跑就停在那儿
    等人点确定。与 tools/pinned_python.py 的 is_a_windows_image() 同源的理由，判的对象不同
    （那边是解释器，这里是 ninja）。**脚本不是映像但能起**：Windows 的 CreateProcess 见到
    .cmd/.bat 会拿 cmd 去读它，所以两者都放行。别的平台没有这一步。
    """
    if os.name != "nt":
        return True
    if os.path.splitext(path)[1].lower() in (".cmd", ".bat"):
        return True
    try:
        with open(path, "rb") as handle:
            return handle.read(2) == b"MZ"
    except OSError:
        return False


NINJA_STDOUT_NOISE = ("Active code page:",)


def ninja_stdout_lines(text):
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith(NINJA_STDOUT_NOISE):
            yield line


def ninja_node_path(build_dir, name):
    return os.path.normcase(os.path.normpath(os.path.join(build_dir, name)))


def is_under(path, directory):
    path = os.path.normcase(os.path.normpath(path))
    directory = os.path.normcase(os.path.normpath(directory))
    return path.startswith(directory + os.sep)


class BuildGraph(object):
    def __init__(self, build_dir, ninja=None, runner=None, timeout=GRAPH_TIMEOUT_SECONDS):
        self.build_dir = os.path.abspath(build_dir) if build_dir else None
        self.runner = runner or subprocess.run
        self.timeout = timeout
        if ninja is None:
            self.ninja, self.ninja_tried = find_ninja()
        else:
            self.ninja, self.ninja_tried = ninja, ["%s (given explicitly)" % ninja]
        self.tried = []
        #   **这一次问不到**：那次尝试（真的去起 ninja）失败了 —— 超时或起不来。它与 tried 那三条
        #   **前判**（ninja 找不到 / 构建目录不在 / 那个文件不能起）分开：那三条是环境的事实，
        #   照旧走保守模式；这一条是「我们试了、它没答」，谁也不许把它降级成「图不可用」（票 load/03）。
        self.attempt_failures = []
        self._inputs = {}
        self._deps = None
        self._deps_note = None
        self._targets = None

    def _run(self, args):
        if not self.ninja:
            self.tried.append("ninja not found (tried: %s)" % "; ".join(self.ninja_tried))
            return None
        if not self.build_dir or not os.path.isdir(self.build_dir):
            self.tried.append("build directory does not exist: %r" % (self.build_dir,))
            return None
        if not can_be_started(self.ninja):
            self.tried.append(
                "ninja is not a program that can be started: %s (it has neither a Windows image"
                " header nor a .cmd/.bat body; it is refused here instead of being started, because"
                " handing it to the system loader puts a modal dialog in the middle of an unattended"
                " run)" % self.ninja)
            return None
        command = [self.ninja, "-C", self.build_dir] + list(args)
        self.tried.append(" ".join(command))
        try:
            return self.runner(command, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            #   超时**不再被吞掉**（票 load/03）：它是「这一次没证出来」的具名理由，交给整跑记未判定。
            #   为什么不重试：这一族要的正是「不看机器给不给面子」，一次问不到就是没证出来。
            self.note_attempt_failure("%s did not answer within %gs" % (" ".join(command), self.timeout),
                                      exc)
            return None
        except OSError as exc:
            self.note_attempt_failure("%s could not be started" % " ".join(command), exc)
            return None
        except subprocess.SubprocessError as exc:
            self.note_attempt_failure("%s could not be run" % " ".join(command), exc)
            return None

    def note_attempt_failure(self, what, exc):
        """记一次**试过了、没问到**：具名理由进 attempt_failures，也留在 tried 里（那句话照旧要说）。"""
        reason = "%s (%s: %s)" % (what, type(exc).__name__, exc)
        self.attempt_failures.append(reason)
        self.tried.append(reason)

    def unproven(self):
        """**这一次没证出来**的具名理由（没有就问到了）：问构建图的某一次尝试失败了。

        它与那三条**前判**（ninja 找不到 / 构建目录不在 / 那个文件不能起）不同类：那三条说的是这台
        机器上**没有**能问的东西（照旧走保守模式，判词照旧点名），而这里是**问的时候它没答**——
        机器越忙这件事越容易发生。它绝不许静默降级成「图不可用 ⇒ 保守判断」：那样守卫就失去牙
        （证不出 = 可能假绿）。所以它往上传给整跑，由整跑记成**未判定**并带上这一句与试过的路径。
        """
        return "; ".join(self.attempt_failures)

    def tried_text(self):
        """这次问图试过哪些东西：候选（ninja 从哪来）与真的执行过的每一条命令，同一处拼法。"""
        return " | ".join(list(self.ninja_tried) + list(self.tried))

    @staticmethod
    def _first_line(text):
        for line in ninja_stdout_lines(text):
            if line.strip():
                return line.strip()
        return ""

    def deps_map(self):
        if self._deps is None:
            proc = self._run(["-t", "deps"])
            if proc is None or proc.returncode != 0:
                self._deps = {}
                self._deps_note = "ninja -t deps is unavailable (rc=%s %s)" % (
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
        if self._targets is None:
            proc = self._run(["-t", "targets", "all"])
            if proc is None or proc.returncode != 0:
                self._targets = set()
            else:
                self._targets = {line.split(": ", 1)[0].strip()
                                 for line in ninja_stdout_lines(proc.stdout) if line.strip()}
        return self._targets

    def mentions(self, name):
        stem = os.path.splitext(name)[0].lower()
        for node in self.target_nodes():
            tail = node.replace("/", "\\").split("\\")[-1].strip().lower()
            if tail in (name.lower(), stem) or tail == stem + ".dir":
                return True
        return False

    def inputs_for(self, target):
        if target in self._inputs:
            return self._inputs[target]
        proc = self._run(["-t", "inputs", target])
        if proc is None:
            result = ("unavailable", set(),
                      "cannot run ninja (%s)" % (self.tried[-1] if self.tried else "unknown reason"))
        elif proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            if "unknown target" not in blob:
                result = ("unavailable", set(),
                          "ninja rc=%d: %s" % (proc.returncode, self._first_line(blob)))
            elif self.mentions(target):
                result = ("unavailable", set(),
                          "ninja -t inputs reports an unknown target, but the graph has a node with that name (%s) => the names do not line up, falling back to the conservative mode"
                          % self._first_line(blob))
            elif not self.target_nodes():
                result = ("unavailable", set(),
                          "ninja -t inputs reports an unknown target (%s), and the graph does not hold a single node"
                          "(is build.ninja empty / corrupted?) => falling back to the conservative mode" % self._first_line(blob))
            else:
                result = ("unknown-target", set(), self._first_line(blob))
        else:
            nodes = {ninja_node_path(self.build_dir, line.strip())
                     for line in ninja_stdout_lines(proc.stdout) if line.strip()}
            objects = [node for node in nodes if node.lower().endswith((".obj", ".o"))]
            deps, deps_note = self.deps_map()
            for node in list(nodes):
                nodes |= deps.get(node, set())
            if deps_note or (objects and not any(deps.get(node) for node in objects)):
                why = deps_note or ("ninja -t deps reports no dependency at all (e.g. .ninja_deps is missing)"
                                    "and the header ownership of %d .obj files is unknown" % len(objects))
                result = ("unavailable", set(), "ninja -t inputs works, but %s" % why)
            else:
                result = ("ok", nodes, "ninja -t inputs + -t deps = %d nodes" % len(nodes))
        self._inputs[target] = result
        return result


def guarded_binaries(mmdm, build_dir):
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
    for dirpath, _dirnames, filenames in os.walk(src_dir):
        for name in filenames:
            path = os.path.join(dirpath, name)
            if predicate is None or predicate(path):
                yield path


def newest_file(paths):
    newest_path, newest_mtime = None, None
    for path in paths:
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if newest_mtime is None or mtime > newest_mtime:
            newest_mtime, newest_path = mtime, path
    return newest_path, newest_mtime


FOREIGN_WARNING = ("[WARN] %s **is not a target of this build graph** (%s): it is most likely a leftover from "
                   "**a different configuration** (e.g. built once with Qt, the GUI is OFF this time), and this "
                   "configuration will never rebuild it => it **does not take part in the staleness verdict** and "
                   "it is not the thing under test: whichever module executed it, that module's verdict is void (recorded as \"not run\", never as \"passed\"). To put it back under the guard, build once with the same configuration; delete it if you no longer need it.")


def check_binary_staleness(binary, graph, src_dir, conservative_files):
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
    return path.lower().endswith(NON_BUILD_SUFFIXES)


def is_build_description(path):
    low = path.lower()
    return os.path.basename(low) in BUILD_DESCRIPTION_NAMES or low.endswith(BUILD_DESCRIPTION_SUFFIXES)


def is_build_input(path):
    return not is_documentation(path)


def newest_source_file(src_dir, predicate=None):
    if predicate is None:
        predicate = lambda _path: True   # noqa: E731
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
                newest_mtime, newest_path = mtime, path
    return newest_path, newest_mtime


def check_stale_binary(mmdm, src_dir, build_dir=None, graph=None, binaries=None):
    """-> (stale, reason, detail)；**调用方必须先读 detail["unproven"]**（票 load/03）。

    三种形状，不是两种：stale=True 是「证出了它陈旧」（拒跑）；stale=False 且 detail 里没有
    unproven 才是「证出了它不陈旧」；stale=False 而 detail["unproven"] 非空是**这一次没证出来**
    （问不到构建图）—— 那既不是陈旧也不是新鲜，谁都不许把它读成绿。
    """
    if not os.path.isdir(src_dir):
        return False, "src directory does not exist, skipping the staleness check", {"src_dir": src_dir, "checked": False}
    desc_path, desc_mtime = newest_source_file(src_dir, is_build_description)
    conservative_files = sorted(iter_source_files(
        src_dir, lambda path: is_build_input(path) and not is_build_description(path)))
    if not conservative_files and desc_path is None:
        return False, "no build inputs in the src directory (only docs left?), skipping the staleness check", {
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
    #   **没证出来 ≠ 图不可用**（票 load/03）：问图的某一次尝试失败（超时 / 起不来）时，这一趟
    #   整跑**没有**证出「被测的 exe 是这次配置的产物、也不比它的构建输入旧」这件事。它既不是
    #   「证明它陈旧」（那是 stale，上面那条路），也不是「证明了它新鲜」—— 所以它不许静默地落进
    #   保守模式（那会让守卫失去牙），而是把它具名交上去，由整跑记未判定（自己的退出码）。
    unproven = graph.unproven()
    if unproven:
        detail["unproven"] = (
            "this run did not prove that the binary under test is a product of the current configuration"
            " and is not older than its build inputs: the build graph could not be asked (%s); the graph"
            " was asked through: %s" % (unproven, graph.tried_text()))
        return False, detail["unproven"], detail
    foreign = [check for check in checks if check["mode"] == "foreign"]
    guarded = [check for check in checks if check["mode"] != "foreign"]
    detail["foreign"] = foreign
    detail["warnings"] = [FOREIGN_WARNING % (check["binary"], check["note"]) for check in foreign]
    stale_checks = [check for check in checks if check["stale"]]
    if stale_checks:
        parts = []
        for check in stale_checks:
            if check["mode"] == "graph":
                how = "build graph: %s" % check["note"]
            else:
                how = ("**build graph unavailable => conservative verdict (every non-doc file under src/ counts as an input)**:"
                       "graph_status=%s %s" % (check["graph_status"], check["note"]))
            parts.append("%s is older than its build inputs (%s): exe mtime=%s < %s mtime=%s"
                         % (check["binary"], how, fmt_time(check["mtime"]),
                            check["newest"], fmt_time(check["newest_mtime"])))
        reason = "; ".join(parts)
        if any(check["mode"] == "conservative" for check in stale_checks):
            reason += "; build graph tried: " + " | ".join(list(graph.ninja_tried) + list(graph.tried))
        return True, reason, detail
    oldest_binary_mtime = min((check["mtime"] for check in guarded), default=None)
    if desc_path is not None:
        if stamp_mtime is None:
            if oldest_binary_mtime is not None and oldest_binary_mtime < desc_mtime:
                reason = ("the binary under test is older than the build description, and there is no build/build.ninja to compare against (configure has never run):"
                          "exe mtime=%s < %s mtime=%s"
                          % (fmt_time(oldest_binary_mtime), desc_path, fmt_time(desc_mtime)))
                return True, reason, detail
        elif desc_mtime > stamp_mtime:
            reason = ("the build description is newer than build/build.ninja (the build description changed but configure+build has not run yet):"
                      "%s mtime=%s > %s mtime=%s"
                      % (desc_path, fmt_time(desc_mtime), stamp_path, fmt_time(stamp_mtime)))
            return True, reason, detail
    modes = sorted({check["mode"] for check in guarded})
    if not guarded:
        how = "this run has no binary under test that belongs to the **current configuration** (see the [WARN] above: none of them are in this build graph)"
    elif modes == ["graph"]:
        how = "build graph (ninja -t inputs + -t deps)"
    elif modes == ["conservative"]:
        how = "**build graph unavailable => conservative verdict** (every non-doc file under src/ counts as an input)"
    else:
        how = "mixed (each binary records its own mode: graph / conservative; see above)"
    summary = ", ".join(
        "%s%s mtime=%s" % (os.path.basename(check["binary"]),
                           "(foreign: not in this build graph, **no verdict**)" if check["mode"] == "foreign" else "",
                           fmt_time(check["mtime"]))
        for check in checks)
    reason = ("the build inputs of every **guarded** binary under test are not newer than it (%s; checked %s; only files under src/ are in scope; "
              "doc files *.md take no part in the verdict, the build description is consumed by build.ninja): %s"
              % (how, ", ".join(os.path.basename(check["binary"]) for check in checks), summary))
    if any(check["mode"] == "conservative" for check in checks):
        reason += "; build graph tried: " + " | ".join(list(graph.ninja_tried) + list(graph.tried))
    return False, reason, detail
def fmt_time(seconds):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))
