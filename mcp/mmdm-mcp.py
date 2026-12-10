#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mmdm-mcp: the three verbs an outside agent drives this host with.

It is a client of the control port: not an MCP client and not an MCP server.
The port speaks one request per connection, JSON with a NUL at its end, and
every answer carries the same five cells: status, result, stdout, stderr and
message.  status is "ok" or "error"; result is what the script put in the
global of that name; stdout and stderr are what that run wrote to those two
streams; message is one human line, empty when the status is ok.

Three verbs, each of them one request on that wire:

    run   one script on the session: a file, or the script on stdin
    shot  the window written into a PNG, checked here before the path is printed
    kill  whatever is running on the host's thread right now; takes no argument

Nothing has to be configured: this program finds the package it lives in and
asks the packaged mmdm.exe where the portable data goes (that exe honours
$MMDM_DATA_DIR).  It never starts a host and never reads the machine-readable
export: the one subprocess it runs is that data-root question.
"""
import json
import os
import re
import socket
import subprocess
import sys

# ============================ 退出码：只有三个 ============================

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_REFUSED = 2

# ============================ 包内布局 ============================

PROGRAM = "mmdm-mcp"
#: 报数据根的那个 exe：非 Qt 的那一个（绝不为了找路去惊动窗口程序）。
#: 包里那个程序的相对名字：POSIX 上它没有后缀（同一个包里的 shim 也走它）。
CLI_EXE_NAME = "mmdm.exe" if os.name == "nt" else "mmdm"
PORT_FILE_NAME = "control-port.json"
LOOPBACK = "127.0.0.1"
#: 数据根那一行（mmdm --data-dir 自己印的六行人话里的 config 那一行）。
CONFIG_DIR_LINE = re.compile(r"^\[INFO\]\s+config dir:\s*(?P<path>\S.*?)\s*$")
#: 一次 recv 的大小：响应可能被分成很多块，一次读干。
READ_CHUNK = 65536

#: 线上的两条请求（请求名就在这两处）。
REQUEST_RUN_SCRIPT = "run_script"
REQUEST_KILL = "kill"
#: 答案恒定的五格。
ANSWER_CELLS = ("status", "result", "stdout", "stderr", "message")
STATUS_OK = "ok"
STATUS_ERROR = "error"

#: 命令面上那个把整封答案打到 stdout 的开关。
JSON_FLAG = "--json"
#: shot 的默认产物名（相对当前目录）。
DEFAULT_SHOT_PATH = "mmdm-shot.png"
#: 一张 PNG 的开头：八字节签名，然后是第一块的长度与 IHDR。
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_IHDR = b"IHDR"


def package_root():
    """包根 = 本文件上一级的上一级：<包根>/mcp/mmdm-mcp.py。shim 就是这么被放进去的。"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cli_exe(root):
    """那一个非 Qt 的 exe 的位置（唯一一个候选）。"""
    return os.path.join(root, CLI_EXE_NAME)


# ============================ 说人话的两个出口：拒绝与用法 ============================

def write_bytes(stream, body):
    stream.write(body)
    stream.flush()


def write_error(text):
    """人读的那一面走 stderr（stdout 只放机器读的字节）。写 UTF-8 字节，不看控制台代码页。"""
    write_bytes(sys.stderr.buffer, (text + "\n").encode("utf-8"))


def refuse(problem, tried=(), notes=()):
    """点名拒绝：说清是哪一样、把试过的每一个位置列出来，然后按第三个退出码出去。"""
    text = "[FAIL] %s: refusing: %s" % (PROGRAM, problem)
    if tried:
        text += " (tried: %s)" % ", ".join(str(item) for item in tried)
    text += "; nothing was done"
    write_error(text)
    for note in notes:
        write_error("        " + str(note))
    return EXIT_REFUSED


def usage_text():
    verbs = ", ".join(sorted(COMMANDS))
    return (
        "mmdm-mcp: drive the session that is open right now.\n"
        "\n"
        "It is a client of the control port; it is not an MCP client and not an MCP server.\n"
        "\n"
        "usage:\n"
        "  mmdm-mcp run <script.py|-> [-- args...] [--json]\n"
        "                             run one script on the live session: a file, or '-' for the\n"
        "                             script on stdin. A script's own arguments go after '--' and\n"
        "                             arrive as sys.argv. stdout is what the run printed and then its\n"
        "                             result as one JSON line; stderr is what the run wrote to stderr.\n"
        "                             A failed run leaves that one message line on stderr and exits 1\n"
        "  mmdm-mcp shot [path] [--json]\n"
        "                             write the window into a PNG (default mmdm-shot.png, an older\n"
        "                             file there is deleted first), check the first bytes of the\n"
        "                             picture yourself, and print the path the host wrote\n"
        "  mmdm-mcp kill [--json]     kill the request that is running on the host's thread now and\n"
        "                             clear the queue behind it; takes no argument\n"
        "\n"
        "With --json the whole answer is written to stdout instead (status, result, stdout, stderr,\n"
        "message), so a caller can read status itself instead of the exit code.\n"
        "\n"
        "Nothing has to be configured: this program finds the package it lives in, and asks the\n"
        "packaged mmdm.exe where the portable data goes ($MMDM_DATA_DIR is honoured by that exe).\n"
        "\n"
        "Exit codes: 0 the answer was ok / 1 the answer was an error, or the shot did not land /\n"
        "2 this program refused to send anything (no port file, an argument it cannot take, an\n"
        "answer it cannot read, a verb it does not have).\n"
        "The verbs are: %s.\n" % verbs
    )


def print_usage():
    write_bytes(sys.stdout.buffer, usage_text().encode("utf-8"))
    return EXIT_OK


# ============================ 找路：数据根问那个 exe，端口文件在 config 目录里 ============================

def config_dir(root):
    """问 <包根>/mmdm.exe --data-dir 要 config 目录（它自己认 $MMDM_DATA_DIR / $MMDM_DATA_MODE）。"""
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
    #   这一格永远要说清"它给了什么"：答案一个字都没到时（负载下子进程判 0、零字节），"没有那一行"
    #   与"格式变了"、"送到了半行"从这一句里分不出来 —— 点名收到几个字节与子进程自己那几行。
    notes = ["the answer arrived as %d bytes on stdout and %d bytes on stderr"
             % (len(proc.stdout or b""), len(proc.stderr or b""))]
    notes.extend(lines[:20])
    return None, refuse("that program's --data-dir answered rc=%d without a config directory line"
                        % proc.returncode, tried=[exe], notes=notes)


def port_file_path(config):
    return os.path.join(config, PORT_FILE_NAME)


def read_port_file(path):
    """-> (那一格的值, 拒绝码)；值一律当作不透明的一份 JSON（只取 address / port / pid）。"""
    if not os.path.isfile(path):
        return None, refuse("no live host is publishing a control port", tried=[path])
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


# ============================ 那根线：一次调用 = 一条连接 = 一条请求 = 一条响应 ============================

def json_request(document):
    """一份请求 -> 要发的字节（唯一一处拼请求）。紧凑 JSON、UTF-8，NUL 由 exchange 加。"""
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def exchange(address, port, payload, path, notes=()):
    """发一条请求，收回全部字节。不设人为读超时：真正的出口是 kill，不是超时。

    请求的结束靠结尾那个 NUL 字节，不靠 shutdown(SHUT_WR)：半关之后的空闲连接会被环境拆掉，于是要等
    很久的答案就丢在传输里了。一次调用只连一次，没有重试。
    """
    try:
        sock = socket.create_connection((address, int(port)))
    except OSError as exc:
        return None, refuse("the control port at %s:%s did not take this connection (%s): either no live"
                            " host is publishing it (that file may be left over from a host that is"
                            " gone), or the port cannot take this connection right now (its listen"
                            " queue is full, or it refused this connection)"
                            % (address, port, exc), tried=[path], notes=notes)
    try:
        sock.settimeout(None)
        sock.sendall(payload + b"\x00")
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


def read_answer(response):
    """-> (那份答案, 它的字节, 拒绝码)。答案就是那五格，别的一概不算。

    "答案读不出来"是这一份自己的拒绝（第三个退出码）：不是 JSON、不是一份对象、status 不是 ok/error、
    少一格，或者 stdout / stderr / message 不是字符串。
    """
    body = response[:-1] if response.endswith(b"\x00") else response
    try:
        document = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        return None, None, refuse("that answer is not one JSON object this program can read (%s)" % exc)
    if not isinstance(document, dict):
        return None, None, refuse("that answer is not one JSON object")
    missing = [name for name in ANSWER_CELLS if name not in document]
    if missing:
        return None, None, refuse("that answer carries no %s (the five cells are %s)"
                                  % (", ".join(missing), ", ".join(ANSWER_CELLS)))
    status = document.get("status")
    if status not in (STATUS_OK, STATUS_ERROR):
        return None, None, refuse("that answer's status is %r, which is neither %r nor %r"
                                  % (status, STATUS_OK, STATUS_ERROR))
    for name in ("stdout", "stderr", "message"):
        if not isinstance(document.get(name), str):
            return None, None, refuse("that answer's %s is not a string" % name)
    return document, body, None


def send_to_port(root, payload):
    """走端口的那几条共用的那根管子：找 config -> 读端口文件 -> 发。-> (答案, 字节, 码)。"""
    config, code = config_dir(root)
    if config is None:
        return None, None, code
    path = port_file_path(config)
    entry, code = read_port_file(path)
    if entry is None:
        return None, None, code
    number, code = port_number(entry, path)
    if number is None:
        return None, None, code
    #   连不上时也要说得出「原来是谁在发那个端口」：端口文件里那一格 pid 是拒绝之后唯一还留着的凭据。
    notes = []
    if entry.get("pid"):
        notes.append("the last host to publish a port file was pid %s" % entry["pid"])
    address = entry.get("address")
    if not isinstance(address, str) or not address:
        address = LOOPBACK
    response, code = exchange(address, number, payload, path, notes=notes)
    if response is None:
        return None, None, code
    return read_answer(response)


# ============================ 一份答案在终端上留下什么 ============================

def forward_the_streams(answer):
    """答案那两个流 -> 真的那两个流（一个字节都不改）。"""
    if answer["stdout"]:
        write_bytes(sys.stdout.buffer, answer["stdout"].encode("utf-8"))
    if answer["stderr"]:
        write_bytes(sys.stderr.buffer, answer["stderr"].encode("utf-8"))


def result_line(answer):
    return json.dumps(answer["result"], separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n"


def say_a_run(answer, body, whole):
    """把一份 run_script / kill 的答案放到终端上；返回退出码（0 ok / 1 error）。"""
    ok = answer["status"] == STATUS_OK
    if whole:
        write_bytes(sys.stdout.buffer, body + b"\n")
        return EXIT_OK if ok else EXIT_FAILED
    forward_the_streams(answer)
    if ok:
        write_bytes(sys.stdout.buffer, result_line(answer))
        return EXIT_OK
    write_error(answer["message"].strip() or "the host answered error without a message")
    return EXIT_FAILED


# ============================ 动词：run ============================

def read_text(path):
    """一个文件 -> 它的文字；读不出来 -> (None, 拒绝码)。"""
    try:
        with open(path, "rb") as handle:
            body = handle.read()
    except OSError as exc:
        return None, refuse("that file cannot be read (%s)" % exc, tried=[path])
    try:
        return body.decode("utf-8"), None
    except UnicodeDecodeError as exc:
        return None, refuse("that file is not UTF-8 text (%s)" % exc, tried=[path])


#: run 只有一种形状；任何别的形状都只说这一句，不认它写的是什么。
RUN_USAGE = ("run takes one script: a script file, or '-' for the script on stdin"
             " (mmdm-mcp run <script.py|-> [-- args...])")


def with_argv(code, argv):
    """脚本自己的参数：一行 sys.argv 赋值，插在开头那段 future 导入之后（那一段之前不许有别的话）。"""
    lines = code.splitlines(True)
    at = 0
    while at < len(lines) and (not lines[at].strip() or lines[at].lstrip().startswith("#")):
        at += 1
    while at < len(lines) and lines[at].lstrip().startswith("from __future__"):
        at += 1
    return "".join(lines[:at] + ["import sys; sys.argv = %r\n" % (argv,)] + lines[at:])


def cmd_run(root, rest, whole):
    """一个脚本：run <脚本文件|-> [-- 脚本自己的参数...]。

    这一份自己读文件或标准输入，线上只有那条 run_script 请求的 code 格。
    """
    if not rest:
        return refuse(RUN_USAGE)
    word, tail = rest[0], rest[1:]
    if (tail and tail[0] != "--") or (word != "-" and not os.path.isfile(word)):
        return refuse(RUN_USAGE)
    if word == "-":
        payload = sys.stdin.buffer.read()
        try:
            code = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            return refuse("the script on stdin is not UTF-8 text (%s)" % exc)
    else:
        code, problem = read_text(word)
        if code is None:
            return problem
    if tail:
        code = with_argv(code, [word] + tail[1:])
    answer, body, code_or_refusal = send_to_port(root, json_request({"type": REQUEST_RUN_SCRIPT, "code": code}))
    if answer is None:
        return code_or_refusal
    return say_a_run(answer, body, whole)


# ============================ 动词：shot ============================

def shot_code(path):
    """那段固定代码：整窗由 scene 自己的 grabWindow 写成 PNG，result 只留路径与两格尺寸。"""
    literal = json.dumps(path, ensure_ascii=False)
    return ("import mmdm\n"
            "from mmdm import window\n"
            "from PySide6.QtGui import QGuiApplication\n"
            "mmdm.invoke_operator('beat', width=window.viewport_canvas()[0], height=window.viewport_canvas()[1])\n"
            "window.refresh_widgets()\n"
            "scenes = [w for w in QGuiApplication.topLevelWindows() if w.isVisible()]\n"
            "if not scenes:\n"
            "    raise RuntimeError('this run has no window on a display; nothing was written')\n"
            "pixels = scenes[0].grabWindow()\n"
            "if pixels.isNull() or not pixels.save(" + literal + ", 'PNG'):\n"
            "    raise RuntimeError('the picture cannot be written as a PNG; nothing was written')\n"
            "result = {'path': " + literal + ", 'width': pixels.width(), 'height': pixels.height()}\n")


def clear_the_older_file(path):
    """旧文件删不掉就不能发那条请求：一份陈旧的图会冒充这一次的产物。-> 拒绝码或 None。"""
    if not os.path.lexists(path):
        return None
    try:
        os.remove(path)
    except OSError as exc:
        return refuse("that path cannot be cleared before the shot (%s)" % exc, tried=[path])
    return None


def png_problem(path):
    """-> 一句话说清它为什么不是一张 PNG（是一张就 None）。只看开头那一段。"""
    try:
        with open(path, "rb") as handle:
            head = handle.read(16)
    except OSError as exc:
        return "it cannot be read (%s)" % exc
    if len(head) < 16:
        return "it is only %d byte(s) long, so it has no PNG header" % len(head)
    if head[:8] != PNG_SIGNATURE:
        return "its first 8 bytes are not the PNG signature"
    if head[12:16] != PNG_IHDR:
        return "its first chunk is not IHDR"
    return None


def the_picture_the_host_named(answer, asked):
    """-> (path, 失败的一句话)。宿主说 ok 时，result 里那个路径就是它写出的图。"""
    result = answer["result"]
    reported = result.get("path") if isinstance(result, dict) else None
    if not isinstance(reported, str) or not reported:
        return None, ("the host answered ok but its result names no image path, so the picture this"
                      " program asked for (%s) cannot be checked" % asked)
    problem = png_problem(reported)
    if problem is not None:
        return None, "the host answered ok but %s is not a PNG this program can read: %s" % (reported, problem)
    return reported, None


def cmd_shot(root, rest, whole):
    """把窗口写成一张 PNG：路径可选、有默认名，旧文件先删，自己验一次 PNG 头，成功打印那个路径。"""
    if len(rest) > 1:
        return refuse("shot takes at most one path (default %s); got %d arguments"
                      % (DEFAULT_SHOT_PATH, len(rest)))
    path = os.path.abspath(rest[0] if rest else DEFAULT_SHOT_PATH)
    code_or_refusal = clear_the_older_file(path)
    if code_or_refusal is not None:
        return code_or_refusal
    answer, body, code_or_refusal = send_to_port(root, json_request({"type": REQUEST_RUN_SCRIPT,
                                                                    "code": shot_code(path)}))
    if answer is None:
        return code_or_refusal
    if whole:
        write_bytes(sys.stdout.buffer, body + b"\n")
        return EXIT_OK if answer["status"] == STATUS_OK else EXIT_FAILED
    forward_the_streams(answer)
    if answer["status"] != STATUS_OK:
        write_error(answer["message"].strip() or "the host answered error without a message")
        return EXIT_FAILED
    reported, problem = the_picture_the_host_named(answer, path)
    if problem is not None:
        write_error("[FAIL] %s: %s" % (PROGRAM, problem))
        return EXIT_FAILED
    write_bytes(sys.stdout.buffer, (reported + "\n").encode("utf-8"))
    return EXIT_OK


# ============================ 动词：kill ============================

def cmd_kill(root, rest, whole):
    """杀掉此刻正在跑的那一条活：一条不带参数的 kill 请求（宿主线程被卡住时它照答）。"""
    if rest:
        return refuse("kill takes no argument (got %s): it is one command that kills whatever request is "
                      "running now" % ", ".join(repr(item) for item in rest))
    answer, body, code_or_refusal = send_to_port(root, json_request({"type": REQUEST_KILL}))
    if answer is None:
        return code_or_refusal
    return say_a_run(answer, body, whole)


#: 命令面：词 -> 那一条（这张表就是全部）。
COMMANDS = {
    "run": cmd_run,
    "shot": cmd_shot,
    "kill": cmd_kill,
}


def main(argv):
    whole = JSON_FLAG in argv
    words = [item for item in argv if item != JSON_FLAG]
    if not words:
        return print_usage()
    verb, rest = words[0], list(words[1:])
    if verb in ("--help", "-h"):
        return print_usage()
    handler = COMMANDS.get(verb)
    if handler is None:
        return refuse("there is no verb named %r (this program has: %s)"
                      % (verb, ", ".join(sorted(COMMANDS))))
    root = package_root()
    try:
        return handler(root, rest, whole)
    except BrokenPipeError:
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
