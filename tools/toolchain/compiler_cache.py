r"""编译缓存的唯一实现：开关怎么读、启动器在哪、给哪个环境、读数怎么取。

跨工作树命中靠 SCCACHE_BASEDIRS_GIT_ROOT=true：sccache 把命令行里的工作树根抹掉再算键。
启动器就是 sccache 本体；变量每次调用都在环境里给。

点名却用不上（工具不在盘上或构建不许用共享缓存）抛 CompilerCacheRefused；auto 而工具不在则响亮 skip。
"""
import ctypes
import json
import os
import socket
import subprocess
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.toolchain import cmake_driver, machine_cache

MODE_ENV = "MMDM_COMPILER_CACHE"
DIR_ENV = "MMDM_SCCACHE_DIR"
TOOL_ENV = "MMDM_SCCACHE"

OFF = "off"
AUTO = "auto"
SCCACHE = "sccache"
MODES = (OFF, AUTO, SCCACHE)

DEFAULT_MAX_SIZE = "10G"
DEFAULT_SERVER_PORT = 4226

SEM_FAILCRITICALERRORS = 0x0001


def _run(argv, environ):
    """起一个别人点名的文件：它不是程序时在调用处抛 OSError，不在桌面上开一个等人来关的模态框。"""
    kwargs = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace",
              "env": environ}
    if os.name != "nt":
        return subprocess.run(argv, **kwargs)
    previous = ctypes.windll.kernel32.SetErrorMode(SEM_FAILCRITICALERRORS)
    try:
        return subprocess.run(argv, **kwargs)
    finally:
        ctypes.windll.kernel32.SetErrorMode(previous)


def _server_absent(environ):
    if environ.get("SCCACHE_SERVER_UDS", "") or environ.get("SCCACHE_SERVER_ADDR", ""):
        return False
    raw = (environ.get("SCCACHE_SERVER_PORT") or "").strip()
    try:
        port = int(raw) if raw else DEFAULT_SERVER_PORT
    except ValueError:
        return False
    if not 0 < port <= 65535:
        return False
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("127.0.0.1", port))
    except OSError:
        return False
    finally:
        sock.close()
    return True


class CompilerCacheRefused(Exception):
    """点名却用不上：工具不在盘上，或这个构建不允许用共享缓存。"""


def default_dir(environ=None):
    return machine_cache.path("sccache", environ=environ)


def _count(entry):
    counts = entry.get("counts") if isinstance(entry, dict) else None
    if not isinstance(counts, dict):
        return 0
    return sum(value for value in counts.values() if isinstance(value, int))


def parse_stats(text):
    try:
        stats = json.loads(text)["stats"]
        return {"requests": int(stats["compile_requests"]),
                "hits": _count(stats.get("cache_hits")),
                "misses": _count(stats.get("cache_misses"))}
    except (KeyError, TypeError, ValueError):
        return None


def delta(before, after):
    """两次读数之差 -> 这一次构建自己的命中率（读数，不是判据）。"""
    if before is None or after is None:
        return None
    out = {key: after.get(key, 0) - before.get(key, 0) for key in ("requests", "hits", "misses")}
    if any(value < 0 for value in out.values()):
        return None
    out["rate"] = (100.0 * out["hits"] / out["requests"]) if out["requests"] else None
    return out


def format_delta(readings):
    if readings is None:
        return "no reading (sccache statistics unavailable or reset)"
    if not readings["requests"]:
        return "no compile requests"
    other = readings["requests"] - readings["hits"] - readings["misses"]
    return "%d requests: %d hit / %d miss / %d other (%.1f%%)" % (
        readings["requests"], readings["hits"], readings["misses"], other, readings["rate"])


class Selection(object):

    def __init__(self, mode, launcher="", version="", cache_dir="", root="", note="", environ=None):
        self.mode = mode
        self.launcher = launcher
        self.version = version
        self.cache_dir = cache_dir
        self.root = root
        self.note = note
        self.base_environ = dict(os.environ if environ is None else environ)
        self.variables = {}
        if launcher:
            self.variables = {
                "SCCACHE_DIR": cache_dir,
                "SCCACHE_BASEDIRS_GIT_ROOT": "true",
                "SCCACHE_CACHE_SIZE": DEFAULT_MAX_SIZE,
            }

    @property
    def environ(self):
        """整份环境给 sccache 自己起的进程用；构建那一步只要 variables。"""
        env = dict(self.base_environ)
        env.update(self.variables)
        return env

    @property
    def enabled(self):
        return bool(self.launcher)

    def cmake_flags(self):
        """启动器就是缓存工具本身；每次都显式传，否则 CMakeCache 里的旧值会留着。"""
        launcher = self.launcher if self.enabled else ""
        return ["-DCMAKE_C_COMPILER_LAUNCHER=" + launcher,
                "-DCMAKE_CXX_COMPILER_LAUNCHER=" + launcher]

    def describe(self):
        if not self.enabled:
            return "%s (%s)" % (OFF, self.note)
        return "%s %s -> %s | basedir %s | max %s" % (
            SCCACHE, self.version, self.cache_dir, self.root, DEFAULT_MAX_SIZE)

    def read_stats(self):
        if not self.enabled:
            return None
        if _server_absent(self.environ):
            return {"requests": 0, "hits": 0, "misses": 0}
        try:
            proc = _run([self.launcher, "--show-stats", "--stats-format=json"], self.environ)
        except OSError:
            return None
        if proc.returncode != 0:
            sys.stderr.write("[WARN] sccache --show-stats failed (rc=%d): %s\n" % (
                proc.returncode, (proc.stderr or "").strip().splitlines()[:1] or "no message"))
            return None
        return parse_stats(proc.stdout)

def _version(launcher, environ):
    """按启动器身份（路径 + mtime + 大小）记版本：每次构建都问一遍只为打一行太慢。"""
    try:
        stat = os.stat(launcher)
    except OSError:
        return "?"
    stamp = [stat.st_mtime_ns, stat.st_size]
    cache_file = machine_cache.path("sccache-version.json")
    cached = machine_cache.read_json(cache_file)
    if (cached and cached.get("launcher") == launcher and cached.get("stamp") == stamp
            and isinstance(cached.get("version"), str)):
        return cached["version"]
    try:
        proc = _run([launcher, "--version"], environ)
    except OSError:
        return "?"
    first = (proc.stdout or "").strip().splitlines()
    version = first[0].split()[-1] if first else "?"
    machine_cache.write_json(cache_file, {"launcher": launcher, "stamp": stamp, "version": version})
    return version


def resolve(mode, root, cache_dir="", tool="", portable=False, environ=None):
    """-> Selection；点名却用不上就抛 CompilerCacheRefused，判词带找过哪里与怎么取回。"""
    env = os.environ if environ is None else environ
    chosen = (mode or AUTO).strip().lower()
    if chosen not in MODES:
        raise CompilerCacheRefused(
            "%s=%r is not one of %s" % (MODE_ENV, mode, " / ".join(MODES)))
    if portable:
        reason = ("a portable build never takes objects from a shared cache: the shipped bytes must not"
                  " depend on who compiled first")
        if chosen == SCCACHE:
            raise CompilerCacheRefused(
                "%s says %s but %s; build the normal configuration, or say %s=%s"
                % (MODE_ENV, SCCACHE, reason, MODE_ENV, OFF))
        return Selection(OFF, note=reason)
    if chosen == OFF:
        return Selection(OFF, note="%s=%s" % (MODE_ENV, OFF))

    declared = tool.strip() if tool else ""
    launcher = os.path.abspath(declared) if declared else cmake_driver.mise_which(SCCACHE, env)
    if not launcher:
        message = ("sccache is not on disk: %s is empty and `mise which sccache` gave nothing"
                   " (mise [tools]; run mise install, or set %s)" % (TOOL_ENV, TOOL_ENV))
        if chosen == SCCACHE:
            raise CompilerCacheRefused("%s=%s but %s" % (MODE_ENV, SCCACHE, message))
        return Selection(OFF, note="no sccache from mise which (run mise install or set %s), so this"
                        " build compiles without one" % TOOL_ENV)
    if not os.path.isfile(launcher):
        raise CompilerCacheRefused("%s=%s is not a file" % (TOOL_ENV, launcher))

    cache_dir = os.path.abspath(cache_dir or default_dir(env))
    return Selection(chosen, launcher=launcher, version=_version(launcher, env), cache_dir=cache_dir,
                     root=os.path.abspath(root), environ=env)
