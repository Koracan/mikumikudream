# -*- coding: utf-8 -*-
"""MMD 安装目录：解析、部署采集器、**逐字节还原**（含证据表）。

这一层只碰三类文件：

  * <MMD>/mmdbridge_scripts/  —— 采集器 + 它的伴生文件 hashing.py + 配置 json
  * <MMD>/mmdbridge_settings/<exe>.ini —— MMDBridge 插件设置（**UTF-16**，带 BOM）
  * <MMD>/out/                —— MMD 自己写 AVI 的地方（我们只删「本次跑出来的那些」）

★ 安装路径**从不猜** ★

  * 给了 --install 或 $MMDM_MMD_INSTALL ⇒ 只认它。它用不了就是 **RED**：
    报出「哪一条不满足」，**不回落**到任何别的安装（本仓其它显式路径覆盖是同一条规矩）。
  * 什么都没给 ⇒ 按下面 SEARCH 的顺序找一遍；一条都没找到就**指名拒绝**（把找过的地方列全）。

★ 还原是**逐字节**的，而且在**每一条错误路径上**都发生 ★

  Deployment 是上下文管理器，runner 把它放在 finally 里；它记住开工前每个文件的**原字节**，
  跑完（无论成不成）写回去、删掉本次**新出现**的文件与目录（包括 MMD 内嵌 Python 给
  hashing.py 生成的 __pycache__/），然后 hash_table() / verify() 给出「前后逐条哈希」的证据。
"""
import json
import os
import shutil
import sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.dirname(TOOLS_DIR)              # <repo>/tools
REPO_ROOT = os.path.dirname(TOOLS_DIR)              # <repo>
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

#: sha256 的**唯一**实现是 tools/hashing.py（ADR-0016，由 tools/check_sha256_implementations.py 挡着）。
#: 这一层不做第二个口径、也不做归一化：这里要判的就是「部署副本 == 仓库那一份」的**字节**。
sha256_bytes = hashing.sha256_bytes
sha256_file = hashing.sha256_file

#: 显式覆盖（最高、权威）。
ENV_VAR = "MMDM_MMD_INSTALL"

#: 什么都没给时的候选（按顺序找，找到一条可用的就用那条并**说清楚是哪一条**）。
SEARCH = [
    r"C:\Users\korac\Blender\MikuMikuDance",
    r"D:\Koracan\Blender\MikuMikuDance",
]

#: 装 MMDBridge 的那棵树里可能的可执行文件名（按顺序取第一个存在的）。
EXE_CANDIDATES = [
    "MikuMikuDance_CHS.exe",
    "MikuMikuDance.exe",
    "MikuMikuDance_CHT.exe",
    "MikuMikuDance_Console.exe",
]

SCRIPTS_DIRNAME = "mmdbridge_scripts"
SETTINGS_DIRNAME = "mmdbridge_settings"
OUT_DIRNAME = "out"
HASHING_FILENAME = "hashing.py"
COLLECTOR_FILENAME = "mmd_oracle_collect.py"
CONFIG_FILENAME = "mmd_oracle_collect.config.json"

#: 插件设置里我们必须写进去的那几个键。
PLUGIN_KEYS = ("ScriptName", "StartFrame", "EndFrame", "ScriptCallSetting", "ExportFPS")

#: ★ MMD 自己会写文件，而且写哪儿由**它自己的保存框**决定 ★
#: 「渲染到 AVI 文件」只可能写一个 .avi，所以带这个后缀的文件一律**逐字节**记下来，
#: 跑完如果变了就还回去 —— 否则「安装逐字节还原」在一个我们没盯住的目录里就不成立。
GUARD_SUFFIXES = (".avi",)
#: 单个被守护文件的上限；超过它只记 (size, sha256)，还原不了就**报出来**（不许静默）。
GUARD_SIZE_CAP = 64 << 20
#: 观测清单最多记多少个文件。
WATCH_FILE_CAP = 20000


class InstallError(RuntimeError):
    """解析不出可用的安装（显式给了却用不了 = RED；什么都没给且没找到 = 指名拒绝）。"""


class DeployError(RuntimeError):
    """部署/还原阶段的问题（例如插件 ini 不在 ⇒ 那台 MMD 从没跑过 MMDBridge 插件）。"""


def _is_file(path):
    """真的读一次（属性可以撒谎，见 docs/agents/test-disciplines.md §3.4）。"""
    try:
        with open(path, "rb") as handle:
            handle.read(1)
        return True
    except OSError:
        return False


def _is_dir(path):
    try:
        os.listdir(path)
        return True
    except OSError:
        return False


class MmdInstall(object):
    """一个 MMD 安装的几个固定位置 + 身份（进 run.json 的那一份）。"""

    def __init__(self, root, exe_name=""):
        self.root = os.path.abspath(root)
        self.exe_name = exe_name or self._pick_exe()

    # ---- 位置 -------------------------------------------------------------
    def _pick_exe(self):
        for name in EXE_CANDIDATES:
            if _is_file(os.path.join(self.root, name)):
                return name
        return EXE_CANDIDATES[0]

    @property
    def exe(self):
        return os.path.join(self.root, self.exe_name)

    @property
    def scripts(self):
        return os.path.join(self.root, SCRIPTS_DIRNAME)

    @property
    def settings(self):
        return os.path.join(self.root, SETTINGS_DIRNAME)

    @property
    def settings_ini(self):
        return os.path.join(self.settings, self.exe_name + ".ini")

    @property
    def out(self):
        return os.path.join(self.root, OUT_DIRNAME)

    # ---- 可用性 -----------------------------------------------------------
    def problems(self):
        """逐条说出「为什么不 usable」。空列表 = 可用。"""
        bad = []
        if not _is_dir(self.root):
            bad.append("%s is not a readable directory" % self.root)
            return bad
        if not _is_file(self.exe):
            present = [n for n in EXE_CANDIDATES if _is_file(os.path.join(self.root, n))]
            bad.append("no executable: not one of them is in %s (the names tried: %s)"
                       % (self.root, ", ".join(EXE_CANDIDATES))
                       if not present else
                       "%s exists but has no %s" % (self.root, self.exe_name))
        if not _is_file(os.path.join(self.root, "d3d9.dll")):
            bad.append("no d3d9.dll: %s is not an MMDBridge install (its hook lives in that file)"
                       % self.root)
        if not _is_dir(self.scripts):
            bad.append("no %s/: the MMDBridge capture script directory is not there" % SCRIPTS_DIRNAME)
        return bad

    def deploy_problems(self):
        """部署前的检查（比 usable 更细：我们要改的那几个文件必须在）。"""
        bad = list(self.problems())
        if _is_dir(self.root) and not _is_file(self.settings_ini):
            bad.append("no plugin setting %s: this MMD has never run the MMDBridge plugin, "
                       "so the collector ScriptName cannot be registered (open MMD -> MMDBridge -> plugin settings once by hand first)"
                       % self.settings_ini)
        return bad

    # ---- 身份 -------------------------------------------------------------
    def identity(self):
        """「这一份 run.json 是关于哪一份安装的」：路径 + 我们真读到的字节的 sha256。"""
        ident = {"root": self.root, "exe_name": self.exe_name,
                 "exe_path": self.exe, "d3d9_path": os.path.join(self.root, "d3d9.dll")}
        for key, path in (("exe_sha256", ident["exe_path"]),
                          ("mmdbridge_d3d9_sha256", ident["d3d9_path"])):
            try:
                ident[key] = sha256_file(path)
            except OSError:
                ident[key] = None
        return ident


def candidates():
    """什么都没给时找过的**全部**候选（按顺序；每条都带存在/不存在，供拒绝理由逐条打印）。"""
    out = []
    here = os.getcwd()
    for root in SEARCH:
        out.append(("a candidate install directory", root))
    out.append(("the environment variable %s" % ENV_VAR, os.environ.get(ENV_VAR) or "<not set>"))
    out.append(("the current working directory (it can only hit when it is an MMD install)", here))
    return out


def resolve(path=None):
    """给出一个可用的 MmdInstall，或在**指名**的错误里说清楚为什么给不出来。

    path 为 None 时才看环境变量与候选表；显式给了（参数或环境变量）就**只看它**。
    """
    explicit = path or os.environ.get(ENV_VAR) or None
    if explicit:
        install = MmdInstall(explicit)
        bad = install.problems()
        if bad:
            raise InstallError(
                "the explicitly given MMD install is unusable (**no fallback** to any other install): %s\n  - %s\n"
                "the value comes from: %s" % (explicit, "\n  - ".join(bad),
                               "the --install argument" if path else "$%s" % ENV_VAR))
        return install
    tried = []
    for label, root in candidates():
        if root in ("<not set>", None) or not root:
            tried.append("%s: %s" % (label, root))
            continue
        install = MmdInstall(root)
        bad = install.problems()
        tried.append("%s: %s -> %s" % (label, root, "usable" if not bad else ", ".join(bad)))
        if not bad:
            self_label = label
            install.found_via = self_label        # 说清楚是哪一条候选命中的，不猜
            return install
    raise InstallError(
        "no MMD install was given and none was found (**nothing was guessed**: below is every place that was searched, "
        "in order, each with why it does not count):\n  " + "\n  ".join(tried) +
        "\nplease give one explicitly: --install <MMD dir> or set %s=<MMD dir>" % ENV_VAR)


# ------------------------------------------------------------------ 部署 / 还原
class Deployment(object):
    """把文件装进安装目录，并在**任何**退出路径上把它还原成开工时的样子。

    用法：
        with Deployment(install, log) as dep:
            dep.replace(dep.install.scripts + "\\mmd_oracle_collect.py", data)
        dep.verify()        # 还原之后逐条核
    """

    def __init__(self, install, log=print, guard_suffixes=GUARD_SUFFIXES):
        self.install = install
        self.log = log
        self.guard_suffixes = tuple(s.lower() for s in guard_suffixes)
        self._files = {}          # 绝对路径 -> 原字节（None = 当时不存在）
        self._dir_trees = []      # 逐字节记账的目录
        self._dirs_before = set()
        self._out_before = None   # out/ 的名字清单（AVI 交接也用它）
        self._guarded = {}        # 被守护后缀的文件（.avi）-> 原字节 / None = 超限
        self._guarded_meta = {}   # 超限的那些：path -> (size, sha256)
        self._watch = {}          # 观测清单：path -> (size, mtime_ns)
        self._watch_capped = False
        self.snapshot()

    # ---- 记账 -------------------------------------------------------------
    def _watch_dirs(self):
        """MMD 自己会写的地方。

        ★ 为什么要有这一层 ★：安装目录里**我们装进去的那几个文件**远不是一次运行会碰到的全部 ——
        MMD 的「渲染到 AVI 文件」写哪儿由它自己的保存框决定，而那个框的文件名是 DirectUI 元素，
        输入法在中文态会把路径换成全角（实测落到 <MMD>/bak/<某个子目录>/C：、Users、…avi）。
        所以：安装根与 out/ 只看这一层，bak / UserFile / proj 递归看。
        """
        root = self.install.root
        dirs = [(root, False), (self.install.out, False)]
        for name in ("bak", "UserFile", "proj"):
            dirs.append((os.path.join(root, name), True))
        return dirs

    def _iter_watched(self):
        for tree, recursive in self._watch_dirs():
            if not _is_dir(tree):
                continue
            for base, dirs, files in os.walk(tree):
                if not recursive:
                    dirs[:] = []          # 只看这一层
                for name in files:
                    yield os.path.join(base, name)

    def snapshot(self):
        """开工前：部署目标逐字节；MMD 可能写的地方记名字/大小/时间；被守护后缀逐字节。"""
        for tree in (self.install.scripts, self.install.settings):
            if not _is_dir(tree):
                self._dir_trees.append((tree, False))
                continue
            self._dir_trees.append((tree, True))
            for base, dirs, files in os.walk(tree):
                for name in dirs:
                    self._dirs_before.add(os.path.join(base, name))
                for name in files:
                    full = os.path.join(base, name)
                    with open(full, "rb") as handle:
                        self._files[full] = handle.read()
        self._out_before = set(os.listdir(self.install.out)) if _is_dir(self.install.out) else set()

        for base, dirs, files in os.walk(self.install.root):
            for name in files:
                if not name.lower().endswith(self.guard_suffixes):
                    continue
                full = os.path.join(base, name)
                try:
                    size = os.path.getsize(full)
                except OSError:
                    continue
                if size > GUARD_SIZE_CAP:
                    self._guarded[full] = None
                    self._guarded_meta[full] = (size, sha256_file(full))
                    self.log("the guarded file is over %d bytes, so only its hash is recorded and the bytes are not kept: %s (%d bytes)"
                             % (GUARD_SIZE_CAP, full, size))
                else:
                    with open(full, "rb") as handle:
                        self._guarded[full] = handle.read()

        for full in self._iter_watched():
            if len(self._watch) >= WATCH_FILE_CAP:
                self._watch_capped = True
                break
            try:
                st = os.stat(full)
            except OSError:
                continue
            self._watch[full] = (st.st_size, st.st_mtime_ns)

    def changes(self):
        """开工到现在，被观测的地方**多了 / 改了 / 少了**哪些文件（名字级，开销很小）。

        比的是 (大小, 修改时间)，**不是字节** —— 所以被守护后缀的文件被还回去之后仍然会出现在
        modified 里（时间戳变成了还原那一刻）。它到底是不是逐字节回去了，看 hash_table() 的
        guarded_files 逐条 identical；两件事分开报，不互相冒充。
        """
        added, modified, removed = [], [], []
        for path, (size, mtime) in self._watch.items():
            if not os.path.exists(path):
                removed.append(path)
                continue
            st = os.stat(path)
            if (st.st_size, st.st_mtime_ns) != (size, mtime):
                modified.append(path)
        for path in self._iter_watched():
            if path not in self._watch:
                added.append(path)
        return {"added": sorted(set(added)), "modified": sorted(set(modified)),
                "removed": sorted(removed), "watched": len(self._watch),
                "capped": self._watch_capped}

    def _remember(self, path):
        path = os.path.abspath(path)
        if path in self._files:
            return
        if os.path.exists(path):
            with open(path, "rb") as handle:
                self._files[path] = handle.read()
        else:
            self._files[path] = None

    # ---- 写 ---------------------------------------------------------------
    def replace(self, path, data):
        """覆盖（或新建）一个文件；写之前先把原字节记住。"""
        path = os.path.abspath(path)
        self._remember(path)
        with open(path, "wb") as handle:
            handle.write(data)
        self.log("installed %s (%d bytes, sha256 %s)" % (path, len(data), sha256_bytes(data)[:16]))
        return path

    def replace_file(self, path, source):
        with open(source, "rb") as handle:
            return self.replace(path, handle.read())

    # ---- 还 ---------------------------------------------------------------
    def restore(self):
        """逐字节还原。**幂等**：再跑一次什么都不做（除了把新出现的东西再删一遍）。"""
        restored, removed = [], []
        for path, blob in self._files.items():
            if blob is None:
                if os.path.exists(path):
                    os.remove(path)
                    removed.append(path)
            else:
                try:
                    current = open(path, "rb").read()
                except OSError:
                    current = None
                if current != blob:
                    with open(path, "wb") as handle:
                        handle.write(blob)
                    restored.append(path)
        # 本次新出现的文件（含 MMD 内嵌 Python 生成的 __pycache__/*.pyc）
        for tree, existed in self._dir_trees:
            if not existed or not _is_dir(tree):
                continue
            for base, dirs, files in os.walk(tree, topdown=False):
                for name in files:
                    full = os.path.join(base, name)
                    if full not in self._files:
                        os.remove(full)
                        removed.append(full)
                for name in dirs:
                    full = os.path.join(base, name)
                    if full not in self._dirs_before and not os.listdir(full):
                        os.rmdir(full)
                        removed.append(full)
        # MMD 自己写的那些：观测清单里**多出来**的文件一律删掉（它本来不在场）
        for path in self.changes()["added"]:
            if os.path.isfile(path):
                os.remove(path)
                removed.append(path)
        # 被守护后缀（.avi）：字节变了就还回去。★ 只还，不删 —— 新出现的那种已经被上一步删掉了 ★
        guarded_restored = []
        for path, blob in self._guarded.items():
            if blob is None:                       # 超限：只能报，不能还（unrecoverable 会说）
                continue
            if not os.path.exists(path):
                with open(path, "wb") as handle:
                    handle.write(blob)
                guarded_restored.append(path)
                continue
            try:
                current = open(path, "rb").read()
            except OSError:
                current = None
            if current != blob:
                with open(path, "wb") as handle:
                    handle.write(blob)
                guarded_restored.append(path)
        if restored:
            self.log("restored %d files" % len(restored))
        if guarded_restored:
            self.log("handed back %d files guarded by suffix (%s)"
                     % (len(guarded_restored), ", ".join(os.path.basename(p) for p in guarded_restored[:3])))
        if removed:
            self.log("deleted the %d files that appeared this time" % len(removed))
        return {"restored": restored, "removed": removed, "guarded_restored": guarded_restored}

    # ---- 证据 -------------------------------------------------------------
    def hash_table(self):
        """逐条「开工前 / 现在」的哈希表 —— 这就是「还原成逐字节」的那张证据。"""
        rows = []
        for path in sorted(self._files):
            blob = self._files[path]
            before = {"present": blob is not None,
                      "size": None if blob is None else len(blob),
                      "sha256": None if blob is None else sha256_bytes(blob)}
            if os.path.exists(path):
                with open(path, "rb") as handle:
                    now = handle.read()
                after = {"present": True, "size": len(now), "sha256": sha256_bytes(now)}
            else:
                after = {"present": False, "size": None, "sha256": None}
            rows.append({"path": path, "before": before, "after": after,
                         "identical": before == after})
        extra = []
        for tree, existed in self._dir_trees:
            if not existed or not _is_dir(tree):
                continue
            for base, dirs, files in os.walk(tree):
                for name in files:
                    full = os.path.join(base, name)
                    if full not in self._files:
                        extra.append(full)
        out_extra = []
        if _is_dir(self.install.out):
            out_extra = sorted(set(os.listdir(self.install.out)) - self._out_before)
        guarded_rows = []
        for path in sorted(self._guarded):
            blob = self._guarded[path]
            meta = self._guarded_meta.get(path)
            before = {"present": True,
                      "size": len(blob) if blob is not None else meta[0],
                      "sha256": sha256_bytes(blob) if blob is not None else meta[1]}
            if os.path.exists(path):
                with open(path, "rb") as handle:
                    now = handle.read()
                after = {"present": True, "size": len(now), "sha256": sha256_bytes(now)}
            else:
                after = {"present": False, "size": None, "sha256": None}
            guarded_rows.append({"path": path, "before": before, "after": after,
                                 "identical": before == after,
                                 "bytes_kept": blob is not None})
        changes = self.changes()
        return {"files": rows,
                "guarded_files": guarded_rows,
                "watch": changes,
                "extra_files_under_snapshot_trees": sorted(extra),
                "extra_files_in_out": out_extra,
                "out_listing_before": sorted(self._out_before),
                "out_listing_after": sorted(os.listdir(self.install.out))
                if _is_dir(self.install.out) else None}

    def verify(self):
        """还原彻底与否的判据：空列表 = 逐字节还原（含 MMD 自己写的那些）。"""
        table = self.hash_table()
        bad = [row["path"] for row in table["files"] if not row["identical"]]
        bad += ["guarded:" + row["path"] for row in table["guarded_files"] if not row["identical"]]
        bad += table["extra_files_under_snapshot_trees"]
        bad += ["added:" + p for p in table["watch"]["added"]]
        return bad

    def unrecoverable(self):
        """还原不回去的那些 —— **要报，不许静默**。

        两种：超过 GUARD_SIZE_CAP 而被守护后缀的文件（只有哈希），以及被改过却不在守护后缀里的文件
        （例如 MMD 的保存框把名字写歪成别的扩展名）。
        """
        out = []
        for path, (size, digest) in sorted(self._guarded_meta.items()):
            if not os.path.exists(path):
                out.append({"path": path, "why": "it was deleted and the bytes were not kept"})
            elif sha256_file(path) != digest:
                out.append({"path": path, "why": "the content changed and, being over %d bytes, the original bytes were not kept" % GUARD_SIZE_CAP})
        for path in self.changes()["modified"]:
            if path not in self._guarded:
                out.append({"path": path, "why": "it changed after the run, but it is not in the guarded suffixes (%s)"
                            % ", ".join(self.guard_suffixes)})
        return out

    # ---- 上下文 -----------------------------------------------------------
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            self.restore()
        finally:
            bad = self.verify()
            if bad:
                self.log("★ the restore is not clean (%d entries): %r" % (len(bad), bad[:10]))
        return False


# ------------------------------------------------------------------ 插件 ini（UTF-16）
def ini_codec(data):
    """MMD 的插件 ini 是带 BOM 的 UTF-16LE。返回 (解码方式, 编码方式)。"""
    if data[:2] == b"\xff\xfe":
        return "utf-16", "utf-16"
    return "utf-16-le", "utf-16-le"


def read_plugin_settings(path):
    """读 <exe>.ini 的 [Settings]（不猜：只抄文件里已有的键值）。"""
    with open(path, "rb") as handle:
        data = handle.read()
    dec, _enc = ini_codec(data)
    got = {}
    in_settings = False
    for line in data.decode(dec).split("\r\n"):
        if line.startswith("[") and line.endswith("]"):
            in_settings = (line == "[Settings]")
            continue
        if in_settings and "=" in line:
            key, value = line.split("=", 1)
            got[key] = value
    return got


def patch_plugin_ini(data, settings, required=PLUGIN_KEYS):
    """把 [Settings] 里的几个键改成我们要的值，**其余字节原样**。

    ★ 行尾是 CRLF（MMD 写的），所以按 CRLF 切、按 CRLF 拼；键不在 [Settings] 里 ⇒ 抛，
    绝不在别的段里瞎写（那份 ini 的其它段是 MMD 自己的本地化/编码设置）。
    """
    dec, enc = ini_codec(data)
    text = data.decode(dec)
    lines = text.split("\r\n")
    out, in_settings, seen = [], False, set()
    for line in lines:
        if line.startswith("[") and line.endswith("]"):
            in_settings = (line == "[Settings]")
            out.append(line)
            continue
        if in_settings and "=" in line:
            key = line.split("=", 1)[0]
            if key in settings:
                out.append("%s=%s" % (key, settings[key]))
                seen.add(key)
                continue
        out.append(line)
    missing = [k for k in required if k not in seen]
    if missing:
        raise DeployError("the [Settings] of the plugin ini lacks these keys: %s -- not writing (was MMDBridge ever configured?)"
                          % ", ".join(missing))
    return ("\r\n".join(out)).encode(enc)


def collector_config(output_dir, sample, model, motion, switches, operator, note,
                     mmdbridge_version="1.2.4",
                     mmd_version="MikuMikuDance v9.32 x64 (MMDBridge build)",
                     physics_reset=True):
    """采集器配置。model_path / motion_path 是**必填**：采集器会把两者的 sha256 写进 provenance。

    switches 会被采集器**原样**抄进 provenance（它不猜），所以这里写的是我们真的做了什么。
    """
    return {
        "output_dir": os.path.abspath(output_dir),
        "sample": sample,
        "model_path": os.path.abspath(model),
        "motion_path": os.path.abspath(motion),
        "objects": [0],
        "bones": "all",
        "matrix_layout": "dump_bones",
        "vertices": "none",
        "vertex_buffers": "all",
        "switches": dict(switches),
        "operator": operator,
        "mmdbridge_version": mmdbridge_version,
        "mmd_version": mmd_version,
        "physics_reset": bool(physics_reset),
        "notes": note,
    }


def config_bytes(config):
    return json.dumps(config, ensure_ascii=False, indent=2).encode("utf-8")


def copy_out(path, destination):
    """把安装目录里的产物搬出来（然后从安装里删掉，见 Deployment.restore 的 out/ 那一手）。"""
    tmp = destination + ".part"
    shutil.copyfile(path, tmp)
    os.replace(tmp, destination)
    return destination


#: 桌面锁 + 真输入的说明在这里被引用，免得读者去翻 runner：
#: 见 desktop_lock.DesktopLock 与 runner.drive_avi_export()。
__all__ = ["MmdInstall", "Deployment", "InstallError", "DeployError", "resolve",
           "sha256_bytes", "sha256_file", "patch_plugin_ini", "read_plugin_settings",
           "collector_config", "config_bytes", "copy_out", "candidates", "ENV_VAR",
           "REPO_ROOT", "COLLECTOR_FILENAME", "CONFIG_FILENAME", "HASHING_FILENAME"]
