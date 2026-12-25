"""工具链路径的唯一实现：cmake / ninja / clang / clang++，以及 Windows 的 MSVC 与 SDK 根，每次 configure 当场解析。

两个平台都用 GNU 前端的 clang/clang++；Windows 从 VCToolsInstallDir、LIB 与补进 PATH 的工具目录找 MSVC
头文件与工具，SDK 从注册表认；CMake 由 PATH 上的 lld-link 与 llvm-ar 链接和归档。
configure 前把根与工具解析出来，缺一个就点名失败。

解析顺序：PATH、显式覆盖、VS 自带兜底。configure 与 build 仍是两个进程、两个退出码。
"""
import os
import shutil
import subprocess

try:
    import winreg
except ImportError:
    winreg = None

#: 只有 PATH 与显式覆盖都找不到时才用的兜底。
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

#: VS Installer 的固定落点，不在 PATH 上。
VSWHERE = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
VSWHERE_COMPONENT = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"

CLANG = "clang"
CLANGXX = "clang++"


class ToolchainMissing(Exception):

    def __init__(self, label, path, hint=""):
        message = '%s was not found: "%s"' % (label, path)
        if hint:
            message += " (%s)" % hint
        super().__init__(message)
        self.label = label
        self.path = path
        self.hint = hint


def _wrap_arg(arg):
    """含空格的补引号，调用方已带引号的原样过。

    不能改用 argv list：list2cmdline 会转义调用方写下的内层引号，cmake 与 cl 都不认那个写法。
    """
    if '"' in arg or " " not in arg:
        return arg
    return '"%s"' % arg


def _cmake_path(path):
    return path.replace("\\", "/")


def define(name, value):
    """Windows 上值包在引号里；POSIX 上多一个引号就会成为路径的一部分。"""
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
    """读不到（键不在、没权限、不是 Windows）一律给空串。"""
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
    """-> [(根, 来源)]；KitsRoot10 是主来源，WOW6432Node 那条是第二来源。"""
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
    """-> 版本串或空；bin 与 Include 三样都在才算。

    只按数字取最高会挑到只有工具、没有头文件的旧目录。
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
    declared = env.get(ENV_NAMES[label], "")
    if declared:
        if os.path.isfile(declared):
            return declared
        raise ToolchainMissing(
            label, declared,
            "it is not a file; put %s on PATH or point %s at one" % (label, ENV_NAMES[label]))
    found = resolve_executable(label, env)
    if found:
        return found
    fallback = DEFAULTS.get(label, "")
    if fallback and os.path.isfile(fallback):
        return fallback
    raise ToolchainMissing(
        label, fallback or label,
        "put mise's %s on PATH ([tools] in mise.toml), or set %s"
        % (label, ENV_NAMES[label]))


def _same_file(first, second):
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def _same_bytes(first, second):
    try:
        if os.path.getsize(first) != os.path.getsize(second):
            return False
        with open(first, "rb") as left, open(second, "rb") as right:
            while True:
                chunk = left.read(1 << 16)
                if not chunk:
                    return True
                if chunk != right.read(1 << 16):
                    return False
    except OSError:
        return False


def _is_mise_shim(path, mise):
    if not path or not mise:
        return False
    if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(mise)):
        return False
    if _same_file(path, mise):
        return True
    launcher = os.path.join(os.path.dirname(mise),
                            "mise-shim.exe" if os.name == "nt" else "mise-shim")
    return _same_file(path, launcher) or _same_bytes(path, launcher)


def _mise_which(name, mise, env):
    if not mise:
        return ""
    try:
        proc = subprocess.run([mise, "which", name], env=dict(env), capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if proc.returncode != 0:
        return ""
    lines = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def _next_non_shim(name, env, mise):
    for directory in (env.get("PATH", "") or "").split(os.pathsep):
        if not directory:
            continue
        found = shutil.which(name, path=directory)
        if found and not _is_mise_shim(found, mise):
            return found
    return ""


def resolve_executable(name, env=None):
    """Resolve one executable past mise shims."""
    env = os.environ if env is None else env
    found = shutil.which(name, path=env.get("PATH", ""))
    if not found:
        return ""
    mise = shutil.which("mise", path=env.get("PATH", ""))
    if not _is_mise_shim(found, mise):
        return found
    resolved = _mise_which(name, mise, env)
    if resolved and os.path.isfile(resolved) and not _is_mise_shim(resolved, mise):
        return resolved
    return _next_non_shim(name, env, mise)


class Toolchain:
    def __init__(self, cmake, ninja, compiler="", msvc_root="", winsdk_root="", winsdk_version="",
                 compilers=None, environ=None):
        self.cmake = cmake
        self.ninja = ninja
        self.compiler = compiler
        self.compilers = dict(compilers or {})
        if compiler and CLANGXX not in self.compilers:
            self.compilers[CLANGXX] = compiler
        self.msvc_root = msvc_root
        self.winsdk_root = winsdk_root
        self.winsdk_version = winsdk_version
        self._environ = dict(os.environ if environ is None else environ)
        self.values = {}
        if msvc_root:
            self.values["msvc_root"] = msvc_root
            self.values["link"] = os.path.join(msvc_root, "bin", "Hostx64", "x64", "link.exe")
        if winsdk_root and winsdk_version:
            arch = os.path.join(winsdk_root, "bin", winsdk_version, "x64")
            self.values["rc"] = os.path.join(arch, "rc.exe")
            self.values["mt"] = os.path.join(arch, "mt.exe")
        self._environment = None

    def environment(self):
        """Directories of the resolved tools lead PATH so a shim cannot shadow them again."""
        if self._environment is None:
            environment = dict(self._environ)
            if os.name == "nt":
                environment["VCToolsInstallDir"] = self.msvc_root + os.sep
                environment["LIB"] = ";".join(self.lib_dirs())
            tool_paths = [self.cmake, self.ninja, self.compilers.get(CLANG, ""),
                          self.compilers.get(CLANGXX, ""), self.values.get("link", ""),
                          self.values.get("rc", "")]
            tool_dirs = []
            for path in tool_paths:
                if not path:
                    continue
                directory = os.path.dirname(path)
                if directory and directory not in tool_dirs:
                    tool_dirs.append(directory)
            existing = environment.get("PATH", "")
            environment["PATH"] = os.pathsep.join(
                tool_dirs + ([existing] if existing else []))
            self._environment = environment
        return self._environment

    def lib_dirs(self):
        if not self.values:
            return []
        return [os.path.join(self.msvc_root, "lib", "x64"),
                os.path.join(self.winsdk_root, "Lib", self.winsdk_version, "ucrt", "x64"),
                os.path.join(self.winsdk_root, "Lib", self.winsdk_version, "um", "x64")]

    def compiler_args(self):
        """clang/clang++ 与 Windows 的根、SDK 工具交给 configure 的 -D。

        路径用 / 拼：CMake 写 set() 不转义反斜杠，反斜杠在它生成的 .cmake 里是非法转义。
        """
        args = [
            "-DCMAKE_C_COMPILER=" + _cmake_path(self.compilers.get(CLANG) or CLANG),
            "-DCMAKE_CXX_COMPILER=" + _cmake_path(self.compilers.get(CLANGXX) or CLANGXX),
        ]
        if os.name != "nt":
            return args
        return args + [
            _wrap_arg("-DMMDM_MSVC_ROOT=" + _cmake_path(self.values["msvc_root"])),
            _wrap_arg("-DCMAKE_RC_COMPILER=" + _cmake_path(self.values["rc"])),
            _wrap_arg("-DCMAKE_MT=" + _cmake_path(self.values["mt"])),
        ]


    def _command_line(self, argv):
        argv = [str(item) for item in argv]
        if os.name != "nt":
            return argv
        return " ".join(_wrap_arg(arg) for arg in argv)

    def _child_env(self, extra_env):
        env = dict(self.environment())
        env.update(extra_env or {})
        return env

    def run(self, argv, cwd=None, extra_env=None, capture=False):
        """在编译器环境里跑一条命令；输出默认原样透传，capture=True 时收进返回值。

        extra_env 只加少数几个变量。退出码归一化成有符号：cmd 报 -1，GetExitCodeProcess 给的是 4294967295。
        """
        kwargs = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace"} \
            if capture else {}
        proc = subprocess.run(self._command_line(argv), cwd=cwd, env=self._child_env(extra_env),
                              **kwargs)
        if proc.returncode > 0x7FFFFFFF:
            proc.returncode -= 0x100000000
        return proc

    def compiler_present(self):
        """-> (在不在, 判词)；两个平台都看 PATH 上的 clang 与 clang++。"""
        found = {}
        for name in (CLANG, CLANGXX):
            found[name] = self.compilers.get(name) or resolve_executable(name, self._environ)
            if not found[name]:
                return False, ("no %s on PATH (the compiler pair is %s / %s)"
                               % (name, CLANG, CLANGXX))
        self.compilers.update(found)
        self.compiler = found[CLANGXX]
        return True, self.compiler


def _assert_value(toolchain, key, label, hint):
    path = toolchain.values.get(key, "")
    if not path or not os.path.isfile(path):
        raise ToolchainMissing(label, path or "(not resolved)", hint)


def toolchain(env=None):
    """解析并逐个确认在盘上；缺了抛 ToolchainMissing（带 label + path）。"""
    env = os.environ if env is None else env
    cmake = _resolve_tool("cmake", env)
    ninja = _resolve_tool("ninja", env)
    compilers = {name: resolve_executable(name, env) for name in (CLANG, CLANGXX)}
    if os.name != "nt":
        return Toolchain(cmake, ninja, compilers=compilers, environ=env)
    msvc_root = _msvc_root(env)
    winsdk_root, winsdk_version, winsdk_source = _winsdk_root_and_version(env)
    parsed = Toolchain(cmake, ninja, msvc_root=msvc_root, winsdk_root=winsdk_root,
                       winsdk_version=winsdk_version, compilers=compilers, environ=env)
    msvc_source = ENV_NAMES["msvc_root"] if env.get(ENV_NAMES["msvc_root"]) else "vswhere"
    msvc_hint = ("the MSVC tool directory came from %s; set %s to the Visual Studio installation"
                 % (msvc_source, ENV_NAMES["msvc_root"]))
    sdk_hint = ("the Windows SDK came from %s; set %s to the Windows Kits 10 root"
                % (winsdk_source, ENV_NAMES["winsdk_root"]))
    _assert_value(parsed, "link", "MSVC link.exe", msvc_hint)
    _assert_value(parsed, "rc", "Windows SDK rc.exe", sdk_hint)
    _assert_value(parsed, "mt", "Windows SDK mt.exe", sdk_hint)
    return parsed
