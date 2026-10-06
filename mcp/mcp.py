#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mcp：给外部 agent 的那一面（ADR-0029）。它是**控制端口的客户**，不是 MCP 实现。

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

命令面（票 08/09 把 op / session / py / shot / kill 加进 COMMANDS 那张表，其余不用动）：

    mcp status              发一条 {"op":"status"}；报端口、窗口、会话状态与 pid
    mcp list [--all]        算子清单，读 --api-json，**不发请求**（默认只列可见的）
    mcp help <名字>         一个算子或一条会话命令，读 --api-json，**不发请求**
    mcp request <json>|-|-- 把这条请求原样发出去（- 或 -- = 从 stdin 读；后面那几条动词共用的那根管子）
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

PROGRAM = "mcp"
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
    """包根 = 本文件上一级的上一级：`<包根>/mcp/mcp.py`。shim 就是这么被放进去的。"""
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
        "mcp: drive the window that is open right now.\n"
        "\n"
        "It is a client of the control port; it is not an MCP client and not an MCP server (ADR-0029).\n"
        "\n"
        "usage:\n"
        "  mcp status                 the port, the window and the session state now, and the window's pid\n"
        "  mcp list [--all]           what can be called: the operator list (only the visible ones by default)\n"
        "  mcp help <name>            one operator or one session command\n"
        "  mcp request <json>|-|--    send one request verbatim ('-' or '--' reads it from stdin)\n"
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

    形状与既有那个裸 socket 客户端（tests/test_92_control_port.py 的 Port.ask_raw）逐条相同：
    连上、发 payload + NUL、半关写、读到 EOF。
    """
    try:
        sock = socket.create_connection((address, int(port)))
    except OSError as exc:
        return None, refuse("nothing is listening at %s:%s (%s)" % (address, port, exc), tried=[path],
                            notes=notes)
    try:
        # ★ 没有上限 ★ 一次调用等到答案为止；kill 才是出口（参照物那个 600s 默认值我们不抄）。
        sock.settimeout(None)
        sock.sendall(payload + b"\x00")
        sock.shutdown(socket.SHUT_WR)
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


#: 命令面：词 -> 那一条。票 08/09 往这张表里加 op / session / py / shot / kill（其余不用动）。
COMMANDS = {
    "status": cmd_status,
    "list": cmd_list,
    "help": cmd_help,
    "request": cmd_request,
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
