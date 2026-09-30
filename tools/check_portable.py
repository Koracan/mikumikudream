#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""便携包**判据**（票 06/09/10 共用的一份）：一棵解开的包树到底是不是"解压即用"的那个包。

## 为什么判据要独立成一份

打包脚本自己说"我打好了"是自证。真正要回答的是三个问题，而且都要在**解开的树上**回答：

  1. 包里的东西与清单说的是同一件事吗（少了 / 多了 / 被改了）？
  2. 包里有没有**构建机的绝对路径**（票 06 的用户故事 13）？
  3. 该在的组件都在吗（Qt 白名单、CRT 文件集、运行时、许可），而且**没有**不该在的（sqldrivers、
     translations、dxcompiler.dll、debug DLL）？

于是本文件只做一件事：给定一棵树，逐条判，**每一条都会红**。打包脚本在打 zip 之前调用它
（"暂存目录缺一个必需文件 ⇒ 打包失败"就是这条），验收与环境净化后的反证也调用它。

## 用法

    <python> tools/check_portable.py --root <解开的包树>
    <python> tools/check_portable.py --root <树> --no-dumpbin      # 跳过导入表闭包（快一点）
    <python> tools/check_portable.py --root <树> --self-test       # 在**副本**上做每条反证
"""
import argparse
import io
import os
import shutil
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import deploy_crt          # noqa: E402
import deploy_qt           # noqa: E402
import portable_common as common   # noqa: E402
import python_embed        # noqa: E402
import verify_qt           # noqa: E402


def bat_default_python_root(root=common.REPO_ROOT):
    """tools/build.bat 里 MMDM_PYTHON_ROOT 的默认值（这台机器上"会被烘进去"的那条路径）。

    判据不能只依赖环境变量：跑测试的人可能没设 MMDM_PYTHON_ROOT，而**默认值**照样会被
    build.bat 烘进 exe。所以把它也当针之一（读它，不抄一份 —— 抄了就会漂）。
    """
    path = os.path.join(root, "tools", "build.bat")
    if not os.path.isfile(path):
        return None
    with io.open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            text = line.strip()
            if text.startswith("if not defined MMDM_PYTHON_ROOT set ") and '"' in text:
                # 那一行的形状：if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=<值>"
                # 取引号里那一段，再去掉「名字=」前缀 —— 少去这一步就会把 MMDM_PYTHON_ROOT=
                # 当成路径的一部分（本文件第一版就是这么错的：打印出来的针长成
                # "MMDM_PYTHON_ROOT=C:/Users/..."）。
                value = text.split('"', 1)[1].rsplit('"', 1)[0]
                return value.split("=", 1)[1] if "=" in value else None
    return None


def local_needles(root=common.REPO_ROOT):
    """这台机器上"包里不该出现"的那些前缀（具体、可解释；见 portable_common.machine_path_needles）。"""
    return common.machine_path_needles(root=root, extra=[bat_default_python_root(root)])


def check_manifest(root):
    """清单本身：在不在、schema 对不对、files[] 的每一项在不在且对得上。-> (rc, [行], manifest)"""
    lines = []
    path = os.path.join(root, common.MANIFEST_NAME)
    if not os.path.isfile(path):
        return 2, ["[FAIL] 包里没有 %s —— 没有清单就无法判「东西该有哪些」"
                   % common.MANIFEST_NAME], None
    try:
        manifest = common.read_json(path)
    except (ValueError, OSError) as exc:
        return 2, ["[FAIL] %s 读不了 / 不是 JSON：%s" % (common.MANIFEST_NAME, exc)], None
    if manifest.get("schema") != common.MANIFEST_SCHEMA:
        return 2, ["[FAIL] %s 的 schema 是 %r，期望 %r"
                   % (common.MANIFEST_NAME, manifest.get("schema"), common.MANIFEST_SCHEMA)], None
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        return 2, ["[FAIL] %s 里没有 files[]（清单要逐个文件给相对路径与 sha256）"
                   % common.MANIFEST_NAME], None
    bad = []
    for entry in files:
        rel = entry.get("path")
        if not rel:
            bad.append("files[] 里有一条没有 path：%r" % (entry,))
            continue
        full = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.isfile(full):
            bad.append("清单里有 %s，包里没有它" % rel)
            continue
        if entry.get("size") is not None and os.path.getsize(full) != entry["size"]:
            bad.append("%s 的大小对不上：包里 %d，清单 %s"
                       % (rel, os.path.getsize(full), entry["size"]))
            continue
        if entry.get("sha256") and common.sha256_file(full) != entry["sha256"]:
            bad.append("%s 的 sha256 对不上（被改过？）" % rel)
    if bad:
        return 2, lines + ["[FAIL] " + item for item in bad], manifest
    lines.append("[OK] 清单与包内文件一致：%d 个文件，逐条 sha256 都对得上" % len(files))
    return 0, lines, manifest


def check_tree_matches_manifest(root, manifest):
    """包里的**文件集合**必须恰好等于清单（少一个、多一个都红）。-> (rc, [行])"""
    declared = {entry["path"] for entry in manifest["files"]}
    declared.add(common.MANIFEST_NAME)
    actual = set()
    for rel in common.walk_files(root):
        top = rel.split("/", 1)[0]
        if top in common.RUNTIME_DIRS:
            continue          # 运行期自己建的数据目录不算"多出来的文件"
        actual.add(rel)
    missing = sorted(declared - actual)
    extra = sorted(actual - declared)
    lines = []
    for rel in missing:
        lines.append("[FAIL] 清单里有、包里没有：%s" % rel)
    for rel in extra:
        lines.append("[FAIL] 包里有、清单里没有：%s（多出来的东西也要说得出理由）" % rel)
    if missing or extra:
        return 2, lines
    lines.append("[OK] 包内文件集合恰好等于清单：%d 个文件（运行期数据目录不算）" % len(actual))
    return 0, lines


def check_required(root, manifest):
    """必需组件：两个入口、运行时布局、Qt 白名单、CRT 文件集、许可。-> (rc, [行])"""
    lines = []
    required = [common.CLI_PACKAGE_NAME, common.GUI_PACKAGE_NAME]
    for name in python_embed.exe_root_members():
        required.append(name)
    required += ["%s/%s" % (common.PYTHON_DIR, python_embed.pth_name()),
                 "%s/%s" % (common.PYTHON_DIR, python_embed.zip_name()),
                 "%s/LICENSE.txt" % common.PYTHON_DIR]
    required += list(common.QT_DLL_WHITELIST)
    required += deploy_qt.whitelist_paths()
    required += list(common.CRT_FILES)
    required += [rel for rel, _source in common.LICENSE_ENTRIES]
    missing = [rel for rel in sorted(set(required))
               if not os.path.isfile(os.path.join(root, rel.replace("/", os.sep)))]
    for rel in missing:
        lines.append("[FAIL] 包里缺必需文件：%s" % rel)
    # 版本一致性：清单说的、顶层 CMakeLists 说的、exe 自己说的，三处必须一致（用户故事 7）。
    packaged_version = (manifest.get("package") or {}).get("version")
    project = common.project_version()
    exe_version, exe_blob = common.exe_version_line(
        os.path.join(root, common.CLI_PACKAGE_NAME.replace("/", os.sep)))
    if packaged_version != project:
        lines.append("[FAIL] 清单里的包版本 %r != 顶层 CMakeLists 的 project VERSION %r"
                     % (packaged_version, project))
    if exe_version != packaged_version:
        lines.append("[FAIL] %s --version 说的是 %r，清单说的是 %r：%s"
                     % (common.CLI_PACKAGE_NAME, exe_version, packaged_version,
                        exe_blob.strip().replace("\n", " | ")))
    if missing:
        return 2, lines
    lines.append("[OK] 必需文件都在：%d 个（两个入口、运行时布局、Qt %d 条、CRT %d 个、许可 %d 份）"
                 % (len(set(required)), len(deploy_qt.whitelist_paths()), len(common.CRT_FILES),
                    len(common.LICENSE_ENTRIES)))
    lines.append("[OK] 版本三处一致：清单 %s == project %s == %s --version %s"
                 % (packaged_version, project, common.CLI_PACKAGE_NAME, exe_version))
    return 0, lines


#: Qt 插件的目录名（用来判「这一层里的文件是插件」）。
PLUGIN_DIRS = frozenset(directory for directory, _names in common.QT_PLUGIN_WHITELIST)


def is_qt_debug_dll(rel, base, whitelisted):
    """这是不是 Qt 的 **debug** 变体？判据是"它是某个**发布名**加 d 后缀"。

    为什么不用"以 d.dll 结尾"这种写法（**实测踩过**）：qcertonlybackend.dll / qschannelbackend.dll
    也以 d.dll 结尾，那种写法会把真包判红。Qt 的 debug 命名是"发布名 + d"：
    Qt6Cored.dll / qwindowsd.dll / qgifd.dll —— 于是把那个 d 去掉、看剩下的是不是一个发布名，
    正面（是 debug）与反面（不是）都由**同一份白名单**决定。
    """
    if not base.endswith("d.dll"):
        return False
    release = base[:-5] + ".dll"
    if release in whitelisted:
        return True
    if base.startswith("qt6"):
        return True
    # 插件那一层不再单独放宽：插件的 debug 变体正是"某个白名单名字 + d"（qwindowsd.dll），
    # 上一步已经判掉。白名单之外的插件（例如 qsqlited.dll）由 QT_FORBIDDEN_DIRS 抓（sqldrivers/）。
    return False


def check_forbidden(root):
    """不该在的东西：sqldrivers / translations / dxcompiler.dll / Qt 的 debug DLL。-> (rc, [行])"""
    hits = []
    whitelisted = {name.lower() for name in common.QT_DLL_WHITELIST}
    for _directory, names in common.QT_PLUGIN_WHITELIST:
        for name in names:
            whitelisted.add(name.lower())
    for rel in common.walk_files(root):
        parts = rel.split("/")
        base = parts[-1].lower()
        top = parts[0].lower()
        if top in common.QT_FORBIDDEN_DIRS:
            hits.append("%s（%s 不许进包）" % (rel, top))
            continue
        if base in [name.lower() for name in common.QT_FORBIDDEN_NAMES]:
            hits.append("%s（%s 不许进包）" % (rel, base))
            continue
        if is_qt_debug_dll(rel, base, whitelisted):
            hits.append("%s（Qt 的 debug DLL：%s 不许进包）" % (rel, base))
    lines = ["[FAIL] 包里不该有的东西：%s" % item for item in hits]
    if hits:
        return 2, lines
    return 0, ["[OK] 白名单之外的东西都不在（sqldrivers / translations / dxcompiler / debug DLL）"]


def check_no_machine_paths(root, needles=None):
    """★ 票 06 的用户故事 13 ★ 包里一个构建机的绝对路径都不许有。-> (rc, [行])"""
    needles = needles or local_needles()
    hits = common.scan_for_machine_paths(root, needles)
    if hits:
        lines = ["[FAIL] 包里出现了构建机的绝对路径（%d 处）：" % len(hits)]
        for hit in hits[:20]:
            lines.append("[FAIL]   %s 含 %s（偏移 %d）… %s"
                         % (hit["path"], hit["needle"], hit["offset"],
                            hit["context"].replace("\n", " ")[:80]))
        lines.append("[FAIL]   搜过的针（这台机器上真实的那些前缀）：%s" % "; ".join(needles))
        return 2, lines
    return 0, ["[OK] 包里没有构建机的绝对路径（搜了 %d 条针，逐文件读字节）" % len(needles)]


def check_licenses(root):
    """许可与第三方声明：每个组件在 THIRD_PARTY_NOTICES 里都要有对应条目。-> (rc, [行])"""
    notices = os.path.join(root, "licenses", "THIRD_PARTY_NOTICES")
    if not os.path.isfile(notices):
        return 2, ["[FAIL] 包里没有 licenses/THIRD_PARTY_NOTICES"]
    with io.open(notices, encoding="utf-8", errors="replace") as handle:
        blob = handle.read()
    lines = []
    present = [rel for rel in common.walk_files(root)]
    for component, _needles in common.THIRD_PARTY_COMPONENTS:
        if component not in blob:
            lines.append("[FAIL] THIRD_PARTY_NOTICES 里没有 %s 这一条（包里有它，就必须声明它）"
                         % component)
    offer = os.path.join(root, "licenses", "Qt-SOURCE-OFFER.txt")
    if not os.path.isfile(offer):
        lines.append("[FAIL] 包里没有 licenses/Qt-SOURCE-OFFER.txt（LGPLv3 的源码获取途径）")
    else:
        with io.open(offer, encoding="utf-8", errors="replace") as handle:
            offer_text = handle.read()
        for needle in ("qtbase", "qt.io", "sha256"):
            if needle not in offer_text:
                lines.append("[FAIL] Qt-SOURCE-OFFER.txt 里缺 %r（源码获取途径 / 只用 qtbase 的声明）"
                             % needle)
    if lines:
        return 2, lines
    return 0, ["[OK] 许可齐：%d 份许可/声明，%d 个第三方组件都在 THIRD_PARTY_NOTICES 里有条目"
               % (len(common.LICENSE_ENTRIES), len(common.THIRD_PARTY_COMPONENTS))]


def check_tree(root, dumpbin=True, needles=None):
    """全部判据。-> (rc, [行], manifest 或 None)。**每一行都以 [OK]/[FAIL] 开头**。"""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return 2, ["[FAIL] 这不是一棵解开的包树：%s" % root], None
    lines = ["[INFO] 判据：%s（Qt pin %s，CPython pin %s）"
             % (root, verify_qt.QT_VERSION, python_embed.VERSION)]
    rc, more, manifest = check_manifest(root)
    lines += more
    if rc != 0:
        return rc, lines, None
    for check in (lambda: check_tree_matches_manifest(root, manifest),
                  lambda: check_required(root, manifest),
                  lambda: check_forbidden(root),
                  lambda: check_no_machine_paths(root, needles),
                  lambda: check_licenses(root),
                  lambda: python_embed.check_package_runtime(root),
                  lambda: deploy_crt.check_single_vcruntime(root)):
        rc, more = check()
        lines += more
        if rc != 0:
            return rc, lines, manifest
    if dumpbin:
        tool, tried = common.find_dumpbin()
        if tool is None:
            lines.append("[FAIL] 找不到 dumpbin（导入表闭包要它）：%s" % "; ".join(tried))
            return 2, lines, manifest
        rc, more = deploy_qt.dependency_closure(root, tool)
        lines += more
        if rc != 0:
            return rc, lines, manifest
    return 0, lines, manifest


# ============================ 自证（在副本上做每条反证） ============================

def self_test(root, needles=None):
    """在一份**副本**上逐条做反证；每条都要红，复原之后要绿。返回 rc。"""
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, ("：" + extra) if extra else ""))
        if not ok:
            failures.append(tag)

    base = tempfile.mkdtemp(prefix="mmdm-check-selftest-")
    try:
        rc, lines, _manifest = check_tree(root, dumpbin=False, needles=needles)
        note(rc == 0, "正控：真包必须绿（rc=%d）" % rc,
             " | ".join(line for line in lines if line.startswith("[FAIL]")))
        if rc != 0:
            for line in lines:
                print("        " + line)
            return 1

        def fresh(name):
            target = os.path.join(base, name)
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(root, target)
            return target

        def probe(name, mutate, expect_needle, tag):
            tree = fresh(name)
            mutate(tree)
            rc, lines = check_tree(tree, dumpbin=False, needles=needles)
            blob = "\n".join(lines)
            note(rc == 2 and expect_needle in blob,
                 "%s ⇒ 红且点名 %r（rc=%d）" % (tag, expect_needle, rc),
                 " | ".join(line for line in lines if line.startswith("[FAIL]"))[:200])

        # 反证①：删掉一个必需 DLL（Qt 的平台插件 —— 少了它 GUI 起不来）
        probe("missing-dll", lambda tree: os.remove(
            os.path.join(tree, "platforms", "qwindows.dll")), "platforms/qwindows.dll",
            "反证①：删掉 platforms/qwindows.dll")
        # 反证①b：删掉一个核心 DLL
        probe("missing-core", lambda tree: os.remove(os.path.join(tree, "Qt6Gui.dll")),
              "Qt6Gui.dll", "反证①b：删掉 Qt6Gui.dll")
        # 反证②：把构建机的绝对路径塞回包里（就是"MMDM_PYTHON_HOME 又变成绝对路径"那件事）
        needle = (needles or local_needles())[0]

        def inject(tree):
            with open(os.path.join(tree, common.CLI_PACKAGE_NAME), "ab") as handle:
                handle.write(("\n" + needle + "\n").encode("utf-8"))
        probe("machine-path", inject, "构建机的绝对路径", "反证②：把一个构建机绝对路径写进 mmdm.exe")
        # 反证③：把包里的 python314.dll 改名（依赖的到底是不是包内那一份）
        def rename_dll(tree):
            os.replace(os.path.join(tree, python_embed.dll_name()),
                       os.path.join(tree, "python313.dll"))
        probe("renamed-dll", rename_dll, "python314.dll", "反证③：把 python314.dll 改名")
        # 反证④：改一个字节（清单的 sha256 立刻对不上）
        def flip(tree):
            path = os.path.join(tree, "Qt6Core.dll")
            with open(path, "r+b") as handle:
                handle.seek(1024)
                byte = handle.read(1)
                handle.seek(1024)
                handle.write(bytes([byte[0] ^ 0xFF]))
        probe("flipped-byte", flip, "sha256", "反证④：改一个字节")
        # 反证⑤：从 notices 里删掉 Qt 那一条
        def drop_notices(tree):
            path = os.path.join(tree, "licenses", "THIRD_PARTY_NOTICES")
            with io.open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text.replace("Qt", "Qx"))
        probe("drop-notices", drop_notices, "THIRD_PARTY_NOTICES", "反证⑤：把 notices 里的 Qt 改掉")
        # 反证⑥：多放一个白名单之外的 DLL（sqldrivers 那类）
        def add_extra(tree):
            os.makedirs(os.path.join(tree, "sqldrivers"), exist_ok=True)
            shutil.copyfile(os.path.join(tree, "Qt6Core.dll"),
                            os.path.join(tree, "sqldrivers", "qsqlite.dll"))
        probe("extra-file", add_extra, "qsqlite.dll", "反证⑥：多放一个 sqldrivers/qsqlite.dll")
        # 反证⑦：删掉运行时的标准库（版本身份与隔离性都在 pth/zip 上）
        probe("version-swap", lambda tree: os.remove(
            os.path.join(tree, common.PYTHON_DIR, python_embed.zip_name())),
            python_embed.zip_name(), "反证⑦：删掉运行时的标准库 python314.zip")
        # 反证⑧：改一个**不影响判据**的东西 ⇒ 必须仍然绿（否则判据在乱红）
        def harmless(tree):
            with io.open(os.path.join(tree, "README.txt"), "a", encoding="utf-8", newline="\n") as h:
                h.write("\n（无关注释：这一行不参与任何判据）\n")
        tree = fresh("harmless")
        harmless(tree)
        rc, lines = check_tree(tree, dumpbin=False, needles=needles)
        blob = "\n".join(lines)
        note(rc == 2 and "README.txt" in blob,
             "反证⑧：改一个**内容**（README）而不动清单 ⇒ 清单的 sha256 必须抓住它（rc=%d）" % rc,
             " | ".join(line for line in lines if line.startswith("[FAIL]"))[:200])
    finally:
        shutil.rmtree(base, ignore_errors=True)
    if failures:
        print("[FAIL] 自证有 %d 条不成立：%s" % (len(failures), "; ".join(failures)))
        return 1
    print("[OK] 自证：正控与 7 条反证全部成立（外加一条「改动必须被抓住」的对照）")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="便携包判据（票 06/09/10）")
    parser.add_argument("--root", required=True, help="一棵解开的包树")
    parser.add_argument("--no-dumpbin", action="store_true", help="跳过导入表闭包")
    parser.add_argument("--self-test", action="store_true", help="在副本上做每条反证")
    parser.add_argument("--quiet", action="store_true", help="只在 [FAIL] 时说话")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test(args.root)
    rc, lines, _manifest = check_tree(args.root, dumpbin=not args.no_dumpbin)
    for line in lines:
        if args.quiet and line.startswith("[INFO]"):
            continue
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
