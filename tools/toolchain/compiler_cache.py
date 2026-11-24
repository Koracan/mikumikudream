r"""编译缓存的唯一实现：开关怎么读、启动器在哪、给哪个环境、读数怎么取。

跨工作树命中要两条同时成立：CCACHE_NOHASHDIR=true（键里不带构建目录）和
CCACHE_BASEDIR=<树根>（树内绝对路径抹成相对 cwd，两棵树的命令行字面才相同）。
启动器就是 ccache 本体；两个变量每次调用都在环境里给，不靠守护进程。

点名却用不上（工具不在盘上或构建不许用共享缓存）抛 CompilerCacheRefused；auto 而工具不在则响亮 skip。
"""
import ctypes
import os
import shutil
import subprocess
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.toolchain import machine_cache

MODE_ENV = "MMDM_COMPILER_CACHE"
DIR_ENV = "MMDM_CCACHE_DIR"
TOOL_ENV = "MMDM_CCACHE"

OFF = "off"
AUTO = "auto"
CCACHE = "ccache"
MODES = (OFF, AUTO, CCACHE)

#: 版本只写这一处，取回命令由它拼。
PIN = "4.14.2"
FETCH = "mise use -g ccache@" + PIN
KNOWN_GOOD = "ccache %s / clang-cl on PATH (mise [tools])" % PIN

DEFAULT_MAX_SIZE = "10G"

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


class CompilerCacheRefused(Exception):
    """点名却用不上：工具不在盘上，或这个构建不允许用共享缓存。"""


def default_dir(environ=None):
    return machine_cache.path("ccache", environ=environ)


def parse_stats(text):
    """制表符表 -> 三个数；取不到当 0，不猜。"""
    values = {}
    for line in (text or "").splitlines():
        name, _, value = line.partition("\t")
        try:
            values[name.strip()] = int(value.strip())
        except ValueError:
            continue
    hits = values.get("direct_cache_hit", 0) + values.get("preprocessed_cache_hit", 0)
    misses = values.get("cache_miss", 0)
    return {"requests": hits + misses, "hits": hits, "misses": misses,
            "size_bytes": values.get("cache_size_kibibyte", 0) * 1024}


SNAPSHOT_NAME = "ccache-stats.json"


def snapshot_path():
    """上一次读数落在哪；空构建一次都不用问 ccache。"""
    return machine_cache.path(SNAPSHOT_NAME)


def read_snapshot():
    data = machine_cache.read_json(snapshot_path())
    if not data or not isinstance(data.get("stats"), dict):
        return None
    return data["stats"]


def write_snapshot(stats):
    if stats is not None:
        machine_cache.write_json(snapshot_path(), {"stats": stats})


def delta(before, after):
    """两次读数之差 -> 这一次构建自己的命中率（读数，不是判据）。"""
    if before is None or after is None:
        return None
    out = {key: after.get(key, 0) - before.get(key, 0) for key in ("requests", "hits", "misses")}
    out["rate"] = (100.0 * out["hits"] / out["requests"]) if out["requests"] else None
    return out


def format_delta(readings):
    if readings is None:
        return "no reading (ccache --print-stats could not be read)"
    if not readings["requests"]:
        return "no compile request this run (nothing was rebuilt)"
    rate = "-" if readings["rate"] is None else "%.1f%%" % readings["rate"]
    return "%d requests: %d hit / %d miss (%s)" % (
        readings["requests"], readings["hits"], readings["misses"], rate)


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
                "CCACHE_DIR": cache_dir,
                "CCACHE_BASEDIR": root,
                "CCACHE_NOHASHDIR": "true",
                "CCACHE_MAXSIZE": DEFAULT_MAX_SIZE,
            }

    @property
    def environ(self):
        """整份环境给 ccache 自己起的进程用；构建那一步只要 variables。"""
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
            CCACHE, self.version, self.cache_dir, self.root, DEFAULT_MAX_SIZE)

    def read_stats(self):
        if not self.enabled:
            return None
        try:
            proc = _run([self.launcher, "--print-stats"], self.environ)
        except OSError:
            return None
        if proc.returncode != 0:
            sys.stderr.write("[WARN] ccache --print-stats failed (rc=%d): %s\n" % (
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
    cache_file = machine_cache.path("ccache-version.json")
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
                  " depend on who compiled first)")
        if chosen == CCACHE:
            raise CompilerCacheRefused(
                "%s says %s but %s; build the normal configuration, or say %s=%s"
                % (MODE_ENV, CCACHE, reason, MODE_ENV, OFF))
        return Selection(OFF, note=reason)
    if chosen == OFF:
        return Selection(OFF, note="%s=%s" % (MODE_ENV, OFF))

    launcher = tool or shutil.which(CCACHE, path=env.get("PATH", "")) or ""
    if not launcher:
        message = ("ccache is not on disk: %s is empty and nothing named ccache is on PATH"
                   " (KNOWN_GOOD: %s). Fetch one with: %s" % (TOOL_ENV, KNOWN_GOOD, FETCH))
        if chosen == CCACHE:
            raise CompilerCacheRefused("%s=%s but %s" % (MODE_ENV, CCACHE, message))
        return Selection(OFF, note="no ccache on PATH (%s), so this build compiles without one"
                        % FETCH)
    if not os.path.isfile(launcher):
        raise CompilerCacheRefused("%s=%s is not a file" % (TOOL_ENV, launcher))

    cache_dir = os.path.abspath(cache_dir or default_dir(env))
    return Selection(chosen, launcher=launcher, version=_version(launcher, env), cache_dir=cache_dir,
                     root=os.path.abspath(root), environ=env)
