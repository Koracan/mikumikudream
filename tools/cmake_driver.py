"""工具链的路径解析与「跑在编译器环境里」这两件事的唯一实现（被 mise-tasks/ 的入口共用）。

Windows 上 vcvars64.bat 只 set 环境、自己不留进程，所以它必须与 cmake **在同一个 cmd 进程**里；
于是这里把每一步包成 `cmd /c "call vcvars >nul & <argv>"`。代价是 configure 与 build 各付一次
vcvars（约 1 秒）；换来的是两个步骤的退出码仍然是两个 —— 「configure 失败」与「build 失败」
在调用方那里不是同一件事（调用方要能把这两个码分开报出来）。
别的平台上没有 vcvars 这一步，argv 直接跑，编译器从 PATH 上取。
"""
import os
import shutil
import subprocess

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

#: POSIX 上「编译器在不在」的候选（Windows 上那一步是 vcvars 之后的 `where cl.exe`）。
POSIX_COMPILERS = ("cc", "clang", "gcc")


class ToolchainMissing(Exception):
    """一个工具不在盘上。label 是点名用的（vcvars / cmake / ninja），path 是找过的那一个。"""

    def __init__(self, label, path):
        super().__init__("%s: %s" % (label, path))
        self.label = label
        self.path = path


def _wrap_arg(arg):
    """cmd 的命令行拼法：调用方自己加了引号的（-DFOO="C:/a b"）原样过，含空格的补引号。"""
    if '"' in arg or " " not in arg:
        return arg
    return '"%s"' % arg


class Toolchain:
    def __init__(self, vcvars, cmake, ninja):
        self.vcvars = vcvars
        self.cmake = cmake
        self.ninja = ninja

    def wrap(self, argv):
        """-> 真正该交给 subprocess 的命令（Windows 上是一条**整行**字符串，见下面为什么）。"""
        argv = [str(item) for item in argv]
        if os.name != "nt":
            return argv
        # 必须用字符串形式：argv 的 list 形式下 Python 的 list2cmdline 会把内层引号转义成 \"，
        # 而 cmd 不认那个写法 —— 实测 vcvars 的路径带着 \" 进 cmd 就变成
        # '"C:\...\vcvars64.bat"' is not recognized，整条构建链第一步就断。
        # 分隔符是 & 而不是 && ：vcvars64.bat 在这台机器上会**装好环境却留下非零 errorlevel**
        # （VsDevCmd 报 vsdevcmd/ext/Active 找不到就以非零退出）。用 && 时后面那条命令根本
        # 不跑，于是「编译器到底在不在 PATH 上」永远测不出来 —— 判据得是编译器本身，不是
        # vcvars 的退出码。
        line = 'call "%s" >nul & %s' % (self.vcvars, " ".join(_wrap_arg(arg) for arg in argv))
        return "cmd /c " + line

    def run(self, argv, cwd=None, env=None):
        """在编译器环境里跑一条命令；输出原样透传（判据要看到 cmake 自己说的那些行）。

        env 是**整份**环境（None = 继承）：编译缓存的 CCACHE_* 只对 ninja 起的那些 cl 有用，
        而 cl 由 ninja 起 —— 所以它必须挂在这一步，不能只挂在旁边。

        退出码归一化成**有符号**的：cmd 把某些链接失败报成 -1，而 Windows 上 GetExitCodeProcess
        交给 Python 的是 4294967295 —— 判词要写 cmd 说的那个数，不是它的无符号写法。
        """
        proc = subprocess.run(self.wrap(argv), cwd=cwd, env=env)
        if proc.returncode > 0x7FFFFFFF:
            proc.returncode -= 0x100000000
        return proc

    def compiler_present(self):
        """-> (在不在, 判词)。vcvars 可能自己失败却留下非零 errorlevel，所以判的是编译器本身。"""
        if os.name != "nt":
            found = next((name for name in POSIX_COMPILERS if shutil.which(name)), None)
            return bool(found), ("no C compiler on PATH (tried %s)" % " / ".join(POSIX_COMPILERS)
                                if not found else found)
        proc = subprocess.run(self.wrap(["where", "cl.exe"]), stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL)
        return proc.returncode == 0, "rc=%d" % proc.returncode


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