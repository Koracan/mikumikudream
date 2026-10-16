#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起**两次**窗口进程，所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算（2）：一台离屏控制端口（同一个不合形状的输入经**端口**
#   与**窗口里的脚本**各跑一遍，两条执行路径各一次，外加"什么都没做"那两格读数与一次真的跑过），
#   加一次**脚本入口**（mmdm_gui python --script：不合形状的输入从一段脚本里逃出来，读的是**进程码**）。
#   命令行那一侧只起 mmdm.exe（几次：算子 / -b --python / --help / --api-json），不算窗口。
#
#   票 02 加的那一族（一条声明为开关的参数 × 三段文本 × 四条前端）喂进的是**这同两笔**：开关那三格
#   进那台端口的 run_operator，也进那一段脚本入口（那一段脚本先跑它们、最后那一次照旧不接住），
#   所以窗口冷启数不变（预算 2/2 已满）。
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
* **声明为开关的每一条参数收的文本只有一份**（那个类型自己那张表）：这一类值的**八个拼法**都收下，
  别的（大小写不对、空串、别处的写法）都被同一条拒词拒掉，而那句人话**报全了这一类值的拼法**
  —— 收的与说的不可能再分成两份。
* **一个开关参数上的同一段文本在四条前端上是同一个结论**（票 02）：这条参数（`collapse
  --pmx_ik_fold`）的实现改读那个类型之后，闸放行的那两个拼法（`1` 那一类）与保留字 `None` 真的
  被收下（四条前端都跑完：码 0、没有一句拒绝），而一段不是这一类值的文本仍由闸在四条前端上拒成
  同一个码、同一句话，且那句点名参数与它那一类值。改前这两段文本落在**实现自己**那句拒词上（码 1）
  —— 那正是"闸放行的"与"实现读得懂的"可以不是一个结论的样例。

* **读回来的那一页自己成形吗**（票 14）：第二条那族在**让读数决定判决之前**先过一遍读数自己的形状
  —— `mmdm --help <算子>` 那一页的 rc、非空、以换行结尾、两段都在、以及**这一页两处渲染的参数集合
  必须一致**（usage 行 vs `params:` 那一段）。不成形时这一族说的是"**这一趟读回来的 help 页短了一截**"
  （点名算子、拿到多少字符、缺了哪些行），一个字都不说产品 —— 两条现场（一条 0 字符 rc=0、一条少了
  `collapse` 的最后一个参数 `pmx_ik_fold`）就是这么被说成了"产品没渲染那个参数"的。成形检查住在
  tests/api_json_support.py（test_84 那一族读同一份），不成形时走上层那一条"这一次判不了"的道（见
  那里的注释）。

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

# 帮助页读数**自己**的形状（票 14）：它与 test_84 那一族读的是**同一份**（一处一把尺子）。
from api_json_support import FedReading             # noqa: E402
from api_json_support import SHORT_READING_MARK     # noqa: E402
from api_json_support import ShortReading           # noqa: E402
from api_json_support import help_reading           # noqa: E402
from api_json_support import require_well_formed    # noqa: E402
from api_json_support import short_reading_report   # noqa: E402
from api_json_support import short_readings         # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t132-typed-params")

#: 这一版**类型位**的闭集（承诺）：出口报的名字落在它里面，拒绝那一句里出现的也是它。
TYPE_NAMES = ("text", "integer", "number", "switch", "integers", "numbers")

#: "开关"那一类值收下的**八个拼法**：这是这一类值的承诺，写在另一侧（声明表里那一格是空的 ——
#: 拼法属于类型，不属于哪一条参数），所以期望值写在这里，不取自被测实现。
SWITCH_SPELLINGS = ("on", "1", "true", "yes", "off", "0", "false", "no")
#: 不该被收下的那些文本：大小写不对、别处的写法、空串、前后带空白的写法（这一类值不做修剪）。
SWITCH_OTHER_TEXTS = ("ON", "TRUE", "Yes", "Off", "maybe", "2", "", " on")

#: 走到"值的形状"那一问所需的**其余**参数：闸按"拼错的参数名 -> 必填 -> 每一格的形状"这个次序问，
#: 所以必填那一格空着就不是在判这个开关了。填的是**读不到的路径**：闸放行之后算子自己会在读盘那一步
#: 具名拒绝（那一步这一票一个字都没动），于是读到的是"闸放不放行"，而不是"算子跑不跑得动"。
SWITCH_PROBE_FILLERS = {
    "abc_selftest": {"output": os.path.join(TMP, "flip-winding.abc"),
                     "expected-file": os.path.join(TMP, "no-such-expected.json"),
                     "model": os.path.join(TMP, "no-such-model.pmx")},
    "bake": {"model": os.path.join(TMP, "no-such-model.pmx")},
    "collapse": {"model": os.path.join(TMP, "no-such-model.pmx"),
                 "motion": os.path.join(TMP, "no-such-motion.vmd"),
                 "output": os.path.join(TMP, "collapse-out.vmd")},
    "eval_probe": {"model": os.path.join(TMP, "no-such-model.pmx")},
    "internal_ik": {"model": os.path.join(TMP, "no-such-model.pmx"), "chain": "hip,knee", "end": "ankle"},
    "physics_probe": {"model": os.path.join(TMP, "no-such-model.pmx")},
    "report": {"artifacts": os.path.join(TMP, "no-such-manifest.json")},
}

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


def run_mmdm(*argv):
    return subprocess.run([MMDM] + list(argv), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def run_gui(*argv):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([environment.exe] + list(argv), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=env)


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


def window_script_probe():
    """窗口那**一笔**冷启：那一段脚本见 window_param_refusal_script()（两族读数共用这一次启动）。"""
    script = write_script("window_param_refusal.py", window_param_refusal_script())
    return run_gui("python", "--script", script)


def window_script_reading(proc):
    """窗口与探针那条路：那一段脚本里**未接住**的那一次 invoke（不合形状的整数逃出来，读**进程码**）。"""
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


# ---- 开关那一类值的读法：一次脚本出口把整张表读完，交出 {(算子, 参数): {文本: (读法, 码, 那一句)}} ----


def switch_probe_cases(switch_params):
    """声明为开关的每一条参数 × 每一段文本：一条脚本出口**一次**跑完（闸只有一处，所以不必在四个面上各读一遍）。"""
    cases, keys = [], {}
    for operator, param in sorted(switch_params):
        if operator not in SWITCH_PROBE_FILLERS:
            raise AssertionError(
                "no probe args are registered for %s --%s: the gate asks for a missing required argument"
                " before it ever looks at this one, so the reading would judge nothing" % (operator, param))
        for text in SWITCH_SPELLINGS + SWITCH_OTHER_TEXTS:
            params = dict(SWITCH_PROBE_FILLERS[operator], **{param: text})
            keys[len(cases)] = (operator, param, text)
            cases.append((operator, params))
    return cases, keys


def switch_gate_readings(switch_params):
    """每一条开关参数收哪些文本：**闸**那一问，判的是类名与码，不是那句人话的措辞。

    脚本出口上闸的拒绝是 `InvalidParamsError`（那个类就是"参数表校验没过"，`exit_code` 是 2），
    而闸放行的文本会继续往下跑 —— 落在算子自己的拒绝（另一个类）或者真的跑完（`ran`）上。所以
    "闸收不收这段文本"读得出来，而且与那句人话怎么写无关。四条前端读的是同一个闸（这一票没动那个
    次序），所以这一条缝不必在四个面上各读一遍（四条前端同一个结论那一族在本模块里已经判着）。
    """
    cases, keys = switch_probe_cases(switch_params)
    body = ["import mmdm", "CASES = []"]
    for operator, params in cases:
        body.append("CASES.append((%r, %r))" % (operator, params))
    body += [
        "for index, (operator, params) in enumerate(CASES):",
        "    try:",
        "        mmdm.execute_operator(operator, **params)",
        "        print('RESULT', index, 'ran', '0', '<<<', '', '>>>')",
        "    except BaseException as exc:",
        "        print('RESULT', index, type(exc).__name__, getattr(exc, 'exit_code', '<none>'),",
        "              '<<<', str(exc), '>>>')",
    ]
    script = write_script("switch-gate.py", "\n".join(body) + "\n")
    proc = run_mmdm("-b", "--python", script)
    answers = {}
    for line in (proc.stdout or "").splitlines():
        if not line.startswith("RESULT "):
            continue
        head, _, tail = line.partition("<<<")
        parts = head.split()
        answers[int(parts[1])] = (parts[2], parts[3],
                                  bare(tail[:tail.rindex(">>>")] if ">>>" in tail else tail))
    if len(answers) != len(cases):
        raise AssertionError("the gate probe answered %d of %d call(s) (rc=%d): %s"
                             % (len(answers), len(cases), proc.returncode, fold(proc.stdout + proc.stderr)))
    table = {}
    for index, (operator, param, text) in keys.items():
        name, code, sentence = answers[index]
        verdict = "refused" if name == INVALID_PARAMS_CLASS else "taken"
        table.setdefault((operator, param), {})[text] = (verdict, code, sentence)
    return table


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


# ---- 写回那一处：一个 bool 交给开关参数时写出来的那段文本（由那个类型给） ----


def switch_writeback_readings():
    """一个 bool 交给开关参数时写出来的那段文本：由**算子自己读回去**。

    读的不是"那个类型说了什么"，是它真的被用上了：同一个算子在两支上各跑一次，收尾那行印出来的
    `pmx_ik_fold=` 后面就是前端写回出来的那段文本（那个算子把收到的文本原样印出来）。
    """
    script = write_script("switch-writeback.py",
                          "import mmdm, os\n"
                          "ROOT = %r\n"
                          "TMP = %r\n"
                          "for label, value in (('false', False), ('true', True)):\n"
                          "    answer = mmdm.execute_operator(\n"
                          "        'collapse',\n"
                          "        model=os.path.join(ROOT, 'assets', 'fixtures', 'single-leg-ik.pmx'),\n"
                          "        motion=os.path.join(ROOT, 'assets', 'fixtures', 'single-leg-ik.vmd'),\n"
                          "        output=os.path.join(TMP, 'writeback-' + label + '.vmd'),\n"
                          "        pmx_ik_fold=value)\n"
                          "    line = [row for row in answer['log'] if 'pmx_ik_fold=' in row]\n"
                          "    print('RESULT', label, line[0].rsplit('pmx_ik_fold=', 1)[1].strip()"
                          " if line else '<no line>')\n" % (ROOT, TMP))
    proc = run_mmdm("-b", "--python", script)
    readings = {}
    for line in (proc.stdout or "").splitlines():
        if not line.startswith("RESULT "):
            continue
        parts = line.split()
        readings[parts[1]] = parts[2] if len(parts) > 2 else "<nothing>"
    if sorted(readings) != ["false", "true"]:
        raise AssertionError("the write-back probe answered %r (rc=%d): %s"
                             % (readings, proc.returncode, fold(proc.stdout + proc.stderr)))
    return readings


def switch_writeback_problems(readings):
    """一个 bool 写出来的那段文本：False -> \"off\"、True -> \"on\"（那个类型的**规范文本**）。

    期望是那两段文本本身：这一类值的规范写法是这一类值的承诺（见 SWITCH_SPELLINGS），不由被测实现交出来。
    """
    problems = []
    if len(readings) < 2:
        problems.append("only %d branch(es) were read => this criterion judges nothing" % len(readings))
    for native, want in (("false", "off"), ("true", "on")):
        got = readings.get(native, "<not read>")
        if got != want:
            problems.append("a bool %s handed to a switch parameter was written out as %r, and this type writes"
                            " that branch as %r" % (native, got, want))
    return problems


# ---- 一个声明为开关的参数上的同一段文本 × 四条前端（票 02） ----


#: 这一条参数在声明里是**开关**，而它的实现改前比闸窄：八个拼法里只收 on/off，别的落在它自己那句
#: "must be 'on' or 'off'" 上（rc=1）。四条前端读的是同一个入口（这条算子是 execute-only ⇒ 窗口那
#: 一面走它自己的脚本入口里的 execute，没有第二个入口可走）。
SWITCH_FRONT_OPERATOR = "collapse"
SWITCH_FRONT_PARAM = "pmx_ik_fold"
#: 两条**该被收下**的文本：`1` 那一类拼法（改前落在实现自己的拒词上）与保留字 `None`（"这一格没点名"
#: ⇒ 走默认值；改前同样是一次执行期失败）。
SWITCH_FRONT_TAKEN = ("1", "None")
#: 一条**该被拒**的文本：闸（参数表）那一句。
SWITCH_FRONT_REFUSED = "maybe"
SWITCH_FRONT_TEXTS = SWITCH_FRONT_TAKEN + (SWITCH_FRONT_REFUSED,)
#: 每一段文本的**期望结论**：收下 = 跑完（码 0、没有一句拒绝）；拒绝 = 码 2 且那句点名参数与那一类值。
#: 期望写在这一侧（它是"这一类值收什么"的承诺），不取自被测实现。
SWITCH_FRONT_EXPECTATIONS = {"1": "taken", "None": "taken", "maybe": "refused"}
#: 这一族要**真的跑完**，所以用的是真的能跑起来的资产（不是读不到的路径）。
SWITCH_FRONT_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
SWITCH_FRONT_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")


def switch_front_params(tag, text):
    return {"model": SWITCH_FRONT_MODEL, "motion": SWITCH_FRONT_MOTION,
            "output": os.path.join(TMP, "front-%s.vmd" % tag), SWITCH_FRONT_PARAM: text}


def switch_front_script_body(prefix):
    """一段脚本入口：三条文本各跑一次（**接住**），一行 `RESULT <序号> <类名> <码> <<< 那一句 >>>`。

    同一个形状被两条路读：`mmdm.exe -b --python`（脚本出口）与 `mmdm_gui python --script`（窗口那
    一条路，见 window_param_refusal_script）。码那一格读的是**这一次调用自己的结论**（与命令行的 rc
    同一个意思）：跑完且判过 0 / 跑了但判定否 1 / 拒绝 2。
    """
    body = ["import mmdm", "CASES = []"]
    for text in SWITCH_FRONT_TEXTS:
        body.append("CASES.append((%r, %r))" % (text, switch_front_params(prefix + "-" + text, text)))
    body += [
        "for index, (text, params) in enumerate(CASES):",
        "    try:",
        "        answer = mmdm.execute_operator(%r, **params)" % SWITCH_FRONT_OPERATOR,
        "        print('RESULT', index, 'ran', 0 if answer.get('ok') else 1, '<<<', '', '>>>')",
        "    except BaseException as exc:",
        "        result = getattr(exc, 'result', None)",
        "        code = getattr(exc, 'exit_code', None)",
        "        if code is None:",
        "            code = 0 if (isinstance(result, dict) and result.get('ok')) else 1",
        "        print('RESULT', index, type(exc).__name__, code, '<<<', str(exc), '>>>')",
    ]
    return "\n".join(body) + "\n"


def window_param_refusal_script():
    """窗口那**一笔**冷启里跑的那一段脚本：先跑开关那三格（接住），最后那一次照旧**不接住**。

    最后那一行是票 01 就在读的那一格（不合形状的整数从脚本里逃出来，读的是**进程码**）；开关那三格
    是票 02 加进来的 —— 喂进**同一段脚本**，所以窗口冷启数不变（预算 2/2 已满）。
    """
    return switch_front_script_body("window") + \
        "mmdm.invoke_operator(%r%s)\n" % (CASE_OPERATOR,
                                           "".join(", %s=%r" % (key, value)
                                                   for key, value in sorted(CASE_PARAMS.items())))


def switch_front_readings(lines):
    """`RESULT` 行 -> {文本: (码, 那一句)}。窗口那一条路把脚本的 stdout **回显**一次（脚本只跑了一
    次），所以读数按序号去重。
    """
    rows = {}
    for line in (lines or "").splitlines():
        if not line.startswith("RESULT "):
            continue
        head, _, tail = line.partition("<<<")
        parts = head.split()
        index = int(parts[1])
        if index in rows:
            continue
        sentence = "" if parts[2] == "ran" else bare(tail[:tail.rindex(">>>")] if ">>>" in tail else tail)
        rows[index] = (int(parts[3]) if parts[3].lstrip("-").isdigit() else -1, sentence)
    return dict((SWITCH_FRONT_TEXTS[index], rows[index]) for index in sorted(rows)
                if 0 <= index < len(SWITCH_FRONT_TEXTS))


def cli_switch_front_readings():
    """命令行那条路：三段文本各跑一次真的 collapse -> (码, 那一句 [FAIL])。"""
    readings = {}
    for text in SWITCH_FRONT_TEXTS:
        params = switch_front_params("cli-" + text, text)
        argv = []
        for key in sorted(params):
            argv += ["--" + key, params[key]]
        proc = run_mmdm(SWITCH_FRONT_OPERATOR, *argv)
        readings[text] = (proc.returncode, bare(fail_line_of(proc.stdout + proc.stderr)))
    return readings


def python_export_switch_front_readings():
    """脚本出口那条路（`mmdm.exe -b --python`）：一段脚本跑完三条文本，读它印的 RESULT 行。"""
    proc = run_mmdm("-b", "--python", write_script("switch-front-export.py", switch_front_script_body("export")))
    readings = switch_front_readings(proc.stdout)
    if len(readings) != len(SWITCH_FRONT_TEXTS):
        raise AssertionError("the script entry answered %d of %d call(s) (rc=%d): %s"
                             % (len(readings), len(SWITCH_FRONT_TEXTS), proc.returncode,
                                fold(proc.stdout + proc.stderr)))
    return readings


def port_switch_front_readings(port):
    """控制端口那条路：同一个算子、同一段文本，一封 run_operator 的答案。"""
    readings = {}
    for text in SWITCH_FRONT_TEXTS:
        answer = port.ask_json({"op": "run_operator", "operator": SWITCH_FRONT_OPERATOR,
                                "params": switch_front_params("port-" + text, text), "context": "execute"})
        readings[text] = (int(answer.get("exit_code", -1)), bare(str(answer.get("refusal") or "")))
    return readings


def switch_front_problems(readings, param, type_name):
    """同一段文本在**四条前端**上得到同一个结论：收下（跑完：码 0、没有一句拒绝）与拒绝
    （码 2、那一句逐字相同、且点名那条参数与它那一类值）。

    `readings[前端][文本] = (码, 那一句)`。读法不判措辞：拒绝那一句只按"点名了参数与那一类值"读，
    收下那一档只按"码 0 且没有一句拒绝"读（今天那两段文本各落在实现自己的拒词上：码 1）。
    """
    problems = []
    labels = sorted(readings)
    if len(labels) < 4:
        problems.append("only %d front end(s) were read => 'one conclusion at four front ends' judges nothing"
                        % len(labels))
        return problems
    for text in SWITCH_FRONT_TEXTS:
        rows = dict((label, readings[label].get(text)) for label in labels)
        unread = sorted(label for label, row in rows.items() if row is None)
        if unread:
            problems.append("%r was not read at %s" % (text, unread))
            continue
        codes = sorted(set(row[0] for row in rows.values()))
        if len(codes) != 1:
            problems.append("the four front ends give different codes for %r: %r"
                            % (text, dict((label, rows[label][0]) for label in labels)))
        sentences = sorted(set(row[1] for row in rows.values()))
        if len(sentences) != 1:
            problems.append("the four front ends give different sentences for %r: %r"
                            % (text, dict((label, fold(rows[label][1], 160)) for label in labels)))
        code, sentence = rows[labels[0]]
        if SWITCH_FRONT_EXPECTATIONS[text] == "taken":
            if code != 0 or sentence:
                problems.append("--%s %r is one of the spellings this type takes, so every front end has to take"
                                " it and the run has to reach its end (code 0, no refusal at all); they answered"
                                " %r with %r" % (param, text, code, fold(sentence, 200) or "<no sentence>"))
            continue
        if code != REFUSED_CODE:
            problems.append("--%s %r is not one of the spellings this type takes: every front end has to refuse"
                            " it with %d, and they answered %r (%s)"
                            % (param, text, REFUSED_CODE, code, fold(sentence, 200) or "<no sentence>"))
            continue
        for needle in ("--" + param, type_name):
            if needle not in sentence:
                problems.append("refusing --%s %r does not name %r (%r)"
                                % (param, text, needle, fold(sentence, 200) or "<no sentence>"))
    return problems


def switch_gate_problems(readings, type_name):
    """声明为开关的每一条参数：那一类值的八个拼法都收下、别的都拒掉，拒词点名参数并报全那些拼法。

    `readings[(算子, 参数)][文本] = (读法, 码, 那一句)`，读法两档：`taken`（闸放行了这段文本）与
    `refused`（闸拒了）。期望值是 SWITCH_SPELLINGS / SWITCH_OTHER_TEXTS 这两份**承诺**（不由被测
    实现交出来）；那句人话按"点名了哪个参数、哪一类值、报全了哪些拼法"判，措辞本身不写进判据。
    """
    problems = []
    if not readings:
        problems.append("no parameter is declared as a switch => this criterion judges nothing")
    for operator, param in sorted(readings):
        table = readings[(operator, param)]
        unread = [text for text in SWITCH_SPELLINGS + SWITCH_OTHER_TEXTS if text not in table]
        if unread:
            problems.append("%s --%s: %d text(s) were not read at all (%r)"
                            % (operator, param, len(unread), unread[:4]))
        for text in SWITCH_SPELLINGS:
            verdict, code, sentence = table.get(text, ("<not read>", "<none>", ""))
            if verdict != "taken":
                problems.append("%s --%s: %r is one of the spellings this type takes, and the gate answered"
                                " %s/%s (%s)" % (operator, param, text, verdict, code,
                                                 fold(sentence, 160) or "<no sentence>"))
        for text in SWITCH_OTHER_TEXTS:
            verdict, code, sentence = table.get(text, ("<not read>", "<none>", ""))
            if verdict != "refused":
                problems.append("%s --%s: %r is not one of the spellings this type takes, and the gate answered"
                                " %s/%s instead of refusing it with %d (%s)"
                                % (operator, param, text, verdict, code, REFUSED_CODE,
                                   fold(sentence, 160) or "<no sentence>"))
                continue
            if code != str(REFUSED_CODE):
                problems.append("%s --%s: refusing %r carries exit_code=%r (a refusal means nothing was done: %d)"
                                % (operator, param, text, code, REFUSED_CODE))
            if ("--" + param) not in sentence:
                problems.append("%s --%s: refusing %r does not name the parameter (%r)"
                                % (operator, param, text, fold(sentence, 200)))
            if type_name not in sentence:
                problems.append("%s --%s: refusing %r does not name the type %r (%r)"
                                % (operator, param, text, type_name, fold(sentence, 200)))
            absent = [spelling for spelling in SWITCH_SPELLINGS if spelling not in sentence]
            if absent:
                problems.append("%s --%s: refusing %r does not report every spelling of this type: it never"
                                " reports %r (%r)" % (operator, param, text, absent, fold(sentence, 200)))
    return problems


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
    """同一个名字在帮助与机读出口上：帮助那一列**从那一处**渲染，不是第二份手抄的类型表。

    **在让这两份读数决定判决之前先问一句：读回来的那一页自己成形吗**（票 14）。两条现场
    （`--help ik_takeover_probe` 回来 0 字符而 rc=0；`--help collapse` 少了 `pmx_ik_fold`）
    说明短了一截的读数会被这条判据说成"产品没渲染那个参数"—— 一次**读数事故**被说成了**产品缺陷**。
    所以对账之前先过一遍 `help_reading`（那一处住在 tests/api_json_support.py，test_84 那一族读的是
    同一份），不成形时判词点名的是**这一趟读回来的读数**，一个字都不许说产品。
    """

    @classmethod
    def setUpClass(cls):
        cls.payload = api_payload()
        cls.declared = declared_params(cls.payload)
        cls.helped = {}
        cls.pages = {}
        #   每一页只读一次，并且**当场**判它自己的形状（读数一次读完就是这个类的形状）。
        cls.readings = []
        for entry in cls.payload.get("operators") or []:
            name = str(entry.get("name"))
            names = [str(param.get("name")) for param in entry.get("params") or []]
            proc = run_mmdm("--help", name)
            cls.pages[name] = proc.stdout
            cls.readings.append(help_reading(name, proc, names))
            cls.helped[name] = help_param_table(proc.stdout)
        #   反证拿哪一页来剪：声明参数最多的那一个（那一页的最后一行一定是一条参数行）。
        counted = [(len(entry.get("params") or []), str(entry.get("name")))
                   for entry in cls.payload.get("operators") or []]
        _count, cls.cut_name = max(counted)
        cls.cut_names = [str(param.get("name"))
                         for entry in cls.payload.get("operators") or []
                         if str(entry.get("name")) == cls.cut_name
                         for param in entry.get("params") or []]
        print("[T132] the help of %d operator(s) was read; %d parameter row(s) carry a type;"
              " %d page(s) came back short; the page the counter-evidence cuts is %s (%d parameter(s))"
              % (len(cls.helped), sum(len(rows) for rows in cls.helped.values()),
                 len(short_readings(cls.readings)), cls.cut_name, len(cls.cut_names)))

    def short_pages(self):
        """这一趟读回来的那几页里**短了一截**的（空 = 每一页都成形）。"""
        return short_readings(self.readings)

    def require_the_pages_are_well_formed(self):
        """读数自己的形状：不成形就点名"这一趟读回来的 help 页短了一截"，不判产品（票 14）。"""
        require_well_formed(self.readings)

    def cut_at_a_line_boundary(self):
        """真读数剪短一截：最后一个参数那一行**整行丢掉**，其余逐字不变。

        剪的位置与那条现场一样（`collapse` 少了最后一个参数）—— 剪的是**读数**，不是产品：这台机器上
        没法让产品真的吐一份短页（那正是这一票的现场形状：复现不出来），所以"截短"由判据自己按字节做。
        """
        return "".join(self.pages[self.cut_name].splitlines(True)[:-1])

    def cut_in_the_middle_of_a_line(self):
        """剪在一行中间：末行没有换行结尾（字节流被截断的另一种落点）。"""
        return self.pages[self.cut_name].rstrip("\r\n")[:-4]

    def test_every_operator_help_renders_the_type_the_exit_declares(self):
        self.require_the_pages_are_well_formed()
        problems = help_vs_exit_problems(self.declared, self.helped)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_readings_are_not_empty(self):
        self.require_the_pages_are_well_formed()
        self.assertTrue(self.declared, "the exit declares no parameter => the comparison spins on nothing")
        rows = [row for operator in self.helped for row in self.helped[operator].values()]
        self.assertTrue(rows, "no operator help rendered a parameter row at all")
        self.assertTrue(any(row[2] in TYPE_NAMES for row in rows),
                        "no help row carried a type name at all: %r" % rows[:5])

    def test_a_help_row_with_another_type_turns_it_red_and_names_the_parameter(self):
        #   反证（纯函数那一层）：把帮助表里某一格换掉 ⇒ 对账那一条必须红并点名那个参数。
        #   **产品真的渲染错了**时这条路照旧红：成形检查只管读数自己的形状，这一条判的是产品渲染的
        #   那一格与出口那一格是不是同一个名字（里面有些"不对"不是读数能造出来的）。
        helped = dict((name, dict(rows)) for name, rows in self.helped.items())
        operator = sorted(helped)[0]
        param = sorted(helped[operator])[0]
        required, takes_value, type_name = helped[operator][param]
        helped[operator][param] = (required, takes_value, "text" if type_name != "text" else "switch")
        problems = help_vs_exit_problems(self.declared, helped)
        self.assertTrue(problems, "a help row with another type stayed green")
        self.assertIn(param, " ".join(problems))

    # ---- 反证（票 14）：读数被剪短一截 ----

    def type_cell_replaced(self, page, param, was, other):
        """把这一页里 `--param` 那一行的**类型那一格**换掉（这一页仍然是一条完整的读数）。"""
        lines = page.splitlines(True)
        for index, line in enumerate(lines):
            parts = line.split()
            if parts[:1] == ["--" + param] and len(parts) >= 4 and parts[3] == was:
                lines[index] = line.replace(parts[3], other, 1)
                return "".join(lines)
        self.fail("no row for --%s in the page of %s: %r" % (param, self.cut_name, page[:200]))

    def test_a_complete_page_that_names_another_type_still_reds_and_names_the_parameter(self):
        """**成形检查不许吃掉真红**：一份**完整**的读数里把某一格类型名改掉 ⇒ 对账那一条照旧红并点名它。

        这就是「产品真的渲染错了」那一侧：成形检查只判读数自己的形状，所以一份成形的读数**照样**要
        与出口那一条声明对得上。
        """
        page = self.pages[self.cut_name]
        param = sorted(self.helped[self.cut_name])[0]
        #   这一格读的是**这一页自己**渲染的类型名（不是读回来的那张表）：产品真渲染错了时，
        #   这条臂照样作数 —— 它要的只是"把这一页的那一格换成另一个名字"。
        rendered_type = help_param_table(page)[param][2]
        other = "text" if rendered_type != "text" else "switch"
        doctored = self.type_cell_replaced(page, param, rendered_type, other)
        reading = help_reading(self.cut_name, FedReading(doctored), self.cut_names)
        self.assertEqual(reading[2], [], "this page is still a well formed reading: %r" % (reading[2],))
        helped = dict((name, dict(rows)) for name, rows in self.helped.items())
        helped[self.cut_name] = help_param_table(doctored)
        problems = help_vs_exit_problems(self.declared, helped)
        print("[T132-reading] a complete page with --%s rendered as %r: %s"
              % (param, other, " / ".join(problems)))
        self.assertTrue(problems, "a page that names another type stayed green")
        self.assertIn(param, " ".join(problems))

    def test_a_complete_reading_is_judged_well_formed(self):
        """控制组：**真读数**必须成形（不然成形检查本身就是个噪声源：它会把好读数也拦下来）。"""
        self.assertEqual(self.short_pages(), [],
                         "a complete reading was judged as short: %r" % (self.short_pages(),))
        self.require_the_pages_are_well_formed()          # 不抛

    def test_a_page_that_lost_its_last_row_is_named_as_this_runs_reading(self):
        page = self.cut_at_a_line_boundary()
        reading = help_reading(self.cut_name, FedReading(page), self.cut_names)
        self.assertTrue(reading[2], "a page that lost its last parameter row was judged well formed")
        report = short_reading_report(*reading)
        print("[T132-reading] the same page, cut at a line boundary:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.cut_name, report)
        self.assertIn("%d character" % len(page), report,
                      "the report has to say how many characters came back: %s" % report)
        self.assertIn(self.cut_names[-1], report,
                      "the report has to name which row is missing: %s" % report)
        self.assertNotIn("does not render the parameter", report,
                         "a short reading must not be told as the product not rendering it: %s" % report)
        with self.assertRaises(ShortReading):
            require_well_formed([reading])

    def test_a_page_cut_in_the_middle_of_a_line_is_named_as_this_runs_reading(self):
        page = self.cut_in_the_middle_of_a_line()
        reading = help_reading(self.cut_name, FedReading(page), self.cut_names)
        self.assertTrue(reading[2], "a page cut in the middle of a line was judged well formed")
        report = short_reading_report(*reading)
        print("[T132-reading] the same page, cut in the middle of a line:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.cut_name, report)
        self.assertIn("middle of a line", report)
        self.assertNotIn("does not render the parameter", report)

    def test_without_the_shape_check_the_same_short_reading_blames_the_product(self):
        """**今天的样子**（反证的另一半）：拿掉成形检查、把同一份短读数直接交给对账那一条 ⇒
        判词说"产品没渲染那个参数"。这就是这一票要改的那句话 —— 它不是产品缺陷，是读数事故。"""
        page = self.cut_at_a_line_boundary()
        helped = dict((name, dict(rows)) for name, rows in self.helped.items())
        helped[self.cut_name] = help_param_table(page)
        problems = help_vs_exit_problems(self.declared, helped)
        print("[T132-reading] the same page without the shape check: %s" % " / ".join(problems))
        self.assertEqual(problems,
                         ["the help of %s does not render the parameter %s at all"
                          % (self.cut_name, self.cut_names[-1])],
                         "the short reading has to come out as today's wording without the check")
        self.assertNotIn(SHORT_READING_MARK, "\n".join(problems))


class TheFourFrontEndsAgreeOnOneIllShapedValueTest(unittest.TestCase):
    """同一段文本在四条前端上是同一个结论（同码同词）—— 两族：一个不合形状的整数，与一个开关值。

    第二族是票 02 加的：那一段文本（`collapse --pmx_ik_fold 1` 那一类拼法，以及保留字 `None`）改前
    落在**实现自己**那句拒词上（rc=1），改后真的被收下 ⇒ 四条前端都跑完。它读的是**同两笔**窗口冷启
    （那台端口 + 那一段脚本入口），所以看不见第三个窗口进程（预算 2/2 已满）。
    """

    @classmethod
    def setUpClass(cls):
        cls.declared = declared_params(api_payload())
        cls.type_name = cls.declared[(CASE_OPERATOR, CASE_PARAM)][0]
        cls.switch_type_name = cls.declared.get((SWITCH_FRONT_OPERATOR, SWITCH_FRONT_PARAM),
                                                ("<not declared>",))[0]
        cls.cli = cli_reading()
        cls.python_export = python_export_reading()
        #   窗口那一笔冷启只起**一次**：那一段脚本先跑开关那三格、最后那一次照旧不接住，两族读数
        #   都从这一次启动里读出来。
        cls.window_proc = window_script_probe()
        cls.window_script = window_script_reading(cls.window_proc)
        cls.window_switch = switch_front_readings(cls.window_proc.stdout)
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
        #   开关那一族：命令行与脚本出口那两路各自起 mmdm.exe（不算窗口），窗口与端口那两路喂进
        #   **已经开着的那两个进程**（那一段脚本见 window_param_refusal_script）。
        cls.switch_readings = {"cli": cli_switch_front_readings(),
                               "python-export": python_export_switch_front_readings(),
                               "window-script": cls.window_switch,
                               "port": port_switch_front_readings(cls.port)}
        print("[T132] one switch value (%s --%s) x %r at four front ends: %r"
              % (SWITCH_FRONT_OPERATOR, SWITCH_FRONT_PARAM, list(SWITCH_FRONT_TEXTS),
                 dict((label, dict((text, (code, fold(sentence, 60)))
                                   for text, (code, sentence) in sorted(rows.items())))
                      for label, rows in sorted(cls.switch_readings.items()))))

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

    def test_the_switch_family_reads_a_parameter_the_declaration_calls_a_switch(self):
        #   这一族的判据只对"声明里是开关"的参数成立：声明换了类型，它就该红（而不是悄悄变成
        #   在判别的东西）。
        self.assertEqual(self.switch_type_name, "switch",
                         "%s --%s is declared %r: this family only judges a parameter the declaration"
                         " calls a switch" % (SWITCH_FRONT_OPERATOR, SWITCH_FRONT_PARAM,
                                              self.switch_type_name))

    def test_a_switch_value_gets_one_conclusion_at_the_four_front_ends(self):
        problems = switch_front_problems(self.switch_readings, SWITCH_FRONT_PARAM, self.switch_type_name)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_letting_the_implementation_judge_the_spelling_turns_it_red(self):
        #   反证（纯函数那一层，两根臂）：把这**两段改前落在实现自己那句拒词上**的文本读回改前那一档
        #   （码 1、点名那条参数）⇒ 必须红并点名那条参数与那段文本。
        self.assertEqual(switch_front_problems(self.switch_readings, SWITCH_FRONT_PARAM, self.switch_type_name),
                         [], "the positive control is not green => this counter-evidence proves nothing")
        for text in SWITCH_FRONT_TAKEN:
            broken = dict((label, dict(rows)) for label, rows in self.switch_readings.items())
            label = sorted(broken)[0]
            broken[label][text] = (1, "--%s must be 'on' or 'off', got '%s'" % (SWITCH_FRONT_PARAM, text))
            problems = switch_front_problems(broken, SWITCH_FRONT_PARAM, self.switch_type_name)
            self.assertTrue(problems, "%r read the way this ticket deletes stayed green" % text)
            self.assertIn("--" + SWITCH_FRONT_PARAM, " ".join(problems))
            self.assertIn(text, " ".join(problems))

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


class TheGateTakesEverySpellingOfASwitchTest(unittest.TestCase):
    """声明为开关的每一条参数：那一类值的八个拼法都收下、别的都拒掉，拒词点名参数并报全那些拼法。

    这一类值的拼法属于**类型**（住在 core 层，声明里那一格因此是空的），所以这一条判的是
    "闸收的集合" = "那个类型收的集合"，期望值取自这一类值的承诺（见 SWITCH_SPELLINGS），
    不取自被测实现。
    """

    @classmethod
    def setUpClass(cls):
        cls.declared = declared_params(api_payload())
        cls.switch_params = sorted(key for key, row in cls.declared.items() if row[0] == "switch")
        cls.type_name = cls.declared[cls.switch_params[0]][0] if cls.switch_params else "switch"
        cls.readings = switch_gate_readings(cls.switch_params) if cls.switch_params else {}
        print("[T132] %d switch parameter(s) x %d text(s) were read at the gate (the type that says %r)"
              % (len(cls.switch_params), len(SWITCH_SPELLINGS) + len(SWITCH_OTHER_TEXTS), cls.type_name))

    def test_the_readings_are_not_empty(self):
        self.assertTrue(self.switch_params,
                        "the exit declares no switch parameter => the switch judgement spins on nothing")
        self.assertEqual(sorted(self.readings), self.switch_params,
                         "the readings must cover every declared switch parameter")

    def test_every_declared_switch_parameter_takes_the_spellings_and_refuses_the_others(self):
        problems = switch_gate_problems(self.readings, self.type_name)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_table_missing_one_spelling_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层，两根臂）：①某条参数上的一个拼法被读成"闸拒了"；②拒词那一句里少报一个
        #   拼法。两根臂都必须红、并点名那段文本。产品那一侧的同一条反证（把 src/core/switch.cpp 那张
        #   表改窄一个拼法再构建）记在票面的 Comments 里 —— 真跑真撤。
        self.assertEqual(switch_gate_problems(self.readings, self.type_name), [],
                         "the positive control is not green => this counter-evidence proves nothing")
        operator, param = self.switch_params[0]

        broken = dict((key, dict(rows)) for key, rows in self.readings.items())
        broken[(operator, param)]["yes"] = ("refused", str(REFUSED_CODE),
                                            "--%s must be a switch (on/1/true, or off/0/false/no)" % param)
        problems = switch_gate_problems(broken, self.type_name)
        self.assertTrue(problems, "a spelling that the gate refuses stayed green")
        self.assertIn("yes", " ".join(problems))
        self.assertIn("--" + param, " ".join(problems))

        broken = dict((key, dict(rows)) for key, rows in self.readings.items())
        text = SWITCH_OTHER_TEXTS[0]
        verdict, code, sentence = broken[(operator, param)][text]
        broken[(operator, param)][text] = (verdict, code, sentence.replace("/yes", ""))
        problems = switch_gate_problems(broken, self.type_name)
        self.assertTrue(problems, "a refusal that under-reports the spellings stayed green")
        self.assertIn("yes", " ".join(problems))
        self.assertIn("--" + param, " ".join(problems))



class TheBoolWriteBackIsTheTypesOwnTextTest(unittest.TestCase):
    """开关那一类值的**写回**：一个 bool 写成哪段文本只有一处（那个类型），写出来的是它的规范文本。"""

    @classmethod
    def setUpClass(cls):
        cls.readings = switch_writeback_readings()
        print("[T132] one bool handed to a switch parameter was written out as %r" % (cls.readings,))

    def test_a_bool_is_written_out_as_the_canonical_text_of_that_type(self):
        problems = switch_writeback_problems(self.readings)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_write_back_that_is_not_the_canonical_text_turns_it_red_and_names_the_branch(self):
        #   反证（纯函数那一层）：两支都写成同一段文本（= 写回只认一支的那种坏法）⇒ 必须红并点名那一支。
        self.assertEqual(switch_writeback_problems(self.readings), [],
                         "the positive control is not green => this counter-evidence proves nothing")
        broken = {"true": self.readings["true"], "false": self.readings["true"]}
        problems = switch_writeback_problems(broken)
        self.assertTrue(problems, "a write-back that never says 'off' stayed green")
        self.assertIn("false", " ".join(problems))
        self.assertIn("off", " ".join(problems))

if __name__ == "__main__":
    unittest.main(verbosity=2)
