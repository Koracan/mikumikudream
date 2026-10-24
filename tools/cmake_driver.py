"""工具链的路径解析与「跑在编译器环境里」这两件事的唯一实现（被 mise-tasks/ 的入口共用）。

Windows 上 vcvars64.bat 只 set 环境、自己不留进程，所以这里把它**跑一次、把环境读回来**：
`cmd /c call vcvars >nul & set` 的输出按 vcvars 自己的身份（路径 + mtime + 大小）缓存成一份机器级的
JSON（落点见 `tools/machine_cache.py`），之后 configure 与 build 各自是一个普通子进程、只带着这份
环境跑。这机器上一次 vcvars 是 14 s，而它只是把 PATH / INCLUDE / LIB 铺好 —— 每次构建付三次
（探 cl.exe、configure、build 各一次）曾是最贵的固定开销；缓存命中时现在是零次（ADR-0050）。

换来的第二件事：configure 与 build 仍然是两个进程、两个退出码 —— 「configure 失败」与
「build 失败」在调用方那里不是同一件事（调用方要能把这两个码分开报出来）。
别的平台上没有 vcvars 这一步，argv 直接跑，编译器从 PATH 上取。
"""
import os
import shutil
import subprocess

import hashing
import machine_cache

#: Windows 默认指 VS 18 Community 自带的那一套（cl / cmake / ninja 都不在 PATH 上）。
#: 别的平台这三个留空 = 用 PATH 上的同名工具。改机器改这三行，或 export 那三个 MMDM_* 覆盖。
#: （mise.toml 的 [env] 只声明这三个旋钮，不抄默认值 —— 两份默认值各自会漂。）
VS_ROOT = r"C:\Program Files\Microsoft Visual Studio\18\Community"
_CMAKE_ROOT = VS_ROOT + r"\Common7\IDE\CommonExtensions\Microsoft\CMake"

DEFAULTS = {
    "vcvars": VS_ROOT + r"\VC\Auxiliary\Build\vcvars64.bat",
    "cmake": _CMAKE_ROOT + r"\CMake\bin\cmake.exe",
    "ninja": _CMAKE_ROOT + r"\Ninja\ninja.exe",
}
ENV_NAMES = {
    "vcvars": "MMDM_VCVARS",
    "cmake": "MMDM_CMAKE",
    "ninja": "MMDM_NINJA",
}

#: POSIX 上「编译器在不在」的候选（Windows 上那一步是 vcvars 之后 PATH 上的 cl.exe）。
POSIX_COMPILERS = ("cc", "clang", "gcc")

#: 缓存的形状版本：捕获方式一变就加一，旧文件自然失效。
ENV_CACHE_VERSION = 1
#: 没有这三样就不算读到了编译器环境（PATH 缺了连 cmake 都起不来）。
REQUIRED_ENV = ("PATH", "INCLUDE", "LIB")


class ToolchainMissing(Exception):
    """一个工具不在盘上。label 是点名用的（vcvars / cmake / ninja），path 是找过的那一个。"""

    def __init__(self, label, path):
        super().__init__("%s: %s" % (label, path))
        self.label = label
        self.path = path


def _wrap_arg(arg):
    """命令行拼法：调用方自己带了引号的（-DFOO="C:/a b"）原样过，含空格的补引号。

    不能改成 argv 的 list 形式：Python 的 list2cmdline 会把调用方写下的内层引号转义成 \"，
    而 cl 与 cmake 都不认那个写法。
    """
    if '"' in arg or " " not in arg:
        return arg
    return '"%s"' % arg


class Toolchain:
    def __init__(self, vcvars, cmake, ninja):
        self.vcvars = vcvars
        self.cmake = cmake
        self.ninja = ninja
        self._environment = None

    # --- 编译器环境（Windows 上就是 vcvars 会 set 的那一整套）---

    def environment(self):
        """-> dict，或 POSIX 上的 None（继承）。捕获不了抛 ToolchainMissing。"""
        if os.name != "nt":
            return None
        if self._environment is None:
            self._environment = self._read_or_capture()
        return self._environment

    def _stamp(self):
        try:
            stat = os.stat(self.vcvars)
        except OSError:
            raise ToolchainMissing("vcvars", self.vcvars)
        return [stat.st_mtime_ns, stat.st_size]

    def _cache_file(self):
        key = "%s|%s|%s" % (os.path.normcase(os.path.abspath(self.vcvars)), self._stamp(),
                            ENV_CACHE_VERSION)
        digest = hashing.sha256_bytes(key.encode("utf-8"))[:16]
        return machine_cache.path("toolchain-env", "vcvars-%s.json" % digest)

    def _read_or_capture(self):
        cache_file = self._cache_file()
        cached = machine_cache.read_json(cache_file)
        if cached and cached.get("version") == ENV_CACHE_VERSION:
            captured = cached.get("captured")
            if isinstance(captured, dict) and all(name in captured for name in REQUIRED_ENV):
                return captured
        captured = self._capture()
        machine_cache.write_json(cache_file, {"version": ENV_CACHE_VERSION, "vcvars": self.vcvars,
                                              "stamp": self._stamp(), "captured": captured})
        return captured

    def _capture(self):
        #   set 的输出跟的是 cmd 的代码页，而我们按 utf-8 解它：把子进程的代码页定成同一个，别让
        #   带非 ASCII 的 PATH（用户名、盘符）悄悄读成替换字符。
        line = 'cmd /c chcp 65001 >nul & call "%s" >nul & set' % self.vcvars
        proc = subprocess.run(line, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        captured = {}
        for row in (proc.stdout or "").splitlines():
            name, separator, value = row.partition("=")
            name = name.strip()
            # Windows 的环境名不分大小写；"=C:=..." 那类伪变量没有名字，跳过。
            if not separator or not name or name.startswith("="):
                continue
            captured[name.upper()] = value
        missing = [name for name in REQUIRED_ENV if name not in captured]
        if proc.returncode != 0 or missing:
            raise ToolchainMissing(
                "vcvars",
                '%s (reading its environment failed: rc=%d, missing %s)'
                % (self.vcvars, proc.returncode, ", ".join(missing) or "nothing"))
        return captured

    # --- 跑命令 ---

    def _command_line(self, argv):
        argv = [str(item) for item in argv]
        if os.name != "nt":
            return argv
        return " ".join(_wrap_arg(arg) for arg in argv)

    def _child_env(self, extra_env):
        if os.name != "nt":
            if not extra_env:
                return None
            env = dict(os.environ)
            env.update(extra_env)
            return env
        env = dict(self.environment())
        env.update(extra_env or {})
        return env

    def run(self, argv, cwd=None, extra_env=None):
        """在编译器环境里跑一条命令；输出原样透传（判据要看到 cmake 自己说的那些行）。

        extra_env 只放「这一跑额外要加/改的那几个变量」（编译缓存的 CCACHE_*）：它是加在 vcvars
        读回来的那套环境之上的，不是整份环境。

        退出码归一化成**有符号**的：cmd 把某些链接失败报成 -1，而 Windows 上 GetExitCodeProcess
        交给 Python 的是 4294967295 —— 判词要写 cmd 说的那个数，不是它的无符号写法。
        """
        proc = subprocess.run(self._command_line(argv), cwd=cwd, env=self._child_env(extra_env))
        if proc.returncode > 0x7FFFFFFF:
            proc.returncode -= 0x100000000
        return proc

    def compiler_present(self):
        """-> (在不在, 判词)。vcvars 可能自己失败却留下非零 errorlevel，所以判的是编译器本身。"""
        if os.name != "nt":
            found = next((name for name in POSIX_COMPILERS if shutil.which(name)), None)
            return bool(found), ("no C compiler on PATH (tried %s)" % " / ".join(POSIX_COMPILERS)
                                if not found else found)
        try:
            path = self.environment().get("PATH", "")
        except ToolchainMissing as exc:
            return False, str(exc)
        found = shutil.which("cl.exe", path=path)
        if not found:
            return False, "no cl.exe on the PATH that %s sets" % self.vcvars
        return True, found


def toolchain(env=None):
    """解析三个路径并逐个确认在盘上。缺了就抛 ToolchainMissing（label + path 供调用方点名）。"""
    env = os.environ if env is None else env
    found = {}
    for label in ("vcvars", "cmake", "ninja"):
        declared = env.get(ENV_NAMES[label], "")
        path = declared or DEFAULTS.get(label, "")
        if os.name != "nt" and not declared:
            # 没有 vcvars 这个概念：cmake/ninja 认 PATH（[tools] 或系统包给的），只要能被找到。
            if not shutil.which(path or label):
                raise ToolchainMissing(label, path or label)
            found[label] = path or label
            continue
        if not os.path.isfile(path):
            raise ToolchainMissing(label, path)
        found[label] = path
    return Toolchain(**found)
