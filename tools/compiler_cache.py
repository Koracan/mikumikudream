r"""编译缓存的唯一实现：开关怎么读、启动器在哪、给哪个环境、读数怎么取。

三样一起才成立，缺一样就二选一（ADR-0056 记了每一样的读数）：

1. CCACHE_NOHASHDIR=true —— 键里不带构建目录，跨工作树的命中才可能（ADR-0049 的那一半）。
2. CCACHE_BASEDIR=<这棵树的根> —— 树内的绝对路径先抹成相对 cwd，于是两棵树的命令行字面相同：
   -I..\src、-external:I..\third_party\bullet-2.76\src、..\src\main.cpp。cl 给「经 include 目录
   找到的头文件」印的就是搜索目录的拼法，所以这些依赖行在每棵树里字面相同。
3. 启动器链外再套 tools/ccache_deps.py —— cl 给「按包含者所在目录找到的头文件」一律印绝对路径
   （实测：连 /showIncludes:relative 都没有，D9002 忽略未知选项），那几条在每棵树里都不同。一次
   命中会把这串外来路径原样回放给 ninja，依赖表就记下了别人的文件：树没了，那条边从此每次构建都
   被判脏、又每次都命回同一条记录。改写者在命中回放的那一刻把它们换成本树里那份文件相对 cwd 的
   拼法（归属按「本树树根下最长的现存尾段」，见该文件） —— 每棵树相对 cwd 的形态相同，于是命中可以跨树，而依赖表仍是本树的。

三条都是每次调用的环境变量 / 每次编译的一段前置命令：没有守护进程，谁先起过服务都不影响这一棵。

点名（MMDM_COMPILER_CACHE=ccache）而工具不在盘上、或者这个构建不许用缓存，都是
CompilerCacheRefused（调用方失败）；auto 而工具不在盘上则响亮 skip：一行说清，构建照常。
"""
import os
import shutil
import subprocess
import sys

import machine_cache

MODE_ENV = "MMDM_COMPILER_CACHE"
DIR_ENV = "MMDM_CCACHE_DIR"
TOOL_ENV = "MMDM_CCACHE"

OFF = "off"
AUTO = "auto"
CCACHE = "ccache"
MODES = (OFF, AUTO, CCACHE)

#: 版本只在 PIN 里写一次：缺工具时那句话点的取回命令也由它拼出来。
PIN = "4.14.2"
FETCH = "mise use -g ccache@" + PIN
KNOWN_GOOD = "ccache %s / cl 14.51 (VS 18), MSVC" % PIN

#: 缓存边界上那道改写依赖行的启动器（tools/ccache_deps.py）。它跑 ccache，不改变缓存键：
#: ccache 只看 cl 的参数，链外面的东西一个字节都不进键。
DEP_SHIM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ccache_deps.py")

#: 455 个翻译单元的第一份全量缓存实测 41 MB（ccache 自己那句 "size 41.0 MB, files 1073"）；
#: 上限给到 10 G，够留好几套工具链，又不至于让它无声涨成几十 G。
DEFAULT_MAX_SIZE = "10G"


class CompilerCacheRefused(Exception):
    """点了名却用不上：工具不在盘上，或这个构建不允许用共享缓存。"""


def default_dir(environ=None):
    return machine_cache.path("ccache", environ=environ)


def parse_stats(text):
    """ccache --print-stats 的制表符表 -> 三个数。取不到的一律当 0，不猜。"""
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
    """上一次读数落在哪。读数要两次（这一次之前 / 之后），而问一次 ccache 要起一个进程 ——
    所以「之前」那一次是上一次构建结尾存下来的，空构建一次都不用问。"""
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
    """这一次构建用不用缓存、用哪个、给它什么环境。"""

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
        """整份环境（`ccache --print-stats` 那种自己起的进程用）；构建那一步只要 `variables`。"""
        env = dict(self.base_environ)
        env.update(self.variables)
        return env

    @property
    def enabled(self):
        return bool(self.launcher)

    def chain(self):
        """启动器链：ccache 外面再套一段改依赖行拼法的（见 tools/ccache_deps.py）。

        顺序有讲究：改写者跑 ccache，所以一次命中回放的那份 stdout 先经过它才到 ninja。
        """
        if not self.enabled:
            return ""
        #   -S -E 是冲启动成本去的：这一段每次编译都起一次进程，实测 Python 启动是这笔钱的全部
        #   （跳过 site 约省 12 ms；只 import 标准库，跳过 site 不影响它）。
        return ";".join([sys.executable, "-S", "-E", DEP_SHIM, self.launcher])

    def cmake_flags(self):
        """空串是"不用启动器"：必须每次显式传，否则上一次写进 CMakeCache 的值会留着。"""
        chain = self.chain()
        return ["-DCMAKE_C_COMPILER_LAUNCHER=" + chain,
                "-DCMAKE_CXX_COMPILER_LAUNCHER=" + chain]

    def describe(self):
        if not self.enabled:
            return "%s (%s)" % (OFF, self.note)
        return "%s %s -> %s | basedir %s | max %s" % (
            CCACHE, self.version, self.cache_dir, self.root, DEFAULT_MAX_SIZE)

    def read_stats(self):
        if not self.enabled:
            return None
        try:
            proc = subprocess.run([self.launcher, "--print-stats"], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", env=self.environ)
        except OSError:
            return None
        if proc.returncode != 0:
            sys.stderr.write("[WARN] ccache --print-stats failed (rc=%d): %s\n" % (
                proc.returncode, (proc.stderr or "").strip().splitlines()[:1] or "no message"))
            return None
        return parse_stats(proc.stdout)


def _version(launcher, environ):
    """启动器的版本。`ccache --version` 经 mise 的 shim 要 1.2 s（真二进制 0.1 s），而它每次构建
    都问一遍只为打一行 —— 所以按启动器自己的身份（路径 + mtime + 大小）记在机器缓存里。
    """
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
        proc = subprocess.run([launcher, "--version"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=environ)
    except OSError:
        return "?"
    first = (proc.stdout or "").strip().splitlines()
    version = first[0].split()[-1] if first else "?"
    machine_cache.write_json(cache_file, {"launcher": launcher, "stamp": stamp, "version": version})
    return version


def resolve(mode, root, cache_dir="", tool="", portable=False, environ=None):
    """-> Selection。点名却用不上就抛 CompilerCacheRefused（判词自己带全「找过哪里 / 怎么取回」）。"""
    env = os.environ if environ is None else environ
    chosen = (mode or AUTO).strip().lower()
    if chosen not in MODES:
        raise CompilerCacheRefused(
            "%s=%r is not one of %s" % (MODE_ENV, mode, " / ".join(MODES)))
    if portable:
        reason = ("a portable build never takes objects from a shared cache: the shipped bytes must not"
                  " depend on who compiled first (ADR-0049)")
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
