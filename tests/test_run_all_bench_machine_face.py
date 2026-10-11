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
    醒着 / load= / 被量二进制的 sha256），每条待测项一行 `[ITEM]`（带它逐字那条命令行），
    名下至少一条 `[READING] duration_ms`；机读那一份与它**同源**（同一个记录器）。
 3. **收集真的收了两条，且它们没并行**：`[ITEM]` 行的条数、每一条各自的进程、以及两条的
    `[start_ms, end_ms]` 不许重叠（bench 自己就是那个安静括号）。
 4. **runner 自己的 CLI 也是缝**：不认识的参数被点名拒绝（rc=14）；一条机器前提真的量不出来
    => 红，且用「前提缺」那一个码（10），红里点名缺的是哪一格。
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

import tmp_root  # noqa: E402 —— bench 的临时文件也只落这一个根

PYTHON = sys.executable
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))

#: 假 bench 树里要放的**真的**那几份：runner 家族本身。
BENCH_RUNNER_PARTS = ("registry.py", "report.py", "premises.py", "run_bench.py")
#: 入口脚本自己 import 的那几份（pin 前置 + 被量二进制的 sha256）。
ENTRY_PARTS = (os.path.join("tools", "pinned_python.py"),
              os.path.join("tools", "verify_python_pin.py"),
              os.path.join("tools", "hashing.py"))
#: `load=` 那一格的判词与变量名的唯一实现（bench 不许自己再造一句）。
LOAD_PREMISE_PARTS = ("run_all_report.py", "run_all_collect.py", "run_all_graph.py", "tmp_root.py")

TMP = tmp_root.tmp_dir("bench-machine-face")

#: 头里那一格前提都要在（spec 的第二章）。这一票不拿它们卡门，但一个都不能少写。
PREMISE_KEYS = ("platform", "cpu-count", "cpu-frequency", "power-policy", "machine-awake", "load")

#: 一条 [ITEM] 行的形状（与 benchmarks/report.py 的 format_item_row 逐格对得上）。
#: `re.M`：判据一次读的是**整份**结果文件（不是逐行），没有它 `^` / `#!/usr/bin/env python3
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
    醒着 / load= / 被量二进制的 sha256），每条待测项一行 `[ITEM]`（带它逐字那条命令行），
    名下至少一条 `[READING] duration_ms`；机读那一份与它**同源**（同一个记录器）。
 3. **收集真的收了两条，且它们没并行**：`[ITEM]` 行的条数、每一条各自的进程、以及两条的
    `[start_ms, end_ms]` 不许重叠（bench 自己就是那个安静括号）。
 4. **runner 自己的 CLI 也是缝**：不认识的参数被点名拒绝（rc=14）；一条机器前提真的量不出来
    => 红，且用「前提缺」那一个码（10），红里点名缺的是哪一格。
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

import tmp_root  # noqa: E402 —— bench 的临时文件也只落这一个根

PYTHON = sys.executable
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))

#: 假 bench 树里要放的**真的**那几份：runner 家族本身。
BENCH_RUNNER_PARTS = ("registry.py", "report.py", "premises.py", "run_bench.py")
#: 入口脚本自己 import 的那几份（pin 前置 + 被量二进制的 sha256）。
ENTRY_PARTS = (os.path.join("tools", "pinned_python.py"),
              os.path.join("tools", "verify_python_pin.py"),
              os.path.join("tools", "hashing.py"))
#: `load=` 那一格的判词与变量名的唯一实现（bench 不许自己再造一句）。
LOAD_PREMISE_PARTS = ("run_all_report.py", "run_all_collect.py", "run_all_graph.py", "tmp_root.py")

TMP = tmp_root.tmp_dir("bench-machine-face")

#: 头里那一格前提都要在（spec 的第二章）。这一票不拿它们卡门，但一个都不能少写。
PREMISE_KEYS = ("platform", "cpu-count", "cpu-frequency", "power-policy", "machine-awake", "load")

#: 一条 [ITEM] 行的形状（与 benchmarks/report.py 的 format_item_row 逐格对得上）。
#: `re.M`：判据一次读的是**整份**结果文件（不是逐行），没有它 `^` / `#!/usr/bin/env python3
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
    醒着 / load= / 被量二进制的 sha256），每条待测项一行 `[ITEM]`（带它逐字那条命令行），
    名下至少一条 `[READING] duration_ms`；机读那一份与它**同源**（同一个记录器）。
 3. **收集真的收了两条，且它们没并行**：`[ITEM]` 行的条数、每一条各自的进程、以及两条的
    `[start_ms, end_ms]` 不许重叠（bench 自己就是那个安静括号）。
 4. **runner 自己的 CLI 也是缝**：不认识的参数被点名拒绝（rc=14）；一条机器前提真的量不出来
    => 红，且用「前提缺」那一个码（10），红里点名缺的是哪一格。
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

import tmp_root  # noqa: E402 —— bench 的临时文件也只落这一个根

PYTHON = sys.executable
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))

#: 假 bench 树里要放的**真的**那几份：runner 家族本身。
BENCH_RUNNER_PARTS = ("registry.py", "report.py", "premises.py", "run_bench.py")
#: 入口脚本自己 import 的那几份（pin 前置 + 被量二进制的 sha256）。
ENTRY_PARTS = (os.path.join("tools", "pinned_python.py"),
              os.path.join("tools", "verify_python_pin.py"),
              os.path.join("tools", "hashing.py"))
#: `load=` 那一格的判词与变量名的唯一实现（bench 不许自己再造一句）。
LOAD_PREMISE_PARTS = ("run_all_report.py", "run_all_collect.py", "run_all_graph.py", "tmp_root.py")

TMP = tmp_root.tmp_dir("bench-machine-face")

#: 头里那一格前提都要在（spec 的第二章）。这一票不拿它们卡门，但一个都不能少写。
PREMISE_KEYS = ("platform", "cpu-count", "cpu-frequency", "power-policy", "machine-awake", "load")

#: 一条 [ITEM] 行的形状（与 benchmarks/report.py 的 format_item_row 逐格对得上）。
#: `re.M`：判据一次读的是**整份**结果文件（不是逐行），没有它 `^` / `#!/usr/bin/env python3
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
    醒着 / load= / 被量二进制的 sha256），每条待测项一行 `[ITEM]`（带它逐字那条命令行），
    名下至少一条 `[READING] duration_ms`；机读那一份与它**同源**（同一个记录器）。
 3. **收集真的收了两条，且它们没并行**：`[ITEM]` 行的条数、每一条各自的进程、以及两条的
    `[start_ms, end_ms]` 不许重叠（bench 自己就是那个安静括号）。
 4. **runner 自己的 CLI 也是缝**：不认识的参数被点名拒绝（rc=14）；一条机器前提真的量不出来
    => 红，且用「前提缺」那一个码（10），红里点名缺的是哪一格。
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

import tmp_root  # noqa: E402 —— bench 的临时文件也只落这一个根

PYTHON = sys.executable
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))

#: 假 bench 树里要放的**真的**那几份：runner 家族本身。
BENCH_RUNNER_PARTS = ("registry.py", "report.py", "premises.py", "run_bench.py")
#: 入口脚本自己 import 的那几份（pin 前置 + 被量二进制的 sha256）。
ENTRY_PARTS = (os.path.join("tools", "pinned_python.py"),
              os.path.join("tools", "verify_python_pin.py"),
              os.path.join("tools", "hashing.py"))
#: `load=` 那一格的判词与变量名的唯一实现（bench 不许自己再造一句）。
LOAD_PREMISE_PARTS = ("run_all_report.py", "run_all_collect.py", "run_all_graph.py", "tmp_root.py")

TMP = tmp_root.tmp_dir("bench-machine-face")

#: 头里那一格前提都要在（spec 的第二章）。这一票不拿它们卡门，但一个都不能少写。
PREMISE_KEYS = ("platform", "cpu-count", "cpu-frequency", "power-policy", "machine-awake", "load")
ITEM_ROW = re.compile(r"^\[ITEM\] item=(?P<item>\S+) module=(?P<module>\S+) "
                      r"command=(?P<command>.*?) pid=(?P<pid>\S+) rc=(?P<rc>\S+) "
                      r"start_ms=(?P<start>\d+) end_ms=(?P<end>\d+) "
                      r"elapsed=(?P<elapsed>[0-9.]+)s readings=(?P<readings>\d+) "
                      r"status=(?P<status>\S+) invalid=(?P<invalid>.*)$", re.M)
READING_ROW = re.compile(r"^\[READING\] item=(?P<item>\S+) key=(?P<key>\S+) "
                        r"value=(?P<value>.*)$", re.M)
RUN_ROW = re.compile(r"^\[RUN\] items=(?P<items>\d+) measured=(?P<measured>\d+) "
                      r"void=(?P<void>\d+) invalid=(?P<invalid>\d+) "
                      r"elapsed=(?P<elapsed>[0-9.]+)s$", re.M)
SHA256_ROW = re.compile(r"^[0-9a-f]{64}$")

#: 假仓库里那两条待测项（本模块的夹具，不是产品命令）：各自留下自己那一段的起止与 pid。
PROBE_MODULE = "import time\n\nfrom registry import bench_item\n\n\ndef read_only_first():\n    \"\"\"A read-only probe: the first item (this module is a fixture, not a product command).\"\"\"\n    start = time.time()\n    time.sleep(0.4)\n    return {\"command\": \"bench-probe --read-only --tag first\",\n            \"preview\": \"export\", \"world_frame\": 0, \"start_frame\": 0,\n            \"readings\": {\"duration_ms\": 1}}\n\n\ndef read_only_second():\n    \"\"\"A read-only probe: the second item (this module is a fixture, not a product command).\"\"\"\n    start = time.time()\n    time.sleep(0.4)\n    return {\"command\": \"bench-probe --read-only --tag second\",\n            \"preview\": \"export\", \"world_frame\": 0, \"start_frame\": 0,\n            \"readings\": {\"duration_ms\": 1}}\n\n\n# BENCH-ITEM: probe_first -- one read-only probe on the fake bench tree\n# BENCH-ITEM: probe_second -- one read-only probe on the fake bench tree\nBENCH_ITEMS = (\n    bench_item(\"probe_first\", \"a read-only probe: the first item\",\n               \"bench-probe --read-only --tag first\", read_only_first),\n    bench_item(\"probe_second\", \"a read-only probe: the second item\",\n               \"bench-probe --read-only --tag second\", read_only_second),\n)\n"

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
    for part in LOAD_PREMISE_PARTS:
        shutil.copyfile(os.path.join(HERE, part), os.path.join(repo, "tests", part))
    write(os.path.join(repo, "benchmarks", "probe_items.py"), PROBE_MODULE)
    #   被量的那一份二进制要真的在盘上：它的 sha256 是文件头的一格前提，而这一票不许靠
    #   「本仓 build/mmdm.exe 恰好也在」混过去。
    write(os.path.join(repo, "build", "mmdm.exe"), "not a real exe; only its sha is read\n")
    return repo


def bench_env(repo, extra=None):
    env = dict(os.environ)
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    env.pop("MMDM_TEST_LOAD", None)
    for key, value in (extra or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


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


def L(parts):
    """一串源文件行（夹具改 runner 源码时用，读起来与它改的那一段一致）。"""
    return parts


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
        self.assertIn("load", header)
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
        """反证：机器前提那一行真的量不出来 => 红，且用「前提缺」那一个码。"""
        repo = make_fake_bench("runner-missing-premise")
        broken = os.path.join(repo, "benchmarks", "premises.py")
        text = read(broken)
        needle = '        ("machine-awake", awake_note),'
        self.assertIn(needle, text,
                      "the premises no longer carry machine-awake where this criterion looks")
        write(broken, text.replace(needle, "", 1))
        rc, out = run_runner(repo)
        self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
        self.assertIn("machine-awake", out,
                      "the red has to name which premise is missing: %s" % out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
