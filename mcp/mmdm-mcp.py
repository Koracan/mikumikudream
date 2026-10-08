#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mmdm-mcp：给外部 agent 的那一面（ADR-0029）。它是**控制端口的客户**，不是 MCP 实现。

四条纪律，这一份里读得出来：

  * **自包含**：跑在包内那份钉死的 CPython 上（ADR-0013），只用标准库；不进 `mmdm.exe`，也不依赖
    PATH 上的任何东西。两个 shim（bash 与 ps1）只负责找到那个解释器与这份文件。
  * **自己找路**：包根 = 本文件上一级的上一级（shim 知道自己在哪）；数据根则**问非 Qt 那个 exe**
    （`mmdm.exe --data-dir`，它会真的把目录建出来），**绝不惊动窗口程序**。
    `$MMDM_DATA_DIR` 由那个 exe 自己认，所以这一份白拿那条覆盖。**没有路径候选表**：每一样只有
    一个位置；找不到就**点名拒绝**，并把它试过的**每一个**位置列出来。
  * **透明**：走端口的那几条，stdout 就是那条响应（除结尾那个 NUL 外逐字节不改），退出码就是
    响应里的 `exit_code`。不发请求的那几条（list / help）读机器可读出口（`mmdm.exe --api-json`）。
  * **阻塞**：一次调用等到答案为止。**不设人为读超时** —— 真正的出口是 `kill`，不是超时。

端口那一侧一律当作**不透明**的值：这一份不猜协议版本、不断言字段集合、不改写、不重排、不美化。

退出码（ADR-0024，唯一一份在 src/operators/registry.h）：0 判定是 / 1 判定否 / 2 拒绝 / 3 没有这一条。

命令面（这张表就是全部：每一条动词一行）：

    mmdm-mcp status         发一条 {"op":"status"}：**端口自己**当场答的那一份账（协议、三条限额、
                            端口号、pid、地址、端口线程自己那组计数，外加"此刻在跑的是哪条、跑了
                            多久"、有没有没人要的活）—— **不含任何会话读数**；会话读数走
                            mmdm-mcp session state（一条普通的、排队的会话命令）
    mmdm-mcp list [--all]   算子清单，读 --api-json，**不发请求**（默认只列可见的）
    mmdm-mcp help <名字>    一个算子或一条会话命令，读 --api-json，**不发请求**
    mmdm-mcp request <json>|-|-- 把这条请求原样发出去（- 或 -- = 从 stdin 读；后面那几条动词共用的那根管子）
    mmdm-mcp op <算子> [--key value ...] [--invoke|--execute]
                            发一条 run_operator；执行上下文**按算子自己的声明**选（两个覆盖能强制）
    mmdm-mcp session <名字> [值 ...]
                            发一条 run_script，里面调 mmdm.session.<名字>(值 …)：名字与参数个数按
                            声明表校验，值按字面量递进去（于是反斜杠就是反斜杠，不是转义）
    mmdm-mcp py <代码> | - | -- [--script <文件>]
                            发一条 run_script（内联代码，或一个文件）—— 与 session 那条**同一条**请求；
                            每个脚本以 import mmdm 开头（模块嵌在那个 exe 里，不用装）
    mmdm-mcp shot <路径>    发一条 run_script，调 mmdm.session.screenshot(路径)：一条会话命令，不新增协议
    mmdm-mcp kill           发一条 {"op":"kill"}：杀掉窗口线程上正在跑的那一条活（恐慌出口）—— 窗口线程
                            被卡住时它是唯一还答得出来的那条控制类请求，不带参数
"""
import json
import os
import re
import socket
import subprocess
import sys

# ============================ 退出码（与 src/operators/registry.h 同一组数） ============================

EXIT_JUDGED_YES = 0
EXIT_JUDGED_NO = 1
EXIT_REFUSED = 2
EXIT_NO_ENTRY = 3

# ============================ 包内布局（ADR-0013 / ADR-0014：每一样只有一个位置） ============================

PROGRAM = "mmdm-mcp"
#: 报数据根的那个 exe：**非 Qt** 的那一个（ADR-0029：绝不为了找路去惊动窗口程序）。
CLI_EXE_NAME = "mmdm.exe"
#: 窗口程序的名字只出现在这句注释里：这一份**没有任何**指向它的路径（找不到东西时列出的位置里
#: 也不会有它）—— 「不惊动窗口程序」因此是结构上成立的，不是靠纪律。
PORT_FILE_NAME = "control-port.json"
LOOPBACK = "127.0.0.1"
#: 数据根那一行（`mmdm --data-dir` 自己印的六行人话里的 config 那一行）。
CONFIG_DIR_LINE = re.compile(r"^\[INFO\]\s+config dir:\s*(?P<path>\S.*?)\s*$")
#: 一次 recv 的大小：响应可能被分成很多块，一次读干（请求那一侧的上限由端口自己判）。
READ_CHUNK = 65536

SCHEMA_LIST = "mmdm.mcp.list/1"
SCHEMA_HELP = "mmdm.mcp.help/1"


def package_root():
    """包根 = 本文件上一级的上一级：`<包根>/mcp/mmdm-mcp.py`。shim 就是这么被放进去的。"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cli_exe(root):
    """那一个非 Qt 的 exe 的位置（**唯一**一个候选）。"""
    return os.path.join(root, CLI_EXE_NAME)


# ============================ 说人话的两个出口：拒绝与用法 ============================

def write_error(text):
    """人读的那一面走 stderr（stdout 只放机器读的字节）。写 UTF-8 字节，不看控制台代码页。"""
    sys.stderr.buffer.write((text + "\n").encode("utf-8"))
    sys.stderr.buffer.flush()


def refuse(problem, tried=(), notes=(), code=EXIT_REFUSED):
    """**点名拒绝**：说清是哪一样、把试过的每一个位置列出来，然后按那个退出码出去。

    拒绝绝不长得像一个成功的读数：stdout 上一个字节都不写。
    """
    text = "[FAIL] %s: refusing: %s" % (PROGRAM, problem)
    if tried:
        text += " (tried: %s)" % ", ".join(str(item) for item in tried)
    text += "; nothing was done"
    write_error(text)
    for note in notes:
        write_error("        " + str(note))
    return code


def no_entry(line):
    """「没有这一条」：3 而不是 2 —— 名字/子命令不存在与「拒绝做」不是一回事（ADR-0024）。"""
    write_error("[FAIL] %s: no such entry: %s; nothing was done" % (PROGRAM, line))
    return EXIT_NO_ENTRY


def usage_text():
    verbs = ", ".join(sorted(COMMANDS))
    return (
        "mmdm-mcp: drive the window that is open right now.\n"
        "\n"
        "It is a client of the control port; it is not an MCP client and not an MCP server (ADR-0029).\n"
        "\n"
        "usage:\n"
        "  mmdm-mcp status            the port's own account, answered by the port itself even while the\n"
        "                             window is busy: the protocol, the port number, the pid, the address, its\n"
        "                             three limits and its own counters, and what is running right now - never\n"
        "                             a session reading. Ask the session itself with 'session state' (an\n"
        "                             ordinary session command, and it queues like every other one)\n"
        "  mmdm-mcp list [--all]      what can be called: the operator list (only the visible ones by default)\n"
        "  mmdm-mcp help <name>       one operator or one session command\n"
        "  mmdm-mcp request <json>|-|--  send one request verbatim ('-' or '--' reads it from stdin)\n"
        "  mmdm-mcp op <operator> [--key value ...] [--invoke|--execute]\n"
        "                             run one operator; the execution context is picked from the operator's\n"
        "                             own declaration, and --invoke / --execute force one of the two\n"
        "  mmdm-mcp session <name> [value ...]\n"
        "                             run one session command of the live session (mmdm.session.<name>);\n"
        "                             the name and how many values it takes are read from the declaration\n"
        "  mmdm-mcp py <code>|-|-- | --script <file>\n"
        "                             run Python on the live session: inline code, code on stdin, or a file.\n"
        "                             Every script starts with import mmdm: the module is embedded in\n"
        "                             the mmdm.exe in this package, so there is nothing to install\n"
        "  mmdm-mcp shot <path>       write the whole window as a PNG (one session command: screenshot)\n"
        "  mmdm-mcp kill              kill the request the window is stuck on and clear the queue waiting\n"
        "                             behind it; the port answers this one even while the window's thread\n"
        "                             is stuck (0 killed one, 1 nothing was running, 2 refused)\n"
        "\n"
        "Nothing has to be configured: this program finds the package it lives in, and asks the packaged\n"
        "mmdm.exe where the portable data goes ($MMDM_DATA_DIR is honoured by that exe).\n"
        "\n"
        "stdout of a request is the port's own response, byte for byte (apart from the trailing NUL), and the\n"
        "exit code is the response's exit_code: 0 judged yes, 1 judged no, 2 refused, 3 no such entry.\n"
        "The verbs are: %s.\n" % verbs
    )


def print_usage(stream=None):
    body = usage_text().encode("utf-8")
    out = stream if stream is not None else sys.stdout.buffer
    out.write(body)
    out.flush()
    return EXIT_JUDGED_YES


# ============================ 找路：数据根问那个 exe，端口文件在 config 目录里 ============================

def config_dir(root):
    """问 `<包根>/mmdm.exe --data-dir` 要 config 目录（它自己认 $MMDM_DATA_DIR / $MMDM_DATA_MODE）。

    只跑**非 Qt** 那一个 exe：窗口程序从来不在这一条路上（这一份里根本没有它的位置）。
    """
    exe = cli_exe(root)
    if not os.path.isfile(exe):
        return None, refuse("the program that reports where this package keeps its portable data is not "
                            "there", tried=[exe])
    try:
        proc = subprocess.run([exe, "--data-dir"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as exc:
        return None, refuse("the program that reports where this package keeps its portable data cannot be "
                            "run (%s)" % exc, tried=[exe])
    blob = (proc.stdout or b"") + (proc.stderr or b"")
    lines = blob.decode("utf-8", "replace").splitlines()
    for line in lines:
        match = CONFIG_DIR_LINE.match(line.strip())
        if match is not None:
            return match.group("path"), None
    return None, refuse("that program's --data-dir answered rc=%d without a config directory line"
                        % proc.returncode, tried=[exe], notes=lines)


def port_file_path(config):
    return os.path.join(config, PORT_FILE_NAME)


def read_port_file(path):
    """-> (那一格的值, 拒绝码)；值一律当作**不透明**的一份 JSON（只取 address / port / pid）。

    没有这个文件 = **没有活着的窗口**：这条路必须点名拒绝，绝不悄悄退到一个无头会话
    （那会给出一个看起来成功的读数）。
    """
    if not os.path.isfile(path):
        return None, refuse("no live window is publishing a control port", tried=[path])
    try:
        with open(path, "rb") as handle:
            body = handle.read()
        value = json.loads(body.decode("utf-8"))
    except (OSError, ValueError) as exc:
        return None, refuse("that port file cannot be read as one JSON object (%s)" % exc, tried=[path])
    if not isinstance(value, dict):
        return None, refuse("that port file is not one JSON object", tried=[path])
    return value, None


def port_number(entry, path):
    number = entry.get("port")
    if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
        return None, refuse("that port file does not name a port number", tried=[path])
    return number, None


def report_pid(entry, path):
    """`status` 把**窗口的 pid** 报给人：两个窗口同时开着时，那是用户唯一的凭据。

    它走 stderr：stdout 是端口那条响应，一个字节都不许动（透明）。pid 只住在端口文件里
    （响应的字段集合里没有它，而字段集合不是这一份该断言的东西）。
    """
    pid = entry.get("pid")
    address = entry.get("address")
    if not isinstance(address, str) or not address:
        address = LOOPBACK
    shown = "unknown" if pid is None or str(pid) == "" else str(pid)
    write_error("[MCP] window pid=%s address=%s port=%s (read from %s)"
                % (shown, address, entry.get("port"), path))


# ============================ 那根线：一次调用 = 一条连接 = 一条请求 = 一条响应 ============================

def json_request(document):
    """一份请求 -> 要发的字节（**唯一**一处拼请求；票 08/09 那几条动词只调它）。

    紧凑 JSON、UTF-8、不带结尾 NUL（NUL 由 exchange 那一处加）—— 于是「请求的形状」与
    裸 socket 客户端发出去的**逐字节相同**。
    """
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def exchange(address, port, payload, path, notes=()):
    """发一条请求，收回**全部**字节。**不设人为读超时**：真正的出口是 `kill`，不是超时。

    形状：连上、发 payload + NUL、**不半关**、读到 EOF。请求的结束靠**那个 NUL 字节**，不靠
    `shutdown(SHUT_WR)`：半关之后的空闲连接会被这台机器/这套环境在 **120.0 s** 拆掉，于是任何一条
    要等两分钟以上的请求都会丢答案（而端口照跑到底、把答案写进一条没人读的连接）。

    这条**客户端形状**只有一个住处：包内那份控制端口文档的客户端形状那一节（`docs/CONTROL-PORT.md`，
    打包时渲染自 tools/control_port_prose.md，见它 "One conversation" / "Writing a request" 两节），
    以及 ADR-0034 "请求以 NUL 结尾就够：客户端不半关"（那条实测与三条替代方案的裁决都住在那两份里）。
    这一份只照那个形状发请求，不在这里另写一份全文。
    """
    try:
        sock = socket.create_connection((address, int(port)))
    except OSError as exc:
        #   票 06（包装程序这一半）：连不上有两种成因，这一句**两种都说**，不把"没人开着窗口"与
        #   "端口这一刻收不下"吞成同一句 —— 判据按这两个标记判（no live window / cannot take this
        #   connection），并且仍然报出地址:端口、端口文件那条路（tried）与那个 pid（notes）。
        #   一次调用只连一次：**没有重试**（重试会把"窗口不在了"拖成一段沉默，而沉默不是判定）。
        #   票 06（包装程序这一半）：连不上有两种成因，这一句**两种都说**，不把"没人开着窗口"与
        #   "端口这一刻收不下"吞成同一句 —— 判据按这两个标记判（no live window / cannot take this
        #   connection），并且仍然报出地址:端口、端口文件那条路（tried）与那个 pid（notes）。
        #   一次调用只连一次：**没有重试**（重试会把"窗口不在了"拖成一段沉默，而沉默不是判定）。
        return None, refuse("the control port at %s:%s did not take this connection (%s): either no live"
                            " window is publishing it (that file may be left over from a window that is"
                            " gone), or the port cannot take this connection right now (its listen"
                            " queue is full, or it refused this connection)"
                            % (address, port, exc), tried=[path], notes=notes)
    try:
        # 没有上限 一次调用等到答案为止；kill 才是出口（参照物那个 600s 默认值我们不抄）。
        sock.settimeout(None)
        sock.sendall(payload + b"\x00")
        #   **不半关**：请求的结束靠上面那个 NUL 字节（ADR-0034）。半关之后这条连接处在"半关 +
        #   空闲"状态，环境会在 120.0 s 把它拆掉，于是等两分钟以上的答案就丢在传输里了。
        chunks = []
        while True:
            chunk = sock.recv(READ_CHUNK)
            if not chunk:
                break
            chunks.append(chunk)
    except OSError as exc:
        return None, refuse("the control port at %s:%s stopped answering (%s)" % (address, port, exc),
                            tried=[path])
    finally:
        try:
            sock.close()
        except OSError:
            pass
    return b"".join(chunks), None


def emit_response(response):
    """把响应原样写到 stdout，退出码取响应里的 `exit_code`（**透明**：不改写、不美化）。

    结尾那个 NUL 是分隔符，不算响应本体（协议：一连接一请求、响应以 NUL 结尾）。
    """
    body = response[:-1] if response.endswith(b"\x00") else response
    sys.stdout.buffer.write(body)
    sys.stdout.buffer.flush()
    try:
        document = json.loads(body.decode("utf-8"))
        code = document["exit_code"]
        if isinstance(code, bool) or not isinstance(code, int):
            raise ValueError("exit_code is not an integer: %r" % (code,))
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        return refuse("that response is not one JSON object this program can read the judgement out of "
                      "(%s)" % exc)
    return code


def call_port(root, payload, announce_pid=False):
    """走端口的那几条共用的那根管子：找 config -> 读端口文件 -> 发 -> 原样送出去。"""
    config, code = config_dir(root)
    if config is None:
        return code
    path = port_file_path(config)
    entry, code = read_port_file(path)
    if entry is None:
        return code
    number, code = port_number(entry, path)
    if number is None:
        return code
    if announce_pid:
        report_pid(entry, path)
    #   连不上时也要说得出「那个窗口是谁」：端口文件里那一格 pid 是拒绝之后唯一还留着的凭据。
    notes = []
    if entry.get("pid"):
        notes.append("the last window to publish a port file was pid %s" % entry["pid"])
    address = entry.get("address")
    if not isinstance(address, str) or not address:
        address = LOOPBACK
    response, code = exchange(address, number, payload, path, notes=notes)
    if response is None:
        return code
    return emit_response(response)


# ============================ 机器可读出口（不发请求的那两条读它） ============================

def read_api_json(root):
    """-> (`mmdm.exe --api-json` 那一份, 拒绝码)。它是注册表唯一的出口（ADR-0026）。"""
    exe = cli_exe(root)
    if not os.path.isfile(exe):
        return None, refuse("the program that reports what this package can call is not there", tried=[exe])
    try:
        proc = subprocess.run([exe, "--api-json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as exc:
        return None, refuse("the program that reports what this package can call cannot be run (%s)" % exc,
                            tried=[exe])
    if proc.returncode != 0:
        lines = (proc.stdout or b"").decode("utf-8", "replace").splitlines()
        lines += (proc.stderr or b"").decode("utf-8", "replace").splitlines()
        return None, refuse("that program's --api-json answered rc=%d" % proc.returncode, tried=[exe],
                            notes=[line for line in lines if line.strip()][:20])
    try:
        return json.loads((proc.stdout or b"").decode("utf-8")), None
    except ValueError as exc:
        return None, refuse("that program's --api-json is not one JSON object (%s)" % exc, tried=[exe])


def write_document(document):
    """这一份自己那两条命令的答案（list / help）：一行 JSON —— 机器读的那个形状。"""
    body = json.dumps(document, separators=(",", ":")).encode("utf-8") + b"\n"
    sys.stdout.buffer.write(body)
    sys.stdout.buffer.flush()
    return EXIT_JUDGED_YES


def api_entries(document, key):
    value = document.get(key)
    return value if isinstance(value, list) else []


# ============================ 命令面：票 07 的四条 ============================

def cmd_status(root, rest):
    """「现在是什么」：端口 + 窗口 + 会话状态（端口那条响应），外加窗口的 pid。"""
    if rest:
        return refuse("status takes no argument (got %s)" % ", ".join(repr(item) for item in rest))
    return call_port(root, json_request({"op": "status"}), announce_pid=True)


def cmd_list(root, rest):
    """「我能调什么」：算子清单，读机器可读出口，**不发请求**（没有活窗口时照样工作）。"""
    show_all = False
    for item in rest:
        if item == "--all":
            show_all = True
        else:
            return refuse("list takes no argument named %r (it takes --all)" % item)
    document, code = read_api_json(root)
    if document is None:
        return code
    picked = []
    for entry in api_entries(document, "operators"):
        if not isinstance(entry, dict):
            continue
        visible = bool(entry.get("visible"))
        if show_all or visible:
            picked.append({"name": entry.get("name"), "visible": visible, "summary": entry.get("summary")})
    return write_document({"schema": SCHEMA_LIST, "source": cli_exe(root) + " --api-json",
                          "visible_only": not show_all, "operators": picked})


def cmd_help(root, rest):
    """逐条帮助：一个算子或一条会话命令，读机器可读出口，**不发请求**。"""
    if len(rest) != 1:
        return refuse("help takes exactly one name (an operator or a session command); got %d arguments"
                      % len(rest))
    name = rest[0]
    document, code = read_api_json(root)
    if document is None:
        return code
    found = []
    for entry in api_entries(document, "operators"):
        if isinstance(entry, dict) and entry.get("name") == name:
            found.append({"kind": "operator", "name": name, "visible": bool(entry.get("visible")),
                          "requires_context": bool(entry.get("requires_context")),
                          "context_requirements": entry.get("context_requirements"),
                          "writes_edit_data": bool(entry.get("writes_edit_data")),
                          "summary": entry.get("summary"),
                          "params": entry.get("params") if isinstance(entry.get("params"), list) else []})
    for entry in api_entries(document, "session"):
        if isinstance(entry, dict) and entry.get("name") == name:
            found.append({"kind": "session", "name": name, "summary": entry.get("summary"),
                          "params": entry.get("params") if isinstance(entry.get("params"), list) else []})
    if not found:
        return no_entry("%r is neither an operator nor a session command in %s --api-json"
                        % (name, cli_exe(root)))
    return write_document({"schema": SCHEMA_HELP, "name": name, "source": cli_exe(root) + " --api-json",
                           "help": found})


def cmd_request(root, rest):
    """那根管子：把这条请求**原样**发出去（票 08/09 的那几条动词都走这里）。"""
    if len(rest) != 1:
        return refuse("request takes exactly one JSON request (or '-' / '--'); got %d arguments" % len(rest))
    #   '-' 是惯例，'--' 是因为 PowerShell 的 -File 传不进来一个光秃秃的 '-'（它报 "name is not valid"）。
    if rest[0] in ("-", "--"):
        payload = sys.stdin.buffer.read()
    else:
        payload = rest[0].encode("utf-8")
    return call_port(root, payload)


# ============================ 命令面：能动的那四条（算子 / 会话命令 / 脚本 / 截图） ============================
#
#   四条动词共用一根管子（call_port + json_request），一条都不新开执行路径：算子那条发 run_operator，
#   另外三条发 run_script。参数写法一律是**命令行那一套**（agent 学一次就够）：
#     算子：op <算子> --key value ...（与 `mmdm <算子> --key value ...` 逐条相同），执行上下文按算子
#       **自己**的声明选（--api-json 的 requires_context / context_requirements），两个显式覆盖能强制一头。
#     会话命令 / 截图 / 脚本：生成的那段代码与手写的那段**是同一条请求**（所以同一件事经两条路得到
#       逐字节相同的回应）；名字与参数个数按声明表校验，值按字面量递进去。


def api_table(document, key):
    """那一张表（operators / session）-> {名字: 那一条}；没有名字的条目跳过（字段集合不是这一份该断言的东西）。"""
    found = {}
    for entry in api_entries(document, key):
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            found[entry["name"]] = entry
    return found


def declared_params(entry):
    """一条声明收哪几个参数：算子那张是对象表、会话命令那张是名字数组 —— 两种读成同一串名字。"""
    params = entry.get("params")
    if not isinstance(params, list):
        return []
    names = []
    for item in params:
        if isinstance(item, str):
            names.append(item)
        elif isinstance(item, dict) and isinstance(item.get("name"), str):
            names.append(item["name"])
    return names


def declared_context(entry):
    """算子**自己**声明的那两位（--api-json 的 requires_context / context_requirements）。

    两处说的是同一件事（注册表里只有一个写法会同时填它们），所以哪一位在都行；两位都不在时当作
    「不需要交互上下文」—— 于是这一条选择不可能凭空猜出一个 invoke。
    """
    flag = entry.get("requires_context")
    if isinstance(flag, bool):
        return "invoke" if flag else "execute"
    names = entry.get("context_requirements")
    return "invoke" if isinstance(names, list) and names else "execute"


#: 两个**显式覆盖**（各强制一头）。命令行上算子只有 execute 那一条路，所以这两个词是新的拼法 ——
#: 它们指的就是协议里 context 那一格的两个取值。
EXECUTE_FLAG = "--execute"
INVOKE_FLAG = "--invoke"


def python_literal(value):
    """一个值 -> 生成那条调用里的**一段字面量**。

    repr() 是唯一一处「把一串字符写回 Python 源码」的实现：引号、换行、非 ASCII 都按它的规矩转义，
    于是 Windows 路径里的反斜杠**不会**被当成源码的转义（\\t 是路径里的两个字符，不是一个制表符）——
    这一条最容易写错，写错了路径会静默变成另一个位置。
    """
    return repr(value)


def session_call(name, values):
    """一条会话命令 -> 要跑的那段代码（`session` 与 `shot` 共用这一处，不另立第二种形状）。"""
    return "import mmdm\nmmdm.session.%s(%s)\n" % (name, ", ".join(python_literal(value) for value in values))


def operator_arguments(tokens):
    """`--key value` 那一串 -> (参数表, 上下文覆盖, 拒绝码)。

    写法与命令行**同一种**：`--key value` 或 `--key=value`；值不许以 `--` 开头（那按漏了值算；
    这种值写 `--key=--that`）；同一个键给两次是拒绝；不成对的裸词也是拒绝。
    """
    params = {}
    override = None
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if token in (EXECUTE_FLAG, INVOKE_FLAG):
            wanted = "execute" if token == EXECUTE_FLAG else "invoke"
            if override is not None and override != wanted:
                return None, None, refuse("%s and %s contradict each other: only one execution context can "
                                          "be forced" % (EXECUTE_FLAG, INVOKE_FLAG))
            override = wanted
            continue
        if not token.startswith("--"):
            return None, None, refuse("op takes --key value pairs after the operator name; got %r" % token)
        key = token[2:]
        value = None
        if "=" in key:
            key, value = key.split("=", 1)
        else:
            following = tokens[index] if index < len(tokens) else None
            if following is None or following.startswith("--"):
                return None, None, refuse("missing value for --%s (write --key=value when the value itself "
                                          "starts with --)" % key)
            value = following
            index += 1
        if not key:
            return None, None, refuse("empty parameter name")
        if key in params:
            return None, None, refuse("duplicate parameter --%s" % key)
        params[key] = value
    return params, override, None


def cmd_op(root, rest):
    """一个算子：`op <算子> --key value ...`；执行上下文按算子自己的声明选，两个覆盖能强制一头。

    声明表里没有这个名字时**照发**：那件拒绝要的是**那一份实现**的话（同一句在命令行上也是它），
    这一份不自己写第二句。
    """
    if not rest:
        return refuse("op takes an operator name and its parameters (op <operator> [--key value ...])")
    name, tokens = rest[0], list(rest[1:])
    params, override, code = operator_arguments(tokens)
    if code is not None:
        return code
    document, code = read_api_json(root)
    if document is None:
        return code
    entry = api_table(document, "operators").get(name)
    if override is not None:
        chosen = override
    else:
        chosen = declared_context(entry) if entry is not None else "execute"
    return call_port(root, json_request({"op": "run_operator", "operator": name, "params": params,
                                         "context": chosen}))


def cmd_session(root, rest):
    """一条会话命令：`session <名字> [值 ...]` -> 生成一条 run_script（名字与参数个数按声明表校验）。"""
    if not rest:
        return refuse("session takes a session command name and its values (session <name> [value ...])")
    name, values = rest[0], list(rest[1:])
    document, code = read_api_json(root)
    if document is None:
        return code
    entry = api_table(document, "session").get(name)
    if entry is None:
        return no_entry("%r is not a session command in %s --api-json" % (name, cli_exe(root)))
    declared = declared_params(entry)
    if len(values) != len(declared):
        return refuse("session command %r takes %d value%s (%s); got %d"
                      % (name, len(declared), "" if len(declared) == 1 else "s",
                         ", ".join(declared) if declared else "none", len(values)))
    return call_port(root, json_request({"op": "run_script", "script": session_call(name, values)}))


def cmd_shot(root, rest):
    """把眼前那个窗口截下来：`shot <路径>`。走的就是会话命令 screenshot，不新增协议。"""
    if len(rest) != 1:
        return refuse("shot takes exactly one path to write the PNG into (shot <path>); got %d arguments"
                      % len(rest))
    return cmd_session(root, ["screenshot", rest[0]])


def cmd_py(root, rest):
    """一段 Python：`py <代码>` / `py -`（或 `--`，从 stdin 读）/ `py --script <文件>`。

    这一段代码与 `session` 那条生成的是同一条请求（script 那一格），所以两条路是同一个形状。
    """
    if not rest:
        return refuse("py takes inline code, '-' / '--' to read the code from stdin, or --script <file>")
    first = rest[0]
    if first in ("-", "--"):
        if len(rest) != 1:
            return refuse("py reads the code from stdin; nothing may follow %r" % first)
        payload = sys.stdin.buffer.read()
        try:
            code = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            return refuse("the code on stdin is not UTF-8 text (%s)" % exc)
        return call_port(root, json_request({"op": "run_script", "script": code}))
    if first == "--script":
        if len(rest) != 2:
            return refuse("py --script takes exactly one file path; got %d arguments" % (len(rest) - 1))
        return call_port(root, json_request({"op": "run_script", "script_path": rest[1]}))
    if len(rest) != 1:
        return refuse("py takes one piece of inline code, or --script <file>; got %d arguments" % len(rest))
    return call_port(root, json_request({"op": "run_script", "script": first}))


# ============================ 命令面：kill（控制类请求：窗口线程被卡住时唯一的出口） ============================
#
#   它属于**答案不依赖窗口线程**的那一类（控制类请求，kill 是第一条）：由端口线程当场答，绕过队列。
#   包装程序在这一条上**什么都不多做** —— 请求固定是 {"op":"kill"} 一格（它不带参数），答案是端口那
#   一串字节，退出码就是响应里的 exit_code（杀掉了 0 / 什么都没在跑 1 / 被拒 2）。


def cmd_kill(root, rest):
    """杀掉此刻正在跑的那一条活（恐慌出口）：`mmdm-mcp kill`，一条不带参数的 {"op":"kill"}。

    调用方**不需要先知道**是哪一条在跑：串行队列至多一条在跑，所以「杀掉正在跑的那条」就是完整的
    语义，而回答里那一格（control.killed）会点名它杀掉了哪条请求、谁的、跑了多久。点名那件事**不由
    这一份写**（它一个字节都不改写端口的话）；这一份只保证这一条**送得到**：窗口线程被一段不合作的
    脚本卡住时，普通请求只能在队伍里等，而这一条由端口线程当场答。
    """
    if rest:
        return refuse("kill takes no argument (got %s): it is one command that kills whatever request is "
                      "running now" % ", ".join(repr(item) for item in rest))
    return call_port(root, json_request({"op": "kill"}))


#: 命令面：词 -> 那一条（这张表就是全部）。
COMMANDS = {
    "status": cmd_status,
    "list": cmd_list,
    "help": cmd_help,
    "request": cmd_request,
    "op": cmd_op,
    "session": cmd_session,
    "py": cmd_py,
    "shot": cmd_shot,
    "kill": cmd_kill,
}


def main(argv):
    if not argv:
        return print_usage()
    verb, rest = argv[0], list(argv[1:])
    if verb in ("--help", "-h"):
        return print_usage()
    if verb == "help" and not rest:
        return print_usage()
    handler = COMMANDS.get(verb)
    if handler is None:
        return no_entry("there is no subcommand named %r (it declares: %s)"
                        % (verb, ", ".join(sorted(COMMANDS))))
    root = package_root()
    try:
        return handler(root, rest)
    except BrokenPipeError:
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
