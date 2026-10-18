#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""没有界面层的前端上，界面层那些能力给一句**具名**的话。

判的是行为与集合，不判措辞：

* **出口那一面**：一个没有界面层的前端里 import mmdm_gui 在 import 期就失败，给的是**具名**的话
  （说清这个前端没有窗口那一层），而不是解释器那句 "No module named"；失败之后 import 后面那一句
  没跑（当场失败 = 那一条路什么都没做）。同一件事在那台**没有界面层**的宿主上由**同一段代码**说：
  那台宿主上跑脚本那条请求**真的跑**（跑脚本那一半是共享的），而这一段代码站到那个出口那一步时，
  拒绝落在**那一条能力**上 —— import 那一步当场失败、它后面那一句一个字都没跑，而**请求本身不是
  拒绝**（那一格是"跑了、判定否"：rc=1，不是 2）。
* **那句话只有一处出处**：那句"这个前端没有窗口那一层"在 src/ 里只写了一次（算子层那一句具名
  理由），界面层那个 Python 出口、用法文本、问人一个路径、上传账本这四个**回落**各自只报自己的名字。
* **同一件请求在几条前端上同码同句**：界面层自己那几条算子在**命令行脚本**那一面与**没有界面层的
  宿主**那一面给同一个码、同一句话 —— 而那句话是**注册表自己那句"没有这条算子"**：这一版程序里
  这两个名字**根本不存在**（不是"有，但这台没有那种能力"）。带界面层那一台的逐字相同（那台端口的
  run_operator 与同一个进程里那条 Python 出口，给的是**缺窗口**那一句）由 tests/test_135 的同一族
  判着 —— 两处合起来是四条前端，而两档的话各自点名。
* **要问路径那条动作自己收路径**：没有界面层的宿主上，收路径的动作给它路径就跑得通（真的装了模型、
  骨数不为 0），不给路径是那一份声明自己的拒绝（点名它声明里那个必填参数）—— 所以"要问路径"不是它
  的前提。

本模块一个窗口进程都不起（起的那台宿主是 mmdm.exe，命令行那几跑也是）：窗口那两条路上的读数由
tests/test_135 那两个进程给出，这里不重复起。

反证：把那一句在别处再抄一份 / 把两条前端里的一条那一句弄歪 / 拿一份"没有路径也跑了"的读数喂进去
⇒ 同一个判定必须红并点名（纯函数那一层喂坏读数；另加现场改产品那一趟，见收账）。
"""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                        # noqa: E402
import test_128_two_python_exports as two_exports      # noqa: E402 —— import 期那一次拒绝的读法只有那一份
import test_135_the_windowless_host_edits as windowless  # noqa: E402 —— 那台没有界面层的宿主只有一个客户端
#   算子面那几列（逐参数的名字与必填）问产品：取数口只有一处（tests/api_json_support）。
from api_json_support import operator_face  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
TMP = tmp_root.tmp_dir("t137-absent-interface-layer")

#: 那句"这个前端没有窗口那一层"的具名**事实**：判据按它读"说清了缺的是哪一层"，不抄整句话
#: （与 tests/test_128 的 LAYER_MARK 是同一个字，两处读的是同一件事）。
ABSENT_LAYER_MARK = two_exports.LAYER_MARK
#: 那一句在 src/ 里的**载体**：多一处、少一处、理由为空都红（每个载体都要说清为什么它可以带着它）。
FACT_CARRIERS = {
    "src/operators/registry.cpp":
        "算子层那一句具名理由的**唯一**实现：这句话就是从这里出去的（名字由调用方给）",
    "src/gui/python_ui_module.cpp":
        "界面层那个 Python 出口自己的模块文档：它说的是这个前端没有窗口那一层时 import 会怎样"
        "（散文，不是拒绝句，也不进任何答案）",
}
#: 那句话的四个**回落**：界面层交进来的东西这里没有时，各报自己的名字，措辞从上面那一处取。
FACT_SITES = {
    "src/cli/embedded_python_module.cpp": "界面层那个 Python 出口（import 期那一次）",
    "src/session/app_session.cpp": "用法文本（Help -> Usage 那条读数）",
    "src/session/app_session_load.cpp": "问人一个路径（对话框那一半）",
    "src/session/app_session_view.cpp": "上传账本（Viewport::uploads()）",
    "src/control/host_session_access.cpp":
        "宿主那一份会话访问里界面层那两条问法（问一句 / 要一个路径）的回落：没有视图时各报自己的名字",
}
#: 那一处实现的**函数名**：一个回落"从那一处来"读的就是它（每个回落各调一次）。
ONE_SOURCE = "missing_interface_layer_reason("
#: 界面层自己那几条算子的名字（唯一一处：tests/test_135 那一族；这里不抄一份）。
THE_WINDOWS_OWN_NAMES = windowless.THE_WINDOWS_OWN_NAMES
#: "这一版程序没有这条算子"那一句与"缺窗口"那一句的两个标记：判的是**说的是哪一件事**，不是措辞。
UNKNOWN_OPERATOR_MARK = windowless.UNKNOWN_OPERATOR_MARK
#: 拒绝那个码（全仓只有一份定义：算子层的退出码表）。
REFUSED_CODE = 2
#: 那一行标记（命令行那一面自己那个前缀；比的是剥掉它之后那句话本身）。
FAIL_MARK = "[FAIL] "
#: 那一段**在那台宿主上**跑的代码：站到界面层那个出口那一步。形状与命令行那一面**同一个** ——
#: import 那一步**不接住**那次失败，所以"它后面那一句没跑"是可判的。
HOST_IMPORT_PROBE = ("print('BEFORE')\n"
                     "import mmdm_gui\n"
                     "print('AFTER')\n")
#: 那一段脚本的结局：跑了、判定否（rc=1）。它不是"整条请求被拒"（那是 2）—— 拒绝落在那一条能力上。
IMPORT_STOPPED_CODE = 1


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def source_files():
    """src/ 下面每一个 .cpp / .h —— 与全仓那一份扫描面同一片（扫描器住在 tests/test_71）。"""
    found = []
    for base, _dirs, names in os.walk(os.path.join(ROOT, "src")):
        for name in names:
            if name.endswith((".cpp", ".h")):
                found.append(os.path.relpath(os.path.join(base, name), ROOT).replace("\\", "/"))
    return sorted(found)


def source_texts():
    return dict((rel, read(os.path.join(ROOT, rel.replace("/", os.sep)))) for rel in source_files())


def fold(text, limit=700):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def bare(line):
    text = (line or "").strip()
    return text[len(FAIL_MARK):] if text.startswith(FAIL_MARK) else text


def as_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def write_file(name, body):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


# ---- 那一句话的出处（纯函数：喂真读数必须绿，喂弄坏的读数必须红并点名） ----


def carries_the_fact(text):
    return ABSENT_LAYER_MARK in (text or "")


def carrier_problems(carriers, texts):
    """那句话的载体：**两个方向**都判（声明了却没带 / 带着却没声明）+ 理由非空。"""
    problems = []
    if not carriers:
        problems.append("no carrier is declared at all => this criterion judges nothing")
    for rel in sorted(carriers):
        if not str(carriers[rel] or "").strip():
            problems.append("%s: the reason is empty (every carrier of that sentence has to say why it"
                            " may carry it)" % rel)
        if rel not in texts:
            problems.append("%s: the declared carrier is not one of the files that were read" % rel)
        elif not carries_the_fact(texts[rel]):
            problems.append("%s: the declared carrier does not carry %r any more"
                            % (rel, ABSENT_LAYER_MARK))
    for rel in sorted(texts):
        if carries_the_fact(texts[rel]) and rel not in carriers:
            problems.append("%s: it carries %r and it is no declared carrier of that sentence (that"
                            " sentence has one source: the one in %s)"
                            % (rel, ABSENT_LAYER_MARK, sorted(FACT_CARRIERS)[0]))
    return problems


def site_problems(sites, texts):
    """四个回落**从那一处来**：各调那一个函数恰好一次，而且自己不再带着那句话。"""
    problems = []
    if len(sites) < 4:
        problems.append("only %d fallback(s) are declared => 'every fallback borrows it' judges nothing"
                        % len(sites))
    for rel in sorted(sites):
        text = texts.get(rel)
        if text is None:
            problems.append("%s: the declared fallback is not one of the files that were read" % rel)
            continue
        calls = text.count(ONE_SOURCE)
        if calls != 1:
            problems.append("%s (%s): it asks that one place %s%d time(s); every fallback asks it exactly"
                            " once" % (rel, sites[rel], ONE_SOURCE, calls))
        if carries_the_fact(text):
            problems.append("%s (%s): it carries %r itself, so that sentence has a second source"
                            % (rel, sites[rel], ABSENT_LAYER_MARK))
    return problems


# ---- 出口那一面与那一台宿主（纯函数那一半） ----


def absent_exit_problems(returncode, stdout, stderr):
    """命令行那个脚本入口里 import mmdm_gui：当场失败 + 具名的话（读法只有一份，住 test_128）。"""
    return two_exports.import_refusal_problems(returncode, stdout, stderr)


def host_exit_problems(answer):
    """没有界面层的那台宿主上，脚本站到那个出口那一步的读数。

    判两件事：① **请求本身不是拒绝** —— 那条请求真的跑了（跑脚本那一半是共享的），拒绝落在**那一条
    能力**上；② 那一步给的是**同一句具名的话**（点名那个模块、点名缺的是哪一层，而不是解释器自己那句
    "No module named"），而且它后面那一句一个字都没跑。
    """
    problems = []
    if answer.get("refused"):
        problems.append("the whole request was refused on a host with no interface layer (exit_code=%r):"
                        " the refusal has to land on that one capability, not on the request: %s"
                        % (answer.get("exit_code"), fold(answer.get("refusal") or answer.get("text"))))
    code = as_int(answer.get("exit_code"), -1)
    if code != IMPORT_STOPPED_CODE:
        problems.append("a script whose import of the interface layer's exit failed answered exit_code=%r"
                        " (ran, judged no: %d): %s"
                        % (answer.get("exit_code"), IMPORT_STOPPED_CODE, fold(answer.get("text"))))
    text = answer.get("text") or ""
    if "BEFORE" not in text:
        problems.append("the script's first line did not run, so 'the import failed' cannot be told apart"
                        " from 'nothing ran': %s" % fold(text))
    if "AFTER" in text:
        problems.append("the line after that import ran: the failure is not at import time: %s" % fold(text))
    sentence = (text or "") + "\n" + (answer.get("traceback") or "")
    if two_exports.NOT_FOUND_MARK in sentence:
        problems.append("that failure says %r, which is the interpreter's own 'no such name' sentence: it"
                        " cannot tell a misspelled name from 'this version has no such layer': %s"
                        % (two_exports.NOT_FOUND_MARK, fold(sentence)))
    if "mmdm_gui" not in sentence:
        problems.append("that failure does not name the module that is not here: %s" % fold(sentence))
    if ABSENT_LAYER_MARK not in sentence:
        problems.append("that failure does not say which layer this front end has not got (the named fact"
                        " %r): %s" % (ABSENT_LAYER_MARK, fold(sentence)))
    return problems


def nothing_done_problems(before, after):
    """拒绝 = 什么都没做：那几格在拒绝前后逐格相同。"""
    problems = []
    if not before:
        problems.append("the session state was empty => 'nothing was done' judges nothing")
    for key in sorted(set(before) | set(after)):
        if before.get(key) != after.get(key):
            problems.append("a refusal moved the session's %r: %r -> %r"
                            % (key, before.get(key), after.get(key)))
    return problems


def path_taking_problems(with_path, without_path, after, required_param):
    """收路径的那条动作**自己收路径**：给了路径真的跑起来，不给路径是声明自己那句拒绝。"""
    problems = []
    if as_int(with_path.get("exit_code"), -1) != 0 or not with_path.get("ok"):
        problems.append("the action that takes a path did not run with an explicit path (exit=%r ok=%r):"
                        " %s" % (with_path.get("exit_code"), with_path.get("ok"),
                                 fold(with_path.get("refusal") or with_path.get("text") or "<nothing>")))
    if as_int(after.get("bones"), 0) < 1:
        problems.append("after that action the session still holds no model (bones=%r): 'the action really"
                        " ran' judges nothing" % after.get("bones"))
    code = as_int(without_path.get("exit_code"), -1)
    if code != REFUSED_CODE:
        problems.append("the same action without a path answered exit_code=%r (a refusal means nothing was"
                        " done: %d): %s"
                        % (without_path.get("exit_code"), REFUSED_CODE,
                           fold(without_path.get("refusal") or without_path.get("text") or "<nothing>")))
    sentence = without_path.get("refusal") or without_path.get("text") or ""
    if required_param and required_param not in sentence:
        problems.append("that refusal does not name the parameter this row declares as required (%r): %s"
                        % (required_param, fold(sentence)))
    return problems


# ---- 现场：一台没有界面层的宿主（mmdm.exe）上把那几格一次读完 ----

#: 命令行那一面的探针：每一行一条读数（那一句自己带出来；行名从声明表读，不在这里抄）。
CAPABILITY_PROBE = ("import mmdm\n"
                    "CASES = %r\n"
                    "for _name, _params in CASES:\n"
                    "    try:\n"
                    "        mmdm.invoke_operator(_name, **_params)\n"
                    "        print('RAN', _name, ':: 0 ::')\n"
                    "    except BaseException as exc:\n"
                    "        print('SAID', _name, '::', getattr(exc, 'exit_code', '<none>'), '::',"
                    " str(exc))\n")


def table_rows():
    """表里那几行（读法只有一处：tests/test_124 的 parse_rows —— 这一族不拿那份源码的路径）。"""
    return windowless.parse_rows()


def wanted_names():
    """这一族要问的那几个名字：界面层自己那几条（哪一版程序有它们由链接决定）。"""
    return sorted(THE_WINDOWS_OWN_NAMES)


def required_params_of(rows, name):
    """这一行那条算子的**必填**参数：问产品（机读出口把那个参数报成 required=True）。"""
    if not any(item["name"] == name and item["face"] for item in rows):
        return []
    entry = operator_face().get(name)
    if entry is None:
        return []
    return [str(param.get("name", "")) for param in entry.get("params") or [] if param.get("required")]


class TheFrontEndWithNoInterfaceLayerReadings(object):
    """这一趟的读数：一次命令行脚本入口、一台没有界面层的宿主（起、问、收）、两条前端上那几行。"""

    cache = None

    @classmethod
    def readings(cls):
        if cls.cache is not None:
            return cls.cache
        os.makedirs(TMP, exist_ok=True)
        rows = table_rows()
        wants = wanted_names()
        if not wants:
            raise AssertionError("this criterion names no operator of the interface layer => it would"
                                 " spin on nothing")
        #   出口那一面（命令行那个脚本入口：这一路上没有会话）。
        imported = run_mmdm("-b", "--python", write_file("import_probe.py",
                                                        "print('BEFORE')\n"
                                                        "import mmdm_gui\n"
                                                        "print('AFTER')\n"))
        #   命令行那一面上的那几行（同一件请求，另一条前端）。
        probe = write_file("capability_probe.py",
                           CAPABILITY_PROBE % [[name, windowless.params_for(name)] for name in wants])
        cli = run_mmdm("-b", "--python", probe)
        cli_rows = {}
        for line in (cli.stdout or "").splitlines():
            parts = line.split(" :: ", 2)
            if len(parts) != 3 or not parts[0].startswith(("RAN ", "SAID ")):
                continue
            verdict, name = parts[0].split(" ", 1)
            cli_rows[name] = (0 if verdict == "RAN" else as_int(parts[1], -1), bare(parts[2]))
        #   没有界面层的那台宿主：控制臂 -> 那几行 -> 同一份状态 -> 那一段站到出口那一步的脚本 ->
        #   收路径的那条动作。
        host = windowless.WindowlessHost("t137-absent-interface-layer").start()
        try:
            control = host.action("state")
            before = windowless.state_of(control)
            refused = dict((name, host.action(name, windowless.params_for(name))) for name in wants)
            after = windowless.state_of(host.action("state"))
            script = host.ask({"op": "run_script", "script": HOST_IMPORT_PROBE})
            script_after = windowless.state_of(host.action("state"))
            with_path = host.action("open_model", {"path": MODEL})
            model_state = windowless.state_of(host.action("state"))
            without_path = host.action("open_model", {})
        finally:
            host.stop()
        cls.cache = {
            "rows": rows,
            "wanted_names": wants,
            "import": imported,
            "cli_rows": cli_rows,
            "control": control,
            "before": before,
            "refused": refused,
            "after": after,
            "run_script": script,
            "script_after": script_after,
            "with_path": with_path,
            "model_state": model_state,
            "without_path": without_path,
            "texts": source_texts(),
        }
        return cls.cache


class ThisFrontEndHasNoInterfaceLayerAtItsExitTest(unittest.TestCase):
    """出口那一面：命令行那个脚本入口上 import mmdm_gui 当场失败，那台宿主上的同一段代码也一样。"""

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        proc = cls.data["import"]
        print("[T137] import mmdm_gui on the command line front end: rc=%s :: %s"
              % (proc.returncode, fold(proc.stderr)))

    def test_the_import_fails_by_name_right_away_and_nothing_after_it_ran(self):
        proc = self.data["import"]
        problems = absent_exit_problems(proc.returncode, proc.stdout, proc.stderr)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))

    def test_the_same_sentence_is_read_at_import_time_on_the_host_with_no_interface_layer(self):
        problems = host_exit_problems(self.data["run_script"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_import_failure_did_nothing(self):
        problems = nothing_done_problems(self.data["after"], self.data["script_after"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_control_arm_runs_where_the_row_only_needs_the_session(self):
        #   对照臂：同一封请求形状下，只碰会话的那一行在那台宿主上跑（不是"什么都拒绝"）。
        self.assertEqual(as_int(self.data["control"].get("exit_code"), -1), 0,
                         "the state row was refused on the host with no interface layer: %s"
                         % fold(self.data["control"].get("refusal") or ""))

    def test_the_interpreter_sentence_and_a_toothless_refusal_turn_it_red_and_name_it(self):
        #   反证（纯函数那一层）：把这两面各弄坏一处，同一个判定必须红并点名。
        problems = absent_exit_problems(1, "BEFORE\n", "ImportError: No module named 'mmdm_gui'\n")
        self.assertTrue(problems, "the interpreter's own no-such-name sentence passed for the named refusal")
        self.assertIn(two_exports.NOT_FOUND_MARK, "\n".join(problems))
        real = host_exit_problems(self.data["run_script"])
        self.assertEqual(real, [], "the control arm is red to begin with: %s" % real)
        #   那一台宿主上：（a）那句话弄歪成解释器自己那句 /（b）整条请求被拒（这一票之前的形状）/
        #   （c）import 后面那一句跑了 —— 三处都必须在同一个判定上红并点名。
        interpreter_sentence = host_exit_problems(dict(self.data["run_script"],
                                                       traceback="ImportError: No module named 'mmdm_gui'\n"))
        self.assertTrue(interpreter_sentence, "the interpreter's own no-such-name sentence passed on the"
                                             " host face too")
        self.assertIn(two_exports.NOT_FOUND_MARK, "\n".join(interpreter_sentence))
        whole_request = host_exit_problems(dict(self.data["run_script"], refused=True, exit_code=2,
                                                refusal="control_port: refusing: op 'run_script' needs the"
                                                        " session access a script is bound to"))
        self.assertTrue(whole_request, "a whole-request refusal (the shape this ticket takes away) stayed"
                                      " green")
        self.assertIn("the whole request was refused", "\n".join(whole_request))
        ran_on = host_exit_problems(dict(self.data["run_script"], text="BEFORE\nAFTER\n"))
        self.assertTrue(ran_on, "a reading where the line after the import ran stayed green")
        self.assertIn("AFTER", "\n".join(ran_on))


class TheSentenceHasOneSourceTest(unittest.TestCase):
    """那句话在 src/ 里只写了一次，四个回落各自从那一处取（结构那一半的读数）。"""

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        cls.texts = cls.data["texts"]
        carriers = [rel for rel in sorted(cls.texts) if carries_the_fact(cls.texts[rel])]
        print("[T137] %d of %d file(s) in src/ carry %r: %s"
              % (len(carriers), len(cls.texts), ABSENT_LAYER_MARK, carriers))

    def test_only_the_declared_carriers_carry_that_sentence(self):
        problems = carrier_problems(FACT_CARRIERS, self.texts)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_fallback_asks_that_one_place(self):
        problems = site_problems(FACT_SITES, self.texts)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_scan_covered_the_tree(self):
        self.assertGreaterEqual(len(self.texts), 150,
                                "only %d source file(s) were read: the scan missed whole directories"
                                % len(self.texts))
        for rel in sorted(FACT_SITES) + sorted(FACT_CARRIERS):
            self.assertIn(rel, self.texts, "%s was not in the scanned list" % rel)

    def test_a_second_copy_of_that_sentence_turns_it_red_and_names_the_file(self):
        #   反证（纯函数那一层）：往另一个源文件里再抄一份 ⇒ 载体那条判定必须红并点名那个文件。
        victim = "src/session/app_session.h"
        texts = dict(self.texts)
        self.assertFalse(carries_the_fact(texts[victim]), "the victim already carries the sentence")
        texts[victim] = texts[victim] + "\n// " + ABSENT_LAYER_MARK + "\n"
        problems = carrier_problems(FACT_CARRIERS, texts)
        self.assertTrue(problems, "a second copy of that sentence stayed green")
        self.assertIn(victim, "\n".join(problems))
        self.assertNotIn(victim, FACT_CARRIERS)

    def test_a_fallback_that_stops_borrowing_it_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层）：把某个回落换成自己写一份 ⇒ 出处那条判定必须红并点名。
        victim = sorted(FACT_SITES)[0]
        texts = dict(self.texts)
        patched = texts[victim].replace(ONE_SOURCE, "a_local_sentence(", 1)
        texts[victim] = patched + "\n// " + ABSENT_LAYER_MARK + "\n"
        self.assertNotEqual(texts[victim], self.texts[victim], "the counter-proof changed nothing")
        problems = site_problems(FACT_SITES, texts)
        self.assertTrue(problems, "a fallback that writes that sentence itself stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_an_empty_reason_turns_the_carrier_table_red_and_names_it(self):
        carriers = dict(FACT_CARRIERS)
        victim = sorted(carriers)[0]
        carriers[victim] = "   "
        problems = carrier_problems(carriers, self.texts)
        self.assertTrue(problems, "a carrier with an empty reason stayed green")
        self.assertIn(victim, "\n".join(problems))


def absence_problems(readings, rows):
    """那几条名字在两面上的读数：同码、同句，而那句话是"这一版没有这条算子"。

    readings[名字][前端] = (码, 那一句)。判的是**集合与行为**：那几条前端给的是不是同一个码、同一句
    话，每一句点不点得出它问的那个名字，以及它说的是哪一件事（"没有这条算子"，不是"缺窗口"）。
    """
    problems = []
    labels = sorted(set(label for row in readings for label in readings[row]))
    if len(labels) < 2:
        problems.append("only %d front end(s) were read => 'one code and one sentence everywhere' judges"
                        " nothing" % len(labels))
        return problems
    if not rows:
        problems.append("no name was read at all => this criterion judges nothing")
        return problems
    for row in sorted(rows):
        table = readings.get(row)
        if not table:
            problems.append("%s: this name was not read on any front end" % row)
            continue
        missing = [label for label in labels if label not in table]
        if missing:
            problems.append("%s: not read at %s" % (row, missing))
            continue
        codes = sorted(set(code for code, _sentence in table.values()))
        if codes != [REFUSED_CODE]:
            problems.append("%s: a name this version does not have is a refusal (exit code %d) on every"
                            " front end, and these answered %r"
                            % (row, REFUSED_CODE, dict((label, table[label][0])
                                                       for label in sorted(table))))
        sentences = sorted(set(sentence for _code, sentence in table.values()))
        if len(sentences) != 1:
            problems.append("%s: the front ends give different sentences: %r"
                            % (row, dict((label, fold(table[label][1], 200)) for label in sorted(table))))
            continue
        sentence = sentences[0]
        if not sentence:
            problems.append("%s: refused without one sentence naming it" % row)
            continue
        if UNKNOWN_OPERATOR_MARK not in sentence:
            problems.append("%s: that sentence does not say this version has no such operator: %r"
                            % (row, fold(sentence, 200)))
        if row not in sentence:
            problems.append("%s: that sentence does not name the entry the caller asked for: %r"
                            % (row, fold(sentence, 200)))
        if windowless.MISSING_WINDOW_MARK in sentence:
            problems.append("%s: that sentence says the window is missing, which is what a front end that"
                            " HAS the interface layer says: %r" % (row, fold(sentence, 200)))
    return problems


class TheSameRequestOnEveryFrontEndTest(unittest.TestCase):
    """界面层那几条算子：命令行脚本那一面与没有界面层那台宿主给同码、同句（"没有这条算子"）。"""

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        cls.rows = cls.data["wanted_names"]
        cls.readings = {}
        for row in cls.rows:
            cls.readings[row] = {
                "command-line-script": cls.data["cli_rows"].get(row, (-1, "<not read>")),
                "host-with-no-interface-layer": (
                    as_int(cls.data["refused"][row].get("exit_code"), -1),
                    cls.data["refused"][row].get("refusal") or ""),
            }
        print("[T137] %r at two front ends: %r"
              % (cls.rows, dict((row, dict((label, (code, fold(sentence, 120)))
                                           for label, (code, sentence) in sorted(table.items())))
                                for row, table in sorted(cls.readings.items()))))

    def test_the_names_this_criterion_asks_about_are_named_at_all(self):
        self.assertTrue(self.rows, "this criterion names no operator of the interface layer => it spins"
                                   " on nothing")
        others = [row["name"] for row in self.data["rows"]
                  if row["name"] not in THE_WINDOWS_OWN_NAMES]
        self.assertTrue(others, "the session declaration table came back empty => the two faces below"
                                " would judge nothing")

    def test_the_two_front_ends_give_one_code_and_one_sentence(self):
        problems = absence_problems(self.readings, self.rows)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_refusals_did_nothing_to_the_session(self):
        problems = nothing_done_problems(self.data["before"], self.data["after"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_front_end_with_another_sentence_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层）：把两条前端里的一条那一句弄歪 ⇒ 同码同句那条判定必须红并点名。
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        broken[row]["command-line-script"] = (broken[row]["command-line-script"][0],
                                              broken[row]["command-line-script"][1]
                                              + " (and this one words it differently)")
        problems = absence_problems(broken, self.rows)
        self.assertTrue(problems, "two different sentences on two front ends stayed green")
        self.assertIn(row, "\n".join(problems))

    def test_a_sentence_from_the_other_band_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层）：把"缺窗口"那一句（有界面层那一台的话）喂进来 ⇒ 必须红并点名。
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        sentence = "%s: refusing: this entry needs a window to run in and this call carries no" \
                   " interactive context at all (ctx == nullptr), so nothing was done" % row
        broken[row]["host-with-no-interface-layer"] = (REFUSED_CODE, sentence)
        problems = absence_problems(broken, self.rows)
        self.assertTrue(problems, "the 'the window is missing' sentence passed for 'this version has no"
                                  " such operator'")
        self.assertIn(row, "\n".join(problems))

    def test_one_front_end_with_another_code_turns_it_red_and_names_it(self):
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        broken[row]["host-with-no-interface-layer"] = (1, broken[row]["host-with-no-interface-layer"][1])
        problems = absence_problems(broken, self.rows)
        self.assertTrue(problems, "two different codes on two front ends stayed green")
        self.assertIn(row, "\n".join(problems))

    def test_a_name_that_started_working_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层）：那一跑不再被拒（"有，而且答出来了"）⇒ 也要红。
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        broken[row]["host-with-no-interface-layer"] = (0, "")
        problems = absence_problems(broken, [row])
        self.assertTrue(problems, "a name that stopped being absent stayed green")
        self.assertIn(row, "\n".join(problems))


class ThePathTakingActionTakesItsOwnPathTest(unittest.TestCase):
    """要问路径那条动作自己收路径：给了路径就跑得通，不给路径是声明自己那句拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        cls.row = "open_model"
        cls.required = required_params_of(cls.data["rows"], cls.row)
        print("[T137] %s declares %r as required; with a path: exit=%s bones=%s"
              % (cls.row, cls.required, cls.data["with_path"].get("exit_code"),
                 cls.data["model_state"].get("bones")))

    def test_the_declaration_names_the_path_it_takes(self):
        self.assertEqual(self.required, ["path"],
                         "%s does not declare exactly one required parameter named 'path': %r"
                         % (self.row, self.required))

    def test_it_runs_with_an_explicit_path_and_refuses_without_one(self):
        wanted = "--" + self.required[0] if self.required else ""
        problems = path_taking_problems(self.data["with_path"], self.data["without_path"],
                                        self.data["model_state"], wanted)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_refusal_that_swallowed_the_path_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层）：拿一份"没有路径也跑了"的读数喂进去 ⇒ 必须红并点名那个参数。
        problems = path_taking_problems(dict(self.data["with_path"], exit_code=0, ok=True),
                                        dict(self.data["without_path"], exit_code=0, refused=False,
                                             refusal=""), self.data["model_state"], "--path")
        self.assertTrue(problems, "'the action ran without a path' stayed green")
        self.assertIn("--path", "\n".join(problems))

    def test_a_session_with_no_model_turns_the_control_arm_red(self):
        problems = path_taking_problems(self.data["with_path"], self.data["without_path"], {}, "--path")
        self.assertTrue(problems, "a session that holds no model stayed green on the control arm")
        self.assertIn("bones", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
