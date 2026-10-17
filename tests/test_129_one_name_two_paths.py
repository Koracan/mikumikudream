#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起**四次**窗口进程，所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算：一次脚本入口（这一族的两条路都在这一段脚本里跑：六个
#   开关的拒绝、format 的两个取值、--model 那根钉子的三个取值、以及两条路的答案各交一份数据），
#   一次同样是脚本入口但**带反证开关**（$MMDM_SESSION_MODEL_NAIL=off —— 开关是进程启动时读的，
#   所以它不可能与上面那一次共用），一次窗口探针（控制台那个前方端：同一条 invoke 从面板上跑一遍、
#   读回它交出来的那份数据），一台离屏控制端口（run_operator 的 invoke 与 execute 两条路各读一次
#   数据那一格，而**同一个名字**在端口面与脚本面各跑一遍：同样的字节、同一句拒绝）。
"""一个名字两条路：dump_bones 的两条路是**同一条算子**（命令行那条 + 交互那条）。

判的是行为与集合：

* **命令行那条路逐字节不变**：那一份输入两次运行（同一个二进制）产物 sha256 相同、样本数与字节数
  相同、rc=0，而且它记下来的那个 sha256 与**加这一票之前**那一个二进制写出的**是同一个数**
  （判据里那个常量就是从改动前那一跑记下来的读数；换一行 CLI 的求值就是红）。
* **命令行那条路今天有的拒绝一条都没放宽**（逐条读）：缺 --output 还是校验期那条 rc=2、缺 --model
  还是 rc=2 的**具名拒绝**（不许变成 rc=1）、--substeps 无 --profile 仍是那句 flag 判据 rc=2、
  --start/--end 次序与 --format 不认识的取值仍是 rc=1、--profile 读不进来仍是判定否 —— 六条各自
  "一个字节都没写"（盘上不留半个产物）。
* **交互那条路**：窗口前端里 mmdm.invoke_operator('dump_bones', output=...) 写的是**这个会话此刻
  那一帧**的每骨世界矩阵；**同一个名字在两条已发布的前端上**（脚本面 mmdm.invoke_operator 与端口面
  run_operator，同一次会话、同一帧）写出的字节**逐字节相同**（一份实现、两个面各说自己的名字），
  两条面的拒绝除各面自己的名字标签外逐字相同、码相同。
* **一个名字一张并集参数表**：交互那条路上不成立的那六个开关与 --format csv 一律**具名拒绝**
  （码 2、句子点名那个 flag、"什么都没做"；那六个开关的句子除名字外逐字相同 —— 它由算子层的框架
  生成，全仓只有一处措辞），--format json 收下；拒绝之后会话一格没动（帧号 / 会话账 / 骨的数目）。
* **--model 是钉子不是装饰**：交互那条路上点名一个**不是**这个会话此刻那个模型的值 ⇒ 具名拒绝、
  一个字节都不写；点名**这一个**（或省略 = None）⇒ 跑得过。反证：$MMDM_SESSION_MODEL_NAIL=off 把
  这一格折掉（点名别的模型被静默采用）⇒ 本模块判"钉子真的在"的那几条会红（另一台窗口自证这一格
  真的是活的）。
* **答案带数据那一格**：这条算子声明带数据，所以**两条路都交得出一份 JSON 对象** —— 命令行那条路
  交的是"它写了什么"（路径 / 形状 / 帧数 / 骨数 / 样本数 / 字节数），交互那条路交的是这个会话此刻
  的状态；四个前端（CLI / Python / 控制台 / 控制端口）都按同一个形状交（解析好的对象，可直接下标）。

反证（各自驱动**产品自己**，或各自有一条会红的臂）：

* **把交互那条路改成"从文件重放"**（= 物化 + 走无头那一种坏形状：丢掉这个会话此刻那份状态）。
  现场做过：在 src/session/app_session_readings.cpp 的 dump_bones 开头临时加一句 open_motion(state().motion_path)
  （跑完就改回，改动不提交）⇒ 本模块**四条**立刻红并各自点名：判"会话里改了一格之后这条路写出的
  字节必须跟着变"那一条、判"写的是这个会话此刻那一帧"那一条、判答案里那份数据是不是这一帧那一条，
  以及钉子那一条（重放把会话拨回了第 0 帧）。"两条路的分界在读数从哪儿来"就是这一条读出来的。
* 还有两条**这一轮没有现场跑**（各自要改一处源码 + 一次构建，改法与它会点名的那一条这里写明）：
  拿掉命令行那条路自己的 --model 要求 ⇒ TheHeadlessPathIsUnchangedTest 的 "missing --model"
  那一条红（码与点名那一句一起变）；把"收下开关不用"写回去 ⇒ 六个开关那几条红（产品被写出来 /
  拒绝那一句不再点名那个 flag）。
* **$MMDM_SESSION_MODEL_NAIL=off**（本模块自带这一条臂，跑两次窗口）：钉子那两条红 —— 折掉那一格
  之后点名别的模型被静默采用（那次调用不再拒绝，还交出一份答案）。

两条路的骨级数字出自**本会话的求值器**这条性质由既有的物理判据守（tests/test_103 / test_111 /
test_115 的骨级证据就是它），本模块只判形状、身份与拒绝 —— 不另判第二份。
"""
import ast
import json
import os
import shutil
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
import hashing                                      # noqa: E402 —— 判字节那件事的唯一一份实现
import tmp_root                                     # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
#: 命令行那条路用的那一对夹具（与记"改动前"那份读数时用的是同一对）。
CLI_MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
CLI_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
#: 交互那条路那一对夹具（短、便宜）。
SESSION_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
SESSION_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
#: 钉子上"另一个模型"：与 SESSION_MODEL 不同的那一份真资产。
OTHER_MODEL = CLI_MODEL
TMP = tmp_root.tmp_dir("t129-one-name-two-paths")

#: 命令行那条路记下来的读数（**加这一票之前**那一个二进制写出的那一份：同一份输入、同一串 flag）。
#: 它就是"逐字节不变"这句话的读数：换一行求值 / 换一份参数表就会红。
CLI_RECORDED_SHA256 = "d7dcf2d28953e619dab05dc9d6863f6887372735fa89e77d287a6e9685039b25"
CLI_RECORDED_BYTES = 19230
CLI_RECORDED_SAMPLES = "147 samples (21 frames x 7 bones)"
#: 命令行那条路那条旗标判据里那一句的开头（逐字；判据不抄整句）。
FLAG_SCOPE_MARK = "refusing to run because these flags would have no effect here"
#: 交互那条路上不成立的那几个开关（声明表那一行里的并集表说它们是"无头那条路"的）。
HEADLESS_ONLY = ("motion", "start", "end", "profile", "substeps", "vertices")
#: 那个形状开关：这条路只写 json 那个形状。
SHAPE_FLAG = "format"
SHAPE_ACCEPTED = "json"
SHAPE_REFUSED = "csv"
#: 那一句必须复述的话（拒绝 = 一个字节都没写）：钉子与形状那两句自己的话**一字不改**，用的还是它。
NOT_ONE_BYTE = "not one byte was written"
#: "这个参数不在这一条路上"那一族由**框架**生成（全仓只写一处），它的结句是这一句 —— 判据按这句话
#: 判"这次调用什么都没做"，不抄整句（整句的措辞是产品那一处的事实，不是判据的事实）。
NOTHING_DONE = "nothing was done"
#: 钉子那个反证开关（产品那一侧唯一的读处：src/session/app_session_readings.cpp 的 dump_bones）。
PIN_INJECTION = "MMDM_SESSION_MODEL_NAIL"
PIN_OFF = "off"
#: 声明表里那一行的稳定名（两条路共用它）与输出参数名。
NAME = "dump_bones"
OUTPUT = "output"
#: 交互那条路上那根钉子。
PIN = "model"
#: 那七条拒绝 + 那个形状拒绝有可能写出来、而必须**一个都没留下**的那几份产物（驱动脚本与判据
#: 读的是同一份名单：脚本里那个名字由这一份插进去）。
REFUSED_PRODUCTS = ("csv.csv", "wrong.jsonl", "switch-motion.jsonl", "switch-start.jsonl",
                    "switch-end.jsonl", "switch-profile.jsonl", "switch-substeps.jsonl",
                    "switch-vertices.jsonl")


def refused_product_markers():
    return sorted("LEFT_BEHIND_" + name.replace(".", "_").replace("-", "_").upper()
                  for name in REFUSED_PRODUCTS)


#: 会话状态文档里判"什么都没做"用的那几格。
STATE_CELLS = ("frame", "account_lines", "bones")
#: 端口 run 答案里那几格。
DATA = "data"
EXIT_CODE = "exit_code"
REFUSAL = "refusal"
TEXT = "text"
SCRIPT_ENTRY = "python"
#: 拒绝的码（期望值来自 ADR-0024 那张表，不是被测代码造出来的）。
REFUSED_CODE = 2


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


#: 那条"值的组合"规则要的骨名（这个模型的第一根骨；规则在跑之前就答，名字本身只走参数表校验）。
BONE = "全ての親"


def digest_of(stage, name):
    """那一份产物的 sha256（判字节这件事自己去 tools/hashing.py 取，不另写一份实现）。"""
    return hashing.sha256_file(os.path.join(stage, name))


def os_path(*parts):
    path = os.path.join(TMP, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def run_mmdm(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_mmdm got unexpected keyword arguments: %r" % (kwargs,))
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def run_gui(*argv, **kwargs):
    """窗口那一侧的 launcher：Qt 的 bin 前置进 PATH、固定 offscreen（不靠跑它的那台机器）。"""
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got unexpected keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["MMDM_DATA_DIR"] = os.path.join(TMP, "data")
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS", PIN_INJECTION):
        env.pop(name, None)
    env.update(extra)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def fields_of(stdout):
    """脚本 / 探针打出来的 KEY VALUE 行 -> {KEY: [值...]}（值保持字符串，判据自己转）。"""
    found = {}
    for line in (stdout or "").splitlines():
        key, sep, value = line.partition(" ")
        if sep and key.isupper():
            found.setdefault(key, []).append(value.strip())
    return found


def only(fields, key):
    """一行 KEY VALUE 读数里唯一的那一个值（重复出现说明读数不止一处，判据要看得见）。"""
    values = sorted(set(fields.get(key) or []))
    if len(values) != 1:
        raise AssertionError("the reading %s is not exactly one value: %r" % (key, values))
    return values[0]


def one_refusal(fields, key):
    """一行 FACE <名字> <类名> <码> <那一句的 repr> 的读数 -> (类名, 码, 那一句)。"""
    values = sorted(set(fields.get(key) or []))
    if len(values) != 1:
        raise AssertionError("the reading %s is not exactly one line: %r" % (key, values))
    #   这一格的值是 <异常类> <码> <那一句的 repr>（标记本身已经是这一格的键了；repr 里自带空格，
    #   所以按前两个词切、剩下那一段整段还原）。
    parts = values[0].split(" ")
    if len(parts) < 3 or not parts[1].isdigit():
        raise AssertionError("the reading %s is not <class> <code> <sentence>: %r" % (key, values[0]))
    sentence = ast.literal_eval(" ".join(parts[2:]))
    return parts[0], int(parts[1]), sentence


def strip_label(sentence):
    """那一句具名拒绝去掉**各面自己的装饰**：日志那一行的 [FAIL] 标记，以及调用方给的名字标签
    （两个面的标签都是那条命令自己的名字）。剩下的那一句必须是逐字相同的一句。"""
    text = sentence
    if text.startswith("[FAIL] "):
        text = text[len("[FAIL] "):]
    head, sep, rest = text.partition(": ")
    return rest if sep and head.endswith(NAME) else text


def api_json():
    proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("--api-json is not green (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    return json.loads(proc.stdout)


#: 出口报的那几个拒绝类的名字（缓存：这一个模块只问一次 --api-json）。判据说"这是一次拒绝"时问的是
#: **出口**那一份声明（哪个类是拒绝、它报几），不自己列一份类名单。
_REFUSAL_CLASSES = None


def refusal_classes():
    global _REFUSAL_CLASSES
    if _REFUSAL_CLASSES is None:
        module = api_json().get("python_module") or {}
        _REFUSAL_CLASSES = set(str(row.get("exception", "")) for row in module.get("refusals") or []
                               if int(row.get("exit_code", -1)) == REFUSED_CODE)
    return _REFUSAL_CLASSES


def api_entry(payload, name):
    for entry in payload.get("operators") or []:
        if entry.get("name") == name:
            return entry
    raise AssertionError("the exit does not report the operator %s" % name)

#: 那六条"命令行那条路今天有的拒绝"（名字 / argv / 码 / 结论里必须点到的串 / 为什么要判它）。
#: 期望的码与那一串都是**改动前**那一跑的读数（判据不自己发明一套）。
def headless_refusal_cases(product):
    return (
        ("missing --output", [NAME, "--model", CLI_MODEL], 2, "--output"),
        ("missing --model", [NAME, "--output", product], 2, "--model"),
        ("substeps without a profile", [NAME, "--model", CLI_MODEL, "--output", product,
                                        "--substeps", "2"], 2, FLAG_SCOPE_MARK),
        ("--end before --start", [NAME, "--model", CLI_MODEL, "--output", product, "--start", "5",
                                  "--end", "2"], 1, "before --start"),
        ("an unknown --format", [NAME, "--model", CLI_MODEL, "--output", product, "--format", "xml"],
         1, "unknown --format"),
        ("a profile that cannot be read", [NAME, "--model", CLI_MODEL, "--output", product,
                                           "--profile", "no-such-profile-at-all"], 1, "no-such-profile-at-all"),
    )


class TheHeadlessPathIsUnchangedTest(unittest.TestCase):
    """命令行那条路：同一份输入、同一串 flag 的产物与结论与加这一票之前**逐字节相同**。"""

    def test_it_still_writes_the_recorded_bytes(self):
        product = os_path("headless", "cli.jsonl")
        rm(product)
        proc = run_mmdm(NAME, "--model", CLI_MODEL, "--motion", CLI_MOTION, "--start", "0",
                        "--end", "20", "--output", product)
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        self.assertTrue(os.path.isfile(product), "the headless path wrote nothing")
        self.assertEqual(hashing.sha256_file(product), CLI_RECORDED_SHA256,
                         "the headless path's bytes are not the ones it wrote before this change"
                         " (model=%s motion=%s start=0 end=20)" % (CLI_MODEL, CLI_MOTION))
        self.assertIn(CLI_RECORDED_SAMPLES, proc.stdout,
                      "the conclusion's sample count changed: %s" % fold(proc.stdout))
        self.assertIn(str(CLI_RECORDED_BYTES) + " bytes", proc.stdout,
                      "the conclusion's byte count changed: %s" % fold(proc.stdout))

    def test_a_second_run_writes_the_same_bytes(self):
        second = os_path("headless", "cli-again.jsonl")
        rm(second)
        again = run_mmdm(NAME, "--model", CLI_MODEL, "--motion", CLI_MOTION, "--start", "0",
                         "--end", "20", "--output", second)
        self.assertEqual(again.returncode, 0, fold(again.stdout + again.stderr))
        self.assertEqual(hashing.sha256_file(second), CLI_RECORDED_SHA256,
                         "the same input did not write the same bytes twice")

    def test_the_two_paths_write_the_same_shape_on_one_frame(self):
        #   同一帧上两条路各写一份：**字段与数字写法**必须逐字相同（每行都是 frame/bone/idx/m 那四个
        #   键、同一份数字写法），而且两边写的是同一批骨。数值**不**逐字节相同 —— 会话那一侧带着这个
        #   会话的物理（profile / substeps），无头那一次没有 stepper：这是两条路各自真的需要的东西。
        cli = os_path("headless", "one-frame.jsonl")
        rm(cli)
        proc = run_mmdm(NAME, "--model", SESSION_MODEL, "--motion", SESSION_MOTION, "--start", "3",
                        "--end", "3", "--output", cli)
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        interactive = os.path.join(DRIVE_FIELDS["stage"], "new.jsonl")
        self.assertTrue(os.path.isfile(interactive), "the interactive path wrote nothing to compare")
        read = lambda path: [json.loads(line) for line in
                             open(path, encoding="utf-8").read().strip().splitlines()]
        headless_rows, interactive_rows = read(cli), read(interactive)
        self.assertTrue(headless_rows and interactive_rows, "one of the two products is empty")
        self.assertEqual([list(row) for row in interactive_rows], [list(row) for row in headless_rows],
                         "the two paths do not write the same fields in the same order per bone")
        self.assertEqual([row["bone"] for row in interactive_rows], [row["bone"] for row in headless_rows],
                         "the two paths do not write the same bones")
        self.assertEqual([row["frame"] for row in interactive_rows],
                         [row["frame"] for row in headless_rows],
                         "the two paths do not label the frame the same way")
        #   数值的渲染是**同一处实现**：两份产物都走 io/json_writer 的 json::number（%.9g，float32
        #   逐位往返）。拿"根骨那一行"当读数：它在两条路上都是单位阵，所以那一行的**每一个字节**都必须
        #   相同 —— 数值不同是两条路真的算了不同的东西（会话那一侧带的是这个会话自己的物理与求值器），
        #   渲染不同就是两份实现漂了。
        first_line = lambda path: open(path, encoding="utf-8").readline().strip()
        self.assertEqual(first_line(interactive), first_line(cli),
                         "the root bone's line (the identity matrix on both paths) is not byte for byte the"
                         " same => the two paths do not render numbers with the one implementation"
                         " (json::number, src/io/json_writer.cpp)")

    def test_a_rule_about_the_values_themselves_is_asked_on_both_paths(self):
        #   "flag 适用域"那一问**按路**问，而两族规则要的答案不一样：
        #   * dump_bones 那条说的是"这几个 flag 只在**无头那一跑**上才谈得上效果"（--substeps 无
        #     --profile）⇒ 交互那条路上它答"没问题"，因为那条路对这些参数有它自己的具名拒绝
        #     （上面那一条判的就是那句话）。
        #   * motion_set_key 那条说的是**值的组合**："--translation 与 --rotation 一个都没给"⇒ 它会
        #     重写那个键却什么新值都没给，绿色码会被读成一次真发生过的编辑 —— 这条**两条路上都成立**，
        #     而且交互那条路真的会在那个骨、那一帧上写下一条件。
        #   这里同一次运行里两条路各读一次：同码、同句（除各面自己的名字标签之外逐字相同）。
        fields = DRIVE_FIELDS["fields"]
        invoke = one_refusal(fields, "FACE_FLAG_SCOPE_INVOKE")
        execute = one_refusal(fields, "FACE_FLAG_SCOPE_EXECUTE")
        self.assertEqual(invoke[0], "FlagScopeError",
                         "the interactive path did not refuse a value combination the rule judges: %r"
                         % (invoke,))
        self.assertEqual(invoke[1], REFUSED_CODE,
                         "the interactive path answered %r where a refusal is %d: %s"
                         % (invoke[1], REFUSED_CODE, invoke[2]))
        self.assertIn("--translation", invoke[2], "the refusal does not name the values: %r" % (invoke[2],))
        self.assertIn("--rotation", invoke[2], "the refusal does not name the values: %r" % (invoke[2],))
        self.assertEqual(execute[0], "FlagScopeError",
                         "the headless path lost that rule: %r" % (execute,))
        self.assertEqual(strip_label(invoke[2]), strip_label(execute[2]),
                         "the same rule says different things on the two paths: %r vs %r"
                         % (invoke[2], execute[2]))

    def test_every_refusal_it_had_is_still_a_refusal_with_the_same_code(self):
        #   逐条：码相同、结论点到该点的那一处、而盘上**一个字节都没写**。
        #   "缺 --model" 那一格是本票最要紧的一条：它在表里不再是 required（交互那条路省略它 =
        #   用会话此刻那个模型），所以命令行那条路自己的这一条要求必须由**拒绝**说出来（rc=2），
        #   不许掉成"跑了但判定否"（rc=1）。
        product = os_path("headless", "refused.jsonl")
        for label, argv, code, needle in headless_refusal_cases(product):
            with self.subTest(case=label):
                rm(product)
                proc = run_mmdm(*argv)
                text = proc.stdout + proc.stderr
                self.assertEqual(proc.returncode, code,
                                 "%s: rc=%d, expected %d: %s" % (label, proc.returncode, code, fold(text)))
                self.assertIn(needle, text,
                              "%s: the conclusion does not name %r: %s" % (label, needle, fold(text)))
                self.assertFalse(os.path.isfile(product),
                                 "%s: a product was left behind (that refusal wrote something)" % label)
                self.assertFalse(os.path.isfile(product + ".part"),
                                 "%s: half a product was left behind" % label)


#: 会话里那一次改动（与 test_98 用的同一格：位置分量 pz = 3.5）。
EDIT_COMPONENT = "pz"
EDIT_VALUE = "3.5"

#: 这一段脚本就是两条路那一次运行（它的读数被两个类共用：一份实现、两个面）。
DRIVE = """
import json
import os

import mmdm

out = os.environ["T129_DIR"]
model = os.environ["T129_MODEL"]
motion = os.environ["T129_MOTION"]
other = os.environ["T129_OTHER"]


def state():
    now = mmdm.invoke_operator('state')['data']
    return {key: now[key] for key in ("frame", "account_lines", "bones")}


def show(tag, call):
    try:
        answer = call()
        data = answer.get("data") if isinstance(answer, dict) else None
        print("READING_%s %s" % (tag, json.dumps(data, sort_keys=True)))
    except BaseException as exc:
        print("FACE_%s %s %s %r" % (tag, type(exc).__name__, getattr(exc, "exit_code", "<none>"),
                                    str(exc)))


mmdm.invoke_operator('open_model', path=model)['data']
mmdm.invoke_operator('open_motion', path=motion)['data']
mmdm.invoke_operator('set_frame', frame=3)['data']
mmdm.invoke_operator('select_bone', index=0)['data']

#   无头那条路先跑一次（同一串参数、同一份文件）：它是"读数从文件来"那一侧的对照臂。
exec_once = os.path.join(out, "exec-before.jsonl")
show("EXECUTE", lambda: mmdm.execute_operator("dump_bones", model=model, motion=motion, start="0",
                                              end="3", output=exec_once))

new = os.path.join(out, "new.jsonl")
show("INVOKE", lambda: mmdm.invoke_operator("dump_bones", output=new))
print("NEW_FIRST %s" % open(new, encoding="utf-8").readline().strip())
print("NEW_FRAME %s" % json.loads(open(new, encoding="utf-8").readline())["frame"])

#   会话里改一格（改的是**这个会话此刻的状态**，盘上那两个文件没动）：交互那条路写出的字节必须
#   跟着变，而无头那条路再跑一次必须还是同一份字节 —— "两条路的读数从哪儿来"由这一对判。
edited = os.path.join(out, "edited-op.jsonl")
show("EDIT", lambda: mmdm.invoke_operator('edit_pose', component=EDIT_ONE_COMPONENT, value=EDIT_ONE_VALUE)['data'])
#   改一格之后把它写成**这一帧的键**：这样"这次改动"是会话自己那份数据（盘上那两个文件里没有），
#   而这一帧的姿势与位移也就跟着变了。
show("KEY", lambda: mmdm.invoke_operator('keypose', bone=None, frame=3)['data'])
show("INVOKE_EDITED", lambda: mmdm.invoke_operator("dump_bones", output=edited))
exec_again = os.path.join(out, "exec-after.jsonl")
show("EXECUTE_AGAIN", lambda: mmdm.execute_operator("dump_bones", model=model, motion=motion, start="0",
                                                    end="3", output=exec_again))

show("SHAPE_JSON", lambda: mmdm.invoke_operator("dump_bones", output=os.path.join(out, "json.jsonl"),
                                                format="json"))

#   flag 适用域那一问**按路**问：一条规则说"这几个 flag 只在无头那一跑上才谈得上效果"（dump_bones 的
#   --substeps 无 --profile），另一条说**值的组合**（motion_set_key 一个值都没给）。后者两条路上都成立
#   —— 这里同一次运行里两条路各读一次：都必须是同码同句的拒绝。
show("FLAG_SCOPE_INVOKE", lambda: mmdm.invoke_operator("motion_set_key", bone=BONE_NAME, frame="7"))
show("FLAG_SCOPE_EXECUTE", lambda: mmdm.execute_operator("motion_set_key", bone=BONE_NAME, frame="7"))
show("PIN_RIGHT", lambda: mmdm.invoke_operator("dump_bones", output=os.path.join(out, "right.jsonl"),
                                               model=model))
show("PIN_OMITTED", lambda: mmdm.invoke_operator("dump_bones", output=os.path.join(out, "omitted.jsonl")))

print("STATE_BEFORE_REFUSALS %s" % json.dumps(state(), sort_keys=True))
for flag in ("motion", "start", "end", "profile", "substeps", "vertices"):
    path = os.path.join(out, "switch-" + flag + ".jsonl")
    show("SWITCH_" + flag.upper(),
         lambda flag=flag, path=path: mmdm.invoke_operator("dump_bones", output=path, **{flag: "1"}))
show("SWITCH_FORMAT", lambda: mmdm.invoke_operator("dump_bones", output=os.path.join(out, "csv.csv"),
                                                   format="csv"))
show("PIN_WRONG", lambda: mmdm.invoke_operator("dump_bones", output=os.path.join(out, "wrong.jsonl"),
                                               model=other))
print("STATE_AFTER_REFUSALS %s" % json.dumps(state(), sort_keys=True))

print("SHAPE_JSON_WROTE %s" % os.path.isfile(os.path.join(out, "json.jsonl")))
for name in PRODUCT_LIST:
    print("LEFT_BEHIND_%s %s" % (name.replace(".", "_").replace("-", "_").upper(),
                                 os.path.isfile(os.path.join(out, name))))
"""

DRIVE_FIELDS = {}


def drive_launch(env_extra=None, label="t129"):
    """那一次脚本入口（两条路都在里面跑）：返回它印出来的 KEY VALUE 读数。"""
    stage = os.path.join(TMP, "drive-" + label)
    os.makedirs(stage, exist_ok=True)
    script = os.path.join(stage, "drive.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        #   脚本里那两个值由判据这一侧插进去：一份出处（常量），两个地方读的是同一份。
        handle.write(DRIVE.replace("PRODUCT_LIST", repr(list(REFUSED_PRODUCTS)))
                     .replace("EDIT_ONE_COMPONENT", repr(EDIT_COMPONENT))
                     .replace("EDIT_ONE_VALUE", repr(EDIT_VALUE))
                     .replace("BONE_NAME", repr(BONE)))
    env = {"T129_DIR": stage, "T129_MODEL": SESSION_MODEL, "T129_MOTION": SESSION_MOTION,
           "T129_OTHER": OTHER_MODEL}
    if env_extra:
        env.update(env_extra)
    proc = run_gui(SCRIPT_ENTRY, "--script", script, "--model", SESSION_MODEL,
                   "--motion", SESSION_MOTION, env=env)
    if proc.returncode != 0:
        raise AssertionError("the script entry did not run cleanly (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    return fields_of(proc.stdout), stage


def setUpModule():
    #   先把这个模块自己的 scratch 清干净：驱动脚本写出来的那几份产物是**读数**，上一跑留下的残留
    #   会让"那一跑一个字节都没写"那几条在空转之后变成假红（实测：反证那一轮留下的
    #   switch-start.jsonl 让下一次整跑红在 marker 那一条上）。
    shutil.rmtree(TMP, ignore_errors=True)
    os.makedirs(TMP, exist_ok=True)
    DRIVE_FIELDS["fields"], DRIVE_FIELDS["stage"] = drive_launch()

class TheTwoPathsAreOneImplementationTest(unittest.TestCase):
    """这一族两条路的读数：这一帧的字节、这一族交出来的那两份数据、以及这族的拒绝。

    两条**已发布的前端**（脚本面与端口面）在同一个名字上是同一份实现这件事另有一个类：它要在
    **同一个会话**上跑那两面，所以住在 TheControlPortAnswersWithBothHalvesTest 那一台端口上。
    """

    def test_the_product_is_this_sessions_own_frame(self):
        #   写的是**这个会话此刻站的那一帧**（不是从第一帧重放出来的那一份）：帧号那一格就是它，
        #   而"从头重放"这件事由既有的物理判据（test_103 / test_111 / test_115）在骨级上判。
        self.assertEqual(only(DRIVE_FIELDS["fields"], "NEW_FRAME"), "3",
                         "the interrupted frame is not the one the session stood on: %s"
                         % only(DRIVE_FIELDS["fields"], "NEW_FIRST"))

    def test_this_entry_reads_this_sessions_state_and_the_headless_one_reads_the_files(self):
        #   两条路的分界不在"算得对不对"，在**读数从哪儿来**：会话里改了一格之后，交互那条路写出的
        #   字节跟着变（它读的是这个会话此刻的状态）；而无头那条路同一串参数再跑一次，写出的还是
        #   同一份字节（它读的是盘上那两个文件）。把交互那条路换成一个名字两条路里"物化 + 走无头"
        #   那一种坏形状（现场反证），前一半立刻红。
        stage = DRIVE_FIELDS["stage"]
        self.assertNotEqual(digest_of(stage, "edited-op.jsonl"), digest_of(stage, "new.jsonl"),
                            "a change made inside the session is invisible in what this entry writes =>"
                            " this entry is not reading this session's state")
        self.assertEqual(digest_of(stage, "exec-after.jsonl"), digest_of(stage, "exec-before.jsonl"),
                         "the headless path's bytes moved although the files it reads did not => this pair"
                         " cannot tell the two readings apart (and the session's change is not what the"
                         " headless path follows)")

    def test_the_interactive_answer_carries_the_state_half(self):
        data = json.loads(only(DRIVE_FIELDS["fields"], "READING_INVOKE"))
        self.assertIsInstance(data, dict, "the interactive answer's data half is not one object")
        for cell in ("surface", "frame", "has_session"):
            self.assertIn(cell, data, "the interactive answer's data half lacks %r" % cell)
        self.assertEqual(data["frame"], 3, "the answer is not about the frame the session stands on: %r" % data)

    def test_the_headless_answer_carries_a_data_half_of_its_own(self):
        #   这条算子声明带数据（交互那条路必须），所以**命令行那条路也要交得出**一份 JSON 对象 ——
        #   它说的是这一次真的写出去的那份产物。加这一格之前它什么都不交（"声明了却交不出"在两个
        #   出口是具名拒绝）。
        data = json.loads(only(DRIVE_FIELDS["fields"], "READING_EXECUTE"))
        self.assertIsInstance(data, dict, "the headless answer's data half is not one object")
        self.assertEqual(data.get("operation"), NAME, "the headless data half is not about this name: %r" % data)
        for cell in ("path", "format", "frames", "bones", "samples", "bytes"):
            self.assertIn(cell, data, "the headless data half lacks %r" % cell)
        self.assertTrue(os.path.isfile(data["path"]), "the data half names a product that is not there")


class TheInteractivePathRefusesWhatItDoesNotHonourTest(unittest.TestCase):
    """交互那条路上不成立的开关（与它不写的那个形状）一律**具名拒绝**，一个字节都不写。"""

    def test_each_switch_of_the_headless_path_is_a_named_refusal(self):
        #   判的是**结论与集合**，不是那一句的字节：码是那一份映射里的 2、异常是出口报的那四个拒绝类
        #   之一、句子点名那个开关、并且说清"什么都没做"。措辞本身只有一处出处（算子层的框架），
        #   所以这里**不**再抄一句进判据（那是第二份会漂的话）。
        fields = DRIVE_FIELDS["fields"]
        for flag in HEADLESS_ONLY:
            with self.subTest(flag=flag):
                name, code, sentence = one_refusal(fields, "FACE_SWITCH_" + flag.upper())
                self.assertEqual(code, REFUSED_CODE,
                                 "--%s: this entry answered %r (a refusal is %d): %s"
                                 % (flag, code, REFUSED_CODE, sentence))
                self.assertIn(name, refusal_classes(),
                              "--%s: refused as %s, which is not one of the refusal classes the exit reports"
                              " (%s)" % (flag, name, sorted(refusal_classes())))
                self.assertIn("--" + flag, sentence,
                              "--%s: the refusal does not name the switch: %r" % (flag, sentence))
                self.assertIn(NOTHING_DONE, sentence,
                              "--%s: the refusal does not say that nothing was done: %r" % (flag, sentence))

    def test_the_family_says_one_sentence_whatever_the_switch_is(self):
        #   "全仓只有一处措辞"在这里是可判的：六个开关的拒绝除了那个开关自己的名字以外逐字相同 ——
        #   同一句话替六个参数说话（不是六份各写一遍的措辞）。
        fields = DRIVE_FIELDS["fields"]
        shapes = set()
        for flag in HEADLESS_ONLY:
            _name, _code, sentence = one_refusal(fields, "FACE_SWITCH_" + flag.upper())
            shapes.add(sentence.replace("--" + flag, "--FLAG"))
        self.assertEqual(len(shapes), 1,
                         "the six switches of the headless path are refused with %d different sentences"
                         " (one parameter family, one sentence): %r" % (len(shapes), sorted(shapes)))

    def test_the_csv_shape_is_refused_and_the_json_shape_is_taken(self):
        fields = DRIVE_FIELDS["fields"]
        name, code, sentence = one_refusal(fields, "FACE_SWITCH_FORMAT")
        self.assertEqual(code, REFUSED_CODE, "the csv shape answered %r: %r" % (code, sentence))
        self.assertIn("--" + SHAPE_FLAG, sentence, "the refusal does not name the switch: %r" % sentence)
        self.assertIn("'" + SHAPE_REFUSED + "'", sentence,
                      "the refusal does not name the value it refused: %r" % sentence)
        self.assertIn(NOT_ONE_BYTE, sentence,
                      "the refusal does not say that nothing was written: %r" % sentence)
        #   --format json 收下：那一跑真的跑了（答案里那份数据就是这一族的那一份会话状态），
        #   而且它写出的那个产物在盘上。
        reading = json.loads(only(fields, "READING_SHAPE_JSON"))
        self.assertIn("has_session", reading,
                      "the json shape did not run through this entry: %r" % reading)
        self.assertEqual(only(fields, "SHAPE_JSON_WROTE"), "True",
                         "--format json was not taken (no product was written)")

    def test_the_refusals_wrote_nothing_at_all(self):
        fields = DRIVE_FIELDS["fields"]
        markers = refused_product_markers()
        #   先判"每一份可能被写出来的产物都有读数"：少一份读数就意味着这一条判据在**空转**
        #   （读数器认 KEY VALUE 那种行，拼错的标记会被它整个跳过 —— 那正是"没有判据"的样子）。
        self.assertEqual(sorted(name for name in fields if name.startswith("LEFT_BEHIND_")), markers,
                         "the drive did not report every product the refused calls could have written")
        for key in markers:
            with self.subTest(marker=key):
                self.assertEqual(only(fields, key), "False",
                                 "%s: a refused call left a product behind" % key)

    def test_the_refusals_did_not_move_the_session(self):
        fields = DRIVE_FIELDS["fields"]
        self.assertEqual(only(fields, "STATE_BEFORE_REFUSALS"), only(fields, "STATE_AFTER_REFUSALS"),
                         "the session moved while every one of those calls was refused (frame / account /"
                         " bones): %s -> %s" % (only(fields, "STATE_BEFORE_REFUSALS"),
                                                only(fields, "STATE_AFTER_REFUSALS")))


class TheModelPinIsANailTest(unittest.TestCase):
    """--model 在交互那条路上是钉子：点名了就必须是**这个会话此刻那个模型**。"""

    def test_a_model_that_is_not_this_session_s_one_is_refused_and_names_both(self):
        name, code, sentence = one_refusal(DRIVE_FIELDS["fields"], "FACE_PIN_WRONG")
        self.assertEqual(code, REFUSED_CODE, "naming another model answered %r: %r" % (code, sentence))
        self.assertIn("--" + PIN, sentence, "the refusal does not name the nail: %r" % sentence)
        self.assertIn(OTHER_MODEL, sentence, "the refusal does not name the value it judged: %r" % sentence)
        self.assertIn(SESSION_MODEL, sentence,
                      "the refusal does not name the model this session stands on: %r" % sentence)
        self.assertIn(NOT_ONE_BYTE, sentence.lower(),
                      "the refusal does not say that nothing was written: %r" % sentence)

    def test_naming_this_sessions_model_or_leaving_it_out_runs(self):
        fields = DRIVE_FIELDS["fields"]
        for tag in ("PIN_RIGHT", "PIN_OMITTED"):
            with self.subTest(case=tag):
                data = json.loads(only(fields, "READING_" + tag))
                self.assertEqual(data.get("frame"), 3, "%s: the answer is not about this session: %r"
                                 % (tag, data))


class ThePinIsReallyLiveTest(unittest.TestCase):
    """反证：$MMDM_SESSION_MODEL_NAIL=off 把这一格折掉（点名别的模型被静默采用）。

    开关是进程启动时读的，所以它**不可能**与上面那一次共用一台窗口。这一条自证的是"这一格真的是
    活的"：折掉它以后那一次调用不再拒绝（本模块判钉子那几条因此在那个二进制上会红）。
    """

    @classmethod
    def setUpClass(cls):
        cls.fields, cls.stage = drive_launch({PIN_INJECTION: PIN_OFF}, label="injected")

    def test_with_the_cell_dropped_the_wrong_model_is_silently_adopted(self):
        #   折掉那一格之后：那次调用**不再拒绝**（没有 FACE_PIN_WRONG 那一行），而是跑过去、
        #   交出一份答案 —— 也就是"点名别的模型被静默采用"那种坏法。
        self.assertEqual(self.fields.get("FACE_PIN_WRONG", []), [],
                         "the pin fired although %s=%s was set: %r"
                         % (PIN_INJECTION, PIN_OFF, self.fields.get("FACE_PIN_WRONG")))
        reading = only(self.fields, "READING_PIN_WRONG")
        self.assertIn("frame", reading,
                      "the wrong model was adopted and the call did not run: %r" % reading)

    def test_the_rest_of_the_run_is_unaffected_by_that_drop(self):
        #   一条臂里另一档仍然绿：折掉那一格不影响"这条路真的写了这个会话那一帧"。
        self.assertEqual(digest_of(self.stage, "new.jsonl"),
                         digest_of(DRIVE_FIELDS["stage"], "new.jsonl"),
                         "dropping the pin cell changed the product the interactive path writes")

#: 控制台那一段代码（跑在窗口面板上）：读回它交出来的那份数据的**类型与两格**。
CONSOLE_CODE = """
import mmdm

answer = mmdm.invoke_operator("dump_bones", output=os_environ_output)
data = answer["data"]
print("CONSOLE_DATA type=%s surface=%s frame=%s" % (type(data).__name__, data["surface"], data["frame"]))
"""


def console_code(product):
    return CONSOLE_CODE.replace("os_environ_output", "%r" % product)


class TheConsoleHandsOutTheSameShapeTest(unittest.TestCase):
    """控制台那条前方端：同一条 invoke 从**面板**上跑一遍，答案里那份数据也是解析好的对象。"""

    @classmethod
    def setUpClass(cls):
        cls.product = os_path("console", "console.jsonl")
        rm(cls.product)
        cls.proc = run_gui("window_probe", "--profile", "none",
                           "--op", "open-model:" + SESSION_MODEL,
                           "--op", "open-motion:" + SESSION_MOTION,
                           "--op", "frame:3",
                           "--op", "console:" + console_code(cls.product))

    def test_the_console_answer_carried_the_same_data_half(self):
        text = self.proc.stdout + self.proc.stderr
        found = [line for line in text.split("CONSOLE_DATA ") if line.startswith("type=")]
        self.assertTrue(found, "the console printed no reading of the answer's data half: %s" % fold(text))
        first = found[0].split(chr(10))[0]
        self.assertIn("type=dict", first, "the console's answer data is not one object: %r" % first)
        self.assertIn("surface=console", first,
                      "the console's answer data does not say which front end produced it: %r" % first)
        self.assertIn("frame=3", first, "the console's answer data is not about this session's frame: %r" % first)
        self.assertTrue(os.path.isfile(self.product), "the console path wrote nothing")


#: 端口上那一次脚本（**脚本面**）：同一个命令写一次、两处拒绝各写一次 —— 它印出来的读数与驱动脚本
#: 同一种形状（READING_ / FACE_ 那两种行），所以判据读它的那几行用的是同一个读法。
SCRIPT_FACE_PROBE = """
import json

import mmdm


def show(tag, call):
    try:
        answer = call()
        data = answer.get("data") if isinstance(answer, dict) else None
        print("READING_%s %s" % (tag, json.dumps(data, sort_keys=True)))
    except BaseException as exc:
        print("FACE_%s %s %s %r" % (tag, type(exc).__name__, getattr(exc, "exit_code", "<none>"),
                                    str(exc)))


show("BYTES", lambda: mmdm.invoke_operator("dump_bones", output=PRODUCT_PATH))
show("SWITCH_MOTION", lambda: mmdm.invoke_operator("dump_bones", output=SWITCH_PATH, motion="1"))
show("PIN_WRONG", lambda: mmdm.invoke_operator("dump_bones", output=PIN_PATH, model=OTHER_MODEL_PATH))
"""


def script_face_probe(product, switch_path, pin_path):
    return (SCRIPT_FACE_PROBE.replace("PRODUCT_PATH", "%r" % product)
            .replace("SWITCH_PATH", "%r" % switch_path)
            .replace("PIN_PATH", "%r" % pin_path)
            .replace("OTHER_MODEL_PATH", "%r" % OTHER_MODEL))


class TheControlPortAnswersWithBothHalvesTest(unittest.TestCase):
    """控制端口：run_operator 的**两条路**都交一份 JSON 对象（这条算子声明带数据），而这个命令在
    端口面与脚本面（同一个端口上的 run_script）上是**同一份实现**：同样的字节、同一句拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t129-two-paths")
        cls.invoke_product = os_path("port", "invoke.jsonl")
        cls.execute_product = os_path("port", "execute.jsonl")
        for path in (cls.invoke_product, cls.execute_product):
            rm(path)
        cls.opened = cls.port.ask_json({"op": "run_script",
                                        "script": "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\n"
                                                  "mmdm.invoke_operator('open_motion', path=%r)['data']\n"
                                                  "mmdm.invoke_operator('set_frame', frame=3)['data']\n"
                                                  % (SESSION_MODEL, SESSION_MOTION)})
        cls.invoke = cls.port.ask_json({"op": "run_operator", "operator": NAME,
                                        "params": {OUTPUT: cls.invoke_product},
                                        "context": "invoke"})
        cls.execute = cls.port.ask_json({"op": "run_operator", "operator": NAME,
                                         "params": {"model": SESSION_MODEL, "motion": SESSION_MOTION,
                                                    "start": "0", "end": "2", OUTPUT: cls.execute_product},
                                         "context": "execute"})
        #   **同一个名字在两个已发布的前端上**（同一个会话、同一个进程）：脚本面走 run_script，端口面走
        #   run_operator。两面读的是同一份实现，所以"同样的字节"与"同一句拒绝"比的就是这两份读数。
        #   两条面那两次拒绝写**同一个输出路径**：拒绝本来一个字节都不写，而拒绝那一句点名的就是那个
        #   路径 —— 路径不同的话比出来的差异是路径，不是这一条判据要看的东西。
        cls.script_product = os_path("port", "script.jsonl")
        cls.edited_product = os_path("port", "invoke-edited.jsonl")
        cls.script_edited_product = os_path("port", "script-edited.jsonl")
        cls.switch_product = os_path("port", "switch-motion.jsonl")
        cls.pin_product = os_path("port", "wrong.jsonl")
        for path in (cls.script_product, cls.edited_product, cls.script_edited_product):
            rm(path)
        cls.script_answer = cls.port.ask_json(
            {"op": "run_script",
             "script": script_face_probe(cls.script_product, cls.switch_product, cls.pin_product)})
        cls.script_faces = fields_of(cls.script_answer.get(TEXT) or "")
        cls.switch_refusal = cls.port.ask_json({"op": "run_operator", "operator": NAME,
                                                "params": {OUTPUT: cls.switch_product, "motion": "1"},
                                                "context": "invoke"})
        cls.pin_refusal = cls.port.ask_json({"op": "run_operator", "operator": NAME,
                                             "params": {OUTPUT: cls.pin_product, "model": OTHER_MODEL},
                                             "context": "invoke"})
        #   会话里改一格（驱动脚本那一次改的是同一格）：改完之后两面写出的还是同一份字节。
        cls.port.ask_json({"op": "run_script",
                           "script": "import mmdm\n"
                                     "mmdm.invoke_operator('select_bone', index=0)['data']\n"
                                     "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']\n"
                                     "mmdm.invoke_operator('keypose', bone=None, frame=3)['data']"
                                     % (EDIT_COMPONENT, EDIT_VALUE)})
        cls.invoke_edited = cls.port.ask_json({"op": "run_operator", "operator": NAME,
                                               "params": {OUTPUT: cls.edited_product},
                                               "context": "invoke"})
        cls.script_edited = cls.port.ask_json(
            {"op": "run_script",
             "script": "import mmdm\nmmdm.invoke_operator('dump_bones', output=%r)['data']"
                       % cls.script_edited_product})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_session_was_open(self):
        self.assertEqual(self.opened.get("exit_code"), 0,
                         "the port's script could not open a session: %s" % fold(json.dumps(self.opened)))
        #   脚本面那一跑自己也得是绿的：它那三行读数就是下面那两条判据的读数。
        self.assertEqual(self.script_answer.get(EXIT_CODE), 0,
                         "the script face's run was not green: %s" % fold(json.dumps(self.script_answer)))

    def test_the_invoke_answer_carries_a_data_object(self):
        self.assertEqual(self.invoke.get(EXIT_CODE), 0,
                         "the port's invoke answer is not green: %s" % fold(json.dumps(self.invoke)))
        data = self.invoke.get(DATA)
        self.assertIsInstance(data, dict, "the port's invoke answer has no data object: %s"
                              % fold(json.dumps(self.invoke)))
        self.assertEqual(data.get("frame"), 3, "the port's answer is not about this session's frame: %r" % data)
        self.assertTrue(os.path.isfile(self.invoke_product), "the port's invoke path wrote nothing")

    def test_the_execute_answer_carries_a_data_object(self):
        self.assertEqual(self.execute.get(EXIT_CODE), 0,
                         "the port's execute answer is not green: %s" % fold(json.dumps(self.execute)))
        data = self.execute.get(DATA)
        self.assertIsInstance(data, dict, "the port's execute answer has no data object: %s"
                              % fold(json.dumps(self.execute)))
        self.assertEqual(data.get("operation"), NAME, "the port's execute answer is not about this name: %r"
                         % data)
        self.assertTrue(os.path.isfile(self.execute_product), "the port's execute path wrote nothing")

    def test_the_same_command_on_the_two_faces_wrote_the_same_bytes(self):
        #   同一个名字在两个已发布的前端上（同一次会话、同一帧）写出的字节逐字节相同：一份实现、
        #   两个面各说自己的名字。
        for face, path in (("the port face", self.invoke_product), ("the script face", self.script_product)):
            self.assertTrue(os.path.isfile(path), "%s wrote nothing" % face)
        self.assertEqual(hashing.sha256_file(self.script_product), hashing.sha256_file(self.invoke_product),
                         "one name, two faces, one implementation: the two faces wrote different bytes")

    def test_after_a_change_inside_the_session_the_two_faces_agree_again(self):
        #   会话里改一格之后（驱动脚本那一条判的是"这一格真的进了字节"）：两面写出的还是同一份字节 ——
        #   "两条面说的是同一件事"在会话动过之后仍然成立。
        for face, path in (("the port face", self.edited_product),
                           ("the script face", self.script_edited_product)):
            self.assertTrue(os.path.isfile(path), "%s wrote nothing after the change" % face)
        self.assertEqual(hashing.sha256_file(self.edited_product),
                         hashing.sha256_file(self.script_edited_product),
                         "after the change the two faces disagree about the session they just edited")

    def test_the_same_refusal_says_the_same_thing_on_the_two_faces(self):
        #   一件拒绝在两个已发布的面上的对账：码相同、除各面自己的名字标签外那一句逐字相同
        #   （句子在实现那一处只写了一次）。
        for label, tag, answer, product in (
                ("a switch of the headless path", "SWITCH_MOTION", self.switch_refusal, self.switch_product),
                ("the model nail", "PIN_WRONG", self.pin_refusal, self.pin_product)):
            with self.subTest(case=label):
                _name, code, sentence = one_refusal(self.script_faces, "FACE_" + tag)
                port_code = answer.get(EXIT_CODE)
                self.assertEqual(code, REFUSED_CODE, "%s: the script face answered %s: %s"
                                 % (label, code, sentence))
                self.assertEqual(port_code, REFUSED_CODE, "%s: the port face answered %r: %s"
                                 % (label, port_code, fold(json.dumps(answer))))
                self.assertEqual(code, port_code, "%s: the two faces report different codes for one and the"
                                 " same refusal (%s vs %r)" % (label, code, port_code))
                self.assertEqual(
                    strip_label(sentence), strip_label(str(answer.get(REFUSAL) or "")),
                    "%s: the two faces do not say the same sentence (apart from each face's own name):"
                    " %r vs %r" % (label, sentence, answer.get(REFUSAL)))
                self.assertFalse(os.path.isfile(product),
                                 "%s: a refused call left a product behind (%s)" % (label, product))


class TheDeclarationTableSaysWhichPathTakesWhatTest(unittest.TestCase):
    """那一行声明的是**一个名字两条路**，而"哪条路需要谁"由那张并集表自己说得出来（机读出口那一份）。"""

    @classmethod
    def setUpClass(cls):
        cls.payload = api_json()

    def test_the_two_paths_are_reported_by_the_operator_itself(self):
        entry = api_entry(self.payload, NAME)
        self.assertIs(entry.get("answer_carries_data"), True,
                      "this operator does not declare the data half its two paths both hand out")
        self.assertTrue(entry.get("requires_context"),
                        "the interactive path needs a session, and the declaration has to say so: %r" % entry)
        params = dict((param["name"], param) for param in entry.get("params") or [])
        self.assertTrue(params.get(OUTPUT, {}).get("required"),
                        "the output parameter is the one both paths need, so it stays required: %r" % params)
        self.assertFalse(params.get(PIN, {}).get("required"),
                         "naming a model must be optional on the interactive path (the headless path's own"
                         " requirement is its own refusal): %r" % params.get(PIN))

    def test_the_exit_reports_this_row_in_exactly_one_block(self):
        #   一族名字只剩**一个**面：机读出口不再分两块讲同一件事 —— 顶层键集合里没有那个区块，
        #   而这一行在 operators 那一块里恰好出现一次（"一个名字一张表"的另一半：没有第二处渲染）。
        self.assertNotIn("session", self.payload,
                         "the machine-readable exit still reports a block of its own for that family"
                         " (top-level keys: %s)" % sorted(self.payload))
        rows = [entry for entry in self.payload.get("operators") or [] if entry.get("name") == NAME]
        self.assertEqual(len(rows), 1, "the exit reports %s in %d blocks (one name carries one table): %r"
                         % (NAME, len(rows), rows))


if __name__ == "__main__":
    unittest.main(verbosity=2)