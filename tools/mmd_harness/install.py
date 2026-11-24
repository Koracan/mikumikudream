# -*- coding: utf-8 -*-
"""MMD 安装：解析安装目录、部署采集器、逐字节还原。

解析从不猜路径；显式给了安装目录就只用那一个，没给才按候选表找。
"""
import json
import os
import shutil
import sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.dirname(TOOLS_DIR)
REPO_ROOT = os.path.dirname(TOOLS_DIR)
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.common import hashing

sha256_bytes = hashing.sha256_bytes
sha256_file = hashing.sha256_file

ENV_VAR = "MMDM_MMD_INSTALL"

SEARCH = [
    r"C:\Users\korac\Blender\MikuMikuDance",
    r"D:\Koracan\Blender\MikuMikuDance",
]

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

PLUGIN_KEYS = ("ScriptName", "StartFrame", "EndFrame", "ScriptCallSetting", "ExportFPS")

#: MMD 的保存框决定写文件的位置，按后缀守护才能逐字节还原。
GUARD_SUFFIXES = (".avi",)
#: 超过上限只记 (size, sha256)，还原不了就报出来。
GUARD_SIZE_CAP = 64 << 20
WATCH_FILE_CAP = 20000


class InstallError(RuntimeError):
    """显式给的安装用不了，或没给且没找到；错误里说清是哪一种。"""


class DeployError(RuntimeError):
    """部署或还原阶段的问题。"""


def _is_file(path):
    """真读一次：属性可能撒谎。"""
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

    def __init__(self, root, exe_name=""):
        self.root = os.path.abspath(root)
        self.exe_name = exe_name or self._pick_exe()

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

    def problems(self):
        """逐条说出不可用的原因，空列表表示可用。"""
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
        """部署前的检查：要改的那几个文件必须在。"""
        bad = list(self.problems())
        if _is_dir(self.root) and not _is_file(self.settings_ini):
            bad.append("no plugin setting %s: this MMD has never run the MMDBridge plugin, "
                       "so the collector ScriptName cannot be registered (open MMD -> MMDBridge -> plugin settings once by hand first)"
                       % self.settings_ini)
        return bad

    def identity(self):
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
    out = []
    here = os.getcwd()
    for root in SEARCH:
        out.append(("a candidate install directory", root))
    out.append(("the environment variable %s" % ENV_VAR, os.environ.get(ENV_VAR) or "<not set>"))
    out.append(("the current working directory (it can only hit when it is an MMD install)", here))
    return out


def resolve(path=None):
    """给出可用的 MmdInstall；显式给了就只用那一个，找不到时在错误里列全候选。"""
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
            install.found_via = self_label
            return install
    raise InstallError(
        "no MMD install was given and none was found (**nothing was guessed**: below is every place that was searched, "
        "in order, each with why it does not count):\n  " + "\n  ".join(tried) +
        "\nplease give one explicitly: --install <MMD dir> or set %s=<MMD dir>" % ENV_VAR)


class Deployment(object):
    """把文件装进安装目录，任何退出路径都还原成开工时的字节。

    用法：
        with Deployment(install, log) as dep:
            dep.replace(path, data)
        dep.verify()
    """

    def __init__(self, install, log=print, guard_suffixes=GUARD_SUFFIXES):
        self.install = install
        self.log = log
        self.guard_suffixes = tuple(s.lower() for s in guard_suffixes)
        self._files = {}          # 绝对路径 -> 原字节（None = 文件不存在）
        self._dir_trees = []
        self._dirs_before = set()
        self._out_before = None   # out/ 的名字清单（AVI 交接也用它）
        self._guarded = {}        # 被守护后缀的文件（.avi）-> 原字节 / None = 超限
        self._guarded_meta = {}   # 超限的那些：path -> (size, sha256)
        self._watch = {}          # 观测清单：path -> (size, mtime_ns)
        self._watch_capped = False
        self.snapshot()

    def _watch_dirs(self):
        """MMD 的保存框可能把 AVI 写进根目录下的任意子目录，输入法全角还会改文件名；
        根与 out/ 只看一层，bak / UserFile / proj 递归看。"""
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
                    dirs[:] = []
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
        """按 (大小, 修改时间) 比较，不看字节；逐字节结论看 hash_table()。"""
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

    def replace(self, path, data):
        """覆盖或新建文件，写之前记住原字节。"""
        path = os.path.abspath(path)
        self._remember(path)
        with open(path, "wb") as handle:
            handle.write(data)
        self.log("installed %s (%d bytes, sha256 %s)" % (path, len(data), sha256_bytes(data)[:16]))
        return path

    def replace_file(self, path, source):
        with open(source, "rb") as handle:
            return self.replace(path, handle.read())

    def restore(self):
        """逐字节还原；重复调用是幂等的。"""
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
        for path in self.changes()["added"]:
            if os.path.isfile(path):
                os.remove(path)
                removed.append(path)
        # 只还原被守护文件，不删新出现的（上一步已删）。
        guarded_restored = []
        for path, blob in self._guarded.items():
            if blob is None:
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

    def hash_table(self):
        """返回每个文件开工前与现在的字节哈希对照。"""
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
        """空列表 = 逐字节还原，含 MMD 自己写的那些。"""
        table = self.hash_table()
        bad = [row["path"] for row in table["files"] if not row["identical"]]
        bad += ["guarded:" + row["path"] for row in table["guarded_files"] if not row["identical"]]
        bad += table["extra_files_under_snapshot_trees"]
        bad += ["added:" + p for p in table["watch"]["added"]]
        return bad

    def unrecoverable(self):
        """还原不回去的文件：只有哈希的超限文件，以及改过却不在守护后缀里的文件。"""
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

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            self.restore()
        finally:
            bad = self.verify()
            if bad:
                self.log("the restore is not clean (%d entries): %r" % (len(bad), bad[:10]))
        return False


def ini_codec(data):
    """插件 ini 带 BOM 的 UTF-16LE；返回 (解码方式, 编码方式)。"""
    if data[:2] == b"\xff\xfe":
        return "utf-16", "utf-16"
    return "utf-16-le", "utf-16-le"


def read_plugin_settings(path):
    """只抄 [Settings] 里已有的键值。"""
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
    """只改 [Settings] 里的键，其余字节原样；按 CRLF 切拼，缺键就抛。"""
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
    """model_path / motion_path 必填：采集器会哈希它们；switches 原样进 provenance。"""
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
    tmp = destination + ".part"
    shutil.copyfile(path, tmp)
    os.replace(tmp, destination)
    return destination


__all__ = ["MmdInstall", "Deployment", "InstallError", "DeployError", "resolve",
           "sha256_bytes", "sha256_file", "patch_plugin_ini", "read_plugin_settings",
           "collector_config", "config_bytes", "copy_out", "candidates", "ENV_VAR",
           "REPO_ROOT", "COLLECTOR_FILENAME", "CONFIG_FILENAME", "HASHING_FILENAME"]
