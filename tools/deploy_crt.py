#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""VC++ 运行库 app-local（票 04）：让没装 VC++ Redistributable 的机器也能跑。

## 分发依据（出处，不是「别人都这么干」）

  * Microsoft 的可分发条件与 app-local 部署走查：
    <https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files>
    要点三条：可分发文件**只**限 [VS]\\VC\\redist 下的那一份、**不许修改**、**不许**带
    debug_nonredist；同一条规则允许把运行库放进应用自己的文件夹（app-local）。
  * 本机实测与票面写的那条路径**不一致**，以实测为准 （票 04 自己说了「以 %VCToolsRedistDir%
    下实际存在的那份为准」）：
      - 票面写 x64\Microsoft.VC143.CRT\；
      - 本机 %VCToolsRedistDir% = ...\VC\Redist\MSVC\14.51.36231\，它下面只有
        x64\Microsoft.VC145.CRT\（VC143.CRT 只存在于 14.44.35112\ 里）；
      - 工具链是 14.51.36231 ⇒ VC145 才是与它配套的那一份，用 VC143 就是**拿旧运行库去配新工具集**。
    本文件把「来自哪个目录」连同 sha256 一起写进包内清单，并打印在日志里。
  * **版本规则**：重新分发的运行库必须**不旧于**工具集（主版本相同、次版本不低于）。判据是运行库自己的
    VERSIONINFO FileVersion（14.51.36247.0）与工具集的目录名（14.51.36231）对账 —— **两条独立来源**，
    不是拿我们的期望去比我们的期望。
  * **接手责任**（写进 docs/build/portable.md，别让它变成一句没人知道的口头约定）：没有安装器，
    这些 DLL 的维护与安全更新由**发布者**承担 —— 每次换工具链都要重新取一份。
  * **若将来许可收紧**：如实改成「要求用户安装 VC++ Redistributable」，写进包内说明与 spec，
    **不许假装便携**。

## 全包只留一份 CRT

官方 embeddable CPython 包**自己就带着** vcruntime140.dll / vcruntime140_1.dll（实测 14.42.34438.0，
比工具集那份旧）。exe 旁再放一份，两个**同名不同副本不可能都加载** ⇒ 全包只保留版本**更新**的那一份
（与工具集匹配的那一份），其余删掉，并断言「每个具体文件名恰好一份」。

## 用法

    <python> tools/deploy_crt.py --print-info
    <python> tools/deploy_crt.py --collect-into <暂存目录>
    <python> tools/deploy_crt.py --dedupe <已组装的目录>
    <python> tools/deploy_crt.py --self-test
"""
import argparse
import fnmatch
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import portable_common as common   # noqa: E402
import python_embed                # noqa: E402 —— DLL 的 VERSIONINFO 只有那一处实现

REDIST_ENV = "VCToolsRedistDir"
CACHE = "build/CMakeCache.txt"


class CrtUnavailable(Exception):
    """找不到可分发的 CRT 目录（没装 VS / 没有 Redist）⇒ **响亮 skip**（原因 + 全部候选 + 取回途径）。"""


def build_cache_path(root=common.REPO_ROOT):
    return os.path.join(root, CACHE.replace("/", os.sep))


def read_cache_entry(key, root=common.REPO_ROOT):
    path = build_cache_path(root)
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip()
    return None


def tool_path(root=common.REPO_ROOT):
    """构建真的用过的那条 MSVC 工具路径。

    先看 link.exe：编译器换成 clang-cl 之后 CMAKE_CXX_COMPILER 是 PATH 上的 shim，不在 VS 里，
    而链接器仍然是 <VS>\\VC\\Tools\\MSVC\\<版本>\\bin\\Hostx64\\x64\\link.exe —— 它才是
    「这一次构建用的是哪一套工具集」的那条路径。没有它才退回编译器路径（cl 的年月里编译器就在那里）。
    """
    return cache_entry("CMAKE_LINKER", root) or cache_entry("CMAKE_CXX_COMPILER", root)


def cache_entry(name, root=common.REPO_ROOT):
    """CMakeCache 里某一项的值，不关心它记成哪种 TYPE（:FILEPATH / :UNINITIALIZED / :STRING 都在用）。"""
    path = build_cache_path(root)
    if not os.path.isfile(path):
        return None
    prefix = name + ":"
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(prefix):
                return line.split("=", 1)[1].strip()
    return None


def toolset_version(root=common.REPO_ROOT):
    """工具集版本（例如 14.51.36231）：从构建真的用过的那条工具路径里读。

    为什么不用 _MSC_VER：那是「编译器自称的版本」（19.51），与 Redist 目录名（14.51）不是同一套编号；
    而**目录名**才是「这一份运行库配哪一套工具集」的写法。同一条路径构建入口也用它（同源）。
    """
    if not common.IS_WINDOWS:
        return None
    compiler = tool_path(root)
    if not compiler:
        return None
    parts = compiler.replace("\\", "/").split("/")
    for index, part in enumerate(parts):
        if part.lower() == "msvc" and index + 1 < len(parts):
            return parts[index + 1]
    return None


def vs_root_from_compiler(root=common.REPO_ROOT):
    compiler = tool_path(root)
    if not compiler:
        return None
    parts = compiler.replace("\\", "/").split("/")
    for index, part in enumerate(parts):
        if part.lower() == "vc" and index + 2 < len(parts) and parts[index + 1].lower() == "tools":
            return "/".join(parts[:index])
    return None


def redist_version_dirs(root=common.REPO_ROOT):
    """Redist 的候选版本目录，每项是（标签, 路径），顺序 = 查找顺序。

    ① $VCToolsRedistDir（显式 / 装了 VS 的会话里就有的那一条，**权威**）
    ② 从构建用的编译器路径推出的 <VS>/VC/Redist/MSVC/<版本>（优先与工具集**同名**的那个，再退回
       版本号最大的那几个）—— 理由：%VCToolsRedistDir% 只在 vcvars 的会话里才有，单独跑打包脚本时
       它是空的，而「随手用别的那一份」正是本票要防的错。
    """
    found = []
    declared = os.environ.get(REDIST_ENV)
    if declared:
        found.append(("$%s (given explicitly)" % REDIST_ENV, declared))
    vs_root = vs_root_from_compiler(root)
    if vs_root:
        base = os.path.join(vs_root.replace("/", os.sep), "VC", "Redist", "MSVC")
        if os.path.isdir(base):
            versions = sorted(os.listdir(base), reverse=True)
            toolset = toolset_version(root)
            if toolset and toolset in versions:
                versions.remove(toolset)
                versions.insert(0, toolset)
            for version in versions:
                found.append(("%s (derived from the build's MSVC tool path)" % version,
                              os.path.join(base, version)))
    return found


def crt_dirs(root=common.REPO_ROOT):
    """CRT 目录候选：<Redist 版本目录>/x64/Microsoft.VC*CRT。"""
    found = []
    for label, version_dir in redist_version_dirs(root):
        base = os.path.join(version_dir, "x64")
        if not os.path.isdir(base):
            found.append((label, base))
            continue
        names = sorted(name for name in os.listdir(base)
                       if name.lower().startswith("microsoft.vc") and name.lower().endswith("crt"))
        for name in names:
            found.append(("%s -> %s" % (label, name), os.path.join(base, name)))
    return found


def render_candidates(cands):
    return "; ".join("%s -> %s%s" % (label, path, "(exists)" if os.path.isdir(path) else "(missing)")
                     for label, path in cands)


def require_crt_dir(root=common.REPO_ROOT):
    """挑一个可用的 CRT 目录；一个都没有就抛 CrtUnavailable（**响亮 skip**）。"""
    cands = crt_dirs(root)
    toolset = toolset_version(root)
    for label, path in cands:
        if not os.path.isdir(path):
            continue
        if all(os.path.isfile(os.path.join(path, name)) for name in common.CRT_FILES):
            return path, label, cands, toolset
    raise CrtUnavailable(
        "[SKIP] no VC++ runtime directory that can be distributed app-local was found (ticket 04) -- it is a (b)-class **toolchain** item, "
        "it is only there once VS is installed and something has been built.\n"
        "  candidates searched (in lookup order): %s\n"
        "  all 5 of these files have to be there: %s\n"
        "  the toolset version (from %s): %s\n"
        "  fetch back with: install Visual Studio (with the C++ desktop workload), or set %s=<...\\VC\\Redist\\MSVC\\version directory>\n"
        "  source and conditions: %s"
        % (render_candidates(cands), ", ".join(common.CRT_FILES), CACHE, toolset or "(unreadable)",
           REDIST_ENV, common.REDIST_DOC_URL))


def file_versions(crt_dir):
    """-> {文件名: FileVersion 或 None}。判据来自 DLL 自己的 VERSIONINFO（独立读数）。"""
    return {name: python_embed.dll_file_version(os.path.join(crt_dir, name))
            for name in common.CRT_FILES}


def parse_version(text):
    """把 14.51.36247.0 这样的串解析成 (14, 51, 36247, 0)；读不出来就是 None。"""
    if not text:
        return None
    fields = []
    for part in text.split("."):
        part = part.strip()
        if not part.isdigit():
            return None
        fields.append(int(part))
    while len(fields) < 4:
        fields.append(0)
    return tuple(fields[:4])


def check_version_rule(versions, toolset):
    """运行时库**不旧于**工具集（主版本相同、次版本不低于）。-> (rc, [行])。"""
    parsed_toolset = parse_version(toolset)
    if not toolset or parsed_toolset is None:
        return 2, ["[FAIL] cannot read the toolset version (from the CMAKE_CXX_COMPILER of %s): %r -- "
                   "without it there is no way to judge that the runtime is not older than the toolset" % (CACHE, toolset)]
    lines = ["[INFO] toolset = %s (from %s)" % (toolset, CACHE)]
    bad = []
    for name in common.CRT_FILES:
        found = parse_version(versions.get(name))
        if found is None:
            bad.append("%s: cannot read the VERSIONINFO FileVersion (what was got is %r)" % (name, versions.get(name)))
            continue
        if found[0] != parsed_toolset[0] or found[1] < parsed_toolset[1]:
            bad.append("%s: %s is **older** than the toolset %s (the major version has to match and the minor must not be lower)"
                       % (name, versions.get(name), toolset))
        else:
            lines.append("[INFO]   %s = %s (not older than the toolset %s)" % (name, versions.get(name), toolset))
    if bad:
        return 2, lines + ["[FAIL] " + item for item in bad]
    lines.append("[OK] the runtime version rule holds: %d files are all not older than the toolset %s"
                 % (len(common.CRT_FILES), toolset))
    return 0, lines


def collect(package_root, root=common.REPO_ROOT):
    """把 CRT 收进暂存目录（包根）。-> (rc, [行], [记录])。

    记录里只有**相对**来源（<Redist>/x64/<CRT 目录名>/<文件>）—— 机器路径不许进包（票 06）。
    """
    if not common.IS_WINDOWS:
        return 0, ["[INFO] there is no app-local C/C++ runtime to collect on this platform: glibc and libstdc++ are the "
                   "distribution's, and a package that carries a second copy of them is a different (worse) promise "
                   "-- docs/build/portable.md names the floor this package needs instead"], []
    try:
        crt_dir, label, cands, toolset = require_crt_dir(root)
    except CrtUnavailable as exc:
        return 4, [str(exc)], []
    versions = file_versions(crt_dir)
    rc, lines = check_version_rule(versions, toolset)
    lines.append("[INFO] the CRT source: %s (crt_dir=%s)" % (label, crt_dir))
    lines.append("[INFO]   candidates: %s" % render_candidates(cands))
    if rc != 0:
        return rc, lines, []
    records = []
    for name in common.CRT_FILES:
        source = os.path.join(crt_dir, name)
        target = os.path.join(package_root, name)
        shutil.copyfile(source, target)
        records.append({"path": name,
                        "source": "<Redist>/x64/%s/%s" % (os.path.basename(crt_dir), name),
                        "source_label": label,
                        "version": versions.get(name),
                        "sha256": common.sha256_file(target),
                        "size": os.path.getsize(target)})
        lines.append("[INFO]   %s <- %s (%s)" % (name, source, versions.get(name)))
    return 0, lines, records


def vcruntime_copies(package_root):
    """全包里所有 vcruntime*.dll（相对路径 -> 绝对路径）。"""
    found = {}
    patterns = [pattern.lower() for pattern in common.CRT_SINGLETON_PATTERNS]
    for rel in common.walk_files(package_root):
        base = os.path.basename(rel).lower()
        if any(fnmatch.fnmatch(base, pattern) for pattern in patterns):
            found[rel] = os.path.join(package_root, rel.replace("/", os.sep))
    return found


def check_single_vcruntime(package_root):
    """名字以 vcruntime 开头的 dll 里，**每个具体文件名**只许出现一次（同名不同副本不可能都加载）。"""
    if not common.IS_WINDOWS:
        return 0, ["[OK] nothing to deduplicate on this platform: the package carries no C/C++ runtime of its own "
                   "(there is exactly one of every library that is here)"]
    lines = []
    counts = {}
    for rel in common.walk_files(package_root):
        base = os.path.basename(rel).lower()
        if base.startswith("vcruntime") and base.endswith(".dll"):
            counts.setdefault(base, []).append(rel)
    duplicates = {name: rels for name, rels in counts.items() if len(rels) > 1}
    if duplicates:
        for name in sorted(duplicates):
            lines.append("[FAIL] the package has several copies of %s: %s -- different copies with the same name **cannot all be loaded**, "
                         "which copy stays has to be a deliberate choice (ticket 04)"
                         % (name, ", ".join(sorted(duplicates[name]))))
        return 2, lines
    if not counts:
        lines.append("[FAIL] the package holds not a single vcruntime*.dll -- the app-local CRT did not get in")
        return 2, lines
    lines.append("[OK] every vcruntime*.dll name appears exactly once in the package: %s"
                 % ", ".join("%s x%d" % (name, len(rels)) for name, rels in sorted(counts.items())))
    return 0, lines


def dedupe_vcruntime(package_root, prefer_dirs=()):
    if not common.IS_WINDOWS:
        return 0, ["[OK] nothing to deduplicate on this platform (no vcruntime*.dll is shipped)"]
    """全包同名只留**一份** vcruntime*.dll：同名之间比版本，留最新的那一份。-> (rc, [行])。

    会失败的路径：拿掉这一步 ⇒ 包里同时有 python/vcruntime140.dll（14.42）与包根的
    vcruntime140.dll（14.51）⇒ check_single_vcruntime 那条断言红（--self-test 钉的就是这条）。
    """
    lines = []
    copies = vcruntime_copies(package_root)
    by_name = {}
    for rel, full in copies.items():
        by_name.setdefault(os.path.basename(rel).lower(), []).append((rel, full))
    for name in sorted(by_name):
        entries = by_name[name]
        if len(entries) == 1:
            lines.append("[INFO] %s has exactly one copy: %s" % (name, entries[0][0]))
            continue
        scored = []
        for rel, full in entries:
            version = parse_version(python_embed.dll_file_version(full)) or (0, 0, 0, 0)
            preferred = any(rel.replace("\\", "/").startswith(prefix) for prefix in prefer_dirs)
            scored.append(((version, 1 if preferred else 0), rel, full, version))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        keep = scored[0]
        for _score, rel, full, version in scored[1:]:
            os.remove(full)
            lines.append("[INFO] de-duplication: deleting %s (%s) -- keeping %s (%s)"
                         % (rel, ".".join(str(part) for part in version),
                            keep[1], ".".join(str(part) for part in keep[3])))
        lines.append("[INFO] after de-duplication %s keeps: %s" % (name, keep[1]))
    return check_single_vcruntime(package_root)


def self_test(root=common.REPO_ROOT):
    """正控 + 每条反证。返回 rc。"""
    import tempfile
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, (": " + extra) if extra else ""))
        if not ok:
            failures.append(tag)

    crt_dir, label, cands, toolset = require_crt_dir(root)
    print("[INFO] the CRT directory = %s (%s)" % (crt_dir, label))
    print("[INFO] candidates: %s" % render_candidates(cands))
    versions = file_versions(crt_dir)
    rc, lines = check_version_rule(versions, toolset)
    note(rc == 0, "positive control: the version rule holds (toolset %s)" % toolset)
    for line in lines:
        print("        " + line)
    print("=== counter-evidence 1: make the toolset version look newer than the runtime => it has to go red ===")
    rc, lines = check_version_rule(versions, "14.99.0")
    note(rc == 2 and any("older" in line for line in lines),
         "counter-evidence 1: toolset 14.99 is newer than the runtime 14.51 => red (rc=%d)" % rc,
         " | ".join(line for line in lines if "older" in line))
    print("=== counter-evidence 2: a different major version (15.x) => it has to go red ===")
    rc, lines = check_version_rule(versions, "15.51.0")
    note(rc == 2, "counter-evidence 2: a different major version => red (rc=%d)" % rc)
    print("=== counter-evidence 3: the toolset version cannot be read => it has to go red (no silent pass) ===")
    rc, lines = check_version_rule(versions, None)
    note(rc == 2, "counter-evidence 3: the toolset version is unreadable => red (rc=%d)" % rc)
    with tempfile.TemporaryDirectory(prefix="mmdm-crt-selftest-") as tmp:
        rc, lines, records = collect(tmp, root)
        note(rc == 0 and len(records) == len(common.CRT_FILES),
             "positive control: collect wrote %d files" % len(records))
        os.makedirs(os.path.join(tmp, "python"), exist_ok=True)
        shutil.copyfile(os.path.join(crt_dir, "vcruntime140.dll"),
                        os.path.join(tmp, "python", "vcruntime140.dll"))
        rc, lines = check_single_vcruntime(tmp)
        note(rc == 2 and any("vcruntime140.dll" in line for line in lines),
             "counter-evidence 4: two copies with the same name => exactly-one goes red (rc=%d)" % rc)
        rc, lines = dedupe_vcruntime(tmp, prefer_dirs=("",))
        note(rc == 0, "it has to turn green after de-duplication (rc=%d)" % rc)
        for line in lines:
            print("        " + line)
        rc, lines = check_single_vcruntime(tmp)
        note(rc == 0, "recheck: still exactly one copy per name (rc=%d)" % rc)
    if failures:
        print("[FAIL] %d self-proofs do not hold: %s" % (len(failures), "; ".join(failures)))
        return 1
    print("[OK] self-proof: the positive control and all 4 counter-evidence cases hold")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="the app-local VC++ runtime (ticket 04)")
    parser.add_argument("--print-info", action="store_true", help="the candidate table and the verdict (never goes red)")
    parser.add_argument("--collect-into", default=None, metavar="DIR", help="collect into this staging directory (the package root)")
    parser.add_argument("--dedupe", default=None, metavar="DIR",
                        help="de-duplicate the vcruntime files of an already assembled tree")
    parser.add_argument("--self-test", action="store_true", help="positive control plus every counter-evidence case")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()
    if args.print_info:
        print("[INFO] the redistribution conditions and the app-local walkthrough: %s" % common.REDIST_DOC_URL)
        print("[INFO] the file set: %s" % ", ".join(common.CRT_FILES))
        print("[INFO] the toolset version (from %s): %s" % (CACHE, toolset_version() or "(unreadable)"))
        for label, path in crt_dirs():
            print("[%s] %s -> %s" % ("OK" if os.path.isdir(path) else "  ", label, path))
        return 0
    if args.dedupe:
        rc, lines = dedupe_vcruntime(args.dedupe, prefer_dirs=("",))
        for line in lines:
            print(line)
        return rc
    if args.collect_into:
        rc, lines, records = collect(args.collect_into)
        for line in lines:
            print(line)
        return rc
    try:
        crt_dir, label, _cands, toolset = require_crt_dir()
    except CrtUnavailable as exc:
        print(str(exc))
        return 4
    versions = file_versions(crt_dir)
    rc, lines = check_version_rule(versions, toolset)
    for line in lines:
        print(line)
    print("[INFO] the CRT directory: %s (%s)" % (crt_dir, label))
    return rc


if __name__ == "__main__":
    sys.exit(main())
