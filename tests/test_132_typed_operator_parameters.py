#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起**两次**窗口进程，所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算（2）：一台离屏控制端口（同一个不合形状的输入经**端口**
#   与**窗口里的脚本**各跑一遍，两条执行路径各一次，外加"什么都没做"那两格读数与一次真的跑过），
#   加一次**脚本入口**（mmdm_gui python --script：不合形状的输入从一段脚本里逃出来，读的是**进程码**）。
#   命令行那一侧只起 mmdm.exe（几次：算子 / -b --python / --help / --api-json），不算窗口。
"""算子的参数写在类型签名里：参数表长出**类型位**，四条前端照它收或拒。

判的是行为与集合，不判措辞。要判的四件事：

* **每条算子的参数声明里读得到类型**：`--api-json` 的每个参数对象带 `type`，取值落在**那一份
  闭集**里（text / integer / number / switch / integers / numbers —— 这六个名字是这一版对外的承诺，
  所以它们是这一条判据的期望值，不是被测实现自己造的）。类型与**闭集**是两格：闭集非空的那些参数
  （例如 edit_pose 的 component）照样是那六个之一。
* **帮助与机读出口报的是同一个名字**：`mmdm --help <算子>` 参数表里的那一列与出口那一格**逐算子
  逐参数**相同，两个方向都点名（帮助里多一个名字 / 帮助没渲染一个参数 / 某一格类型不同）。
* **四条前端对同一个不合形状的输入给同一个结论**：同一个算子、同一个参数、同一段文本
  （`motion_set_key --frame abc`），命令行 / 脚本出口（execute）/ 窗口与探针（`python --script`，
  invoke）/ 控制端口（execute）四条路给出的**码相同（2）**、**那一句逐字相同**（各面自己的那一个
  `[FAIL]` 标记剥掉之后），而且那句点名了参数与它在声明里写着的那一类值。拒绝 = **什么都没做**：
  会话状态那一份文档一格不差、编辑数据的内容摘要一个字节不变。
  同一台窗口里两条路径（execute 与 invoke）答案**字面相同** —— 类型那一问排在分路之前。
* **Python 面不再把值一律字符串化**：收不下的值（list / dict / 对象 / 一张不是全数的表）被**具名
  拒绝**（`InvalidParamsError`、`exit_code == 2`、那一句点名参数与"拿到的是哪一类"），而不是被
  `str()` 成一个"差不多能用"的文本；收得下的原生值照样写成那一段规范文本，而"写对了"这件事由
  **同一份产品**判：`preroll=[0,0]`（原生值）与 `preroll='0,0'`（规范写法）与命令行上的
  `--preroll 0,0` 三次跑出的报告逐字节相同。

产品那一侧的反证是**现场改一处产品源码再构建**（不是这条判据里的开关）：把 Python 面的值转换改回
"一律 str()" ⇒ 上面第四条那几条红；把 `motion_set_key` 的 `frame` 类型改成 `text` ⇒ 上面第三条
那几条红。纯函数那一层各自还有一条喂坏读数的臂（见每个类里那条 `..._turns_it_red_and_names...`）。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import gui_environment   # noqa: E402
from test_92_control_port import Port               # noqa: E402 —— 控制端口那条缝的客户端只有这一份
import hashing                                      # noqa: E402 —— 全仓唯一那份 sha256 实现（tools/hashing.py）
import tmp_root                                     # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t132-typed-params")

#: 这一版**类型位**的闭集（承诺）：出口报的名字落在它里面，拒绝那一句里出现的也是它。
TYPE_NAMES = ("text", "integer", "number", "switch", "integers", "numbers")

#: 同一个不合形状的输入，四条前端各跑一遍。`bone` 是必填文本、`frame` 是必填整数，而这一跑的
#: **值**是那段文本本身（"abc"）。形状那一问排在 flag 适用域与上下文之前 ⇒ 四条路都不需要模型 /
#: 一个现成的会话来走到它（这也是"类型与路径无关"那一条的观察点）。
CASE_OPERATOR = "motion_set_key"
CASE_PARAMS = {"bone": "head", "frame": "abc"}
CASE_PARAM = "frame"

#: 一条拒绝那一行的标记（`log_line(Fail, ...)` 的形状）与"拒绝"那个码（0 判过 / 1 跑了但判定否 /
#: 2 拒绝 / 3 没有这条入口）。
FAIL_MARK = "[FAIL] "
REFUSED_CODE = 2
INVALID_PARAMS_CLASS = "InvalidParamsError"


def setUpModule():
    #   这一模块自己的 scratch 只有一个落点（tmp_root 只算路径，不建目录）。
    os.makedirs(TMP, exist_ok=True)


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())[:limit]


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM] + list(argv), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def run_gui(*argv, timeout=900):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([environment.exe] + list(argv), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, cwd=ROOT, env=env)


def write_script(name, body):
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def bare(line):
    """那一行的标记剥掉：四条路各面自己的标记不带进比较（比的是那句话本身）。"""
    text = (line or "").strip()
    return text[len(FAIL_MARK):] if text.startswith(FAIL_MARK) else text


def fail_line_of(blob):
    for line in reversed((blob or "").splitlines()):
        if FAIL_MARK in line:
            return line[line.index(FAIL_MARK):]
    return ""


def exception_line_of(blob):
    """一次**未接住**的拒绝那一句：traceback 最后一行（`<模块>.<类>: <那一句>`）。

    那一段脚本自己还会印一行总结（"python script failed" / "entry 'python': the script itself
    concluded refused"）—— 那是**外围**那一层的话，不是拒绝本身。这里按 traceback 那一行取。
    """
    answer = ""
    for line in (blob or "").splitlines():
        head, sep, tail = line.partition(": ")
        if sep and head.endswith(("Error", "Exception")) and FAIL_MARK in tail:
            answer = tail.strip()
    return answer


def api_payload():
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("%s --api-json is not green (rc=%d): %s"
                             % (MMDM, proc.returncode, fold(proc.stdout + proc.stderr)))
    return json.loads(proc.stdout)


def declared_params(payload):
    """出口报的那一份参数表：{(算子, 参数): (type, required, takes_value)}。"""
    table = {}
    for entry in payload.get("operators") or []:
        for param in entry.get("params") or []:
            table[(str(entry.get("name")), str(param.get("name")))] = (
                str(param.get("type")), bool(param.get("required")), bool(param.get("takes_value")))
    return table


def help_param_table(text):
    """一条算子的帮助里那张参数表：{参数: (required?, takes_value?, type)}。

    形状住 src/cli/main.cpp：`--name <value>|(flag)` / `required|optional` / 类型名 / 说明。
    判据按空格切、只读前四格 —— 说明那一格里有什么，它一个字都不管。
    """
    table, seen = {}, False
    for line in text.splitlines():
        if line.strip() == "params:":
            seen = True
            continue
        if not seen:
            continue
        parts = line.split()
        if len(parts) < 4 or not parts[0].startswith("--"):
            continue
        if parts[1] not in ("<value>", "(flag)") or parts[2] not in ("required", "optional"):
            continue
        table[parts[0][2:]] = (parts[2] == "required", parts[1] == "<value>", parts[3])
    return table


# ---- 四条前端各一条读法：都交出 (码, 那一句) ----


def cli_reading():
    """命令行那条路：mmdm.exe 的算子入口（execute）。"""
    argv = []
    for key, value in sorted(CASE_PARAMS.items()):
        argv += ["--%s" % key, value]
    proc = run_mmdm(CASE_OPERATOR, *argv)
    return proc.returncode, bare(fail_line_of(proc.stdout + proc.stderr))


def python_export_reading():
    """脚本出口那条路：mmdm.exe -b --python（execute）。那一次拒绝**没被接住** ⇒ 读进程码。"""
    script = write_script("uncaught_param_refusal.py",
                          "import mmdm\n"
                          "mmdm.execute_operator(%r%s)\n"
                          % (CASE_OPERATOR,
                             "".join(", %s=%r" % (key, value)
                                     for key, value in sorted(CASE_PARAMS.items()))))
    proc = run_mmdm("-b", "--python", script)
    return proc.returncode, bare(exception_line_of(proc.stdout + proc.stderr))


def window_script_reading():
    """窗口与探针那条路：mmdm_gui python --script 里**未接住**的一次 invoke。"""
    script = write_script("window_param_refusal.py",
                          "import mmdm\n"
                          "mmdm.invoke_operator(%r%s)\n"
                          % (CASE_OPERATOR,
                             "".join(", %s=%r" % (key, value)
                                     for key, value in sorted(CASE_PARAMS.items()))))
    proc = run_gui("python", "--script", script)
    return proc.returncode, bare(exception_line_of(proc.stdout + proc.stderr))


def python_refusal_reading(code):
    """脚本出口那条路上一次**被接住的**调用 -> (类名, 码那一格, 那一句)。

    接住了才读得到类名与它的 `exit_code` 类属性；那一句用一对标记夹出来（不从一个 repr 里猜）。
    """
    script = write_script("caught_probe.py",
                          "import mmdm\n"
                          "try:\n"
                          "    %s\n"
                          "    print('RESULT ran')\n"
                          "except BaseException as exc:\n"
                          "    print('RESULT', type(exc).__name__, getattr(exc, 'exit_code', '<none>'),"
                          " '<<<', str(exc), '>>>')\n" % code)
    proc = run_mmdm("-b", "--python", script)
    for line in (proc.stdout or "").splitlines():
        if not line.startswith("RESULT "):
            continue
        head, _, tail = line.partition("<<<")
        parts = head.split()
        if parts[1] == "ran":
            return "ran", "<none>", ""
        text = tail[:tail.rindex(">>>")] if ">>>" in tail else tail
        return parts[1], parts[2], bare(text)
    raise AssertionError("the probe printed no RESULT line: %s" % fold(proc.stdout + proc.stderr))


def port_reading(port, context):
    """控制端口那条路：一封 run_operator 的答案（context 决定哪条执行路径）。"""
    answer = port.ask_json({"op": "run_operator", "operator": CASE_OPERATOR,
                            "params": dict(CASE_PARAMS), "context": context})
    return int(answer.get("exit_code", -1)), bare(str(answer.get("refusal") or "")), answer


def run_script_in(port, code):
    return port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})


def session_state(port):
    answer = port.ask_json({"op": "run_operator", "operator": "state", "params": {},
                            "context": "invoke"})
    data = answer.get("data")
    if not isinstance(data, dict):
        raise AssertionError("the state operator answered no data cell: %s" % fold(json.dumps(answer)))
    return data


def edit_digest(port):
    answer = port.ask_json({"op": "run_operator", "operator": "digest", "context": "invoke",
                            "params": {"scope": "edit_data", "frame": "None", "start_frame": "None",
                                       "preview": "None"}})
    data = answer.get("data")
    value = data.get("digest_value") if isinstance(data, dict) else None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise AssertionError("the edit-data digest was not computed: %s" % fold(json.dumps(answer)))
    return value


def run_in_script(port, code):
    """一段脚本在一个**有会话**的前端里跑一次：捕获那一行（`RESULT ...`）。"""
    answer = run_script_in(port, "try:\n"
                                 "    %s\n"
                                 "    print('RESULT ran')\n"
                                 "except BaseException as exc:\n"
                                 "    print('RESULT', type(exc).__name__, getattr(exc, 'exit_code',"
                                 " '<none>'), '<<<', str(exc), '>>>')\n" % code)
    for line in (answer.get("text") or "").splitlines():
        if not line.startswith("RESULT "):
            continue
        head, _, tail = line.partition("<<<")
        parts = head.split()
        if parts[1] == "ran":
            return "ran", "<none>", ""
        text = tail[:tail.rindex(">>>")] if ">>>" in tail else tail
        return parts[1], parts[2], bare(text)
    raise AssertionError("the script printed no RESULT line: %s" % fold(json.dumps(answer), 700))


# ---- 判据的读法（**纯函数**：喂真读数必须绿，喂弄坏的读数必须红并点名） ----


def same_conclusion_problems(readings, param, type_name):
    """四条前端同一个输入的结论：每一条都是拒绝（码 2）、那一句逐字相同、且点名参数与它那一类值。"""
    problems = []
    labels = sorted(readings)
    if len(labels) < 2:
        problems.append("only %d front end(s) were read => 'one conclusion everywhere' judges nothing"
                        % len(labels))
        return problems
    for label in labels:
        code, sentence = readings[label]
        if code != REFUSED_CODE:
            problems.append("%s: this value is refused with %d at every front end, this one answered %r"
                            " (%s)" % (label, REFUSED_CODE, code, sentence or "<no sentence>"))
            continue
        if not sentence:
            problems.append("%s: refused without one sentence naming it" % label)
            continue
        for needle in ("--" + param, type_name):
            if needle not in sentence:
                problems.append("%s: the refusal does not name %r (%r)" % (label, needle, sentence))
    codes = sorted(set(readings[label][0] for label in labels))
    if len(codes) != 1:
        problems.append("the front ends give different codes for one input: %r"
                        % dict((label, readings[label][0]) for label in labels))
    sentences = sorted(set(readings[label][1] for label in labels))
    if len(sentences) != 1:
        problems.append("the front ends give different sentences for one input: %r"
                        % dict((label, fold(readings[label][1], 200)) for label in labels))
    return problems


def kind_refusal_problems(name, code_text, sentence, param, type_name):
    """一次"值自己的种类收不下"的拒绝：那个类、码 2、点名参数与它那一类值。"""
    problems = []
    if name != INVALID_PARAMS_CLASS:
        problems.append("a value whose kind the declaration does not take has to be refused as"
                        " %s (the class of 'validate_params refused the call'), got %r"
                        % (INVALID_PARAMS_CLASS, name))
    if code_text != str(REFUSED_CODE):
        problems.append("that refusal carries exit_code=%r (a refusal means nothing was done: %d)"
                        % (code_text, REFUSED_CODE))
    for needle in ("--" + param, type_name):
        if needle not in (sentence or ""):
            problems.append("the refusal does not name %r (%r)" % (needle, sentence))
    return problems


def help_vs_exit_problems(declared, helped):
    """帮助那一列与出口那一格逐算子逐参数对账（两个方向都点名）。"""
    problems = []
    for (operator, param), (type_name, required, takes_value) in sorted(declared.items()):
        row = helped.get(operator, {}).get(param)
        if row is None:
            problems.append("the help of %s does not render the parameter %s at all" % (operator, param))
            continue
        if row[2] != type_name:
            problems.append("the help of %s renders --%s as %r and the exit declares %r"
                            % (operator, param, row[2], type_name))
        if row[0] != required or row[1] != takes_value:
            problems.append("the help of %s renders --%s as (required=%r, takes_value=%r) and the exit"
                            " declares (%r, %r)" % (operator, param, row[0], row[1], required, takes_value))
    for operator in sorted(helped):
        for param in sorted(helped[operator]):
            if (operator, param) not in declared:
                problems.append("the help of %s renders --%s and the exit declares no such parameter"
                                % (operator, param))
    return problems


def type_name_problems(declared):
    """每个参数那一格都得落在闭集里（**纯函数**：喂一份没写类型的声明必须红并点名）。"""
    problems = []
    if not declared:
        problems.append("the exit declares no parameter at all => this criterion judges nothing")
    for (operator, param), row in sorted(declared.items()):
        if row[0] not in TYPE_NAMES:
            problems.append("%s --%s carries type %r, which is not one of %r"
                            % (operator, param, row[0], list(TYPE_NAMES)))
    return problems


def sha256_of(path):
    return hashing.sha256_file(path)


class TheDeclarationCarriesATypeTest(unittest.TestCase):
    """出口那一份参数表：每个参数一个 `type`，取值落在那一份闭集里。"""

    @classmethod
    def setUpClass(cls):
        cls.payload = api_payload()
        cls.declared = declared_params(cls.payload)
        print("[T132] the exit declares %d parameter(s) over %d operator(s); the type names it uses: %r"
              % (len(cls.declared), len(cls.payload.get("operators") or []),
                 sorted(set(row[0] for row in cls.declared.values()))))

    def test_every_declared_parameter_carries_one_of_the_declared_type_names(self):
        problems = type_name_problems(self.declared)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_type_is_a_grid_of_its_own_not_a_copy_of_the_closed_values(self):
        #   类型与**闭集**是两格：闭集非空的参数（edit_pose 的 component 那一类）照样是那六个之一，
        #   而闭集那一格照旧报它自己那几个名字（两格不互相顶替）。
        problems = []
        closed = 0
        for entry in self.payload.get("operators") or []:
            for param in entry.get("params") or []:
                if not param.get("values"):
                    continue
                closed += 1
                if param.get("type") not in TYPE_NAMES:
                    problems.append("%s --%s has a closed value list and type %r"
                                    % (entry.get("name"), param.get("name"), param.get("type")))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(closed, "no parameter declares a closed value list => this pair judges nothing")

    def test_a_parameter_whose_type_is_outside_the_set_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层）：出口报一个闭集外的名字（或者干脆没报）⇒ 必须红并点名那个参数。
        broken = dict(self.declared)
        operator, param = sorted(broken)[0]
        broken[(operator, param)] = ("undeclared",) + broken[(operator, param)][1:]
        problems = type_name_problems(broken)
        self.assertTrue(problems, "a type name outside the declared set stayed green")
        self.assertIn(param, " ".join(problems))
        self.assertIn("undeclared", " ".join(problems))


class TheHelpRendersTheTypeTheExitDeclaresTest(unittest.TestCase):
    """同一个名字在帮助与机读出口上：帮助那一列**从那一处**渲染，不是第二份手抄的类型表。"""

    @classmethod
    def setUpClass(cls):
        cls.payload = api_payload()
        cls.declared = declared_params(cls.payload)
        cls.helped = {}
        for entry in cls.payload.get("operators") or []:
            name = str(entry.get("name"))
            proc = run_mmdm("--help", name)
            if proc.returncode != 0:
                raise AssertionError("mmdm --help %s is not green (rc=%d): %s"
                                     % (name, proc.returncode, fold(proc.stdout + proc.stderr)))
            cls.helped[name] = help_param_table(proc.stdout)
        print("[T132] the help of %d operator(s) was read; %d parameter row(s) carry a type"
              % (len(cls.helped), sum(len(rows) for rows in cls.helped.values())))

    def test_every_operator_help_renders_the_type_the_exit_declares(self):
        problems = help_vs_exit_problems(self.declared, self.helped)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_readings_are_not_empty(self):
        self.assertTrue(self.declared, "the exit declares no parameter => the comparison spins on nothing")
        rows = [row for operator in self.helped for row in self.helped[operator].values()]
        self.assertTrue(rows, "no operator help rendered a parameter row at all")
        self.assertTrue(any(row[2] in TYPE_NAMES for row in rows),
                        "no help row carried a type name at all: %r" % rows[:5])

    def test_a_help_row_with_another_type_turns_it_red_and_names_the_parameter(self):
        #   反证（纯函数那一层）：把帮助表里某一格换掉 ⇒ 对账那一条必须红并点名那个参数。
        helped = dict((name, dict(rows)) for name, rows in self.helped.items())
        operator = sorted(helped)[0]
        param = sorted(helped[operator])[0]
        required, takes_value, type_name = helped[operator][param]
        helped[operator][param] = (required, takes_value, "text" if type_name != "text" else "switch")
        problems = help_vs_exit_problems(self.declared, helped)
        self.assertTrue(problems, "a help row with another type stayed green")
        self.assertIn(param, " ".join(problems))


class TheFourFrontEndsAgreeOnOneIllShapedValueTest(unittest.TestCase):
    """同一个不合形状的输入在四条前端上是同一个结论（同码同词），且拒绝 = 什么都没做。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = declared_params(api_payload())
        cls.type_name = cls.declared[(CASE_OPERATOR, CASE_PARAM)][0]
        cls.cli = cli_reading()
        cls.python_export = python_export_reading()
        cls.window_script = window_script_reading()
        cls.port = Port(label="t132-typed-params", env={})
        opened = run_script_in(cls.port,
                               "mmdm.invoke_operator('open_model', path=%r)\n"
                               "mmdm.invoke_operator('open_motion', path=%r)\n"
                               % (os.path.join(FIXTURES, "chain-pinned.pmx"),
                                  os.path.join(FIXTURES, "chain-pinned.vmd")))
        cls.session_opened = opened.get("exit_code") == 0
        cls.before = {"state": session_state(cls.port), "digest": edit_digest(cls.port)}
        cls.port_execute = port_reading(cls.port, "execute")
        cls.port_invoke = port_reading(cls.port, "invoke")
        cls.window_invoke = run_in_script(
            cls.port, "mmdm.invoke_operator(%r%s)"
            % (CASE_OPERATOR, "".join(", %s=%r" % (key, value)
                                      for key, value in sorted(CASE_PARAMS.items()))))
        cls.after = {"state": session_state(cls.port), "digest": edit_digest(cls.port)}
        readings = {"cli": cls.cli, "python-export": cls.python_export,
                    "window-script": cls.window_script, "port": cls.port_execute[:2]}
        print("[T132] one ill-shaped value (%s --%s %r) at four front ends: %r"
              % (CASE_OPERATOR, CASE_PARAM, CASE_PARAMS[CASE_PARAM],
                 dict((label, (code, fold(sentence, 160))) for label, (code, sentence)
                      in sorted(readings.items()))))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_four_readings_are_four_front_ends(self):
        self.assertEqual(self.cli[0], REFUSED_CODE, fold(str(self.cli), 300))
        self.assertEqual(self.window_script[0], REFUSED_CODE, fold(str(self.window_script), 300))
        self.assertEqual(self.python_export[0], REFUSED_CODE, fold(str(self.python_export), 300))
        self.assertTrue(self.port_execute[2], "the port gave no answer envelope")
        self.assertTrue(self.session_opened,
                        "'nothing was done' has to be read on a session that is really there")

    def test_the_four_front_ends_give_one_conclusion(self):
        readings = {"cli": self.cli, "python-export": self.python_export,
                    "window-script": self.window_script, "port": self.port_execute[:2]}
        problems = same_conclusion_problems(readings, CASE_PARAM, self.type_name)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_type_is_asked_before_the_execution_path_is_picked(self):
        #   同一台窗口、同一个输入、两条路（端口 execute / 窗口里的 invoke）：类型那一问排在分路
        #   之前 ⇒ 两封答案的那一句字面相同，窗口脚本那一次也一样。
        execute = self.port_execute[:2]
        invoke = self.port_invoke[:2]
        self.assertEqual(execute, invoke,
                         "the same value is answered differently on the two execution paths (the type has"
                         " to be asked before the path is picked): %r vs %r" % (execute, invoke))
        #   窗口里的脚本那一条路：接住之后读得到类名与它那一格 `exit_code`（与命令行同一个码）。
        self.assertEqual(self.window_invoke[0], INVALID_PARAMS_CLASS, fold(str(self.window_invoke), 300))
        self.assertEqual(self.window_invoke[1], str(REFUSED_CODE), fold(str(self.window_invoke), 300))
        self.assertEqual(self.window_invoke[2], invoke[1],
                         "the window's script entry answered %r and the port answered %r"
                         % (self.window_invoke[2], invoke[1]))

    def test_a_refused_value_did_nothing(self):
        #   `dirty` 那一格**不在这条判据里**：改编辑数据的算子，端口在调用**之前**就开一个事务
        #   （"一条请求 = 一步撤销"），而那个事务本身会把"有未保存的改动"那一格推上去 —— 它的写者
        #   是端口那条包装，不是这一次拒绝。编辑数据有没有动，由下面那一格**内容摘要**判（一个字节
        #   都不许变），它比一个布尔格硬。
        ignored = ("dirty",)
        problems = []
        cells = sorted(key for key in set(self.before["state"]) | set(self.after["state"])
                       if key not in ignored)
        if any(self.before["state"].get(key) != self.after["state"].get(key) for key in cells):
            differing = sorted(key for key in cells
                               if self.before["state"].get(key) != self.after["state"].get(key))
            problems.append("the refused runs moved the session state (cells that differ: %r)" % differing)
        if self.before["digest"] != self.after["digest"]:
            problems.append("the refused runs changed the edit data (%r -> %r)"
                            % (self.before["digest"], self.after["digest"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_front_end_answering_with_a_conversion_turns_it_red(self):
        #   反证（纯函数那一层）：把某一条读数换成"这值被收下、照写"的样子（= 静默转换那一档）
        #   ⇒ 同码同词那一条必须红并点名那个面。
        readings = {"cli": self.cli, "python-export": self.python_export,
                    "window-script": self.window_script, "port": self.port_execute[:2]}
        self.assertEqual(same_conclusion_problems(readings, CASE_PARAM, self.type_name), [],
                         "the positive control is not green => this counter-evidence proves nothing")
        quiet = dict((label, (0, "--%s taken as written" % CASE_PARAM)) for label in readings)
        problems = same_conclusion_problems(quiet, CASE_PARAM, self.type_name)
        self.assertTrue(problems, "front ends that accepted the value silently stayed green")
        self.assertIn("cli", " ".join(problems))
        self.assertIn(str(REFUSED_CODE), " ".join(problems))


class ThePythonFaceStopsStringifyingEverythingTest(unittest.TestCase):
    """收不下的值具名拒绝；收得下的原生值写成规范文本，且与命令行产出同一份产品。"""

    CASES = (
        ("a list for an integer",
         "mmdm.execute_operator('motion_set_key', bone='head', frame=['3'])", "frame", "integer"),
        ("a list for text",
         "mmdm.execute_operator('motion_set_key', bone=['head'], frame=3)", "bone", "text"),
        ("a dict for text",
         "mmdm.execute_operator('motion_set_key', bone={'a': 1}, frame=3)", "bone", "text"),
        ("a list that is not all numbers",
         "mmdm.execute_operator('physics_probe', synthetic='three-modes', preroll=[0, 'x'])",
         "preroll", "integers"),
        ("an empty list for a comma separated one",
         "mmdm.execute_operator('physics_probe', synthetic='three-modes', preroll=[])",
         "preroll", "integers"),
    )

    def test_every_one_of_them_is_a_named_refusal(self):
        problems = []
        for label, code, param, type_name in self.CASES:
            name, exit_code, sentence = python_refusal_reading(code)
            problems += ["%s: %s" % (label, problem)
                         for problem in kind_refusal_problems(name, exit_code, sentence, param, type_name)]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_value_whose_kind_the_type_takes_is_written_out_for_it(self):
        #   正控：原生值写出来的那一段规范文本与"自己写下来的那段文本"与命令行给的那一段，三条路
        #   跑出**同一份产品**（报告逐字节相同）—— 判的是"转换是忠实的"，不是措辞。
        cli_out = os.path.join(TMP, "conversion-cli.json")
        native_out = os.path.join(TMP, "conversion-native.json")
        textual_out = os.path.join(TMP, "conversion-text.json")
        proc = run_mmdm("physics_probe", "--synthetic", "three-modes", "--frames", "3", "--bones", "0",
                        "--preroll", "0,0", "--output", cli_out)
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        native = python_refusal_reading(
            "mmdm.execute_operator('physics_probe', synthetic='three-modes', frames=3, bones=0,"
            " preroll=[0, 0], output=%r)" % native_out)
        textual = python_refusal_reading(
            "mmdm.execute_operator('physics_probe', synthetic='three-modes', frames='3', bones='0',"
            " preroll='0,0', output=%r)" % textual_out)
        self.assertEqual(native[0], "ran",
                         "a native value of a kind the type takes was refused: %r" % (native,))
        self.assertEqual(textual[0], "ran", "the canonical spelling was refused: %r" % (textual,))
        self.assertTrue(os.path.isfile(native_out) and os.path.isfile(textual_out),
                        "one of the two script faces wrote no report at all")
        self.assertEqual(sha256_of(cli_out), sha256_of(native_out),
                         "the native value [0, 0] and the command line's 0,0 gave two different products")
        self.assertEqual(sha256_of(cli_out), sha256_of(textual_out),
                         "the canonical spelling gave a different product than the command line")

    def test_the_refusal_is_not_a_silent_conversion(self):
        #   旧行为是 str() 之后照跑（['head'] 会变成一根骨名）：那样一来这一跑会往下走，答案是别的
        #   结论。判的是**结论的分类**（具名拒绝 + 码 2），而且那一句里不许出现被 str() 过的值。
        name, exit_code, sentence = python_refusal_reading(
            "mmdm.execute_operator('motion_set_key', bone=['head'], frame=3)")
        self.assertEqual(name, INVALID_PARAMS_CLASS, sentence)
        self.assertEqual(exit_code, "2", sentence)
        self.assertNotIn("['head']", sentence,
                         "the refusal quotes a str()ed value => the conversion still happens somewhere")

    def test_the_invoke_path_refuses_the_same_value_the_same_way(self):
        #   同一个值在**另一条执行路径**（invoke）上也是同一个结论：类型那一问排在分路之前，
        #   所以两条路的类、码与那一句都相同。
        execute = python_refusal_reading("mmdm.execute_operator('motion_set_key', bone=['head'], frame=3)")
        invoke = python_refusal_reading("mmdm.invoke_operator('motion_set_key', bone=['head'], frame=3)")
        self.assertEqual(invoke, execute,
                         "the two execution paths answered one value differently: %r vs %r"
                         % (invoke, execute))
        problems = kind_refusal_problems(*invoke, "bone", "text")
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
