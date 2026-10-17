#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SELF-TEST-MODULE: mise run bench -- the bench entry point and its runner CLI (the bench machine face)
"""bench 这台**机器**自己的契约：入口 CLI、runner CLI、以及一次跑留下的那两份读数。

抓的是 bench 的非产品那一半（ADR-0037 第四节：自检档的射程从「测试机器」扩到「仓库里非产品
的那一半」）。只测**外部行为**：退出码、判词文本、结果文件的行与字段；不测内部的类与私有顺序。

缝只有两个（spec 的 Testing Decisions）：`mise run bench` 的 CLI，与 bench runner 的 CLI。
待测项自己不各写一条机器判据 —— 它们本来就跑真产品。

假 bench 树里放的是**真的** runner 家族 + 两条**假**待测项（它们真跑、真起子进程、真写两份读数），
所以判据读到的每一样东西都是 runner 自己产出的，不是本模块拼的。

## 判据（每一条都有反证：先红 -> 修好 -> 转绿）

 1. **入口的参数与退出码**：构建参数被**点名**拒绝（rc=6，并给一句「去 mise run build」），
    `--mmdm <exe>` **隐含 --no-build** 并自己报一行，flag 缺值 / 不认识的参数也被点名拒绝；
    而 runner 那一段退出码（10..14）由入口**原样转交** —— 两边不许各写一份那张表。
 2. **结果文件有那几行**：人读那一份必须有机器前提那几格（平台 / 核数 / CPU 频率与电源策略 /
    醒着 / 这一跑自己量的那条标定 / 被量二进制的 sha256），每条待测项一行 `[ITEM]`（带它逐字那条命令行），
    名下至少一条 `[READING] duration_ms`；机读那一份与它**同源**（同一个记录器）。
 3. **收集真的收了两条，且它们没并行**：`[ITEM]` 行的条数、每一条各自的进程、以及两条的
    `[start_ms, end_ms]` 不许重叠（bench 自己就是那个安静括号）。
 4. **runner 自己的 CLI 也是缝**：不认识的参数被点名拒绝（rc=14）；一条机器前提真的量不出来
    => 红，且用「前提缺」那一个码（10），红里点名缺的是哪一格。
 5. **机器前提是硬的**：一格量不出来 ⇒ **拒绝跑** —— 判词逐格点名「哪一格、该给什么」、退出码是
    bench 那一段的 10、**不写结果文件**、一条待测项都不起。触发物**不是「人忘了声明」**（前提里已经没有
    那样一格了）：是**某一格自己的生产者**说它量不到 —— 这一次用窗口那一份二进制不在盘上（那一格
    真的量不出来），再让每一格各自把前提那一处弄坏试一次。
 6. **待测项身份是软的**：身份那四格（逐字命令行 / 哪一份预览 / 世界从哪一帧起）缺哪一格 ⇒ 那一条
    读数**进文件但标 invalid** 并点名它，同跑其余照出 —— 一份完整跑（invalid=0）与一条 invalid
    读数（invalid=1）在文件里读得出是两回事。
 7. **每条 [ITEM] 行说得清这条读数是哪一份二进制量出来的**（guest-exe=），[IDENTITY] 行带着它真跑的
    那条逐字命令行与预览 / 帧；文件头把**两份**二进制各自的 sha 都写下来。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
MISE_TASKS = os.path.join(ROOT, "mise-tasks")
BENCH = os.path.join(ROOT, "benchmarks")
for _path in (TOOLS, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing  # noqa: E402
import tmp_root  # noqa: E402 —— bench 的临时文件也只落这一个根
from run_all import block  # noqa: E402 —— 块声明的唯一入口（声明住在模块源码里）
from test_13_gui_shell import EXE_ENV as GUI_EXE_ENV  # noqa: E402
from test_13_gui_shell import QT_ARCH, QT_ENV, QT_VERSION  # noqa: E402 —— 窗口那一格只有这一份实现

PYTHON = sys.executable
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))

#: 假 bench 树里要放的**真的**那几份：runner 家族本身。
BENCH_RUNNER_PARTS = ("registry.py", "report.py", "premises.py", "run_bench.py")
#: 「哪一份窗口二进制」只有一份实现（tests/test_13_gui_shell.py）：假树里也放真的那一份，
#: 于是 window-exe 那一格在假树里走的是**同一条**解析，不另立一套。
WINDOW_PARTS = ("test_13_gui_shell.py",)
TOOL_PARTS = ("dsh_root.py",)
#: 入口脚本自己 import 的那几份（pin 前置 + 被量二进制的 sha256）。
ENTRY_PARTS = (os.path.join("tools", "pinned_python.py"),
              os.path.join("tools", "verify_python_pin.py"),
              os.path.join("tools", "hashing.py"))
#: 窗口那一格解析时 import 到的那几份支持模块（临时目录那条路只有一份实现：tests/tmp_root.py）。
WINDOW_SUPPORT_PARTS = ("tmp_root.py",)

TMP = tmp_root.tmp_dir("bench-machine-face")

#: 头里那几格前提都要在（spec 的第二章 + 票 02：被量二进制有**两份** —— 命令行那一份与窗口那一份）。
PREMISE_KEYS = ("platform", "cpu-count", "cpu-frequency", "power-policy", "machine-awake",
                "calibration", "exe", "exe-sha256", "window-exe", "window-exe-sha256")
ITEM_ROW = re.compile(r"^\[ITEM\] item=(?P<item>\S+) module=(?P<module>\S+) "
                      r"command=(?P<command>.*?) pid=(?P<pid>\S+) rc=(?P<rc>\S+) "
                      r"start_ms=(?P<start>\d+) end_ms=(?P<end>\d+) "
                      r"elapsed=(?P<elapsed>[0-9.]+)s readings=(?P<readings>\d+) "
                      r"status=(?P<status>\S+) guest-exe=(?P<guest>\S+) invalid=(?P<invalid>.*)$",
                      re.M)
#: 身份那几格是**待测项自己的话**（可能带空格：一条待测项可以一次跑两条臂），所以这里不假定
#: 它是单个 token —— 每一格到下一个格的名字为止。
IDENTITY_ROW = re.compile(r"^\[IDENTITY\] item=(?P<item>\S+) command=(?P<command>.*?) "
                          r"preview=(?P<preview>.*?) world_frame=(?P<world_frame>.*?) "
                          r"start_frame=(?P<start_frame>.*)$", re.M)
READING_ROW = re.compile(r"^\[READING\] item=(?P<item>\S+) key=(?P<key>\S+) "
                        r"value=(?P<value>.*)$", re.M)
RUN_ROW = re.compile(r"^\[RUN\] items=(?P<items>\d+) measured=(?P<measured>\d+) "
                      r"void=(?P<void>\d+) invalid=(?P<invalid>\d+) "
                      r"elapsed=(?P<elapsed>[0-9.]+)s$", re.M)
SHA256_ROW = re.compile(r"^[0-9a-f]{64}$")

#: 假仓库里那两条待测项（本模块的夹具，不是产品命令）：各自留下自己那一段的起止与 pid。
PROBE_MODULE = "import time\n\nfrom registry import bench_item\n\n\ndef read_only_first():\n    \"\"\"A read-only probe: the first item (this module is a fixture, not a product command).\"\"\"\n    start = time.time()\n    time.sleep(0.4)\n    return {\"command\": \"bench-probe --read-only --tag first\",\n            \"preview\": \"export\",\n            \"world_frame\": 0,\n            \"start_frame\": 0,\n            \"guest_exe\": \"bench-probe-guest.exe\",\n            \"readings\": {\"duration_ms\": 1}}\n\n\ndef read_only_second():\n    \"\"\"A read-only probe: the second item (this module is a fixture, not a product command).\"\"\"\n    start = time.time()\n    time.sleep(0.4)\n    return {\"command\": \"bench-probe --read-only --tag second\",\n            \"preview\": \"realtime\",\n            \"world_frame\": 12,\n            \"start_frame\": 3,\n            \"guest_exe\": \"bench-probe-guest.exe\",\n            \"readings\": {\"duration_ms\": 1}}\n\n\n# BENCH-ITEM: probe_first -- one read-only probe on the fake bench tree\n# BENCH-ITEM: probe_second -- one read-only probe on the fake bench tree\nBENCH_ITEMS = (\n    bench_item(\"probe_first\", \"a read-only probe: the first item\",\n               \"bench-probe --read-only --tag first\", read_only_first),\n    bench_item(\"probe_second\", \"a read-only probe: the second item\",\n               \"bench-probe --read-only --tag second\", read_only_second),\n)\n"

ONE_ITEM_MODULE = ("\n".join(["BENCH_ITEMS = (",
                                '    bench_item("probe_first", "a read-only probe: the first item",',
                                '               "bench-probe --read-only --tag first", read_only_first),',
                                ")"]) + "\n")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def make_fake_bench(name):
    """一棵假 bench 树：真的 runner 家族 + 真的入口 + 两条**假**待测项。"""
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    for part in ("", "benchmarks", "tests", "tools", "mise-tasks"):
        os.makedirs(os.path.join(repo, part), exist_ok=True)
    for part in BENCH_RUNNER_PARTS:
        shutil.copyfile(os.path.join(BENCH, part), os.path.join(repo, "benchmarks", part))
    shutil.copyfile(os.path.join(MISE_TASKS, "bench.py"),
                    os.path.join(repo, "mise-tasks", "bench.py"))
    for part in ENTRY_PARTS:
        shutil.copyfile(os.path.join(ROOT, part), os.path.join(repo, part))
    for part in WINDOW_SUPPORT_PARTS:
        shutil.copyfile(os.path.join(HERE, part), os.path.join(repo, "tests", part))
    for part in WINDOW_PARTS:
        shutil.copyfile(os.path.join(HERE, part), os.path.join(repo, "tests", part))
    for part in TOOL_PARTS:
        shutil.copyfile(os.path.join(ROOT, "tools", part), os.path.join(repo, "tools", part))
    write(os.path.join(repo, "benchmarks", "probe_items.py"), PROBE_MODULE)
    #   被量二进制**两份**都要真的在盘上（它们的 sha256 是文件头里那两格前提），而判据不许靠
    #   「本仓 build/ 下恰好也有」混过去。
    write(os.path.join(repo, "build", "mmdm.exe"), "not a real exe; only its sha is read\n")
    write(os.path.join(repo, "build", "mmdm_gui.exe"),
          "not a real window either; only its sha is read\n")
    #   窗口那一格的解析还要 Qt 的 <root>/bin：假树在候选顺序里**第三眼就该看到**的地方摆一个空的
    #   <repo>/.dsh/qt/<版本>/<arch>/bin，于是这一格不依赖跑它的那台机器装没装 Qt。
    os.makedirs(os.path.join(repo, ".dsh", "qt", QT_VERSION, QT_ARCH, "bin"), exist_ok=True)
    return repo


def bench_env(repo, extra=None):
    """假树里那一跑的环境：那两格（窗口二进制与它的 Qt 根）由夹具**点名**给。

    这里不许让跑它的那台机器插话：MMDM_GUI_EXE / MMDM_QT_ROOT 一律按假树重给 —— 外头真机设了
    什么，这一跑都看不见。缺前提那一半的判据靠 extra 把它们逐一摘掉（前提里已经没有「要人声明」
    的那一格了：每一格都由它自己的生产者量，量不到就说量不到）。
    """
    env = dict(os.environ)
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    env[GUI_EXE_ENV] = os.path.join(repo, "build", "mmdm_gui.exe")
    env[QT_ENV] = os.path.join(repo, ".dsh", "qt", QT_VERSION, QT_ARCH)
    for key, value in (extra or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def without_the_window_binary(repo):
    """让**窗口那一格真的量不出来**：把那一份二进制从盘上拿掉，夹具替它指路的那一格也摘掉。

    于是「窗口那一份在哪」由**那一格自己的生产者**回答（premises.py 走的是
    tests/test_13_gui_shell.py 那一份解析）：盘上没有、也没人指路 ⇒ 它交回「量不到」。
    -> 这一跑要摘掉的那一件环境（交给 run_runner / run_entry 的 extra）。
    """
    path = os.path.join(repo, "build", "mmdm_gui.exe")
    if not os.path.isfile(path):
        raise AssertionError("the fixture no longer writes the window binary this criterion removes"
                             " (%s)" % path)
    os.remove(path)
    return {GUI_EXE_ENV: None}


#: 机器前提那几格：spec 第二章那六格 + 被量二进制的两份（命令行那一份 + 窗口那一份）。
PREMISE_CELLS = ("platform", "cpu-count", "cpu-frequency", "power-policy", "machine-awake",
                 "calibration", "exe", "exe-sha256", "window-exe", "window-exe-sha256")
#: 一格前提被「弄坏」时它交回的那两句话（判据要能点名它们）。
BROKEN_VALUE = "cannot be measured (the fixture broke this cell)"
BROKEN_NEED = "give this fixture the cell it cannot measure"


def break_premise_cell(repo, key):
    """把假树里**某一格**前提弄成量不出来（真的 premises.py，只改那一行）。

    这一格一字不改地走真 runner：拒绝那一句是 runner 自己产出的，不是本模块拼的。
    """
    path = os.path.join(repo, "benchmarks", "premises.py")
    prefix = '        _cell("%s", ' % key
    lines = read(path).splitlines(keepends=True)
    for index, line in enumerate(lines):
        if line.startswith(prefix):
            lines[index] = '        _cell("%s", (False, "%s", "%s")),\n' % (key, BROKEN_VALUE,
                                                                             BROKEN_NEED)
            write(path, "".join(lines))
            return
    raise AssertionError("the premises no longer carry a cell named %r (no line starts with %r in"
                         " %s)" % (key, prefix, path))


#: 抹掉**第二条**假待测项身份里的那一格：这几处只属于它（两条的身份故意不同）。
#: command 不是单独一行（它跟 return { 同一行），所以它改成空串 —— 那也是"没声明"的一种形状。
IDENTITY_DROPS = (("command", '    return {"command": "bench-probe --read-only --tag second",',
                   '    return {"command": "",'),
                  ("preview", '            "preview": "realtime",\n', ""),
                  ("world_frame", '            "world_frame": 12,\n', ""),
                  ("start_frame", '            "start_frame": 3,\n', ""))


#: 「空串 = 没声明」那一半：把那一格改成全空白（全空白不是一句身份）。
IDENTITY_BLANKS = (("command", '    return {"command": "bench-probe --read-only --tag second",',
                    '    return {"command": "   ",'),
                   ("preview", '            "preview": "realtime",\n',
                    '            "preview": "   ",\n'),
                   ("world_frame", '            "world_frame": 12,\n',
                    '            "world_frame": "   ",\n'),
                   ("start_frame", '            "start_frame": 3,\n',
                    '            "start_frame": "   ",\n'))


#: 让第二条假待测项一跑就抛的那两行（消息本身是**多行**的：这一条试的正是「红了也读得回来」）。
#: 三引号里原样写，免得在两层转义里绕：生成的模块里就是下面这样（反斜杠 n 让消息真的折行）。
BOOM = '''    raise RuntimeError("the fixture blew up on purpose: first line\\n"
                       "second line of the message")
'''


def raise_in_item(repo):
    """把第二条假待测项改成**一跑就抛**（异常消息与它自己的 traceback 都是多行的）。"""
    path = os.path.join(repo, "benchmarks", "probe_items.py")
    text = read(path)
    needle = '    return {"command": "bench-probe --read-only --tag second",'
    if needle not in text:
        raise AssertionError("the fixture no longer hands back a second reading where this criterion"
                             " looks in %s" % path)
    write(path, text.replace(needle, BOOM + needle, 1))


def replace_identity(repo, old, new):
    """把假模块里那一处身份改掉（其余一字不动）—— 那条读数就该变成 invalid。"""
    path = os.path.join(repo, "benchmarks", "probe_items.py")
    text = read(path)
    if old not in text:
        raise AssertionError("the fixture no longer declares the identity line %r where this"
                             " criterion looks in %s" % (old, path))
    write(path, text.replace(old, new, 1))


def sha256_of(path):
    """一个文件的 sha256：期望值来自它的**字节**，不是被测实现算出来的。"""
    return hashing.sha256_file(path)


def result_files(results_dir):
    """某个结果目录里落下的文件（拒绝那一半的判据要能证明「一个也没有」）。"""
    if not os.path.isdir(results_dir):
        return []
    return sorted(os.listdir(results_dir))


def run_runner(repo, *args, **kwargs):
    """直接跑 runner：它的 CLI 与它写的那两份文件是被测对象。"""
    proc = subprocess.run([PYTHON, os.path.join("benchmarks", "run_bench.py"), *args],
                          cwd=repo, env=bench_env(repo, kwargs.pop("env", None)),
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=kwargs.pop("timeout", 300))
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_entry(repo, *args, **kwargs):
    """直接跑入口脚本（不经过 mise）：分流与退出码是它自己的契约。"""
    proc = subprocess.run([PYTHON, os.path.join("mise-tasks", "bench.py"), *args], cwd=repo,
                          env=bench_env(repo, kwargs.pop("env", None)), capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          timeout=kwargs.pop("timeout", 600))
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def result_paths(out):
    """那一跑落下的两条路径（人读那份在前）—— stdout 自己报出来的，不是猜的。"""
    return [line[len("[FILE] "):].split(" (")[0].strip() for line in out.splitlines()
            if line.startswith("[FILE] ")]




def result_body(body):
    """只要 [RESULT-BEGIN] .. [RESULT-END] 之间那一段（转录块里也有 [ITEM] 行，混进来就重复计数）。"""
    if "[RESULT-BEGIN]" not in (body or ""):
        return ""
    return body.split("[RESULT-BEGIN]", 1)[1].split("[RESULT-END]", 1)[0]


def item_rows(body):
    """那一份文本里的 [ITEM] 行（形状不对的那一行照样给出来，判据能点名它长什么样）。"""
    rows = []
    for line in result_body(body).splitlines():
        if not line.startswith("[ITEM] "):
            continue
        match = ITEM_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def header_fields(body):
    """文件头那几格（一次跑只写一次的前提）。-> {键: 值}"""
    fields, in_header = {}, False
    for line in (body or "").splitlines():
        if line == "[HEADER]":
            in_header = True
            continue
        if not in_header:
            continue
        if line == "[RESULT-BEGIN]":
            break
        key, _, value = line.partition(" = ")
        fields[key] = value
    return fields


#: runner 自己的退出码表（唯一实现在 benchmarks/run_bench.py：这里是**读**它，不是抄一份）。
EXIT_CODES = {}


def bench_exit(name):
    if not EXIT_CODES:
        sys.path.insert(0, BENCH)
        try:
            import run_bench
            EXIT_CODES.update({key: value for key, value in vars(run_bench).items()
                              if key.startswith("EXIT_")})
        finally:
            sys.path.remove(BENCH)
    return EXIT_CODES[name]


def bench_segment():
    """runner 那一份退出码段（唯一实现）：本模块只读它。"""
    if not hasattr(bench_segment, "_table"):
        sys.path.insert(0, BENCH)
        try:
            import run_bench
            bench_segment._table = list(run_bench.BENCH_EXIT_SEGMENT)
        finally:
            sys.path.remove(BENCH)
    return bench_segment._table


class TheEntryPointArgumentRoutingTest(unittest.TestCase):
    """入口只认两类参数：它自己的（--no-build）与 runner 的；构建参数**点名**拒绝。"""

    def test_a_build_argument_is_refused_by_name_and_names_the_build_command(self):
        repo = make_fake_bench("entry-build-arg")
        rc, out = run_entry(repo, "-DMMDM_PORTABLE_BUILD=ON")
        self.assertEqual(rc, 6, out)   # the entry point's own refusal, same code as mise run test
        self.assertIn("-DMMDM_PORTABLE_BUILD=ON", out,
                      "the verdict has to name the argument that was refused: %s" % out)
        self.assertIn("is a build argument", out,
                      "what this one needs is that it is a build argument, go to that command: %s" % out)
        self.assertIn("mise run build -- -DNAME=VALUE", out,
                      "the verdict has to name the command that argument really belongs to: %s" % out)
        self.assertNotIn("is not an argument", out,
                         "a build argument must not be judged an unknown name: %s" % out)
        self.assertNotIn("[OK] bench", out, "having refused it, it ran bench anyway: %s" % out)

    def test_a_build_argument_next_to_a_runner_argument_is_still_refused_by_name(self):
        repo = make_fake_bench("entry-build-arg-mixed")
        rc, out = run_entry(repo, "--no-build", "-DMMDM_GUI_OFF=1")
        self.assertEqual(rc, 6, out)
        self.assertNotIn("is not an argument", out,
                         "even mixed in it still has to be judged a build parameter: %s" % out)
        self.assertIn("mise run build -- -DNAME=VALUE", out)
        self.assertNotIn("[OK] bench", out)

    def test_own_exe_implies_no_build_and_says_so(self):
        repo = make_fake_bench("entry-own-exe")
        own = os.path.join(repo, "elsewhere", "my-mmdm.exe")
        write(own, "not a real exe; the runner never measures it here\n")
        rc, out = run_entry(repo, "--mmdm", own)
        self.assertEqual(rc, 0, out)
        self.assertIn("--no-build", out,
                      "the rule implied by --mmdm has to print a line of its own: %s" % out)
        self.assertIn("--mmdm %s" % own, out, out)
        #   --list 只收集：什么都不量。所以 --mmdm 与 --list 一起给必须被 runner 点名拒绝（14）。
        rc2, out2 = run_entry(repo, "--mmdm", own, "--list")
        self.assertEqual(rc2, bench_exit("EXIT_BAD_ARGUMENTS"), out2)
        self.assertIn("--list only collects", out2)

    def test_a_flag_without_its_value_is_refused_by_name(self):
        repo = make_fake_bench("entry-novalue")
        rc, out = run_entry(repo, "--mmdm")
        self.assertEqual(rc, 6, out)
        self.assertIn("takes a value", out)
        self.assertIn("--mmdm", out)
        self.assertNotIn("[OK] bench", out)

    def test_an_unknown_argument_is_refused_by_name(self):
        repo = make_fake_bench("entry-unknown")
        rc, out = run_entry(repo, "--fast")
        self.assertEqual(rc, 6, out)
        self.assertIn("--fast", out)
        self.assertIn("not an argument of mise run bench", out)
        self.assertIn("--no-build", out,
                      "the verdict has to list the task argument too: %s" % out)
        self.assertNotIn("[OK] bench", out)

    def test_the_bench_exit_segment_is_declared_in_both_places(self):
        """入口那一半与 runner 那一半是同一张表：各自的码与各自的含义都要点到。"""
        entry_text = read(os.path.join(MISE_TASKS, "bench.py"))
        for code, meaning in bench_segment():
            self.assertIn(str(code), entry_text,
                          "the entry point does not name bench exit code %d (%s)" % (code, meaning))
            self.assertIn(meaning, entry_text,
                          "the entry point does not say what bench exit code %d means" % code)
        self.assertIn("10..14", entry_text,
                      "the entry point has to report the bench segment as one segment: %s" % entry_text)


class TheRunnerResultFileTest(unittest.TestCase):
    """一次跑留下的那两份读数：前提那几格、逐项一行、名下至少一条 duration_ms，两份同源。"""

    def test_one_run_leaves_both_files_with_the_premises_and_the_readings(self):
        repo = make_fake_bench("runner-result-file")
        rc, out = run_runner(repo)
        self.assertEqual(rc, 0, out)
        paths = result_paths(out)
        self.assertEqual(len(paths), 2,
                         "one run leaves two files (text + machine readable twin): %s" % out)
        text_path, jsonl_path = paths
        self.assertTrue(text_path.endswith(".txt"), text_path)
        self.assertTrue(jsonl_path.endswith(".jsonl"), jsonl_path)
        self.assertEqual(os.path.splitext(text_path)[0], os.path.splitext(jsonl_path)[0],
                         "the two files have to share a stem, so they name the same run")
        body = read(text_path)
        header = header_fields(body)
        for key in PREMISE_KEYS:
            self.assertIn(key, header, "the file header carries no premise for %s: %s" % (key, body))
        self.assertIn("exe-sha256", header,
                      "the header has to name exactly which binary was measured: %s" % body)
        self.assertRegex(header.get("exe-sha256", ""), SHA256_ROW, header.get("exe-sha256"))
        rows = item_rows(body)
        self.assertEqual([row["item"] for row in rows], ["probe_first", "probe_second"],
                         "one [ITEM] line per collected item: %s" % body)
        for row in rows:
            self.assertNotIn("raw", row,
                             "this [ITEM] line is not shaped the way the result file says: %s"
                             % row.get("raw"))
            self.assertIn("bench-probe --read-only --tag", row["command"],
                          "every item carries the verbatim command line it ran: %s" % row)
            self.assertEqual(row["status"], "measured", row)
        readings = READING_ROW.findall(result_body(body))
        read_items = {row[0] for row in readings}
        self.assertEqual(read_items, {"probe_first", "probe_second"},
                         "every collected item has to own at least one reading: %s" % body)
        keys = {row[1] for row in readings}
        self.assertIn("duration_ms", keys,
                      "at least one real reading: the wall clock of the read-only command: %s" % body)
        run = RUN_ROW.search(body)
        self.assertIsNotNone(run, "the file has no [RUN] line: %s" % body)
        self.assertEqual(run.group("measured"), "2", run.group(0))
        self.assertEqual(run.group("items"), "2", run.group(0))
        #   机读那一份与这一份**同源**：头是同一批格，条目是同一批行。
        records = [json.loads(line) for line in read(jsonl_path).splitlines() if line.strip()]
        header_record = [item for item in records if item.get("kind") == "header"]
        self.assertEqual(len(header_record), 1, records)
        self.assertEqual(header_record[0]["fields"], header,
                         "the machine readable twin and the text file disagree on the premises")
        item_records = [item for item in records if item.get("kind") == "item"]
        self.assertEqual([item["item"] for item in item_records],
                         ["probe_first", "probe_second"], records)
        reading_records = [item for item in records if item.get("kind") == "reading"]
        self.assertTrue(any(item["key"] == "duration_ms" for item in reading_records),
                        reading_records)

    def test_a_run_whose_item_blew_up_is_still_read_one_row_per_item(self):
        """红了也要读得回来：一条待测项抛异常（多行 traceback）⇒ [ITEM] 行仍是一行一条。"""
        repo = make_fake_bench("item-raises")
        raise_in_item(repo)
        rc, out = run_runner(repo)
        self.assertEqual(rc, bench_exit("EXIT_ITEM_VOID"), out)
        text_path, _twin = result_paths(out)
        body = read(text_path)
        rows = item_rows(body)
        self.assertEqual([row["item"] for row in rows], ["probe_first", "probe_second"],
                         "a red run still has to read as one row per item: %s" % body)
        for row in rows:
            self.assertNotIn("raw", row,
                             "this [ITEM] line is not shaped the way the file says: %r"
                             % row.get("raw"))
        broken = rows[1]
        self.assertEqual(broken["status"], "void", broken)
        self.assertIn("RuntimeError", broken["invalid"], broken)
        self.assertIn("first line", broken["invalid"], broken)
        self.assertNotIn("\n", broken["invalid"],
                         "invalid= has to be folded into one line: %r" % broken["invalid"])
        #   完整的那一段在转录块里（帧与异常原文都读得到）
        self.assertIn("Traceback (most recent call last)", body, body)
        self.assertIn("RuntimeError: the fixture blew up on purpose", body, body)
        #   控制臂：同跑的另一条照旧有效（红只作废它自己）
        self.assertEqual((rows[0]["status"], rows[0]["invalid"]), ("measured", "-"), rows[0])

    def test_a_run_without_the_reading_lines_is_red_and_names_them(self):
        """反证：把 runner 写那一句 [READING] 摘掉 => 那一条待测项名下一条读数都不剩。"""
        repo = make_fake_bench("runner-no-reading")
        broken = os.path.join(repo, "benchmarks", "run_bench.py")
        text = read(broken)
        needle = "    for row in reading_rows:"
        self.assertIn(needle, text,
                      "the runner no longer writes the [READING] rows where this criterion looks")
        write(broken, text.replace(needle, "    for row in []:", 1))
        _rc, out = run_runner(repo)
        #   读数一行不剩 ⇒ 判据要红（这条反证不依赖 runner 自己的退出码怎么定：文件里少了几行
        #   就是少了几行，而少了的正是这一条判据在数的那几行）。
        body = read(result_paths(out)[0])
        rows = [row for row in READING_ROW.finditer(result_body(body))]
        self.assertEqual(rows, [],
                         "the faked run left reading rows behind: %s" % body)


class TheCollectionIsSerialTest(unittest.TestCase):
    """收集真的收了两条，而它们**没有并行**：一条一个子进程，括号里只有一条。"""

    def test_collection_collects_two_items_and_they_did_not_run_in_parallel(self):
        repo = make_fake_bench("serial-two-items")
        rc, out = run_runner(repo)
        self.assertEqual(rc, 0, out)
        #   --list 报的条数是收集那一格；一次真跑报的 [INFO] bench item 也是它。
        listed = [line for line in out.splitlines() if line.startswith("[INFO] bench item ")]
        self.assertEqual(len(listed), 2,
                         "the run reported something other than two items: %s" % out)
        rows = item_rows(read(result_paths(out)[0]))
        self.assertEqual(len(rows), 2,
                         "the result file holds something other than two items: %s" % out)
        pids = {row["pid"] for row in rows}
        self.assertEqual(len(pids), 2,
                         "one item is one subprocess: these two items ran in %d process(es): %s"
                         % (len(pids), rows))
        ordered = sorted(rows, key=lambda row: int(row["start"]))
        for earlier, later in zip(ordered, ordered[1:]):
            self.assertGreaterEqual(int(later["start"]), int(earlier["end"]),
                                    "%s started before %s ended: the two benchmark items ran in"
                                    " parallel (bench is the quiet bracket)"
                                    % (later["item"], earlier["item"]))

    def test_a_parallel_run_is_red_and_names_the_overlap(self):
        """反证：把 runner 的串行循环换成两个线程 => 判据必须红并点名是哪两条重叠了。"""
        repo = make_fake_bench("serial-parallel")
        broken = os.path.join(repo, "benchmarks", "run_bench.py")
        text = read(broken)
        #   改的是**串行那一段本身**：把「一条跑完再起下一条」换成「两条同时领走」。
        needle = "        records.append(run_one_item(entry))"
        self.assertIn(needle, text,
                      "the runner no longer has the serial loop this criterion judges")
        loop = ("\n".join(["        import concurrent.futures as _pool_module",
                           "        with _pool_module.ThreadPoolExecutor(max_workers=2) as _pool:",
                           "            records = list(_pool.map(run_one_item, collected))"]))
        write(broken, text.replace(needle, loop, 1))
        _rc, out = run_runner(repo)
        rows = item_rows(read(result_paths(out)[0]))
        ordered = sorted(rows, key=lambda row: int(row["start"]))
        overlapping = [(earlier["item"], later["item"]) for earlier, later
                       in zip(ordered, ordered[1:]) if int(later["start"]) < int(earlier["end"])]
        self.assertTrue(overlapping,
                        "the faked runner still ran its two items one after the other, so this"
                        " falsification proves nothing: %s" % rows)

    def test_a_module_that_declares_one_item_collects_one(self):
        """反证的另一半：收集集跟着声明走 —— 声明一条就只收一条。"""
        repo = make_fake_bench("serial-one-item")
        probe = os.path.join(repo, "benchmarks", "probe_items.py")
        text = read(probe)
        marker = "# BENCH-ITEM: probe_second -- one read-only probe on the fake bench tree"
        self.assertIn(marker, text, "the fixture no longer declares the second item")
        #   两条半边一起去：标记去掉、声明只留第一条。
        single = text.replace(marker, "", 1)
        single = single[:single.index("BENCH_ITEMS = (")] + ONE_ITEM_MODULE
        write(probe, single)
        rc, out = run_runner(repo, "--list")
        self.assertEqual(rc, 0, out)
        self.assertIn("1 benchmark item(s) collected", out)


class TheRunnerCliRefusalTest(unittest.TestCase):
    """runner 自己的 CLI 也是一个缝：不认识的参数被点名拒绝；机器前提量不出来 => 红。"""

    def test_an_unknown_argument_is_refused_by_name(self):
        repo = make_fake_bench("runner-unknown")
        rc, out = run_runner(repo, "--jobs", "2")
        self.assertEqual(rc, bench_exit("EXIT_BAD_ARGUMENTS"), out)
        self.assertIn("--jobs", out, out)
        self.assertIn("is not an argument of the bench runner", out)
        self.assertIn("--mmdm EXE", out,
                      "the verdict has to show the whole runner surface: %s" % out)

    def test_list_takes_no_measured_binary(self):
        repo = make_fake_bench("runner-list-mmdm")
        rc, out = run_runner(repo, "--list", "--mmdm", "no-such.exe")
        self.assertEqual(rc, bench_exit("EXIT_BAD_ARGUMENTS"), out)
        self.assertIn("--list only collects", out)

    def test_a_missing_premise_row_is_red_and_names_the_premise(self):
        """反证：机器前提那一行**整个没写**（bench 自己坏了）=> 红，且用「前提缺」那一个码。"""
        repo = make_fake_bench("runner-missing-premise")
        results = os.path.join(repo, "out")
        broken = os.path.join(repo, "benchmarks", "premises.py")
        text = read(broken)
        needle = '        _cell("machine-awake", awake_cell()),'
        self.assertIn(needle, text,
                      "the premises no longer carry machine-awake where this criterion looks")
        write(broken, text.replace(needle + "\n", "", 1))
        rc, out = run_runner(repo, "--results", results)
        self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
        self.assertIn("machine-awake", out,
                      "the red has to name which premise is missing: %s" % out)
        self.assertEqual(result_files(results), [],
                         "a run that could not write its premises may not write a result file"
                         " either: %s" % result_files(results))


class TheMachinePremiseIsHardTest(unittest.TestCase):
    """机器前提缺一格 ⇒ 拒绝跑：具名、非零（bench 那一段的 10）、不进读数、**不写结果文件**。"""

    def test_every_cell_measuring_is_green_and_one_cell_that_cannot_is_refused_by_name(self):
        """一格**真的**量不出来（不是「人忘了声明」）⇒ 具名拒绝；同一棵树里每格都量得到 ⇒ 绿。

        控制臂与反证跑的是**同一棵**假树，只差窗口那一份二进制在不在盘上：在 ⇒ 前提齐了、这一跑
        真的量下去（绿 + 两份读数落下）；不在（也没人替它指路）⇒ 那一格自己的生产者说它量不到。
        判据要的是那三样：判词点名**那一格**、退出码是 bench 那一段的 10、**不写结果文件**、
        一条待测项都不起。
        """
        repo = make_fake_bench("premise-window-missing")
        green, refused = os.path.join(repo, "out-green"), os.path.join(repo, "out-refused")
        rc, out = run_runner(repo, "--results", green)
        self.assertEqual(rc, 0, "with every cell measurable this run is green: %s" % out)
        self.assertEqual(len(result_files(green)), 2,
                         "a green run leaves its two files: %s" % result_files(green))

        rc, out = run_runner(repo, "--results", refused, env=without_the_window_binary(repo))
        self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
        self.assertIn("window-exe cannot be measured for this run", out,
                      "the red has to name the cell that cannot be measured: %s" % out)
        self.assertIn(GUI_EXE_ENV, out, "the red has to say what to give for it: %s" % out)
        self.assertEqual(result_files(refused), [],
                         "a refused run wrote a result file anyway: %s" % result_files(refused))
        self.assertIn("no result file was written", out,
                      "the refusal has to say that it left no reading behind: %s" % out)
        self.assertNotIn("[FILE] ", out, "it refused and reported a result file anyway: %s" % out)
        self.assertNotIn("bench item ", out, "it refused and started measuring anyway: %s" % out)

    def test_a_binary_that_is_not_on_disk_is_a_missing_premise(self):
        repo = make_fake_bench("premise-no-binary")
        results = os.path.join(repo, "out")
        rc, out = run_runner(repo, "--mmdm", os.path.join(repo, "build", "no-such.exe"),
                             "--results", results)
        self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
        self.assertIn("exe-sha256 cannot be measured for this run", out, out)
        self.assertIn("--mmdm", out, "the red has to name the escape hatch: %s" % out)
        self.assertEqual(result_files(results), [], result_files(results))

    def test_every_machine_premise_that_cannot_be_measured_refuses_by_name(self):
        for key in PREMISE_CELLS:
            with self.subTest(cell=key):
                repo = make_fake_bench("premise-" + key)
                results = os.path.join(repo, "out")
                break_premise_cell(repo, key)
                rc, out = run_runner(repo, "--results", results)
                self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
                self.assertIn("%s cannot be measured for this run" % key, out, out)
                self.assertIn(BROKEN_NEED, out,
                              "the red has to say what to give for %r: %s" % (key, out))
                self.assertEqual(result_files(results), [], result_files(results))

    def test_the_entry_point_passes_the_missing_premise_refusal_through(self):
        repo = make_fake_bench("entry-premise-window")
        rc, out = run_entry(repo, "--no-build", env=without_the_window_binary(repo))
        self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
        self.assertIn("window-exe cannot be measured for this run", out, out)
        self.assertNotIn("[OK] bench", out)


class TheItemIdentityIsSoftTest(unittest.TestCase):
    """待测项的身份是软的：缺一格 ⇒ 那条读数进文件但标 invalid（带为什么），同跑其余照出。"""

    def test_a_complete_run_and_a_run_with_one_invalid_reading_read_differently(self):
        clean = make_fake_bench("identity-clean")
        rc, out = run_runner(clean)
        self.assertEqual(rc, 0, out)
        clean_text, _clean_twin = result_paths(out)
        clean_body = read(clean_text)
        self.assertEqual(RUN_ROW.search(clean_body).group("invalid"), "0", clean_body)
        self.assertNotIn("missing-premise", clean_body, clean_body)
        self.assertEqual([row["invalid"] for row in item_rows(clean_body)], ["-", "-"], clean_body)

        broken = make_fake_bench("identity-one-missing")
        replace_identity(broken, *[drop[1:] for drop in IDENTITY_DROPS if drop[0] == "preview"][0])
        rc2, out2 = run_runner(broken)
        self.assertEqual(rc2, bench_exit("EXIT_ITEM_INVALID"), out2)
        broken_text, broken_twin = result_paths(out2)
        broken_body = read(broken_text)
        rows = item_rows(broken_body)
        self.assertEqual([row["item"] for row in rows], ["probe_first", "probe_second"], broken_body)
        self.assertEqual(rows[0]["status"], "measured", rows[0])
        self.assertEqual(rows[0]["invalid"], "-", rows[0])
        self.assertTrue(rows[1]["invalid"].startswith("missing-premise"),
                        "the reading without an identity has to be marked invalid: %s" % rows[1])
        self.assertIn("preview", rows[1]["invalid"],
                      "the invalid line has to name the cell that is missing: %s" % rows[1])
        run = RUN_ROW.search(broken_body)
        self.assertEqual((run.group("items"), run.group("measured"), run.group("invalid")),
                         ("2", "1", "1"),
                         "one complete run and one invalid reading are two different things: %s"
                         % run.group(0))
        #   同跑里其余读数**一条不少**：两条待测项名下都还有 [READING] 行，机读孪生也在。
        self.assertEqual(sorted({row[0] for row in READING_ROW.findall(result_body(broken_body))}),
                         ["probe_first", "probe_second"], broken_body)
        self.assertTrue(os.path.isfile(broken_twin), broken_twin)

    def test_each_identity_cell_that_is_dropped_is_named_in_that_reading(self):
        for key, old, new in IDENTITY_DROPS:
            with self.subTest(cell=key):
                repo = make_fake_bench("identity-drop-" + key)
                replace_identity(repo, old, new)
                rc, out = run_runner(repo)
                self.assertEqual(rc, bench_exit("EXIT_ITEM_INVALID"), out)
                rows = item_rows(read(result_paths(out)[0]))
                broken = [row for row in rows if row["item"] == "probe_second"][0]
                self.assertTrue(broken["invalid"].startswith("missing-premise"), broken)
                self.assertIn(key, broken["invalid"], broken)
                untouched = [row for row in rows if row["item"] == "probe_first"][0]
                self.assertEqual((untouched["status"], untouched["invalid"]), ("measured", "-"),
                                 untouched)

    def test_an_identity_cell_that_is_only_blank_is_as_missing_as_an_absent_one(self):
        for key, old, new in IDENTITY_BLANKS:
            with self.subTest(cell=key):
                repo = make_fake_bench("identity-blank-" + key)
                replace_identity(repo, old, new)
                rc, out = run_runner(repo)
                self.assertEqual(rc, bench_exit("EXIT_ITEM_INVALID"), out)
                rows = item_rows(read(result_paths(out)[0]))
                broken = [row for row in rows if row["item"] == "probe_second"][0]
                self.assertTrue(broken["invalid"].startswith("missing-premise"), broken)
                self.assertIn(key, broken["invalid"], broken)

    def test_a_two_arm_identity_is_a_legal_shape_and_stays_valid(self):
        """澄清（票 04）：一条待测项可以一次跑**两条臂**，身份那几格是它自己的话。

        门只判「在不在、空不空」：把两条臂都写进同一格（不拍平、不解析、不要求是数值）必须是
        **有效**读数 —— 否则 04 那条合法形状会被门判成 invalid。
        """
        repo = make_fake_bench("identity-two-arms")
        replace_identity(repo, '            "preview": "export",\n',
                         '            "preview": "real-time + export (one offscreen window each, in'
                         ' this one run)",\n')
        replace_identity(repo, '            "world_frame": 0,\n',
                         '            "world_frame": "real-time 600 / export 600",\n')
        replace_identity(repo, '            "start_frame": 0,\n',
                         '            "start_frame": "real-time 0 / export 0",\n')
        rc, out = run_runner(repo)
        self.assertEqual(rc, 0, "a two-arm identity is a legal shape (ticket 04), so this run is"
                                " green: %s" % out)
        text_path, twin_path = result_paths(out)
        rows = item_rows(read(text_path))
        self.assertEqual([(row["status"], row["invalid"]) for row in rows],
                         [("measured", "-"), ("measured", "-")], rows)
        body = read(text_path)
        self.assertIn("real-time + export (one offscreen window each, in this one run)", body, body)
        self.assertIn("real-time 600 / export 600", body, body)
        records = [json.loads(line) for line in read(twin_path).splitlines() if line.strip()]
        items = [item for item in records if item.get("kind") == "item"]
        self.assertEqual(items[0]["world_frame"], "real-time 600 / export 600", items[0])

    def test_each_item_line_says_which_binary_its_reading_came_from_and_what_its_identity_is(self):
        repo = make_fake_bench("identity-declared")
        rc, out = run_runner(repo)
        self.assertEqual(rc, 0, out)
        text_path, twin_path = result_paths(out)
        body = read(text_path)
        rows = item_rows(body)
        self.assertEqual([row["guest"] for row in rows],
                         ["bench-probe-guest.exe", "bench-probe-guest.exe"],
                         "every item line has to say which binary its reading came from: %s" % body)
        identities = IDENTITY_ROW.findall(result_body(body))
        self.assertEqual([row[:4] for row in identities],
                         [("probe_first", "bench-probe --read-only --tag first", "export", "0"),
                          ("probe_second", "bench-probe --read-only --tag second", "realtime", "12")],
                         "the identity rows have to carry the command line it ran, the preview and"
                         " the world's frames: %s" % identities)
        records = [json.loads(line) for line in read(twin_path).splitlines() if line.strip()]
        items = [item for item in records if item.get("kind") == "item"]
        self.assertEqual([(item["preview"], item["world_frame"], item["start_frame"])
                          for item in items],
                         [("export", 0, 0), ("realtime", 12, 3)],
                         "the machine readable twin carries the same identity: %s" % items)

    def test_the_header_names_both_binaries_with_their_own_sha256(self):
        repo = make_fake_bench("premise-both-binaries")
        rc, out = run_runner(repo)
        self.assertEqual(rc, 0, out)
        header = header_fields(read(result_paths(out)[0]))
        for key in PREMISE_KEYS:
            self.assertIn(key, header, "the header carries no premise for %s: %s" % (key, header))
        cli = os.path.join(repo, "build", "mmdm.exe")
        window = os.path.join(repo, "build", "mmdm_gui.exe")
        self.assertEqual(header["exe"], cli, header)
        self.assertEqual(header["exe-sha256"], sha256_of(cli), header)
        self.assertEqual(header["window-exe"], window, header)
        self.assertEqual(header["window-exe-sha256"], sha256_of(window), header)
        self.assertNotEqual(header["exe-sha256"], header["window-exe-sha256"],
                            "two binaries are two files: one sha cannot stand for both: %s" % header)

# BLOCK-MODULE: block_partition


def block_partition():
    """本模块的 25 条用例划成六块（一个类一块）。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度 —— 块数固定是六、不跟随 -j。
    它跑在规划阶段，所以**纯且廉价**：没有进程、没有文件，只有方法对象引用（改名 / 删用例会在这里
    当场炸）与每块一条理由。

    六块为什么彼此独立：每一条用例自己造**一棵**假 bench 树（build/test-tmp/bench-machine-face 下按
    用例名分的子目录，见 make_fake_bench），点在它自己那棵树上跑真的 runner 家族与真的入口；本模块
    没有 setUpClass / setUpModule，也没有模块级的可变缓存。于是没有两棵假树同名、没有一块读另一块
    写的东西 —— 何况整跑的锁认的是**那棵假树自己**的 build/test-tmp，每棵假树一把。最贵的两块
    （身份那六条、机器前提那四条）各自只是把同一条 runner 命令跑几遍，等的都是进程退出，不是钟界。
    """
    return (
        block("the-entry-point-arguments",
              "入口的参数与退出码那 6 条：每条各造一棵自己的假树（entry-build-arg / -mixed / "
              "own-exe / novalue / unknown / 退出码那一张表读的是源码），跑完就完，与另外五块不相交。",
              TheEntryPointArgumentRoutingTest.test_a_build_argument_is_refused_by_name_and_names_the_build_command,
              TheEntryPointArgumentRoutingTest.test_a_build_argument_next_to_a_runner_argument_is_still_refused_by_name,
              TheEntryPointArgumentRoutingTest.test_own_exe_implies_no_build_and_says_so,
              TheEntryPointArgumentRoutingTest.test_a_flag_without_its_value_is_refused_by_name,
              TheEntryPointArgumentRoutingTest.test_an_unknown_argument_is_refused_by_name,
              TheEntryPointArgumentRoutingTest.test_the_bench_exit_segment_is_declared_in_both_places),

        block("the-two-products-of-one-run",
              "一次跑留下的那两份读数那 3 条：runner-result-file / item-raises / runner-no-reading 各是"
              "自己那棵树，读的是那棵树自己写下的两份文件，与另外五块不相交。",
              TheRunnerResultFileTest.test_one_run_leaves_both_files_with_the_premises_and_the_readings,
              TheRunnerResultFileTest.test_a_run_whose_item_blew_up_is_still_read_one_row_per_item,
              TheRunnerResultFileTest.test_a_run_without_the_reading_lines_is_red_and_names_them),

        block("the-collection-is-serial",
              "收集那 3 条：serial-two-items / serial-parallel / serial-one-item 三棵自己的树，判的是那"
              "一次跑里两条待测项的时间窗有没有重叠 —— 那只在**它自己那次跑**里成立，与另外五块不相交。",
              TheCollectionIsSerialTest.test_collection_collects_two_items_and_they_did_not_run_in_parallel,
              TheCollectionIsSerialTest.test_a_parallel_run_is_red_and_names_the_overlap,
              TheCollectionIsSerialTest.test_a_module_that_declares_one_item_collects_one),

        block("the-runner-refusals",
              "runner 自己那几个具名拒绝（不认识的那个参数 / --list 不收被量二进制 / 缺一行前提）："
              "各一棵自己的树，与另外五块不相交。",
              TheRunnerCliRefusalTest.test_an_unknown_argument_is_refused_by_name,
              TheRunnerCliRefusalTest.test_list_takes_no_measured_binary,
              TheRunnerCliRefusalTest.test_a_missing_premise_row_is_red_and_names_the_premise),

        block("the-machine-premise-is-hard",
              "机器前提是硬的那 4 条：缺窗口那一份二进制、被量二进制不在盘上、逐格各自弄坏一次、以及"
              "入口把那条拒绝原样转交 —— 每条都在自己那棵树上把**那一格**弄坏（premise-<格名> 各一棵），"
              "彼此不相交，也不碰另外五块的树。这是两块最贵之一：它把同一条命令跑了十来遍。",
              TheMachinePremiseIsHardTest.test_every_cell_measuring_is_green_and_one_cell_that_cannot_is_refused_by_name,
              TheMachinePremiseIsHardTest.test_a_binary_that_is_not_on_disk_is_a_missing_premise,
              TheMachinePremiseIsHardTest.test_every_machine_premise_that_cannot_be_measured_refuses_by_name,
              TheMachinePremiseIsHardTest.test_the_entry_point_passes_the_missing_premise_refusal_through),

        block("the-item-identity-is-soft",
              "待测项身份是软的那 6 条：identity-clean / -one-missing / -drop-<格> / -blank-<格> / "
              "-two-arms / -declared，加上两份二进制各自的 sha256 那一棵 —— 每一条都在自己那棵树上"
              "缺或改一格，与另外五块不相交。",
              TheItemIdentityIsSoftTest.test_a_complete_run_and_a_run_with_one_invalid_reading_read_differently,
              TheItemIdentityIsSoftTest.test_each_identity_cell_that_is_dropped_is_named_in_that_reading,
              TheItemIdentityIsSoftTest.test_an_identity_cell_that_is_only_blank_is_as_missing_as_an_absent_one,
              TheItemIdentityIsSoftTest.test_a_two_arm_identity_is_a_legal_shape_and_stays_valid,
              TheItemIdentityIsSoftTest.test_each_item_line_says_which_binary_its_reading_came_from_and_what_its_identity_is,
              TheItemIdentityIsSoftTest.test_the_header_names_both_binaries_with_their_own_sha256),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
