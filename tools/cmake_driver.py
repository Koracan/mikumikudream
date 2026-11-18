"""工具链路径的唯一实现：cmake / ninja / clang-cl，以及 MSVC 与 SDK 的五个值，每次 configure 当场解析。

这里没有一份「捕获下来的编译器环境」。旧的实现跑一次 vcvars、把它 set 出来的整套环境按 vcvars 自己的
身份缓存进机器级目录；换成 clang-cl 之后那一步整个多余：clang-cl 自己从 VCToolsInstallDir 派生 MSVC 的
头文件与库目录，SDK 从注册表里认，而 CMake 的 clang-cl 链接规则直接起 link.exe。于是只需要在 configure
之前把五个值解析出来（MSVC 工具目录、link.exe、lib.exe、rc.exe、mt.exe），缺一个就点名失败 —— 而不是
等到链接期看见一句「找不到文件」。

解析顺序就是「这台机器上它在哪」的三条来源：PATH（mise 的 [tools] 装的）、显式覆盖（MMDM_CMAKE /
MMDM_NINJA / MMDM_MSVC_ROOT / MMDM_WINSDK_ROOT）、VS 自带那条老路径（DEFAULTS，最后的兜底）。MSVC 工具
目录由 vswhere 答，SDK 根由注册表答（KitsRoot10，WOW6432Node 下 InstallationFolder 作第二来源）。

configure 与 build 仍然是两个进程、两个退出码 —— 「configure 失败」与「build 失败」在调用方那里不是
同一件事。别的平台上没有这套解析：cmake / ninja 认 PATH，编译器钉成 gcc / g++ 这一对，由这里显式交给
configure（不靠 PATH 上谁叫 cc）。
"""
import os
import shutil
import subprocess

try:
    import winreg
except ImportError:
    winreg = None

#: 兜底：VS 18 Community 自带的那一套。只有 PATH 与显式覆盖都找不到 cmake / ninja 时才会走到这里。
VS_ROOT = r"C:\Program Files\Microsoft Visual Studio\18\Community"
_CMAKE_ROOT = VS_ROOT + r"\Common7\IDE\CommonExtensions\Microsoft\CMake"

DEFAULTS = {
    "cmake": _CMAKE_ROOT + r"\CMake\bin\cmake.exe",
    "ninja": _CMAKE_ROOT + r"\Ninja\ninja.exe",
}
ENV_NAMES = {
    "cmake": "MMDM_CMAKE",
    "ninja": "MMDM_NINJA",
    "msvc_root": "MMDM_MSVC_ROOT",
    "winsdk_root": "MMDM_WINSDK_ROOT",
}

#: vswhere 的位置是 VS Installer 的固定落点（不在 PATH 上，也不随 VS 版本变）。
VSWHERE = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
VSWHERE_COMPONENT = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"

#: POSIX 上的编译器对（Windows 上那一步是 PATH 上的 clang-cl）。显式钉死，不认 PATH 上的 cc。
POSIX_C_COMPILER = "gcc"
POSIX_CXX_COMPILER = "g++"

#: Windows 上编译器的名字。mise 的 clang 包同时给 clang-cl.exe 与 shim，谁先出现由 PATH 决定。
CLANG_CL = "clang-cl"


class ToolchainMissing(Exception):
    """一个值不在盘上。label 是点名用的，path 是找过的那一个，hint 说怎么覆盖。"""

    def __init__(self, label, path, hint=""):
        message = '%s was not found: "%s"' % (label, path)
        if hint:
            message += " (%s)" % hint
        super().__init__(message)
        self.label = label
        self.path = path
        self.hint = hint


def _wrap_arg(arg):
    """命令行拼法：调用方自己带了引号的（-DFOO="C:/a b"）原样过，含空格的补引号。

    不能改成 argv 的 list 形式：Python 的 list2cmdline 会把调用方写下的内层引号转义成 \"，
    而 cmake 与 cl 都不认那个写法。
    """
    if '"' in arg or " " not in arg:
        return arg
    return '"%s"' % arg


def _cmake_path(path):
    return path.replace("\\", "/")


def define(name, value):
    """一个 `-DNAME=VALUE`。Windows 上值包在引号里（那边整条命令行交给 cmd，含空格的值靠它），
    POSIX 上 argv 原样送到 execve —— 值里多一个引号就是路径的一部分。"""
    if os.name == "nt":
        return '-D%s="%s"' % (name, value)
    return "-D%s=%s" % (name, value)


def _version_key(name):
    parts = name.split(".")
    if not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)


def _subdirectories(path):
    try:
        return [name for name in os.listdir(path) if os.path.isdir(os.path.join(path, name))]
    except OSError:
        return []


def _highest_version(path):
    keyed = [(_version_key(name), name) for name in _subdirectories(path)]
    keyed = sorted((item for item in keyed if item[0] is not None), reverse=True)
    return keyed[0][1] if keyed else ""


def _registry_value(root, subkey, name):
    """注册表里取一个字符串；读不到（键不在、没权限、不是 Windows）一律给空串。"""
    if winreg is None:
        return ""
    try:
        with winreg.OpenKey(root, subkey) as key:
            value, _kind = winreg.QueryValueEx(key, name)
    except OSError:
        return ""
    return value if isinstance(value, str) else ""


def _vswhere_root():
    if not os.path.isfile(VSWHERE):
        raise ToolchainMissing(
            "vswhere", VSWHERE,
            "set %s to the Visual Studio installation that holds VC\\Tools\\MSVC"
            % ENV_NAMES["msvc_root"])
    try:
        proc = subprocess.run([VSWHERE, "-latest", "-products", "*", "-requires",
                               VSWHERE_COMPONENT, "-property", "installationPath"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ToolchainMissing("vswhere", "%s (%s)" % (VSWHERE, exc),
                               "set %s to the Visual Studio installation"
                               % ENV_NAMES["msvc_root"])
    root = next((line.strip() for line in (proc.stdout or "").splitlines() if line.strip()), "")
    if proc.returncode != 0 or not root:
        raise ToolchainMissing(
            "Visual Studio installation path", VSWHERE,
            "vswhere named no installation (rc=%d, component %s); set %s"
            % (proc.returncode, VSWHERE_COMPONENT, ENV_NAMES["msvc_root"]))
    if not os.path.isdir(root):
        raise ToolchainMissing(
            "Visual Studio installation path", root,
            "vswhere named it but it is not a directory; set %s" % ENV_NAMES["msvc_root"])
    return root


def _msvc_root(env):
    declared = env.get(ENV_NAMES["msvc_root"], "")
    if declared:
        base = declared
        source = "%s=%s" % (ENV_NAMES["msvc_root"], declared)
    else:
        base = _vswhere_root()
        source = "vswhere"
    tools = os.path.join(base, "VC", "Tools", "MSVC")
    version = _highest_version(tools)
    if not version:
        raise ToolchainMissing(
            "MSVC tool directory", tools,
            "no version directory under it (%s); set %s to the Visual Studio installation"
            % (source, ENV_NAMES["msvc_root"]))
    return os.path.join(tools, version)


def _winsdk_roots():
    """-> [(根, 来源)]。KitsRoot10 是主来源，WOW6432Node 那条 InstallationFolder 是第二来源。"""
    candidates = [
        (r"SOFTWARE\Microsoft\Windows Kits\Installed Roots", "KitsRoot10",
         r"HKLM\SOFTWARE\Microsoft\Windows Kits\Installed Roots\KitsRoot10"),
        (r"SOFTWARE\WOW6432Node\Microsoft SDKs\Windows\v10.0", "InstallationFolder",
         r"HKLM\SOFTWARE\WOW6432Node\Microsoft SDKs\Windows\v10.0\InstallationFolder"),
    ]
    if winreg is None:
        return []
    found = []
    for subkey, name, source in candidates:
        value = _registry_value(winreg.HKEY_LOCAL_MACHINE, subkey, name)
        if value:
            found.append((value, source))
    return found


def _highest_sdk_version(root):
    """-> 版本串或空。三样都在才算：bin\\<ver>\\x64 下的 rc.exe 与 mt.exe，以及 Include\\<ver>。

    只按数字取最高不够：这台机器上 bin 里有 10.0.14393.0 … 10.0.17134.0，而 Include 只有
    10.0.22621.0 与 10.0.26100.0 —— 一个只剩工具的旧目录会把版本挑到没有任何头文件的那一份。
    """
    names = set(_subdirectories(os.path.join(root, "Include")))
    names |= set(_subdirectories(os.path.join(root, "bin")))
    keyed = [(_version_key(name), name) for name in names]
    for key, version in sorted((item for item in keyed if item[0] is not None), reverse=True):
        arch = os.path.join(root, "bin", version, "x64")
        if (os.path.isfile(os.path.join(arch, "rc.exe"))
                and os.path.isfile(os.path.join(arch, "mt.exe"))
                and os.path.isdir(os.path.join(root, "Include", version))):
            return version
    return ""


def _winsdk_root_and_version(env):
    declared = env.get(ENV_NAMES["winsdk_root"], "")
    if declared:
        candidates = [(declared, "%s=%s" % (ENV_NAMES["winsdk_root"], declared))]
    else:
        candidates = _winsdk_roots()
    if not candidates:
        raise ToolchainMissing(
            "Windows SDK root",
            "HKLM\\SOFTWARE\\Microsoft\\Windows Kits\\Installed Roots (KitsRoot10) and "
            "HKLM\\SOFTWARE\\WOW6432Node\\Microsoft SDKs\\Windows\\v10.0 (InstallationFolder)",
            "neither key holds a root; set %s to the Windows Kits 10 root"
            % ENV_NAMES["winsdk_root"])
    tried = []
    for root, source in candidates:
        version = _highest_sdk_version(root)
        if version:
            return root, version, source
        tried.append(root)
    raise ToolchainMissing(
        "Windows SDK version", " / ".join(tried),
        "no version under it holds rc.exe, mt.exe and Include\\<version> at once (%s); set %s"
        % (" / ".join(source for _root, source in candidates), ENV_NAMES["winsdk_root"]))


def _resolve_tool(label, env):
    """PATH -> 显式覆盖 -> VS 自带那条老路径。"""
    found = shutil.which(label, path=env.get("PATH", ""))
    if found:
        return found
    declared = env.get(ENV_NAMES[label], "")
    if declared:
        if os.path.isfile(declared):
            return declared
        raise ToolchainMissing(
            label, declared,
            "it is not a file; put %s on PATH or point %s at one" % (label, ENV_NAMES[label]))
    fallback = DEFAULTS.get(label, "")
    if fallback and os.path.isfile(fallback):
        return fallback
    raise ToolchainMissing(
        label, fallback or label,
        "put mise's %s on PATH ([tools] in mise.toml), or set %s"
        % (label, ENV_NAMES[label]))


class Toolchain:
    def __init__(self, cmake, ninja, compiler="", msvc_root="", winsdk_root="", winsdk_version=""):
        self.cmake = cmake
        self.ninja = ninja
        self.compiler = compiler
        self.msvc_root = msvc_root
        self.winsdk_root = winsdk_root
        self.winsdk_version = winsdk_version
        self.values = {}
        if msvc_root:
            self.values["msvc_root"] = msvc_root
            self.values["link"] = os.path.join(msvc_root, "bin", "Hostx64", "x64", "link.exe")
            self.values["lib"] = os.path.join(msvc_root, "bin", "Hostx64", "x64", "lib.exe")
        if winsdk_root and winsdk_version:
            arch = os.path.join(winsdk_root, "bin", winsdk_version, "x64")
            self.values["rc"] = os.path.join(arch, "rc.exe")
            self.values["mt"] = os.path.join(arch, "mt.exe")
        self._environment = None

    # --- 子进程环境（给这一跑加的那两个变量）---

    def environment(self):
        """-> dict，或 POSIX 上的 None（继承）。

        VCToolsInstallDir 让 clang-cl 自己派生 MSVC 的头与库；LIB 交给直接起 link.exe 的那条链接规则
        （它不经编译器，自己派生不了三个库目录）。之外一个变量都不改。
        """
        if os.name != "nt":
            return None
        if self._environment is None:
            environment = dict(os.environ)
            environment["VCToolsInstallDir"] = self.msvc_root + os.sep
            environment["LIB"] = ";".join(self.lib_dirs())
            self._environment = environment
        return self._environment

    def lib_dirs(self):
        if not self.values:
            return []
        return [os.path.join(self.msvc_root, "lib", "x64"),
                os.path.join(self.winsdk_root, "Lib", self.winsdk_version, "ucrt", "x64"),
                os.path.join(self.winsdk_root, "Lib", self.winsdk_version, "um", "x64")]

    def compiler_args(self):
        """clang-cl 与那四个工具交给 configure 的 -D。空白处由 _wrap_arg 的约定拼。

        路径用 / 拼：CMake 把 CMAKE_RC_COMPILER 这类探测结果写进自己生成的 .cmake 文件里的 set() 时
        不做转义，一个反斜杠就是一条语法错误（\\W 是非法转义），而 Windows 自己认 / 拼的路径。
        """
        if os.name != "nt":
            return ["-DCMAKE_C_COMPILER=" + POSIX_C_COMPILER,
                    "-DCMAKE_CXX_COMPILER=" + POSIX_CXX_COMPILER]
        return [
            "-DCMAKE_C_COMPILER=" + CLANG_CL,
            "-DCMAKE_CXX_COMPILER=" + CLANG_CL,
            _wrap_arg("-DCMAKE_LINKER=" + _cmake_path(self.values["link"])),
            _wrap_arg("-DCMAKE_AR=" + _cmake_path(self.values["lib"])),
            _wrap_arg("-DCMAKE_RC_COMPILER=" + _cmake_path(self.values["rc"])),
            _wrap_arg("-DCMAKE_MT=" + _cmake_path(self.values["mt"])),
        ]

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

        extra_env 只放「这一跑额外要加/改的那几个变量」（编译缓存的 CCACHE_*）：它是加在那套环境之上的，
        不是整份环境。

        退出码归一化成**有符号**的：cmd 把某些链接失败报成 -1，而 Windows 上 GetExitCodeProcess
        交给 Python 的是 4294967295 —— 判词要写 cmd 说的那个数，不是它的无符号写法。
        """
        proc = subprocess.run(self._command_line(argv), cwd=cwd, env=self._child_env(extra_env))
        if proc.returncode > 0x7FFFFFFF:
            proc.returncode -= 0x100000000
        return proc

    def compiler_present(self):
        """-> (在不在, 判词)。Windows 上是 PATH 上的 clang-cl，POSIX 上是 g++（与 gcc 成对）。"""
        if os.name != "nt":
            found = shutil.which(POSIX_CXX_COMPILER, path=os.environ.get("PATH", "")) or ""
            if not found:
                return False, ("no %s on PATH (the POSIX pair is %s / %s)"
                               % (POSIX_CXX_COMPILER, POSIX_C_COMPILER, POSIX_CXX_COMPILER))
            self.compiler = found
            return True, found
        found = shutil.which(CLANG_CL, path=os.environ.get("PATH", "")) or ""
        if not found:
            return False, ("no %s on PATH (mise installs it as the clang in mise.toml [tools])"
                           % CLANG_CL)
        self.compiler = found
        return True, found


def _assert_value(toolchain, key, label, hint):
    path = toolchain.values.get(key, "")
    if not path or not os.path.isfile(path):
        raise ToolchainMissing(label, path or "(not resolved)", hint)


def toolchain(env=None):
    """解析全部路径与五个值并逐个确认在盘上。缺了就抛 ToolchainMissing（label + path 供调用方点名）。"""
    env = os.environ if env is None else env
    cmake = _resolve_tool("cmake", env)
    ninja = _resolve_tool("ninja", env)
    if os.name != "nt":
        return Toolchain(cmake, ninja)
    msvc_root = _msvc_root(env)
    winsdk_root, winsdk_version, winsdk_source = _winsdk_root_and_version(env)
    parsed = Toolchain(cmake, ninja, msvc_root=msvc_root, winsdk_root=winsdk_root,
                       winsdk_version=winsdk_version)
    msvc_source = ENV_NAMES["msvc_root"] if env.get(ENV_NAMES["msvc_root"]) else "vswhere"
    msvc_hint = ("the MSVC tool directory came from %s; set %s to the Visual Studio installation"
                 % (msvc_source, ENV_NAMES["msvc_root"]))
    sdk_hint = ("the Windows SDK came from %s; set %s to the Windows Kits 10 root"
                % (winsdk_source, ENV_NAMES["winsdk_root"]))
    _assert_value(parsed, "link", "MSVC link.exe", msvc_hint)
    _assert_value(parsed, "lib", "MSVC lib.exe", msvc_hint)
    _assert_value(parsed, "rc", "Windows SDK rc.exe", sdk_hint)
    _assert_value(parsed, "mt", "Windows SDK mt.exe", sdk_hint)
    return parsed
